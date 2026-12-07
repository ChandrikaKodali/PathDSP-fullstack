"""Streamlit scientific UI for PathDSP – Explainable Drug Sensitivity Prediction System."""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.session import SessionLocal, init_db
from app.ml.explainability.shap_explainer import compute_global_shap
from app.ml.feature_engineering.chem import render_smiles_svg
from app.models.db_models import CellLine, Drug, ModelMetric, ModelVersion, Pathway
from app.services.prediction_service import (
    compute_modalities_for_pair,
    get_active_model_runner,
    load_omics_stores,
    load_pathway_context,
)

st.set_page_config(
    page_title="PathDSP – Drug Sensitivity Prediction",
    page_icon="🧬",
    layout="wide",
)


@st.cache_resource(show_spinner="Loading PathDSP PyTorch model, PPI network, and omics profiles...")
def load_runtime_bundle() -> Dict[str, Any]:
    init_db()
    settings = get_settings()
    db = SessionLocal()
    try:
        mv, runner = get_active_model_runner(db)
        pathway_genes, pathway_names, pathway_order, ppi = load_pathway_context(
            db, settings.processed_data_path
        )
        omics_stores = load_omics_stores(settings.processed_data_path)
        meta = {}
        if mv.metadata_path and Path(mv.metadata_path).exists():
            meta = json.loads(Path(mv.metadata_path).read_text(encoding="utf-8"))
        return {
            "version": mv.version,
            "architecture": mv.architecture,
            "training_dataset": mv.training_dataset,
            "input_dim": mv.input_dim,
            "pathway_count": mv.pathway_count,
            "required_modalities": json.loads(mv.required_modalities_json),
            "runner": runner,
            "pathway_genes": pathway_genes,
            "pathway_names": pathway_names,
            "pathway_order": pathway_order,
            "ppi": ppi,
            "omics_stores": omics_stores,
            "processed_dir": settings.processed_data_path,
            "metadata": meta,
        }
    finally:
        db.close()


@st.cache_data(ttl=60)
def load_catalog_tables() -> Dict[str, Any]:
    init_db()
    db = SessionLocal()
    try:
        drugs = [
            {
                "id": d.id,
                "drug_name": d.drug_name,
                "drug_identifier": d.drug_identifier,
                "pubchem_cid": d.pubchem_cid,
                "smiles": d.canonical_smiles or d.smiles,
                "molecular_formula": d.molecular_formula,
                "molecular_weight": d.molecular_weight,
                "targets": json.loads(d.targets_json) if d.targets_json else [],
                "mechanism_of_action": d.mechanism_of_action,
                "dataset_source": d.dataset_source,
                "has_chem_features": d.has_chem_features,
                "has_dgnet_features": d.has_dgnet_features,
            }
            for d in db.query(Drug).order_by(Drug.drug_name.asc()).all()
        ]
        cells = [
            {
                "id": c.id,
                "cell_line_name": c.cell_line_name,
                "cell_line_identifier": c.cell_line_identifier,
                "cancer_type": c.cancer_type,
                "tissue_type": c.tissue_type,
                "dataset_source": c.dataset_source,
                "has_expression": c.has_expression,
                "has_mutation": c.has_mutation,
                "has_cnv": c.has_cnv,
            }
            for c in db.query(CellLine).order_by(CellLine.cell_line_name.asc()).all()
        ]
        pathways = [
            {
                "id": p.id,
                "pathway_identifier": p.pathway_identifier,
                "pathway_name": p.pathway_name,
                "pathway_category": p.pathway_category,
                "source_database": p.source_database,
                "gene_count": p.gene_count,
                "genes": json.loads(p.genes_json) if p.genes_json else [],
            }
            for p in db.query(Pathway).order_by(Pathway.pathway_name.asc()).all()
        ]
        metrics = [
            {
                "model_version": m.model_version,
                "evaluation_type": m.evaluation_type,
                "dataset_name": m.dataset_name,
                "mae": m.mae,
                "rmse": m.rmse,
                "r2": m.r2,
                "pearson_correlation": m.pearson_correlation,
                "sample_count": m.sample_count,
                "is_published_reference": m.is_published_reference,
                "notes": m.notes,
            }
            for m in db.query(ModelMetric)
            .order_by(ModelMetric.is_published_reference.asc(), ModelMetric.evaluated_at.desc())
            .all()
        ]
        return {"drugs": drugs, "cells": cells, "pathways": pathways, "metrics": metrics}
    finally:
        db.close()


