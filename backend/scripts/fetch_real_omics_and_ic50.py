"""Fetch real measured CCLE/GDSC omics (cBioPortal) and IC50 responses (PharmacoDB) if publicly accessible."""

import json
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parent.parent.parent
PATHWAYS_FILE = ROOT / "data" / "pathways" / "cancer_pathways_196.json"
DRUGS_FILE = ROOT / "data" / "raw" / "pubchem_drugs.json"

CELL_LINES = [
    ("A549", "A549_LUNG", "Lung Adenocarcinoma", "Lung"),
    ("NCI-H460", "NCIH460_LUNG", "Large Cell Lung Carcinoma", "Lung"),
    ("NCI-H1975", "NCIH1975_LUNG", "Lung Adenocarcinoma", "Lung"),
    ("MCF7", "MCF7_BREAST", "Breast Invasive Ductal Carcinoma", "Breast"),
    ("MDA-MB-231", "MDAMB231_BREAST", "Triple-Negative Breast Cancer", "Breast"),
    ("BT-474", "BT474_BREAST", "HER2+ Breast Carcinoma", "Breast"),
    ("SK-BR-3", "SKBR3_BREAST", "HER2+ Breast Adenocarcinoma", "Breast"),
    ("T47D", "T47D_BREAST", "Breast Ductal Carcinoma", "Breast"),
    ("HCT116", "HCT116_LARGE_INTESTINE", "Colorectal Carcinoma", "Colon"),
    ("HT-29", "HT29_LARGE_INTESTINE", "Colorectal Adenocarcinoma", "Colon"),
    ("SW480", "SW480_LARGE_INTESTINE", "Colorectal Adenocarcinoma", "Colon"),
    ("LoVo", "LOVO_LARGE_INTESTINE", "Colorectal Adenocarcinoma", "Colon"),
    ("A375", "A375_SKIN", "Melanoma", "Skin"),
    ("SK-MEL-28", "SKMEL28_SKIN", "Melanoma", "Skin"),
    ("PC-3", "PC3_PROSTATE", "Prostate Adenocarcinoma", "Prostate"),
    ("DU145", "DU145_PROSTATE", "Prostate Carcinoma", "Prostate"),
    ("PANC-1", "PANC1_PANCREAS", "Pancreatic Ductal Adenocarcinoma", "Pancreas"),
    ("HepG2", "HEPG2_LIVER", "Hepatocellular Carcinoma", "Liver"),
    ("U-87MG", "U87MG_CENTRAL_NERVOUS_SYSTEM", "Glioblastoma", "Brain"),
    ("OVCAR-3", "OVCAR3_OVARY", "Ovarian Serous Adenocarcinoma", "Ovary"),
    ("K-562", "K562_HAEMATOPOIETIC_AND_LYMPHOID_TISSUE", "Chronic Myelogenous Leukemia", "Blood"),
    ("HL-60", "HL60_HAEMATOPOIETIC_AND_LYMPHOID_TISSUE", "Acute Myeloid Leukemia", "Blood"),
    ("Jurkat", "JURKAT_HAEMATOPOIETIC_AND_LYMPHOID_TISSUE", "T-Cell Acute Lymphoblastic Leukemia", "Blood"),
    ("HeLa", "HELA_CERVIX", "Cervical Adenocarcinoma", "Cervix"),
]


def probe_apis():
    with httpx.Client(timeout=25.0) as client:
        # 1. Probe cBioPortal ccle_broad_2019 molecular profiles
        print("Probing cBioPortal ccle_broad_2019...")
        r = client.get("https://www.cbioportal.org/api/studies/ccle_broad_2019/molecular-profiles")
        print("  cBioPortal status:", r.status_code)
        if r.status_code == 200:
            for mp in r.json():
                print("   -", mp["molecularProfileId"], "|", mp["molecularAlterationType"])

        # 2. Probe PharmacoDB GraphQL
        print("Probing PharmacoDB GraphQL...")
        gql = {
            "query": """
            query {
              experiments(compoundName: "Erlotinib", datasetName: "GDSC2", first: 5) {
                edges {
                  node {
                    cell_line { name }
                    compound { name }
                    dose_response { IC50 AAC }
                  }
                }
              }
            }
            """
        }
        try:
            pr = client.post("https://pharmacodb.pmgenomics.ca/graphql", json=gql)
            print("  PharmacoDB status:", pr.status_code, pr.text[:300])
        except Exception as exc:
            print("  PharmacoDB error:", exc)


if __name__ == "__main__":
    probe_apis()
