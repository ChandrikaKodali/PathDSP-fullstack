import React from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Database,
  Dna,
  FlaskConical,
  GitBranch,
  Layers,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import ScientificIllustration from "../components/ScientificIllustration";

const CAPABILITIES = [
  {
    title: "Drug Sensitivity Prediction",
    desc: "Predict continuous log-transformed IC50 response values across anticancer compounds and tumor cell lines.",
    icon: Activity,
  },
  {
    title: "Pathway Enrichment Analysis",
    desc: "Map molecular aberrations and drug targets onto 196 curated cancer signaling pathways using NetPEA and ssGSEA.",
    icon: GitBranch,
  },
  {
    title: "Mutation Analysis",
    desc: "Propagate somatic mutation profiles across STRING protein-protein interactions via Random Walk with Restart (MUT-Net).",
    icon: Dna,
  },
  {
    title: "Gene Expression Analysis",
    desc: "Quantify pathway-level transcriptional activity from gene expression profiles with single-sample GSEA (EXP).",
    icon: Layers,
  },
  {
    title: "SHAP Explainability",
    desc: "Decompose every prediction into global and local SHapley Additive exPlanations across pathways and chemical bits.",
    icon: Sparkles,
  },
  {
    title: "Model Evaluation",
    desc: "Benchmark performance rigorously with 10-fold CV, Leave-One-Drug-Out, Leave-One-Cell-Line-Out, and CCLE validation.",
    icon: BarChart3,
  },
];

const WORKFLOW_STEPS = [
  { step: "01", title: "Select Anticancer Drug", desc: "Choose a compound from GDSC/CCLE or supply canonical SMILES and target genes." },
  { step: "02", title: "Select Cell Line or Upload Omics", desc: "Pick a cancer cell line or upload expression, mutation, and CNV CSV profiles." },
  { step: "03", title: "Extract Chemical & Pathway Features", desc: "Compute 256-bit Morgan fingerprints, DG-Net, ssGSEA EXP, MUT-Net, and CNV-Net vectors." },
  { step: "04", title: "Run Deep-Learning Prediction", desc: "Standardize features with the training scaler and infer continuous -log10(IC50) via PyTorch FNN." },
  { step: "05", title: "Inspect Prediction & SHAP", desc: "Review predicted response, biological pathway drivers, and export PDF/CSV reports." },
];

