import { useEffect, useState } from "react";
import { getOrCreateDeviceId, resetDeviceSession } from "./api";
import { analogSound } from "./audio/analogSound";
import { AccountModal } from "./components/AccountModal";
import { AdminPanel } from "./components/AdminPanel";
import { ClimbGame } from "./components/ClimbGame";
import { MetricsDashboard } from "./components/MetricsDashboard";
import { ClimbEmotion, SkyCanvas } from "./components/SkyCanvas";
import { ClimbStateResponse, LayerConfig } from "./types";

type Tab = "play" | "metrics" | "admin";

const FALLBACK_LAYERS: LayerConfig[] = [
  {
    name: "Troposphere",
    min_km: 0,
    max_km: 12,
    rule_type: "baseline",
    rule_label: "Baseline Lift",
    rule_description: "Prompt-conditioned rarity + chain connection build initial altitude.",
    rule_params: {},
    multiplier: 1.0,
    emoji: "🟦",
  },
  {
    name: "Stratosphere",
    min_km: 12,
    max_km: 50,
    rule_type: "min_chain_similarity",
    rule_label: "Jetstream Link",
    rule_description: "Weak chain links add drag.",
    rule_params: {},
    multiplier: 1.05,
    emoji: "🟪",
  },
  {
    name: "Mesosphere",
    min_km: 50,
    max_km: 80,
    rule_type: "burn_up",
    rule_label: "Thermal Burn-Up",
    rule_description: "Common words burn up.",
    rule_params: {},
    multiplier: 1.1,
    emoji: "🟧",
  },
  {
    name: "Thermosphere",
    min_km: 80,
    max_km: 100,
    rule_type: "thin_air_precision",
    rule_label: "Thin Air",
    rule_description: "Requires genuine rarity without near-duplicate echoes.",
    rule_params: {},
    multiplier: 1.15,
    emoji: "🟥",
  },
  {
    name: "Kármán Line",
    min_km: 100,
    max_km: 120,
    rule_type: "escape_velocity",
    rule_label: "Escape Velocity",
    rule_description: "Rare + linked answers surge.",
    rule_params: {},
    multiplier: 1.25,
    emoji: "🚀",
  },
];

export function App() {
  const [deviceId, setDeviceId] = useState(() => getOrCreateDeviceId());
  const [tab, setTab] = useState<Tab>("play");
  const [climbState, setClimbState] = useState<ClimbStateResponse | null>(null);
  const [emotion, setEmotion] = useState<ClimbEmotion>("neutral");
  const [showAccount, setShowAccount] = useState(false);
  const [soundOn, setSoundOn] = useState(true);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    const unlock = () => analogSound.unlock();
    window.addEventListener("pointerdown", unlock, { passive: true });
    window.addEventListener("keydown", unlock, { passive: true });
    return () => {
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, []);

  const skyAlt = tab === "play" ? (climbState?.current_altitude_km ?? 0) : 95;
  const maxAlt = climbState?.max_altitude_km ?? 120;
  const skyLayers = climbState?.layers ?? FALLBACK_LAYERS;

  const toggleSound = () => {
    const next = !soundOn;
    setSoundOn(next);
    analogSound.setEnabled(next);
    if (next) {
      analogSound.unlock();
      analogSound.playSwitchClack();
    }
  };

  const handleResetSession = () => {
    analogSound.unlock();
    analogSound.playSwitchClack();
    const fresh = resetDeviceSession();
    setDeviceId(fresh);
    setClimbState(null);
    setEmotion("neutral");
    setReloadNonce((n) => n + 1);
  };

  return (
    <>
      <SkyCanvas
        altitudeKm={skyAlt}
        maxAltitudeKm={maxAlt}
        layers={skyLayers}
        emotion={tab === "play" ? emotion : "neutral"}
      />

      <div className="app-shell">
        <header className="topbar">
          <div className="brand">
            <h1>Kármán</h1>
            <span>0 → {(maxAlt * 1000).toLocaleString()} m</span>
          </div>

          <nav className="nav-group">
            <button
              className={`btn ${tab === "play" ? "btn-active" : ""}`}
              onClick={() => setTab("play")}
            >
              Daily Climb
            </button>
            <button
              className={`btn ${tab === "metrics" ? "btn-active" : ""}`}
              onClick={() => setTab("metrics")}
            >
              Metrics
            </button>
            <button
              className={`btn ${tab === "admin" ? "btn-active" : ""}`}
              onClick={() => setTab("admin")}
            >
              Admin
            </button>
            <button className="btn" onClick={toggleSound} title="Toggle watch-dial sound & haptics">
              {soundOn ? "Sound: On" : "Sound: Off"}
            </button>
            <button className="btn" onClick={handleResetSession} title="Start fresh session">
              New Session
            </button>
            <button className="btn" onClick={() => setShowAccount(true)}>
              {climbState?.handle ? `@${climbState.handle}` : "Guest"} ·{" "}
              {climbState?.streak.current_streak ?? 0}d
            </button>
          </nav>
        </header>

        {tab === "play" && (
          <ClimbGame
            key={`${deviceId}-${reloadNonce}`}
            deviceId={deviceId}
            onStateLoaded={setClimbState}
            onEmotionChange={setEmotion}
          />
        )}
        {tab === "metrics" && (
          <div className="panel-container">
            <MetricsDashboard />
          </div>
        )}
        {tab === "admin" && (
          <div className="panel-container">
            <AdminPanel />
          </div>
        )}

        {showAccount && (
          <AccountModal
            deviceId={deviceId}
            currentHandle={climbState?.handle ?? null}
            onClose={() => setShowAccount(false)}
            onUpdated={() => setReloadNonce((n) => n + 1)}
          />
        )}
      </div>
    </>
  );
}
export default App;
