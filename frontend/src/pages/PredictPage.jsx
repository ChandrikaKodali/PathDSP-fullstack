import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Database,
  Dna,
  FlaskConical,
  Loader2,
  Upload,
} from "lucide-react";
import api, { getApiErrorMessage } from "../services/api";

const ALL_MODALITIES = [
  { id: "CHEM", label: "Chemical Structure (CHEM)" },
  { id: "DG-Net", label: "Drug-Gene Network (DG-Net)" },
  { id: "EXP", label: "Gene Expression (EXP)" },
  { id: "MUT-Net", label: "Somatic Mutation (MUT-Net)" },
  { id: "CNV-Net", label: "Copy Number Variation (CNV-Net)" },
];

async function inspectCsvFile(file) {
  const text = await file.text();
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
  if (lines.length < 2) {
    return { valid: false, error: "CSV must include a header row and at least one data row.", rows: lines.length, cols: 0, missing: 0, ids: [] };
  }
  const headers = lines[0].split(",").map((h) => h.trim());
  let missing = 0;
  const ids = [];
  for (let i = 1; i < lines.length; i++) {
    const cells = lines[i].split(",");
    if (cells[0]) ids.push(cells[0].trim());
    for (const c of cells) {
      if (c.trim() === "" || c.trim().toLowerCase() === "na" || c.trim().toLowerCase() === "nan") missing++;
    }
  }
  return {
    valid: true,
    rows: lines.length - 1,
    cols: headers.length,
    missing,
    ids: [...new Set(ids)].slice(0, 6),
  };
}

