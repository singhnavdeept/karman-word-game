import { useState } from "react";
import { ClimbResultView, StreakView } from "../types";

interface Props {
  result: ClimbResultView;
  streak: StreakView;
}

export function ShareCard({ result, streak }: Props) {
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
        <span>STREAK {streak.current_streak}D (BEST {streak.longest_streak}D)</span>
      </div>

      <h2 className="floating-altitude-finish">{totalMeters} m</h2>
      <div className="floating-hint" style={{ fontSize: "1.05rem", marginBottom: "1rem" }}>
        Reached <strong>{result.layer_reached}</strong> · {result.scoring_version}
      </div>

      <div className="share-box floating-share-box">{result.share_text}</div>

      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: "0.6rem" }}>
        <button className="btn btn-primary" onClick={handleCopy}>
          {copied ? "Copied!" : "Copy Spoiler-Free Share Card"}
        </button>
        <span className="floating-subtle" style={{ fontSize: "0.8rem" }}>
          Midnight bonus (extra lift only) computes overnight. Open Flight Log to inspect every step.
        </span>
      </div>
    </div>
  );
}
