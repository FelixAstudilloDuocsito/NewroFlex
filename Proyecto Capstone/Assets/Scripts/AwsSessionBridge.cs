using System;
using System.Collections;
using System.Globalization;
using System.Text;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;

namespace NeuroFlexVR
{
    public enum SessionHandshakeState
    {
        Idle,
        Authenticating,
        WaitingForDashboard,
        Confirmed,
        Expired,
        Error
    }

    /// <summary>
    /// Gestiona el flujo de Handshake del código de pre-sesión entre el visor VR y el dashboard.
    /// Genera el código pre-sesión aleatorio (4 letras y 4 números intercalados),
    /// controla el tiempo de expiración de la sesión y consulta el estado en AWS.
    /// </summary>
    public sealed class AwsSessionBridge : MonoBehaviour
    {
        public const string DefaultApiBaseUrl = "https://4gesdz7435.execute-api.us-east-1.amazonaws.com/v1";

        private static AwsSessionBridge instance;
        public static AwsSessionBridge Instance => instance;

        [Header("Configuración Endpoint AWS")]
        [SerializeField] private string apiBaseUrl = DefaultApiBaseUrl;
        [SerializeField] private float pollIntervalSeconds = 3.0f;
        [SerializeField] private bool autoLoadReceptionOnConfirm = true;
        [SerializeField] private string receptionSceneName = "Recepción";
        [Tooltip("Permite generar la pre-sesión localmente si los endpoints AWS aún no están activos.")]
        [SerializeField] private bool useLocalPreSessionFallback = true;

        [Header("Expiración de Sesión")]
        [Tooltip("Tiempo límite en segundos antes de que el código caduque.")]
        [SerializeField] private float sessionExpirationSeconds = 300f; // 5 minutos por defecto
        [Tooltip("Si es true, genera automáticamente un código nuevo al expirar.")]
        [SerializeField] private bool autoRegenerateOnExpire = false;

        [Header("Estado")]
        [SerializeField] private SessionHandshakeState currentState = SessionHandshakeState.Idle;
        [SerializeField] private string currentSessionId;
        [SerializeField] private string currentPreSessionCode;
        [SerializeField] private string currentParticipantId = "P001";

        private DateTime sessionExpirationTime = DateTime.MinValue;

        public SessionHandshakeState CurrentState => currentState;
        public string CurrentSessionId => currentSessionId;
        public string CurrentPreSessionCode => currentPreSessionCode;
        public string CurrentParticipantId => currentParticipantId;

        public float RemainingExpirationSeconds
        {
            get
            {
                if (currentState != SessionHandshakeState.WaitingForDashboard) return 0f;
                var remaining = (float)(sessionExpirationTime - DateTime.UtcNow).TotalSeconds;
                return Mathf.Max(0f, remaining);
            }
        }

        public event Action<SessionHandshakeState, string> StateChanged;
        public event Action<string, string> PreSessionCodeGenerated; // sessionId, code
        public event Action<string, string> SessionConfirmed;        // sessionId, participantId

        private Coroutine pollCoroutine;

        private void Awake()
        {
            if (instance != null && instance != this)
            {
                Destroy(gameObject);
                return;
            }
            instance = this;
            DontDestroyOnLoad(gameObject);
        }

        private void OnDestroy()
        {
            if (pollCoroutine != null) StopCoroutine(pollCoroutine);
        }

        /// <summary>
        /// Inicia el flujo: solicita una pre-sesión al backend AWS (sin credenciales Cognito en el visor)
        /// y comienza el sondeo hasta que el dashboard confirme el código.
        /// </summary>
        public void StartPreSessionFlow()
        {
            if (pollCoroutine != null) StopCoroutine(pollCoroutine);
            StartCoroutine(CreatePreSessionRoutine());
        }

