import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  Cpu,
  Database,
  Dna,
  FileSpreadsheet,
  FlaskConical,
  GitBranch,
  History,
  PlusCircle,
  Clock,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import api, { getApiErrorMessage } from "../services/api";

export default function DashboardPage() {
  const [summary, setSummary] = useState(null);
  const [recent, setRecent] = useState([]);
  const [activity, setActivity] = useState({ activity_over_time: [], drug_sensitivity_overview: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [sumRes, recRes, actRes] = await Promise.all([
          api.get("/api/dashboard/summary"),
          api.get("/api/dashboard/recent-predictions"),
          api.get("/api/dashboard/activity"),
        ]);
        if (!active) return;
        setSummary(sumRes.data);
        setRecent(recRes.data);
        setActivity(actRes.data);
      } catch (err) {
        if (active) setError(getApiErrorMessage(err, "Failed to load dashboard metrics."));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-navy-800 border-t-transparent" />
      </div>
    );
  }

  const cards = [
    {
      label: "Total Predictions",
      value: summary?.total_predictions ?? 0,
      icon: Activity,
      accent: "text-tealsci-600 bg-tealsci-50",
    },
    {
      label: "Available Drugs",
      value: summary?.available_drugs ?? 0,
      icon: FlaskConical,
      accent: "text-navy-800 bg-navy-50",
    },
    {
      label: "Cancer Cell Lines",
      value: summary?.available_cell_lines ?? 0,
      icon: Dna,
      accent: "text-navy-800 bg-navy-50",
    },
    {
      label: "Model Status",
      value: summary?.model_status || "Unknown",
      icon: Cpu,
      accent:
        summary?.model_status === "Ready"
          ? "text-emerald-700 bg-emerald-50"
          : "text-amber-700 bg-amber-50",
    },
    {
      label: "Last Prediction",
      value: summary?.last_prediction_date
        ? new Date(summary.last_prediction_date).toLocaleDateString()
        : "None yet",
      sub: summary?.last_prediction_summary,
      icon: Clock,
      accent: "text-xai-700 bg-xai-50",
    },
    {
      label: "Saved Reports",
      value: summary?.saved_reports ?? 0,
      icon: FileSpreadsheet,
      accent: "text-tealsci-700 bg-tealsci-50",
    },
  ];

  const ov = summary?.model_overview || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-navy-900">Welcome to PathDSP</h2>
          <p className="text-sm text-slate-600">
            Explore cancer drug sensitivity through pathway-based deep learning.
          </p>
        </div>
        <Link to="/predict" className="sci-btn-teal">
          <PlusCircle className="h-4 w-4" />
          New Prediction
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* 6 Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="sci-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {c.label}
                </span>
                <div className={`rounded-lg p-2 ${c.accent}`}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <div className="mt-3 text-xl font-bold text-navy-900">{c.value}</div>
              {c.sub && <div className="mt-1 truncate text-[11px] text-slate-500">{c.sub}</div>}
            </div>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="sci-card p-5">
          <h3 className="text-sm font-bold text-navy-900">Drug Sensitivity Overview</h3>
          <p className="mb-4 text-xs text-slate-500">
            Mean predicted -log10(IC50) response across compounds you have evaluated
          </p>
          {activity.drug_sensitivity_overview.length === 0 ? (
            <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500">
              Run predictions to populate drug response averages.
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={activity.drug_sensitivity_overview}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="drug_name" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="mean_predicted_response" name="Mean -log10(IC50)" fill="#0d9488" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="sci-card p-5">
          <h3 className="text-sm font-bold text-navy-900">Prediction Activity</h3>
          <p className="mb-4 text-xs text-slate-500">Number of predictions executed over time</p>
          {activity.activity_over_time.length === 0 ? (
            <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500">
              No prediction history recorded yet.
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={activity.activity_over_time}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="predictions" name="Predictions" stroke="#0f2942" strokeWidth={2.5} dot={{ r: 4 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Model Overview + Quick Actions */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="sci-card p-5 lg:col-span-7">
          <h3 className="mb-3 text-sm font-bold text-navy-900">Model Overview</h3>
          <div className="grid gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Architecture</div>
              <div className="mt-1 font-mono text-xs font-semibold text-navy-900">
                {ov.architecture || "Not trained"}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Training Dataset</div>
              <div className="mt-1 font-semibold text-navy-900">{ov.training_dataset || "Unavailable"}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Input Features / Pathways</div>
              <div className="mt-1 font-semibold text-navy-900">
                {ov.input_dim || 0} features &bull; {ov.pathway_count || 0} pathways
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Model Version &amp; Date</div>
              <div className="mt-1 font-mono text-xs font-semibold text-navy-900">
                {ov.version || "None"}{" "}
                {ov.last_training_date ? `(${new Date(ov.last_training_date).toLocaleDateString()})` : ""}
              </div>
            </div>
          </div>
        </div>

        <div className="sci-card p-5 lg:col-span-5">
          <h3 className="mb-3 text-sm font-bold text-navy-900">Quick Actions</h3>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <Link to="/predict" className="sci-btn-primary justify-between">
              <span>New Prediction</span>
              <PlusCircle className="h-4 w-4" />
            </Link>
            <Link to="/datasets" className="sci-btn-secondary justify-between">
              <span>Upload Dataset</span>
              <Database className="h-4 w-4 text-tealsci-600" />
            </Link>
            <Link to="/history" className="sci-btn-secondary justify-between">
              <span>View History</span>
              <History className="h-4 w-4 text-navy-700" />
            </Link>
            <Link to="/pathways" className="sci-btn-secondary justify-between">
              <span>Explore Pathways</span>
              <GitBranch className="h-4 w-4 text-xai-600" />
            </Link>
          </div>
        </div>
      </div>

      {/* Recent Predictions Table */}
      <div className="sci-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <h3 className="text-sm font-bold text-navy-900">Recent Predictions</h3>
          <Link to="/history" className="inline-flex items-center gap-1 text-xs font-semibold text-tealsci-600 hover:underline">
            View all <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        {recent.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No predictions have been executed yet. Start a prediction to populate this table.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">ID</th>
                  <th className="px-5 py-3">Drug</th>
                  <th className="px-5 py-3">Cell Line</th>
                  <th className="px-5 py-3">Predicted Response</th>
                  <th className="px-5 py-3">Date</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recent.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-mono text-xs text-slate-600">#{row.id}</td>
                    <td className="px-5 py-3 font-semibold text-navy-900">{row.drug_name}</td>
                    <td className="px-5 py-3 text-slate-700">{row.cell_line_name}</td>
                    <td className="px-5 py-3 font-mono text-xs font-semibold text-tealsci-700">
                      {row.predicted_response.toFixed(4)} ({row.response_scale})
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {new Date(row.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3">
                      <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                        {row.status}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to={`/predictions/${row.id}`}
                        className="text-xs font-semibold text-tealsci-600 hover:underline"
                      >
                        View Details
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
