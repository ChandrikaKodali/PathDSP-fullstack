import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  Download,
  FileText,
  Info,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import api, { getApiErrorMessage } from "../services/api";

export default function PredictionResultPage() {
  const { predictionId } = useParams();
  const [prediction, setPrediction] = useState(null);
  const [explanation, setExplanation] = useState(null);
  const [plotObjectUrl, setPlotObjectUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    let createdUrl = "";
    async function load() {
      try {
        const [predRes, expRes] = await Promise.all([
          api.get(`/api/predictions/${predictionId}`),
          api.get(`/api/explanations/${predictionId}`),
        ]);
        if (!active) return;
        setPrediction(predRes.data);
        setExplanation(expRes.data);

        try {
          const imgRes = await api.get(`/api/explanations/${predictionId}/plot`, {
            responseType: "blob",
          });
          createdUrl = URL.createObjectURL(imgRes.data);
          if (active) setPlotObjectUrl(createdUrl);
        } catch {
          // Non-fatal if plot image fails
        }
      } catch (err) {
        if (active) setError(getApiErrorMessage(err, "Failed to load prediction results."));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [predictionId]);

  const downloadReport = async (format) => {
    try {
      const res = await api.get(`/api/predictions/${predictionId}/report/${format}`, {
        responseType: "blob",
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `pathdsp_prediction_${predictionId}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(getApiErrorMessage(err, `Failed to download ${format.toUpperCase()} report.`));
    }
  };

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-navy-800 border-t-transparent" />
      </div>
    );
  }

  if (error || !prediction) {
    return (
      <div className="space-y-4">
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error || "Prediction not found."}
        </div>
        <Link to="/predict" className="sci-btn-secondary">
          <ArrowLeft className="h-4 w-4" /> Back to Prediction
        </Link>
      </div>
    );
  }

  const top10 = explanation?.top_10_features || [];
  const categoryData = Object.entries(explanation?.category_contribution || {}).map(([name, value]) => ({
    name,
    value,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link to="/history" className="mb-1 inline-flex items-center gap-1 text-xs font-semibold text-tealsci-600 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Prediction History
          </Link>
          <h2 className="text-2xl font-bold text-navy-900">Drug Sensitivity Prediction Results</h2>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button onClick={() => downloadReport("pdf")} className="sci-btn-primary">
            <FileText className="h-4 w-4" /> Download PDF Report
          </button>
          <button onClick={() => downloadReport("csv")} className="sci-btn-secondary">
            <Download className="h-4 w-4" /> Download CSV
          </button>
          <a href="#shap-section" className="sci-btn-teal">
            <Sparkles className="h-4 w-4" /> View Explanation
          </a>
        </div>
      </div>

      {prediction.is_demo && (
        <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm font-bold text-rose-800">
          DEMONSTRATION DATA – NOT A REAL MODEL PREDICTION
        </div>
      )}

      {/* A & B: Prediction Summary & Response */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="sci-card p-5 lg:col-span-7">
          <h3 className="mb-4 text-sm font-bold uppercase tracking-wide text-slate-500">
            Prediction Summary
          </h3>
          <div className="grid gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Drug</div>
              <div className="mt-1 font-bold text-navy-900">{prediction.drug_name}</div>
              <div className="font-mono text-xs text-slate-500">{prediction.drug_identifier}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Cancer Cell Line</div>
              <div className="mt-1 font-bold text-navy-900">{prediction.cell_line_name}</div>
              <div className="font-mono text-xs text-slate-500">
                {prediction.cell_line_identifier} &bull; {prediction.cancer_type || "N/A"}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Dataset &amp; Date</div>
              <div className="mt-1 font-semibold text-navy-900">{prediction.dataset_source}</div>
              <div className="text-xs text-slate-500">
                {new Date(prediction.created_at).toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Model &amp; Preprocessing</div>
              <div className="mt-1 font-mono text-xs font-semibold text-navy-900">{prediction.model_version}</div>
              <div className="font-mono text-[11px] text-slate-500">{prediction.preprocessing_version}</div>
            </div>
          </div>
        </div>

        <div className="sci-card flex flex-col justify-between border-t-4 border-t-tealsci-600 p-5 lg:col-span-5">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wide text-slate-500">
              Predicted Drug Response
            </h3>
            <div className="mt-3 flex items-baseline gap-3">
              <span className="font-mono text-4xl font-bold text-navy-900">
                {prediction.predicted_response.toFixed(4)}
              </span>
              <span className="rounded bg-navy-50 px-2 py-0.5 font-mono text-xs font-semibold text-navy-700">
                {prediction.response_scale}
              </span>
            </div>
            {prediction.predicted_ic50 !== null && (
              <div className="mt-3 rounded-lg bg-tealsci-50 p-3 text-xs text-tealsci-900">
                <div>
                  Inverse-transformed IC50:{" "}
                  <strong className="font-mono text-sm">
                    {prediction.predicted_ic50.toPrecision(4)} {prediction.ic50_unit}
                  </strong>
                </div>
                <div className="mt-0.5 text-[11px] text-tealsci-700">
                  Formula: IC50 (&mu;M) = 10^(-predicted -log10(IC50_M)) &times; 10^6
                </div>
              </div>
            )}
          </div>

          <div className="mt-4 space-y-2 border-t border-slate-100 pt-3 text-xs text-slate-600">
            <div className="flex items-start gap-2">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-navy-700" />
              <span>
                Predicted response value: <strong>{prediction.predicted_response.toFixed(4)}</strong>. Biological
                sensitivity interpretation requires comparison against drug-specific reference IC50 distributions rather than an arbitrary universal threshold.
              </span>
            </div>
            {prediction.uncertainty_estimate !== null && (
              <div className="text-[11px] text-slate-500">
                Epistemic spread (&plusmn;{prediction.uncertainty_estimate.toFixed(4)}): {prediction.uncertainty_method}.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* SHAP Explainability Section */}
      <div id="shap-section" className="space-y-6">
        <div className="rounded-xl border border-xai-100 bg-xai-50 p-4 text-xs leading-relaxed text-xai-700">
          <strong>SHAP Directional Interpretation:</strong> {explanation?.interpretation_note}
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          <div className="sci-card p-5 lg:col-span-7">
            <h3 className="mb-1 text-sm font-bold text-navy-900">Top 10 Contributing Features (Local SHAP)</h3>
            <p className="mb-4 text-xs text-slate-500">
              Teal bars increase -log10(IC50) (lower IC50); red bars decrease -log10(IC50).
            </p>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={[...top10].reverse()} layout="vertical" margin={{ left: 20, right: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis
                    type="category"
                    dataKey="feature_name"
                    width={190}
                    tick={{ fontSize: 10 }}
                    tickFormatter={(v) => (v.length > 28 ? `${v.slice(0, 28)}...` : v)}
                  />
                  <ReferenceLine x={0} stroke="#475569" strokeDasharray="3 3" />
                  <Tooltip />
                  <Bar dataKey="shap_value" name="SHAP Value">
                    {[...top10].reverse().map((entry, idx) => (
                      <Cell key={idx} fill={entry.shap_value >= 0 ? "#0d9488" : "#dc2626"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="sci-card p-5 lg:col-span-5">
            <h3 className="mb-1 text-sm font-bold text-navy-900">Modality Attribution Breakdown</h3>
            <p className="mb-4 text-xs text-slate-500">Sum of |SHAP| values per PathDSP feature category</p>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={categoryData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="value" name="Total |SHAP|" fill="#7c3aed" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            {plotObjectUrl && (
              <div className="mt-4 border-t border-slate-100 pt-3">
                <div className="mb-2 text-xs font-semibold text-slate-600">Backend Matplotlib Waterfall Plot</div>
                <img src={plotObjectUrl} alt="SHAP Waterfall" className="w-full rounded-lg border border-slate-200" />
              </div>
            )}
          </div>
        </div>

        {/* Positive vs Negative Drivers */}
        <div className="grid gap-6 md:grid-cols-2">
          <div className="sci-card p-5">
            <h3 className="mb-2 text-sm font-bold text-tealsci-700">
              Positive SHAP Contributions (Higher -log10(IC50) / Lower IC50)
            </h3>
            <div className="space-y-2 text-xs">
              {(explanation?.positive_contributions || []).slice(0, 6).map((f, i) => (
                <div key={i} className="flex items-center justify-between rounded-lg bg-tealsci-50/70 px-3 py-2">
                  <span className="truncate pr-2 font-medium text-navy-900">{f.feature_name}</span>
                  <span className="font-mono font-bold text-tealsci-700">+{f.shap_value.toFixed(5)}</span>
                </div>
              ))}
              {(explanation?.positive_contributions || []).length === 0 && (
                <p className="text-slate-500">No positive drivers among top attributions.</p>
              )}
            </div>
          </div>

          <div className="sci-card p-5">
            <h3 className="mb-2 text-sm font-bold text-rose-700">
              Negative SHAP Contributions (Lower -log10(IC50) / Higher IC50)
            </h3>
            <div className="space-y-2 text-xs">
              {(explanation?.negative_contributions || []).slice(0, 6).map((f, i) => (
                <div key={i} className="flex items-center justify-between rounded-lg bg-rose-50/70 px-3 py-2">
                  <span className="truncate pr-2 font-medium text-navy-900">{f.feature_name}</span>
                  <span className="font-mono font-bold text-rose-700">{f.shap_value.toFixed(5)}</span>
                </div>
              ))}
              {(explanation?.negative_contributions || []).length === 0 && (
                <p className="text-slate-500">No negative drivers among top attributions.</p>
              )}
            </div>
          </div>
        </div>

        {/* Detailed Attribution Table */}
        <div className="sci-card overflow-hidden">
          <div className="border-b border-slate-200 px-5 py-4">
            <h3 className="text-sm font-bold text-navy-900">Feature-Level SHAP Attribution Details</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Feature / Pathway</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">SHAP Value</th>
                  <th className="px-4 py-3">Direction</th>
                  <th className="px-4 py-3">Influence Explanation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {top10.map((f, i) => (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-medium text-navy-900">{f.feature_name}</td>
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-700">
                        {f.feature_category}
                      </span>
                    </td>
                    <td className={`px-4 py-2.5 font-mono font-bold ${f.shap_value >= 0 ? "text-tealsci-700" : "text-rose-600"}`}>
                      {f.shap_value >= 0 ? `+${f.shap_value.toFixed(5)}` : f.shap_value.toFixed(5)}
                    </td>
                    <td className="px-4 py-2.5 capitalize">{f.contribution_direction}</td>
                    <td className="px-4 py-2.5 text-slate-600">{f.influence_summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
        <span>
          Research Limitation: This result is generated computationally by PathDSP and is not clinically validated for patient treatment selection.
        </span>
      </div>
    </div>
  );
}
