import hashlib
import json
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DailyConfig
from app.schemas import CandidateEntry, DailyRuleConfig, LayerConfig, PromptConfig


def _c(words_with_priors: list[tuple[str, float]]) -> list[CandidateEntry]:
    return [CandidateEntry(word=w, prior_likelihood=p) for w, p in words_with_priors]


def compute_config_hash(rule_cfg: DailyRuleConfig) -> str:
    payload = json.dumps(rule_cfg.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def default_layers() -> list[LayerConfig]:
    return [
        LayerConfig(
            name="Troposphere",
            min_km=0.0,
            max_km=12.0,
            rule_type="baseline",
            rule_label="Baseline Lift",
            rule_description="Prompt-conditioned rarity + chain connection build initial altitude.",
            rule_params={},
            multiplier=1.0,
            emoji="🟦",
        ),
        LayerConfig(
            name="Stratosphere",
            min_km=12.0,
            max_km=50.0,
            rule_type="min_chain_similarity",
            rule_label="Jetstream Link",
            rule_description="Weak chain link (< 25th percentile) adds crosswind drag (-2.5 km).",
            rule_params={"min_similarity": 0.25, "drag_km": 2.5},
            multiplier=1.05,
            emoji="🟪",
        ),
        LayerConfig(
            name="Mesosphere",
            min_km=50.0,
            max_km=80.0,
            rule_type="burn_up",
            rule_label="Thermal Burn-Up",
            rule_description="Overly obvious answers (rarity < 0.30) burn up (-4.5 km).",
            rule_params={"burn_up_threshold": 0.30, "burn_drag_km": 4.5},
            multiplier=1.10,
            emoji="🟧",
        ),
        LayerConfig(
            name="Thermosphere",
            min_km=80.0,
            max_km=100.0,
            rule_type="thin_air_precision",
            rule_label="Thin Air",
            rule_description="Requires genuine rarity (>= 0.48) without near-duplicate echoes (-3.5 km).",
            rule_params={"min_rarity": 0.48, "max_echo_similarity": 0.90, "drag_km": 3.5},
            multiplier=1.15,
            emoji="🟥",
        ),
        LayerConfig(
            name="Kármán Line",
            min_km=100.0,
            max_km=120.0,
            rule_type="escape_velocity",
            rule_label="Escape Velocity",
            rule_description="Rare (>=0.55) + sweet-spot link (>=0.35) ignites a +3.5 km surge.",
            rule_params={"min_rarity": 0.55, "min_similarity": 0.35, "escape_bonus_km": 3.5},
            multiplier=1.25,
            emoji="🚀",
        ),
    ]


_PROMPT_PACKS: list[tuple[str, list[PromptConfig]]] = [
    (
        "Signal & Horizon",
        [
            PromptConfig(
                id="p1",
                prompt="Something that guides a traveler without a map",
                category="navigation",
                hint="Stars, beacons, instruments",
                anchor_word="compass",
                candidates=_c([
                    ("compass", 0.90), ("star", 0.85), ("north star", 0.78), ("polaris", 0.42),
                    ("lighthouse", 0.76), ("beacon", 0.64), ("moon", 0.62), ("sun", 0.65),
                    ("sextant", 0.48), ("astrolabe", 0.38), ("landmark", 0.58), ("river", 0.44),
                    ("moss", 0.24), ("instinct", 0.30), ("current", 0.26), ("cairn", 0.16),
                    ("lodestone", 0.14), ("songline", 0.10), ("migratory bird", 0.15), ("flare", 0.32),
                ]),
            ),
            PromptConfig(
                id="p2",
                prompt="Something made of glass or light",
                category="optics",
                hint="Refraction, glow, lens",
                anchor_word="prism",
                candidates=_c([
                    ("mirror", 0.90), ("window", 0.88), ("lens", 0.78), ("prism", 0.72),
                    ("rainbow", 0.75), ("laser", 0.64), ("lantern", 0.56), ("candle", 0.58),
                    ("chandelier", 0.52), ("lighthouse", 0.46), ("telescope", 0.50), ("bottle", 0.60),
                    ("crystal", 0.55), ("stained glass", 0.42), ("refraction", 0.32), ("aurora", 0.30),
                    ("mirage", 0.24), ("kaleidoscope", 0.34), ("alpenglow", 0.12), ("fresnel", 0.11),
                    ("fiber optic", 0.28), ("hologram", 0.29), ("beaker", 0.35),
                ]),
            ),
            PromptConfig(
                id="p3",
                prompt="A quiet sound right before a storm",
                category="atmosphere",
                hint="Wind, hush, distance",
                anchor_word="thunder",
                candidates=_c([
                    ("wind", 0.88), ("thunder", 0.82), ("whisper", 0.68), ("rustle", 0.64),
                    ("breeze", 0.70), ("rain", 0.74), ("silence", 0.62), ("hum", 0.48),
                    ("rumble", 0.60), ("drizzle", 0.52), ("crackle", 0.40), ("sigh", 0.35),
                    ("static", 0.30), ("patter", 0.44), ("squall", 0.28), ("barometer", 0.14),
                    ("petrichor", 0.16), ("tempest", 0.25), ("cicada", 0.18), ("chime", 0.27),
                    ("gust", 0.54), ("murmur", 0.38),
                ]),
            ),
            PromptConfig(
                id="p4",
                prompt="Something preserved inside ice or stone",
                category="time",
                hint="Ancient traces",
                anchor_word="glacier",
                candidates=_c([
                    ("fossil", 0.92), ("mammoth", 0.74), ("amber", 0.68), ("crystal", 0.64),
                    ("gem", 0.62), ("bone", 0.70), ("footprint", 0.56), ("glacier", 0.60),
                    ("relic", 0.46), ("artifact", 0.50), ("seed", 0.34), ("mosquito", 0.48),
                    ("quartz", 0.42), ("permafrost", 0.30), ("trilobite", 0.20), ("geode", 0.36),
                    ("core sample", 0.14), ("obsidian", 0.28), ("fern", 0.32), ("opal", 0.24),
                    ("pollen", 0.16), ("ruin", 0.38),
                ]),
            ),
            PromptConfig(
                id="p5",
                prompt="A vessel built to cross an expanse",
                category="voyage",
                hint="Sea, desert, or orbit",
                anchor_word="capsule",
                candidates=_c([
                    ("ship", 0.92), ("boat", 0.90), ("rocket", 0.76), ("airplane", 0.82),
                    ("train", 0.74), ("submarine", 0.66), ("spaceship", 0.72), ("capsule", 0.54),
                    ("sailboat", 0.68), ("yacht", 0.58), ("canoe", 0.62), ("ferry", 0.64),
                    ("galleon", 0.34), ("caravel", 0.20), ("catamaran", 0.30), ("dirigible", 0.18),
                    ("glider", 0.36), ("balloon", 0.50), ("ark", 0.40), ("voyager", 0.28),
                    ("rover", 0.38), ("skiff", 0.22), ("gondola", 0.32),
                ]),
            ),
            PromptConfig(
                id="p6",
                prompt="A shimmer seen only at high altitude",
                category="sky",
                hint="Dusk, aurora, frost",
                anchor_word="aurora",
                candidates=_c([
                    ("aurora", 0.86), ("star", 0.80), ("cloud", 0.78), ("sunlight", 0.70),
                    ("rainbow", 0.68), ("halo", 0.46), ("moonlight", 0.62), ("frost", 0.48),
                    ("comet", 0.54), ("meteor", 0.58), ("nebula", 0.42), ("alpenglow", 0.22),
                    ("noctilucent", 0.10), ("corona", 0.32), ("stardust", 0.36), ("mirage", 0.30),
                    ("cirrus", 0.28), ("zenith", 0.20), ("parhelion", 0.11), ("ionosphere", 0.15),
                    ("twilight", 0.52), ("glint", 0.34),
                ]),
            ),
            PromptConfig(
                id="p7",
                prompt="Something that outlives the person who built it",
                category="legacy",
                hint="Monuments, signals, seeds",
                anchor_word="satellite",
                candidates=_c([
                    ("pyramid", 0.86), ("monument", 0.84), ("bridge", 0.78), ("cathedral", 0.72),
                    ("statue", 0.80), ("castle", 0.74), ("book", 0.70), ("temple", 0.72),
                    ("lighthouse", 0.56), ("satellite", 0.50), ("voyager", 0.34), ("telescope", 0.46),
                    ("monolith", 0.32), ("aqueduct", 0.28), ("library", 0.62), ("archive", 0.42),
                    ("seed", 0.44), ("orchard", 0.26), ("obelisk", 0.30), ("sundial", 0.24),
                    ("relic", 0.40), ("beacon", 0.36), ("song", 0.48),
                ]),
            ),
        ],
    ),
    (
        "Ember & Tide",
        [
            PromptConfig(
                id="p1",
                prompt="Something warm that leaves a trace after it fades",
                category="heat",
                hint="Ash, ember, glow",
                anchor_word="ember",
                candidates=_c([
                    ("fire", 0.90), ("candle", 0.84), ("ash", 0.80), ("ember", 0.76),
                    ("smoke", 0.78), ("sunset", 0.72), ("charcoal", 0.60), ("spark", 0.66),
                    ("incense", 0.48), ("bonfire", 0.62), ("lava", 0.56), ("radiator", 0.44),
                    ("cinder", 0.34), ("afterglow", 0.26), ("memory", 0.52), ("hearth", 0.32),
                    ("alpenglow", 0.14), ("soot", 0.40), ("steam", 0.54), ("toast", 0.36),
                ]),
            ),
            PromptConfig(
                id="p2",
                prompt="Something shaped slowly by moving water",
                category="water",
                hint="Canyons, stones, shores",
                anchor_word="canyon",
                candidates=_c([
                    ("canyon", 0.88), ("river", 0.84), ("pebble", 0.76), ("beach", 0.80),
                    ("cliff", 0.72), ("delta", 0.56), ("cave", 0.64), ("valley", 0.74),
                    ("sand", 0.70), ("gorge", 0.48), ("driftwood", 0.42), ("fjord", 0.34),
                    ("sea glass", 0.32), ("stalactite", 0.30), ("shoreline", 0.60), ("arch", 0.44),
                    ("estuary", 0.24), ("ravine", 0.40), ("meander", 0.18), ("travertine", 0.12),
                ]),
            ),
            PromptConfig(
                id="p3",
                prompt="A nocturnal creature or phenomenon",
                category="night",
                hint="Wings, bioluminescence, tide",
                anchor_word="firefly",
                candidates=_c([
                    ("owl", 0.92), ("bat", 0.90), ("firefly", 0.78), ("moon", 0.80),
                    ("moth", 0.74), ("wolf", 0.68), ("aurora", 0.58), ("raccoon", 0.64),
                    ("eclipse", 0.54), ("hedgehog", 0.52), ("badger", 0.48), ("crickets", 0.60),
                    ("bioluminescence", 0.24), ("nightjar", 0.14), ("lanternfish", 0.16),
                    ("constellation", 0.50), ("meteor", 0.56), ("possum", 0.44), ("dream", 0.40),
                ]),
            ),
            PromptConfig(
                id="p4",
                prompt="Something folded or woven to hold tension",
                category="craft",
                hint="Sails, bridges, silk",
                anchor_word="sail",
                candidates=_c([
                    ("sail", 0.84), ("rope", 0.86), ("bridge", 0.78), ("net", 0.80),
                    ("hammock", 0.74), ("web", 0.72), ("basket", 0.70), ("parachute", 0.64),
                    ("tent", 0.68), ("kite", 0.66), ("tapestry", 0.44), ("origami", 0.52),
                    ("trampoline", 0.50), ("loom", 0.46), ("rigging", 0.28), ("bowstring", 0.32),
                    ("tendon", 0.24), ("silk", 0.54), ("catenary", 0.12), ("cable", 0.60),
                ]),
            ),
            PromptConfig(
                id="p5",
                prompt="A natural clock that needs no gears",
                category="time",
                hint="Shadows, rings, tides",
                anchor_word="sundial",
                candidates=_c([
                    ("sundial", 0.90), ("sun", 0.84), ("moon", 0.80), ("tide", 0.68),
                    ("season", 0.72), ("tree ring", 0.58), ("shadow", 0.64), ("hourglass", 0.66),
                    ("rooster", 0.54), ("heartbeat", 0.48), ("flower", 0.40), ("circling star", 0.26),
                    ("circadian", 0.22), ("pendulum", 0.52), ("sediment", 0.16), ("ice core", 0.14),
                    ("cicada", 0.18), ("pulse", 0.44), ("dawn", 0.60),
                ]),
            ),
            PromptConfig(
                id="p6",
                prompt="Something weightless that still casts a shadow",
                category="air",
                hint="Clouds, smoke, kites",
                anchor_word="cloud",
                candidates=_c([
                    ("cloud", 0.92), ("smoke", 0.86), ("fog", 0.76), ("mist", 0.70),
                    ("steam", 0.72), ("kite", 0.60), ("balloon", 0.62), ("bubble", 0.56),
                    ("dust", 0.64), ("feather", 0.58), ("aurora", 0.34), ("rainbow", 0.40),
                    ("mirage", 0.28), ("hologram", 0.32), ("vapor", 0.48), ("contrail", 0.22),
                    ("eclipse", 0.44), ("memory", 0.36), ("whisper", 0.24),
                ]),
            ),
            PromptConfig(
                id="p7",
                prompt="A boundary between two worlds",
                category="threshold",
                hint="Horizon, shore, atmosphere",
                anchor_word="horizon",
                candidates=_c([
                    ("horizon", 0.88), ("shore", 0.84), ("door", 0.80), ("bridge", 0.76),
                    ("border", 0.78), ("coastline", 0.70), ("atmosphere", 0.62), ("twilight", 0.58),
                    ("mirror", 0.56), ("portal", 0.64), ("threshold", 0.52), ("estuary", 0.24),
                    ("karman line", 0.18), ("equator", 0.48), ("airlock", 0.30), ("membrane", 0.26),
                    ("intertidal", 0.14), ("dusk", 0.50), ("gate", 0.66), ("ozone", 0.32),
                ]),
            ),
        ],
    ),
    (
        "Echo & Orbit",
        [
            PromptConfig(
                id="p1",
                prompt="Something that carries a message across distance",
                category="signal",
                hint="Waves, beacons, bells",
                anchor_word="beacon",
                candidates=_c([
                    ("letter", 0.88), ("radio", 0.84), ("beacon", 0.72), ("signal", 0.78),
                    ("pigeon", 0.74), ("bell", 0.68), ("telephone", 0.82), ("satellite", 0.66),
                    ("telegraph", 0.62), ("lighthouse", 0.64), ("smoke signal", 0.54), ("echo", 0.52),
                    ("bottle", 0.56), ("morse code", 0.46), ("semaphore", 0.18), ("trumpet", 0.36),
                    ("runner", 0.40), ("laser", 0.38), ("whale song", 0.20), ("courier", 0.44),
                ]),
            ),
            PromptConfig(
                id="p2",
                prompt="Something crystalline or geometric in nature",
                category="matter",
                hint="Snowflakes, quartz, salt",
                anchor_word="quartz",
                candidates=_c([
                    ("snowflake", 0.90), ("diamond", 0.88), ("quartz", 0.80), ("salt", 0.76),
                    ("honeycomb", 0.78), ("crystal", 0.86), ("prism", 0.64), ("ice", 0.72),
                    ("emerald", 0.68), ("ruby", 0.66), ("amethyst", 0.62), ("basalt", 0.32),
                    ("nautilus", 0.34), ("pyrite", 0.28), ("geode", 0.48), ("opal", 0.42),
                    ("bismuth", 0.18), ("garnet", 0.36), ("frost", 0.58), ("spiral", 0.50),
                ]),
            ),
            PromptConfig(
                id="p3",
                prompt="A fragile shelter against harsh weather",
                category="shelter",
                hint="Tents, nests, domes",
                anchor_word="igloo",
                candidates=_c([
                    ("tent", 0.92), ("igloo", 0.84), ("umbrella", 0.82), ("nest", 0.78),
                    ("cabin", 0.74), ("hut", 0.76), ("canopy", 0.62), ("greenhouse", 0.58),
                    ("cocoon", 0.54), ("shack", 0.64), ("lean-to", 0.48), ("yurt", 0.46),
                    ("bivouac", 0.22), ("gazebo", 0.52), ("leaf", 0.40), ("shell", 0.56),
                    ("tarpaulin", 0.36), ("burrow", 0.44), ("dome", 0.50),
                ]),
            ),
            PromptConfig(
                id="p4",
                prompt="Something propelled by wind or pressure",
                category="flight",
                hint="Turbines, gliders, spores",
                anchor_word="glider",
                candidates=_c([
                    ("sailboat", 0.88), ("kite", 0.86), ("windmill", 0.84), ("glider", 0.74),
                    ("balloon", 0.78), ("turbine", 0.72), ("rocket", 0.70), ("parachute", 0.66),
                    ("dandelion", 0.54), ("pollen", 0.46), ("pinwheel", 0.62), ("geyser", 0.48),
                    ("spore", 0.34), ("thistledown", 0.12), ("albatross", 0.28), ("zeppelin", 0.32),
                    ("jet", 0.64), ("aerosol", 0.38), ("piston", 0.44),
                ]),
            ),
            PromptConfig(
                id="p5",
                prompt="A color named after a mineral, plant, or sky",
                category="color",
                hint="Indigo, ochre, cerulean",
                anchor_word="cerulean",
                candidates=_c([
                    ("indigo", 0.86), ("emerald", 0.88), ("violet", 0.84), ("turquoise", 0.82),
                    ("amber", 0.80), ("lavender", 0.82), ("rose", 0.84), ("crimson", 0.72),
                    ("sage", 0.70), ("olive", 0.76), ("cobalt", 0.66), ("ochre", 0.44),
                    ("cerulean", 0.42), ("azure", 0.56), ("jade", 0.74), ("saffron", 0.48),
                    ("vermilion", 0.26), ("malachite", 0.22), ("lapis", 0.30), ("yuzu", 0.16),
                ]),
            ),
            PromptConfig(
                id="p6",
                prompt="An instrument that measures the invisible",
                category="science",
                hint="Barometer, seismograph",
                anchor_word="barometer",
                candidates=_c([
                    ("thermometer", 0.90), ("compass", 0.86), ("barometer", 0.82), ("radar", 0.76),
                    ("sonar", 0.72), ("scale", 0.74), ("geiger counter", 0.58), ("seismograph", 0.56),
                    ("anemometer", 0.40), ("hygrometer", 0.34), ("altimeter", 0.50), ("oscilloscope", 0.36),
                    ("spectrometer", 0.32), ("magnetometer", 0.22), ("pendulum", 0.44), ("dosimeter", 0.16),
                    ("telescope", 0.64), ("microscope", 0.68), ("voltmeter", 0.48),
                ]),
            ),
            PromptConfig(
                id="p7",
                prompt="Something orbiting in silence",
                category="space",
                hint="Moons, probes, comets",
                anchor_word="comet",
                candidates=_c([
                    ("moon", 0.94), ("satellite", 0.90), ("planet", 0.88), ("earth", 0.84),
                    ("comet", 0.78), ("asteroid", 0.76), ("space station", 0.72), ("telescope", 0.64),
                    ("probe", 0.60), ("voyager", 0.48), ("meteor", 0.62), ("ring", 0.52),
                    ("debris", 0.46), ("hubble", 0.54), ("james webb", 0.44), ("europa", 0.30),
                    ("lagrange", 0.14), ("capsule", 0.42), ("pulsar", 0.26), ("titan", 0.34),
                ]),
            ),
        ],
    ),
]


def build_default_daily_config(day_date: date, scoring_version: str = "scoring_v2") -> DailyConfig:
    pack_idx = day_date.toordinal() % len(_PROMPT_PACKS)
    pack_title, prompts = _PROMPT_PACKS[pack_idx]
    rule_cfg = DailyRuleConfig(
        timer_seconds=25,
        burn_up_threshold=0.30,
        base_lift_km=16.5,
        max_step_lift_km=26.0,
        max_altitude_km=120.0,
        prompts=prompts,
        layers=default_layers(),
    )
    return DailyConfig(
        day_date=day_date,
        title=pack_title,
        scoring_version=scoring_version,
        config_json=rule_cfg.model_dump(mode="json"),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


async def get_or_create_daily_config(
    session: AsyncSession, day_date: date, default_scoring_version: str = "scoring_v2"
) -> DailyConfig:
    existing = await session.get(DailyConfig, day_date)
    if existing is not None:
        return existing
    created = build_default_daily_config(day_date, scoring_version=default_scoring_version)
    session.add(created)
    await session.commit()
    await session.refresh(created)
    return created


async def list_daily_configs(session: AsyncSession) -> list[DailyConfig]:
    result = await session.execute(select(DailyConfig).order_by(DailyConfig.day_date.desc()))
    return list(result.scalars().all())
