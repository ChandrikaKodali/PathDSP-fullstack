"""Comprehensive Pytest suite for PathDSP backend, ML pipeline, SHAP, and REST APIs."""

import sys
from pathlib import Path
import numpy as np
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.session import SessionLocal, init_db
from app.main import app
from app.ml.feature_engineering.chem import compute_morgan_fingerprint, validate_smiles
from app.ml.feature_engineering.cnv_net import compute_cnv_net_features
from app.ml.feature_engineering.network import build_pathway_ppi_network
from app.ml.preprocessing.pipeline import PathDSPPreprocessor
from app.models.db_models import CellLine, Drug, ModelVersion, Pathway


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_headers(client):
    import uuid
    email = f"tester_{uuid.uuid4().hex[:8]}@pathdsp.org"
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Dr. Test Researcher",
            "email": email,
            "password": "TestPassword123",
            "institution": "PathDSP QA Lab",
        },
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "TestPassword123"},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}", "email": email}


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True


def test_feature_engineering_chem_and_validation():
    ok, canon, props = validate_smiles("CC(=O)OC1=CC=CC=C1C(=O)O")
    assert ok is True
    assert canon is not None
    assert props["molecular_formula"] == "C9H8O4"
    fp = compute_morgan_fingerprint(canon)
    assert fp.shape == (256,)
    assert set(np.unique(fp)).issubset({0.0, 1.0})

    ok_bad, _, _ = validate_smiles("NOT_A_VALID_SMILES_$$$")
    assert ok_bad is False
    with pytest.raises(ValueError):
        compute_morgan_fingerprint("NOT_A_VALID_SMILES_$$$")


def test_cnv_and_preprocessor_strict_validation():
    pathways = {"PW_1": ["EGFR", "TP53", "KRAS"], "PW_2": ["BRAF", "MAP2K1", "MYC"]}
    ppi = build_pathway_ppi_network(pathways)

    # Valid GISTIC scores (-2, -1, 0, +1, +2)
    vec = compute_cnv_net_features({"EGFR": 2, "TP53": -2, "KRAS": 0}, ppi, pathways, ["PW_1", "PW_2"])
    assert vec.shape == (2,)

    # Invalid GISTIC score must raise
    with pytest.raises(ValueError):
        compute_cnv_net_features({"EGFR": 5}, ppi, pathways, ["PW_1", "PW_2"])

    # Missing required modality must raise (never zero-fill)
    prep = PathDSPPreprocessor(pathway_ids=["PW_1", "PW_2"], pathway_names={"PW_1": "P1", "PW_2": "P2"})
    with pytest.raises(ValueError):
        prep.assemble_feature_vector({"CHEM": np.zeros(256, dtype=np.float32)})


def test_auth_registration_duplicate_login_logout_and_forgot_password(client):
    import uuid
    email = f"auth_{uuid.uuid4().hex[:8]}@pathdsp.org"
    payload = {"full_name": "Auth Tester", "email": email, "password": "Password99"}

    r1 = client.post("/api/auth/register", json=payload)
    assert r1.status_code == 201

    # Duplicate email prevented
    r2 = client.post("/api/auth/register", json=payload)
    assert r2.status_code == 409

    # Wrong password rejected
    bad_login = client.post("/api/auth/login", json={"email": email, "password": "WrongPassword1"})
    assert bad_login.status_code == 401

    # Valid login
    good_login = client.post("/api/auth/login", json={"email": email, "password": "Password99"})
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Honest forgot-password check when SMTP not configured
    fp = client.post("/api/auth/forgot-password", json={"email": email})
    assert fp.status_code == 200
    assert fp.json()["email_sent"] is False

    # Logout revokes token
    lo = client.post("/api/auth/logout", headers=headers)
    assert lo.status_code == 200
    me_after = client.get("/api/auth/me", headers=headers)
    assert me_after.status_code == 401


def test_drug_cell_line_and_pathway_endpoints(client):
    drugs = client.get("/api/drugs")
    assert drugs.status_code == 200
    d_list = drugs.json()
    assert len(d_list) > 0

    d_detail = client.get(f"/api/drugs/{d_list[0]['id']}")
    assert d_detail.status_code == 200
    assert "active_fingerprint_bits" in d_detail.json()
    assert "prediction_records" in d_detail.json()

    cells = client.get("/api/cell-lines")
    assert cells.status_code == 200
    c_list = cells.json()
    assert len(c_list) > 0

    c_detail = client.get(f"/api/cell-lines/{c_list[0]['id']}")
    assert c_detail.status_code == 200
    assert "pathway_enrichment" in c_detail.json()

    pws = client.get("/api/pathways")
    assert pws.status_code == 200
    assert len(pws.json()) >= 100


