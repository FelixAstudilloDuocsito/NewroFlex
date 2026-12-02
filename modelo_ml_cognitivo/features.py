"""Extracción determinista de características clínicas y de rendimiento por sesión.

Acepta tanto el formato del contrato `scenes-v1` (lista plana `rounds`) como el
formato exportado desde Firestore en el dashboard (`scenes` -> `difficulties` -> `rounds`).
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any

FEATURE_NAMES: list[str] = [
    "completion_rate",
    "abandonment_rate",
    "mean_difficulty",
    "distraction_ratio",
    "distraction_count_per_round",
    "distraction_duration_s_per_round",
    "pause_time_s_per_round",
    "mean_distraction_intensity",
    "puzzle_completion_ratio",
    "puzzle_error_rate",
    "puzzle_time_per_piece_s",
    "puzzle_aids_per_piece",
    "puzzle_completed_flag",
    "puzzle_good_time_s_per_piece",
    "puzzle_bad_time_s_per_piece",
    "puzzle_rotation_enabled_rate",
    "memory_accuracy",
    "memory_pairs_ratio",
    "memory_incorrect_per_pair",
    "memory_time_per_pair_s",
    "memory_aids_per_pair",
    "memory_good_time_s_per_pair",
    "memory_bad_time_s_per_pair",
    "memory_preview_s_per_pair",
    "pigeons_exact_accuracy",
    "pigeons_mean_abs_error",
    "pigeons_response_time_s",
    "pigeons_no_response_rate",
    "pigeons_mean_actual_count",
    "pigeons_display_time_s",
    "pigeons_retention_delay_s",
    "pigeons_movement_level",
    "pigeons_good_response_time_s",
    "pigeons_bad_response_time_s",
]

FEATURE_LABELS_ES: dict[str, str] = {
    "completion_rate": "Tasa global de rondas completadas",
    "abandonment_rate": "Tasa de abandono o interrupción",
    "mean_difficulty": "Dificultad promedio enfrentada",
    "distraction_ratio": "Proporción de rondas con distractores",
    "distraction_count_per_round": "Distracciones por ronda",
    "distraction_duration_s_per_round": "Duración de distractores por ronda (s)",
    "pause_time_s_per_round": "Tiempo en pausa por ronda (s)",
    "mean_distraction_intensity": "Intensidad promedio de distractores",
    "puzzle_completion_ratio": "Biblioteca: proporción de piezas completadas",
    "puzzle_error_rate": "Biblioteca: tasa de colocaciones incorrectas",
    "puzzle_time_per_piece_s": "Biblioteca: tiempo normalizado por pieza (s)",
    "puzzle_aids_per_piece": "Biblioteca: ayudas por pieza",
    "puzzle_completed_flag": "Biblioteca: al menos una ronda completada",
    "puzzle_good_time_s_per_piece": "Biblioteca: tiempo estimado en aciertos por pieza (s)",
    "puzzle_bad_time_s_per_piece": "Biblioteca: tiempo estimado en errores por pieza (s)",
    "puzzle_rotation_enabled_rate": "Biblioteca: proporción con rotación activada",
    "memory_accuracy": "Memoria: precisión de emparejamiento",
    "memory_pairs_ratio": "Memoria: proporción de parejas encontradas",
    "memory_incorrect_per_pair": "Memoria: intentos fallidos por pareja",
    "memory_time_per_pair_s": "Memoria: tiempo normalizado por pareja (s)",
    "memory_aids_per_pair": "Memoria: ayudas por pareja",
    "memory_good_time_s_per_pair": "Memoria: tiempo estimado en aciertos por pareja (s)",
    "memory_bad_time_s_per_pair": "Memoria: tiempo estimado en errores por pareja (s)",
    "memory_preview_s_per_pair": "Memoria: vista previa por pareja (s)",
    "pigeons_exact_accuracy": "Palomas: tasa de conteo exacto",
    "pigeons_mean_abs_error": "Palomas: error absoluto medio de conteo",
    "pigeons_response_time_s": "Palomas: tiempo de respuesta (s)",
    "pigeons_no_response_rate": "Palomas: tasa de rondas sin respuesta",
    "pigeons_mean_actual_count": "Palomas: cantidad promedio presentada",
    "pigeons_display_time_s": "Palomas: tiempo de exposición (s)",
    "pigeons_retention_delay_s": "Palomas: demora de retención (s)",
    "pigeons_movement_level": "Palomas: nivel de movimiento",
    "pigeons_good_response_time_s": "Palomas: tiempo en respuestas exactas (s)",
    "pigeons_bad_response_time_s": "Palomas: tiempo en respuestas inexactas (s)",
}


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def _mean(values: list[float]) -> float:
    if not values:
        return float("nan")
    return sum(values) / len(values)


def _parse_iso_ms(ts: Any) -> float | None:
    if not isinstance(ts, str) or not ts.strip():
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.timestamp() * 1000.0
    except ValueError:
        return None


def _unwrap_firestore_round(
    round_doc: dict[str, Any],
    fallback_scene: str = "",
    fallback_difficulty: Any = 0,
) -> dict[str, Any]:
    """Normaliza un documento de ronda de Firestore o scenes-v1 a un dict plano."""
    metrics = round_doc.get("metrics")
    if not metrics and round_doc.get("metrics_json"):
        try:
            metrics = json.loads(round_doc["metrics_json"])
        except (TypeError, json.JSONDecodeError):
            metrics = {}

    if isinstance(metrics, dict) and isinstance(metrics.get("request"), dict):
        req_rounds = metrics["request"].get("rounds")
        if isinstance(req_rounds, list) and req_rounds:
            metrics = req_rounds[0]

    flat: dict[str, Any] = dict(round_doc)
    if isinstance(metrics, dict):
        flat.update(metrics)
    else:
        flat.update(round_doc)

    # Top-level fields as fallback
    for key in ("status", "scenarioId", "scenario_id", "difficultyLevel", "difficulty"):
        if key not in flat and key in round_doc:
            flat[key] = round_doc[key]

    if not flat.get("scenarioId"):
        flat["scenarioId"] = flat.get("scenario_id") or fallback_scene
    if flat.get("difficultyLevel") is None:
        flat["difficultyLevel"] = (
            flat.get("difficulty")
            if flat.get("difficulty") is not None
            else fallback_difficulty
        )
    return flat


def normalize_rounds(payload: dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convierte cualquier payload soportado (scenes-v1 o sesión Firestore) en lista de rondas planas."""
    if isinstance(payload, list):
        return [_unwrap_firestore_round(r) for r in payload if isinstance(r, dict)]

    if not isinstance(payload, dict):
        raise ValueError("El payload debe ser un objeto JSON o una lista de rondas.")

    if isinstance(payload.get("rounds"), list):
        return [_unwrap_firestore_round(r) for r in payload["rounds"] if isinstance(r, dict)]

    rounds: list[dict[str, Any]] = []
    for scene in payload.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        scene_id = scene.get("scenario_id") or scene.get("id") or ""
        for diff in scene.get("difficulties") or []:
            if not isinstance(diff, dict):
                continue
            diff_level = diff.get("difficulty") or diff.get("id") or 0
            for r in diff.get("rounds") or []:
                if isinstance(r, dict):
                    norm = _unwrap_firestore_round(
                        r,
                        fallback_scene=scene_id,
                        fallback_difficulty=diff_level,
                    )
                    rounds.append(norm)

    for r in payload.get("legacyRounds") or []:
        if isinstance(r, dict):
            rounds.append(_unwrap_firestore_round(r))

    return rounds


