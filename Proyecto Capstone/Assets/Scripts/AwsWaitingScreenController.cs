using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UI;
using UnityEngine.XR;
using UnityEngine.XR.Interaction.Toolkit.UI;

namespace NeuroFlexVR
{
    /// <summary>
    /// Controlador de la escena Inicio (World Space Canvas en VR):
    /// 1. Espera 10s para detectar ambos gatillos mantenidos 3s -> modo sin conexión directo a Recepción sin guardar datos.
    /// 2. Muestra panel "Bienvenido a NeuroFlex 2.0" y a su izquierda los Términos y Condiciones.
    /// 3. Al aceptar términos, oculta ambos paneles y muestra el código con guiones para vincular en el dashboard AWS.
    /// </summary>
    public sealed class AwsWaitingScreenController : MonoBehaviour
    {
        private enum InicioStage
        {
            OfflineTriggerCheck,
            WelcomeAndTerms,
            DashboardSync
        }

        private const string TermsBodyText =
            "Términos de Servicio de Neuroflex VR\n" +
            "Última actualización: 05 de junio de 2026\n\n" +
            "ACUERDO CON NUESTROS TÉRMINOS LEGALES\n" +
            "Somos Neuroflex VR (\"Compañía\", \"nosotros\", \"nos\", \"nuestro\"), una empresa registrada en Chile en Álvarez 2366, Viña del Mar, Valparaíso 2520000.\n" +
            "Operamos la aplicación Neuroflex VR (la \"App\") y los servicios asociados para profesionales de salud.\n\n" +
            "Al acceder y utilizar la aplicación, usted confirma que ha leído, comprendido y aceptado estos Términos Legales. " +
            "Si no está de acuerdo con estos términos, debe suspender su uso inmediatamente.\n\n" +
            "USO CLÍNICO Y DATOS DE SESIÓN\n" +
            "• La aplicación registra métricas de desempeño durante las actividades terapéuticas únicamente cuando la sesión ha sido vinculada mediante el dashboard clínico.\n" +
            "• Los datos se asocian al código de usuario definido por el especialista en el dashboard.\n" +
            "• El especialista es responsable de documentar y resguardar la correspondencia clínica de los códigos de usuario.\n" +
            "• En modo de prueba sin conexión, no se almacenan ni transmiten datos de la sesión.\n\n" +
            "PRIVACIDAD Y SEGURIDAD\n" +
            "Los datos transmitidos se almacenan de forma segura en la infraestructura autorizada. " +
            "Está prohibido el uso no autorizado, ingeniería inversa o distribución fuera del entorno clínico autorizado.\n\n" +
            "CONTACTO\n" +
            "NeuroFlex@gmail.com · Álvarez 2366, Viña del Mar, Valparaíso, Chile.";

        [Header("Referencias de UI (TextMeshPro / UI)")]
        [SerializeField] private TMP_Text sessionCodeText;
        [SerializeField] private TMP_Text statusText;
        [SerializeField] private TMP_Text feedbackText;
        [SerializeField] private TMP_Text sessionIdText;

        [Header("Botones de Control")]
        [SerializeField] private Button regenerateButton;
        [SerializeField] private Button manualConfirmButton;

        [Header("Flujo de Inicio (Opcional - se crean si están vacíos)")]
        [SerializeField] private string inicioSceneName = "Inicio";
        [SerializeField] private float offlineWaitWindowSeconds = 10f;
        [SerializeField] private float triggerHoldRequiredSeconds = 3f;
        [SerializeField] private GameObject offlinePromptPanel;
        [SerializeField] private TMP_Text offlinePromptText;
        [SerializeField] private Image offlineProgressFill;
        [SerializeField] private GameObject welcomePanel;
        [SerializeField] private GameObject termsPanel;
        [SerializeField] private Button acceptTermsButton;

        [Header("Configuración")]
        [SerializeField] private string testParticipantId = "P001";

        private string currentCode = "Generando...";
        private string currentStatus = "Creando pre-sesión...";
        private string currentSessionId = "";
        private float lastTimerUpdate;

        private InicioStage currentStage = InicioStage.OfflineTriggerCheck;
        private float waitElapsed;
        private float triggersHeldElapsed;
        private bool offlineTriggered;
        private bool isInicioScene;

