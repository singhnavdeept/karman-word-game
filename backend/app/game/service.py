import hashlib
import os
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.events.bus import (
    DomainEvent,
    EventBus,
    make_answer_submitted_event,
    make_climb_completed_event,
    make_midnight_bonus_event,
)
from app.game.config_service import compute_config_hash, get_or_create_daily_config
from app.game.share_card import build_emoji_path, format_share_text
from app.ml.embeddings import PromptCalibrationIndex, cosine_similarity, percentile_rank
from app.ml.interfaces import AnswerValidator, EmbeddingProvider, RarityPredictor
from app.ml.rarity import empirical_rarity_from_counts
from app.models import (
    AnswerEmbedding,
    Climb,
    ClimbResult,
    ComputedStepScore,
    DailyConfig,
    EventLog,
    Player,
    RarityObservation,
    RawAnswer,
)
from app.schemas import (
    AccountLinkRequest,
    AccountRecoverRequest,
    AccountResponse,
    ClimbResultView,
    ClimbStateResponse,
    DailyRuleConfig,
    MidnightBonusRunResponse,
    PromptConfig,
    ReplayResponse,
    StepScoreView,
    StreakView,
    YesterdayBonusView,
)
from app.scoring.base import ScoringContext, resolve_layer
from app.scoring.registry import get_scoring_engine
from app.state.redis_store import LiveStateStore


def _utc_today() -> date:
    return datetime.now(UTC).date()


def _hash_pin(pin: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}:{digest.hex()}"


