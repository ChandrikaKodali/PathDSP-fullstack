import React, { useEffect, useState } from "react";
import { CheckCircle2, Database, Eye, Play, Trash2, Upload, XCircle } from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

const DATASET_TYPES = [
  { value: "drug_response", label: "Drug Response (GDSC / CCLE IC50 CSV)" },
  { value: "gene_expression", label: "Gene Expression Matrix (EXP CSV)" },
  { value: "somatic_mutation", label: "Somatic Mutation Profiles (MUT CSV)" },
  { value: "cnv", label: "Copy Number Variation (GISTIC CNV CSV)" },
  { value: "drug_info", label: "Drug Information & SMILES CSV" },
  { value: "drug_targets", label: "Drug-Target Interactions CSV" },
  { value: "pathway_data", label: "Pathway Gene Sets (PID / KEGG CSV)" },
  { value: "ppi_network", label: "STRING PPI Interactions CSV" },
];

export default function DatasetsPage() {
  const [datasets, setDatasets] = useState([]);
  const [preview, setPreview] = useState(null);
  const [datasetName, setDatasetName] = useState("");
  const [datasetType, setDatasetType] = useState("drug_response");
  const [source, setSource] = useState("GDSC");
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [infoMsg, setInfoMsg] = useState("");

  const loadDatasets = async () => {
    try {
      const { data } = await api.get("/api/datasets");
      setDatasets(data);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load datasets."));
    }
  };

  useEffect(() => {
    loadDatasets();
  }, []);

  const handleUpload = async (e) => {
    e.preventDefault();
    setError("");
    setInfoMsg("");
    if (!file) {
      setError("Please choose a CSV or TSV file.");
      return;
    }
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("dataset_name", datasetName.trim() || file.name);
      fd.append("dataset_type", datasetType);
      fd.append("source", source);
      await api.post("/api/datasets/upload", fd);
      setInfoMsg("Dataset uploaded and validated.");
      setDatasetName("");
      setFile(null);
      await loadDatasets();
    } catch (err) {
      setError(getApiErrorMessage(err, "Dataset upload failed."));
    } finally {
      setUploading(false);
    }
  };

  const handleValidate = async (id) => {
    setError("");
    try {
      await api.post(`/api/datasets/${id}/validate`);
      await loadDatasets();
    } catch (err) {
      setError(getApiErrorMessage(err, "Validation failed."));
    }
  };

  const handleProcess = async (id) => {
    setError("");
    setInfoMsg("");
    try {
      const { data } = await api.post(`/api/datasets/${id}/process`);
      setInfoMsg(`Processed ${data.processing_summary.ingested_records} records into PathDSP store.`);
      await loadDatasets();
    } catch (err) {
      setError(getApiErrorMessage(err, "Processing failed."));
    }
  };

  const handlePreview = async (id) => {
    try {
      const { data } = await api.get(`/api/datasets/${id}`);
      setPreview(data);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load preview."));
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm(`Remove dataset #${id}?`)) return;
    try {
      await api.delete(`/api/datasets/${id}`);
      if (preview?.id === id) setPreview(null);
      await loadDatasets();
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to remove dataset."));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Dataset Management</h2>
        <p className="text-sm text-slate-600">
          Import, validate, preview, and process GDSC, CCLE, PID/KEGG pathway, STRING PPI, and custom omics CSVs.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>
      )}
      {infoMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{infoMsg}</div>
      )}

      {/* Upload Form */}
      <form onSubmit={handleUpload} className="sci-card space-y-4 p-5">
        <div className="flex items-center gap-2 text-sm font-bold text-navy-900">
          <Upload className="h-4 w-4 text-tealsci-600" />
          Import Research Dataset (CSV / TSV)
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <input
            value={datasetName}
            onChange={(e) => setDatasetName(e.target.value)}
            placeholder="Dataset Name (e.g., GDSC2 Response)"
            className="sci-input"
          />
          <select value={datasetType} onChange={(e) => setDatasetType(e.target.value)} className="sci-input">
            {DATASET_TYPES.map((t) => (
              <option key={t.value} value={t.value}>{t.label}</option>
            ))}
          </select>
          <select value={source} onChange={(e) => setSource(e.target.value)} className="sci-input">
            <option value="GDSC">GDSC</option>
            <option value="CCLE">CCLE</option>
            <option value="PID">PID / KEGG</option>
            <option value="STRING">STRING</option>
            <option value="Custom">Custom</option>
          </select>
          <input
            type="file"
            accept=".csv,.tsv"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            className="block w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-navy-800 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-white"
          />
        </div>
        <div className="flex justify-end">
          <button type="submit" disabled={uploading} className="sci-btn-teal">
            <Database className="h-4 w-4" />
            {uploading ? "Uploading & Validating..." : "Upload Dataset"}
          </button>
        </div>
      </form>

      {/* Dataset Table */}
      <div className="sci-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Type / Source</th>
                <th className="px-4 py-3">Size / Shape</th>
                <th className="px-4 py-3">Validation</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {datasets.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No user-uploaded datasets yet. Upload a CSV above to import additional cohorts.
                  </td>
                </tr>
              ) : (
                datasets.map((ds) => (
                  <tr key={ds.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-navy-900">{ds.dataset_name}</div>
                      <div className="font-mono text-[11px] text-slate-500">{ds.filename}</div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span className="font-mono font-semibold text-navy-800">{ds.dataset_type}</span>
                      <div className="text-slate-500">{ds.source}</div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {(ds.file_size_bytes / 1024).toFixed(1)} KB &bull; {ds.row_count ?? "?"} &times; {ds.column_count ?? "?"}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {ds.validation_status === "valid" ? (
                        <span className="inline-flex items-center gap-1 rounded bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-700">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Valid
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded bg-rose-50 px-2 py-0.5 font-semibold text-rose-700" title={ds.validation_message}>
                          <XCircle className="h-3.5 w-3.5" /> Invalid
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs capitalize text-slate-700">{ds.processing_status}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-1.5">
                        <button onClick={() => handlePreview(ds.id)} className="rounded bg-slate-100 p-1.5 text-slate-700 hover:bg-slate-200" title="Preview">
                          <Eye className="h-4 w-4" />
                        </button>
                        <button onClick={() => handleValidate(ds.id)} className="rounded bg-navy-50 px-2 py-1 text-xs font-semibold text-navy-800 hover:bg-navy-100">
                          Validate
                        </button>
                        <button
                          onClick={() => handleProcess(ds.id)}
                          disabled={ds.validation_status !== "valid"}
                          className="inline-flex items-center gap-1 rounded bg-tealsci-50 px-2 py-1 text-xs font-semibold text-tealsci-700 hover:bg-tealsci-100 disabled:opacity-40"
                        >
                          <Play className="h-3 w-3" /> Process
                        </button>
                        <button onClick={() => handleDelete(ds.id)} className="rounded bg-rose-50 p-1.5 text-rose-600 hover:bg-rose-100" title="Remove">
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Preview Panel */}
      {preview && (
        <div className="sci-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-bold text-navy-900">Data Preview: {preview.dataset_name}</h3>
            <button onClick={() => setPreview(null)} className="text-xs font-semibold text-slate-500 hover:text-slate-800">
              Close
            </button>
          </div>
          <p className="mb-3 text-xs text-slate-500">{preview.validation_message}</p>
          {preview.preview_rows?.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono text-xs">
                <thead className="bg-slate-50">
                  <tr>
                    {preview.preview_columns.map((c) => (
                      <th key={c} className="px-3 py-2">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {preview.preview_rows.map((r, i) => (
                    <tr key={i}>
                      {preview.preview_columns.map((c) => (
                        <td key={c} className="px-3 py-2">{String(r[c] ?? "")}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