        private readonly List<InputDevice> leftDevices = new List<InputDevice>();
        private readonly List<InputDevice> rightDevices = new List<InputDevice>();

        private void Start()
        {
            isInicioScene = SceneManager.GetActiveScene().name == inicioSceneName;

            EnsureVrRaycaster();

            if (regenerateButton != null) regenerateButton.onClick.AddListener(OnRegenerateClicked);
            if (manualConfirmButton != null) manualConfirmButton.onClick.AddListener(OnManualConfirmClicked);

            if (isInicioScene)
            {
                EnsureInicioPanelsExist();
                EnterStage(InicioStage.OfflineTriggerCheck);
            }
            else
            {
                EnterStage(InicioStage.DashboardSync);
            }
        }

        private void Update()
        {
            if (currentStage == InicioStage.OfflineTriggerCheck && isInicioScene && !offlineTriggered)
            {
                UpdateOfflineTriggerCheck();
                return;
            }

            if (currentStage == InicioStage.DashboardSync &&
                AwsSessionBridge.Instance != null &&
                AwsSessionBridge.Instance.CurrentState == SessionHandshakeState.WaitingForDashboard)
            {
#if UNITY_EDITOR
                if (Input.GetKeyDown(KeyCode.F9))
                {
                    OnManualConfirmClicked();
                    return;
                }
#endif
                if (Time.unscaledTime - lastTimerUpdate >= 1.0f)
                {
                    lastTimerUpdate = Time.unscaledTime;
                    RenderUI();
                }
            }
        }

        private void OnDestroy()
        {
            if (AwsSessionBridge.Instance != null)
            {
                AwsSessionBridge.Instance.PreSessionCodeGenerated -= OnCodeGenerated;
                AwsSessionBridge.Instance.StateChanged -= OnStateChanged;
                AwsSessionBridge.Instance.SessionConfirmed -= OnSessionConfirmed;
            }
        }

        private void UpdateOfflineTriggerCheck()
        {
            waitElapsed += Time.unscaledDeltaTime;

            if (AreBothTriggersHeld())
            {
                triggersHeldElapsed += Time.unscaledDeltaTime;
                if (triggersHeldElapsed >= triggerHoldRequiredSeconds)
                {
                    offlineTriggered = true;
                    if (offlinePromptText != null)
                    {
                        offlinePromptText.text =
                            "<b><size=32><color=#4EFF9F>Modo sin conexión activado</color></size></b>\n\n" +
                            "<size=20>Cargando Recepción sin guardar datos...</size>";
                    }
                    if (offlineProgressFill != null) offlineProgressFill.fillAmount = 1f;

                    EnsureBridge().EnterOfflineModeAndLoadReception();
                    return;
                }
            }
            else
            {
                triggersHeldElapsed = 0f;
            }

            if (waitElapsed >= offlineWaitWindowSeconds)
            {
                EnterStage(InicioStage.WelcomeAndTerms);
                return;
            }

            RenderOfflinePrompt();
        }

        private void RenderOfflinePrompt()
        {
            float remainingWait = Mathf.Max(0f, offlineWaitWindowSeconds - waitElapsed);
            int remainingSeconds = Mathf.CeilToInt(remainingWait);

            if (offlineProgressFill != null)
            {
                offlineProgressFill.fillAmount = Mathf.Clamp01(triggersHeldElapsed / triggerHoldRequiredSeconds);
            }

            if (offlinePromptText == null) return;

            if (triggersHeldElapsed > 0f)
            {
                float holdRemaining = Mathf.Max(0f, triggerHoldRequiredSeconds - triggersHeldElapsed);
                offlinePromptText.text =
                    "<b><size=30>Mantén ambos gatillos para realizar pruebas sin conexión</size></b>\n\n" +
                    $"<size=24><color=#4E9FFF>Manteniendo gatillos... {holdRemaining:0.0}s</color></size>\n" +
                    "<size=16><color=#CCCCCC>No se guardará ningún dato en esta sesión.</color></size>";
            }
            else
            {
                offlinePromptText.text =
                    "<b><size=30>Mantén ambos gatillos para realizar pruebas sin conexión</size></b>\n\n" +
                    $"<size=20><color=#E6B800>Continuando en {remainingSeconds}s...</color></size>\n" +
                    "<size=16><color=#CCCCCC>Mantén presionados ambos gatillos por al menos 3 segundos.</color></size>";
            }
        }

