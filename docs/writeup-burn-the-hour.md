# Building Kármán: Why Every Daily Word Game Needs an Escape Hatch From Trivia

*Drafted in Burn The Hour style — ready to publish once you plug in your Wordle group's first week of real numbers.*

---

## The Problem

Most daily games test one of two things: **luck inside a narrow grid** (Wordle) or **recall of trivia facts** (Connections, Trivia). Once a group finishes today's puzzle, everyone has converged on the exact same answer — which also means a single screenshot spoils the whole game.

I wanted a daily game that measures **creative association** instead of memorized trivia:

> Climb from the ground (0 km) to the edge of space (100 km, the Kármán line) across 7 prompts, 25 seconds each, by giving answers that are both **rare** and **connected** to your own previous answer.

Because your lift depends on *your* chain, two players can both break 100 km with completely different paths. And because the share card only prints altitude, layer reached, and a 7-emoji trajectory, it is spoiler-free by construction.

---

## The Build (v1)

I intentionally resisted building microservices, custom ML training pipelines, or social graphs. Everything in v1 fits inside a **FastAPI modular monolith** with **Postgres + pgvector**, **Redis**, an **ARQ worker**, and a thin **React** client.

Five architectural bets shaped the codebase:

1. **Raw facts are sacred (`raw_answers`); scores are disposable.**
   I knew on Day 1 that our first rarity curve and chain weights would be wrong. Every submission is stored as an immutable raw record first. Scores live in `computed_step_scores` tagged with `scoring_v1` or `scoring_v2`. Re-scoring yesterday's climbs takes one command.

2. **Scoring is a pluggable contract.**
   `scoring_v1` adds rarity lift + chain similarity + live crowd drag. `scoring_v2` multiplies them (`sqrt(rarity * chain_similarity)`) so neither extreme rarity nor lazy chaining carries alone. Both implement the same interface.

3. **Rules live in per-day JSON config, not code.**
   The 5 sky layers — Troposphere, Stratosphere, Mesosphere, Thermosphere, and the Kármán Line — each stack one rule (minimum chain link, thermal burn-up on common words, specificity in thin air, escape velocity surge). Tuning the burn-up threshold doesn't require a deploy.

4. **Events decouple submission from telemetry.**
   Submitting an answer emits `answer.submitted` on an internal bus. Redis live counts, rarity error tracking, and audit logs subscribe independently.

5. **ML sits behind narrow interfaces.**
   v1 starts with a `wordfreq` Zipf baseline for rarity and 384-d embeddings stored in `pgvector`. Every day, `rarity_observations` logs predicted rarity vs. actual empirical share so we can measure MAE/RMSE before ever training a custom model.

---

## Real User Numbers (Wordle Group Beta — Fill After Week 1)

| Metric | Target / Observation | Notes |
| --- | --- | --- |
| Daily Players | _TBD (e.g. 12 in Wordle group)_ | Tracked via `/api/metrics/overview` |
| Completion Rate | _TBD%_ | Completed 7/7 prompts vs. started |
| Day-3 Return Rate | _TBD%_ | Cohort retention from first climb |
| Day-7 Return Rate | _TBD%_ | Cohort retention from first climb |
| Rarity Prediction MAE | _TBD_ | `wordfreq` baseline vs. actual picks |
| Midnight Bonus Triggered | _TBD% of climbs_ | Extra lift only; never a penalty |

---

## What I Learned

- **25 seconds changes how people write.** *(Update with observations from your group: did people panic-type common words in the Mesosphere and burn up, or take risks?)*
- **Where the `wordfreq` baseline was wrong.** *(Pull top 5 rows from the "Largest Rarity Prediction Errors" table on `/metrics` — e.g., words that are rare in general English corpora but obvious for a specific prompt.)*
- **What `scoring_v2` replay revealed.** *(Compare average altitude and Kármán Line reach rate when replaying Day 1–3 raw answers under `scoring_v2`.)*
