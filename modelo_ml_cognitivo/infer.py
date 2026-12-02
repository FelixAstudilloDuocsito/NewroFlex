"""Inferencia con el modelo ML congelado y verificación de integridad SHA-256."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from features import FEATURE_LABELS_ES, FEATURE_NAMES, extract_session_features
from synthetic_data import CLASS_NAMES

FROZEN_DIR = Path(__file__).resolve().parent / "frozen"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest(frozen_dir: Path = FROZEN_DIR) -> dict[str, Any]:
    manifest_path = frozen_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"No existe manifest.json en {frozen_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for filename, meta in manifest["files"].items():
        fpath = frozen_dir / filename
        if not fpath.exists():
            raise FileNotFoundError(f"Falta archivo congelado: {fpath}")
        actual = sha256_file(fpath)
        if actual != meta["sha256"]:
            raise RuntimeError(
                f"Integridad comprometida en {filename}: esperado {meta['sha256']}, obtenido {actual}"
            )
    return manifest


def load_frozen_model(frozen_dir: Path = FROZEN_DIR):
    verify_manifest(frozen_dir)
    return joblib.load(frozen_dir / "modelo_cognitivo.joblib")


def predict_session(payload: dict[str, Any], model=None) -> dict[str, Any]:
    if model is None:
        model = load_frozen_model()

    extracted = extract_session_features(payload)
    vec = np.array([extracted["vector"]], dtype=float)
    probs = model.predict_proba(vec)[0]
    pred_class = int(np.argmax(probs))

    # Calcular contribuciones interpretables (z_i * (coef_sig - coef_exp))
    imputer = model.named_steps["imputer"]
    scaler = model.named_steps["scaler"]
    clf = model.named_steps["classifier"]

    imputed = imputer.transform(vec)[0]
    scaled = scaler.transform([imputed])[0]
    risk_weights = clf.coef_[2] - clf.coef_[0]

    factors = []
    for idx, name in enumerate(FEATURE_NAMES):
        raw_val = extracted["features"][name]
        is_missing = raw_val is None or (isinstance(raw_val, float) and math.isnan(raw_val))
        contrib = float(scaled[idx] * risk_weights[idx])
        factors.append({
            "feature": name,
            "label": FEATURE_LABELS_ES[name],
            "value": None if is_missing else round(float(raw_val), 4),
            "imputed": is_missing,
            "riskContribution": round(contrib, 4),
            "direction": "riesgo" if contrib > 0.05 else ("protector" if contrib < -0.05 else "neutral"),
        })

    factors.sort(key=lambda item: abs(item["riskContribution"]), reverse=True)

    p0, p1, p2 = float(probs[0]), float(probs[1]), float(probs[2])
    score_0_100 = round((p0 * 100.0) + (p1 * 50.0), 1)

    return {
        "modelVersion": "1.1.0-frozen",
        "riskClass": pred_class,
        "riskLabel": CLASS_NAMES[pred_class],
        "estimatedScore0to100": score_0_100,
        "probabilities": {
            "expected": round(p0, 4),
            "mild": round(p1, 4),
            "significant": round(p2, 4),
        },
        "dataCompleteness": extracted["meta"],
        "features": {
            k: (None if (v is None or (isinstance(v, float) and math.isnan(v))) else round(float(v), 4))
            for k, v in extracted["features"].items()
        },
        "topFactors": factors[:6],
        "disclaimer": (
            "Estimación automatizada generada por un modelo ML entrenado con datos sintéticos. "
            "Es una herramienta de apoyo y seguimiento; no constituye un diagnóstico médico."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Inferencia con modelo ML cognitivo congelado.")
    parser.add_argument("--input", required=True, help="Ruta al archivo JSON de sesión (scenes-v1 o Firestore).")
    parser.add_argument("--with-llm", action="store_true", help="Incluye el payload preparado para el LLM.")
    parser.add_argument("--call-llm", action="store_true", help="Llama a Ollama local para generar resumen LLM.")
    parser.add_argument("--llm-url", default="http://localhost:11434/api/chat", help="Endpoint del LLM.")
    parser.add_argument("--llm-model", default="qwen3:8b", help="Nombre del modelo LLM en Ollama.")
    args = parser.parse_args()

    raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    sessions = raw if isinstance(raw, list) else [raw]

    model = load_frozen_model()
    results = []
    for session in sessions:
        ml_res = predict_session(session, model=model)
        item: dict[str, Any] = {"mlAnalysis": ml_res}
        if args.with_llm or args.call_llm:
            from llm_integration import analyze_with_llm, build_llm_prompt
            item["llmPrompt"] = build_llm_prompt(ml_res)
            if args.call_llm:
                item["llmResponse"] = analyze_with_llm(
                    ml_res, endpoint=args.llm_url, model=args.llm_model
                )
        results.append(item)

    output = results[0] if len(results) == 1 else results
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
