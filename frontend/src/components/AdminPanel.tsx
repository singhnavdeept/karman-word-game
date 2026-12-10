import { useEffect, useState } from "react";
import { api } from "../api";
import { DailyConfigResponse } from "../types";

export function AdminPanel() {
  const [adminKey, setAdminKey] = useState(
    () => localStorage.getItem("karman_admin_key") || "dev-admin-key-change-me"
  );
  const [dayDate, setDayDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [cfg, setCfg] = useState<DailyConfigResponse | null>(null);
  const [replayVersion, setReplayVersion] = useState("scoring_v2");
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");

  const loadConfig = async () => {
    setError("");
    setStatusMsg("");
    try {
      localStorage.setItem("karman_admin_key", adminKey);
      const res = await api.getAdminConfig(dayDate, adminKey);
      setCfg(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load config");
    }
  };

  useEffect(() => {
    void loadConfig();
  }, [dayDate]);

  const handleSave = async () => {
    if (!cfg) return;
    setError("");
    setStatusMsg("");
    try {
      const updated = await api.saveAdminConfig(
        cfg.day_date,
        cfg.title,
        cfg.scoring_version,
        cfg.config,
        adminKey
      );
      setCfg(updated);
      setStatusMsg("Saved daily config without deploy!");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save config");
    }
  };

  const handleReplay = async () => {
    setError("");
    setStatusMsg("");
    try {
      const res = await api.replayDay(dayDate, replayVersion, adminKey);
      setStatusMsg(
        `Replayed ${res.climbs_rescored} climbs (${res.steps_rescored} raw steps) with ${res.scoring_version}.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed");
    }
  };

  const handleMidnightBonus = async () => {
    setError("");
    setStatusMsg("");
    try {
      const res = await api.runMidnightBonus(dayDate, adminKey);
      setStatusMsg(
        `Midnight bonus computed for ${res.day_date}: ${res.climbs_awarded} climbs awarded (+${res.total_bonus_km.toFixed(1)} km total).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Midnight bonus failed");
    }
  };

  return (
    <div>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Admin Config & Replay Console</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem", alignItems: "center" }}>
          <input
            className="input"
            type="date"
            value={dayDate}
            onChange={(e) => setDayDate(e.target.value)}
            style={{ maxWidth: 180 }}
          />
          <input
            className="input"
            type="password"
            placeholder="X-Admin-Key"
            value={adminKey}
            onChange={(e) => setAdminKey(e.target.value)}
            style={{ maxWidth: 260 }}
          />
          <button className="btn btn-primary" onClick={loadConfig}>
            Load Day
          </button>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem", marginTop: "0.85rem" }}>
          <select
            className="input"
            value={replayVersion}
            onChange={(e) => setReplayVersion(e.target.value)}
            style={{ maxWidth: 180 }}
          >
            <option value="scoring_v1">scoring_v1</option>
            <option value="scoring_v2">scoring_v2</option>
          </select>
          <button className="btn" onClick={handleReplay}>
            Replay Raw Answers
          </button>
          <button className="btn" onClick={handleMidnightBonus}>
            Run Midnight Bonus
          </button>
        </div>

        {statusMsg && (
          <div className="good-text" style={{ marginTop: "0.65rem" }}>
            {statusMsg}
          </div>
        )}
        {error && (
          <div className="error-text" style={{ marginTop: "0.65rem" }}>
            {error}
          </div>
        )}
      </div>

      {cfg && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h3 style={{ margin: 0 }}>Prompts & Rules for {cfg.day_date}</h3>
            <button className="btn btn-primary" onClick={handleSave}>
              Save Config Live
            </button>
          </div>

          <div className="kpi-grid" style={{ marginTop: "0.85rem" }}>
            <label>
              <div className="kpi-label">Day Title</div>
              <input
                className="input"
                value={cfg.title}
                onChange={(e) => setCfg({ ...cfg, title: e.target.value })}
              />
            </label>
            <label>
              <div className="kpi-label">Scoring Version</div>
              <select
                className="input"
                value={cfg.scoring_version}
                onChange={(e) => setCfg({ ...cfg, scoring_version: e.target.value })}
              >
                <option value="scoring_v1">scoring_v1</option>
                <option value="scoring_v2">scoring_v2</option>
              </select>
            </label>
            <label>
              <div className="kpi-label">Timer (seconds)</div>
              <input
                className="input"
                type="number"
                value={cfg.config.timer_seconds}
                onChange={(e) =>
                  setCfg({
                    ...cfg,
                    config: { ...cfg.config, timer_seconds: Number(e.target.value) },
                  })
                }
              />
            </label>
            <label>
              <div className="kpi-label">Burn-Up Threshold</div>
              <input
                className="input"
                type="number"
                step="0.02"
                value={cfg.config.burn_up_threshold}
                onChange={(e) =>
                  setCfg({
                    ...cfg,
                    config: { ...cfg.config, burn_up_threshold: Number(e.target.value) },
                  })
                }
              />
            </label>
          </div>

          <h4>7 Daily Prompts</h4>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
            {cfg.config.prompts.map((p, idx) => (
              <div key={p.id} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <input
                  className="input"
                  value={p.prompt}
                  onChange={(e) => {
                    const next = [...cfg.config.prompts];
                    next[idx] = { ...p, prompt: e.target.value };
                    setCfg({ ...cfg, config: { ...cfg.config, prompts: next } });
                  }}
                />
                <input
                  className="input"
                  placeholder="Anchor"
                  style={{ maxWidth: 160 }}
                  value={p.anchor_word}
                  onChange={(e) => {
                    const next = [...cfg.config.prompts];
                    next[idx] = { ...p, anchor_word: e.target.value };
                    setCfg({ ...cfg, config: { ...cfg.config, prompts: next } });
                  }}
                />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
