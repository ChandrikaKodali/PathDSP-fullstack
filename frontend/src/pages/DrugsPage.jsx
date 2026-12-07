import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { FlaskConical, Search } from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

export default function DrugsPage() {
  const [searchParams] = useSearchParams();
  const [drugs, setDrugs] = useState([]);
  const [search, setSearch] = useState(searchParams.get("search") || "");
  const [source, setSource] = useState("all");
  const [sortBy, setSortBy] = useState("drug_name");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      try {
        const { data } = await api.get("/api/drugs", {
          params: {
            search: search.trim() || undefined,
            dataset_source: source !== "all" ? source : undefined,
            sort_by: sortBy,
            limit: 500,
          },
        });
        if (active) setDrugs(data);
      } catch (err) {
        if (active) setError(getApiErrorMessage(err, "Failed to load drugs."));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [search, source, sortBy]);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Anticancer Drug Database</h2>
        <p className="text-sm text-slate-600">
          Inspect canonical SMILES, physicochemical properties, primary targets, and pathway availability.
        </p>
      </div>

      <div className="sci-card grid gap-3 p-4 sm:grid-cols-4">
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search drug name, identifier, target gene..."
            className="sci-input pl-9"
          />
        </div>
        <select value={source} onChange={(e) => setSource(e.target.value)} className="sci-input">
          <option value="all">All Sources</option>
          <option value="GDSC">GDSC</option>
          <option value="CCLE">CCLE</option>
          <option value="Custom">Custom</option>
        </select>
        <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="sci-input">
          <option value="drug_name">Sort by Name</option>
          <option value="molecular_weight">Sort by Molecular Weight</option>
          <option value="drug_identifier">Sort by Identifier</option>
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
                  <th className="px-4 py-3">Drug Name</th>
                  <th className="px-4 py-3">Identifier</th>
                  <th className="px-4 py-3">Formula / MW</th>
                  <th className="px-4 py-3">Targets</th>
                  <th className="px-4 py-3">Modalities</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {drugs.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-navy-900">
                      <div className="flex items-center gap-2">
                        <FlaskConical className="h-4 w-4 text-tealsci-600" />
                        {d.drug_name}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{d.drug_identifier}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {d.molecular_formula || "Unavailable"}
                      {d.molecular_weight ? ` (${d.molecular_weight.toFixed(1)} g/mol)` : ""}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {(d.targets || []).slice(0, 4).map((t) => (
                          <span key={t} className="rounded bg-tealsci-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-tealsci-700">
                            {t}
                          </span>
                        ))}
                        {(!d.targets || d.targets.length === 0) && (
                          <span className="text-xs text-slate-400">Unavailable</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span className={`mr-1 rounded px-1.5 py-0.5 font-semibold ${d.has_chem_features ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>
                        CHEM
                      </span>
                      <span className={`rounded px-1.5 py-0.5 font-semibold ${d.has_dgnet_features ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>
                        DG-Net
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs font-medium text-slate-600">{d.dataset_source}</td>
                    <td className="px-4 py-3 text-right">
                      <Link to={`/drugs/${d.id}`} className="font-semibold text-tealsci-600 hover:underline">
                        Inspect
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
