"""PDF and CSV report generation for PathDSP predictions."""

import csv
import io
from pathlib import Path
from typing import List
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from app.models.db_models import CellLine, Drug, Prediction, PredictionExplanation


def generate_prediction_csv(
    prediction: Prediction,
    drug: Drug,
    cell_line: CellLine,
    explanations: List[PredictionExplanation],
) -> str:
    """Generate a CSV report containing prediction metadata and SHAP attributions."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["PathDSP Prediction Report"])
    if prediction.is_demo:
        writer.writerow(["NOTICE", "DEMONSTRATION DATA - NOT A REAL MODEL PREDICTION"])
    writer.writerow(["Prediction ID", prediction.id])
    writer.writerow(["Prediction Date (UTC)", prediction.created_at.isoformat()])
    writer.writerow(["Drug Name", drug.drug_name])
    writer.writerow(["Drug Identifier", drug.drug_identifier])
    writer.writerow(["Canonical SMILES", drug.canonical_smiles or drug.smiles or "Unavailable"])
    writer.writerow(["Cell Line Name", cell_line.cell_line_name])
    writer.writerow(["Cell Line Identifier", cell_line.cell_line_identifier])
    writer.writerow(["Cancer Type", cell_line.cancer_type or "Unavailable"])
    writer.writerow(["Dataset Source", prediction.dataset_source])
    writer.writerow(["Predicted Response", prediction.predicted_response])
    writer.writerow(["Response Scale", prediction.response_scale])
    writer.writerow(["Predicted IC50", prediction.predicted_ic50 if prediction.predicted_ic50 is not None else "N/A"])
    writer.writerow(["IC50 Unit", prediction.ic50_unit or "N/A"])
    writer.writerow(["Uncertainty Estimate", prediction.uncertainty_estimate if prediction.uncertainty_estimate is not None else "N/A"])
    writer.writerow(["Uncertainty Method", prediction.uncertainty_method or "N/A"])
    writer.writerow(["Model Version", prediction.model_version])
    writer.writerow(["Preprocessing Version", prediction.preprocessing_version])
    writer.writerow([])
    writer.writerow(["Disclaimer", "Computational research support tool only; not clinically validated for patient care."])
    writer.writerow([])
    writer.writerow(["Feature Name", "Feature Category", "Pathway Identifier", "SHAP Value", "Scaled Feature Value", "Contribution Direction"])
    for exp in explanations:
        writer.writerow([
            exp.feature_name,
            exp.feature_category,
            exp.pathway_identifier or "",
            exp.shap_value,
            exp.feature_value if exp.feature_value is not None else "",
            exp.contribution_direction,
        ])
    return buf.getvalue()


def generate_prediction_pdf(
    output_path: Path,
    prediction: Prediction,
    drug: Drug,
    cell_line: CellLine,
    explanations: List[PredictionExplanation],
) -> Path:
    """Generate a structured scientific PDF report for a prediction."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PathDSPTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0f2942"),
        spaceAfter=6,
    )
    section_style = ParagraphStyle(
        "PathDSPSection",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=colors.HexColor("#0d6e6e"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "PathDSPBody",
        parent=styles["BodyText"],
        fontSize=9.2,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
    )

    story = []
    story.append(Paragraph("PathDSP – Explainable Drug Sensitivity Prediction System", title_style))
    story.append(
        Paragraph(
            f"Prediction Report #{prediction.id} &nbsp;|&nbsp; Generated: {prediction.created_at.strftime('%Y-%m-%d %H:%M UTC')}",
            body_style,
        )
    )
    if prediction.is_demo:
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                "<b>NOTICE: DEMONSTRATION DATA – NOT A REAL MODEL PREDICTION</b>",
                ParagraphStyle("DemoWarn", parent=body_style, textColor=colors.HexColor("#b91c1c")),
            )
        )

    story.append(Spacer(1, 8))
    story.append(Paragraph("1. Drug & Cancer Cell-Line Summary", section_style))
    summary_rows = [
        ["Drug Name", drug.drug_name, "Cell Line Name", cell_line.cell_line_name],
        ["Drug Identifier", drug.drug_identifier, "Cell Line Identifier", cell_line.cell_line_identifier],
        ["Molecular Formula", drug.molecular_formula or "Unavailable", "Cancer Type", cell_line.cancer_type or "Unavailable"],
        ["Molecular Weight", f"{drug.molecular_weight} g/mol" if drug.molecular_weight else "Unavailable", "Tissue Type", cell_line.tissue_type or "Unavailable"],
        ["Canonical SMILES", (drug.canonical_smiles or drug.smiles or "Unavailable")[:48], "Dataset Source", prediction.dataset_source],
    ]
    t1 = Table(summary_rows, colWidths=[1.35 * inch, 2.2 * inch, 1.35 * inch, 2.2 * inch])
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0f7fa")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f0f7fa")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(t1)

    story.append(Paragraph("2. Predicted Drug Response & Model Details", section_style))
    ic50_text = (
        f"{prediction.predicted_ic50:.4g} {prediction.ic50_unit}"
        if prediction.predicted_ic50 is not None
        else "Not computed (inverse scale unavailable)"
    )
    unc_text = (
        f"+/- {prediction.uncertainty_estimate:.4f} ({prediction.uncertainty_method})"
        if prediction.uncertainty_estimate is not None
        else "Not computed"
    )
    model_rows = [
        ["Predicted Response", f"{prediction.predicted_response:.4f} ({prediction.response_scale})"],
        ["Inverse Transformed IC50", ic50_text],
        ["Transformation Formula", "IC50 (uM) = 10^(-predicted_neg_log10_M) * 1e6" if prediction.response_scale == "neg_log10_ic50_M" else prediction.response_scale],
        ["Uncertainty Estimate", unc_text],
        ["Model Version", f"{prediction.model_version} (Preprocessing: {prediction.preprocessing_version})"],
        ["Feature Categories Used", prediction.feature_categories_json or "CHEM, DG-Net, EXP, MUT-Net, CNV-Net"],
    ]
    t2 = Table(model_rows, colWidths=[2.0 * inch, 5.1 * inch])
    t2.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0f7fa")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.4),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(t2)

    story.append(Paragraph("3. Top SHAP Feature & Pathway Attributions", section_style))
    story.append(
        Paragraph(
            "Positive SHAP values increase predicted -log10(IC50) (corresponding to lower IC50 / higher sensitivity). "
            "SHAP reflects model feature attribution rather than proof of biological causation.",
            body_style,
        )
    )
    story.append(Spacer(1, 4))
    shap_rows = [["Rank", "Feature / Pathway", "Category", "SHAP Value", "Direction"]]
    for idx, exp in enumerate(explanations[:15], start=1):
        shap_rows.append([
            str(idx),
            exp.feature_name[:52],
            exp.feature_category,
            f"{exp.shap_value:+.5f}",
            exp.contribution_direction.capitalize(),
        ])
    t3 = Table(shap_rows, colWidths=[0.45 * inch, 3.65 * inch, 0.9 * inch, 1.05 * inch, 1.05 * inch])
    t3.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2942")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.0),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t3)

    story.append(Spacer(1, 10))
    story.append(Paragraph("4. Scientific Limitations & Research Disclaimer", section_style))
    story.append(
        Paragraph(
            "Reference Methodology: Tang & Gottlieb (2021), 'Explainable Drug Sensitivity Prediction Through Cancer Pathway Enrichment', "
            "Scientific Reports, DOI: 10.1038/s41598-021-82612-7. "
            "Predictions depend on the training cohort coverage, molecular feature completeness, and response measurement scale. "
            "This software is strictly a computational research-support platform and must NOT be used to make clinically validated treatment decisions.",
            body_style,
        )
    )

    doc.build(story)
    return output_path