@st.cache_data(show_spinner="Computing global SHAP summary...")
def get_global_shap_summary(_version: str) -> Dict[str, Any]:
    bundle = load_runtime_bundle()
    runner = bundle["runner"]
    return compute_global_shap(runner.model, runner.preprocessor, runner.background, top_k=20)


def main() -> None:
    st.title("PathDSP – Explainable Cancer Drug Sensitivity Prediction")
    st.caption(
        "Pathway-enrichment PyTorch FNN + SHAP explainability (Tang & Gottlieb, Scientific Reports 2021). "
        "Computational research support only; not clinically validated."
    )

    try:
        bundle = load_runtime_bundle()
    except Exception as exc:
        st.error(f"Failed to load active PathDSP model: {exc}")
        return

    catalog = load_catalog_tables()
    drugs = catalog["drugs"]
    cells = catalog["cells"]
    pathways = catalog["pathways"]
    metrics = catalog["metrics"]

    complete_drugs = [d for d in drugs if d["has_chem_features"] and d["has_dgnet_features"]]
    complete_cells = [
        c for c in cells if c["has_expression"] and c["has_mutation"] and c["has_cnv"]
    ]

    with st.sidebar:
        st.header("Active Model")
        st.metric("Version", bundle["version"])
        st.write(f"**Architecture:** `{bundle['architecture']}`")
        st.write(f"**Dataset:** `{bundle['training_dataset']}`")
        st.write(f"**Input Dim:** `{bundle['input_dim']}` ({bundle['pathway_count']} pathways)")
        st.divider()
        st.metric("Drugs (5-Modality Ready)", f"{len(complete_drugs)} / {len(drugs)}")
        st.metric("Cell Lines (Complete Omics)", f"{len(complete_cells)} / {len(cells)}")
        st.metric("Curated Pathways", len(pathways))

    tab_predict, tab_perf, tab_shap, tab_catalog = st.tabs(
        [
            "Predict Drug Sensitivity",
            "Model Performance",
            "Global SHAP Explainability",
            "Explore Drugs / Cell Lines / Pathways",
        ]
    )

    with tab_predict:
        st.subheader("Predict IC50 & Local SHAP Attribution")
        only_complete = st.checkbox(
            "Show only drugs and cell lines with all 5 PathDSP modalities ready", value=True
        )
        drug_options = complete_drugs if only_complete else drugs
        cell_options = complete_cells if only_complete else cells

        col1, col2 = st.columns(2)
        with col1:
            selected_drug = st.selectbox(
                "Select Anticancer Drug",
                options=drug_options,
                format_func=lambda d: (
                    f"{d['drug_name']} ({d['drug_identifier']})"
                    + (f" — {', '.join(d['targets'][:3])}" if d["targets"] else "")
                ),
            )
            if selected_drug:
                st.write(
                    f"**Formula:** `{selected_drug['molecular_formula'] or 'N/A'}` | "
                    f"**MW:** `{selected_drug['molecular_weight'] or 'N/A'}` | "
                    f"**MoA:** {selected_drug['mechanism_of_action'] or 'N/A'}"
                )
                st.write(
                    "**Targets:** "
                    + (", ".join(selected_drug["targets"]) if selected_drug["targets"] else "Unavailable")
                )
                if selected_drug["smiles"]:
                    svg = render_smiles_svg(selected_drug["smiles"])
                    if svg:
                        st.markdown(svg, unsafe_allow_html=True)

        with col2:
            selected_cell = st.selectbox(
                "Select Cancer Cell Line",
                options=cell_options,
                format_func=lambda c: (
                    f"{c['cell_line_name']} ({c['cancer_type'] or c['tissue_type'] or c['cell_line_identifier']})"
                ),
            )
            if selected_cell:
                st.write(
                    f"**Identifier:** `{selected_cell['cell_line_identifier']}` | "
                    f"**Tissue:** {selected_cell['tissue_type'] or 'N/A'} | "
                    f"**Source:** {selected_cell['dataset_source']}"
                )
                st.write(
                    f"**Omics:** EXP={'Yes' if selected_cell['has_expression'] else 'No'}, "
                    f"MUT={'Yes' if selected_cell['has_mutation'] else 'No'}, "
                    f"CNV={'Yes' if selected_cell['has_cnv'] else 'No'}"
                )

        if st.button("Run PathDSP Prediction + SHAP", type="primary"):
            if not selected_drug or not selected_cell:
                st.warning("Select both a drug and a cell line.")
            else:
                db = SessionLocal()
                try:
                    drug_obj = db.query(Drug).filter(Drug.id == selected_drug["id"]).first()
                    cell_obj = db.query(CellLine).filter(CellLine.id == selected_cell["id"]).first()
                    with st.spinner("Computing 5-modality features, PyTorch inference, MC Dropout, and SHAP..."):
                        vectors = compute_modalities_for_pair(
                            drug=drug_obj,
                            cell_line=cell_obj,
                            requested_modalities=bundle["required_modalities"],
                            pathway_genes=bundle["pathway_genes"],
                            pathway_order=bundle["pathway_order"],
                            ppi=bundle["ppi"],
                            omics_stores=bundle["omics_stores"],
                            processed_dir=bundle["processed_dir"],
                        )
                        result = bundle["runner"].predict_and_explain(
                            vectors,
                            requested_modalities=bundle["required_modalities"],
                            top_k_shap=25,
                        )
                except ValueError as exc:
                    st.error(str(exc))
                    result = None
                finally:
                    db.close()

                if result:
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Predicted -log10(IC50 M)", f"{result['predicted_response']:.4f}")
                    ic50_str = (
                        f"{result['predicted_ic50']:.4f} {result['ic50_unit']}"
                        if result["predicted_ic50"] is not None
                        else "N/A"
                    )
                    m2.metric("Converted IC50", ic50_str)
                    m3.metric("MC Dropout Std (N=20)", f"± {result['uncertainty_estimate']:.4f}")

                    st.info(
                        "Higher `-log10(IC50 M)` corresponds to lower physical IC50 (higher drug sensitivity)."
                    )

                    shap_data = result["shap"]
                    top_df = pd.DataFrame(shap_data["top_features"])
                    st.markdown("#### Top Local SHAP Feature Attributions")
                    chart_df = top_df.head(15).set_index("feature_name")[["shap_value"]]
                    st.bar_chart(chart_df)

                    cat_df = pd.DataFrame(
                        [
                            {"Modality": k, "Total |SHAP|": v}
                            for k, v in shap_data["category_importance"].items()
                        ]
                    ).set_index("Modality")
                    st.markdown("#### Modality Attribution Mass")
                    st.bar_chart(cat_df)

                    st.dataframe(top_df, use_container_width=True)
                    csv_bytes = top_df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "Download Local SHAP CSV",
                        data=csv_bytes,
                        file_name=f"pathdsp_{selected_drug['drug_name']}_{selected_cell['cell_line_name']}.csv",
                        mime="text/csv",
                    )

    with tab_perf:
        st.subheader(f"Measured Performance ({bundle['version']})")
        measured = [m for m in metrics if not m["is_published_reference"]]
        published = [m for m in metrics if m["is_published_reference"]]

        if measured:
            st.dataframe(pd.DataFrame(measured), use_container_width=True)
        else:
            st.info("No measured evaluations recorded in the database yet.")

        if published:
            st.markdown("#### Published Paper Reference Benchmark (Not Measured by This Deployment)")
            st.dataframe(pd.DataFrame(published), use_container_width=True)

        history = bundle["metadata"].get("history", {})
        if history.get("train_loss_history"):
            st.markdown("#### Training vs Validation MSE Loss")
            loss_df = pd.DataFrame(
                {
                    "Train MSE": history["train_loss_history"],
                    "Val MSE": history.get("val_loss_history", []),
                }
            )
            st.line_chart(loss_df)

        cv_10 = bundle["metadata"].get("cv_results", {}).get("10fold_cv", {})
        if cv_10.get("actual") and cv_10.get("predicted"):
            st.markdown("#### 10-Fold Cross-Validation: Actual vs Predicted -log10(IC50)")
            sample_n = min(1500, len(cv_10["actual"]))
            scatter_df = pd.DataFrame(
                {
                    "Actual -log10(IC50)": cv_10["actual"][:sample_n],
                    "Predicted -log10(IC50)": cv_10["predicted"][:sample_n],
                }
            )
            st.scatter_chart(
                scatter_df, x="Actual -log10(IC50)", y="Predicted -log10(IC50)"
            )

    with tab_shap:
        st.subheader("Global SHAP Feature & Pathway Contributions")
        g_shap = get_global_shap_summary(bundle["version"])
        st.caption(
            f"Evaluated across {g_shap['evaluated_sample_count']} standardized training background samples."
        )
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("#### Modality Importance (Mean |SHAP|)")
            cat_g = pd.DataFrame(
                [
                    {"Modality": k, "Mean |SHAP| Mass": v}
                    for k, v in g_shap["category_contribution"].items()
                ]
            ).set_index("Modality")
            st.bar_chart(cat_g)
        with c2:
            st.markdown("#### Top Contributing Cancer Pathways")
            pw_df = pd.DataFrame(g_shap["top_pathways"])
            st.dataframe(pw_df, use_container_width=True)

        st.markdown("#### Top 20 Global Features")
        st.dataframe(pd.DataFrame(g_shap["top_features"]), use_container_width=True)

    with tab_catalog:
        st.subheader("Loaded Reference Catalogs")
        sub_t1, sub_t2, sub_t3 = st.tabs(["Drugs", "Cell Lines", "Pathways"])
        with sub_t1:
            q_d = st.text_input("Filter drugs by name, identifier, or target", key="q_drug")
            d_df = pd.DataFrame(drugs)
            if q_d.strip():
                mask = (
                    d_df["drug_name"].str.contains(q_d, case=False, na=False)
                    | d_df["drug_identifier"].str.contains(q_d, case=False, na=False)
                    | d_df["targets"].astype(str).str.contains(q_d, case=False, na=False)
                )
                d_df = d_df[mask]
            st.dataframe(d_df.drop(columns=["smiles"], errors="ignore"), use_container_width=True)
        with sub_t2:
            q_c = st.text_input("Filter cell lines by name or cancer type", key="q_cell")
            c_df = pd.DataFrame(cells)
            if q_c.strip():
                mask = (
                    c_df["cell_line_name"].str.contains(q_c, case=False, na=False)
                    | c_df["cancer_type"].fillna("").str.contains(q_c, case=False, na=False)
                )
                c_df = c_df[mask]
            st.dataframe(c_df, use_container_width=True)
        with sub_t3:
            q_p = st.text_input("Filter pathways by name or category", key="q_pw")
            p_df = pd.DataFrame(pathways)
            if q_p.strip():
                mask = (
                    p_df["pathway_name"].str.contains(q_p, case=False, na=False)
                    | p_df["pathway_category"].str.contains(q_p, case=False, na=False)
                )
                p_df = p_df[mask]
            st.dataframe(p_df, use_container_width=True)


if __name__ == "__main__":
    main()
