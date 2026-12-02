using System;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace NeuroFlexVR
{
    // One pseudonymous VR session throughout this application launch.
    // Replace with your existing global session manager if you have one.
    public static class NeuroFlexSession
    {
        public static string SessionId { get; private set; } = "s-" + Guid.NewGuid().ToString("N");
        public static bool IsSessionLinked { get; private set; }
        public static bool IsOfflineMode { get; private set; }
        public static string LinkedAccountId { get; private set; }
        public static string SessionToken { get; private set; }
        public static bool ShouldPersistData => IsSessionLinked && !IsOfflineMode;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void Reset()
        {
            SessionId = "s-" + Guid.NewGuid().ToString("N");
            IsSessionLinked = false;
            IsOfflineMode = false;
            LinkedAccountId = null;
            SessionToken = null;
        }

        public static void SetSessionId(string id)
        {
            if (!string.IsNullOrEmpty(id)) SessionId = id;
        }

        public static void LinkSession(string sessionId, string accountId = null, string sessionToken = null)
        {
            if (!string.IsNullOrEmpty(sessionId)) SessionId = sessionId;
            LinkedAccountId = string.IsNullOrWhiteSpace(accountId) ? null : accountId.Trim();
            SessionToken = string.IsNullOrWhiteSpace(sessionToken) ? null : sessionToken.Trim();
            IsSessionLinked = true;
            IsOfflineMode = false;
        }

        public static void EnterOfflineMode()
        {
            IsOfflineMode = true;
            IsSessionLinked = false;
            LinkedAccountId = null;
            SessionToken = null;
        }
    }

    /// <summary>
    /// One flat 'pigeons' round, exactly as defined by scenes-v1.
    /// Null is written explicitly for missing optional values.
    /// </summary>
    public class PigeonRoundRecord
    {
        public string participantId;
        public string sessionId;
        public string roundId;
        public string scenarioId = "pigeons";
        public int difficultyLevel;
        public string startedAt;
        public string endedAt;
        public string status;
        public int pausedDurationMs;
        public string scenarioVersion;
        public string assessmentMode;
        public string comparisonGroupId;

        public bool distractionsEnabled;
        public string distractionType;
        public int distractionCount;
        public string distractionIntensity;
        public int distractionDurationMs;

        public int actualPigeonCount;
        public int? userPigeonCount;
        public int displayDurationMs;
        public int? responseTimeMs;
        public string pigeonsHiddenAt;
        public string answerEnabledAt;
        public string answerSubmittedAt;
        public string movementLevel;
        public int retentionDelayMs;
    }

    public static class PigeonTelemetry
    {
        public static string TimestampUtc(DateTime utc)
        {
            return utc.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", CultureInfo.InvariantCulture);
        }

        public static string ToRequestJson(PigeonRoundRecord r)
        {
            // JsonUtility does not reliably serialize Nullable<int> as JSON null;
            // write the explicit, fixed contract keys ourselves without dependencies.
            StringBuilder sb = new StringBuilder(1200);
            sb.Append("{\"contractVersion\":\"scenes-v1\",\"rounds\":[{");
            bool first = true;
            Add(sb, ref first, "participantId", r.participantId);
            Add(sb, ref first, "sessionId", r.sessionId);
            Add(sb, ref first, "roundId", r.roundId);
            Add(sb, ref first, "scenarioId", r.scenarioId);
            Add(sb, ref first, "difficultyLevel", r.difficultyLevel);
            Add(sb, ref first, "startedAt", r.startedAt);
            Add(sb, ref first, "endedAt", r.endedAt);
            Add(sb, ref first, "status", r.status);
            Add(sb, ref first, "pausedDurationMs", r.pausedDurationMs);
            Add(sb, ref first, "scenarioVersion", r.scenarioVersion);
            Add(sb, ref first, "assessmentMode", r.assessmentMode);
            Add(sb, ref first, "comparisonGroupId", r.comparisonGroupId);
            Add(sb, ref first, "distractionsEnabled", r.distractionsEnabled);
            Add(sb, ref first, "distractionType", r.distractionType);
            Add(sb, ref first, "distractionCount", r.distractionCount);
            Add(sb, ref first, "distractionIntensity", r.distractionIntensity);
            Add(sb, ref first, "distractionDurationMs", r.distractionDurationMs);
            Add(sb, ref first, "actualPigeonCount", r.actualPigeonCount);
            Add(sb, ref first, "userPigeonCount", r.userPigeonCount);
            Add(sb, ref first, "displayDurationMs", r.displayDurationMs);
            Add(sb, ref first, "responseTimeMs", r.responseTimeMs);
            Add(sb, ref first, "pigeonsHiddenAt", r.pigeonsHiddenAt);
            Add(sb, ref first, "answerEnabledAt", r.answerEnabledAt);
            Add(sb, ref first, "answerSubmittedAt", r.answerSubmittedAt);
            Add(sb, ref first, "movementLevel", r.movementLevel);
            Add(sb, ref first, "retentionDelayMs", r.retentionDelayMs);
            sb.Append("}]}");
            return sb.ToString();
        }

        public static string SaveConsented(PigeonRoundRecord r, string patientNick, string arrivalMetadataJson)
        {
            patientNick = (patientNick ?? "").Trim();
            if (patientNick.Length < 2 || patientNick.Length > 32)
                throw new ArgumentException("Escribe un nick de entre 2 y 32 caracteres.");
            foreach (char c in patientNick)
                if (!char.IsLetterOrDigit(c) && c != '_' && c != '-')
                    throw new ArgumentException("Usa letras, números, guion o guion bajo en el nick.");
            if (r == null || !Guid.TryParse((r.roundId ?? "").Replace("r-", ""), out Guid recordId))
                throw new ArgumentException("La ronda necesita un UUID válido.");

            const string deviceKey = "NeuroFlex.LocalDeviceId";
            string deviceId = PlayerPrefs.GetString(deviceKey, "");
            if (string.IsNullOrEmpty(deviceId))
            {
                deviceId = "d-" + Guid.NewGuid().ToString("N");
                PlayerPrefs.SetString(deviceKey, deviceId);
                PlayerPrefs.Save();
            }

            StringBuilder sb = new StringBuilder(2000);
            sb.Append('{');
            bool first = true;
            Add(sb, ref first, "schemaVersion", "pigeon-local-v1");
            Add(sb, ref first, "recordId", recordId.ToString("D"));
            Add(sb, ref first, "patientNick", patientNick);
            Add(sb, ref first, "deviceId", deviceId);
            Add(sb, ref first, "savedAt", TimestampUtc(DateTime.UtcNow));
            Add(sb, ref first, "consentGranted", true);
            sb.Append(",\"request\":").Append(ToRequestJson(r));
            sb.Append(",\"arrivalMetadata\":").Append(arrivalMetadataJson ?? "null").Append('}');

            string directory = Path.Combine(Application.persistentDataPath, "NeuroFlexTelemetry", "accepted");
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, recordId.ToString("D") + ".json");
            // Una ronda aceptada es inmutable. Un reintento nunca pisa un registro.
            if (File.Exists(path)) return path;
            string temporaryPath = path + ".tmp";
            try
            {
                File.WriteAllText(temporaryPath, sb.ToString(), new UTF8Encoding(false));
                File.Move(temporaryPath, path);
            }
            finally
            {
                if (File.Exists(temporaryPath)) File.Delete(temporaryPath);
            }
            return path;
        }

        private static void BeginProperty(StringBuilder sb, ref bool first, string name)
        {
            if (!first) sb.Append(',');
            first = false;
            AppendQuoted(sb, name);
            sb.Append(':');
        }

        private static void Add(StringBuilder sb, ref bool first, string key, string value)
        {
            BeginProperty(sb, ref first, key);
            if (value == null) sb.Append("null");
            else AppendQuoted(sb, value);
        }

        private static void Add(StringBuilder sb, ref bool first, string key, int value)
        {
            BeginProperty(sb, ref first, key);
            sb.Append(value.ToString(CultureInfo.InvariantCulture));
        }

        private static void Add(StringBuilder sb, ref bool first, string key, int? value)
        {
            BeginProperty(sb, ref first, key);
            if (value.HasValue) sb.Append(value.Value.ToString(CultureInfo.InvariantCulture));
            else sb.Append("null");
        }

        private static void Add(StringBuilder sb, ref bool first, string key, bool value)
        {
            BeginProperty(sb, ref first, key);
            sb.Append(value ? "true" : "false");
        }

        private static void AppendQuoted(StringBuilder sb, string value)
        {
            sb.Append('"');
            foreach (char c in value)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 32) sb.Append("\\u").Append(((int)c).ToString("x4"));
                        else sb.Append(c);
                        break;
                }
            }
            sb.Append('"');
        }
    }
}