        private IEnumerator CreatePreSessionRoutine()
        {
            SetState(SessionHandshakeState.Authenticating, "Creando pre-sesión...");

            string fallbackSessionId = "s-" + Guid.NewGuid().ToString("N");
            string fallbackCode = GenerateFriendlyCode();

            string url = $"{apiBaseUrl.TrimEnd('/')}/pre-sessions";
            string jsonBody = "{\"code_hint\":\"" + fallbackCode + "\"}";
            byte[] bodyRaw = Encoding.UTF8.GetBytes(jsonBody);

            bool createdOnServer = false;
            string resolvedSessionId = fallbackSessionId;
            string resolvedCode = fallbackCode;

            using (var req = new UnityWebRequest(url, UnityWebRequest.kHttpVerbPOST))
            {
                req.uploadHandler = new UploadHandlerRaw(bodyRaw);
                req.downloadHandler = new DownloadHandlerBuffer();
                req.SetRequestHeader("Content-Type", "application/json");
                req.timeout = 5;

                yield return req.SendWebRequest();

                if (req.result == UnityWebRequest.Result.Success &&
                    req.responseCode >= 200 && req.responseCode < 300)
                {
                    try
                    {
                        var json = JObject.Parse(req.downloadHandler.text);
                        string serverSessionId = (string)json["session_id"];
                        string serverCode = (string)json["code"];
                        if (!string.IsNullOrWhiteSpace(serverSessionId)) resolvedSessionId = serverSessionId;
                        if (!string.IsNullOrWhiteSpace(serverCode)) resolvedCode = serverCode;
                        createdOnServer = true;
                    }
                    catch (Exception ex)
                    {
                        Debug.LogWarning("[NeuroFlex AWS] Respuesta de /pre-sessions no esperada: " + ex.Message);
                    }
                }
                else if (!useLocalPreSessionFallback)
                {
                    string errorMsg = $"Error creando pre-sesión ({req.responseCode}): {req.error}";
                    Debug.LogError("[NeuroFlex AWS] " + errorMsg);
                    SetState(SessionHandshakeState.Error, errorMsg);
                    yield break;
                }
                else
                {
                    Debug.LogWarning($"[NeuroFlex AWS] Endpoint /pre-sessions aún no disponible ({req.responseCode}). Usando código local mientras tanto.");
                }
            }

            currentSessionId = resolvedSessionId;
            currentPreSessionCode = resolvedCode;
            sessionExpirationTime = DateTime.UtcNow.AddSeconds(sessionExpirationSeconds);
            NeuroFlexSession.SetSessionId(currentSessionId);

            string waitingMsg = createdOnServer
                ? "Ingresa este código en el dashboard externo para iniciar."
                : "Esperando confirmación en dashboard externo (modo local previo a AWS).";

            SetState(SessionHandshakeState.WaitingForDashboard, waitingMsg);
            PreSessionCodeGenerated?.Invoke(currentSessionId, currentPreSessionCode);

            Debug.Log($"[NeuroFlex AWS] Código generado: {currentPreSessionCode} (Expira en {sessionExpirationSeconds}s)");

            pollCoroutine = StartCoroutine(PollSessionConfirmationRoutine());
        }

        /// <summary>
        /// Genera un código de letras minúsculas y números con guiones entre grupos de caracteres
        /// (ej: 5d34-g1ab).
        /// </summary>
        public static string GenerateFriendlyCode()
        {
            const string letters = "abcdefghijklmnopqrstuvwxyz";
            const string digits = "0123456789";
            var random = new System.Random();

            char[] chars = new char[8];

            // 4 letras minúsculas aleatorias
            for (int i = 0; i < 4; i++)
            {
                chars[i] = letters[random.Next(letters.Length)];
            }

            // 4 dígitos aleatorios
            for (int i = 4; i < 8; i++)
            {
                chars[i] = digits[random.Next(digits.Length)];
            }

            // Mezcla aleatoria Fisher-Yates para intercalar posiciones al azar
            for (int i = chars.Length - 1; i > 0; i--)
            {
                int j = random.Next(i + 1);
                char temp = chars[i];
                chars[i] = chars[j];
                chars[j] = temp;
            }

            return new string(chars, 0, 4) + "-" + new string(chars, 4, 4);
        }

