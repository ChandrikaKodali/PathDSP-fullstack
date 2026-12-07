import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

export default function DrugDetailPage() {
  const { drugId } = useParams();
  const [drug, setDrug] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get(`/api/drugs/${drugId}`)
      .then((res) => setDrug(res.data))
      .catch((err) => setError(getApiErrorMessage(err, "Failed to load drug details.")))
      .finally(() => setLoading(false));
  }, [drugId]);

  if (loading) {
    return (
      <div className="flex h-56 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-navy-800 border-t-transparent" />
      </div>
    );
  }

  if (error || !drug) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error || "Drug not found."}
      </div>
    );
  }

  const activeSet = new Set(drug.active_fingerprint_bits || []);

  return (
    <div className="space-y-6">
      <Link to="/drugs" className="inline-flex items-center gap-1 text-xs font-semibold text-tealsci-600 hover:underline">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Drug Database
      </Link>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="sci-card space-y-4 p-6 lg:col-span-5">
          <div>
            <span className="rounded bg-navy-50 px-2 py-0.5 font-mono text-xs font-semibold text-navy-700">
              {drug.drug_identifier}
            </span>
            <h2 className="mt-2 text-2xl font-bold text-navy-900">{drug.drug_name}</h2>
            <p className="text-xs text-slate-500">{drug.mechanism_of_action || "Anticancer compound"}</p>
          </div>

          {drug.structure_svg ? (
            <div
              className="flex justify-center rounded-xl border border-slate-200 bg-white p-3"
              dangerouslySetInnerHTML={{ __html: drug.structure_svg }}
            />
          ) : (
            <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500">
              2D structure unavailable (no valid SMILES).
            </div>
          )}

          <div className="space-y-2 text-xs">
            <div>
              <span className="font-semibold text-slate-500">Canonical SMILES:</span>
              <div className="mt-1 rounded bg-slate-50 p-2 font-mono text-[11px] break-all text-slate-700">
                {drug.canonical_smiles || drug.smiles || "Unavailable"}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2 pt-2">
              <div className="rounded bg-slate-50 p-2.5">
                <div className="text-[11px] text-slate-500">Formula</div>
                <div className="font-mono font-bold text-navy-900">{drug.molecular_formula || "Unavailable"}</div>
              </div>
              <div className="rounded bg-slate-50 p-2.5">
                <div className="text-[11px] text-slate-500">Molecular Weight</div>
                <div className="font-mono font-bold text-navy-900">
                  {drug.molecular_weight ? `${drug.molecular_weight.toFixed(2)} g/mol` : "Unavailable"}
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="space-y-6 lg:col-span-7">
          {/* 256-bit Morgan Fingerprint Matrix */}
          <div className="sci-card p-6">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-navy-900">256-bit Morgan Fingerprint (Radius = 2)</h3>
                <p className="text-xs text-slate-500">
                  {activeSet.size} active bits out of 256 RDKit structural hash positions
                </p>
              </div>
            </div>
            <div className="grid grid-cols-16 gap-1" style={{ gridTemplateColumns: "repeat(32, minmax(0, 1fr))" }}>
              {Array.from({ length: 256 }, (_, idx) => (
                <div
                  key={idx}
                  title={`Bit ${idx}: ${activeSet.has(idx) ? "1 (Present)" : "0 (Absent)"}`}
                  className={`h-2.5 rounded-[2px] ${activeSet.has(idx) ? "bg-tealsci-600" : "bg-slate-200"}`}
                />
              ))}
            </div>
          </div>

          {/* Targets & Associated Pathways */}
          <div className="sci-card p-6">
            <h3 className="mb-3 text-sm font-bold text-navy-900">Target Genes &amp; Enriched Pathways</h3>
            <div className="mb-4 flex flex-wrap gap-2">
              {(drug.targets || []).map((t) => (
                <span key={t} className="rounded-md bg-navy-50 px-2.5 py-1 font-mono text-xs font-semibold text-navy-800">
                  {t}
                </span>
              ))}
            </div>

            {drug.associated_pathways?.length > 0 ? (
              <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-xs">
                {drug.associated_pathways.map((pw) => (
                  <div key={pw.pathway_identifier} className="flex items-center justify-between px-3.5 py-2.5">
                    <div>
                      <div className="font-semibold text-navy-900">{pw.pathway_name}</div>
                      <div className="text-[11px] text-slate-500">{pw.pathway_identifier} &bull; {pw.pathway_category}</div>
                    </div>
                    <span className="rounded bg-tealsci-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-tealsci-700">
                      Targets: {pw.overlapping_targets.join(", ")}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">No overlapping pathway annotations recorded.</p>
            )}
          </div>

          {/* Available Prediction Records */}
          <div className="sci-card p-6">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-bold text-navy-900">Your Prediction Records for {drug.drug_name}</h3>
              <Link to="/predict" className="text-xs font-semibold text-tealsci-600 hover:underline">
                Run New Prediction &rarr;
              </Link>
            </div>
            {drug.prediction_records?.length > 0 ? (
              <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-xs">
                {drug.prediction_records.map((rec) => (
                  <div key={rec.id} className="flex items-center justify-between px-3.5 py-2.5">
                    <div>
                      <span className="font-semibold text-navy-900">{rec.cell_line_name}</span>
                      <span className="ml-2 text-slate-500">
                        {new Date(rec.created_at).toLocaleDateString()}
                      </span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-mono font-bold text-tealsci-700">
                        {rec.predicted_response.toFixed(4)} ({rec.response_scale})
                      </span>
                      <Link to={`/predictions/${rec.id}`} className="font-semibold text-navy-800 hover:underline">
                        View
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                No prediction records found yet for this compound under your account.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