const MODALITIES = [
  { code: "CHEM", title: "Chemical Structure", detail: "256-bit RDKit Morgan circular fingerprints derived from canonical SMILES strings." },
  { code: "DG-Net", title: "Drug-Gene Network", detail: "Primary drug targets expanded on PPI networks and scored for pathway enrichment." },
  { code: "EXP", title: "Gene Expression", detail: "Single-sample GSEA (ssGSEA) enrichment scores across curated cancer signaling pathways." },
  { code: "MUT-Net", title: "Somatic Mutation Network", detail: "Random Walk with Restart (RWR) and permutation-normalized pathway scores on STRING PPI." },
  { code: "CNV-Net", title: "Copy Number Variation", detail: "GISTIC (-2, -1, +1, +2) non-diploid alterations mapped to PPI pathway neighborhoods." },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#f4f8fc] text-slate-900">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-navy-800 text-white">
              <Dna className="h-5 w-5 text-tealsci-500" />
            </div>
            <div>
              <span className="text-lg font-bold tracking-tight text-navy-900">PathDSP</span>
              <span className="ml-2 hidden rounded-md bg-navy-50 px-2 py-0.5 text-[11px] font-semibold text-navy-700 sm:inline">
                v1.0 Research Platform
              </span>
            </div>
          </div>

          <nav className="hidden items-center gap-6 text-sm font-medium text-slate-600 md:flex">
            <a href="#about" className="hover:text-navy-900">About</a>
            <a href="#capabilities" className="hover:text-navy-900">Capabilities</a>
            <a href="#workflow" className="hover:text-navy-900">How It Works</a>
            <a href="#methodology" className="hover:text-navy-900">Methodology</a>
            <a href="#datasets" className="hover:text-navy-900">Datasets</a>
          </nav>

          <div className="flex items-center gap-3">
            <Link to="/login" className="sci-btn-secondary py-2">
              Sign In
            </Link>
            <Link to="/register" className="sci-btn-teal py-2">
              Get Started
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:py-20">
        <div className="grid items-center gap-12 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-tealsci-500/30 bg-tealsci-50 px-3.5 py-1 text-xs font-semibold text-tealsci-700">
              <FlaskConical className="h-3.5 w-3.5" />
              Tang &amp; Gottlieb (Scientific Reports, 2021) Methodology
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-navy-900 sm:text-5xl sm:leading-[1.12]">
              Understand Cancer Drug Sensitivity Through Explainable AI
            </h1>
            <p className="mt-5 text-base leading-relaxed text-slate-600 sm:text-lg">
              An intelligent pathway-based deep learning platform for predicting anticancer drug response and uncovering molecular mechanisms.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link to="/register" className="sci-btn-teal px-6 py-3 text-base">
                Get Started
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#methodology" className="sci-btn-secondary px-6 py-3 text-base">
                Explore Platform
              </a>
            </div>
            <div className="mt-8 flex flex-wrap items-center gap-6 text-xs font-medium text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-tealsci-600" /> PyTorch FNN Regression
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-tealsci-600" /> RDKit 256-bit Fingerprints
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-xai-600" /> Local &amp; Global SHAP
              </span>
            </div>
          </div>

          <div className="lg:col-span-6">
            <ScientificIllustration />
          </div>
        </div>
      </section>

      {/* A. About PathDSP */}
      <section id="about" className="border-y border-slate-200 bg-white py-14">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="grid gap-8 lg:grid-cols-12">
            <div className="lg:col-span-4">
              <h2 className="text-xs font-bold uppercase tracking-widest text-tealsci-600">
                About PathDSP
              </h2>
              <h3 className="mt-2 text-2xl font-bold text-navy-900">
                Bridging Drug Chemistry &amp; Tumor Pathway Biology
              </h3>
            </div>
            <div className="space-y-4 text-sm leading-relaxed text-slate-600 lg:col-span-8 sm:text-base">
              <p>
                PathDSP integrates chemical structure fingerprints of anticancer compounds with multi-omics cancer cell-line profiles—gene expression, somatic mutations, and copy number variations—projected onto curated cancer signaling pathways.
              </p>
              <p>
                Rather than treating thousands of raw genes as opaque black-box inputs, PathDSP summarizes molecular alterations into biologically interpretable pathway enrichment scores and uses SHapley Additive exPlanations (SHAP) to attribute each predicted log-transformed IC50 response back to specific signaling pathways and structural fragments.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* B. Core Capabilities */}
      <section id="capabilities" className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <div className="mb-10 max-w-2xl">
          <h2 className="text-xs font-bold uppercase tracking-widest text-tealsci-600">Core Capabilities</h2>
          <h3 className="mt-2 text-2xl font-bold text-navy-900 sm:text-3xl">
            End-to-End Computational Pharmacology &amp; XAI
          </h3>
        </div>
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {CAPABILITIES.map(({ title, desc, icon: Icon }) => (
            <div key={title} className="sci-card p-6 transition hover:border-tealsci-500/50 hover:shadow-md">
              <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-lg bg-navy-50 text-navy-800">
                <Icon className="h-5 w-5 text-tealsci-600" />
              </div>
              <h4 className="text-base font-bold text-navy-900">{title}</h4>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* C. How It Works */}
      <section id="workflow" className="border-y border-slate-200 bg-white py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="mb-10 max-w-2xl">
            <h2 className="text-xs font-bold uppercase tracking-widest text-tealsci-600">How It Works</h2>
            <h3 className="mt-2 text-2xl font-bold text-navy-900 sm:text-3xl">
              Five-Step Prediction &amp; Explanation Workflow
            </h3>
          </div>
          <div className="grid gap-5 md:grid-cols-5">
            {WORKFLOW_STEPS.map((w) => (
              <div key={w.step} className="rounded-xl border border-slate-200 bg-slate-50/70 p-5">
                <div className="font-mono text-xs font-bold text-tealsci-600">STEP {w.step}</div>
                <h4 className="mt-2 text-sm font-bold text-navy-900">{w.title}</h4>
                <p className="mt-2 text-xs leading-relaxed text-slate-600">{w.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* D. Research Methodology */}
      <section id="methodology" className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <div className="mb-10 max-w-2xl">
          <h2 className="text-xs font-bold uppercase tracking-widest text-xai-600">Research Methodology</h2>
          <h3 className="mt-2 text-2xl font-bold text-navy-900 sm:text-3xl">
            Five Integrated PathDSP Input Feature Modalities
          </h3>
        </div>
        <div className="grid gap-4 md:grid-cols-5">
          {MODALITIES.map((m) => (
            <div key={m.code} className="sci-card border-t-4 border-t-navy-800 p-5">
              <span className="inline-block rounded bg-navy-50 px-2 py-0.5 font-mono text-xs font-bold text-navy-800">
                {m.code}
              </span>
              <h4 className="mt-3 text-sm font-bold text-navy-900">{m.title}</h4>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">{m.detail}</p>
            </div>
          ))}
        </div>
      </section>

      {/* E. Dataset Information */}
      <section id="datasets" className="border-t border-slate-200 bg-white py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="grid gap-6 md:grid-cols-2">
            <div className="sci-card p-6">
              <div className="flex items-center gap-3">
                <Database className="h-5 w-5 text-navy-800" />
                <h3 className="text-lg font-bold text-navy-900">GDSC (Genomics of Drug Sensitivity in Cancer)</h3>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-slate-600">
                Primary training pharmacogenomic resource containing drug screening responses (IC50) paired with basal gene expression, somatic mutations, and GISTIC copy number profiles across human cancer cell lines. In Tang &amp; Gottlieb (2021), 153 drugs, 319 cell lines, and 196 cancer pathways were evaluated.
              </p>
            </div>
            <div className="sci-card p-6">
              <div className="flex items-center gap-3">
                <ShieldCheck className="h-5 w-5 text-tealsci-600" />
                <h3 className="text-lg font-bold text-navy-900">CCLE (Cancer Cell Line Encyclopedia)</h3>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-slate-600">
                Independent external validation cohort used to evaluate cross-study generalization while explicitly accounting for differences in drug response measurement ranges, assay protocols, and molecular platform distributions.
              </p>
            </div>
          </div>

          {/* F. Scientific Disclaimer */}
          <div className="mt-8 rounded-xl border border-amber-200 bg-amber-50 p-5">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
              <div className="text-xs leading-relaxed text-amber-900 sm:text-sm">
                <span className="font-bold">Scientific &amp; Clinical Disclaimer:</span> PathDSP is an academic computational research tool built for hypothesis generation and pathway-level explainability (DOI: 10.1038/s41598-021-82612-7). It is <strong>not</strong> a clinically validated medical device and must <strong>not</strong> be used to guide clinical diagnosis or patient treatment decisions.
              </div>
            </div>
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-200 bg-navy-900 py-8 text-center text-xs text-slate-400">
        PathDSP – Explainable Drug Sensitivity Prediction System &bull; Computational Oncology Research Platform
      </footer>
    </div>
  );
}
