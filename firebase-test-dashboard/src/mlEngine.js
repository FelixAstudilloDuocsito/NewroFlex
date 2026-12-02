import frozenModel from "./frozenModel.json";

function safeNumber(value) {
  if (typeof value !== "number" || Number.isNaN(value) || !Number.isFinite(value)) {
    return null;
  }
  return value;
}

function mean(values) {
  if (!values.length) return null;
  return values.reduce((acc, v) => acc + v, 0) / values.length;
}

function parseIsoMs(ts) {
  if (typeof ts !== "string" || !ts.trim()) return null;
  const ms = Date.parse(ts);
  return Number.isNaN(ms) ? null : ms;
}

function unwrapRound(roundDoc, fallbackScene = "", fallbackDifficulty = 0) {
  let metrics = roundDoc?.metrics;
  if (!metrics && roundDoc?.metrics_json) {
    try {
      metrics = JSON.parse(roundDoc.metrics_json);
    } catch {
      metrics = {};
    }
  }

  if (metrics && typeof metrics === "object" && metrics.request?.rounds?.[0]) {
    metrics = metrics.request.rounds[0];
  }

  const flat = metrics && typeof metrics === "object"
    ? { ...metrics }
    : { ...roundDoc };

  if (!flat.status && roundDoc?.status) flat.status = roundDoc.status;
  if (!flat.scenarioId) {
    flat.scenarioId = flat.scenario_id || roundDoc?.scenario_id || fallbackScene;
  }
  if (flat.difficultyLevel === undefined || flat.difficultyLevel === null) {
    flat.difficultyLevel = flat.difficulty ?? roundDoc?.difficulty ?? fallbackDifficulty;
  }
  return flat;
}

export function collectNormalizedRounds(scenes = [], legacyRounds = []) {
  const rounds = [];
  for (const scene of scenes) {
    const sceneId = scene.scenario_id || scene.id || "";
    for (const diff of scene.difficulties || []) {
      const diffLevel = Number(diff.difficulty ?? diff.id ?? 0) || 0;
      for (const r of diff.rounds || []) {
        rounds.push(unwrapRound(r, sceneId, diffLevel));
      }
    }
  }
  for (const r of legacyRounds) {
    rounds.push(unwrapRound(r, r.scenario_id || "", 0));
  }
  return rounds;
}

export function extractFeaturesFromSession(scenes = [], legacyRounds = []) {
  const rounds = collectNormalizedRounds(scenes, legacyRounds);
  if (rounds.length === 0) return null;

  let completedCount = 0;
  let abandonedCount = 0;
  const difficulties = [];
  const distractionsFlags = [];

  const puzzleComp = [];
  const puzzleErr = [];
  const puzzleTpp = [];
  const puzzleAids = [];
  const puzzleDone = [];

  const memAcc = [];
  const memPairsRatio = [];
  const memIncPair = [];
  const memTpp = [];
  const memAids = [];

  const pigExact = [];
  const pigAbsErr = [];
  const pigRtS = [];
  const pigNoResp = [];

  const scenesPresent = new Set();

  for (const r of rounds) {
    const scene = String(r.scenarioId || "").toLowerCase().trim();
    const status = String(r.status || "").toLowerCase().trim();
    const diff = safeNumber(Number(r.difficultyLevel)) ?? 0;
    const diffFactor = 1.0 + 0.15 * Math.max(0, diff);

    difficulties.push(diff);
    if (status === "completed") completedCount += 1;
    else if (status === "abandoned" || status === "interrupted") abandonedCount += 1;

    if (typeof r.distractionsEnabled === "boolean") {
      distractionsFlags.push(r.distractionsEnabled ? 1 : 0);
    }

    if (scene === "puzzle") {
      scenesPresent.add("puzzle");
      const totalPieces = safeNumber(Number(r.totalPieces)) ?? 0;
      const correct = safeNumber(r.correctPlacements);
      const incorrect = safeNumber(r.incorrectPlacements) ?? safeNumber(r.incorrectMoves);
      const aids = safeNumber(r.aidsUsed) ?? 0;
      const activeMs = safeNumber(r.activeTimeMs);

      if (totalPieces > 0 && correct !== null) {
        puzzleComp.push(Math.min(1, Math.max(0, correct / totalPieces)));
        puzzleErr.push((incorrect ?? 0) / totalPieces);
        puzzleAids.push(aids / totalPieces);
      }
      if (activeMs !== null) {
        const denom = Math.max(1, correct !== null && correct > 0 ? correct : 1);
        puzzleTpp.push(((activeMs / 1000) / denom) / diffFactor);
      }
      puzzleDone.push(status === "completed" ? 1 : 0);
    } else if (scene === "memory") {
      scenesPresent.add("memory");
      const totalPairs = safeNumber(Number(r.totalPairs)) ?? 0;
      const pairsFound = safeNumber(r.pairsFound);
      const correctAtt = safeNumber(r.correctPairAttempts);
      const incorrectAtt = safeNumber(r.incorrectPairAttempts);
      const aids = safeNumber(r.aidsUsed) ?? 0;
      const activeMs = safeNumber(r.activeTimeMs);

      if (correctAtt !== null && incorrectAtt !== null && correctAtt + incorrectAtt > 0) {
        memAcc.push(correctAtt / (correctAtt + incorrectAtt));
      }
      if (totalPairs > 0) {
        if (pairsFound !== null) {
          memPairsRatio.push(Math.min(1, Math.max(0, pairsFound / totalPairs)));
        }
        if (incorrectAtt !== null) {
          memIncPair.push(incorrectAtt / totalPairs);
        }
        memAids.push(aids / totalPairs);
      }
      if (activeMs !== null) {
        const denom = Math.max(1, pairsFound !== null && pairsFound > 0 ? pairsFound : 1);
        memTpp.push(((activeMs / 1000) / denom) / diffFactor);
      }
    } else if (scene === "pigeons") {
      scenesPresent.add("pigeons");
      const actual = safeNumber(r.actualPigeonCount);
      const user = safeNumber(r.userPigeonCount);
      let rtMs = safeNumber(r.responseTimeMs);
      if (rtMs === null) {
        const tEn = parseIsoMs(r.answerEnabledAt);
        const tSub = parseIsoMs(r.answerSubmittedAt);
        if (tEn !== null && tSub !== null && tSub >= tEn) {
          rtMs = tSub - tEn;
        }
      }

      if (user === null) {
        pigNoResp.push(1);
      } else {
        pigNoResp.push(0);
        if (actual !== null) {
          pigExact.push(Math.round(user) === Math.round(actual) ? 1 : 0);
          pigAbsErr.push(Math.abs(user - actual));
        }
        if (rtMs !== null) {
          pigRtS.push((rtMs / 1000) / diffFactor);
        }
      }
    }
  }

  const features = {
    completion_rate: completedCount / rounds.length,
    abandonment_rate: abandonedCount / rounds.length,
    mean_difficulty: mean(difficulties),
    distraction_ratio: distractionsFlags.length ? mean(distractionsFlags) : 0,
    puzzle_completion_ratio: mean(puzzleComp),
    puzzle_error_rate: mean(puzzleErr),
    puzzle_time_per_piece_s: mean(puzzleTpp),
    puzzle_aids_per_piece: mean(puzzleAids),
    puzzle_completed_flag: puzzleDone.length ? (puzzleDone.some((x) => x > 0.5) ? 1 : 0) : null,
    memory_accuracy: mean(memAcc),
    memory_pairs_ratio: mean(memPairsRatio),
    memory_incorrect_per_pair: mean(memIncPair),
    memory_time_per_pair_s: mean(memTpp),
    memory_aids_per_pair: mean(memAids),
    pigeons_exact_accuracy: mean(pigExact),
    pigeons_mean_abs_error: mean(pigAbsErr),
    pigeons_response_time_s: mean(pigRtS),
    pigeons_no_response_rate: mean(pigNoResp),
  };

  return {
    features,
    rounds,
    meta: {
      total_rounds: rounds.length,
      completed_rounds: completedCount,
      scenes_present: Array.from(scenesPresent).sort(),
      scene_coverage: scenesPresent.size / 3,
    },
  };
}

