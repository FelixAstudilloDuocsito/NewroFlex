"""Generador de sesiones sintéticas de adultos mayores para entrenamiento y pruebas.

Perfiles clínicos simulados (con variabilidad realista y solapamiento entre clases):
- 0: Rendimiento Esperado (sin indicios de deterioro cognitivo)
- 1: Deterioro Cognitivo Leve (riesgo leve / seguimiento sugerido)
- 2: Posible Deterioro Significativo (riesgo moderado-alto / evaluación recomendada)
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

CLASS_NAMES: dict[int, str] = {
    0: "Rendimiento Esperado",
    1: "Deterioro Cognitivo Leve",
    2: "Posible Deterioro Significativo",
}


def _clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def generate_synthetic_session(
    label: int,
    rng: random.Random,
    session_idx: int = 0,
    include_missing_scene: bool = False,
) -> dict[str, Any]:
    """Genera una sesión sintética completa en formato `scenes-v1`."""
    participant_id = f"syn-p-{session_idx:04d}"
    session_id = f"syn-s-{session_idx:04d}"
    base_time = datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc) + timedelta(hours=session_idx)

    # Parámetros latentes por perfil con solapamiento realista
    if label == 0:
        speed_factor = rng.gauss(1.0, 0.18)
        error_propensity = _clamp(rng.gauss(0.12, 0.08), 0.0, 0.45)
        abandon_prob = 0.03
        aids_propensity = _clamp(rng.gauss(0.05, 0.06), 0.0, 0.3)
        pigeon_err_sigma = 0.45
    elif label == 1:
        speed_factor = rng.gauss(1.55, 0.28)
        error_propensity = _clamp(rng.gauss(0.38, 0.14), 0.08, 0.85)
        abandon_prob = 0.14
        aids_propensity = _clamp(rng.gauss(0.22, 0.10), 0.0, 0.6)
        pigeon_err_sigma = 1.15
    else:
        speed_factor = rng.gauss(2.35, 0.42)
        error_propensity = _clamp(rng.gauss(0.72, 0.20), 0.25, 1.4)
        abandon_prob = 0.34
        aids_propensity = _clamp(rng.gauss(0.48, 0.15), 0.1, 0.9)
        pigeon_err_sigma = 2.15

    speed_factor = max(0.55, speed_factor)
    scenes = ["puzzle", "memory", "pigeons"]
    if include_missing_scene and rng.random() < 0.25:
        scenes.pop(rng.randrange(len(scenes)))

    rounds: list[dict[str, Any]] = []
    cursor_time = base_time

    for scene in scenes:
        n_rounds = rng.choice([1, 2, 2])
        for r_idx in range(n_rounds):
            diff = rng.choice([0, 1, 2])
            diff_mult = 1.0 + 0.18 * diff
            distr_on = rng.random() < 0.4
            distr_type = rng.choice(["visual", "audio", "mixed"]) if distr_on else "none"
            distr_int = rng.choice(["low", "medium", "high"]) if distr_on else "none"
            distr_count = rng.randint(1, 4) if distr_on else 0
            distr_dur_ms = distr_count * rng.randint(1500, 3500) if distr_on else 0
            # Los adultos con deterioro son más sensibles a distractores
            distr_penalty = 1.0 + (0.08 + 0.12 * label) if distr_on else 1.0

            abandoned = rng.random() < abandon_prob
            status = rng.choice(["abandoned", "interrupted"]) if abandoned else "completed"
            started_at = cursor_time
            paused_ms = rng.choice([0, 0, 2500, 5000])

            if scene == "puzzle":
                total_pieces = 6 + diff * 4
                if status == "completed":
                    correct = total_pieces
                else:
                    correct = rng.randint(1, max(1, total_pieces - 1))
                incorrect = max(0, int(round(rng.gauss(total_pieces * error_propensity, 1.2))))
                aids = max(0, int(round(total_pieces * aids_propensity * rng.uniform(0.3, 1.4))))
                active_ms = int(max(4000, correct * 3400 * speed_factor * diff_mult * distr_penalty + rng.gauss(0, 2500)))
                ended_at = started_at + timedelta(milliseconds=active_ms + paused_ms + 3000)

                rounds.append({
                    "participantId": participant_id,
                    "sessionId": session_id,
                    "roundId": f"r-puzzle-{session_idx}-{r_idx}",
                    "scenarioId": "puzzle",
                    "difficultyLevel": diff,
                    "startedAt": _iso(started_at),
                    "endedAt": _iso(ended_at),
                    "status": status,
                    "pausedDurationMs": paused_ms,
                    "scenarioVersion": "1.0.0",
                    "assessmentMode": "comparison",
                    "distractionsEnabled": distr_on,
                    "distractionType": distr_type,
                    "distractionCount": distr_count,
                    "distractionIntensity": distr_int,
                    "distractionDurationMs": distr_dur_ms,
                    "comparisonGroupId": f"puzzle-d{diff}-v1",
                    "totalPieces": total_pieces,
                    "correctPlacements": correct,
                    "incorrectPlacements": incorrect,
                    "aidsUsed": aids,
                    "activeTimeMs": active_ms,
                    "puzzleId": f"puzzle-{diff}",
                    "rotationEnabled": diff >= 1,
                })
                cursor_time = ended_at + timedelta(seconds=10)

            elif scene == "memory":
                total_pairs = 4 + diff * 2
                total_cards = total_pairs * 2
                if status == "completed":
                    pairs_found = total_pairs
                else:
                    pairs_found = rng.randint(0, max(1, total_pairs - 1))
                correct_att = pairs_found
                incorrect_att = max(0, int(round(rng.gauss(total_pairs * error_propensity * 1.15, 1.1))))
                aids = max(0, int(round(total_pairs * aids_propensity * rng.uniform(0.2, 1.4))))
                active_ms = int(max(3500, max(1, pairs_found) * 4200 * speed_factor * diff_mult * distr_penalty + rng.gauss(0, 2200)))
                preview_ms = 3000
                ended_at = started_at + timedelta(milliseconds=active_ms + paused_ms + preview_ms + 1500)

                rounds.append({
                    "participantId": participant_id,
                    "sessionId": session_id,
                    "roundId": f"r-memory-{session_idx}-{r_idx}",
                    "scenarioId": "memory",
                    "difficultyLevel": diff,
                    "startedAt": _iso(started_at),
                    "endedAt": _iso(ended_at),
                    "status": status,
                    "pausedDurationMs": paused_ms,
                    "scenarioVersion": "1.0.0",
                    "assessmentMode": "comparison",
                    "distractionsEnabled": distr_on,
                    "distractionType": distr_type,
                    "distractionCount": distr_count,
                    "distractionIntensity": distr_int,
                    "distractionDurationMs": distr_dur_ms,
                    "comparisonGroupId": f"memory-d{diff}-v1",
                    "totalCards": total_cards,
                    "totalPairs": total_pairs,
                    "correctPairAttempts": correct_att,
                    "incorrectPairAttempts": incorrect_att,
                    "pairsFound": pairs_found,
                    "activeTimeMs": active_ms,
                    "aidsUsed": aids,
                    "previewDurationMs": preview_ms,
                    "deckId": f"deck-{diff}",
                })
                cursor_time = ended_at + timedelta(seconds=10)

            else:  # pigeons
                actual = rng.randint(5 + diff * 2, 10 + diff * 3)
                display_ms = 3000
                retention_ms = 2000 + diff * 500
                hidden_at = started_at + timedelta(milliseconds=display_ms)
                enabled_at = hidden_at + timedelta(milliseconds=retention_ms)

                if status != "completed" and rng.random() < 0.75:
                    user_count = None
                    rt_ms = None
                    submitted_at = None
                    ended_at = enabled_at + timedelta(milliseconds=2500 + paused_ms)
                else:
                    status = "completed"
                    err = int(round(rng.gauss(0, pigeon_err_sigma)))
                    user_count = max(0, actual + err)
                    rt_ms = int(max(700, 1400 * speed_factor * diff_mult * distr_penalty + rng.gauss(0, 450)))
                    submitted_at = enabled_at + timedelta(milliseconds=rt_ms)
                    ended_at = submitted_at + timedelta(milliseconds=paused_ms + 500)

                rounds.append({
                    "participantId": participant_id,
                    "sessionId": session_id,
                    "roundId": f"r-pigeons-{session_idx}-{r_idx}",
                    "scenarioId": "pigeons",
                    "difficultyLevel": diff,
                    "startedAt": _iso(started_at),
                    "endedAt": _iso(ended_at),
                    "status": status,
                    "pausedDurationMs": paused_ms,
                    "scenarioVersion": "1.0.0",
                    "assessmentMode": "comparison",
                    "distractionsEnabled": distr_on,
                    "distractionType": distr_type,
                    "distractionCount": distr_count,
                    "distractionIntensity": distr_int,
                    "distractionDurationMs": distr_dur_ms,
                    "comparisonGroupId": f"pigeons-d{diff}-v1",
                    "actualPigeonCount": actual,
                    "userPigeonCount": user_count,
                    "displayDurationMs": display_ms,
                    "responseTimeMs": rt_ms,
                    "pigeonsHiddenAt": _iso(hidden_at),
                    "answerEnabledAt": _iso(enabled_at),
                    "answerSubmittedAt": _iso(submitted_at) if submitted_at else None,
                    "movementLevel": ["static", "low", "medium", "high"][min(3, diff)],
                    "retentionDelayMs": retention_ms,
                })
                cursor_time = ended_at + timedelta(seconds=10)

    return {
        "contractVersion": "scenes-v1",
        "syntheticLabel": label,
        "syntheticProfile": CLASS_NAMES[label],
        "rounds": rounds,
    }
