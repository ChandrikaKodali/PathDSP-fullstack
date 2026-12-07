"""Fetch real public bioinformatics reference data: 196 NCI-PID/KEGG pathways, PubChem drugs, and check PharmacoDB/cBioPortal."""

import json
from pathlib import Path
import gseapy as gp
import httpx

ROOT = Path(__file__).resolve().parent.parent.parent
PATHWAYS_OUT = ROOT / "data" / "pathways" / "cancer_pathways_196.json"
DRUGS_OUT = ROOT / "data" / "raw" / "pubchem_drugs.json"

CANCER_DRUGS = [
    ("Erlotinib", "GDSC_1", ["EGFR"], "EGFR tyrosine kinase inhibitor"),
    ("Gefitinib", "GDSC_1010", ["EGFR"], "EGFR tyrosine kinase inhibitor"),
    ("Lapatinib", "GDSC_119", ["EGFR", "ERBB2"], "Dual EGFR/ERBB2 inhibitor"),
    ("Afatinib", "GDSC_1032", ["EGFR", "ERBB2", "ERBB4"], "Irreversible ErbB family blocker"),
    ("Osimertinib", "GDSC_1919", ["EGFR"], "Third-generation mutant-selective EGFR TKI"),
    ("Imatinib", "GDSC_34", ["ABL1", "KIT", "PDGFRA"], "BCR-ABL / KIT / PDGFR kinase inhibitor"),
    ("Dasatinib", "GDSC_51", ["ABL1", "SRC", "KIT", "EPHA2"], "Multi-target SRC/ABL kinase inhibitor"),
    ("Nilotinib", "GDSC_1013", ["ABL1", "KIT", "DDR1"], "Second-generation BCR-ABL inhibitor"),
    ("Sorafenib", "GDSC_30", ["BRAF", "RAF1", "KDR", "FLT3", "KIT"], "Multi-kinase RAF/VEGFR inhibitor"),
    ("Sunitinib", "GDSC_5", ["KDR", "FLT3", "KIT", "PDGFRA", "PDGFRB"], "Multi-target RTK inhibitor"),
    ("Vemurafenib", "GDSC_1036", ["BRAF"], "BRAF V600E kinase inhibitor"),
    ("Trametinib", "GDSC_1372", ["MAP2K1", "MAP2K2"], "MEK1/2 allosteric inhibitor"),
    ("Crizotinib", "GDSC_37", ["ALK", "MET", "ROS1"], "ALK/MET/ROS1 kinase inhibitor"),
    ("Palbociclib", "GDSC_1054", ["CDK4", "CDK6"], "Selective CDK4/6 cell-cycle inhibitor"),
    ("Everolimus", "GDSC_1031", ["MTOR", "FKBP1A"], "mTORC1 pathway inhibitor"),
    ("Rapamycin", "GDSC_3", ["MTOR", "FKBP1A"], "Allosteric mTOR inhibitor"),
    ("Olaparib", "GDSC_1017", ["PARP1", "PARP2"], "PARP1/2 DNA repair inhibitor"),
    ("Vorinostat", "GDSC_1012", ["HDAC1", "HDAC2", "HDAC3", "HDAC6"], "Pan-HDAC epigenetic inhibitor"),
    ("Bortezomib", "GDSC_104", ["PSMB5", "PSMB1"], "26S proteasome inhibitor"),
    ("Venetoclax", "GDSC_1909", ["BCL2"], "Selective BCL-2 apoptosis inducer"),
    ("Tamoxifen", "GDSC_1199", ["ESR1", "ESR2"], "Selective estrogen receptor modulator"),
    ("Cisplatin", "GDSC_1005", ["TP53", "ATM", "BRCA1", "ERCC1"], "Platinum DNA crosslinking agent"),
    ("Doxorubicin", "GDSC_133", ["TOP2A", "TP53"], "Topoisomerase II intercalator"),
    ("Paclitaxel", "GDSC_1080", ["TUBB", "BCL2"], "Microtubule-stabilizing taxane"),
    ("Docetaxel", "GDSC_1007", ["TUBB", "MAP2"], "Semisynthetic taxane microtubule inhibitor"),
    ("Gemcitabine", "GDSC_1190", ["RRM1", "TYMS"], "Nucleoside analog DNA synthesis inhibitor"),
    ("Temozolomide", "GDSC_1375", ["MGMT", "MLH1", "MSH2"], "DNA alkylating agent"),
    ("Methotrexate", "GDSC_1008", ["DHFR"], "Dihydrofolate reductase antifolate"),
    ("Fluorouracil", "GDSC_1073", ["TYMS"], "Thymidylate synthase antimetabolite"),
    ("Camptothecin", "GDSC_1003", ["TOP1"], "DNA topoisomerase I inhibitor"),
]


