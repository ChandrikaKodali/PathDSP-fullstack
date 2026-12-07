import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Eye, Search, Trash2 } from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

export default function HistoryPage() {
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState("desc");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(0);
  const pageSize = 10;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchHistory = async () => {
    setLoading(true);
    setError("");
    try {
      const params = {
        limit: pageSize,
        offset: page * pageSize,
        sort_by: sortBy,
        sort_dir: sortDir,
      };
      if (search.trim()) params.search = search.trim();
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) params.date_to = dateTo;
      const { data } = await api.get("/api/predictions", { params });
      setRows(data);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load prediction history."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, [page, sortBy, sortDir]);

  const handleDelete = async (id) => {
    if (!window.confirm(`Delete prediction #${id}?`)) return;
    try {
      await api.delete(`/api/predictions/${id}`);
      fetchHistory();
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to delete prediction."));
    }
  };

  const handleDownloadCsv = async (id) => {
    const res = await api.get(`/api/predictions/${id}/report/csv`, { responseType: "blob" });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = `pathdsp_prediction_${id}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Prediction History</h2>
        <p className="text-sm text-slate-600">
          Review, filter, export, or delete your persisted drug sensitivity predictions.
        </p>
      </div>

      {/* Filters */}
      <div className="sci-card grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by drug or cell line..."
            className="sci-input pl-9"
          />
        </div>
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          className="sci-input"
          aria-label="Date from"
        />
        <input
          type="date"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          className="sci-input"
          aria-label="Date to"
        />
        <select
          value={`${sortBy}:${sortDir}`}
          onChange={(e) => {
            const [sb, sd] = e.target.value.split(":");
            setSortBy(sb);
            setSortDir(sd);
          }}
          className="sci-input"
        >
          <option value="created_at:desc">Newest First</option>
          <option value="created_at:asc">Oldest First</option>
          <option value="predicted_response:desc">Highest Response</option>
          <option value="predicted_response:asc">Lowest Response</option>
        </select>
        <button
          onClick={() => {
            setPage(0);
            fetchHistory();
          }}
          className="sci-btn-primary"
        >
          Apply Filters
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="sci-card overflow-hidden">
        {loading ? (
          <div className="flex h-48 items-center justify-center">
            <div className="h-7 w-7 animate-spin rounded-full border-4 border-navy-800 border-t-transparent" />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No matching prediction records found.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">ID</th>
                  <th className="px-4 py-3">Drug</th>
                  <th className="px-4 py-3">Cell Line</th>
                  <th className="px-4 py-3">Predicted Response</th>
                  <th className="px-4 py-3">Model Version</th>
                  <th className="px-4 py-3">Date &amp; Time</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs">#{r.id}</td>
                    <td className="px-4 py-3 font-semibold text-navy-900">{r.drug_name}</td>
                    <td className="px-4 py-3">{r.cell_line_name}</td>
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-tealsci-700">
                      {r.predicted_response.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{r.model_version}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <Link
                          to={`/predictions/${r.id}`}
                          className="rounded-md bg-navy-50 p-1.5 text-navy-800 hover:bg-navy-100"
                          title="View Details & SHAP"
                        >
                          <Eye className="h-4 w-4" />
                        </Link>
                        <button
                          onClick={() => handleDownloadCsv(r.id)}
                          className="rounded-md bg-tealsci-50 p-1.5 text-tealsci-700 hover:bg-tealsci-100"
                          title="Download CSV"
                        >
                          <Download className="h-4 w-4" />
                        </button>
                        <button
                          onClick={() => handleDelete(r.id)}
                          className="rounded-md bg-rose-50 p-1.5 text-rose-600 hover:bg-rose-100"
                          title="Delete Prediction"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
          <span>Page {page + 1}</span>
          <div className="flex gap-2">
            <button
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              className="sci-btn-secondary py-1.5 text-xs"
            >
              Previous
            </button>
            <button
              disabled={rows.length < pageSize}
              onClick={() => setPage((p) => p + 1)}
              className="sci-btn-secondary py-1.5 text-xs"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
