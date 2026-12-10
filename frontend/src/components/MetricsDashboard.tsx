import { useEffect, useState } from "react";
import { api } from "../api";
import { MetricsOverviewResponse } from "../types";

export function MetricsDashboard() {
  const [data, setData] = useState<MetricsOverviewResponse | null>(null);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      setError("");
      setData(await api.getMetrics());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load metrics");
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (error) return <div className="card error-text">{error}</div>;
  if (!data) return <div className="card">Loading metrics...</div>;

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
        <h2 style={{ margin: 0 }}>Telemetry & Rarity Model Calibration</h2>
        <button className="btn" onClick={load}>
          Refresh
        </button>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Daily Players (Today)</div>
          <div className="kpi-value">{data.today_players}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Today Completion Rate</div>
          <div className="kpi-value">{(data.today_completion_rate * 100).toFixed(0)}%</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Day-3 Return Rate</div>
          <div className="kpi-value">{(data.day_3_return_rate * 100).toFixed(0)}%</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Day-7 Return Rate</div>
          <div className="kpi-value">{(data.day_7_return_rate * 100).toFixed(0)}%</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Rarity MAE / RMSE</div>
          <div className="kpi-value" style={{ fontSize: "1.2rem" }}>
            {data.overall_rarity_mae !== null ? data.overall_rarity_mae.toFixed(3) : "—"} /{" "}
            {data.overall_rarity_rmse !== null ? data.overall_rarity_rmse.toFixed(3) : "—"}
          </div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Daily Climbs & Completion</h3>
        {data.daily_series.length === 0 ? (
          <div className="muted">No climbs recorded yet.</div>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Players</th>
                <th>Completed</th>
                <th>Completion Rate</th>
                <th>Avg Altitude</th>
                <th>Rarity MAE</th>
              </tr>
            </thead>
            <tbody>
              {data.daily_series.map((row) => (
                <tr key={row.day_date}>
                  <td>{row.day_date}</td>
                  <td>{row.daily_players}</td>
                  <td>{row.completed_climbs}</td>
                  <td>{(row.completion_rate * 100).toFixed(0)}%</td>
                  <td>{Math.round(row.avg_altitude_km * 1000).toLocaleString()} m</td>
                  <td>{row.rarity_mae !== null ? row.rarity_mae.toFixed(3) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Largest Rarity Prediction Errors (Predicted vs. Actual)</h3>
        {data.top_error_words.length === 0 ? (
          <div className="muted">Submit answers to populate rarity calibration observations.</div>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Answer</th>
                <th>Predicted</th>
                <th>Actual</th>
                <th>Count / Total</th>
                <th>Abs Error</th>
              </tr>
            </thead>
            <tbody>
              {data.top_error_words.map((w, idx) => (
                <tr key={`${w.day_date}-${w.prompt_id}-${w.answer}-${idx}`}>
                  <td>{w.day_date}</td>
                  <td>
                    <strong>{w.answer}</strong>
                  </td>
                  <td>{w.predicted_rarity.toFixed(3)}</td>
                  <td>{w.actual_rarity.toFixed(3)}</td>
                  <td>
                    {w.actual_count} / {w.total_submissions}
                  </td>
                  <td>{w.abs_error.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
