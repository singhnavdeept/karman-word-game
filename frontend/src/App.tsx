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
  const [rollingMeters, setRollingMeters] = useState(0);
  const [emotion, setEmotion] = useState<ClimbEmotion>("neutral");
  const [showAccount, setShowAccount] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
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
    setRollingMeters(0);
    setEmotion("neutral");
    setMenuOpen(false);
    setTab("play");
    setReloadNonce((n) => n + 1);
  };

  const totalSteps = climbState?.total_steps ?? 7;
  const currentStep = climbState?.current_step ?? 0;

  return (
    <>
      <SkyCanvas
        altitudeKm={skyAlt}
        maxAltitudeKm={maxAlt}
        layers={skyLayers}
        emotion={tab === "play" ? emotion : "neutral"}
        steps={tab === "play" ? (climbState?.steps ?? []) : []}
      />
      <div className="scanlines" aria-hidden="true" />

      <div className="app-shell">
        <header className="telemetry-bar">
          {/* Top-Left Altitude Telemetry */}
          <div className="telemetry-box">
            <div className="telemetry-label">ALTITUDE</div>
            <div className="telemetry-value">{rollingMeters.toLocaleString()}m</div>
            <div className="telemetry-sub">
              {climbState
                ? `${climbState.current_layer.emoji} ${climbState.current_layer.name.toUpperCase()}`
                : "KÁRMÁN"}
            </div>
          </div>

          {/* Top-Center 7-Pip Step Progress */}
          {tab === "play" && climbState ? (
            <div className="pip-header">
              <div className="pip-row" aria-label="Climb progress">
                {Array.from({ length: totalSteps }, (_, idx) => {
                  const doneStep = climbState.steps.find((s) => s.step_index === idx);
                  let cls = "pip-square";
                  if (doneStep) {
                    if (doneStep.burned_up || !doneStep.is_valid || doneStep.timed_out) {
                      cls += " burn";
                    } else if (doneStep.net_lift_km >= 14) {
                      cls += " surge";
                    } else {
                      cls += " steady";
                    }
                  } else if (climbState.status === "in_progress" && idx === currentStep) {
                    cls += " current";
                  }
                  return <span key={idx} className={cls} />;
                })}
              </div>
              <div className="pip-label">
                {climbState.status === "completed"
                  ? `COMPLETE · ${climbState.title.toUpperCase()}`
                  : climbState.status === "not_started"
                    ? `PRE-FLIGHT · ${climbState.title.toUpperCase()}`
                    : `PROMPT ${currentStep + 1} OF ${totalSteps} · ${climbState.title.toUpperCase()}`}
              </div>
            </div>
          ) : (
            <div className="pip-header">
              <div className="pip-label">KÁRMÁN · {tab.toUpperCase()}</div>
            </div>
          )}

          {/* Top-Right Compact Controls */}
          <div className="telemetry-right">
            {tab === "play" && climbState && (
              <button
                className={`icon-btn ${drawerOpen ? "active" : ""}`}
                onClick={() => {
                  analogSound.playSwitchClack();
                  setDrawerOpen((v) => !v);
                }}
                title="Open Flight Log"
              >
                LOG {climbState.steps.length}/{totalSteps}
              </button>
            )}
            <button
              className={`icon-btn ${soundOn ? "active" : ""}`}
              onClick={toggleSound}
              title={soundOn ? "Mute sound & haptics" : "Unmute sound & haptics"}
            >
              {soundOn ? "🔊" : "🔇"}
            </button>
            <button
              className={`icon-btn ${menuOpen ? "active" : ""}`}
              onClick={() => {
                analogSound.playSwitchClack();
                setMenuOpen((v) => !v);
              }}
              title="Menu"
            >
              ☰
            </button>

            {menuOpen && (
              <div className="menu-dropdown">
                <button
                  className={`menu-item ${tab === "play" ? "active" : ""}`}
                  onClick={() => {
                    setTab("play");
                    setMenuOpen(false);
                  }}
                >
                  <span>Daily Climb</span>
                  <span>🚀</span>
                </button>
                <button
                  className={`menu-item ${tab === "metrics" ? "active" : ""}`}
                  onClick={() => {
                    setTab("metrics");
                    setMenuOpen(false);
                  }}
                >
                  <span>Metrics</span>
                  <span>📊</span>
                </button>
                <button
                  className={`menu-item ${tab === "admin" ? "active" : ""}`}
                  onClick={() => {
                    setTab("admin");
                    setMenuOpen(false);
                  }}
                >
                  <span>Admin Config</span>
                  <span>⚙️</span>
                </button>
                <button
                  className="menu-item"
                  onClick={() => {
                    setMenuOpen(false);
                    setShowAccount(true);
                  }}
                >
                  <span>{climbState?.handle ? `@${climbState.handle}` : "Account / Streak"}</span>
                  <span>{climbState?.streak.current_streak ?? 0}d</span>
                </button>
                <button className="menu-item" onClick={handleResetSession}>
                  <span>New Session</span>
                  <span>↺</span>
                </button>
              </div>
            )}
          </div>
        </header>

        {tab === "play" && (
          <ClimbGame
            key={`${deviceId}-${reloadNonce}`}
            deviceId={deviceId}
            onStateLoaded={(st) => {
              setClimbState(st);
              setRollingMeters(Math.round(st.current_altitude_km * 1000));
            }}
            onRollingMetersChange={setRollingMeters}
            onEmotionChange={setEmotion}
            drawerOpen={drawerOpen}
            onDrawerOpenChange={setDrawerOpen}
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
