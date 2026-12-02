"""Puente entre el análisis del modelo ML congelado y el LLM de resúmenes."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

LLM_SYSTEM_PROMPT = (
    "Eres un asistente de apoyo clínico para NeuroFlex. Recibirás las métricas agregadas "
    "de una sesión VR de rehabilitación cognitiva (Biblioteca/Puzzle, Memoria de tarjetas y "
    "Conteo de palomas) junto con la estimación de un modelo de Machine Learning congelado.\n"
    "Tu tarea es redactar en español un resumen claro, objetivo y útil para el profesional o cuidador:\n"
    "1. Explica el resultado del modelo ML (puntaje 0-100, nivel estimado y probabilidades) sin "
    "afirmar un diagnóstico médico definitivo.\n"
    "2. Destaca los 3 o 4 factores de las métricas que más influyeron en la estimación.\n"
    "3. Señala qué escenas se completaron y si faltaron datos de alguna escena.\n"
    "4. Sugiere puntos de observación para la siguiente sesión."
)


def build_llm_prompt(ml_result: dict[str, Any]) -> dict[str, Any]:
    """Construye el contexto estructurado (system + user) para enviar al LLM."""
    context = {
        "estimacion_ml": {
            "puntaje_rendimiento_0_100": ml_result["estimatedScore0to100"],
            "categoria_estimada": ml_result["riskLabel"],
            "probabilidades": ml_result["probabilities"],
        },
        "completitud_sesion": ml_result["dataCompleteness"],
        "factores_mas_influyentes": [
            {
                "metrica": f["label"],
                "valor": f["value"],
                "imputado_por_ausencia": f["imputed"],
                "impacto": f["direction"],
            }
            for f in ml_result["topFactors"]
        ],
        "metricas_agregadas": ml_result["features"],
    }
    return {
        "system": LLM_SYSTEM_PROMPT,
        "user": json.dumps(context, ensure_ascii=False, indent=2),
        "context": context,
    }


def deterministic_llm_fallback(ml_result: dict[str, Any]) -> str:
    """Genera un resumen estructurado si el servidor LLM no está disponible."""
    comp = ml_result["dataCompleteness"]
    probs = ml_result["probabilities"]
    top = [f for f in ml_result["topFactors"] if not f["imputed"]][:3]
    factors_text = "; ".join(
        f"{f['label']} ({f['value']}, impacto {f['direction']})" for f in top
    ) or "sin factores observados suficientes"

    return (
        f"Resumen integrado (ML + Métricas): La sesión evaluó {comp['total_rounds']} rondas "
        f"({comp['completed_rounds']} completadas) en {len(comp['scenes_present'])}/3 escenas. "
        f"El modelo ML congelado estima un índice de rendimiento de {ml_result['estimatedScore0to100']}/100 "
        f"con clasificación '{ml_result['riskLabel']}' "
        f"(probabilidades: esperado {probs['expected']*100:.1f}%, leve {probs['mild']*100:.1f}%, "
        f"significativo {probs['significant']*100:.1f}%). "
        f"Principales métricas influyentes: {factors_text}. "
        f"Nota: {ml_result['disclaimer']}"
    )


def analyze_with_llm(
    ml_result: dict[str, Any],
    endpoint: str = "http://localhost:11434/api/chat",
    model: str = "qwen3:8b",
    timeout_s: int = 20,
) -> dict[str, Any]:
    """Envía el resultado ML al LLM (Ollama) con respaldo determinista si no hay conexión."""
    prompt = build_llm_prompt(ml_result)
    body = json.dumps({
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": prompt["system"]},
            {"role": "user", "content": prompt["user"]},
        ],
    }).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = data.get("message", {}).get("content", "").strip()
            if text:
                return {"source": "llm", "model": model, "summary": text}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {
            "source": "deterministic_fallback",
            "reason": str(exc),
            "summary": deterministic_llm_fallback(ml_result),
        }

    return {
        "source": "deterministic_fallback",
        "reason": "Respuesta vacía del LLM",
        "summary": deterministic_llm_fallback(ml_result),
    }
