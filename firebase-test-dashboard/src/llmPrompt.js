const LLM_SYSTEM_PROMPT =
  "Eres un asistente de apoyo clínico para NeuroFlex. Recibirás las métricas agregadas de una sesión VR de rehabilitación cognitiva (Biblioteca/Puzzle, Memoria de tarjetas y Conteo de palomas) junto con la estimación de un modelo de Machine Learning congelado.\n" +
  "Tu tarea es redactar en español un resumen claro, objetivo y útil para el profesional o cuidador:\n" +
  "1. Explica el resultado del modelo ML (puntaje 0-100, nivel estimado y probabilidades) sin afirmar un diagnóstico médico definitivo.\n" +
  "2. Destaca los 3 o 4 factores de las métricas que más influyeron en la estimación.\n" +
  "3. Señala qué escenas se completaron y si faltaron datos de alguna escena.\n" +
  "4. Sugiere puntos de observación para la siguiente sesión.";

export function buildLlmContext(sessionCode, mlResult) {
  if (!mlResult) return null;
  const context = {
    sesion: sessionCode,
    estimacion_ml: {
      modelo: mlResult.modelVersion,
      puntaje_rendimiento_0_100: mlResult.estimatedScore0to100,
      categoria_estimada: mlResult.riskLabel,
      probabilidades: mlResult.probabilities,
    },
    completitud_sesion: mlResult.dataCompleteness,
    factores_mas_influyentes: mlResult.topFactors.map((f) => ({
      metrica: f.label,
      valor: f.value,
      imputado_por_ausencia: f.imputed,
      impacto: f.direction,
    })),
    metricas_agregadas: mlResult.features,
  };

  return {
    system: LLM_SYSTEM_PROMPT,
    user: JSON.stringify(context, null, 2),
    context,
  };
}

export function deterministicLlmSummary(sessionCode, mlResult) {
  if (!mlResult) return "";
  const comp = mlResult.dataCompleteness;
  const probs = mlResult.probabilities;
  const observedFactors = mlResult.topFactors.filter((f) => !f.imputed).slice(0, 3);
  const factorsText = observedFactors.length
    ? observedFactors
        .map((f) => `${f.label}: ${f.value} (impacto ${f.direction})`)
        .join("; ")
    : "sin métricas observadas suficientes";

  const missingScenes = ["puzzle", "memory", "pigeons"].filter(
    (s) => !comp.scenes_present.includes(s),
  );
  const sceneLabels = { puzzle: "Biblioteca", memory: "Memoria", pigeons: "Palomas" };
  const missingNote = missingScenes.length
    ? ` Faltaron rondas de: ${missingScenes.map((s) => sceneLabels[s]).join(", ")}.`
    : " Se registraron rondas en las 3 escenas.";

  return (
    `Sesión ${sessionCode}: se evaluaron ${comp.total_rounds} rondas ` +
    `(${comp.completed_rounds} completadas).${missingNote} ` +
    `El modelo ML congelado estima un rendimiento de ${mlResult.estimatedScore0to100}/100 ` +
    `("${mlResult.riskLabel}"; probabilidades: esperado ${(probs.expected * 100).toFixed(1)}%, ` +
    `leve ${(probs.mild * 100).toFixed(1)}%, significativo ${(probs.significant * 100).toFixed(1)}%). ` +
    `Factores principales: ${factorsText}.`
  );
}

export async function requestLlmSummary(
  sessionCode,
  mlResult,
  endpoint = "http://localhost:11434/api/chat",
  model = "qwen3:8b",
) {
  const prompt = buildLlmContext(sessionCode, mlResult);
  if (!prompt) throw new Error("No hay análisis ML disponible.");

  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model,
      stream: false,
      messages: [
        { role: "system", content: prompt.system },
        { role: "user", content: prompt.user },
      ],
    }),
  });

  if (!response.ok) {
    throw new Error(`El servidor LLM respondió con estado ${response.status}.`);
  }

  const data = await response.json();
  const content = data?.message?.content || data?.choices?.[0]?.message?.content || "";
  if (!content.trim()) {
    throw new Error("El servidor LLM devolvió una respuesta vacía.");
  }
  return { source: "llm", model, summary: content.trim() };
}
