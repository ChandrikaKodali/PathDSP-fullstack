import React, { useEffect, useState } from "react";
import { AlertCircle, BookOpen, Play, RefreshCw } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  BarChart,
  Bar,
} from "recharts";
import api, { getApiErrorMessage } from "../services/api";

const PUBLISHED_PAPER_METRICS = [
  {
    label: "10-Fold Cross-Validation (Tang & Gottlieb, 2021)",
    mae: "0.24 ± 0.02",
    rmse: "0.35 ± 0.02",
    r2: "0.92",
    pcc: "0.96",
  },
];

export default function PerformancePage() {
  const [status, setStatus] = useState(null);
  const [metrics, setMetrics] = useState([]);
  const [loading, setLoading] = useState(true);
  const [runningTask, setRunningTask] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadAll = async () => {
    setLoading(true);
    try {
      const [sRes, mRes] = await Promise.all([
        api.get("/api/model/status"),
        api.get("/api/model/metrics"),
      ]);
      setStatus(sRes.data);
      setMetrics(mRes.data);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load model performance data."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const triggerEvaluation = async (evaluationType, datasetSource = "GDSC") => {
    setError("");
    setMessage("");
    setRunningTask(`${evaluationType}:${datasetSource}`);
    try {
      const { data } = await api.post("/api/model/evaluate", {
        evaluation_type: evaluationType,
        dataset_source: datasetSource,
      });
      setMessage(`${evaluationType.toUpperCase()} completed on ${datasetSource} (n=${data.metrics.sample_count}).`);
      await loadAll();
    } catch (err) {
      setError(getApiErrorMessage(err, `Evaluation ${evaluationType} failed.`));
    } finally {
      setRunningTask("");
    }
  };

  const triggerRetrain = async () => {
    setError("");
    setMessage("");
    setRunningTask("train");
    try {
      const { data } = await api.post("/api/model/train", {
        dataset_source: "GDSC",
        max_epochs: 80,
        run_cv_benchmarks: true,
      });
      setMessage(`Trained and activated ${data.metadata.version}.`);
      await loadAll();
    } catch (err) {
      setError(getApiErrorMessage(err, "Model training failed."));
    } finally {
      setRunningTask("");
    }
  };

  const measuredMetrics = metrics.filter((m) => !m.is_published_reference);

  const lossData = (status?.history?.train_loss_history || []).map((tr, i) => ({
    epoch: i + 1,
    train_loss: tr,
    val_loss: status?.history?.val_loss_history?.[i] ?? null,
  }));

  const scatterRaw = status?.cv_results?.["10fold_cv"] || {};
  const actualArr = scatterRaw.actual || status?.history?.val_actual || [];
  const predArr = scatterRaw.predicted || status?.history?.val_predicted || [];
  const scatterData = actualArr.map((a, idx) => ({
    actual: a,
    predicted: predArr[idx],
  }));

  // Build residual histogram bins
  const residuals = actualArr.map((a, idx) => predArr[idx] - a);
  const residualBins = (() => {
    if (residuals.length === 0) return [];
    const bins = Array.from({ length: 10 }, (_, i) => ({
      range: `${(-1.0 + i * 0.2).toFixed(1)}..${(-0.8 + i * 0.2).toFixed(1)}`,
      count: 0,
    }));
    residuals.forEach((r) => {
      const idx = Math.min(9, Math.max(0, Math.floor((r + 1.0) / 0.2)));
      bins[idx].count += 1;
    });
    return bins;
  })();

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-navy-800 border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-navy-900">Model Performance &amp; Validation</h2>
          <p className="text-sm text-slate-600">
            Actual measured PyTorch PathDSP evaluation metrics compared separately from published paper benchmarks.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={triggerRetrain}
            disabled={Boolean(runningTask)}
            className="sci-btn-primary text-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${runningTask === "train" ? "animate-spin" : ""}`} />
            {runningTask === "train" ? "Training..." : "Retrain Model (GDSC)"}
          </button>
          <button
            onClick={() => triggerEvaluation("repeated_10fold_cv", "GDSC")}
            disabled={Boolean(runningTask)}
            className="sci-btn-secondary text-xs"
          >
            <Play className="h-3.5 w-3.5" /> Run 5x10 CV
          </button>
          <button
            onClick={() => triggerEvaluation("lodo", "GDSC")}
            disabled={Boolean(runningTask)}
            className="sci-btn-secondary text-xs"
          >
            <Play className="h-3.5 w-3.5" /> Run LODO
          </button>
          <button
            onClick={() => triggerEvaluation("loco", "GDSC")}
            disabled={Boolean(runningTask)}
            className="sci-btn-secondary text-xs"
          >
            <Play className="h-3.5 w-3.5" /> Run LOCO
          </button>
          <button
            onClick={() => triggerEvaluation("external_ccle", "CCLE")}
            disabled={Boolean(runningTask)}
            className="sci-btn-teal text-xs"
          >
            <Play className="h-3.5 w-3.5" /> Evaluate External CCLE
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {message && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
          {message}
        </div>
      )}

      {/* Measured Metrics Table */}
      <div className="sci-card overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-4">
          <h3 className="text-sm font-bold text-navy-900">
            Measured Implementation Metrics ({status?.version || "No Active Model"})
          </h3>
          <p className="text-xs text-slate-500">
            Actual metrics computed by this application&apos;s PyTorch FNN on loaded cohorts
          </p>
        </div>
        {measuredMetrics.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">
            No measured evaluations recorded yet. Train or run evaluation above.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Evaluation Mode</th>
                  <th className="px-4 py-3">Dataset</th>
                  <th className="px-4 py-3">MAE</th>
                  <th className="px-4 py-3">RMSE</th>
                  <th className="px-4 py-3">R&sup2;</th>
                  <th className="px-4 py-3">PCC</th>
                  <th className="px-4 py-3">Samples</th>
                  <th className="px-4 py-3">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {measuredMetrics.map((m) => (
                  <tr key={m.id}>
                    <td className="px-4 py-3 font-mono text-xs font-bold uppercase text-navy-900">
                      {m.evaluation_type}
                    </td>
                    <td className="px-4 py-3">{m.dataset_name}</td>
                    <td className="px-4 py-3 font-mono font-semibold text-tealsci-700">{m.mae.toFixed(4)}</td>
                    <td className="px-4 py-3 font-mono font-semibold text-tealsci-700">{m.rmse.toFixed(4)}</td>
                    <td className="px-4 py-3 font-mono font-semibold text-navy-900">{m.r2.toFixed(4)}</td>
                    <td className="px-4 py-3 font-mono font-semibold text-navy-900">{m.pearson_correlation.toFixed(4)}</td>
                    <td className="px-4 py-3 font-mono text-xs">{m.sample_count ?? "—"}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{m.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Published Paper Reference (Strictly Separated) */}
      <div className="sci-card border-l-4 border-l-navy-800 p-5">
        <div className="flex items-center gap-2 text-sm font-bold text-navy-900">
          <BookOpen className="h-4 w-4 text-navy-700" />
          Published Paper Reference Benchmarks (Not Measured Performance of This Deployment)
        </div>
        <p className="mt-1 text-xs text-slate-600">
          Reported in Tang &amp; Gottlieb (Scientific Reports, 2021, DOI: 10.1038/s41598-021-82612-7) on full GDSC (153 drugs, 319 cell lines, 196 pathways):
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-4">
          {PUBLISHED_PAPER_METRICS.map((ref) => (
            <React.Fragment key={ref.label}>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-[11px] font-semibold text-slate-500">Paper 10-Fold CV MAE</div>
                <div className="font-mono text-base font-bold text-navy-900">{ref.mae}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-[11px] font-semibold text-slate-500">Paper 10-Fold CV RMSE</div>
                <div className="font-mono text-base font-bold text-navy-900">{ref.rmse}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-[11px] font-semibold text-slate-500">Paper 10-Fold CV R&sup2;</div>
                <div className="font-mono text-base font-bold text-navy-900">{ref.r2}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-[11px] font-semibold text-slate-500">Paper 10-Fold CV PCC</div>
                <div className="font-mono text-base font-bold text-navy-900">{ref.pcc}</div>
              </div>
            </React.Fragment>
          ))}
        </div>
      </div>

      {/* Charts */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="sci-card p-5">
          <h3 className="mb-1 text-sm font-bold text-navy-900">Training vs Validation Loss</h3>
          <p className="mb-3 text-xs text-slate-500">MSE loss across PyTorch training epochs</p>
          {lossData.length > 0 ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={lossData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="epoch" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="train_loss" name="Train MSE" stroke="#0f2942" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="val_loss" name="Val MSE" stroke="#0d9488" dot={false} strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center text-xs text-slate-400">No training history available.</div>
          )}
        </div>

        <div className="sci-card p-5">
          <h3 className="mb-1 text-sm font-bold text-navy-900">Actual vs Predicted Response</h3>
          <p className="mb-3 text-xs text-slate-500">Out-of-fold / validation scatter plot</p>
          {scatterData.length > 0 ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" dataKey="actual" name="Actual" tick={{ fontSize: 11 }} />
                  <YAxis type="number" dataKey="predicted" name="Predicted" tick={{ fontSize: 11 }} />
                  <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                  <Scatter name="Samples" data={scatterData} fill="#0d9488" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center text-xs text-slate-400">No scatter predictions available.</div>
          )}
        </div>

        <div className="sci-card p-5">
          <h3 className="mb-1 text-sm font-bold text-navy-900">Residual Error Distribution</h3>
          <p className="mb-3 text-xs text-slate-500">Histogram of (Predicted - Actual)</p>
          {residualBins.length > 0 ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={residualBins}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="range" tick={{ fontSize: 9 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Samples" fill="#7c3aed" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center text-xs text-slate-400">No residual data available.</div>
          )}
        </div>
      </div>
    </div>
  );
}