def _verify_pin(pin: str, stored: str | None) -> bool:
    if not stored or ":" not in stored:
        return False
    salt_hex, expected_hex = stored.split(":", 1)
    candidate = _hash_pin(pin, salt_hex=salt_hex).split(":", 1)[1]
    return candidate == expected_hex


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class GameService:
    def __init__(
        self,
        *,
        state_store: LiveStateStore,
        event_bus: EventBus,
        embedder: EmbeddingProvider,
        rarity_predictor: RarityPredictor,
        validator: AnswerValidator,
        calibration: PromptCalibrationIndex | None = None,
    ) -> None:
        self.state = state_store
        self.events = event_bus
        self.embedder = embedder
        self.rarity = rarity_predictor
        self.validator = validator
        self.calibration = calibration or PromptCalibrationIndex(embedder)
        self.settings = get_settings()

    async def get_or_create_player(self, session: AsyncSession, device_id: str) -> Player:
        res = await session.execute(select(Player).where(Player.device_id == device_id))
        player = res.scalar_one_or_none()
        if player is not None:
            return player
        player = Player(device_id=device_id)
        session.add(player)
        await session.commit()
        await session.refresh(player)
        return player

    async def link_account(self, session: AsyncSession, req: AccountLinkRequest) -> AccountResponse:
        player = await self.get_or_create_player(session, req.device_id)
        existing = await session.execute(select(Player).where(Player.handle == req.handle))
        other = existing.scalar_one_or_none()
        if other is not None and other.id != player.id:
            raise ValueError("Handle is already taken.")

        if req.email:
            email_q = await session.execute(select(Player).where(Player.email == req.email))
            email_other = email_q.scalar_one_or_none()
            if email_other is not None and email_other.id != player.id:
                raise ValueError("Email is already linked to another account.")

        player.handle = req.handle
        player.email = req.email
        player.pin_hash = _hash_pin(req.pin)
        await session.commit()
        await session.refresh(player)
        return AccountResponse(
            player_id=player.id,
            device_id=player.device_id,
            handle=player.handle,
            email=player.email,
            current_streak=player.current_streak,
            longest_streak=player.longest_streak,
        )

    async def recover_account(
        self, session: AsyncSession, req: AccountRecoverRequest
    ) -> AccountResponse:
        res = await session.execute(select(Player).where(Player.handle == req.handle))
        player = res.scalar_one_or_none()
        if player is None or not _verify_pin(req.pin, player.pin_hash):
            raise ValueError("Invalid handle or PIN.")

        if player.device_id != req.device_id:
            anon_q = await session.execute(select(Player).where(Player.device_id == req.device_id))
            anon = anon_q.scalar_one_or_none()
            if anon is not None and anon.id != player.id:
                anon_climbs = await session.execute(select(Climb).where(Climb.player_id == anon.id))
                if not anon_climbs.scalars().all():
                    await session.delete(anon)
                    await session.flush()
                else:
                    anon.device_id = f"archived-{anon.id}"
                    await session.flush()
            player.device_id = req.device_id
            await session.commit()
            await session.refresh(player)

        return AccountResponse(
            player_id=player.id,
            device_id=player.device_id,
            handle=player.handle,
            email=player.email,
            current_streak=player.current_streak,
            longest_streak=player.longest_streak,
        )

    async def _get_or_compute_embedding(self, session: AsyncSession, text: str) -> list[float]:
        key = text.strip().lower()[:120]
        existing = await session.get(AnswerEmbedding, key)
        if existing is not None and existing.model_name == self.embedder.model_name:
            return list(existing.embedding)
        vec = await self.embedder.embed(key)
        if existing is not None:
            existing.model_name = self.embedder.model_name
            existing.embedding = vec
        else:
            session.add(
                AnswerEmbedding(
                    normalized_answer=key,
                    model_name=self.embedder.model_name,
                    embedding=vec,
                )
            )
        await session.flush()
        return vec

    async def _lookup_historical_rarity(
        self, session: AsyncSession, prompt_id: str, normalized_answer: str, before_day: date
    ) -> float | None:
        """Look up past empirical rarity observations for calibration across similar prompts."""
        q = await session.execute(
            select(RarityObservation)
            .where(
                RarityObservation.prompt_id == prompt_id,
                RarityObservation.normalized_answer == normalized_answer,
                RarityObservation.day_date < before_day,
                RarityObservation.total_submissions >= 10,
            )
            .order_by(RarityObservation.day_date.desc())
        )
        obs = q.scalars().first()
        return float(obs.actual_rarity) if obs is not None else None

    async def _calibrated_similarities(
        self,
        session: AsyncSession,
        prompt: PromptConfig,
        norm_answer: str,
        previous_answer: str | None,
    ) -> tuple[float, float]:
        """Compute per-prompt percentile-calibrated (chain_similarity, prompt_relevance)."""
        profile = await self.calibration.get_profile(prompt)
        ans_vec = await self._get_or_compute_embedding(session, norm_answer)
        anchor_text = previous_answer or prompt.anchor_word or prompt.prompt
        chain_vec = await self._get_or_compute_embedding(session, anchor_text)

        raw_chain_cos = cosine_similarity(ans_vec, chain_vec)
        raw_centroid_cos = cosine_similarity(ans_vec, profile.centroid)

        chain_pct = percentile_rank(raw_chain_cos, profile.pairwise_cosines)
        relevance_pct = percentile_rank(raw_centroid_cos, profile.centroid_cosines)
        return chain_pct, relevance_pct

    async def _build_climb_state(
        self,
        session: AsyncSession,
        player: Player,
        climb: Climb,
        daily_cfg: DailyConfig,
    ) -> ClimbStateResponse:
        rule_cfg = DailyRuleConfig.model_validate(daily_cfg.config_json)
        prompts_by_id = {p.id: p for p in rule_cfg.prompts}

        raw_res = await session.execute(
            select(RawAnswer)
            .where(RawAnswer.climb_id == climb.id)
            .order_by(RawAnswer.step_index.asc())
        )
        raw_answers = list(raw_res.scalars().all())

        score_res = await session.execute(
            select(ComputedStepScore)
            .where(
                ComputedStepScore.climb_id == climb.id,
                ComputedStepScore.scoring_version == climb.active_scoring_version,
            )
            .order_by(ComputedStepScore.step_index.asc())
        )
        scores_by_step = {s.step_index: s for s in score_res.scalars().all()}

        steps: list[StepScoreView] = []
        current_alt = 0.0
        for ra in raw_answers:
            sc = scores_by_step.get(ra.step_index)
            prompt_obj = prompts_by_id.get(ra.prompt_id)
            prompt_text = prompt_obj.prompt if prompt_obj else ra.prompt_id
            if sc is not None:
                current_alt = sc.cumulative_altitude_km
                steps.append(
                    StepScoreView(
                        step_index=ra.step_index,
                        prompt_id=ra.prompt_id,
                        prompt_text=prompt_text,
                        raw_answer=ra.raw_answer,
                        normalized_answer=ra.normalized_answer,
                        time_taken_ms=ra.time_taken_ms,
                        timed_out=ra.timed_out,
                        is_valid=ra.is_valid,
                        validation_reason=ra.validation_reason,
                        predicted_rarity=sc.predicted_rarity,
                        chain_similarity=sc.chain_similarity,
                        lift_km=sc.lift_km,
                        drag_km=sc.drag_km,
                        net_lift_km=sc.net_lift_km,
                        cumulative_altitude_km=sc.cumulative_altitude_km,
                        layer_name=sc.layer_name,
                        burned_up=sc.burned_up,
                        reasons=list(sc.reasons),
                        scoring_version=sc.scoring_version,
                        embedding_model=sc.embedding_model,
                        rarity_model=sc.rarity_model,
                        config_hash=sc.config_hash,
                    )
                )

        current_layer = resolve_layer(current_alt, rule_cfg.layers)
        current_prompt: PromptConfig | None = None
        seconds_remaining = 0.0
        if climb.status == "in_progress" and climb.current_step < len(rule_cfg.prompts):
            current_prompt = rule_cfg.prompts[climb.current_step]
            elapsed = (datetime.now(UTC) - _ensure_utc(climb.step_started_at)).total_seconds()
            seconds_remaining = max(0.0, round(rule_cfg.timer_seconds - elapsed, 1))

        res_q = await session.execute(
            select(ClimbResult).where(
                ClimbResult.climb_id == climb.id,
                ClimbResult.scoring_version == climb.active_scoring_version,
            )
        )
        result_row = res_q.scalar_one_or_none()
        result_view: ClimbResultView | None = None
        if result_row is not None:
            result_view = ClimbResultView(
                climb_id=climb.id,
                day_date=climb.day_date,
                scoring_version=result_row.scoring_version,
                embedding_model=result_row.embedding_model,
                rarity_model=result_row.rarity_model,
                config_hash=result_row.config_hash,
                base_altitude_km=result_row.base_altitude_km,
                midnight_bonus_km=result_row.midnight_bonus_km,
                total_altitude_km=result_row.total_altitude_km,
                layer_reached=result_row.layer_reached,
                emoji_path=result_row.emoji_path,
                share_text=format_share_text(
                    day_date=climb.day_date,
                    total_altitude_km=result_row.total_altitude_km,
                    layer_reached=result_row.layer_reached,
                    emoji_path=result_row.emoji_path,
                    streak=player.current_streak,
                    midnight_bonus_km=result_row.midnight_bonus_km,
                ),
                midnight_bonus_revealed=result_row.midnight_bonus_revealed,
                midnight_bonus_breakdown=result_row.midnight_bonus_breakdown or {},
            )

        yesterday_bonus = await self._load_yesterday_bonus(session, player.id, climb.day_date)

        return ClimbStateResponse(
            climb_id=climb.id,
            player_id=player.id,
            device_id=player.device_id,
            handle=player.handle,
            day_date=climb.day_date,
            title=daily_cfg.title,
            status=climb.status,
            current_step=climb.current_step,
            total_steps=len(rule_cfg.prompts),
            timer_seconds=rule_cfg.timer_seconds,
            seconds_remaining=seconds_remaining,
            scoring_version=climb.active_scoring_version,
            current_altitude_km=round(current_alt, 2),
            max_altitude_km=rule_cfg.max_altitude_km,
            current_layer=current_layer,
            layers=rule_cfg.layers,
            current_prompt=current_prompt,
            steps=steps,
            result=result_view,
            yesterday_bonus=yesterday_bonus,
            streak=StreakView(
                current_streak=player.current_streak,
                longest_streak=player.longest_streak,
                last_completed_day=player.last_completed_day,
            ),
        )

    async def _load_yesterday_bonus(
        self, session: AsyncSession, player_id: str, target_day: date
    ) -> YesterdayBonusView | None:
        yesterday = target_day - timedelta(days=1)
        y_q = await session.execute(
            select(ClimbResult).where(
                ClimbResult.player_id == player_id,
                ClimbResult.day_date == yesterday,
            )
        )
        y_res = y_q.scalar_one_or_none()
        if y_res is None or y_res.midnight_bonus_km <= 0:
            return None
        bonus = YesterdayBonusView(
            day_date=y_res.day_date,
            base_altitude_km=y_res.base_altitude_km,
            midnight_bonus_km=y_res.midnight_bonus_km,
            total_altitude_km=y_res.total_altitude_km,
            layer_reached=y_res.layer_reached,
            breakdown=y_res.midnight_bonus_breakdown or {},
        )
        if not y_res.midnight_bonus_revealed:
            y_res.midnight_bonus_revealed = True
            await session.commit()
        return bonus

    async def preview_or_resume_climb(
        self, session: AsyncSession, device_id: str, day_date: date | None = None
    ) -> ClimbStateResponse:
        """Return existing climb if started/completed, or a pre-flight state without starting the clock."""
        target_day = day_date or _utc_today()
        player = await self.get_or_create_player(session, device_id)
        daily_cfg = await get_or_create_daily_config(
            session, target_day, default_scoring_version=self.settings.default_scoring_version
        )
        climb_q = await session.execute(
            select(Climb).where(Climb.player_id == player.id, Climb.day_date == target_day)
        )
        climb = climb_q.scalar_one_or_none()
        if climb is not None:
            return await self._build_climb_state(session, player, climb, daily_cfg)

        rule_cfg = DailyRuleConfig.model_validate(daily_cfg.config_json)
        yesterday_bonus = await self._load_yesterday_bonus(session, player.id, target_day)
        return ClimbStateResponse(
            climb_id="",
            player_id=player.id,
            device_id=player.device_id,
            handle=player.handle,
            day_date=target_day,
            title=daily_cfg.title,
            status="not_started",
            current_step=0,
            total_steps=len(rule_cfg.prompts),
            timer_seconds=rule_cfg.timer_seconds,
            seconds_remaining=float(rule_cfg.timer_seconds),
            scoring_version=daily_cfg.scoring_version,
            current_altitude_km=0.0,
            max_altitude_km=rule_cfg.max_altitude_km,
            current_layer=resolve_layer(0.0, rule_cfg.layers),
            layers=rule_cfg.layers,
            current_prompt=None,
            steps=[],
            result=None,
            yesterday_bonus=yesterday_bonus,
            streak=StreakView(
                current_streak=player.current_streak,
                longest_streak=player.longest_streak,
                last_completed_day=player.last_completed_day,
            ),
        )

    async def start_or_resume_climb(
        self, session: AsyncSession, device_id: str, day_date: date | None = None
    ) -> ClimbStateResponse:
        target_day = day_date or _utc_today()
        player = await self.get_or_create_player(session, device_id)
        daily_cfg = await get_or_create_daily_config(
            session, target_day, default_scoring_version=self.settings.default_scoring_version
        )

        climb_q = await session.execute(
            select(Climb).where(Climb.player_id == player.id, Climb.day_date == target_day)
        )
        climb = climb_q.scalar_one_or_none()
        if climb is None:
            now = datetime.now(UTC)
            climb = Climb(
                player_id=player.id,
                day_date=target_day,
                status="in_progress",
                current_step=0,
                step_started_at=now,
                started_at=now,
                active_scoring_version=daily_cfg.scoring_version,
            )
            session.add(climb)
            await session.commit()
            await session.refresh(climb)

        return await self._build_climb_state(session, player, climb, daily_cfg)

    async def submit_answer(
        self,
        session: AsyncSession,
        device_id: str,
        raw_answer: str,
        day_date: date | None = None,
    ) -> ClimbStateResponse:
        allowed = await self.state.check_rate_limit(f"submit:{device_id}", limit=30, window_seconds=60)
        if not allowed:
            raise PermissionError("Rate limit exceeded. Slow down slightly.")

        target_day = day_date or _utc_today()
        player = await self.get_or_create_player(session, device_id)
        daily_cfg = await get_or_create_daily_config(
            session, target_day, default_scoring_version=self.settings.default_scoring_version
        )
        rule_cfg = DailyRuleConfig.model_validate(daily_cfg.config_json)
        cfg_hash = compute_config_hash(rule_cfg)

        climb_q = await session.execute(
            select(Climb).where(Climb.player_id == player.id, Climb.day_date == target_day)
        )
        climb = climb_q.scalar_one_or_none()
        if climb is None:
            climb = Climb(
                player_id=player.id,
                day_date=target_day,
                status="in_progress",
                current_step=0,
                step_started_at=datetime.now(UTC),
                started_at=datetime.now(UTC),
                active_scoring_version=daily_cfg.scoring_version,
            )
            session.add(climb)
            await session.flush()

        if climb.status == "completed" or climb.current_step >= len(rule_cfg.prompts):
            return await self._build_climb_state(session, player, climb, daily_cfg)

        step_index = climb.current_step
        prompt = rule_cfg.prompts[step_index]
        now = datetime.now(UTC)
        elapsed_ms = max(0, int((now - _ensure_utc(climb.step_started_at)).total_seconds() * 1000))
        grace_limit_ms = (rule_cfg.timer_seconds * 1000) + 1500
        timed_out = (elapsed_ms > grace_limit_ms) or (raw_answer.strip() == "")

        prev_raw_q = await session.execute(
            select(RawAnswer)
            .where(RawAnswer.climb_id == climb.id)
            .order_by(RawAnswer.step_index.asc())
        )
        prev_raw_rows = list(prev_raw_q.scalars().all())
        prev_valid_answers = [
            r.normalized_answer for r in prev_raw_rows if r.is_valid and not r.timed_out
        ]
        previous_answer = prev_valid_answers[-1] if prev_valid_answers else None

        prev_scores_q = await session.execute(
            select(ComputedStepScore)
            .where(
                ComputedStepScore.climb_id == climb.id,
                ComputedStepScore.scoring_version == climb.active_scoring_version,
            )
            .order_by(ComputedStepScore.step_index.desc())
        )
        last_score = prev_scores_q.scalars().first()
        current_alt = last_score.cumulative_altitude_km if last_score else 0.0

        if timed_out:
            norm_ans = ""
            is_valid = False
            val_reason = "Timed out" if elapsed_ms > grace_limit_ms else "No answer submitted"
            predicted_rarity = 0.0
            chain_sim = 0.0
            prompt_rel = 0.0
        else:
            verdict = await self.validator.validate(raw_answer, prompt, prev_valid_answers)
            norm_ans = verdict.normalized_answer
            is_valid = verdict.is_valid
            val_reason = verdict.reason

            if is_valid:
                empirical_prior = await self._lookup_historical_rarity(
                    session, prompt.id, norm_ans, target_day
                )
                predicted_rarity = await self.rarity.predict_rarity(
                    norm_ans, prompt, empirical_prior=empirical_prior
                )
                chain_sim, prompt_rel = await self._calibrated_similarities(
                    session, prompt, norm_ans, previous_answer
                )
            else:
                predicted_rarity = 0.0
                chain_sim = 0.0
                prompt_rel = 0.0

        # Persist immutable RawAnswer fact first
        raw_row = RawAnswer(
            climb_id=climb.id,
            player_id=player.id,
            day_date=target_day,
            step_index=step_index,
            prompt_id=prompt.id,
            raw_answer=raw_answer.strip(),
            normalized_answer=norm_ans,
            time_taken_ms=min(elapsed_ms, rule_cfg.timer_seconds * 1000),
            timed_out=timed_out,
            is_valid=is_valid,
            validation_reason=val_reason,
            submitted_at=now,
        )
        session.add(raw_row)
        await session.flush()

        engine = get_scoring_engine(climb.active_scoring_version)
        score_res = engine.score_step(
            ScoringContext(
                raw_answer=raw_row.raw_answer,
                normalized_answer=norm_ans,
                is_valid=is_valid,
                validation_reason=val_reason,
                timed_out=timed_out,
                time_taken_ms=raw_row.time_taken_ms,
                step_index=step_index,
                prompt=prompt,
                previous_answer=previous_answer,
                previous_answers=prev_valid_answers,
                predicted_rarity=predicted_rarity,
                chain_similarity=chain_sim,
                prompt_relevance=prompt_rel,
                current_altitude_km=current_alt,
                daily_config=rule_cfg,
                embedding_model=self.embedder.model_name,
                rarity_model=self.rarity.model_name,
                config_hash=cfg_hash,
            )
        )

        step_score = ComputedStepScore(
            raw_answer_id=raw_row.id,
            climb_id=climb.id,
            day_date=target_day,
            step_index=step_index,
            scoring_version=score_res.scoring_version,
            embedding_model=self.embedder.model_name,
            rarity_model=self.rarity.model_name,
            config_hash=cfg_hash,
            predicted_rarity=score_res.predicted_rarity,
            chain_similarity=score_res.chain_similarity,
            lift_km=score_res.lift_km,
            drag_km=score_res.drag_km,
            net_lift_km=score_res.net_lift_km,
            cumulative_altitude_km=score_res.new_altitude_km,
            layer_name=score_res.layer_name,
            burned_up=score_res.burned_up,
            reasons=score_res.reasons,
            breakdown=score_res.breakdown,
            computed_at=now,
        )
        session.add(step_score)

        climb.current_step = step_index + 1
        climb.step_started_at = now
        completed_now = climb.current_step >= len(rule_cfg.prompts)

        if completed_now:
            climb.status = "completed"
            climb.completed_at = now

            if player.last_completed_day == target_day - timedelta(days=1):
                player.current_streak += 1
            elif player.last_completed_day != target_day:
                player.current_streak = 1
            player.longest_streak = max(player.longest_streak, player.current_streak)
            player.last_completed_day = target_day

            await session.flush()
            state_preview = await self._build_climb_state(session, player, climb, daily_cfg)
            emoji_path = build_emoji_path(state_preview.steps, rule_cfg.layers)
            result_row = ClimbResult(
                climb_id=climb.id,
                player_id=player.id,
                day_date=target_day,
                scoring_version=score_res.scoring_version,
                embedding_model=self.embedder.model_name,
                rarity_model=self.rarity.model_name,
                config_hash=cfg_hash,
                base_altitude_km=score_res.new_altitude_km,
                midnight_bonus_km=0.0,
                total_altitude_km=score_res.new_altitude_km,
                layer_reached=score_res.layer_name,
                emoji_path=emoji_path,
                midnight_bonus_revealed=False,
                midnight_bonus_breakdown={},
                computed_at=now,
            )
            session.add(result_row)

        await session.commit()

        await self.events.publish(
            make_answer_submitted_event(
                raw_answer_id=raw_row.id,
                climb_id=climb.id,
                player_id=player.id,
                day_date=target_day.isoformat(),
                step_index=step_index,
                prompt_id=prompt.id,
                normalized_answer=norm_ans,
                is_valid=is_valid,
                timed_out=timed_out,
                predicted_rarity=score_res.predicted_rarity,
                net_lift_km=score_res.net_lift_km,
                cumulative_altitude_km=score_res.new_altitude_km,
            )
        )
        if completed_now:
            await self.events.publish(
                make_climb_completed_event(
                    climb_id=climb.id,
                    player_id=player.id,
                    day_date=target_day.isoformat(),
                    scoring_version=score_res.scoring_version,
                    base_altitude_km=score_res.new_altitude_km,
                    layer_reached=score_res.layer_name,
                )
            )

        await session.refresh(player)
        await session.refresh(climb)
        return await self._build_climb_state(session, player, climb, daily_cfg)

    async def replay_day(
        self, session: AsyncSession, day_date: date, scoring_version: str
    ) -> ReplayResponse:
        """Replay immutable raw answers under any scoring version, storing full provenance."""
        engine = get_scoring_engine(scoring_version)
        daily_cfg = await get_or_create_daily_config(session, day_date)
        rule_cfg = DailyRuleConfig.model_validate(daily_cfg.config_json)
        cfg_hash = compute_config_hash(rule_cfg)
        prompts_by_id = {p.id: p for p in rule_cfg.prompts}

        climbs_q = await session.execute(select(Climb).where(Climb.day_date == day_date))
        climbs = list(climbs_q.scalars().all())
        climbs_rescored = 0
        steps_rescored = 0

        for climb in climbs:
            raw_q = await session.execute(
                select(RawAnswer)
                .where(RawAnswer.climb_id == climb.id)
                .order_by(RawAnswer.step_index.asc())
            )
            raws = list(raw_q.scalars().all())
            if not raws:
                continue

            old_scores_q = await session.execute(
                select(ComputedStepScore).where(
                    ComputedStepScore.climb_id == climb.id,
                    ComputedStepScore.scoring_version == scoring_version,
                )
            )
            for old in old_scores_q.scalars().all():
                await session.delete(old)
            old_res_q = await session.execute(
                select(ClimbResult).where(
                    ClimbResult.climb_id == climb.id,
                    ClimbResult.scoring_version == scoring_version,
                )
            )
            for old_r in old_res_q.scalars().all():
                await session.delete(old_r)
            await session.flush()

            current_alt = 0.0
            prev_valid: list[str] = []
            step_views: list[StepScoreView] = []
            last_layer_name = rule_cfg.layers[0].name

            for ra in raws:
                prompt = prompts_by_id.get(ra.prompt_id) or rule_cfg.prompts[ra.step_index]
                previous_answer = prev_valid[-1] if prev_valid else None
                if ra.is_valid and not ra.timed_out:
                    pred_rarity = await self.rarity.predict_rarity(ra.normalized_answer, prompt)
                    chain_sim, prompt_rel = await self._calibrated_similarities(
                        session, prompt, ra.normalized_answer, previous_answer
                    )
                else:
                    pred_rarity = 0.0
                    chain_sim = 0.0
                    prompt_rel = 0.0

                res = engine.score_step(
                    ScoringContext(
                        raw_answer=ra.raw_answer,
                        normalized_answer=ra.normalized_answer,
                        is_valid=ra.is_valid,
                        validation_reason=ra.validation_reason,
                        timed_out=ra.timed_out,
                        time_taken_ms=ra.time_taken_ms,
                        step_index=ra.step_index,
                        prompt=prompt,
                        previous_answer=previous_answer,
                        previous_answers=list(prev_valid),
                        predicted_rarity=pred_rarity,
                        chain_similarity=chain_sim,
                        prompt_relevance=prompt_rel,
                        current_altitude_km=current_alt,
                        daily_config=rule_cfg,
                        embedding_model=self.embedder.model_name,
                        rarity_model=self.rarity.model_name,
                        config_hash=cfg_hash,
                    )
                )
                session.add(
                    ComputedStepScore(
                        raw_answer_id=ra.id,
                        climb_id=climb.id,
                        day_date=day_date,
                        step_index=ra.step_index,
                        scoring_version=scoring_version,
                        embedding_model=self.embedder.model_name,
                        rarity_model=self.rarity.model_name,
                        config_hash=cfg_hash,
                        predicted_rarity=res.predicted_rarity,
                        chain_similarity=res.chain_similarity,
                        lift_km=res.lift_km,
                        drag_km=res.drag_km,
                        net_lift_km=res.net_lift_km,
                        cumulative_altitude_km=res.new_altitude_km,
                        layer_name=res.layer_name,
                        burned_up=res.burned_up,
                        reasons=res.reasons,
                        breakdown=res.breakdown,
                    )
                )
                current_alt = res.new_altitude_km
                last_layer_name = res.layer_name
                if ra.is_valid and not ra.timed_out:
                    prev_valid.append(ra.normalized_answer)
                steps_rescored += 1
                step_views.append(
                    StepScoreView(
                        step_index=ra.step_index,
                        prompt_id=ra.prompt_id,
                        prompt_text=prompt.prompt,
                        raw_answer=ra.raw_answer,
                        normalized_answer=ra.normalized_answer,
                        time_taken_ms=ra.time_taken_ms,
                        timed_out=ra.timed_out,
                        is_valid=ra.is_valid,
                        validation_reason=ra.validation_reason,
                        predicted_rarity=res.predicted_rarity,
                        chain_similarity=res.chain_similarity,
                        lift_km=res.lift_km,
                        drag_km=res.drag_km,
                        net_lift_km=res.net_lift_km,
                        cumulative_altitude_km=res.new_altitude_km,
                        layer_name=res.layer_name,
                        burned_up=res.burned_up,
                        reasons=res.reasons,
                        scoring_version=scoring_version,
                        embedding_model=self.embedder.model_name,
                        rarity_model=self.rarity.model_name,
                        config_hash=cfg_hash,
                    )
                )

            if climb.status == "completed":
                emoji_path = build_emoji_path(step_views, rule_cfg.layers)
                session.add(
                    ClimbResult(
                        climb_id=climb.id,
                        player_id=climb.player_id,
                        day_date=day_date,
                        scoring_version=scoring_version,
                        embedding_model=self.embedder.model_name,
                        rarity_model=self.rarity.model_name,
                        config_hash=cfg_hash,
                        base_altitude_km=current_alt,
                        midnight_bonus_km=0.0,
                        total_altitude_km=current_alt,
                        layer_reached=last_layer_name,
                        emoji_path=emoji_path,
                        midnight_bonus_revealed=False,
                        midnight_bonus_breakdown={},
                    )
                )
            climbs_rescored += 1

        await session.commit()
        return ReplayResponse(
            day_date=day_date,
            scoring_version=scoring_version,
            climbs_rescored=climbs_rescored,
            steps_rescored=steps_rescored,
        )

    async def compute_midnight_bonus(
        self, session: AsyncSession, day_date: date
    ) -> MidnightBonusRunResponse:
        """Compute crowd-based extra lift only (never a penalty) when answers proved rarer than predicted."""
        daily_cfg = await get_or_create_daily_config(session, day_date)
        rule_cfg = DailyRuleConfig.model_validate(daily_cfg.config_json)
        bonus_rules = rule_cfg.bonus_rules or {}
        multiplier = float(bonus_rules.get("surprise_rarity_multiplier", 14.0))
        max_step_bonus = float(bonus_rules.get("max_step_bonus_km", 6.0))
        min_gap = float(bonus_rules.get("min_surprise_gap", 0.05))

        raw_q = await session.execute(
            select(RawAnswer).where(
                RawAnswer.day_date == day_date,
                RawAnswer.is_valid.is_(True),
                RawAnswer.timed_out.is_(False),
            )
        )
        all_raw = list(raw_q.scalars().all())
        if not all_raw:
            return MidnightBonusRunResponse(day_date=day_date, climbs_awarded=0, total_bonus_km=0.0)

        prompt_totals: dict[str, int] = {}
        answer_counts: dict[tuple[str, str], int] = {}
        for r in all_raw:
            prompt_totals[r.prompt_id] = prompt_totals.get(r.prompt_id, 0) + 1
            key = (r.prompt_id, r.normalized_answer)
            answer_counts[key] = answer_counts.get(key, 0) + 1

        results_q = await session.execute(select(ClimbResult).where(ClimbResult.day_date == day_date))
        results = list(results_q.scalars().all())

        climbs_awarded = 0
        total_bonus_km = 0.0

        for res in results:
            scores_q = await session.execute(
                select(ComputedStepScore)
                .where(
                    ComputedStepScore.climb_id == res.climb_id,
                    ComputedStepScore.scoring_version == res.scoring_version,
                )
                .order_by(ComputedStepScore.step_index.asc())
            )
            step_scores = list(scores_q.scalars().all())
            raw_by_id = {r.id: r for r in all_raw if r.climb_id == res.climb_id}

            climb_bonus = 0.0
            per_step_notes: list[dict] = []
            for sc in step_scores:
                ra = raw_by_id.get(sc.raw_answer_id)
                if ra is None:
                    continue
                tot = prompt_totals.get(ra.prompt_id, 1)
                cnt = answer_counts.get((ra.prompt_id, ra.normalized_answer), 1)
                actual_rarity = empirical_rarity_from_counts(cnt, tot)
                gap = actual_rarity - sc.predicted_rarity
                if gap > min_gap:
                    step_bonus = min(max_step_bonus, round(gap * multiplier, 2))
                    if step_bonus > 0:
                        climb_bonus += step_bonus
                        per_step_notes.append(
                            {
                                "step": ra.step_index + 1,
                                "answer": ra.normalized_answer,
                                "predicted_rarity": sc.predicted_rarity,
                                "actual_rarity": actual_rarity,
                                "bonus_km": step_bonus,
                            }
                        )

            climb_bonus = round(max(0.0, climb_bonus), 2)
            capped_total = min(
                rule_cfg.max_altitude_km, round(res.base_altitude_km + climb_bonus, 2)
            )
            res.midnight_bonus_km = round(max(0.0, capped_total - res.base_altitude_km), 2)
            res.total_altitude_km = capped_total
            res.layer_reached = resolve_layer(res.total_altitude_km, rule_cfg.layers).name
            res.midnight_bonus_breakdown = {"steps": per_step_notes}
            if res.midnight_bonus_km > 0:
                climbs_awarded += 1
                total_bonus_km += res.midnight_bonus_km

        await session.commit()
        await self.events.publish(
            make_midnight_bonus_event(
                day_date=day_date.isoformat(),
                climbs_awarded=climbs_awarded,
                total_bonus_km=round(total_bonus_km, 2),
            )
        )
        return MidnightBonusRunResponse(
            day_date=day_date,
            climbs_awarded=climbs_awarded,
            total_bonus_km=round(total_bonus_km, 2),
        )


