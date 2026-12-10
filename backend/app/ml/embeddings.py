import asyncio
import hashlib
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from app.ml.canonicalize import canonicalize_answer
from app.ml.interfaces import EmbeddingProvider
from app.schemas import PromptConfig

# Lightweight semantic concept seeds used ONLY by the hash fallback for unit tests.
_CONCEPT_CLUSTERS: dict[str, set[str]] = {
    "sky_space": {
        "sky", "cloud", "star", "moon", "sun", "orbit", "space", "cosmos", "comet", "meteor",
        "aurora", "nebula", "planet", "galaxy", "rocket", "capsule", "vacuum", "ozone", "wind",
        "stratosphere", "thermosphere", "altitude", "horizon", "zenith", "eclipse", "gravity",
        "telescope", "satellite", "voyager", "launch", "flight", "wing", "feather", "kite",
        "polaris", "alpenglow", "stardust", "cirrus", "corona", "pulsar", "lagrange",
    },
    "water_ice": {
        "ocean", "sea", "river", "rain", "mist", "fog", "cloud", "glacier", "ice", "frost",
        "snow", "wave", "tide", "brook", "stream", "lake", "vapor", "steam", "dew", "petrichor",
        "monsoon", "coral", "whale", "ship", "anchor", "compass", "harbor", "lighthouse",
        "caravel", "galleon", "sailboat", "submarine", "permafrost", "fjord", "estuary",
    },
    "fire_light": {
        "fire", "flame", "spark", "ember", "ash", "smoke", "sun", "light", "lantern", "beacon",
        "candle", "torch", "prism", "rainbow", "laser", "glow", "radiance", "dawn", "dusk",
        "alpenglow", "volcano", "lava", "heat", "plasma", "lightning", "thunder", "refraction",
        "mirror", "lens", "crystal", "glass", "kaleidoscope", "hologram", "flare",
    },
    "earth_nature": {
        "mountain", "peak", "summit", "forest", "tree", "leaf", "root", "moss", "stone", "rock",
        "canyon", "valley", "desert", "dune", "sand", "clay", "fossil", "crystal", "quartz",
        "seed", "bloom", "pollen", "meadow", "fern", "pine", "cedar", "amber", "obsidian",
        "monolith", "cairn", "lodestone", "geode", "opal", "emerald",
    },
    "time_memory": {
        "clock", "hour", "minute", "pendulum", "hourglass", "sundial", "calendar", "echo",
        "memory", "nostalgia", "relic", "artifact", "museum", "archive", "history", "journal",
        "letter", "ink", "parchment", "scroll", "map", "astrolabe", "sextant", "pyramid",
        "monument", "obelisk",
    },
    "sound_music": {
        "music", "song", "melody", "chord", "harmony", "note", "piano", "violin", "cello",
        "drum", "bell", "chime", "echo", "whisper", "silence", "rhythm", "tempo", "resonance",
        "sonata", "radio", "signal", "frequency", "squall", "tempest", "rumble",
    },
    "craft_mind": {
        "glass", "mirror", "lens", "thread", "loom", "fabric", "silk", "needle", "bridge",
        "arch", "tower", "key", "lock", "puzzle", "riddle", "cipher", "code", "dream",
        "thought", "idea", "spark", "story", "myth", "poem", "cathedral", "book",
    },
}


def cosine_similarity(vec_a: Iterable[float], vec_b: Iterable[float]) -> float:
    """Raw cosine similarity clamped to [0.0, 1.0] (no (c+1)/2 compression)."""
    a = np.asarray(list(vec_a), dtype=np.float32)
    b = np.asarray(list(vec_b), dtype=np.float32)
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    sim = float(np.dot(a, b) / (norm_a * norm_b))
    return max(0.0, min(1.0, sim))


def compute_centroid(vectors: list[list[float]]) -> list[float]:
    if not vectors:
        return []
    mat = np.asarray(vectors, dtype=np.float32)
    mean = np.mean(mat, axis=0)
    norm = float(np.linalg.norm(mean))
    if norm > 0.0:
        mean /= norm
    return [float(x) for x in mean.tolist()]


def percentile_rank(value: float, reference_scores: list[float]) -> float:
    """Convert raw cosine into a per-prompt percentile in [0.0, 1.0]."""
    if not reference_scores:
        return max(0.0, min(1.0, value))
    below_or_eq = sum(1 for s in reference_scores if s <= value)
    return round(below_or_eq / len(reference_scores), 4)


@dataclass
class PromptEmbeddingProfile:
    centroid: list[float]
    centroid_cosines: list[float]
    pairwise_cosines: list[float]


