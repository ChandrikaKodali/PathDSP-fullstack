import React, { useState } from "react";
import { CheckCircle2, Lock, ShieldAlert } from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

export default function SettingsPage() {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    setSubmitting(true);
    try {
      const { data } = await api.post("/api/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setMsg(data.message);
      setCurrentPassword("");
      setNewPassword("");
    } catch (error) {
      setErr(getApiErrorMessage(error, "Failed to update password."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Security &amp; Workspace Settings</h2>
        <p className="text-sm text-slate-600">Update account credentials and inspect research governance notices.</p>
      </div>

      <div className="sci-card p-6">
        <h3 className="mb-4 flex items-center gap-2 text-base font-bold text-navy-900">
          <Lock className="h-4 w-4 text-tealsci-600" />
          Change Account Password
        </h3>
        {err && <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{err}</div>}
        {msg && (
          <div className="mb-4 flex items-center gap-2 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">
            <CheckCircle2 className="h-4 w-4" /> {msg}
          </div>
        )}
        <form onSubmit={handleChangePassword} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase text-slate-600">Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="sci-input"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase text-slate-600">New Password</label>
            <input
              type="password"
              required
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Min. 8 chars with letters & numbers"
              className="sci-input"
            />
          </div>
          <button type="submit" disabled={submitting} className="sci-btn-primary">
            {submitting ? "Updating..." : "Update Password"}
          </button>
        </form>
      </div>

      <div className="sci-card border-l-4 border-l-amber-500 p-5">
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div className="text-xs leading-relaxed text-slate-600">
            <strong className="text-navy-900">Research Governance:</strong> Prediction records and uploaded omics datasets are scoped to authenticated researcher accounts. Predictions represent computational research outputs and are not clinically validated.
          </div>
        </div>
      </div>
    </div>
  );
}
