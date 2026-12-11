import { useEffect, useState } from "react";
import { analogSound } from "../audio/analogSound";
import { ClimbResultView, StepScoreView, StreakView } from "../types";

interface Props {
  result: ClimbResultView;
  streak: StreakView;
  steps: StepScoreView[];
  onInspectLog: () => void;
}

function secondsUntilNextUtcMidnight(): string {
  const now = new Date();
  const next = new Date(
    Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1, 0, 0, 0)
  );
  const diffSec = Math.max(0, Math.floor((next.getTime() - now.getTime()) / 1000));
  const h = String(Math.floor(diffSec / 3600)).padStart(2, "0");
  const m = String(Math.floor((diffSec % 3600) / 60)).padStart(2, "0");
  const s = String(diffSec % 60).padStart(2, "0");
  return `${h}:${m}:${s}`;
}

export function ShareCard({ result, streak, steps, onInspectLog }: Props) {
  const [copied, setCopied] = useState(false);
  const [nextIn, setNextIn] = useState(() => secondsUntilNextUtcMidnight());

  useEffect(() => {
    const id = setInterval(() => setNextIn(secondsUntilNextUtcMidnight()), 1000);
    return () => clearInterval(id);
  }, []);

  const handleCopy = async () => {
    analogSound.playSwitchClack();
    await navigator.clipboard.writeText(result.share_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleNativeShare = async () => {
    analogSound.playSwitchClack();
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      try {
        await navigator.share({
          title: `Kármán · ${result.day_date}`,
          text: result.share_text,
        });
        return;
      } catch {
        // Fallback to clipboard if share dismissed
      }
    }
    await handleCopy();
  };

  const totalMeters = Math.round(result.total_altitude_km * 1000);
  const pctOfScale = Math.min(100, Math.round((result.total_altitude_km / 120) * 100));
  const karmanMarkerPct = Math.round((100 / 120) * 100);
  const reachedKarman = result.total_altitude_km >= 100;
  const canNativeShare = typeof navigator !== "undefined" && typeof navigator.share === "function";

  return (
    <section className={`mission-card ${reachedKarman ? "karman-achieved" : ""}`}>
      <div className="mission-header">
        <div>
          <div className="telemetry-label">MISSION REPORT · {result.day_date}</div>
          <div className="mission-layer-badge">{result.layer_reached.toUpperCase()}</div>
        </div>
        <div className="mission-streak">
          <span>🔥 {streak.current_streak}D STREAK</span>
          <span className="muted">BEST {streak.longest_streak}D</span>
        </div>
      </div>

      <div className="mission-hero">
        <div className="mission-meters">{totalMeters.toLocaleString()} m</div>
        {result.midnight_bonus_km > 0 && (
          <div className="mission-bonus-pill">
            +{Math.round(result.midnight_bonus_km * 1000).toLocaleString()} m MIDNIGHT BONUS
          </div>
        )}
      </div>

      {/* 0 -> 120,000 m Progress Bar with 100,000 m Kármán Line Marker */}
      <div className="mission-gauge-wrap">
        <div className="mission-gauge-track">
          <div className="mission-gauge-fill" style={{ width: `${pctOfScale}%` }} />
          <div
            className="mission-karman-pin"
            style={{ left: `${karmanMarkerPct}%` }}
            title="100,000 m Kármán Line"
          />
        </div>
        <div className="mission-gauge-labels">
          <span>0 m</span>
          <span style={{ color: "#fde047" }}>100,000 m KÁRMÁN</span>
          <span>120,000 m</span>
        </div>
      </div>

      {/* 7-Step Compact Flight Telemetry */}
      <div className="mission-steps">
        {steps.map((s) => {
          const gainM = Math.round(s.net_lift_km * 1000);
          return (
            <div key={s.step_index} className={`mission-step-row ${s.burned_up ? "burned" : ""}`}>
              <span className="mstep-idx">#{s.step_index + 1}</span>
              <span className="mstep-word">
                {s.timed_out ? "TIMED OUT" : s.normalized_answer || s.raw_answer}
              </span>
              <span className="mstep-stats">
                {s.is_valid && !s.timed_out
                  ? `R ${(s.predicted_rarity * 100).toFixed(0)}% · C ${(s.chain_similarity * 100).toFixed(0)}%`
                  : s.burned_up
                    ? "BURN-UP"
                    : "REJECTED"}
              </span>
              <span className={`mstep-gain ${gainM > 0 ? "good-text" : "error-text"}`}>
                {gainM >= 0 ? "+" : ""}
                {gainM.toLocaleString()} m
              </span>
            </div>
          );
        })}
      </div>

      {/* Spoiler-Free Share Card Preview */}
      <div className="share-box mission-share-preview">{result.share_text}</div>

      <div className="mission-actions">
        <button className="btn btn-primary" onClick={handleCopy}>
          {copied ? "Copied!" : "Copy Share Card"}
        </button>
        {canNativeShare && (
          <button className="btn" onClick={handleNativeShare}>
            Share
          </button>
        )}
        <button className="btn" onClick={onInspectLog}>
          Flight Log
        </button>
      </div>

      <div className="mission-footer">
        <span>NEXT CLIMB IN {nextIn}</span>
        <span>·</span>
        <span>MIDNIGHT BONUS AT 00:05 UTC</span>
      </div>
    </section>
  );
}
