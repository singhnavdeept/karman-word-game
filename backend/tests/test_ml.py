import pytest

from app.ml.canonicalize import canonicalize_answer, fuzzy_match_candidate
from app.ml.embeddings import SemanticHashEmbeddingProvider, cosine_similarity, percentile_rank
from app.ml.rarity import (
    PromptConditionedRarityPredictor,
    WordFreqRarityPredictor,
    empirical_rarity_from_counts,
)
from app.ml.validation import HybridAnswerValidator
from app.schemas import CandidateEntry, PromptConfig
from app.state.redis_store import InMemoryStateStore


def _glass_prompt() -> PromptConfig:
    return PromptConfig(
        id="p_glass",
        prompt="Something made of glass or light",
        category="optics",
        anchor_word="prism",
        candidates=[
            CandidateEntry(word="mirror", prior_likelihood=0.90),
            CandidateEntry(word="prism", prior_likelihood=0.72),
            CandidateEntry(word="refraction", prior_likelihood=0.32),
            CandidateEntry(word="alpenglow", prior_likelihood=0.12),
        ],
    )


def _fruit_prompt() -> PromptConfig:
    return PromptConfig(
        id="p_fruit",
        prompt="A tropical fruit",
        category="food",
        anchor_word="mango",
        candidates=[
            CandidateEntry(word="banana", prior_likelihood=0.92),
            CandidateEntry(word="strawberry", prior_likelihood=0.75),
            CandidateEntry(word="yuzu", prior_likelihood=0.14),
        ],
    )


def test_canonicalize_and_fuzzy_match():
    assert canonicalize_answer("  Apples ") == "apple"
    assert canonicalize_answer("Colour") == "color"
    assert canonicalize_answer("Glass") == "glass"
    assert fuzzy_match_candidate("strawbery", ["banana", "strawberry", "yuzu"]) == "strawberry"


@pytest.mark.asyncio
async def test_rarity_predictor_fails_closed_and_uses_prompt_prior():
    wf = WordFreqRarityPredictor()
    assert await wf.predict_rarity("flargle") == 0.0
    assert await wf.predict_rarity("water") < await wf.predict_rarity("astrolabe")

    pc = PromptConditionedRarityPredictor()
    glass_p = _glass_prompt()
    # "mirror" has high prompt prior (0.90) -> low prompt rarity; "alpenglow" is rare
    assert await pc.predict_rarity("mirror", glass_p) < await pc.predict_rarity("alpenglow", glass_p)
    assert empirical_rarity_from_counts(1, 10) == 0.9


@pytest.mark.asyncio
async def test_embeddings_similarity_and_percentile():
    embedder = SemanticHashEmbeddingProvider()
    v_aurora = await embedder.embed("aurora")
    v_comet = await embedder.embed("comet")
    v_spoon = await embedder.embed("spoon")

    assert len(v_aurora) == 384
    assert cosine_similarity(v_aurora, v_comet) > cosine_similarity(v_aurora, v_spoon)
    assert percentile_rank(0.5, [0.1, 0.2, 0.4, 0.6]) == 0.75


@pytest.mark.asyncio
async def test_validator_relevance_prompt_cache_fuzzy_and_fail_closed():
    store = InMemoryStateStore()
    embedder = SemanticHashEmbeddingProvider()
    validator = HybridAnswerValidator(store, embedder)
    glass_p = _glass_prompt()
    fruit_p = _fruit_prompt()

    # Unknown nonsense word fails closed (never passes)
    gibberish = await validator.validate("flargle", glass_p, [])
    assert gibberish.is_valid is False

    # Off-topic real word rejected on glass prompt, yet accepted on fruit prompt (prompt-scoped cache!)
    off_topic = await validator.validate("banana", glass_p, [])
    assert off_topic.is_valid is False

    on_topic = await validator.validate("banana", fruit_p, [])
    assert on_topic.is_valid is True

    # Fuzzy typo auto-corrected
    typo = await validator.validate("strawbery", fruit_p, [])
    assert typo.is_valid is True
    assert typo.normalized_answer == "strawberry"
    assert typo.source == "fuzzy_candidate"

    # Canonicalized duplicate check ("apples" after "apple")
    dup = await validator.validate("apples", fruit_p, ["apple"])
    assert dup.is_valid is False