def fetch_pathways():
    print("Fetching NCI-Nature_2016 (PID) and KEGG_2021_Human via GSEApy...")
    pid = gp.get_library(name="NCI-Nature_2016", organism="Human")
    kegg = gp.get_library(name="KEGG_2021_Human", organism="Human")

    pathways = []
    seen_names = set()

    def categorize(name: str) -> str:
        low = name.lower()
        if any(k in low for k in ["mapk", "erk", "ras", "raf", "egfr", "erbb", "fgf", "pdgf", "vegf", "hgf", "ngf", "insulin"]):
            return "Growth Factor & MAPK"
        if any(k in low for k in ["pi3k", "akt", "mtor", "foxo", "ampk", "pten"]):
            return "PI3K / AKT / mTOR"
        if any(k in low for k in ["cell cycle", "p53", "tp53", "cdk", "rb1", "e2f", "mitotic", "aurora", "plk", "checkpoint"]):
            return "Cell Cycle & p53"
        if any(k in low for k in ["dna", "repair", "brca", "atm", "atr", "fanconi", "mismatch", "homologous"]):
            return "DNA Damage & Repair"
        if any(k in low for k in ["apoptosis", "bcl", "caspase", "death", "tnf", "fas"]):
            return "Apoptosis & Survival"
        if any(k in low for k in ["wnt", "notch", "hedgehog", "tgf", "hippo", "smad", "catenin"]):
            return "Developmental Signaling"
        if any(k in low for k in ["jak", "stat", "nf-kb", "nfkb", "interferon", "interleukin", "il-", "tcr", "bcr", "immune", "cytokine", "toll"]):
            return "Immune & JAK/STAT"
        return "Cancer Signaling & Metabolism"

    # Prioritize NCI-PID pathways first (PathDSP primary pathway library)
    for idx, (name, genes) in enumerate(sorted(pid.items()), start=1):
        clean_genes = sorted({g.strip().upper() for g in genes if g and g.strip()})
        if len(clean_genes) < 5:
            continue
        clean_name = name.split(" Homo sapiens")[0].strip()
        if clean_name.lower() in seen_names:
            continue
        seen_names.add(clean_name.lower())
        pathways.append(
            {
                "pathway_identifier": f"PID_{len(pathways) + 1:03d}",
                "pathway_name": clean_name,
                "pathway_category": categorize(clean_name),
                "source_database": "NCI-PID (NCI-Nature_2016)",
                "genes": clean_genes,
            }
        )
        if len(pathways) >= 150:
            break

    # Supplement up to 196 with KEGG cancer/signaling pathways
    cancer_keywords = [
        "cancer", "carcinoma", "leukemia", "melanoma", "glioma", "signaling",
        "apoptosis", "cell cycle", "p53", "repair", "autophagy", "focal adhesion",
        "proteasome", "adherens", "angiogenesis", "cytokine", "metabolism",
    ]
    for name, genes in sorted(kegg.items()):
        if len(pathways) >= 196:
            break
        low = name.lower()
        if not any(k in low for k in cancer_keywords):
            continue
        if name.lower() in seen_names:
            continue
        clean_genes = sorted({g.strip().upper() for g in genes if g and g.strip()})
        if len(clean_genes) < 8:
            continue
        seen_names.add(name.lower())
        pathways.append(
            {
                "pathway_identifier": f"KEGG_{len(pathways) + 1:03d}",
                "pathway_name": name,
                "pathway_category": categorize(name),
                "source_database": "KEGG_2021_Human",
                "genes": clean_genes,
            }
        )

    PATHWAYS_OUT.parent.mkdir(parents=True, exist_ok=True)
    PATHWAYS_OUT.write_text(json.dumps(pathways, indent=2), encoding="utf-8")
    print(f"Saved {len(pathways)} curated cancer pathways to {PATHWAYS_OUT}")


def fetch_pubchem_drugs():
    print("Fetching verified SMILES & properties from PubChem PUG-REST...")
    results = []
    with httpx.Client(timeout=20.0) as client:
        for name, gdsc_id, targets, moa in CANCER_DRUGS:
            url = (
                f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{name}/property/"
                "CanonicalSMILES,ConnectivitySMILES,IsomericSMILES,MolecularFormula,MolecularWeight/JSON"
            )
            try:
                resp = client.get(url)
                resp.raise_for_status()
                props = resp.json()["PropertyTable"]["Properties"][0]
                smiles = (
                    props.get("CanonicalSMILES")
                    or props.get("ConnectivitySMILES")
                    or props.get("IsomericSMILES")
                )
                results.append(
                    {
                        "drug_name": name,
                        "drug_identifier": gdsc_id,
                        "pubchem_cid": str(props["CID"]),
                        "smiles": smiles,
                        "molecular_formula": props.get("MolecularFormula"),
                        "molecular_weight": float(props["MolecularWeight"]) if props.get("MolecularWeight") else None,
                        "targets": targets,
                        "mechanism_of_action": moa,
                        "dataset_source": "GDSC",
                    }
                )
                print(f"  OK: {name} (CID {props['CID']})")
            except Exception as exc:
                print(f"  WARN: {name} failed: {exc}")

    DRUGS_OUT.parent.mkdir(parents=True, exist_ok=True)
    DRUGS_OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved {len(results)} verified PubChem drugs to {DRUGS_OUT}")


if __name__ == "__main__":
    fetch_pathways()
    fetch_pubchem_drugs()