class PromptCalibrationIndex:
    """Caches candidate centroids and empirical cosine distributions per prompt."""

    def __init__(self, embedder: EmbeddingProvider) -> None:
        self._embedder = embedder
        self._profiles: dict[str, PromptEmbeddingProfile] = {}

    async def get_profile(self, prompt: PromptConfig) -> PromptEmbeddingProfile:
        cand_words = sorted(
            {canonicalize_answer(c.word) for c in prompt.candidates if canonicalize_answer(c.word)}
        )
        key_src = f"{self._embedder.model_name}:{prompt.id}:{','.join(cand_words)}"
        cache_key = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:20]
        if cache_key in self._profiles:
            return self._profiles[cache_key]

        if not cand_words:
            # Fallback to anchor or prompt keywords if no candidate list exists
            fallback_vec = await self._embedder.embed(prompt.anchor_word or prompt.prompt)
            prof = PromptEmbeddingProfile(
                centroid=fallback_vec,
                centroid_cosines=[0.2, 0.35, 0.5, 0.65],
                pairwise_cosines=[0.1, 0.25, 0.4, 0.55, 0.75],
            )
            self._profiles[cache_key] = prof
            return prof

        vecs = await self._embedder.embed_batch(cand_words)
        centroid = compute_centroid(vecs)
        centroid_cosines = sorted(cosine_similarity(v, centroid) for v in vecs)

        pairwise: list[float] = []
        for i in range(len(vecs)):
            for j in range(i + 1, len(vecs)):
                pairwise.append(cosine_similarity(vecs[i], vecs[j]))
        pairwise.sort()

        prof = PromptEmbeddingProfile(
            centroid=centroid,
            centroid_cosines=centroid_cosines,
            pairwise_cosines=pairwise or centroid_cosines,
        )
        self._profiles[cache_key] = prof
        return prof


class SemanticHashEmbeddingProvider:
    """Fast deterministic 384-dim embedder reserved for unit tests and offline fallback."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim
        self.model_name = "semantic-hash-384-v1"

    def _add_feature(self, vec: np.ndarray, feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % self.dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    async def embed(self, text: str) -> list[float]:
        vec = np.zeros(self.dim, dtype=np.float32)
        cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower()).strip()
        tokens = [t for t in cleaned.split() if t]
        if not tokens:
            return vec.tolist()

        for tok in tokens:
            self._add_feature(vec, f"tok:{tok}", 2.0)
            stem = tok[:5] if len(tok) > 5 else tok
            self._add_feature(vec, f"stem:{stem}", 1.2)
            padded = f"^{tok}$"
            for n in (3, 4):
                for i in range(max(0, len(padded) - n + 1)):
                    self._add_feature(vec, f"ng{n}:{padded[i:i+n]}", 0.55)
            for cluster_name, words in _CONCEPT_CLUSTERS.items():
                if tok in words or any(tok.startswith(w[:4]) and len(w) >= 4 for w in words):
                    self._add_feature(vec, f"cluster:{cluster_name}", 2.4)

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return [round(float(x), 6) for x in vec.tolist()]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed(t) for t in texts]


class SentenceTransformerEmbeddingProvider:
    """Default pretrained MiniLM provider with graceful hash fallback if wheel absent."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2", dim: int = 384):
        self.model_name = model_name
        self.dim = dim
        self._model = None
        self._fallback = SemanticHashEmbeddingProvider(dim=dim)

    def _load(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
            except (ImportError, OSError, RuntimeError):
                self._model = False
        return self._model

    async def embed(self, text: str) -> list[float]:
        model = await asyncio.to_thread(self._load)
        if not model:
            return await self._fallback.embed(text)
        arr = await asyncio.to_thread(model.encode, text, normalize_embeddings=True)
        vec = [float(x) for x in arr.tolist()]
        if len(vec) != self.dim:
            if len(vec) > self.dim:
                vec = vec[: self.dim]
            else:
                vec = vec + [0.0] * (self.dim - len(vec))
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vec = [v / norm for v in vec]
        return vec

    def _encode_batch_sync(self, texts: list[str]) -> list[list[float]] | None:
        model = self._load()
        if not model:
            return None
        arr = model.encode(texts, normalize_embeddings=True)
        out: list[list[float]] = []
        for row in arr.tolist():
            vec = [float(x) for x in row]
            if len(vec) != self.dim:
                vec = vec[: self.dim] if len(vec) > self.dim else vec + [0.0] * (self.dim - len(vec))
                norm = math.sqrt(sum(v * v for v in vec)) or 1.0
                vec = [v / norm for v in vec]
            out.append(vec)
        return out

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        encoded = await asyncio.to_thread(self._encode_batch_sync, texts)
        if encoded is not None:
            return encoded
        return await self._fallback.embed_batch(texts)


def build_embedding_provider(backend: str, model_name: str, dim: int) -> EmbeddingProvider:
    if backend == "sentence_transformer":
        return SentenceTransformerEmbeddingProvider(model_name=model_name, dim=dim)
    return SemanticHashEmbeddingProvider(dim=dim)
