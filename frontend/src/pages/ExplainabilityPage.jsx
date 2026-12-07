import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { getApiErrorMessage } from "../services/api";

export default function ExplainabilityPage() {
  const [globalData, setGlobalData] = useState(null);
  const [summaryPlotUrl, setSummaryPlotUrl] = useState("");
  const [recentPreds, setRecentPreds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    let createdUrl = "";
    async function load() {
      setLoading(true);
      try {
        const [gRes, rRes] = await Promise.allSettled([
          api.get("/api/explanations/global"),
          api.get("/api/predictions", { params: { limit: 10 } }),
        ]);
        if (!active) return;
        if (gRes.status === "fulfilled") {
          setGlobalData(gRes.value.data);
          try {
            const pRes = await api.get("/api/explanations/global/plot", { responseType: "blob" });
            createdUrl = URL.createObjectURL(pRes.data);
            if (active) setSummaryPlotUrl(createdUrl);
          } catch {
            // Optional summary plot
          }
        } else {
          setError(getApiErrorMessage(gRes.reason, "Global SHAP unavailable until a model is trained."));
        }
        if (rRes.status === "fulfilled") setRecentPreds(rRes.value.data);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, []);

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-xai-600 border-t-transparent" />
      </div>
    );
  }

  const categoryData = Object.entries(globalData?.category_contribution || {}).map(([name, value]) => ({
    name,
    value,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-navy-900">Explainable AI – SHAP</h2>
          <p className="text-sm text-slate-600">
            Global feature attributions across modalities, cancer pathways, and chemical fingerprints.
          </p>
        </div>
        {globalData?.model_version && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-xai-100 px-3 py-1 text-xs font-semibold text-xai-700">
            <Sparkles className="h-3.5 w-3.5" /> Model: {globalData.model_version}
          </span>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          {error}
        </div>
      )}

      {globalData && (
        <>
          <div className="rounded-xl border border-xai-100 bg-xai-50 p-4 text-xs leading-relaxed text-xai-700">
            {globalData.interpretation_note} (Evaluated across {globalData.evaluated_sample_count} training background samples.)
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <div className="sci-card p-5 lg:col-span-7">
              <h3 className="mb-1 text-sm font-bold text-navy-900">Global Top Contributing Features</h3>
              <p className="mb-4 text-xs text-slate-500">Mean |SHAP| magnitude across evaluated samples</p>
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={[...(globalData.top_features || []).slice(0, 12)].reverse()} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis
                      type="category"
                      dataKey="feature_name"
                      width={195}
                      tick={{ fontSize: 10 }}
                      tickFormatter={(v) => (v.length > 28 ? `${v.slice(0, 28)}...` : v)}
                    />
                    <Tooltip />
                    <Bar dataKey="mean_abs_shap" name="Mean |SHAP|" fill="#7c3aed" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="sci-card p-5 lg:col-span-5">
              <h3 className="mb-1 text-sm font-bold text-navy-900">Feature-Category Contribution</h3>
              <p className="mb-4 text-xs text-slate-500">Total mean |SHAP| mass per PathDSP modality</p>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={categoryData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="value" name="Category |SHAP|" fill="#0d9488" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-4 border-t border-slate-100 pt-3">
                <h4 className="mb-2 text-xs font-bold uppercase text-slate-500">Top Chemical Fingerprint Bits</h4>
                <div className="flex flex-wrap gap-1.5">
                  {(globalData.top_chemical_features || []).slice(0, 8).map((c) => (
                    <span key={c.feature_name} className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                      {c.feature_name.replace("CHEM_", "")}: {c.mean_abs_shap.toFixed(4)}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <div className="sci-card p-5 lg:col-span-6">
              <h3 className="mb-1 text-sm font-bold text-navy-900">Top Contributing Cancer Pathways</h3>
              <p className="mb-4 text-xs text-slate-500">Aggregated pathway importance across DG-Net, EXP, MUT-Net, and CNV-Net</p>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={[...(globalData.top_pathways || []).slice(0, 10)].reverse()} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis
                      type="category"
                      dataKey="pathway_name"
                      width={185}
                      tick={{ fontSize: 10 }}
                      tickFormatter={(v) => (v.length > 26 ? `${v.slice(0, 26)}...` : v)}
                    />
                    <Tooltip />
                    <Bar dataKey="total_importance" name="Total |SHAP|" fill="#0f2942" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="sci-card p-5 lg:col-span-6">
              <h3 className="mb-1 text-sm font-bold text-navy-900">Global SHAP Summary Plot</h3>
              <p className="mb-3 text-xs text-slate-500">Distribution of SHAP impact colored by standardized feature value</p>
              {summaryPlotUrl ? (
                <img src={summaryPlotUrl} alt="Global SHAP Summary Plot" className="w-full rounded-lg border border-slate-200" />
              ) : (
                <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
                  Summary plot unavailable.
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {/* Local Prediction Explanations Launcher */}
      <div className="sci-card p-5">
        <h3 className="mb-3 text-sm font-bold text-navy-900">Inspect Local SHAP Explanations for Your Predictions</h3>
        {recentPreds.length === 0 ? (
          <p className="text-xs text-slate-500">
            No predictions found yet. Run a prediction to inspect its local SHAP waterfall.
          </p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {recentPreds.map((p) => (
              <Link
                key={p.id}
                to={`/predictions/${p.id}`}
                className="rounded-xl border border-slate-200 p-3.5 transition hover:border-xai-600 hover:bg-xai-50/40"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono text-slate-500">#{p.id}</span>
                  <span className="font-mono font-bold text-tealsci-700">{p.predicted_response.toFixed(3)}</span>
                </div>
                <div className="mt-1 font-bold text-navy-900">
                  {p.drug_name} &times; {p.cell_line_name}
                </div>
                <div className="mt-1 text-[11px] text-xai-700">Open local SHAP waterfall &rarr;</div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