        private IEnumerator PollSessionConfirmationRoutine()
        {
            while (currentState == SessionHandshakeState.WaitingForDashboard)
            {
                // Verificar si el tiempo expiró
                if (DateTime.UtcNow >= sessionExpirationTime)
                {
                    Debug.LogWarning("[NeuroFlex AWS] La sesión pre-sesión ha expirado sin confirmación.");
                    SetState(SessionHandshakeState.Expired, "El código ha expirado por tiempo límite.");

                    if (autoRegenerateOnExpire)
                    {
                        yield return new WaitForSecondsRealtime(2.0f);
                        StartPreSessionFlow();
                    }
                    yield break;
                }

                yield return new WaitForSecondsRealtime(pollIntervalSeconds);

                // Consulta estado de pre-sesión en AWS (sin credenciales Cognito en el visor)
                string url = $"{apiBaseUrl.TrimEnd('/')}/pre-sessions/status?session_id={UnityWebRequest.EscapeURL(currentSessionId)}";

                using (var req = UnityWebRequest.Get(url))
                {
                    req.timeout = 5;
                    yield return req.SendWebRequest();

                    if (req.result == UnityWebRequest.Result.Success)
                    {
                        try
                        {
                            var json = JObject.Parse(req.downloadHandler.text);
                            string status = ((string)json["status"] ?? "").Trim().ToUpperInvariant();
                            JToken sessionItem = null;

                            if (status == "CONFIRMED")
                            {
                                sessionItem = json;
                            }
                            else if (json["items"] is JArray items && items.Count > 0)
                            {
                                sessionItem = items[0];
                            }

                            if (sessionItem != null)
                            {
                                string participant = (string)sessionItem["participante_id"] ?? currentParticipantId;
                                string accountId = (string)(sessionItem["linked_account_id"]
                                    ?? sessionItem["especialista_id"]
                                    ?? sessionItem["account_id"]
                                    ?? sessionItem["user_id"]
                                    ?? sessionItem["activated_by"]);
                                string sessionToken = (string)sessionItem["session_token"];
                                ConfirmSession(currentSessionId, participant, accountId, sessionToken);
                                yield break;
                            }
                        }
                        catch (Exception ex)
                        {
                            Debug.LogWarning("[NeuroFlex AWS] Respuesta no esperada durante polling: " + ex.Message);
                        }
                    }
                }
            }
        }

        /// <summary>
        /// Confirma la sesión, la vincula a la cuenta del dashboard y transiciona a Recepción.
        /// </summary>
        public void ConfirmSession(string sessionId, string participantId, string accountId = null, string sessionToken = null)
        {
            if (pollCoroutine != null) StopCoroutine(pollCoroutine);

            currentSessionId = sessionId;
            currentParticipantId = string.IsNullOrWhiteSpace(participantId) ? "P001" : participantId.Trim();

            NeuroFlexSession.LinkSession(currentSessionId, accountId, sessionToken);
            PatientSession.Select(new PatientProfile
            {
                id = currentParticipantId,
                alias = currentParticipantId,
                age = 0
            });

            SetState(SessionHandshakeState.Confirmed, $"¡Sesión confirmada para código {currentParticipantId}!");
            SessionConfirmed?.Invoke(currentSessionId, currentParticipantId);

            if (autoLoadReceptionOnConfirm)
            {
                StartCoroutine(LoadReceptionRoutine());
            }
        }

        /// <summary>
        /// Activa el modo sin conexión (sin guardar ni subir datos) y carga Recepción directamente.
        /// </summary>
        public void EnterOfflineModeAndLoadReception()
        {
            if (pollCoroutine != null) StopCoroutine(pollCoroutine);
            NeuroFlexSession.EnterOfflineMode();
            PatientSession.Select(null);
            SetState(SessionHandshakeState.Idle, "Modo sin conexión activado.");
            SceneManager.LoadScene(receptionSceneName);
        }

        private IEnumerator LoadReceptionRoutine()
        {
            yield return new WaitForSecondsRealtime(1.5f);
            Debug.Log("[NeuroFlex AWS] Transicionando a la escena: " + receptionSceneName);
            SceneManager.LoadScene(receptionSceneName);
        }

        private void SetState(SessionHandshakeState state, string message)
        {
            currentState = state;
            StateChanged?.Invoke(state, message);
        }
    }
}
