# Kármán

> Climb from the ground to the edge of space (`0 -> 120 km`, passing the Kármán line at `100 km`) by giving answers that are both **rare and connected**.

Kármán is a daily 7-prompt creative-association game. Every player gets the same 7 prompts with a 25-second server-enforced timer per prompt, but because every answer chain is different, there is no single answer to copy.

---

## Architecture

Kármán is built as a **FastAPI modular monolith** backed by **PostgreSQL + pgvector**, **Redis**, an **ARQ background worker**, and a thin **React + TypeScript** client over a procedural scrolling sky-to-space canvas and analog side altimeter.

```
┌───────────────────────────┐
│   Thin Web Client (Vite)  │  All timers, validation, scoring & streaks stay server-side
└─────────────┬─────────────┘
              │ HTTP / JSON
┌─────────────▼─────────────┐
│  FastAPI Modular Monolith │
│  ├─ game/    (climb API)  │
│  ├─ scoring/ (v2 default) │
│  ├─ ml/      (embed/rare) │
│  ├─ admin/   (config UI)  │
│  ├─ metrics/ (telemetry)  │
│  └─ events/  (EventBus)   │
└───────┬───────────┬───────┘
        │           │
┌───────▼───────┐ ┌─▼────────────┐
│ Postgres      │ │ Redis        │
│ + pgvector    │ │ prompt-scoped│
│ (raw_answers, │ │ verdict cache│
│  embeddings,  │ │ & rate limits│
│  provenance)  │ └──────▲───────┘
└───────▲───────┘        │
        └─────────┬──────┘
            ARQ Worker
       (midnight bonus & replay)
```

### How the 5 Design Principles Are Implemented

1. **Store raw facts, derive scores (`backend/app/models.py`, `backend/app/game/service.py`)**
   Every submission is saved first to the immutable `raw_answers` table. `computed_step_scores` and `climb_results` store derived scores along with full version provenance (`scoring_version`, `embedding_model`, `rarity_model`, `config_hash`). Re-scoring any day via `POST /api/admin/replay` replays raw answers without touching raw facts.

2. **Scoring as a pluggable module (`backend/app/scoring/`)**
   Every scoring engine implements the `ScoringEngine` protocol (`base.py`), taking a `ScoringContext` and returning a `StepScoreResult`. `scoring_v2` (default) uses prediction-only geometric synergy and a banded chain similarity curve; `scoring_v1` remains registered in `registry.py` for replay comparisons.

3. **Game rules in config, not code (`backend/app/game/config_service.py`)**
   Sky layers, timers, multipliers, burn-up thresholds, ceiling (`120 km`), candidate sets, and the 7 daily prompts live in `daily_configs.config_json` and can be edited live in the Admin tab without a deploy.

4. **Internal domain events (`backend/app/events/bus.py`)**
   Each answer submission publishes `answer.submitted` (and `climb.completed` on step 7). Independent subscribers update Redis counts, log rarity prediction error in `rarity_observations`, and persist `event_logs`.

5. **Isolated ML interfaces (`backend/app/ml/`)**
   - **Validation (`validation.py`, `canonicalize.py`)**: Canonicalizes & lemmatizes input (`"apples"` → `"apple"`, `"colour"` → `"color"`), checks prompt-scoped Redis cache (`v2:{prompt_id}:{canon}`), matches against precomputed prompt candidate sets, fuzzy-matches typos (`"strawbery"` → `"strawberry"`), verifies English realness (`wordfreq`) + candidate-centroid semantic relevance, and optionally falls back to an LLM prompt judge. Unknown words fail closed when no LLM is configured.
   - **Embeddings (`embeddings.py`)**: Defaults to `sentence-transformers/all-MiniLM-L6-v2` (`EMBEDDING_BACKEND=sentence_transformer`, with `hash` reserved for unit tests). Compares answers to the **candidate centroid** rather than the prompt sentence, and calibrates raw cosines into **per-prompt percentiles**.
   - **Rarity (`rarity.py`)**: `PromptConditionedRarityPredictor` blends offline prompt-conditioned candidate likelihoods with English Zipf frequency and historical empirical observations for similar prompts.

---

## Worked Example: Tracing One Answer End-to-End

Suppose on **Prompt 2** (*"Something made of glass or light"*), a player previously answered `"compass"` (sitting at `11.4 km` in the Troposphere) and types `"Refractions "` in `6.2s`:

