import React, { useState } from "react";
import { CheckCircle2, User } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import api, { getApiErrorMessage } from "../services/api";

export default function ProfilePage() {
  const { user, refreshProfile } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [institution, setInstitution] = useState(user?.institution || "");
  const [saved, setSaved] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const handleSave = async (e) => {
    e.preventDefault();
    setError("");
    setSaved("");
    setSaving(true);
    try {
      await api.put("/api/auth/me", {
        full_name: fullName.trim(),
        institution: institution.trim() || null,
      });
      await refreshProfile();
      setSaved("Profile updated successfully.");
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to update profile."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Researcher Profile</h2>
        <p className="text-sm text-slate-600">Manage your PathDSP investigator account metadata.</p>
      </div>

      <div className="sci-card p-6">
        <div className="mb-6 flex items-center gap-4 border-b border-slate-100 pb-5">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-navy-800 text-xl font-bold text-white">
            {(user?.full_name || "R").slice(0, 1).toUpperCase()}
          </div>
          <div>
            <div className="text-lg font-bold text-navy-900">{user?.full_name}</div>
            <div className="text-sm text-slate-500">{user?.email} &bull; Role: {user?.role}</div>
          </div>
        </div>

        {error && <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
        {saved && (
          <div className="mb-4 flex items-center gap-2 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">
            <CheckCircle2 className="h-4 w-4" /> {saved}
          </div>
        )}

        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase text-slate-600">Full Name</label>
            <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="sci-input" required />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase text-slate-600">Institution / Lab</label>
            <input value={institution} onChange={(e) => setInstitution(e.target.value)} className="sci-input" />
          </div>
          <button type="submit" disabled={saving} className="sci-btn-primary">
            <User className="h-4 w-4" />
            {saving ? "Saving..." : "Save Profile"}
          </button>
        </form>
      </div>
    </div>
  );
}