def test_dataset_upload_validation_and_deletion(client, auth_headers):
    headers = {"Authorization": auth_headers["Authorization"]}

    # Invalid CNV CSV (score 9 invalid for GISTIC)
    bad_csv = b"cell_line_name,EGFR,TP53\nTEST_CL,9,-2\n"
    res_bad = client.post(
        "/api/datasets/upload",
        headers=headers,
        data={"dataset_name": "Bad CNV", "dataset_type": "cnv", "source": "Custom"},
        files={"file": ("bad_cnv.csv", bad_csv, "text/csv")},
    )
    assert res_bad.status_code == 201
    assert res_bad.json()["validation_status"] == "invalid"
    bad_id = res_bad.json()["id"]

    # Valid drug_response CSV
    good_csv = b"drug_name,cell_line_name,response\nErlotinib,A549,5.42\n"
    res_good = client.post(
        "/api/datasets/upload",
        headers=headers,
        data={"dataset_name": "Valid Resp", "dataset_type": "drug_response", "source": "Custom"},
        files={"file": ("valid_resp.csv", good_csv, "text/csv")},
    )
    assert res_good.status_code == 201
    assert res_good.json()["validation_status"] == "valid"
    good_id = res_good.json()["id"]

    # Preview
    prev = client.get(f"/api/datasets/{good_id}", headers=headers)
    assert prev.status_code == 200
    assert prev.json()["row_count"] == 1

    # Cleanup
    assert client.delete(f"/api/datasets/{bad_id}", headers=headers).status_code == 200
    assert client.delete(f"/api/datasets/{good_id}", headers=headers).status_code == 200


def test_end_to_end_prediction_shap_history_isolation_and_reports(client, auth_headers):
    headers = {"Authorization": auth_headers["Authorization"]}

    status_res = client.get("/api/model/status")
    assert status_res.status_code == 200
    if not status_res.json().get("model_available"):
        pytest.skip("Trained model checkpoint not present in this test environment.")

    drugs = [d for d in client.get("/api/drugs?limit=500").json() if d["has_chem_features"] and d["has_dgnet_features"]]
    cells = [c for c in client.get("/api/cell-lines?limit=1500").json() if c["has_expression"] and c["has_mutation"] and c["has_cnv"]]
    assert len(drugs) > 0 and len(cells) > 0

    pred_res = client.post(
        "/api/predictions/predict",
        headers=headers,
        json={
            "drug_id": drugs[0]["id"],
            "cell_line_id": cells[0]["id"],
            "dataset_source": cells[0]["dataset_source"],
            "modalities": ["CHEM", "DG-Net", "EXP", "MUT-Net", "CNV-Net"],
        },
    )
    assert pred_res.status_code == 201, pred_res.text
    pred = pred_res.json()
    pred_id = pred["id"]
    assert isinstance(pred["predicted_response"], float)
    assert pred["predicted_ic50"] is not None
    assert len(pred["explanations"]) > 0

    # Local SHAP & Global SHAP
    exp_local = client.get(f"/api/explanations/{pred_id}", headers=headers)
    assert exp_local.status_code == 200
    assert len(exp_local.json()["top_10_features"]) > 0

    exp_global = client.get("/api/explanations/global", headers=headers)
    assert exp_global.status_code == 200
    assert len(exp_global.json()["top_pathways"]) > 0

    exp_global_plot = client.get("/api/explanations/global/plot", headers=headers)
    assert exp_global_plot.status_code == 200
    assert exp_global_plot.content[:4] == b"\x89PNG"

    # Reports (CSV & PDF)
    csv_res = client.get(f"/api/predictions/{pred_id}/report/csv", headers=headers)
    assert csv_res.status_code == 200
    assert "PathDSP Prediction Report" in csv_res.text

    pdf_res = client.get(f"/api/predictions/{pred_id}/report/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"

    # Dashboard & History reflect persisted prediction
    dash = client.get("/api/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["total_predictions"] >= 1

    # Ownership isolation: another user must get 403
    import uuid
    other_email = f"other_{uuid.uuid4().hex[:8]}@pathdsp.org"
    client.post("/api/auth/register", json={"full_name": "Other User", "email": other_email, "password": "Password99"})
    other_token = client.post("/api/auth/login", json={"email": other_email, "password": "Password99"}).json()["access_token"]
    forbidden = client.get(f"/api/predictions/{pred_id}", headers={"Authorization": f"Bearer {other_token}"})
    assert forbidden.status_code == 403

    # Delete prediction
    del_res = client.delete(f"/api/predictions/{pred_id}", headers=headers)
    assert del_res.status_code == 200


def test_gdsc2_excel_integration_and_backend_models_storage(client):
    from app.services.dataset_service import ln_ic50_to_neg_log10_m, normalize_bio_key, read_tabular_file

    # Exact conversion: LN_IC50 = 0 -> IC50 = 1 uM = 1e-6 M -> -log10(1e-6) = 6.0
    assert pytest.approx(ln_ic50_to_neg_log10_m(0.0), rel=1e-6) == 6.0
    assert normalize_bio_key("MDA-MB-231") == "MDAMB231"

    settings = get_settings()
    gdsc2_xlsx = settings.backend_data_path / "GDSC2_fitted_dose_response_27Oct23.xlsx"
    assert gdsc2_xlsx.exists()
    sample_df = read_tabular_file(gdsc2_xlsx, nrows=5)
    assert "LN_IC50" in sample_df.columns
    assert "DRUG_NAME" in sample_df.columns
    assert "CELL_LINE_NAME" in sample_df.columns

    status_res = client.get("/api/model/status")
    assert status_res.status_code == 200
    body = status_res.json()
    assert body["model_available"] is True
    assert body["version"] == "pathdsp-gdsc2-v2.0"
    assert (settings.models_data_path / "pathdsp-gdsc2-v2.0" / "pathdsp_fnn.pt").exists()
