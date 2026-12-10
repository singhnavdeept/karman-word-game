import { useState } from "react";
import { api } from "../api";

interface Props {
  deviceId: string;
  currentHandle: string | null;
  onClose: () => void;
  onUpdated: () => void;
}

export function AccountModal({ deviceId, currentHandle, onClose, onUpdated }: Props) {
  const [mode, setMode] = useState<"link" | "recover">("link");
  const [handle, setHandle] = useState(currentHandle ?? "");
  const [email, setEmail] = useState("");
  const [pin, setPin] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    try {
      if (mode === "link") {
        await api.linkAccount(deviceId, handle.trim(), email.trim() || null, pin);
      } else {
        await api.recoverAccount(deviceId, handle.trim(), pin);
      }
      onUpdated();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save account");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="card modal" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h3 style={{ margin: 0 }}>Account & Streak Sync</h3>
          <button className="btn" onClick={onClose}>
            Close
          </button>
        </div>
        <p className="muted" style={{ fontSize: "0.84rem" }}>
          You start anonymously with Device ID <code>{deviceId.slice(0, 8)}...</code>. Claim a handle
          and PIN to keep your streak across devices.
        </p>

        <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.85rem" }}>
          <button
            className={`btn ${mode === "link" ? "btn-active" : ""}`}
            onClick={() => setMode("link")}
            type="button"
          >
            Link This Device
          </button>
          <button
            className={`btn ${mode === "recover" ? "btn-active" : ""}`}
            onClick={() => setMode("recover")}
            type="button"
          >
            Recover Existing
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
          <input
            className="input"
            placeholder="Handle (letters, numbers, _ -)"
            value={handle}
            onChange={(e) => setHandle(e.target.value)}
            required
          />
          {mode === "link" && (
            <input
              className="input"
              type="email"
              placeholder="Email (optional)"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          )}
          <input
            className="input"
            type="password"
            placeholder="4+ digit PIN"
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            minLength={4}
            required
          />
          {error && <div className="error-text">{error}</div>}
          <button className="btn btn-primary" disabled={saving}>
            {saving ? "Saving..." : mode === "link" ? "Save Account" : "Recover Streak"}
          </button>
        </form>
      </div>
    </div>
  );
}
