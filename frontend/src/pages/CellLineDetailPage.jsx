import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { getApiErrorMessage } from "../services/api";

export default function CellLineDetailPage() {
  const { cellLineId } = useParams();
  const [cell, setCell] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get(`/api/cell-lines/${cellLineId}`)
      .then((res) => setCell(res.data))
      .catch((err) => setError(getApiErrorMessage(err, "Failed to load cell-line details.")))
      .finally(() => setLoading(false));
  }, [cellLineId]);

  if (loading) {
    return (
      <div className="flex h-56 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-navy-800 border-t-transparent" />
      </div>
    );
  }

  if (error || !cell) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error || "Cell line not found."}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link to="/cell-lines" className="inline-flex items-center gap-1 text-xs font-semibold text-tealsci-600 hover:underline">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Cancer Cell Lines
      </Link>

      <div className="sci-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <span className="rounded bg-navy-50 px-2 py-0.5 font-mono text-xs font-semibold text-navy-700">
              {cell.cell_line_identifier}
            </span>
            <h2 className="mt-2 text-2xl font-bold text-navy-900">{cell.cell_line_name}</h2>
            <p className="text-sm text-slate-600">
              {cell.cancer_type || "Unknown Cancer Type"} &bull; {cell.tissue_type || "Unknown Tissue"} &bull; Source: {cell.dataset_source}
            </p>
          </div>
          <div className="flex gap-2 text-xs">
            <span className={`rounded-lg px-3 py-1.5 font-semibold ${cell.has_expression ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
              EXP: {cell.has_expression ? "Loaded" : "Unavailable"}
            </span>
            <span className={`rounded-lg px-3 py-1.5 font-semibold ${cell.has_mutation ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
              MUT: {cell.has_mutation ? "Loaded" : "Unavailable"}
            </span>
            <span className={`rounded-lg px-3 py-1.5 font-semibold ${cell.has_cnv ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
              CNV: {cell.has_cnv ? "Loaded" : "Unavailable"}
            </span>
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="sci-card p-6">
          <h3 className="mb-2 text-sm font-bold text-navy-900">Gene Expression Profile Summary</h3>
          {cell.expression_summary ? (
            <>
              <p className="mb-4 text-xs text-slate-500">
                {cell.expression_summary.gene_count} measured genes &bull; Top expressed transcripts
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cell.expression_summary.top_expressed_genes}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="gene" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="value" name="Expression" fill="#0d9488" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-500">
              Gene expression data has not been imported for this cell line.
            </p>
          )}
        </div>

        <div className="space-y-6">
          <div className="sci-card p-6">
            <h3 className="mb-2 text-sm font-bold text-navy-900">Somatic Mutations</h3>
            {cell.mutation_summary ? (
              <div className="flex flex-wrap gap-1.5">
                {cell.mutation_summary.mutated_genes.map((g) => (
                  <span key={g} className="rounded bg-rose-50 px-2 py-0.5 font-mono text-xs font-semibold text-rose-700">
                    {g}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">Somatic mutation data unavailable for this cell line.</p>
            )}
          </div>

          <div className="sci-card p-6">
            <h3 className="mb-2 text-sm font-bold text-navy-900">GISTIC Copy Number Alterations</h3>
            {cell.cnv_summary ? (
              <div className="space-y-3 text-xs">
                <div>
                  <span className="font-semibold text-slate-600">Amplifications (+2): </span>
                  {cell.cnv_summary.amplifications.length > 0
                    ? cell.cnv_summary.amplifications.join(", ")
                    : "None detected in measured panel"}
                </div>
                <div>
                  <span className="font-semibold text-slate-600">Homozygous Deletions (-2): </span>
                  {cell.cnv_summary.deletions.length > 0
                    ? cell.cnv_summary.deletions.join(", ")
                    : "None detected in measured panel"}
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500">CNV profile unavailable for this cell line.</p>
            )}
          </div>
        </div>
      </div>

      {/* ssGSEA Pathway Enrichment Information */}
      <div className="sci-card p-6">
        <h3 className="mb-1 text-sm font-bold text-navy-900">Top Enriched Cancer Pathways (ssGSEA EXP)</h3>
        <p className="mb-4 text-xs text-slate-500">
          Computed via single-sample Gene Set Enrichment Analysis on {cell.cell_line_name} expression profile
        </p>
        {cell.pathway_enrichment?.length > 0 ? (
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3 text-xs">
            {cell.pathway_enrichment.map((pw) => (
              <div key={pw.pathway_identifier} className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                <div className="min-w-0 pr-2">
                  <div className="truncate font-semibold text-navy-900">{pw.pathway_name}</div>
                  <div className="font-mono text-[10px] text-slate-500">{pw.pathway_identifier}</div>
                </div>
                <span className={`font-mono font-bold ${pw.enrichment_score >= 0 ? "text-tealsci-700" : "text-rose-600"}`}>
                  {pw.enrichment_score >= 0 ? `+${pw.enrichment_score.toFixed(3)}` : pw.enrichment_score.toFixed(3)}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-slate-500">Pathway enrichment requires gene expression data for this cell line.</p>
        )}
      </div>
    </div>
  );
}
