from app.scoring.base import ScoringEngine
from app.scoring.v1 import ScoringEngineV1
from app.scoring.v2 import ScoringEngineV2

_ENGINES: dict[str, ScoringEngine] = {
    ScoringEngineV1.version: ScoringEngineV1(),
    ScoringEngineV2.version: ScoringEngineV2(),
}


def get_scoring_engine(version: str) -> ScoringEngine:
    if version not in _ENGINES:
        raise ValueError(f"Unknown scoring version: {version}. Available: {sorted(_ENGINES)}")
    return _ENGINES[version]


def list_scoring_versions() -> list[str]:
    return sorted(_ENGINES.keys())
