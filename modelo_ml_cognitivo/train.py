"""Entrenamiento, evaluación y congelación del modelo ML de estimación cognitiva."""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from features import FEATURE_LABELS_ES, FEATURE_NAMES, extract_session_features
from synthetic_data import CLASS_NAMES, generate_synthetic_session

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
FROZEN_DIR = BASE_DIR / "frozen"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_dataset(n_per_class: int = 500, seed: int = 42) -> tuple[pd.DataFrame, np.ndarray, list[dict]]:
    rng = random.Random(seed)
    rows: list[list[float]] = []
    labels: list[int] = []
    sample_sessions: list[dict] = []

    idx = 0
    for label in (0, 1, 2):
        for i in range(n_per_class):
            session = generate_synthetic_session(
                label=label,
                rng=rng,
                session_idx=idx,
                include_missing_scene=(i >= 5),
            )
            extracted = extract_session_features(session)
            rows.append(extracted["vector"])
            labels.append(label)
            if i == 0:
                sample_sessions.append(session)
            idx += 1

    df = pd.DataFrame(rows, columns=FEATURE_NAMES)
    return df, np.array(labels, dtype=int), sample_sessions


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    FROZEN_DIR.mkdir(parents=True, exist_ok=True)

    df, y, sample_sessions = build_dataset(n_per_class=500, seed=42)
    df_out = df.copy()
    df_out["label"] = y
    df_out.to_csv(DATA_DIR / "synthetic_features.csv", index=False)
    (DATA_DIR / "synthetic_sessions_sample.json").write_text(
        json.dumps(sample_sessions, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    X_train, X_test, y_train, y_test = train_test_split(
        df.values, y, test_size=0.2, random_state=42, stratify=y
    )

    candidates = {
        "logistic_regression": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("classifier", LogisticRegression(max_iter=1000, C=1.0, random_state=42)),
        ]),
        "random_forest": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("classifier", RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42)),
        ]),
        "gradient_boosting": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("classifier", GradientBoostingClassifier(n_estimators=150, max_depth=3, random_state=42)),
        ]),
    }

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_summary: dict[str, dict[str, float]] = {}

    for name, pipe in candidates.items():
        scores = cross_val_score(pipe, X_train, y_train, cv=cv, scoring="f1_macro")
        cv_summary[name] = {
            "cv_f1_macro_mean": round(float(scores.mean()), 4),
            "cv_f1_macro_std": round(float(scores.std()), 4),
        }
        print(f"[CV 5-fold] {name}: f1_macro={scores.mean():.4f} +/- {scores.std():.4f}")

    # Entrenamos el modelo principal interpretable y portable (LogisticRegression)
    best_pipe = candidates["logistic_regression"]
    best_pipe.fit(X_train, y_train)

    y_pred = best_pipe.predict(X_test)
    y_prob = best_pipe.predict_proba(X_test)

    acc = float(accuracy_score(y_test, y_pred))
    f1_mac = float(f1_score(y_test, y_pred, average="macro"))
    auc_ovr = float(roc_auc_score(y_test, y_prob, multi_class="ovr"))
    cm = confusion_matrix(y_test, y_pred).tolist()
    report = classification_report(
        y_test,
        y_pred,
        target_names=[CLASS_NAMES[i] for i in (0, 1, 2)],
        output_dict=True,
    )

    print(f"[TEST] accuracy={acc:.4f}, f1_macro={f1_mac:.4f}, roc_auc_ovr={auc_ovr:.4f}")
    print(f"[TEST] confusion_matrix={cm}")

    # Reentrenamos sobre el 100% del dataset sintético para congelar el artefacto final
    final_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
        ("classifier", LogisticRegression(max_iter=1000, C=1.0, random_state=42)),
    ])
    final_pipe.fit(df.values, y)

    joblib_path = FROZEN_DIR / "modelo_cognitivo.joblib"
    joblib.dump(final_pipe, joblib_path)

    imputer: SimpleImputer = final_pipe.named_steps["imputer"]
    scaler: StandardScaler = final_pipe.named_steps["scaler"]
    clf: LogisticRegression = final_pipe.named_steps["classifier"]

    web_payload = {
        "modelVersion": "1.1.0-frozen",
        "modelType": "LogisticRegressionPipeline",
        "trainedOn": "synthetic-older-adults-v1",
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "classes": [
            {"id": 0, "key": "expected", "label": CLASS_NAMES[0]},
            {"id": 1, "key": "mild", "label": CLASS_NAMES[1]},
            {"id": 2, "key": "significant", "label": CLASS_NAMES[2]},
        ],
        "featureNames": FEATURE_NAMES,
        "featureLabelsEs": FEATURE_LABELS_ES,
        "imputerMedians": [float(x) for x in imputer.statistics_],
        "scalerMeans": [float(x) for x in scaler.mean_],
        "scalerScales": [float(x) for x in scaler.scale_],
        "coefficients": [[float(v) for v in row] for row in clf.coef_],
        "intercepts": [float(v) for v in clf.intercept_],
        "evaluationSummary": {
            "testAccuracy": round(acc, 4),
            "testF1Macro": round(f1_mac, 4),
            "testRocAucOvr": round(auc_ovr, 4),
        },
    }

    web_json_path = FROZEN_DIR / "modelo_cognitivo_web.json"
    web_json_str = json.dumps(web_payload, ensure_ascii=False, indent=2)
    web_json_path.write_text(web_json_str, encoding="utf-8")

    eval_report = {
        "dataset": {
            "total_sessions": int(len(y)),
            "train_sessions": int(len(y_train)),
            "test_sessions": int(len(y_test)),
            "class_distribution": {CLASS_NAMES[k]: int((y == k).sum()) for k in (0, 1, 2)},
        },
        "cross_validation": cv_summary,
        "selected_model": "logistic_regression",
        "test_metrics": {
            "accuracy": round(acc, 4),
            "f1_macro": round(f1_mac, 4),
            "roc_auc_ovr": round(auc_ovr, 4),
            "confusion_matrix": cm,
            "classification_report": report,
        },
    }
    eval_path = FROZEN_DIR / "evaluation_report.json"
    eval_path.write_text(json.dumps(eval_report, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "package": "neuroflex-ml-cognitivo",
        "version": "1.1.0",
        "frozenAt": datetime.now(timezone.utc).isoformat(),
        "modelType": "scikit-learn Pipeline (SimpleImputer + StandardScaler + LogisticRegression)",
        "files": {
            "modelo_cognitivo.joblib": {
                "sha256": sha256_file(joblib_path),
                "sizeBytes": joblib_path.stat().st_size,
            },
            "modelo_cognitivo_web.json": {
                "sha256": sha256_file(web_json_path),
                "sizeBytes": web_json_path.stat().st_size,
            },
            "evaluation_report.json": {
                "sha256": sha256_file(eval_path),
                "sizeBytes": eval_path.stat().st_size,
            },
        },
    }
    (FROZEN_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Modelo congelado exitosamente en {FROZEN_DIR}")


if __name__ == "__main__":
    main()