        private bool AreBothTriggersHeld()
        {
            InputDevices.GetDevicesAtXRNode(XRNode.LeftHand, leftDevices);
            InputDevices.GetDevicesAtXRNode(XRNode.RightHand, rightDevices);
            return IsTriggerHeld(leftDevices) && IsTriggerHeld(rightDevices);
        }

        private static bool IsTriggerHeld(List<InputDevice> devices)
        {
            for (int i = 0; i < devices.Count; i++)
            {
                if (!devices[i].isValid) continue;
                if (devices[i].TryGetFeatureValue(CommonUsages.triggerButton, out bool pressed) && pressed)
                    return true;
                if (devices[i].TryGetFeatureValue(CommonUsages.trigger, out float value) && value >= 0.75f)
                    return true;
            }
            return false;
        }

        private void EnterStage(InicioStage stage)
        {
            currentStage = stage;

            if (offlinePromptPanel != null)
                offlinePromptPanel.SetActive(stage == InicioStage.OfflineTriggerCheck);

            if (welcomePanel != null)
                welcomePanel.SetActive(stage == InicioStage.WelcomeAndTerms);

            if (termsPanel != null)
                termsPanel.SetActive(stage == InicioStage.WelcomeAndTerms);

            if (sessionCodeText != null)
                sessionCodeText.gameObject.SetActive(stage == InicioStage.DashboardSync);

            if (stage == InicioStage.OfflineTriggerCheck)
            {
                waitElapsed = 0f;
                triggersHeldElapsed = 0f;
                offlineTriggered = false;
                RenderOfflinePrompt();
            }
            else if (stage == InicioStage.DashboardSync)
            {
                StartDashboardConnection();
            }
        }

        private void OnTermsAccepted()
        {
            if (currentStage != InicioStage.WelcomeAndTerms) return;
            EnterStage(InicioStage.DashboardSync);
        }

        private void StartDashboardConnection()
        {
            RenderUI();
            var bridge = EnsureBridge();
            bridge.PreSessionCodeGenerated -= OnCodeGenerated;
            bridge.StateChanged -= OnStateChanged;
            bridge.SessionConfirmed -= OnSessionConfirmed;

            bridge.PreSessionCodeGenerated += OnCodeGenerated;
            bridge.StateChanged += OnStateChanged;
            bridge.SessionConfirmed += OnSessionConfirmed;

            if (!string.IsNullOrEmpty(bridge.CurrentPreSessionCode))
            {
                OnCodeGenerated(bridge.CurrentSessionId, bridge.CurrentPreSessionCode);
            }
            else
            {
                bridge.StartPreSessionFlow();
            }
        }

        private AwsSessionBridge EnsureBridge()
        {
            if (AwsSessionBridge.Instance != null) return AwsSessionBridge.Instance;
            var bridgeGo = new GameObject("AwsSessionBridge");
            return bridgeGo.AddComponent<AwsSessionBridge>();
        }

        private void EnsureVrRaycaster()
        {
            var canvas = GetComponentInParent<Canvas>();
            if (canvas != null && canvas.GetComponent<TrackedDeviceGraphicRaycaster>() == null)
            {
                canvas.gameObject.AddComponent<TrackedDeviceGraphicRaycaster>();
            }
        }

