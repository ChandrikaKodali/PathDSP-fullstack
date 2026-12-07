"""Fetch genuine measured multi-omics & drug IC50 cohort from cBioPortal (ccle_broad_2019)."""

import csv
import json
import math
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parent.parent.parent
PATHWAYS_FILE = ROOT / "data" / "pathways" / "cancer_pathways_196.json"
PUBCHEM_FILE = ROOT / "data" / "raw" / "pubchem_drugs.json"
PROC_DIR = ROOT / "data" / "processed"
RAW_DIR = ROOT / "data" / "raw"

# Mapping between our PubChem drug names and cBioPortal ccle_broad_2019_CCLE_drug_treatment_IC50 stableIds
DRUG_STABLE_MAP = {
    "Erlotinib": "Erlotinib",
    "Gefitinib": "Gefitinib",
    "Lapatinib": "Lapatinib",
    "Afatinib": "Afatinib-1",
    "Imatinib": "Imatinib",
    "Dasatinib": "Dasatinib",
    "Nilotinib": "Nilotinib",
    "Sorafenib": "Sorafenib",
    "Sunitinib": "Sunitinib",
    "Trametinib": "Trametinib",
    "Crizotinib": "Crizotinib",
    "Palbociclib": "Palbociclib",
    "Rapamycin": "Rapamycin",
    "Olaparib": "Olaparib-1",
    "Vorinostat": "Vorinostat",
    "Bortezomib": "Bortezomib",
    "Tamoxifen": "Tamoxifen",
    "Cisplatin": "Cisplatin",
    "Doxorubicin": "Doxorubicin",
    "Paclitaxel": "Paclitaxel",
    "Docetaxel": "Docetaxel",
    "Gemcitabine": "Gemcitabine",
    "Temozolomide": "Temozolomide",
    "Methotrexate": "Methotrexate",
    "Fluorouracil": "5-Fluorouracil",
}

PREFERRED_SAMPLES = [
    "A549_LUNG", "NCIH460_LUNG", "NCIH1975_LUNG", "NCIH1299_LUNG", "CALU1_LUNG",
    "MCF7_BREAST", "MDAMB231_BREAST", "BT474_BREAST", "SKBR3_BREAST", "T47D_BREAST",
    "HCT116_LARGE_INTESTINE", "HT29_LARGE_INTESTINE", "SW480_LARGE_INTESTINE", "LOVO_LARGE_INTESTINE", "RKO_LARGE_INTESTINE",
    "A375_SKIN", "SKMEL28_SKIN", "MALME3M_SKIN",
    "PC3_PROSTATE", "DU145_PROSTATE",
    "PANC1_PANCREAS", "MIAPACA2_PANCREAS",
    "HEPG2_LIVER", "HUH7_LIVER",
    "U87MG_CENTRAL_NERVOUS_SYSTEM", "LN229_CENTRAL_NERVOUS_SYSTEM",
    "OVCAR3_OVARY", "SKOV3_OVARY",
    "K562_HAEMATOPOIETIC_AND_LYMPHOID_TISSUE", "HL60_HAEMATOPOIETIC_AND_LYMPHOID_TISSUE",
    "JURKAT_HAEMATOPOIETIC_AND_LYMPHOID_TISSUE",
    "HELA_CERVIX", "SIHA_CERVIX",
    "AGS_STOMACH", "MKN45_STOMACH",
    "786O_KIDNEY", "ACHN_KIDNEY",
    "UMUC3_URINARY_TRACT", "T24_URINARY_TRACT",
    "MG63_BONE",
]


