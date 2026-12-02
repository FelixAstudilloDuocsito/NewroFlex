"""Pruebas unitarias para el modelo ML congelado y la integración con el LLM."""

import json
import unittest
from pathlib import Path

from infer import load_frozen_model, predict_session, verify_manifest
from features import FEATURE_NAMES, extract_session_features, normalize_rounds
from llm_integration import build_llm_prompt, deterministic_llm_fallback

BASE_DIR = Path(__file__).resolve().parent


class TestFrozenMLModel(unittest.TestCase):
    def test_manifest_integrity(self):
        manifest = verify_manifest()
        self.assertIn("modelo_cognitivo.joblib", manifest["files"])
        self.assertIn("modelo_cognitivo_web.json", manifest["files"])
        web_model = json.loads(
            (BASE_DIR / "frozen" / "modelo_cognitivo_web.json").read_text(encoding="utf-8")
        )
        self.assertEqual(web_model["featureNames"], FEATURE_NAMES)

    def test_synthetic_samples_ordered_scores(self):
        samples = json.loads((BASE_DIR / "data" / "synthetic_sessions_sample.json").read_text(encoding="utf-8"))
        model = load_frozen_model()
        results = [predict_session(s, model=model) for s in samples]
        # Perfil 0 (esperado) debe tener mayor puntaje que perfil 2 (significativo)
        self.assertGreater(results[0]["estimatedScore0to100"], results[2]["estimatedScore0to100"])
        self.assertEqual(results[0]["riskClass"], 0)
        self.assertEqual(results[2]["riskClass"], 2)

    def test_example_request_scenes_v1(self):
        example_path = BASE_DIR.parent / "entrenamiento_modelo_ia" / "data" / "scenes_v1_1" / "example_request.json"
        if example_path.exists():
            payload = json.loads(example_path.read_text(encoding="utf-8"))
            res = predict_session(payload)
            self.assertIn("estimatedScore0to100", res)
            self.assertEqual(len(res["topFactors"]), 6)

    def test_llm_prompt_and_fallback(self):
        samples = json.loads((BASE_DIR / "data" / "synthetic_sessions_sample.json").read_text(encoding="utf-8"))
        res = predict_session(samples[1])
        prompt = build_llm_prompt(res)
        self.assertIn("estimacion_ml", prompt["context"])
        fallback = deterministic_llm_fallback(res)
        self.assertIn("Resumen integrado", fallback)


class TestFeatureExtraction(unittest.TestCase):
    def test_firestore_hierarchy_supplies_scene_and_difficulty(self):
        rounds = normalize_rounds({
            "scenes": [{
                "scenario_id": "puzzle",
                "difficulties": [{
                    "id": "2",
                    "difficulty": 2,
                    "rounds": [{
                        "status": "completed",
                        "metrics": {
                            "totalPieces": 4,
                            "correctPlacements": 4,
                            "activeTimeMs": 8000,
                        },
                    }],
                }],
            }],
        })

        self.assertEqual(rounds[0]["scenarioId"], "puzzle")
        self.assertEqual(rounds[0]["difficultyLevel"], 2)

    def test_scenario_metrics_and_estimated_good_bad_times(self):
        rounds = [
            {
                "scenarioId": "puzzle",
                "difficultyLevel": 0,
                "status": "completed",
                "distractionsEnabled": True,
                "distractionCount": 2,
                "distractionDurationMs": 4000,
                "distractionIntensity": "high",
                "pausedDurationMs": 1000,
                "totalPieces": 10,
                "correctPlacements": 8,
                "incorrectPlacements": 2,
                "activeTimeMs": 10000,
                "aidsUsed": 2,
                "rotationEnabled": True,
            },
            {
                "scenarioId": "memory",
                "difficultyLevel": 0,
                "status": "completed",
                "distractionsEnabled": False,
                "distractionCount": 0,
                "distractionDurationMs": 0,
                "distractionIntensity": "none",
                "pausedDurationMs": 0,
                "totalPairs": 4,
                "correctPairAttempts": 3,
                "incorrectPairAttempts": 1,
                "pairsFound": 3,
                "activeTimeMs": 8000,
                "aidsUsed": 1,
                "previewDurationMs": 2000,
            },
            {
                "scenarioId": "pigeons",
                "difficultyLevel": 0,
                "status": "completed",
                "distractionsEnabled": False,
                "distractionCount": 0,
                "distractionDurationMs": 0,
                "distractionIntensity": "none",
                "pausedDurationMs": 0,
                "actualPigeonCount": 8,
                "userPigeonCount": 8,
                "responseTimeMs": 1500,
                "displayDurationMs": 3000,
                "retentionDelayMs": 2000,
                "movementLevel": "low",
            },
            {
                "scenarioId": "pigeons",
                "difficultyLevel": 0,
                "status": "completed",
                "distractionsEnabled": False,
                "distractionCount": 0,
                "distractionDurationMs": 0,
                "distractionIntensity": "none",
                "pausedDurationMs": 0,
                "actualPigeonCount": 8,
                "userPigeonCount": 6,
                "responseTimeMs": 2500,
                "displayDurationMs": 3000,
                "retentionDelayMs": 2000,
                "movementLevel": "low",
            },
        ]
        result = extract_session_features(rounds)
        features = result["features"]

        self.assertEqual(set(features), set(FEATURE_NAMES))
        self.assertAlmostEqual(features["puzzle_good_time_s_per_piece"], 0.8)
        self.assertAlmostEqual(features["puzzle_bad_time_s_per_piece"], 0.2)
        self.assertAlmostEqual(features["memory_good_time_s_per_pair"], 1.5)
        self.assertAlmostEqual(features["memory_bad_time_s_per_pair"], 0.5)
        self.assertAlmostEqual(features["pigeons_good_response_time_s"], 1.5)
        self.assertAlmostEqual(features["pigeons_bad_response_time_s"], 2.5)
        self.assertAlmostEqual(features["pigeons_exact_accuracy"], 0.5)


if __name__ == "__main__":
    unittest.main()
