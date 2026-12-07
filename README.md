# PathDSP – Explainable Drug Sensitivity Prediction System

A full-stack computational oncology research platform implementing the **PathDSP** pathway-enrichment deep learning methodology (*Tang & Gottlieb, Scientific Reports 2021, DOI: 10.1038/s41598-021-82612-7*).

> **Research Disclaimer:** PathDSP is a computational research-support platform and is **not** clinically validated for patient diagnosis or treatment recommendations.

## Architecture Overview

- **Frontend:** React 18, Vite, Tailwind CSS, Recharts, Lucide Icons, Framer Motion, Axios, React Router v7
- **Backend:** FastAPI, Uvicorn, Pydantic v2, SQLAlchemy ORM, PyJWT, bcrypt, ReportLab
- **Machine Learning & Bioinformatics:** PyTorch FNN, SHAP (`GradientExplainer` / `DeepExplainer`), RDKit (256-bit Morgan fingerprints), GSEApy (`ssGSEA`), SciPy, Scikit-learn, Matplotlib/Seaborn
- **Database:** SQLite (local development) / PostgreSQL (production via `DATABASE_URL`)

### Five PathDSP Input Modalities
1. **CHEM:** 256-bit RDKit Morgan circular fingerprints (radius=2) from canonical SMILES.
2. **DG-Net:** NetPEA-style pathway enrichment from drug targets expanded on the PPI network.
3. **EXP:** Single-sample Gene Set Enrichment Analysis (`ssGSEA`) across 196 curated NCI-PID & KEGG cancer signaling pathways.
4. **MUT-Net:** Random Walk with Restart (RWR) + permutation-normalized pathway enrichment from somatic mutations.
5. **CNV-Net:** Non-diploid GISTIC copy number alterations (`-2, -1, +1, +2`, excluding `0`) mapped onto PPI pathways.

## Local Setup & Startup Commands

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Initialize/seed reference data and train the initial PyTorch PathDSP model (optional if `data/pathdsp.db` and `data/models/pathdsp-fnn-v1.0` are already present):
```powershell
python scripts/fetch_reference_data.py
python scripts/fetch_cbioportal_cohort.py
python scripts/seed_and_train.py
```

Start the FastAPI backend:
```powershell
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Backend API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 2. Frontend Setup
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```
- Frontend App: `http://localhost:5173`

### 3. Running Tests
Backend (Pytest):
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```
Frontend (Vitest + Production Build):
```powershell
npm test --prefix frontend
npm run build --prefix frontend
```

## Docker Compose (Production-Ready PostgreSQL Setup)
```bash
docker compose up --build
```
