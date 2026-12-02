function makeFirestoreTimestamp(isoString) {
  const date = new Date(isoString);
  return {
    toDate: () => date,
  };
}

function buildSyntheticSession({ id, code, startedIso, label, roundsByScene }) {
  const session = {
    id,
    session_code: code,
    anonymous: false,
    isSyntheticTest: true,
    syntheticProfileLabel: label,
    session_started_at: makeFirestoreTimestamp(startedIso),
    updated_at: makeFirestoreTimestamp(startedIso),
  };

  const scenes = Object.entries(roundsByScene).map(([scenarioId, diffs]) => ({
    id: scenarioId,
    scenario_id: scenarioId,
    difficulties: Object.entries(diffs).map(([diffId, rounds]) => ({
      id: diffId,
      difficulty: Number(diffId),
      rounds: rounds.map((round, idx) => ({
        id: round.roundId || `${scenarioId}-${diffId}-${idx}`,
        status: round.status,
        ended_at: makeFirestoreTimestamp(round.endedAt),
        metrics: round,
      })),
    })),
  }));

  return {
    session,
    sessionData: { scenes, legacyRounds: [] },
  };
}

export const SYNTHETIC_TEST_SESSIONS = [
  buildSyntheticSession({
    id: "syn-test-expected",
    code: "PRUEBA-ML-01 (Normal)",
    startedIso: "2026-11-26T10:00:00.000Z",
    label: "Perfil sintético: Rendimiento Esperado",
    roundsByScene: {
      puzzle: {
        1: [
          {
            roundId: "syn-puz-1",
            scenarioId: "puzzle",
            difficultyLevel: 1,
            startedAt: "2026-11-26T10:00:00.000Z",
            endedAt: "2026-11-26T10:00:38.000Z",
            status: "completed",
            pausedDurationMs: 0,
            distractionsEnabled: false,
            totalPieces: 10,
            correctPlacements: 10,
            incorrectPlacements: 1,
            aidsUsed: 0,
            activeTimeMs: 34000,
            rotationEnabled: true,
          },
        ],
      },
      memory: {
        1: [
          {
            roundId: "syn-mem-1",
            scenarioId: "memory",
            difficultyLevel: 1,
            startedAt: "2026-11-26T10:01:00.000Z",
            endedAt: "2026-11-26T10:01:35.000Z",
            status: "completed",
            pausedDurationMs: 0,
            distractionsEnabled: false,
            totalCards: 12,
            totalPairs: 6,
            correctPairAttempts: 6,
            incorrectPairAttempts: 1,
            pairsFound: 6,
            activeTimeMs: 28000,
            aidsUsed: 0,
            previewDurationMs: 3000,
          },
        ],
      },
      pigeons: {
        1: [
          {
            roundId: "syn-pig-1",
            scenarioId: "pigeons",
            difficultyLevel: 1,
            startedAt: "2026-11-26T10:02:00.000Z",
            endedAt: "2026-11-26T10:02:07.000Z",
            status: "completed",
            pausedDurationMs: 0,
            distractionsEnabled: false,
            actualPigeonCount: 9,
            userPigeonCount: 9,
            displayDurationMs: 3000,
            responseTimeMs: 1450,
            retentionDelayMs: 2500,
            movementLevel: "low",
          },
        ],
      },
    },
  }),
  buildSyntheticSession({
    id: "syn-test-mild",
    code: "PRUEBA-ML-02 (Leve)",
    startedIso: "2026-11-26T11:00:00.000Z",
    label: "Perfil sintético: Deterioro Leve",
    roundsByScene: {
      puzzle: {
        1: [
          {
            roundId: "syn-puz-2",
            scenarioId: "puzzle",
            difficultyLevel: 1,
            startedAt: "2026-11-26T11:00:00.000Z",
            endedAt: "2026-11-26T11:01:15.000Z",
            status: "completed",
            pausedDurationMs: 2500,
            distractionsEnabled: true,
            distractionType: "visual",
            distractionCount: 2,
            totalPieces: 10,
            correctPlacements: 10,
            incorrectPlacements: 4,
            aidsUsed: 2,
            activeTimeMs: 65000,
            rotationEnabled: true,
          },
        ],
      },
      memory: {
        1: [
          {
            roundId: "syn-mem-2",
            scenarioId: "memory",
            difficultyLevel: 1,
            startedAt: "2026-11-26T11:01:40.000Z",
            endedAt: "2026-11-26T11:02:40.000Z",
            status: "completed",
            pausedDurationMs: 0,
            distractionsEnabled: true,
            distractionType: "audio",
            distractionCount: 2,
            totalCards: 12,
            totalPairs: 6,
            correctPairAttempts: 6,
            incorrectPairAttempts: 4,
            pairsFound: 6,
            activeTimeMs: 52000,
            aidsUsed: 1,
            previewDurationMs: 3000,
          },
        ],
      },
      pigeons: {
        1: [
          {
            roundId: "syn-pig-2",
            scenarioId: "pigeons",
            difficultyLevel: 1,
            startedAt: "2026-11-26T11:03:00.000Z",
            endedAt: "2026-11-26T11:03:10.000Z",
            status: "completed",
            pausedDurationMs: 0,
            distractionsEnabled: false,
            actualPigeonCount: 10,
            userPigeonCount: 8,
            displayDurationMs: 3000,
            responseTimeMs: 2800,
            retentionDelayMs: 2500,
            movementLevel: "low",
          },
        ],
      },
    },
  }),
  buildSyntheticSession({
    id: "syn-test-significant",
    code: "PRUEBA-ML-03 (Riesgo Alto)",
    startedIso: "2026-11-26T12:00:00.000Z",
    label: "Perfil sintético: Posible Deterioro Significativo",
    roundsByScene: {
      puzzle: {
        1: [
          {
            roundId: "syn-puz-3",
            scenarioId: "puzzle",
            difficultyLevel: 1,
            startedAt: "2026-11-26T12:00:00.000Z",
            endedAt: "2026-11-26T12:02:10.000Z",
            status: "abandoned",
            pausedDurationMs: 5000,
            distractionsEnabled: true,
            distractionType: "mixed",
            distractionCount: 3,
            totalPieces: 10,
            correctPlacements: 5,
            incorrectPlacements: 8,
            aidsUsed: 4,
            activeTimeMs: 92000,
            rotationEnabled: true,
          },
        ],
      },
      memory: {
        1: [
          {
            roundId: "syn-mem-3",
            scenarioId: "memory",
            difficultyLevel: 1,
            startedAt: "2026-11-26T12:02:30.000Z",
            endedAt: "2026-11-26T12:04:10.000Z",
            status: "completed",
            pausedDurationMs: 2500,
            distractionsEnabled: true,
            distractionType: "visual",
            distractionCount: 3,
            totalCards: 12,
            totalPairs: 6,
            correctPairAttempts: 6,
            incorrectPairAttempts: 8,
            pairsFound: 6,
            activeTimeMs: 89000,
            aidsUsed: 3,
            previewDurationMs: 3000,
          },
        ],
      },
      pigeons: {
        1: [
          {
            roundId: "syn-pig-3",
            scenarioId: "pigeons",
            difficultyLevel: 1,
            startedAt: "2026-11-26T12:04:30.000Z",
            endedAt: "2026-11-26T12:04:43.000Z",
            status: "completed",
            pausedDurationMs: 0,
            distractionsEnabled: true,
            distractionType: "audio",
            distractionCount: 2,
            actualPigeonCount: 11,
            userPigeonCount: 7,
            displayDurationMs: 3000,
            responseTimeMs: 4600,
            retentionDelayMs: 2500,
            movementLevel: "low",
          },
        ],
      },
    },
  }),
];
