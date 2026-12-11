import { useState } from "react";
import { ClimbResultView, StepScoreView, StreakView } from "../types";

interface Props {
  result: ClimbResultView;
  streak: StreakView;
  steps: StepScoreView[];
  onInspectLog: () => void;
}

export function ShareCard({ result, streak, steps, onInspectLog }: Props) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(result.share_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const totalMeters = Math.round(result.total_altitude_km * 1000).toLocaleString();

  return (
    <div className="floating-prompt-wrap">
      <div className="prompt-eyebrow centered-eyebrow" style={{ gap: "0.75rem" }}>
        <span>CLIMB COMPLETE</span>
        <span>·</span>
        <span>
          STREAK {streak.current_streak}D (BEST {streak.longest_streak}D)
        </span>
      </div>

      <h2 className="floating-altitude-finish">{totalMeters} m</h2>
      <div className="floating-hint" style={{ fontSize: "0.95rem", marginBottom: "0.85rem" }}>
        Reached <strong>{result.layer_reached}</strong> · {result.scoring_version}
      </div>

      {/* 7-step vertical trajectory summary */}
      <div className="trajectory-strip">
        {steps.map((s) => (
          <span key={s.step_index} className="trajectory-chip">
            #{s.step_index + 1} {s.timed_out ? "timeout" : s.normalized_answer || s.raw_answer}{" "}
            <strong className={s.net_lift_km > 0 ? "good-text" : "error-text"}>
              {s.net_lift_km >= 0 ? "+" : ""}
              {Math.round(s.net_lift_km * 1000).toLocaleString()}m
            </strong>
          </span>
        ))}
      </div>

      <div className="share-box floating-share-box">{result.share_text}</div>

      <div style={{ display: "flex", justifyContent: "center", gap: "0.6rem", flexWrap: "wrap" }}>
        <button className="btn btn-primary" onClick={handleCopy}>
          {copied ? "Copied!" : "Copy Spoiler-Free Share Card"}
        </button>
        <button className="btn" onClick={onInspectLog}>
          Inspect Flight Log
        </button>
      </div>
      <div className="floating-subtle" style={{ fontSize: "0.76rem", marginTop: "0.6rem" }}>
        Midnight bonus (extra lift only) computes overnight.
      </div>
    </div>
  );
}