def extract_session_features(payload: dict[str, Any] | list[dict[str, Any]]) -> dict[str, Any]:
    """Extrae las características cognitivas y de contexto disponibles de una sesión."""
    rounds = normalize_rounds(payload)
    if not rounds:
        raise ValueError("La sesión no contiene rondas evaluables.")

    completed_count = 0
    abandoned_count = 0
    difficulties: list[float] = []
    distractions_flags: list[float] = []
    distraction_counts: list[float] = []
    distraction_durations_s: list[float] = []
    pause_durations_s: list[float] = []
    distraction_intensities: list[float] = []

    puzzle_comp: list[float] = []
    puzzle_err: list[float] = []
    puzzle_tpp: list[float] = []
    puzzle_aids: list[float] = []
    puzzle_done: list[float] = []
    puzzle_good_time: list[float] = []
    puzzle_bad_time: list[float] = []
    puzzle_rotation: list[float] = []

    mem_acc: list[float] = []
    mem_pairs_ratio: list[float] = []
    mem_inc_pair: list[float] = []
    mem_tpp: list[float] = []
    mem_aids: list[float] = []
    mem_good_time: list[float] = []
    mem_bad_time: list[float] = []
    mem_preview: list[float] = []

    pig_exact: list[float] = []
    pig_abs_err: list[float] = []
    pig_rt_s: list[float] = []
    pig_no_resp: list[float] = []
    pig_actual_count: list[float] = []
    pig_display_s: list[float] = []
    pig_retention_s: list[float] = []
    pig_movement: list[float] = []
    pig_good_rt_s: list[float] = []
    pig_bad_rt_s: list[float] = []

    scenes_present: set[str] = set()

    for r in rounds:
        scene = str(r.get("scenarioId") or "").lower().strip()
        status = str(r.get("status") or "").lower().strip()
        diff = _safe_float(r.get("difficultyLevel"))
        diff = diff if diff is not None else 0.0
        diff_factor = 1.0 + 0.15 * max(0.0, diff)

        difficulties.append(diff)
        if status == "completed":
            completed_count += 1
        elif status in ("abandoned", "interrupted"):
            abandoned_count += 1

        distr_on = r.get("distractionsEnabled")
        if isinstance(distr_on, bool):
            distractions_flags.append(1.0 if distr_on else 0.0)
        distraction_count = _safe_float(r.get("distractionCount"))
        if distraction_count is not None:
            distraction_counts.append(distraction_count)
        distraction_duration = _safe_float(r.get("distractionDurationMs"))
        if distraction_duration is not None:
            distraction_durations_s.append(distraction_duration / 1000.0)
        paused_duration = _safe_float(r.get("pausedDurationMs"))
        if paused_duration is not None:
            pause_durations_s.append(paused_duration / 1000.0)

        intensity = r.get("distractionIntensity")
        intensity_level = (
            _safe_float(intensity)
            if not isinstance(intensity, str)
            else {"none": 0.0, "low": 1.0, "medium": 2.0, "high": 3.0}.get(
                intensity.lower().strip()
            )
        )
        if intensity_level is not None:
            distraction_intensities.append(intensity_level)

        if scene == "puzzle":
            scenes_present.add("puzzle")
            total_pieces = _safe_float(r.get("totalPieces")) or 0.0
            correct = _safe_float(r.get("correctPlacements"))
            incorrect = _safe_float(r.get("incorrectPlacements"))
            if incorrect is None:
                incorrect = _safe_float(r.get("incorrectMoves"))
            aids = _safe_float(r.get("aidsUsed")) or 0.0
            active_ms = _safe_float(r.get("activeTimeMs"))

            if total_pieces > 0:
                if correct is not None:
                    puzzle_comp.append(min(1.0, max(0.0, correct / total_pieces)))
                    puzzle_err.append((incorrect or 0.0) / total_pieces)
                    puzzle_aids.append(aids / total_pieces)
                if active_ms is not None:
                    puzzle_tpp.append((active_ms / 1000.0 / total_pieces) / diff_factor)
                    if correct is not None:
                        attempts = max(0.0, correct) + max(0.0, incorrect or 0.0)
                        if attempts > 0:
                            good_share = max(0.0, correct) / attempts
                            bad_share = max(0.0, incorrect or 0.0) / attempts
                            puzzle_good_time.append(
                                (active_ms / 1000.0 * good_share / total_pieces) / diff_factor
                            )
                            puzzle_bad_time.append(
                                (active_ms / 1000.0 * bad_share / total_pieces) / diff_factor
                            )
            rotation_enabled = r.get("rotationEnabled")
            if isinstance(rotation_enabled, bool):
                puzzle_rotation.append(1.0 if rotation_enabled else 0.0)
            puzzle_done.append(1.0 if status == "completed" else 0.0)

        elif scene == "memory":
            scenes_present.add("memory")
            total_pairs = _safe_float(r.get("totalPairs")) or 0.0
            pairs_found = _safe_float(r.get("pairsFound"))
            correct_att = _safe_float(r.get("correctPairAttempts"))
            incorrect_att = _safe_float(r.get("incorrectPairAttempts"))
            aids = _safe_float(r.get("aidsUsed")) or 0.0
            active_ms = _safe_float(r.get("activeTimeMs"))

            if correct_att is not None and incorrect_att is not None and (correct_att + incorrect_att) > 0:
                mem_acc.append(correct_att / (correct_att + incorrect_att))
            if total_pairs > 0:
                if pairs_found is not None:
                    mem_pairs_ratio.append(min(1.0, max(0.0, pairs_found / total_pairs)))
                if incorrect_att is not None:
                    mem_inc_pair.append(incorrect_att / total_pairs)
                mem_aids.append(aids / total_pairs)
                if active_ms is not None:
                    mem_tpp.append((active_ms / 1000.0 / total_pairs) / diff_factor)
                    if correct_att is not None and incorrect_att is not None:
                        attempts = max(0.0, correct_att) + max(0.0, incorrect_att)
                        if attempts > 0:
                            good_share = max(0.0, correct_att) / attempts
                            bad_share = max(0.0, incorrect_att) / attempts
                            mem_good_time.append(
                                (active_ms / 1000.0 * good_share / total_pairs) / diff_factor
                            )
                            mem_bad_time.append(
                                (active_ms / 1000.0 * bad_share / total_pairs) / diff_factor
                            )
                preview_ms = _safe_float(r.get("previewDurationMs"))
                if preview_ms is not None:
                    mem_preview.append(preview_ms / 1000.0 / total_pairs)

        elif scene == "pigeons":
            scenes_present.add("pigeons")
            actual = _safe_float(r.get("actualPigeonCount"))
            user = _safe_float(r.get("userPigeonCount"))
            if actual is not None:
                pig_actual_count.append(actual)
            display_ms = _safe_float(r.get("displayDurationMs"))
            if display_ms is not None:
                pig_display_s.append(display_ms / 1000.0)
            retention_ms = _safe_float(r.get("retentionDelayMs"))
            if retention_ms is not None:
                pig_retention_s.append(retention_ms / 1000.0)
            movement = r.get("movementLevel")
            if isinstance(movement, str):
                movement_level = {"static": 0.0, "low": 1.0, "medium": 2.0, "high": 3.0}.get(
                    movement.lower().strip()
                )
                if movement_level is not None:
                    pig_movement.append(movement_level)
            rt_ms = _safe_float(r.get("responseTimeMs"))
            if rt_ms is None:
                t_en = _parse_iso_ms(r.get("answerEnabledAt"))
                t_sub = _parse_iso_ms(r.get("answerSubmittedAt"))
                if t_en is not None and t_sub is not None and t_sub >= t_en:
                    rt_ms = t_sub - t_en

            if user is None:
                pig_no_resp.append(1.0)
            else:
                pig_no_resp.append(0.0)
                if actual is not None:
                    is_exact = round(user) == round(actual)
                    pig_exact.append(1.0 if is_exact else 0.0)
                    pig_abs_err.append(abs(user - actual))
                if rt_ms is not None:
                    response_time_s = (rt_ms / 1000.0) / diff_factor
                    pig_rt_s.append(response_time_s)
                    if actual is not None and is_exact:
                        pig_good_rt_s.append(response_time_s)
                    elif actual is not None:
                        pig_bad_rt_s.append(response_time_s)

    n_rounds = len(rounds)
    features = {
        "completion_rate": completed_count / n_rounds,
        "abandonment_rate": abandoned_count / n_rounds,
        "mean_difficulty": _mean(difficulties),
        "distraction_ratio": _mean(distractions_flags) if distractions_flags else 0.0,
        "distraction_count_per_round": _mean(distraction_counts),
        "distraction_duration_s_per_round": _mean(distraction_durations_s),
        "pause_time_s_per_round": _mean(pause_durations_s),
        "mean_distraction_intensity": _mean(distraction_intensities),
        "puzzle_completion_ratio": _mean(puzzle_comp),
        "puzzle_error_rate": _mean(puzzle_err),
        "puzzle_time_per_piece_s": _mean(puzzle_tpp),
        "puzzle_aids_per_piece": _mean(puzzle_aids),
        "puzzle_completed_flag": 1.0 if any(x > 0.5 for x in puzzle_done) else (0.0 if puzzle_done else float("nan")),
        "puzzle_good_time_s_per_piece": _mean(puzzle_good_time),
        "puzzle_bad_time_s_per_piece": _mean(puzzle_bad_time),
        "puzzle_rotation_enabled_rate": _mean(puzzle_rotation),
        "memory_accuracy": _mean(mem_acc),
        "memory_pairs_ratio": _mean(mem_pairs_ratio),
        "memory_incorrect_per_pair": _mean(mem_inc_pair),
        "memory_time_per_pair_s": _mean(mem_tpp),
        "memory_aids_per_pair": _mean(mem_aids),
        "memory_good_time_s_per_pair": _mean(mem_good_time),
        "memory_bad_time_s_per_pair": _mean(mem_bad_time),
        "memory_preview_s_per_pair": _mean(mem_preview),
        "pigeons_exact_accuracy": _mean(pig_exact),
        "pigeons_mean_abs_error": _mean(pig_abs_err),
        "pigeons_response_time_s": _mean(pig_rt_s),
        "pigeons_no_response_rate": _mean(pig_no_resp),
        "pigeons_mean_actual_count": _mean(pig_actual_count),
        "pigeons_display_time_s": _mean(pig_display_s),
        "pigeons_retention_delay_s": _mean(pig_retention_s),
        "pigeons_movement_level": _mean(pig_movement),
        "pigeons_good_response_time_s": _mean(pig_good_rt_s),
        "pigeons_bad_response_time_s": _mean(pig_bad_rt_s),
    }

    return {
        "features": features,
        "vector": [features[name] for name in FEATURE_NAMES],
        "meta": {
            "total_rounds": n_rounds,
            "completed_rounds": completed_count,
            "scenes_present": sorted(scenes_present),
            "scene_coverage": len(scenes_present) / 3.0,
        },
    }