def register_event_subscribers(
    event_bus: EventBus,
    session_factory: async_sessionmaker[AsyncSession],
    state_store: LiveStateStore,
) -> None:
    """Independent event consumers for live counts, rarity model error, and audit logs."""

    async def on_answer_live_counts(event: DomainEvent) -> None:
        p = event.payload
        if not p.get("is_valid") or p.get("timed_out"):
            return
        await state_store.increment_answer_count(
            p["day_date"], p["prompt_id"], p["normalized_answer"]
        )

    async def on_answer_rarity_observation(event: DomainEvent) -> None:
        p = event.payload
        if not p.get("is_valid") or p.get("timed_out"):
            return
        day = date.fromisoformat(p["day_date"])
        prompt_id = p["prompt_id"]
        norm = p["normalized_answer"]
        pred = float(p["predicted_rarity"])

        async with session_factory() as session:
            all_q = await session.execute(
                select(RarityObservation).where(
                    RarityObservation.day_date == day,
                    RarityObservation.prompt_id == prompt_id,
                )
            )
            rows = list(all_q.scalars().all())
            target = next((r for r in rows if r.normalized_answer == norm), None)
            new_total = sum(r.actual_count for r in rows) + 1

            if target is None:
                target = RarityObservation(
                    day_date=day,
                    prompt_id=prompt_id,
                    normalized_answer=norm,
                    predicted_rarity=pred,
                    actual_count=1,
                    total_submissions=new_total,
                    actual_rarity=empirical_rarity_from_counts(1, new_total),
                    abs_error=0.0,
                )
                target.abs_error = round(abs(target.actual_rarity - target.predicted_rarity), 4)
                session.add(target)
                rows.append(target)
            else:
                target.actual_count += 1

            for r in rows:
                r.total_submissions = new_total
                r.actual_rarity = empirical_rarity_from_counts(r.actual_count, new_total)
                r.abs_error = round(abs(r.actual_rarity - r.predicted_rarity), 4)

            await session.commit()

    async def on_any_event_log(event: DomainEvent) -> None:
        async with session_factory() as session:
            session.add(EventLog(event_type=event.event_type, payload=event.payload))
            await session.commit()

    event_bus.subscribe("answer.submitted", on_answer_live_counts)
    event_bus.subscribe("answer.submitted", on_answer_rarity_observation)
    event_bus.subscribe("*", on_any_event_log)