def main():
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    pathways = json.loads(PATHWAYS_FILE.read_text(encoding="utf-8"))
    # Select top frequent genes across our 196 pathways for compact fast cBioPortal queries
    gene_freq = {}
    for pw in pathways:
        for g in pw["genes"]:
            gene_freq[g] = gene_freq.get(g, 0) + 1
    top_genes = [g for g, _ in sorted(gene_freq.items(), key=lambda kv: kv[1], reverse=True)[:450]]

    with httpx.Client(timeout=45.0) as client:
        # Intersect preferred samples with samples that have 3-way omics + drug treatment
        s_3way = set(client.get("https://www.cbioportal.org/api/sample-lists/ccle_broad_2019_3way_complete/sample-ids").json())
        s_treat = set(client.get("https://www.cbioportal.org/api/sample-lists/ccle_broad_2019_treatment/sample-ids").json())
        eligible = s_3way & s_treat
        selected_samples = [s for s in PREFERRED_SAMPLES if s in eligible]
        if len(selected_samples) < 30:
            for s in sorted(eligible):
                if s not in selected_samples:
                    selected_samples.append(s)
                if len(selected_samples) >= 35:
                    break
        print(f"Selected {len(selected_samples)} complete multi-omics + drug-response cell lines.")

        # Fetch clinical attributes (cancer type, tissue)
        clin_resp = client.post(
            "https://www.cbioportal.org/api/studies/ccle_broad_2019/clinical-data/fetch",
            json={"ids": selected_samples, "clinicalDataType": "SAMPLE", "projection": "SUMMARY"},
        )
        clin_rows = clin_resp.json() if clin_resp.status_code == 200 and isinstance(clin_resp.json(), list) else []
        clin_map = {}
        for row in clin_rows:
            if isinstance(row, dict) and "sampleId" in row:
                clin_map.setdefault(row["sampleId"], {})[row["clinicalAttributeId"]] = row["value"]

        cell_meta = []
        for sid in selected_samples:
            cl_name = sid.split("_")[0]
            tissue = "_".join(sid.split("_")[1:]).replace("_", " ").title() or "Unknown"
            c_info = clin_map.get(sid, {})
            cancer_type = c_info.get("CANCER_TYPE_DETAILED") or c_info.get("CANCER_TYPE") or tissue
            cell_meta.append(
                {
                    "cell_line_name": cl_name,
                    "cell_line_identifier": sid,
                    "cancer_type": cancer_type,
                    "tissue_type": tissue,
                    "dataset_source": "GDSC",  # Vis et al. 2016 GDSC/CCLE paired response
                }
            )
        (RAW_DIR / "cbioportal_cell_lines.json").write_text(json.dumps(cell_meta, indent=2), encoding="utf-8")

        # Resolve Entrez Gene IDs for top pathway genes
        print(f"Resolving Entrez IDs for {len(top_genes)} cancer pathway genes...")
        top_set = set(top_genes)
        entrez_to_hugo = {}
        for page in range(3):
            page_genes = client.get(
                f"https://www.cbioportal.org/api/genes?pageSize=20000&pageNumber={page}"
            ).json()
            if not page_genes:
                break
            for g in page_genes:
                sym = g.get("hugoGeneSymbol", "").upper()
                eid = g.get("entrezGeneId")
                if sym in top_set and isinstance(eid, int) and eid > 0:
                    entrez_to_hugo[eid] = sym
        entrez_ids = sorted(entrez_to_hugo.keys())
        print(f"Resolved {len(entrez_ids)} genes.")

        # 1. Fetch RNA-seq expression
        print("Fetching RNA-seq gene expression...")
        exp_data = client.post(
            "https://www.cbioportal.org/api/molecular-profiles/ccle_broad_2019_rna_seq_mrna/molecular-data/fetch",
            json={"sampleIds": selected_samples, "entrezGeneIds": entrez_ids},
        ).json()
        exp_profiles = {s.split("_")[0]: {} for s in selected_samples}
        for rec in exp_data:
            sid = rec["sampleId"]
            cl_name = sid.split("_")[0]
            hugo = entrez_to_hugo.get(rec["entrezGeneId"])
            val = rec.get("value")
            if hugo and val is not None:
                exp_profiles[cl_name][hugo] = float(val)
        (PROC_DIR / "expression_profiles.json").write_text(json.dumps(exp_profiles), encoding="utf-8")
        print(f"Saved expression profiles for {len(exp_profiles)} cell lines.")

        # 2. Fetch GISTIC CNV (-2, -1, 0, +1, +2)
        print("Fetching GISTIC copy number variations...")
        cna_data = client.post(
            "https://www.cbioportal.org/api/molecular-profiles/ccle_broad_2019_cna/molecular-data/fetch",
            json={"sampleIds": selected_samples, "entrezGeneIds": entrez_ids},
        ).json()
        cnv_profiles = {s.split("_")[0]: {} for s in selected_samples}
        for rec in cna_data:
            sid = rec["sampleId"]
            cl_name = sid.split("_")[0]
            hugo = entrez_to_hugo.get(rec["entrezGeneId"])
            val = rec.get("value")
            if hugo and val is not None:
                cnv_profiles[cl_name][hugo] = int(round(float(val)))
        (PROC_DIR / "cnv_profiles.json").write_text(json.dumps(cnv_profiles), encoding="utf-8")
        print(f"Saved CNV profiles for {len(cnv_profiles)} cell lines.")

        # 3. Fetch Somatic Mutations
        print("Fetching somatic mutations...")
        mut_data = client.post(
            "https://www.cbioportal.org/api/molecular-profiles/ccle_broad_2019_mutations/mutations/fetch?projection=SUMMARY",
            json={"sampleIds": selected_samples, "entrezGeneIds": entrez_ids},
        ).json()
        mut_profiles = {s.split("_")[0]: set() for s in selected_samples}
        for rec in mut_data:
            sid = rec["sampleId"]
            cl_name = sid.split("_")[0]
            hugo = entrez_to_hugo.get(rec["entrezGeneId"])
            if hugo:
                mut_profiles[cl_name].add(hugo)
        mut_serializable = {k: sorted(v) for k, v in mut_profiles.items()}
        (PROC_DIR / "mutation_profiles.json").write_text(json.dumps(mut_serializable), encoding="utf-8")
        print(f"Saved somatic mutations for {len(mut_serializable)} cell lines.")

        # 4. Fetch Measured Drug IC50 Responses (uM -> -log10(IC50 in M))
        print("Fetching measured IC50 drug responses...")
        stable_to_drug = {v: k for k, v in DRUG_STABLE_MAP.items()}
        ic50_data = client.post(
            "https://www.cbioportal.org/api/generic_assay_data/ccle_broad_2019_CCLE_drug_treatment_IC50/fetch",
            json={"sampleIds": selected_samples, "genericAssayStableIds": list(DRUG_STABLE_MAP.values())},
        ).json()

        resp_rows = []
        for rec in ic50_data:
            stable_id = rec.get("genericAssayStableId") or rec.get("stableId")
            drug_name = stable_to_drug.get(stable_id)
            sid = rec["sampleId"]
            cl_name = sid.split("_")[0]
            try:
                ic50_um = float(rec["value"])
            except (TypeError, ValueError):
                continue
            if not drug_name or ic50_um <= 0 or not math.isfinite(ic50_um):
                continue
            neg_log10_m = -math.log10(ic50_um * 1e-6)
            resp_rows.append(
                {
                    "drug_name": drug_name,
                    "cell_line_name": cl_name,
                    "cell_line_identifier": sid,
                    "ic50_uM": round(ic50_um, 6),
                    "neg_log10_ic50": round(neg_log10_m, 6),
                }
            )

        out_csv = PROC_DIR / "drug_response_gdsc.csv"
        with out_csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f, fieldnames=["drug_name", "cell_line_name", "cell_line_identifier", "ic50_uM", "neg_log10_ic50"]
            )
            writer.writeheader()
            writer.writerows(resp_rows)
        print(f"Saved {len(resp_rows)} real measured drug-cell IC50 rows to {out_csv}")


if __name__ == "__main__":
    main()
