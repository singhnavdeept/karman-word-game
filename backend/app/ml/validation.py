import re

import httpx
from wordfreq import zipf_frequency

from app.ml.canonicalize import canonicalize_answer, fuzzy_match_candidate
from app.ml.embeddings import PromptCalibrationIndex, cosine_similarity, percentile_rank
from app.ml.interfaces import AnswerValidator, EmbeddingProvider, ValidationVerdict
from app.schemas import PromptConfig
from app.state.redis_store import LiveStateStore

_KEYBOARD_MASH_RE = re.compile(r"(.)\1{2,}|^(asdf|qwer|zxcv|hjkl)+$", re.IGNORECASE)


class HybridAnswerValidator:
    """Validates realness AND prompt relevance via:
    canonicalize -> rules -> prompt-scoped cache -> candidate set -> fuzzy match
    -> wordfreq + candidate-centroid relevance -> optional LLM prompt judge (fail closed).
    """

    def __init__(
        self,
        state_store: LiveStateStore,
        embedder: EmbeddingProvider,
        calibration: PromptCalibrationIndex | None = None,
        llm_endpoint: str = "",
        llm_api_key: str = "",
        llm_model: str = "gpt-4o-mini",
        min_relevance_percentile: float = 0.10,
    ) -> None:
        self._state = state_store
        self._embedder = embedder
        self._calibration = calibration or PromptCalibrationIndex(embedder)
        self._llm_endpoint = llm_endpoint.strip()
        self._llm_api_key = llm_api_key.strip()
        self._llm_model = llm_model
        self._min_relevance_percentile = min_relevance_percentile

    async def validate(
        self,
        raw_answer: str,
        prompt: PromptConfig,
        previous_answers: list[str],
    ) -> ValidationVerdict:
        canon = canonicalize_answer(raw_answer)
        if not canon:
            return ValidationVerdict(canon, False, "Empty answer.", "rules")
        if len(canon) < 2:
            return ValidationVerdict(canon, False, "Answer must be at least 2 characters.", "rules")
        if len(canon) > 64:
            return ValidationVerdict(canon, False, "Answer is too long.", "rules")
        if canon.isdigit():
            return ValidationVerdict(canon, False, "Numbers alone are not allowed.", "rules")

        tokens = canon.split()
        if len(tokens) > 4:
            return ValidationVerdict(canon, False, "Keep answers concise (1 to 4 words).", "rules")
        if any(_KEYBOARD_MASH_RE.search(t) for t in tokens):
            return ValidationVerdict(
                canon, False, "Looks like repeated characters or keyboard mash.", "rules"
            )

        prev_canon = {canonicalize_answer(p) for p in previous_answers}
        if canon in prev_canon:
            return ValidationVerdict(canon, False, "You already used that answer in this climb.", "rules")

        # 1. Exact or fuzzy match against precomputed prompt candidate set
        cand_map = {
            canonicalize_answer(c.word): canonicalize_answer(c.word)
            for c in prompt.candidates
            if canonicalize_answer(c.word)
        }
        if canon in cand_map:
            return ValidationVerdict(canon, True, "Matched prompt candidate set.", "candidate_set")

        fuzzy_hit = fuzzy_match_candidate(canon, list(cand_map.keys()))
        if fuzzy_hit is not None:
            if fuzzy_hit in prev_canon:
                return ValidationVerdict(
                    fuzzy_hit, False, "You already used that answer in this climb.", "rules"
                )
            return ValidationVerdict(
                normalized_answer=fuzzy_hit,
                is_valid=True,
                reason=f"Auto-corrected typo '{canon}' -> '{fuzzy_hit}'.",
                source="fuzzy_candidate",
                corrected_from=canon,
            )

        # 2. Prompt-scoped cache lookup (fixes cross-prompt cache pollution bug)
        cache_key = f"v2:{prompt.id}:{canon}"
        cached = await self._state.get_cached_verdict(cache_key)
        if cached is not None:
            return ValidationVerdict(
                normalized_answer=canon,
                is_valid=bool(cached["is_valid"]),
                reason=str(cached["reason"]),
                source="cache",
            )

        # 3. Realness check via wordfreq
        zipfs = [zipf_frequency(t, "en") for t in tokens]
        is_known_english = all(z >= 1.2 for z in zipfs)

        if is_known_english:
            # Check semantic relevance against the centroid of the prompt's candidate answers
            profile = await self._calibration.get_profile(prompt)
            ans_vec = await self._embedder.embed(canon)
            raw_cos = cosine_similarity(ans_vec, profile.centroid)
            rel_pct = percentile_rank(raw_cos, profile.centroid_cosines)

            if rel_pct >= self._min_relevance_percentile:
                verdict = ValidationVerdict(
                    canon,
                    True,
                    f"Real word & relevant to prompt ({rel_pct * 100:.0f}th pct).",
                    "centroid",
                )
                await self._state.set_cached_verdict(
                    cache_key, {"is_valid": True, "reason": verdict.reason}
                )
                return verdict

            # Low centroid similarity: ask LLM prompt judge if configured, else reject off-topic
            if self._llm_endpoint and self._llm_api_key:
                llm_verdict = await self._validate_with_llm(canon, prompt.prompt)
                if llm_verdict is not None:
                    await self._state.set_cached_verdict(
                        cache_key,
                        {"is_valid": llm_verdict.is_valid, "reason": llm_verdict.reason},
                    )
                    return llm_verdict

            verdict = ValidationVerdict(
                canon,
                False,
                f"Off-topic for prompt (relevance {rel_pct * 100:.0f}th pct).",
                "centroid",
            )
            await self._state.set_cached_verdict(
                cache_key, {"is_valid": False, "reason": verdict.reason}
            )
            return verdict

        # 4. Unknown word (not in candidate set or wordfreq): ask LLM judge if configured, else FAIL CLOSED
        if self._llm_endpoint and self._llm_api_key:
            llm_verdict = await self._validate_with_llm(canon, prompt.prompt)
            if llm_verdict is not None:
                await self._state.set_cached_verdict(
                    cache_key, {"is_valid": llm_verdict.is_valid, "reason": llm_verdict.reason}
                )
                return llm_verdict

        verdict = ValidationVerdict(
            canon,
            False,
            "Unrecognized word (not in dictionary or prompt candidates).",
            "rules",
        )
        await self._state.set_cached_verdict(
            cache_key, {"is_valid": False, "reason": verdict.reason}
        )
        return verdict

    async def _validate_with_llm(self, norm: str, prompt_text: str) -> ValidationVerdict | None:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.post(
                    self._llm_endpoint,
                    headers={"Authorization": f"Bearer {self._llm_api_key}"},
                    json={
                        "model": self._llm_model,
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    "Reply ONLY with VALID or INVALID followed by a short reason. "
                                    "Accept ONLY if the answer is a real term AND genuinely fits the prompt."
                                ),
                            },
                            {
                                "role": "user",
                                "content": f"Prompt: {prompt_text}\nPlayer answer: {norm}",
                            },
                        ],
                        "max_tokens": 35,
                        "temperature": 0,
                    },
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"].strip()
                is_valid = content.upper().startswith("VALID")
                return ValidationVerdict(norm, is_valid, content[:120], "llm")
        except (httpx.HTTPError, KeyError, ValueError):
            return None


def build_answer_validator(
    state_store: LiveStateStore,
    embedder: EmbeddingProvider,
    calibration: PromptCalibrationIndex | None = None,
    llm_endpoint: str = "",
    llm_api_key: str = "",
    llm_model: str = "gpt-4o-mini",
) -> AnswerValidator:
    return HybridAnswerValidator(
        state_store=state_store,
        embedder=embedder,
        calibration=calibration,
        llm_endpoint=llm_endpoint,
        llm_api_key=llm_api_key,
        llm_model=llm_model,
    )
