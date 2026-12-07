import React, { useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, CheckCircle2, Dna, KeyRound, Mail } from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [statusInfo, setStatusInfo] = useState(null);
  const [error, setError] = useState("");
  const [resetDone, setResetDone] = useState("");
  const [loading, setLoading] = useState(false);

  const handleRequestReset = async (e) => {
    e.preventDefault();
    setError("");
    setStatusInfo(null);
    setLoading(true);
    try {
      const { data } = await api.post("/api/auth/forgot-password", { email: email.trim() });
      setStatusInfo(data);
    } catch (err) {
      setError(getApiErrorMessage(err, "Unable to process password reset request."));
    } finally {
      setLoading(false);
    }
  };

  const handleCompleteReset = async (e) => {
    e.preventDefault();
    setError("");
    setResetDone("");
    setLoading(true);
    try {
      const { data } = await api.post("/api/auth/reset-password", {
        token: token.trim(),
        new_password: newPassword,
      });
      setResetDone(data.message);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to reset password."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f4f8fc] px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <Link to="/" className="inline-flex items-center gap-2">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-800 text-white">
              <Dna className="h-5 w-5 text-tealsci-500" />
            </div>
            <span className="text-xl font-bold text-navy-900">PathDSP</span>
          </Link>
          <h1 className="mt-4 text-2xl font-bold text-navy-900">Password Recovery</h1>
        </div>

        <div className="sci-card p-6">
          {error && (
            <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700">
              {error}
            </div>
          )}

          {statusInfo && (
            <div
              className={`mb-4 flex items-start gap-2.5 rounded-lg border px-3.5 py-3 text-xs leading-relaxed ${
                statusInfo.email_sent
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-amber-200 bg-amber-50 text-amber-900"
              }`}
            >
              {statusInfo.email_sent ? (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
              ) : (
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              <span>{statusInfo.message}</span>
            </div>
          )}

          <form onSubmit={handleRequestReset} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Account Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="researcher@institute.org"
                  className="sci-input pl-9"
                />
              </div>
            </div>
            <button type="submit" disabled={loading} className="sci-btn-primary w-full">
              {loading ? "Checking email service..." : "Request Reset Instructions"}
            </button>
          </form>

          {statusInfo?.email_sent && (
            <form onSubmit={handleCompleteReset} className="mt-6 space-y-4 border-t border-slate-200 pt-5">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Enter Reset Token
              </div>
              <div className="relative">
                <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="Paste reset token"
                  className="sci-input pl-9"
                />
              </div>
              <input
                type="password"
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password (min. 8 chars)"
                className="sci-input"
              />
              <button type="submit" disabled={loading} className="sci-btn-teal w-full">
                Update Password
              </button>
              {resetDone && (
                <div className="text-xs font-medium text-emerald-700">{resetDone}</div>
              )}
            </form>
          )}

          <p className="mt-5 text-center text-sm text-slate-600">
            Remembered your password?{" "}
            <Link to="/login" className="font-semibold text-tealsci-600 hover:underline">
              Back to Sign In
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