        private void EnsureInicioPanelsExist()
        {
            Transform root = transform;
            TMP_FontAsset font = sessionCodeText != null ? sessionCodeText.font : TMP_Settings.defaultFontAsset;

            if (offlinePromptPanel == null)
            {
                offlinePromptPanel = CreatePanel("Panel_GatillosOffline", root, new Vector2(0f, 0f), new Vector2(760f, 360f), new Color(0.08f, 0.11f, 0.16f, 0.92f));
                offlinePromptText = CreateTmp("Texto_GatillosOffline", offlinePromptPanel.transform, new Vector2(0f, 30f), new Vector2(680f, 240f), font, 26, TextAlignmentOptions.Center);

                var barBg = CreatePanel("BarraProgresoFondo", offlinePromptPanel.transform, new Vector2(0f, -110f), new Vector2(520f, 22f), new Color(0.2f, 0.25f, 0.32f, 1f));
                var fillGo = new GameObject("BarraProgresoFill", typeof(RectTransform), typeof(Image));
                fillGo.transform.SetParent(barBg.transform, false);
                var fillRect = fillGo.GetComponent<RectTransform>();
                fillRect.anchorMin = Vector2.zero;
                fillRect.anchorMax = Vector2.one;
                fillRect.offsetMin = Vector2.zero;
                fillRect.offsetMax = Vector2.zero;
                offlineProgressFill = fillGo.GetComponent<Image>();
                offlineProgressFill.color = new Color(0.30f, 0.62f, 1f, 1f);
                offlineProgressFill.type = Image.Type.Filled;
                offlineProgressFill.fillMethod = Image.FillMethod.Horizontal;
                offlineProgressFill.fillAmount = 0f;
            }

            if (termsPanel == null)
            {
                // A la izquierda del panel de bienvenida
                termsPanel = CreatePanel("Panel_Terminos", root, new Vector2(-240f, 0f), new Vector2(460f, 480f), new Color(0.08f, 0.11f, 0.16f, 0.95f));
                var title = CreateTmp("Titulo_Terminos", termsPanel.transform, new Vector2(0f, 200f), new Vector2(420f, 44f), font, 24, TextAlignmentOptions.Center);
                title.text = "<b>Términos y Condiciones</b>";

                var scrollGo = CreateScrollableText("Scroll_Terminos", termsPanel.transform, new Vector2(0f, 10f), new Vector2(420f, 310f), font, TermsBodyText);
                scrollGo.GetComponent<RectTransform>().SetAsLastSibling();

                acceptTermsButton = CreateButton("Boton_AceptarTerminos", termsPanel.transform, new Vector2(0f, -190f), new Vector2(240f, 54f), "Aceptar", font);
            }

            if (acceptTermsButton != null)
            {
                acceptTermsButton.onClick.RemoveListener(OnTermsAccepted);
                acceptTermsButton.onClick.AddListener(OnTermsAccepted);
            }

            if (welcomePanel == null)
            {
                welcomePanel = CreatePanel("Panel_Bienvenida", root, new Vector2(240f, 0f), new Vector2(430f, 360f), new Color(0.08f, 0.11f, 0.16f, 0.95f));
                var welcomeTitle = CreateTmp("Texto_Bienvenida", welcomePanel.transform, new Vector2(0f, 55f), new Vector2(380f, 120f), font, 32, TextAlignmentOptions.Center);
                welcomeTitle.text = "<b><color=#4E9FFF>Bienvenido a\nNeuroFlex 2.0</color></b>";

                var welcomeSub = CreateTmp("Subtitulo_Bienvenida", welcomePanel.transform, new Vector2(0f, -70f), new Vector2(370f, 130f), font, 20, TextAlignmentOptions.Center);
                welcomeSub.text = "Para comenzar, lee y acepta los términos y condiciones a la izquierda.";
            }
        }

        private static GameObject CreatePanel(string name, Transform parent, Vector2 anchoredPos, Vector2 size, Color bgColor)
        {
            var go = new GameObject(name, typeof(RectTransform), typeof(Image));
            go.transform.SetParent(parent, false);
            var rect = go.GetComponent<RectTransform>();
            rect.anchorMin = new Vector2(0.5f, 0.5f);
            rect.anchorMax = new Vector2(0.5f, 0.5f);
            rect.pivot = new Vector2(0.5f, 0.5f);
            rect.anchoredPosition = anchoredPos;
            rect.sizeDelta = size;
            var img = go.GetComponent<Image>();
            img.color = bgColor;
            return go;
        }

        private static TMP_Text CreateTmp(string name, Transform parent, Vector2 anchoredPos, Vector2 size, TMP_FontAsset font, float fontSize, TextAlignmentOptions alignment)
        {
            var go = new GameObject(name, typeof(RectTransform), typeof(TextMeshProUGUI));
            go.transform.SetParent(parent, false);
            var rect = go.GetComponent<RectTransform>();
            rect.anchorMin = new Vector2(0.5f, 0.5f);
            rect.anchorMax = new Vector2(0.5f, 0.5f);
            rect.pivot = new Vector2(0.5f, 0.5f);
            rect.anchoredPosition = anchoredPos;
            rect.sizeDelta = size;
            var tmp = go.GetComponent<TextMeshProUGUI>();
            if (font != null) tmp.font = font;
            tmp.fontSize = fontSize;
            tmp.alignment = alignment;
            tmp.color = Color.white;
            tmp.textWrappingMode = TextWrappingModes.Normal;
            return tmp;
        }