export default function PredictPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState("database"); // database | upload
  const [datasetSource, setDatasetSource] = useState("ALL");
  const [drugs, setDrugs] = useState([]);
  const [cellLines, setCellLines] = useState([]);
  const [drugDetail, setDrugDetail] = useState(null);

  const [drugSearch, setDrugSearch] = useState("");
  const [cellSearch, setCellSearch] = useState("");
  const [selectedDrugId, setSelectedDrugId] = useState("");
  const [selectedCellId, setSelectedCellId] = useState("");
  const [modalities, setModalities] = useState(["CHEM", "DG-Net", "EXP", "MUT-Net", "CNV-Net"]);

  // Custom upload state
  const [customDrugName, setCustomDrugName] = useState("");
  const [customSmiles, setCustomSmiles] = useState("");
  const [customTargets, setCustomTargets] = useState("");
  const [customCellName, setCustomCellName] = useState("");
  const [customCancerType, setCustomCancerType] = useState("Lung Adenocarcinoma");
  const [expFileInfo, setExpFileInfo] = useState(null);
  const [mutFileInfo, setMutFileInfo] = useState(null);
  const [cnvFileInfo, setCnvFileInfo] = useState(null);

  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  useEffect(() => {
    async function fetchCatalogs() {
      try {
        const [dRes, cRes] = await Promise.all([
          api.get("/api/drugs", { params: { limit: 500 } }),
          api.get("/api/cell-lines", { params: { limit: 1500 } }),
        ]);
        setDrugs(dRes.data);
        setCellLines(cRes.data);
        const completeDrug = dRes.data.find((d) => d.has_chem_features && d.has_dgnet_features) || dRes.data[0];
        if (completeDrug) setSelectedDrugId(String(completeDrug.id));
        const completeCell = cRes.data.find((c) => c.has_expression && c.has_mutation && c.has_cnv) || cRes.data[0];
        if (completeCell) setSelectedCellId(String(completeCell.id));
      } catch (err) {
        setError(getApiErrorMessage(err, "Failed to load drugs and cell lines."));
      }
    }
    fetchCatalogs();
  }, []);

  useEffect(() => {
    if (!selectedDrugId) {
      setDrugDetail(null);
      return;
    }
    api
      .get(`/api/drugs/${selectedDrugId}`)
      .then((res) => setDrugDetail(res.data))
      .catch(() => setDrugDetail(null));
  }, [selectedDrugId]);

  const filteredDrugs = useMemo(() => {
    const q = drugSearch.trim().toLowerCase();
    return drugs.filter((d) => {
      const dsMatch = datasetSource === "ALL" || d.dataset_source === datasetSource;
      if (!dsMatch) return false;
      if (!q) return true;
      return (
        d.drug_name.toLowerCase().includes(q) ||
        d.drug_identifier.toLowerCase().includes(q) ||
        (d.targets || []).join(",").toLowerCase().includes(q)
      );
    });
  }, [drugs, drugSearch, datasetSource]);

  const filteredCells = useMemo(() => {
    const q = cellSearch.trim().toLowerCase();
    return cellLines.filter((c) => {
      const dsMatch = datasetSource === "ALL" || c.dataset_source === datasetSource;
      if (!dsMatch) return false;
      if (!q) return true;
      return (
        c.cell_line_name.toLowerCase().includes(q) ||
        c.cell_line_identifier.toLowerCase().includes(q) ||
        (c.cancer_type || "").toLowerCase().includes(q)
      );
    });
  }, [cellLines, cellSearch, datasetSource]);

  const selectedDrug = drugs.find((d) => String(d.id) === selectedDrugId);
  const selectedCell = cellLines.find((c) => String(c.id) === selectedCellId);

  const missingModalities = useMemo(() => {
    const miss = [];
    if (selectedDrug) {
      if (modalities.includes("CHEM") && !selectedDrug.has_chem_features) miss.push("CHEM (missing SMILES)");
      if (modalities.includes("DG-Net") && !selectedDrug.has_dgnet_features) miss.push("DG-Net (missing targets)");
    }
    if (selectedCell) {
      if (modalities.includes("EXP") && !selectedCell.has_expression) miss.push("EXP (missing expression)");
      if (modalities.includes("MUT-Net") && !selectedCell.has_mutation) miss.push("MUT-Net (missing mutations)");
      if (modalities.includes("CNV-Net") && !selectedCell.has_cnv) miss.push("CNV-Net (missing CNV)");
    }
    return miss;
  }, [selectedDrug, selectedCell, modalities]);

  const toggleModality = (id) => {
    setModalities((prev) => (prev.includes(id) ? prev.filter((m) => m !== id) : [...prev, id]));
  };

  const handleFileSelect = async (e, setter) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setter({ file, valid: false, error: "Only .csv files are accepted." });
      return;
    }
    const meta = await inspectCsvFile(file);
    setter({ file, ...meta });
  };

  const handlePredict = async () => {
    setError("");
    setRunning(true);
    try {
      if (mode === "database") {
        if (!selectedDrugId || !selectedCellId) {
          setError("Please select both an anticancer drug and a cancer cell line.");
          setRunning(false);
          return;
        }
        if (missingModalities.length > 0) {
          setError(`Required molecular features are unavailable: ${missingModalities.join(", ")}.`);
          setRunning(false);
          return;
        }
        const { data } = await api.post("/api/predictions/predict", {
          drug_id: Number(selectedDrugId),
          cell_line_id: Number(selectedCellId),
          dataset_source: selectedCell?.dataset_source || "GDSC",
          modalities,
        });
        navigate(`/predictions/${data.id}`);
      } else {
        if (!customDrugName.trim() || !customSmiles.trim() || !customTargets.trim() || !customCellName.trim()) {
          setError("Please fill in drug name, SMILES, target genes, and cell-line name.");
          setRunning(false);
          return;
        }
        if (!expFileInfo?.valid || !mutFileInfo?.valid || !cnvFileInfo?.valid) {
          setError("Please upload valid CSV files for Gene Expression, Somatic Mutation, and CNV.");
          setRunning(false);
          return;
        }
        const formData = new FormData();
        formData.append("drug_name", customDrugName.trim());
        formData.append("smiles", customSmiles.trim());
        formData.append("targets", customTargets.trim());
        formData.append("cell_line_name", customCellName.trim());
        formData.append("cancer_type", customCancerType.trim());
        formData.append("expression_file", expFileInfo.file);
        formData.append("mutation_file", mutFileInfo.file);
        formData.append("cnv_file", cnvFileInfo.file);

        const { data } = await api.post("/api/predictions/upload", formData);
        navigate(`/predictions/${data.id}`);
      }
    } catch (err) {
      setError(getApiErrorMessage(err, "Prediction execution failed."));
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-navy-900">Drug Sensitivity Prediction</h2>
        <p className="text-sm text-slate-600">
          Predict the response of cancer cell lines to anticancer drugs using molecular and pathway information.
        </p>
      </div>

      {/* Mode Switcher */}
      <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
        <button
          onClick={() => setMode("database")}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
            mode === "database" ? "bg-navy-800 text-white" : "text-slate-600 hover:text-navy-900"
          }`}
        >
          <Database className="h-4 w-4" />
          Select From Available Databases
        </button>
        <button
          onClick={() => setMode("upload")}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
            mode === "upload" ? "bg-navy-800 text-white" : "text-slate-600 hover:text-navy-900"
          }`}
        >
          <Upload className="h-4 w-4" />
          Upload Custom Molecular Data
        </button>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {mode === "database" ? (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Drug Selection */}
          <div className="sci-card space-y-4 p-5 lg:col-span-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FlaskConical className="h-5 w-5 text-tealsci-600" />
                <h3 className="text-base font-bold text-navy-900">1. Select Anticancer Drug</h3>
              </div>
              <select
                value={datasetSource}
                onChange={(e) => setDatasetSource(e.target.value)}
                className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1 text-xs font-semibold text-slate-700"
              >
                <option value="ALL">All Datasets</option>
                <option value="GDSC">GDSC</option>
                <option value="CCLE">CCLE</option>
                <option value="Custom">Custom</option>
              </select>
            </div>

            <input
              type="text"
              value={drugSearch}
              onChange={(e) => setDrugSearch(e.target.value)}
              placeholder="Search drug name, ID, or target gene (e.g., EGFR)..."
              className="sci-input"
            />

            <select
              value={selectedDrugId}
              onChange={(e) => setSelectedDrugId(e.target.value)}
              className="sci-input"
              aria-label="Select Drug"
            >
              {filteredDrugs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.drug_name} ({d.drug_identifier}) — {d.dataset_source}
                </option>
              ))}
            </select>

            {selectedDrug && (
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-navy-900">{selectedDrug.drug_name}</span>
                  <span className="font-mono text-slate-500">{selectedDrug.drug_identifier}</span>
                </div>
                <div className="mt-2 font-mono text-[11px] break-all text-slate-600">
                  SMILES: {selectedDrug.canonical_smiles || selectedDrug.smiles || "Unavailable"}
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(selectedDrug.targets || []).map((t) => (
                    <span key={t} className="rounded bg-tealsci-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-tealsci-700">
                      {t}
                    </span>
                  ))}
                </div>
                {drugDetail?.structure_svg && (
                  <div
                    className="mt-3 flex justify-center rounded-lg border border-slate-200 bg-white p-2 [&>svg]:max-h-36"
                    dangerouslySetInnerHTML={{ __html: drugDetail.structure_svg }}
                  />
                )}
              </div>
            )}
          </div>

          {/* Cell Line Selection */}
          <div className="sci-card space-y-4 p-5 lg:col-span-6">
            <div className="flex items-center gap-2">
              <Dna className="h-5 w-5 text-navy-800" />
              <h3 className="text-base font-bold text-navy-900">2. Select Cancer Cell Line</h3>
            </div>

            <input
              type="text"
              value={cellSearch}
              onChange={(e) => setCellSearch(e.target.value)}
              placeholder="Search cell line, ID, or cancer type..."
              className="sci-input"
            />

            <select
              value={selectedCellId}
              onChange={(e) => setSelectedCellId(e.target.value)}
              className="sci-input"
              aria-label="Select Cancer Cell Line"
            >
              {filteredCells.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.cell_line_name} ({c.cell_line_identifier}) — {c.cancer_type || "Unknown"} [{c.dataset_source}]
                </option>
              ))}
            </select>

            {selectedCell && (
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-navy-900">{selectedCell.cell_line_name}</span>
                  <span className="font-mono text-slate-500">{selectedCell.cell_line_identifier}</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-slate-600">
                  <div>Cancer Type: <strong className="text-slate-800">{selectedCell.cancer_type || "N/A"}</strong></div>
                  <div>Tissue: <strong className="text-slate-800">{selectedCell.tissue_type || "N/A"}</strong></div>
                  <div>Dataset: <strong className="text-slate-800">{selectedCell.dataset_source}</strong></div>
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  <span className={`rounded px-2 py-0.5 font-semibold ${selectedCell.has_expression ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"}`}>
                    EXP: {selectedCell.has_expression ? "Available" : "Missing"}
                  </span>
                  <span className={`rounded px-2 py-0.5 font-semibold ${selectedCell.has_mutation ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"}`}>
                    MUT-Net: {selectedCell.has_mutation ? "Available" : "Missing"}
                  </span>
                  <span className={`rounded px-2 py-0.5 font-semibold ${selectedCell.has_cnv ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"}`}>
                    CNV-Net: {selectedCell.has_cnv ? "Available" : "Missing"}
                  </span>
                </div>
              </div>
            )}

            {/* Feature Modalities */}
            <div className="pt-2">
              <div className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-600">
                3. Integrated PathDSP Modalities
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                {ALL_MODALITIES.map((m) => (
                  <label
                    key={m.id}
                    className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700"
                  >
                    <input
                      type="checkbox"
                      checked={modalities.includes(m.id)}
                      onChange={() => toggleModality(m.id)}
                      className="rounded border-slate-300 text-tealsci-600"
                    />
                    {m.label}
                  </label>
                ))}
              </div>
              {missingModalities.length > 0 && (
                <p className="mt-2 text-xs font-medium text-rose-600">
                  Missing data for selected pair: {missingModalities.join(", ")}. Upload missing profiles in Dataset Management or choose a complete cell line.
                </p>
              )}
            </div>
          </div>
        </div>
      ) : (
        /* Option B: Upload Custom CSVs */
        <div className="sci-card space-y-5 p-6">
          <h3 className="text-base font-bold text-navy-900">Upload Custom Drug &amp; Multi-Omics CSV Profiles</h3>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Drug Name</label>
              <input value={customDrugName} onChange={(e) => setCustomDrugName(e.target.value)} placeholder="e.g., Erlotinib" className="sci-input" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Canonical SMILES</label>
              <input value={customSmiles} onChange={(e) => setCustomSmiles(e.target.value)} placeholder="COCCOC1=C(C=C2...)..." className="sci-input font-mono text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Drug Target Genes (comma-separated)</label>
              <input value={customTargets} onChange={(e) => setCustomTargets(e.target.value)} placeholder="EGFR, ERBB2" className="sci-input" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Cell-Line Name</label>
              <input value={customCellName} onChange={(e) => setCustomCellName(e.target.value)} placeholder="e.g., Sample_CL1" className="sci-input" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Cancer Type</label>
              <input value={customCancerType} onChange={(e) => setCustomCancerType(e.target.value)} className="sci-input" />
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {[
              { title: "Gene Expression CSV", info: expFileInfo, setter: setExpFileInfo, hint: "Columns: gene,value (or wide gene matrix)" },
              { title: "Somatic Mutation CSV", info: mutFileInfo, setter: setMutFileInfo, hint: "Column: gene_symbol" },
              { title: "Copy Number Variation (GISTIC) CSV", info: cnvFileInfo, setter: setCnvFileInfo, hint: "Columns: gene,value (-2,-1,0,+1,+2)" },
            ].map((item) => (
              <div key={item.title} className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <div className="text-xs font-bold text-navy-900">{item.title}</div>
                <div className="mt-0.5 text-[11px] text-slate-500">{item.hint}</div>
                <input
                  type="file"
                  accept=".csv"
                  onChange={(e) => handleFileSelect(e, item.setter)}
                  className="mt-3 block w-full text-xs text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-navy-800 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white"
                />
                {item.info && (
                  <div className="mt-3 space-y-1 rounded-lg bg-white p-2.5 text-[11px] border border-slate-200">
                    <div className="flex items-center justify-between font-semibold">
                      <span className="truncate">{item.info.file?.name}</span>
                      {item.info.valid ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700"><CheckCircle2 className="h-3.5 w-3.5" /> Valid</span>
                      ) : (
                        <span className="text-rose-600">Invalid</span>
                      )}
                    </div>
                    {item.info.valid ? (
                      <div className="text-slate-500">
                        {(item.info.file.size / 1024).toFixed(1)} KB &bull; {item.info.rows} rows &bull; {item.info.cols} cols &bull; Missing: {item.info.missing}
                      </div>
                    ) : (
                      <div className="text-rose-600">{item.info.error}</div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="flex justify-end">
        <button
          onClick={handlePredict}
          disabled={running}
          className="sci-btn-teal px-7 py-3 text-base"
        >
          {running ? (
            <>
              <Loader2 className="h-5 w-5 animate-spin" />
              Running PathDSP FNN &amp; SHAP...
            </>
          ) : (
            <>
              <Activity className="h-5 w-5" />
              Predict Drug Sensitivity
            </>
          )}
        </button>
      </div>
    </div>
  );
}
