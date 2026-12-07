import React, { useEffect, useMemo, useState } from "react";
import { GitBranch, Search } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { getApiErrorMessage } from "../services/api";

export default function PathwaysPage() {
  const [pathways, setPathways] = useState([]);
  const [globalShap, setGlobalShap] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [featureCat, setFeatureCat] = useState("all");
  const [sortBy, setSortBy] = useState("pathway_name");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const [pwRes, gsRes] = await Promise.allSettled([
          api.get("/api/pathways"),
          api.get("/api/explanations/global"),
        ]);
        if (pwRes.status === "fulfilled") {
          setPathways(pwRes.value.data);
          if (pwRes.value.data.length > 0) {
            api.get(`/api/pathways/${pwRes.value.data[0].id}`).then((r) => setSelectedDetail(r.data)).catch(() => {});
          }
        }
        if (gsRes.status === "fulfilled") {
          setGlobalShap(gsRes.value.data);
        }
      } catch (err) {
        setError(getApiErrorMessage(err, "Failed to load pathways."));
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const importanceByPid = useMemo(() => {
    const map = {};
    for (const item of globalShap?.top_pathways || []) {
      map[item.pathway_identifier] = item.total_importance;
    }
    return map;
  }, [globalShap]);

  const categories = useMemo(
    () => ["all", ...new Set(pathways.map((p) => p.pathway_category))],
    [pathways]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = pathways.filter((p) => {
      if (category !== "all" && p.pathway_category !== category) return false;
      if (!q) return true;
      return (
        p.pathway_name.toLowerCase().includes(q) ||
        p.pathway_identifier.toLowerCase().includes(q) ||
        (p.genes || []).join(",").toLowerCase().includes(q)
      );
    });
    return [...list].sort((a, b) => {
      if (sortBy === "gene_count") return b.gene_count - a.gene_count;
      if (sortBy === "importance") {
        return (importanceByPid[b.pathway_identifier] || 0) - (importanceByPid[a.pathway_identifier] || 0);
      }
      return a.pathway_name.localeCompare(b.pathway_name);
    });
  }, [pathways, category, search, sortBy, importanceByPid]);

  const selectPathway = async (id) => {
    try {
      const { data } = await api.get(`/api/pathways/${id}`);
      setSelectedDetail(data);
    } catch {
      // ignore
    }
  };

  const chartData = (globalShap?.top_pathways || []).slice(0, 12).map((p) => ({
    name: p.pathway_name.length > 26 ? `${p.pathway_name.slice(0, 26)}...` : p.pathway_name,
    importance: p.total_importance,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Cancer Pathway Analysis</h2>
        <p className="text-sm text-slate-600">
          Explore the {pathways.length} curated cancer signaling pathways powering DG-Net, EXP, MUT-Net, and CNV-Net.
        </p>
      </div>

      {/* Filters */}
      <div className="sci-card grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search pathway name, ID, or gene (e.g., TP53, EGFR)..."
            className="sci-input pl-9"
          />
        </div>
        <select value={category} onChange={(e) => setCategory(e.target.value)} className="sci-input">
          {categories.map((c) => (
            <option key={c} value={c}>
              {c === "all" ? "All Pathway Categories" : c}
            </option>
          ))}
        </select>
        <select value={featureCat} onChange={(e) => setFeatureCat(e.target.value)} className="sci-input">
          <option value="all">All PathDSP Modalities</option>
          <option value="DG-Net">Drug-Associated (DG-Net)</option>
          <option value="EXP">Gene Expression (EXP)</option>
          <option value="MUT-Net">Somatic Mutation (MUT-Net)</option>
          <option value="CNV-Net">Copy Number (CNV-Net)</option>
        </select>
        <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="sci-input">
          <option value="pathway_name">Sort: Name</option>
          <option value="gene_count">Sort: Gene Count</option>
          <option value="importance">Sort: Global SHAP Importance</option>
        </select>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>
      )}

      {/* Charts + Interactive Pathway-Gene Network */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="sci-card p-5 lg:col-span-6">
          <h3 className="mb-1 text-sm font-bold text-navy-900">Top Ranked Pathways by Global SHAP Importance</h3>
          <p className="mb-4 text-xs text-slate-500">
            Aggregated |SHAP| contribution across evaluated model samples ({featureCat === "all" ? "All Modalities" : featureCat})
          </p>
          {chartData.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={170} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="importance" name="Total |SHAP|" fill="#0d9488" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500">
              Train or load a model to view global pathway SHAP rankings.
            </div>
          )}
        </div>

        <div className="sci-card p-5 lg:col-span-6">
          <h3 className="mb-1 text-sm font-bold text-navy-900">Interactive Pathway–Gene Network</h3>
          {selectedDetail ? (
            <>
              <p className="mb-3 text-xs text-slate-600">
                <strong>{selectedDetail.pathway_name}</strong> ({selectedDetail.pathway_identifier}) &bull; {selectedDetail.gene_count} genes
              </p>
              <svg viewBox="0 0 420 260" className="w-full rounded-lg border border-slate-200 bg-slate-50">
                {(() => {
                  const nodes = selectedDetail.network?.nodes || [];
                  const cx = 210;
                  const cy = 130;
                  const r = 95;
                  const coords = {};
                  nodes.forEach((n, idx) => {
                    if (idx === 0) {
                      coords[n.id] = { x: cx, y: cy };
                    } else {
                      const angle = ((idx - 1) / Math.max(nodes.length - 1, 1)) * Math.PI * 2;
                      coords[n.id] = { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) };
                    }
                  });
                  return (
                    <>
                      {(selectedDetail.network?.edges || []).map((e, i) => {
                        const a = coords[e.source];
                        const b = coords[e.target];
                        if (!a || !b) return null;
                        return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#94a3b8" strokeWidth="1.2" opacity="0.7" />;
                      })}
                      {nodes.map((n, i) => {
                        const pos = coords[n.id];
                        return (
                          <g key={n.id}>
                            <circle cx={pos.x} cy={pos.y} r={i === 0 ? 15 : 10} fill={i === 0 ? "#0f2942" : "#0d9488"} />
                            <text x={pos.x} y={pos.y + (i === 0 ? 25 : 20)} textAnchor="middle" fontSize="9" fontWeight="600" fill="#1e293b">
                              {n.id}
                            </text>
                          </g>
                        );
                      })}
                    </>
                  );
                })()}
              </svg>
            </>
          ) : (
            <p className="text-xs text-slate-500">Select a pathway from the table below to inspect its gene network.</p>
          )}
        </div>
      </div>

      {/* Pathways Table */}
      <div className="sci-card overflow-hidden">
        {loading ? (
          <div className="flex h-48 items-center justify-center">
            <div className="h-7 w-7 animate-spin rounded-full border-4 border-navy-800 border-t-transparent" />
          </div>
        ) : (
          <div className="max-h-[480px] overflow-auto">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="sticky top-0 bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Identifier</th>
                  <th className="px-4 py-3">Pathway Name</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Genes</th>
                  <th className="px-4 py-3">Global |SHAP|</th>
                  <th className="px-4 py-3 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((pw) => (
                  <tr
                    key={pw.id}
                    onClick={() => selectPathway(pw.id)}
                    className={`cursor-pointer hover:bg-tealsci-50/40 ${
                      selectedDetail?.id === pw.id ? "bg-tealsci-50/60" : ""
                    }`}
                  >
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-600">{pw.pathway_identifier}</td>
                    <td className="px-4 py-2.5 font-semibold text-navy-900">
                      <div className="flex items-center gap-2">
                        <GitBranch className="h-3.5 w-3.5 text-tealsci-600" />
                        {pw.pathway_name}
                      </div>
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-600">{pw.pathway_category}</td>
                    <td className="px-4 py-2.5 font-mono text-xs">{pw.gene_count}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-xai-700">
                      {importanceByPid[pw.pathway_identifier] !== undefined
                        ? importanceByPid[pw.pathway_identifier].toFixed(5)
                        : "—"}
                    </td>
                    <td className="px-4 py-2.5 text-right text-xs font-semibold text-tealsci-600">
                      Network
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