        private static GameObject CreateScrollableText(string name, Transform parent, Vector2 anchoredPos, Vector2 size, TMP_FontAsset font, string text)
        {
            var scrollGo = new GameObject(name, typeof(RectTransform), typeof(Image), typeof(ScrollRect), typeof(RectMask2D));
            scrollGo.transform.SetParent(parent, false);
            var scrollRectTransform = scrollGo.GetComponent<RectTransform>();
            scrollRectTransform.anchorMin = new Vector2(0.5f, 0.5f);
            scrollRectTransform.anchorMax = new Vector2(0.5f, 0.5f);
            scrollRectTransform.pivot = new Vector2(0.5f, 0.5f);
            scrollRectTransform.anchoredPosition = anchoredPos;
            scrollRectTransform.sizeDelta = size;
            scrollGo.GetComponent<Image>().color = new Color(0.05f, 0.07f, 0.11f, 0.9f);

            var contentGo = new GameObject("Content", typeof(RectTransform), typeof(TextMeshProUGUI), typeof(ContentSizeFitter));
            contentGo.transform.SetParent(scrollGo.transform, false);
            var contentRect = contentGo.GetComponent<RectTransform>();
            contentRect.anchorMin = new Vector2(0f, 1f);
            contentRect.anchorMax = new Vector2(1f, 1f);
            contentRect.pivot = new Vector2(0.5f, 1f);
            contentRect.anchoredPosition = Vector2.zero;
            contentRect.sizeDelta = new Vector2(-24f, 0f);

            var tmp = contentGo.GetComponent<TextMeshProUGUI>();
            if (font != null) tmp.font = font;
            tmp.fontSize = 15;
            tmp.color = new Color(0.9f, 0.93f, 0.97f, 1f);
            tmp.alignment = TextAlignmentOptions.TopLeft;
            tmp.textWrappingMode = TextWrappingModes.Normal;
            tmp.text = text;

            var fitter = contentGo.GetComponent<ContentSizeFitter>();
            fitter.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            var scroll = scrollGo.GetComponent<ScrollRect>();
            scroll.content = contentRect;
            scroll.horizontal = false;
            scroll.vertical = true;
            scroll.movementType = ScrollRect.MovementType.Clamped;
            scroll.scrollSensitivity = 25f;

            return scrollGo;
        }

        private static Button CreateButton(string name, Transform parent, Vector2 anchoredPos, Vector2 size, string label, TMP_FontAsset font)
        {
            var go = new GameObject(name, typeof(RectTransform), typeof(Image), typeof(Button));
            go.transform.SetParent(parent, false);
            var rect = go.GetComponent<RectTransform>();
            rect.anchorMin = new Vector2(0.5f, 0.5f);
            rect.anchorMax = new Vector2(0.5f, 0.5f);
            rect.pivot = new Vector2(0.5f, 0.5f);
            rect.anchoredPosition = anchoredPos;
            rect.sizeDelta = size;

            var img = go.GetComponent<Image>();
            img.color = new Color(0.18f, 0.49f, 0.92f, 1f);

            var btn = go.GetComponent<Button>();
            var colors = btn.colors;
            colors.highlightedColor = new Color(0.28f, 0.60f, 1f, 1f);
            colors.pressedColor = new Color(0.12f, 0.36f, 0.72f, 1f);
            btn.colors = colors;

            var tmp = CreateTmp("Texto", go.transform, Vector2.zero, size, font, 22, TextAlignmentOptions.Center);
            tmp.text = "<b>" + label + "</b>";

            return btn;
        }

        private void OnCodeGenerated(string sessionId, string code)
        {
            currentCode = code;
            currentSessionId = sessionId;
            currentStatus = "Ingresa este código en el dashboard externo para iniciar.";
            if (regenerateButton != null) regenerateButton.interactable = true;
            RenderUI();
        }

