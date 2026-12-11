# Kármán — System Architecture

## 1. High-Level Container & Module Topology

Kármán is structured as a **FastAPI modular monolith** paired with **PostgreSQL + pgvector**, **Redis**, an **ARQ background worker**, and a **thin React + TypeScript client** served behind Nginx. All game timers, validation, ML scoring, and streak state stay server-side.

```mermaid
flowchart LR
    Player["Player Browser\n(Vite + React + Canvas + Web Audio)"] -->|HTTP / JSON| Nginx["Nginx Reverse Proxy\n(frontend:80 -> :8080)"]
    Nginx -->|"/api/* & /health"| API["FastAPI Modular Monolith\n(backend:8000)"]

    subgraph Monolith ["FastAPI Backend Modules"]
        direction TB
        GameAPI["game/router + service\n(Pre-flight, Timer, Climb, Accounts)"]
        ML["ml/\n(Canonicalizer, Validator,\nMiniLM + Centroids, Rarity)"]
        Scoring["scoring/\n(v2 Default, v1 Legacy,\nBanded Chain, Layer Rules)"]
        AdminAPI["admin/router\n(Live Config, Replay, Bonus)"]
        MetricsAPI["metrics/router + service\n(Retention, Completion, MAE/RMSE)"]
        Bus["events/bus.py\n(Domain EventBus)"]
    end

    API --> Monolith
    GameAPI --> ML
    GameAPI --> Scoring
    GameAPI --> Bus
    AdminAPI --> GameAPI

    Monolith --> PG[("PostgreSQL 16 + pgvector\nraw_answers, embeddings,\nscores, configs, results")]
    Monolith --> Redis[("Redis 7\nverdict cache, rate limits,\nlive prompt counts")]

    Worker["ARQ Worker\n(00:05 UTC Cron + Replay Jobs)"] --> Redis
    Worker --> PG
```

---

## 2. Answer Submission & Scoring Data Flow

Every submission follows a strict **raw-facts-first, prediction-only** pipeline so scores are deterministic, fair across arrival order, and fully replayable under future scoring versions.

```mermaid
sequenceDiagram
    autonumber
    actor P as Player
    participant FE as Frontend (ClimbGame + SkyCanvas)
    participant API as FastAPI (GameService)
    participant Redis as RedisStateStore
    participant ML as ML Pipeline (Validator + MiniLM + Rarity)
    participant SC as ScoringEngine (scoring_v2)
    participant PG as Postgres + pgvector
    participant Bus as EventBus Subscribers

    P->>FE: Clicks "IGNITE & FLY ->"
    FE->>API: POST /api/game/climb/start
    API->>PG: Create Climb (step_started_at = UTC now)
    API-->>FE: Prompt 1 + 25s server timer

    P->>FE: Submits word ("afterglow")
    FE->>API: POST /api/game/climb/answer
    API->>Redis: check_rate_limit(device_id)
    API->>API: Enforce server 25s timer (+1.5s grace)

    API->>ML: canonicalize + validate(prompt, prev_answers)
    ML->>Redis: Check cache v2:{prompt_id}:{canon}
    ML->>ML: Candidate set -> fuzzy match -> wordfreq + centroid pct -> optional LLM
    ML-->>API: ValidationVerdict(is_valid, canon)

    API->>ML: MiniLM embed_batch + PromptCalibrationIndex percentiles
    API->>ML: PromptConditionedRarityPredictor (prior + wordfreq + history)
    API->>PG: Insert immutable RawAnswer + AnswerEmbedding (Vector 384)
    API->>SC: score_step(ScoringContext)
    SC-->>API: StepScoreResult(lift_km, drag_km, net_lift_km, layer)

    API->>PG: Insert ComputedStepScore (scoring_version, models, config_hash)
    API->>Bus: Publish answer.submitted (+ climb.completed on step 7)
    Bus->>Redis: Increment answer & prompt counts
    Bus->>PG: Update RarityObservation (MAE) & EventLog
    API-->>FE: Updated ClimbStateResponse
    FE->>FE: Slow-scroll SkyCanvas & AltitudeRuler + watch-dial ticks
```

---

## 3. Core Data Model & Provenance

Raw player inputs live in `raw_answers` and are never overwritten. Derived scores in `computed_step_scores` and `climb_results` store full version provenance (`scoring_version`, `embedding_model`, `rarity_model`, `config_hash`) so any past day can be replayed and compared cleanly.

```mermaid
erDiagram
    players ||--o{ climbs : "starts"
    daily_configs ||--o{ climbs : "configures"
    climbs ||--o{ raw_answers : "records immutable"
    climbs ||--o{ computed_step_scores : "derives"
    climbs ||--o{ climb_results : "summarizes"
    raw_answers ||--o{ computed_step_scores : "replayed into"

    players {
        string id PK
        string device_id UK
        string handle UK
        int current_streak
        int longest_streak
        date last_completed_day
    }
    daily_configs {
        date day_date PK
        string title
        string scoring_version
        json config_json
    }
    climbs {
        string id PK
        string player_id FK
        date day_date FK
        string status
        int current_step
        datetime step_started_at
        string active_scoring_version
    }
    raw_answers {
        string id PK
        string climb_id FK
        int step_index
        string prompt_id
        string raw_answer
        string normalized_answer
        int time_taken_ms
        bool is_valid
        bool timed_out
    }
    computed_step_scores {
        string id PK
        string raw_answer_id FK
        string scoring_version
        string embedding_model
        string rarity_model
        string config_hash
        float predicted_rarity
        float chain_similarity
        float net_lift_km
        float cumulative_altitude_km
    }
    climb_results {
        string id PK
        string climb_id FK
        string scoring_version
        string embedding_model
        string rarity_model
        string config_hash
        float base_altitude_km
        float midnight_bonus_km
        float total_altitude_km
        string layer_reached
    }
```

---

## 4. Infrastructure & Deployment (`docker-compose.yml` & `infra/`)

- **Local / Single-Host (`docker-compose.yml`)**:
  - `frontend`: Nginx (`:8080 -> :80`) serving the Vite React bundle and dynamically resolving Docker DNS (`127.0.0.11`) to proxy `/api/*` and `/health` to `backend:8000`.
  - `backend`: FastAPI + Uvicorn (`:8000`), pre-baked with `sentence-transformers/all-MiniLM-L6-v2` (`HF_HOME=/opt/hf_cache`) and running Alembic migrations (`0001_initial`, `0002_provenance_columns`) on startup.
  - `worker`: ARQ worker running `WorkerSettings` (`00:05 UTC` cron for `run_midnight_bonus_job`, plus on-demand `run_replay_job`).
  - `postgres`: `pgvector/pgvector:pg16` (`:5432`).
  - `redis`: `redis:7-alpine` (`:6379`).
- **AWS OpenTofu (`infra/main.tf`)**:
  - Provisions VPC with public/private subnets across 2 AZs, security groups (`alb` -> `app` -> `data`), RDS PostgreSQL 16, ElastiCache Redis 7, ECR repositories (`karman-backend`, `karman-frontend`), ECS cluster, and Application Load Balancer.
- **CI Pipeline (`.github/workflows/ci.yml`)**:
  - Runs `ruff check`, `pytest -v`, frontend `npm run build` (`tsc -b && vite build`), and `docker compose config -q`.
