from dataclasses import dataclass
from typing import Protocol

from app.schemas import PromptConfig


@dataclass(frozen=True)
class ValidationVerdict:
    normalized_answer: str
    is_valid: bool
    reason: str
    source: str  # "rules" | "candidate_set" | "fuzzy_candidate" | "centroid" | "llm" | "cache"
    corrected_from: str | None = None


class EmbeddingProvider(Protocol):
    model_name: str
    dim: int

    async def embed(self, text: str) -> list[float]:
        ...

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        ...


class RarityPredictor(Protocol):
    model_name: str

    async def predict_rarity(
        self,
        normalized_answer: str,
        prompt: PromptConfig | None = None,
        *,
        empirical_prior: float | None = None,
    ) -> float:
        """Return predicted prompt-conditioned rarity in [0.0, 1.0] where 1.0 is rarest."""
        ...


class AnswerValidator(Protocol):
    async def validate(
        self,
        raw_answer: str,
        prompt: PromptConfig,
        previous_answers: list[str],
    ) -> ValidationVerdict:
        ...
