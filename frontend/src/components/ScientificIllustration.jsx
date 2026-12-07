import React from "react";

export default function ScientificIllustration() {
  return (
    <div className="relative w-full rounded-2xl border border-slate-200 bg-white p-5 shadow-lg">
      <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-2.5">
        <span className="text-xs font-semibold uppercase tracking-wider text-navy-800">
          PathDSP Multi-Modal Inference Architecture
        </span>
        <span className="rounded-full bg-xai-100 px-2.5 py-0.5 text-[11px] font-semibold text-xai-700">
          PyTorch FNN + SHAP
        </span>
      </div>

      <svg
        viewBox="0 0 640 380"
        className="h-auto w-full"
        role="img"
        aria-label="Illustration of cancer cell molecular profiles, drug molecule, signaling pathways, neural network, and SHAP explanation"
      >
        <defs>
          <linearGradient id="cellGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#eff6ff" />
            <stop offset="100%" stopColor="#ccfbf1" />
          </linearGradient>
          <linearGradient id="nnGrad" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#0f2942" />
            <stop offset="100%" stopColor="#0d9488" />
          </linearGradient>
        </defs>

        {/* Background Grid */}
        <rect x="0" y="0" width="640" height="380" rx="12" fill="#f8fafc" />

        {/* Left Top: Drug Molecule (CHEM + DG-Net) */}
        <g transform="translate(24, 24)">
          <rect width="170" height="145" rx="10" fill="#ffffff" stroke="#cbd5e1" strokeWidth="1.2" />
          <text x="12" y="22" fontSize="11" fontWeight="700" fill="#0f2942">
            Anticancer Drug
          </text>
          <text x="12" y="36" fontSize="9.5" fill="#0d9488">
            CHEM (256-bit) + DG-Net
          </text>
          {/* Benzene + Quinazoline rings */}
          <polygon
            points="58,64 78,52 98,64 98,88 78,100 58,88"
            fill="none"
            stroke="#0f2942"
            strokeWidth="2.2"
          />
          <polygon
            points="98,64 118,52 138,64 138,88 118,100 98,88"
            fill="none"
            stroke="#0d9488"
            strokeWidth="2.2"
          />
          <circle cx="78" cy="76" r="10" fill="none" stroke="#0f2942" strokeWidth="1.2" strokeDasharray="3 2" />
          <line x1="138" y1="64" x2="154" y2="54" stroke="#0d9488" strokeWidth="2" />
          <circle cx="156" cy="52" r="4" fill="#7c3aed" />
          <text x="12" y="130" fontSize="9" fill="#475569">
            SMILES -&gt; Morgan FP &amp; Targets
          </text>
        </g>

        {/* Left Bottom: Cancer Cell + DNA + Omics */}
        <g transform="translate(24, 192)">
          <rect width="170" height="164" rx="10" fill="#ffffff" stroke="#cbd5e1" strokeWidth="1.2" />
          <text x="12" y="22" fontSize="11" fontWeight="700" fill="#0f2942">
            Cancer Cell Line
          </text>
          <text x="12" y="36" fontSize="9.5" fill="#0d9488">
            EXP • MUT-Net • CNV-Net
          </text>
          {/* Cancer cell membrane */}
          <ellipse cx="85" cy="92" rx="58" ry="38" fill="url(#cellGrad)" stroke="#0d9488" strokeWidth="1.8" />
          <ellipse cx="85" cy="92" rx="28" ry="20" fill="#dbeafe" stroke="#1e4976" strokeWidth="1.4" />
          {/* DNA Helix inside nucleus */}
          <path
            d="M 65 86 Q 75 76 85 86 T 105 86"
            fill="none"
            stroke="#0f2942"
            strokeWidth="2"
          />
          <path
            d="M 65 98 Q 75 108 85 98 T 105 98"
            fill="none"
            stroke="#7c3aed"
            strokeWidth="2"
          />
          <line x1="72" y1="84" x2="72" y2="100" stroke="#64748b" strokeWidth="1.1" />
          <line x1="85" y1="86" x2="85" y2="98" stroke="#64748b" strokeWidth="1.1" />
          <line x1="98" y1="84" x2="98" y2="100" stroke="#64748b" strokeWidth="1.1" />
          <text x="12" y="150" fontSize="9" fill="#475569">
            ssGSEA &amp; STRING PPI RWR
          </text>
        </g>

        {/* Middle: Cancer Pathways */}
        <g transform="translate(226, 56)">
          <rect width="136" height="268" rx="10" fill="#ffffff" stroke="#cbd5e1" strokeWidth="1.2" />
          <text x="12" y="22" fontSize="11" fontWeight="700" fill="#0f2942">
            196 Cancer Pathways
          </text>
          <text x="12" y="36" fontSize="9" fill="#64748b">
            Enrichment Vectors
          </text>
          {[
            { label: "PI3K / AKT", y: 58, color: "#0d9488" },
            { label: "MAPK / ERK", y: 98, color: "#0f2942" },
            { label: "ERBB / EGFR", y: 138, color: "#0d9488" },
            { label: "Cell Cycle", y: 178, color: "#7c3aed" },
            { label: "DNA Repair", y: 218, color: "#0f2942" },
          ].map((pw, idx) => (
            <g key={idx}>
              <rect x="14" y={pw.y} width="108" height="26" rx="6" fill="#f1f5f9" stroke={pw.color} strokeWidth="1.2" />
              <circle cx="26" cy={pw.y + 13} r="4" fill={pw.color} />
              <text x="36" y={pw.y + 17} fontSize="10" fontWeight="600" fill="#1e293b">
                {pw.label}
              </text>
            </g>
          ))}
        </g>

        {/* Right: FNN + Output + SHAP */}
        <g transform="translate(394, 34)">
          <rect width="222" height="312" rx="10" fill="#ffffff" stroke="#cbd5e1" strokeWidth="1.2" />
          <text x="14" y="24" fontSize="11" fontWeight="700" fill="#0f2942">
            Deep Learning + SHAP
          </text>
          <text x="14" y="38" fontSize="9" fill="#7c3aed">
            FNN Regression (-log10 IC50)
          </text>

          {/* Neural Network Layers */}
          {[70, 96, 122, 148].map((y, i) => (
            <circle key={`l1-${i}`} cx="42" cy={y} r="6.5" fill="#0f2942" />
          ))}
          {[82, 110, 138].map((y, i) => (
            <circle key={`l2-${i}`} cx="96" cy={y} r="6.5" fill="#0d9488" />
          ))}
          <circle cx="152" cy="110" r="8" fill="#7c3aed" />

          {/* Connections */}
          {[70, 96, 122, 148].map((y1, i) =>
            [82, 110, 138].map((y2, j) => (
              <line
                key={`c1-${i}-${j}`}
                x1="48"
                y1={y1}
                x2="90"
                y2={y2}
                stroke="#94a3b8"
                strokeWidth="0.9"
                opacity="0.7"
              />
            ))
          )}
          {[82, 110, 138].map((y2, j) => (
            <line key={`c2-${j}`} x1="102" y1={y2} x2="144" y2="110" stroke="#7c3aed" strokeWidth="1.2" opacity="0.8" />
          ))}

          {/* Output IC50 box */}
          <rect x="16" y="172" width="190" height="36" rx="7" fill="#f0fdfa" stroke="#0d9488" strokeWidth="1.2" />
          <text x="26" y="188" fontSize="9.5" fontWeight="700" fill="#0f766e">
            Predicted -log10(IC50)
          </text>
          <text x="26" y="201" fontSize="8.5" fill="#334155">
            Continuous Drug Sensitivity Score
          </text>

          {/* SHAP Waterfall Mini-Bars */}
          <text x="16" y="230" fontSize="10" fontWeight="700" fill="#0f2942">
            SHAP Feature Attribution
          </text>
          <line x1="110" y1="238" x2="110" y2="296" stroke="#64748b" strokeWidth="1" strokeDasharray="2 2" />
          <rect x="110" y="242" width="66" height="10" rx="2" fill="#0d9488" />
          <text x="20" y="250" fontSize="8.5" fill="#334155">EXP: ERBB2</text>
          <rect x="64" y="260" width="46" height="10" rx="2" fill="#dc2626" />
          <text x="20" y="268" fontSize="8.5" fill="#334155">MUT: KRAS</text>
          <rect x="110" y="278" width="48" height="10" rx="2" fill="#0d9488" />
          <text x="20" y="286" fontSize="8.5" fill="#334155">DG-Net</text>
        </g>

        {/* Flow Arrows */}
        <path d="M 194 96 L 224 126" stroke="#0f2942" strokeWidth="1.8" fill="none" markerEnd="url(#arrow)" />
        <path d="M 194 274 L 224 236" stroke="#0d9488" strokeWidth="1.8" fill="none" />
        <path d="M 362 190 L 392 140" stroke="#7c3aed" strokeWidth="1.8" fill="none" />
      </svg>
    </div>
  );
}
