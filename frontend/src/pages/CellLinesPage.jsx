import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Dna, Search } from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

export default function CellLinesPage() {
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      try {
        const { data } = await api.get("/api/cell-lines", {
          params: {
            search: search.trim() || undefined,
            dataset_source: source !== "all" ? source : undefined,
            limit: 1200,
          },
        });
        if (active) setRows(data);
      } catch (err) {
        if (active) setError(getApiErrorMessage(err, "Failed to load cancer cell lines."));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [search, source]);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Cancer Cell-Line Database</h2>
        <p className="text-sm text-slate-600">
          Browse cancer cell lines and verify availability of expression, somatic mutation, and CNV profiles.
        </p>
      </div>

      <div className="sci-card grid gap-3 p-4 sm:grid-cols-3">
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search cell line name, identifier, cancer type, tissue..."
            className="sci-input pl-9"
          />
        </div>
        <select value={source} onChange={(e) => setSource(e.target.value)} className="sci-input">
          <option value="all">All Datasets</option>
          <option value="GDSC">GDSC</option>
          <option value="CCLE">CCLE</option>
          <option value="Custom">Custom</option>
        </select>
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
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Cell Line</th>
                  <th className="px-4 py-3">Identifier</th>
                  <th className="px-4 py-3">Cancer Type</th>
                  <th className="px-4 py-3">Tissue</th>
                  <th className="px-4 py-3">Omics Availability</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3 text-right">Profile</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((cl) => (
                  <tr key={cl.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-navy-900">
                      <div className="flex items-center gap-2">
                        <Dna className="h-4 w-4 text-navy-700" />
                        {cl.cell_line_name}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{cl.cell_line_identifier}</td>
                    <td className="px-4 py-3 text-slate-700">{cl.cancer_type || "Unavailable"}</td>
                    <td className="px-4 py-3 text-slate-600">{cl.tissue_type || "Unavailable"}</td>
                    <td className="px-4 py-3 text-xs">
                      <span className={`mr-1 rounded px-1.5 py-0.5 font-semibold ${cl.has_expression ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-400"}`}>
                        EXP
                      </span>
                      <span className={`mr-1 rounded px-1.5 py-0.5 font-semibold ${cl.has_mutation ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-400"}`}>
                        MUT
                      </span>
                      <span className={`rounded px-1.5 py-0.5 font-semibold ${cl.has_cnv ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-400"}`}>
                        CNV
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs font-medium text-slate-600">{cl.dataset_source}</td>
                    <td className="px-4 py-3 text-right">
                      <Link to={`/cell-lines/${cl.id}`} className="font-semibold text-tealsci-600 hover:underline">
                        View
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
