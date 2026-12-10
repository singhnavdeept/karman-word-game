import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { analogSound } from "../audio/analogSound";
import { ClimbStateResponse } from "../types";
import { AltitudeRuler } from "./AltitudeRuler";
import { ShareCard } from "./ShareCard";
import { ClimbEmotion } from "./SkyCanvas";

interface Props {
  deviceId: string;
  onStateLoaded: (state: ClimbStateResponse) => void;
  onEmotionChange: (emotion: ClimbEmotion) => void;
}

const fmtMeters = (km: number): string => `${Math.round(km * 1000).toLocaleString()} m`;

export function ClimbGame({ deviceId, onStateLoaded, onEmotionChange }: Props) {
  const [state, setState] = useState<ClimbStateResponse | null>(null);
  const [answer, setAnswer] = useState("");
  const [secondsLeft, setSecondsLeft] = useState(25);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [screenBlink, setScreenBlink] = useState(false);
  const [rollingMeters, setRollingMeters] = useState(0);
  const timeoutSentRef = useRef<number | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const loadClimb = async () => {
    try {
      setError("");
      const data = await api.startClimb(deviceId);
      setState(data);
      setSecondsLeft(data.seconds_remaining);
      setRollingMeters(Math.round(data.current_altitude_km * 1000));
      onStateLoaded(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load today's climb");
    }
  };

  useEffect(() => {
    timeoutSentRef.current = null;
    void loadClimb();
  }, [deviceId]);

  useEffect(() => {
    if (!state || state.status !== "in_progress") return;
    setSecondsLeft(state.seconds_remaining);
    inputRef.current?.focus();
    const interval = setInterval(() => {
      setSecondsLeft((prev) => {
        const next = Math.max(0, Number((prev - 0.25).toFixed(2)));
        if (next <= 0 && timeoutSentRef.current !== state.current_step && !submitting) {
          timeoutSentRef.current = state.current_step;
          setScreenBlink(true);
          analogSound.playTimeoutBuzz();
          setTimeout(() => setScreenBlink(false), 1200);
          void submitCurrent("");
        }
        return next;
      });
    }, 250);
    return () => clearInterval(interval);
  }, [state?.climb_id, state?.current_step, state?.status]);

  const lastStep = state && state.steps.length > 0 ? state.steps[state.steps.length - 1] : null;
  const countdownNum = Math.max(0, Math.ceil(secondsLeft));
  const isTimeRed = state?.status === "in_progress" && countdownNum <= 6;

  // Derive emotional state for both UI colors and SkyCanvas lighting
  let emotion: ClimbEmotion = "neutral";
  if (state?.status === "in_progress" && countdownNum <= 5) {
    emotion = "urgent";
  } else if (lastStep && (lastStep.burned_up || !lastStep.is_valid)) {
    emotion = "burn";
  } else if (lastStep && lastStep.net_lift_km >= 14) {
    emotion = "surge";
  } else if (lastStep && lastStep.net_lift_km > 0) {
    emotion = "steady";
  }

  useEffect(() => {
    onEmotionChange(emotion);
  }, [emotion, onEmotionChange]);

  const submitCurrent = async (text: string) => {
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const updated = await api.submitAnswer(deviceId, text);
      setState(updated);
      setSecondsLeft(updated.seconds_remaining);
      setAnswer("");
      onStateLoaded(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission error");
    } finally {
      setSubmitting(false);
      inputRef.current?.focus();
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!answer.trim()) return;
    analogSound.unlock();
    analogSound.playSwitchClack();
    await submitCurrent(answer);
  };

  if (!state) {
    return (
      <div className="center-stage">
        {error ? (
          <div className="error-text">{error}</div>
        ) : (
          <div className="floating-subtle">Preparing launch...</div>
        )}
      </div>
    );
  }

  const previousAnswer = [...state.steps].reverse().find((s) => s.is_valid && !s.timed_out);
  const maxAlt = state.max_altitude_km || 120;
  const maxMeters = Math.round(maxAlt * 1000);

  return (
    <>
      {screenBlink && <div className="timeout-blink-overlay" aria-hidden="true" />}

      <AltitudeRuler
        altitudeKm={state.current_altitude_km}
        maxAltitudeKm={maxAlt}
        layers={state.layers}
        onDisplayAltitudeChange={setRollingMeters}
      />

      <main className="center-stage">
        {state.yesterday_bonus && (
          <div className="floating-bonus">
            <span>Midnight Bonus ({state.yesterday_bonus.day_date}):</span>{" "}
            <strong className="good-text">
              +{fmtMeters(state.yesterday_bonus.midnight_bonus_km)}
            </strong>{" "}
            ({state.yesterday_bonus.layer_reached})
          </div>
        )}

        {state.status === "in_progress" && state.current_prompt ? (
          <div className={`floating-prompt-wrap emotion-${emotion}`}>
            {/* Prominent numeric countdown that turns vivid red as time runs out */}
            <div className={`countdown-number ${isTimeRed ? "red" : ""}`} aria-live="polite">
              {countdownNum}
            </div>

            <div className="prompt-eyebrow centered-eyebrow">
              <span>
                PROMPT {state.current_step + 1} / {state.total_steps} · {state.title.toUpperCase()}
              </span>
            </div>

            <h2 className="floating-question">{state.current_prompt.prompt}</h2>

            <div className="floating-hint">
              {previousAnswer ? (
                <>
                  Chain from <strong>{previousAnswer.normalized_answer}</strong>
                </>
              ) : (
                <>{state.current_prompt.hint}</>
              )}
            </div>

            <form className="floating-form" onSubmit={handleSubmit}>
              <input
                ref={inputRef}
                className="floating-input"
                autoFocus
                placeholder="type a rare, connected answer..."
                value={answer}
                onChange={(e) => {
                  analogSound.unlock();
                  analogSound.playCrownNotch();
                  setAnswer(e.target.value);
                }}
                disabled={submitting}
                maxLength={80}
              />
              <button
                className="floating-submit"
                type="submit"
                disabled={submitting || !answer.trim()}
              >
                {submitting ? "..." : "Climb →"}
              </button>
            </form>

            {error && (
              <div className="error-text" style={{ marginTop: "0.75rem" }}>
                {error}
              </div>
            )}

            {lastStep && (
              <div
                key={lastStep.step_index}
                className={`floating-feedback emotion-chip-${emotion}`}
              >
                <span className={lastStep.net_lift_km > 0 ? "good-text" : "error-text"}>
                  {lastStep.net_lift_km >= 0 ? "+" : ""}
                  {fmtMeters(lastStep.net_lift_km)}
                </span>
                <span className="dot">·</span>
                <span>
                  {lastStep.timed_out
                    ? "Timed out"
                    : lastStep.normalized_answer || lastStep.raw_answer}
                </span>
                {lastStep.is_valid && !lastStep.timed_out && (
                  <>
                    <span className="dot">·</span>
                    <span>Rarity {(lastStep.predicted_rarity * 100).toFixed(0)}%</span>
                    <span className="dot">·</span>
                    <span>Chain {(lastStep.chain_similarity * 100).toFixed(0)}%</span>
                  </>
                )}
                {lastStep.burned_up && (
                  <>
                    <span className="dot">·</span>
                    <span className="error-text">Thermal burn-up</span>
                  </>
                )}
              </div>
            )}
          </div>
        ) : (
          state.result && <ShareCard result={state.result} streak={state.streak} />
        )}
      </main>

      {/* Minimal Corner HUD in meters */}
      <aside className="corner-hud">
        <div className={`hud-pill emotion-border-${emotion}`}>
          <div className="hud-main">
            <span className="hud-alt">
              {rollingMeters.toLocaleString()} / {maxMeters.toLocaleString()} m
            </span>
            <span className="hud-layer">
              {state.current_layer.emoji} {state.current_layer.name}
            </span>
          </div>
          <div className="hud-rule">
            <strong>{state.current_layer.rule_label}:</strong> {state.current_layer.rule_description}
          </div>
        </div>

        <button
          className="btn hud-drawer-btn"
          type="button"
          onClick={() => {
            analogSound.playSwitchClack();
            setDrawerOpen((v) => !v);
          }}
        >
          {drawerOpen ? "Close Log" : `Flight Log (${state.steps.length}/${state.total_steps})`}
        </button>
      </aside>

      {/* Collapsible Flight Log & Sky Layers Drawer */}
      {drawerOpen && (
        <div className="drawer-backdrop" onClick={() => setDrawerOpen(false)}>
          <section className="drawer-panel" onClick={(e) => e.stopPropagation()}>
            <div className="drawer-header">
              <div>
                <h3 style={{ margin: 0 }}>Flight Log</h3>
                <div className="muted" style={{ fontSize: "0.8rem" }}>
                  {state.day_date} · {state.title} · {state.scoring_version}
                  {state.result?.config_hash ? ` · #${state.result.config_hash.slice(0, 8)}` : ""}
                </div>
              </div>
              <button className="btn" onClick={() => setDrawerOpen(false)}>
                Close
              </button>
            </div>

            <div className="drawer-layers">
              {[...state.layers]
                .sort((a, b) => b.min_km - a.min_km)
                .map((layer) => {
                  const isCurrent = layer.name === state.current_layer.name;
                  const isReached = state.current_altitude_km >= layer.min_km;
                  return (
                    <div
                      key={layer.name}
                      className={`layer-row ${isCurrent ? "active" : isReached ? "reached" : ""}`}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }}>
                        <span>
                          {layer.emoji} {layer.name}
                        </span>
                        <span className="muted">
                          {Math.round(layer.min_km * 1000).toLocaleString()}–
                          {Math.round(layer.max_km * 1000).toLocaleString()} m · {layer.multiplier}x
                        </span>
                      </div>
                      <div className="muted" style={{ fontSize: "0.75rem", marginTop: "0.15rem" }}>
                        <strong>{layer.rule_label}:</strong> {layer.rule_description}
                      </div>
                    </div>
                  );
                })}
            </div>

            <h4 style={{ margin: "1rem 0 0.5rem" }}>Steps</h4>
            {state.steps.length === 0 ? (
              <div className="muted" style={{ fontSize: "0.86rem" }}>
                No answers submitted yet.
              </div>
            ) : (
              [...state.steps].reverse().map((step) => (
                <div key={step.step_index} className={`step-item ${step.burned_up ? "burned" : ""}`}>
                  <div className="step-head">
                    <span>
                      #{step.step_index + 1} ·{" "}
                      {step.timed_out ? "(Timed out)" : step.normalized_answer || step.raw_answer}
                    </span>
                    <span className={step.net_lift_km > 0 ? "good-text" : "error-text"}>
                      {step.net_lift_km >= 0 ? "+" : ""}
                      {fmtMeters(step.net_lift_km)} ({fmtMeters(step.cumulative_altitude_km)})
                    </span>
                  </div>
                  <div className="step-meta">
                    <span>Rarity {(step.predicted_rarity * 100).toFixed(0)}%</span>
                    <span>Chain {(step.chain_similarity * 100).toFixed(0)}%</span>
                    <span>{step.layer_name}</span>
                  </div>
                  <div className="muted" style={{ fontSize: "0.76rem", marginTop: "0.2rem" }}>
                    {step.reasons.join(" · ")}
                  </div>
                </div>
              ))
            )}
          </section>
        </div>
      )}
    </>
  );
}