1. **Canonicalization & Duplicate Check**:
   `canonicalize_answer("Refractions ")` → `"refraction"`. Confirmed not in `previous_answers` (`["compass"]`).
2. **Prompt-Scoped Validation**:
   `"refraction"` matches Prompt 2's precomputed candidate set (`source="candidate_set"`, `is_valid=True`). If it were a typo like `"refracton"`, `fuzzy_match_candidate` would map it cleanly to `"refraction"` without penalty; if it were `"banana"`, it would fail candidate-centroid relevance on this prompt while still passing a fruit prompt.
3. **Embeddings & Per-Prompt Percentiles**:
   MiniLM embeds `"refraction"` and compares it to `"compass"` (previous answer) and Prompt 2's candidate centroid. Raw cosines are mapped via `PromptCalibrationIndex` into per-prompt percentiles: e.g., `chain_similarity = 0.64` (64th percentile) and `prompt_relevance = 0.72` (72nd percentile).
4. **Banded Chain Curve**:
   `banded_chain_score(0.64)` lands right in the creative sweet spot (`0.35–0.85` percentile), yielding `chain_quality = 0.999` and `echo_drag = 0.0` (whereas near-duplicates above `0.85` trigger echo drag).
5. **Prompt-Conditioned Rarity**:
   Prompt 2's prior likelihood for `"refraction"` is `0.32` (`prompt_rarity = 0.68`) blended with `wordfreq` rarity (`~0.76`) → `predicted_rarity = 0.706`.
6. **Instant Scoring (`scoring_v2`, prediction-only)**:
   - `synergy = sqrt(0.706 * 0.999) ≈ 0.840`
   - `base_component = 12.2 * (0.13 + 1.02 * 0.840) ≈ 12.04 km`
   - `prompt_component = 12.2 * 0.15 * 0.72 ≈ 1.32 km`
   - Layer multiplier (`1.0x` at `11.4 km` Troposphere) → `lift_km = 13.36 km`, `drag_km = 0.0 km`, `net_lift_km = +13.36 km`.
   - New altitude: `11.40 + 13.36 = 24.76 km` (entering the **Stratosphere**).
   - Stored with `scoring_version="scoring_v2"`, `embedding_model`, `rarity_model`, and `config_hash`.
7. **Overnight Midnight Bonus**:
   After the day closes, the ARQ worker computes empirical rarity across all submissions; if `"refraction"` proved rarer in practice than predicted (`0.706`), the player receives extra lift only (never a penalty) the next morning.

---

## Simulation & Calibration

Run the synthetic population simulator (`400` players across common, balanced, creative, and noisy archetypes) to verify altitude balance:

```bash
cd backend
uv run python -m app.scoring.simulate
```

`scoring_v2` is tuned so the median player finishes in the **Mesosphere (`~63.8 km`)** and roughly the top tier reaches the **Kármán Line (`100–120 km`)**.

---

## Quickstart

### 1. Run Full Stack with Docker Compose
```bash
docker compose up --build
```
- Web app: `http://localhost:8080`
- API docs: `http://localhost:8000/docs`

### 2. Local Development (Backend + Frontend)
```bash
cd backend
uv sync --extra dev
uv run pytest -v
uv run uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

---

## Known Gaps

- **LLM prompt judge requires external API credentials**: When `VALIDATION_LLM_ENDPOINT` and `VALIDATION_LLM_API_KEY` are unset, out-of-vocabulary proper nouns or neologisms not present in `wordfreq` or the prompt's precomputed candidate set fail closed as invalid.
- **Offline candidate generation**: New daily prompts added via the Admin UI need curated `candidates` (and `prior_likelihood` weights) for peak centroid calibration and prompt-conditioned rarity; otherwise `PromptCalibrationIndex` falls back to the prompt's `anchor_word` and `wordfreq`.
- **Single-token / English-centric lemmatizer**: `canonicalize_answer` handles common English pluralization and UK/US spelling variants rather than full morphological lemmatization across all parts of speech.
- **Similarity across *different* past prompts**: Historical calibration in `_lookup_historical_rarity` currently matches on `prompt_id`; cross-prompt semantic transfer using `pgvector` nearest neighbors is left for post-launch iteration once real prompt history accumulates.
