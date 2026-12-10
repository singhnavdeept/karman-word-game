import math
import re

from wordfreq import zipf_frequency

from app.ml.canonicalize import canonicalize_answer
from app.ml.interfaces import RarityPredictor
from app.schemas import PromptConfig


class WordFreqRarityPredictor:
    """Frequency baseline using Zipf scale (0..8) mapped to predicted rarity in [0, 1].

    Fails closed for unknown words (zipf <= 0.0 -> 0.0 rarity lift).
    """

    model_name = "wordfreq-zipf-v2"

    async def predict_rarity(
        self,
        normalized_answer: str,
        prompt: PromptConfig | None = None,
        *,
        empirical_prior: float | None = None,
    ) -> float:
        tokens = [t for t in re.split(r"\s+", normalized_answer.strip().lower()) if t]
        if not tokens:
            return 0.0

        zipfs = [zipf_frequency(tok, "en") for tok in tokens]
        # Fail closed if any token is completely unknown to English frequency data
        if any(z <= 0.0 for z in zipfs):
            return 0.0

        effective_zipf = sum(zipfs) / len(zipfs)
        if len(tokens) > 1:
            effective_zipf = max(0.5, effective_zipf - 0.55)

        rarity = 1.0 / (1.0 + math.exp(1.15 * (effective_zipf - 4.35)))
        return round(max(0.05, min(0.98, rarity)), 4)


class PromptConditionedRarityPredictor:
    """Prompt-conditioned rarity model blending offline candidate likelihood priors,
    English Zipf frequency, and optional empirical feedback from past prompts."""

    model_name = "prompt-conditioned-v2"

    def __init__(self) -> None:
        self._wf = WordFreqRarityPredictor()

    async def predict_rarity(
        self,
        normalized_answer: str,
        prompt: PromptConfig | None = None,
        *,
        empirical_prior: float | None = None,
    ) -> float:
        canon = canonicalize_answer(normalized_answer)
        wf_rarity = await self._wf.predict_rarity(canon, prompt)

        prompt_rarity: float | None = None
        if prompt is not None and prompt.candidates:
            for cand in prompt.candidates:
                if canonicalize_answer(cand.word) == canon:
                    # High candidate likelihood (e.g. 0.90) -> low prompt rarity (0.10)
                    prompt_rarity = max(0.02, min(0.98, 1.0 - cand.prior_likelihood))
                    break

        if prompt_rarity is not None:
            # Blend prompt-specific likelihood with general English frequency
            base_pred = (0.68 * prompt_rarity) + (0.32 * wf_rarity)
        else:
            # Known dictionary word not in top curated candidates: gently rare, never 0.88 exploit
            base_pred = wf_rarity

        if empirical_prior is not None:
            base_pred = (0.60 * base_pred) + (0.40 * empirical_prior)

        return round(max(0.0, min(0.98, base_pred)), 4)


def empirical_rarity_from_counts(actual_count: int, total_submissions: int) -> float:
    """Convert observed submission share into a rarity score in [0, 1]."""
    if total_submissions <= 0 or actual_count <= 0:
        return 1.0
    share = actual_count / total_submissions
    return round(max(0.0, min(1.0, 1.0 - share)), 4)


def build_rarity_predictor(backend: str = "prompt_conditioned") -> RarityPredictor:
    if backend == "wordfreq":
        return WordFreqRarityPredictor()
    return PromptConditionedRarityPredictor()