        private void OnStateChanged(SessionHandshakeState state, string message)
        {
            switch (state)
            {
                case SessionHandshakeState.Authenticating:
                    currentStatus = "Creando pre-sesión...";
                    break;
                case SessionHandshakeState.WaitingForDashboard:
                    currentStatus = "Ingresa este código en el dashboard externo para iniciar.";
                    break;
                case SessionHandshakeState.Confirmed:
                    currentStatus = "¡Sesión Confirmada! Iniciando...";
                    break;
                case SessionHandshakeState.Expired:
                    currentStatus = "El código ha expirado.";
                    break;
                case SessionHandshakeState.Error:
                    currentStatus = "Error: " + message;
                    break;
            }

            if (feedbackText != null)
            {
                feedbackText.text = message;
            }

            RenderUI();
        }

        private void OnSessionConfirmed(string sessionId, string participantId)
        {
            currentStatus = $"¡Sesión confirmada para código {participantId}! Cargando recepción...";
            RenderUI();

            if (regenerateButton != null) regenerateButton.interactable = false;
            if (manualConfirmButton != null) manualConfirmButton.interactable = false;
        }

        private void RenderUI()
        {
            if (currentStage != InicioStage.DashboardSync) return;

            bool isWaiting = AwsSessionBridge.Instance != null &&
                             AwsSessionBridge.Instance.CurrentState == SessionHandshakeState.WaitingForDashboard;
            bool isExpired = AwsSessionBridge.Instance != null &&
                             AwsSessionBridge.Instance.CurrentState == SessionHandshakeState.Expired;

            string timerText = "";
            if (isWaiting)
            {
                float rem = AwsSessionBridge.Instance.RemainingExpirationSeconds;
                int mins = Mathf.FloorToInt(rem / 60f);
                int secs = Mathf.FloorToInt(rem % 60f);
                timerText = $"\n<size=18><color=#E6B800>Expira en: <b>{mins:D2}:{secs:D2}</b></color></size>";
            }

            if (sessionCodeText != null && (statusText == null || statusText == sessionCodeText))
            {
                if (isExpired)
                {
                    sessionCodeText.text =
                        "<b><size=34>NEUROFLEX VR</size></b>\n" +
                        "<size=20><color=#CCCCCC>Sincronización Clínica con Dashboard</color></size>\n\n" +
                        "<b><size=50><color=#FF5555>CÓDIGO EXPIRADO</color></size></b>\n\n" +
                        "<size=18><i>El tiempo de espera expiró por seguridad.\nGenera un nuevo código para conectar.</i></size>";
                    return;
                }

                string idShort = string.IsNullOrEmpty(currentSessionId) ? "" :
                    (currentSessionId.Length > 16 ? currentSessionId.Substring(0, 16) + "..." : currentSessionId);

                sessionCodeText.text =
                    "<b><size=34>NEUROFLEX VR</size></b>\n" +
                    "<size=20><color=#CCCCCC>Sincronización Clínica con Dashboard</color></size>\n\n" +
                    "Código de Pre-Sesión:\n" +
                    $"<b><size=56><color=#4E9FFF>{currentCode}</color></size></b>" +
                    timerText + "\n\n" +
                    $"<size=18><i>{currentStatus}</i></size>" +
                    (string.IsNullOrEmpty(idShort) ? "" : $"\n<size=12><color=#888888>ID: {idShort}</color></size>");
                return;
            }

            if (sessionCodeText != null)
            {
                sessionCodeText.text = isExpired ? "<color=#FF5555>EXPIRADO</color>" : currentCode;
            }

            if (statusText != null)
            {
                statusText.text = isExpired ? "Código expirado. Presiona regenerar." : (currentStatus + timerText);
            }

            if (sessionIdText != null && !string.IsNullOrEmpty(currentSessionId))
            {
                sessionIdText.text = "ID: " + (currentSessionId.Length > 16 ? currentSessionId.Substring(0, 16) + "..." : currentSessionId);
            }
        }

        private void OnRegenerateClicked()
        {
            if (feedbackText != null) feedbackText.text = "Generando nuevo código...";
            if (AwsSessionBridge.Instance != null)
            {
                AwsSessionBridge.Instance.StartPreSessionFlow();
            }
        }

        private void OnManualConfirmClicked()
        {
            if (AwsSessionBridge.Instance != null)
            {
                Debug.Log("[NeuroFlex AWS] Confirmación manual activada para pruebas de desarrollo.");
                AwsSessionBridge.Instance.ConfirmSession(
                    AwsSessionBridge.Instance.CurrentSessionId ?? ("s-" + Guid.NewGuid().ToString("N")),
                    testParticipantId
                );
            }
        }
    }
}
