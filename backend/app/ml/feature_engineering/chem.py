"""Chemical structure processing (CHEM modality) using RDKit 256-bit Morgan fingerprints."""

from pathlib import Path
from typing import Any, Dict, Optional, Tuple
import numpy as np
from rdkit import Chem
from rdkit.Chem import Descriptors, rdFingerprintGenerator, rdMolDescriptors
from rdkit.Chem.Draw import rdMolDraw2D

FINGERPRINT_BITS = 256
MORGAN_RADIUS = 2


def validate_smiles(smiles: str) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """Validate a SMILES string and extract canonical SMILES and physicochemical properties."""
    if not smiles or not isinstance(smiles, str):
        return False, None, {"error": "Empty or non-string SMILES."}
    mol = Chem.MolFromSmiles(smiles.strip())
    if mol is None:
        return False, None, {"error": f"RDKit failed to parse SMILES: {smiles}"}

    canonical = Chem.MolToSmiles(mol, canonical=True)
    props = {
        "canonical_smiles": canonical,
        "molecular_formula": rdMolDescriptors.CalcMolFormula(mol),
        "molecular_weight": round(float(Descriptors.MolWt(mol)), 4),
        "heavy_atom_count": int(mol.GetNumHeavyAtoms()),
        "logp": round(float(Descriptors.MolLogP(mol)), 4),
        "hbd": int(rdMolDescriptors.CalcNumHBD(mol)),
        "hba": int(rdMolDescriptors.CalcNumHBA(mol)),
    }
    return True, canonical, props


def render_smiles_svg(smiles: str, width: int = 340, height: int = 240) -> Optional[str]:
    """Render a clean 2D chemical structure SVG string for a valid SMILES."""
    mol = Chem.MolFromSmiles(smiles.strip()) if smiles else None
    if mol is None:
        return None
    drawer = rdMolDraw2D.MolDraw2DSVG(width, height)
    drawer.drawOptions().clearBackground = False
    drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    return drawer.GetDrawingText()


def compute_morgan_fingerprint(
    smiles: str,
    n_bits: int = FINGERPRINT_BITS,
    radius: int = MORGAN_RADIUS,
    cache_path: Optional[Path] = None,
) -> np.ndarray:
    """Compute a 256-bit Morgan circular fingerprint matching PathDSP's CHEM representation."""
    ok, canonical, info = validate_smiles(smiles)
    if not ok or canonical is None:
        raise ValueError(info.get("error", "Invalid SMILES string."))

    cache: Dict[str, np.ndarray] = {}
    if cache_path and cache_path.exists():
        try:
            loaded = np.load(cache_path, allow_pickle=False)
            cache = {k: loaded[k] for k in loaded.files}
            if canonical in cache and cache[canonical].shape == (n_bits,):
                return cache[canonical].astype(np.float32)
        except Exception:
            cache = {}

    mol = Chem.MolFromSmiles(canonical)
    if mol is None:
        raise ValueError(f"Unable to construct RDKit molecule for {canonical}")

    gen = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=n_bits)
    fp = gen.GetFingerprintAsNumPy(mol).astype(np.float32)
    if fp.shape != (n_bits,):
        raise ValueError(f"Expected {n_bits}-bit fingerprint, got shape {fp.shape}")

    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache[canonical] = fp
        np.savez_compressed(cache_path, **cache)

    return fp