function softmax(logits) {
  const maxLogit = Math.max(...logits);
  const exps = logits.map((v) => Math.exp(v - maxLogit));
  const sum = exps.reduce((a, b) => a + b, 0);
  return exps.map((e) => e / sum);
}

export function predictCognitivePerformance(scenes = [], legacyRounds = []) {
  const extracted = extractFeaturesFromSession(scenes, legacyRounds);
  if (!extracted) return null;

  const {
    featureNames,
    featureLabelsEs,
    imputerMedians,
    scalerMeans,
    scalerScales,
    coefficients,
    intercepts,
    classes,
    modelVersion,
  } = frozenModel;

  const scaled = featureNames.map((name, idx) => {
    const raw = extracted.features[name];
    const val = raw === null || raw === undefined ? imputerMedians[idx] : raw;
    const scale = scalerScales[idx] || 1;
    return (val - scalerMeans[idx]) / scale;
  });

  const logits = intercepts.map((bias, cIdx) =>
    coefficients[cIdx].reduce((sum, w, fIdx) => sum + w * scaled[fIdx], bias),
  );
  const probs = softmax(logits);
  const predClass = probs.indexOf(Math.max(...probs));

  const factors = featureNames.map((name, idx) => {
    const raw = extracted.features[name];
    const isMissing = raw === null || raw === undefined;
    const riskWeight = coefficients[2][idx] - coefficients[0][idx];
    const contrib = scaled[idx] * riskWeight;
    return {
      feature: name,
      label: featureLabelsEs[name] || name,
      value: isMissing ? null : Number(raw.toFixed(4)),
      imputed: isMissing,
      riskContribution: Number(contrib.toFixed(4)),
      direction: contrib > 0.05 ? "riesgo" : contrib < -0.05 ? "protector" : "neutral",
    };
  });

  factors.sort((a, b) => Math.abs(b.riskContribution) - Math.abs(a.riskContribution));

  const [p0, p1, p2] = probs;
  const score = Number(((p0 * 100) + (p1 * 50)).toFixed(1));
  const classInfo = classes[predClass] || classes[0];

  const roundedFeatures = {};
  for (const name of featureNames) {
    const v = extracted.features[name];
    roundedFeatures[name] = v === null || v === undefined ? null : Number(v.toFixed(4));
  }

  return {
    modelVersion,
    riskClass: predClass,
    riskKey: classInfo.key,
    riskLabel: classInfo.label,
    estimatedScore0to100: score,
    probabilities: {
      expected: Number(p0.toFixed(4)),
      mild: Number(p1.toFixed(4)),
      significant: Number(p2.toFixed(4)),
    },
    dataCompleteness: extracted.meta,
    features: roundedFeatures,
    topFactors: factors.slice(0, 6),
    normalizedRounds: extracted.rounds,
    disclaimer:
      "Estimación automatizada generada por un modelo ML congelado entrenado con datos sintéticos. Es una herramienta de apoyo y seguimiento; no constituye un diagnóstico médico.",
  };
}
