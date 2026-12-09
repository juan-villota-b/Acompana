/* Acompaña · asistente local de baja visión
   Cámara y detección por WebSocket, escucha PCM16, voz en cola y agente local.
   Sin dependencias externas. */

(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const dom = {
    modelsSummary: $("models-summary"),
    metricThreshold: $("metric-threshold"),
    metricMs: $("metric-ms"),
    metricFps: $("metric-fps"),
    stage: $("stage"),
    video: $("video"),
    snapshot: $("snapshot"),
    overlay: $("overlay"),
    viewBadge: $("view-badge"),
    viewBadgeText: $("view-badge-text"),
    cameraEmpty: $("camera-empty"),
    cameraEmptyTitle: $("camera-empty-title"),
    cameraEmptyCopy: $("camera-empty-copy"),
    cameraStart: $("camera-start"),
    cameraStartLabel: $("camera-start-label"),
    cameraToggle: $("camera-toggle"),
    photoButton: $("photo-button"),
    photoInput: $("photo-input"),
    visionRetry: $("vision-retry"),
    sceneStatus: $("scene-status"),
    sceneText: $("scene-text"),
    cameraError: $("camera-error"),
    cameraErrorTitle: $("camera-error-title"),
    cameraErrorText: $("camera-error-text"),
    agentState: $("agent-state"),
    agentStateText: $("agent-state-text"),
    listen: $("listen"),
    listenLabel: $("listen-label"),
    partial: $("partial"),
    listenStatus: $("listen-status"),
    readText: $("read-text"),
    repeat: $("repeat"),
    stopAudio: $("stop-audio"),
    handsFree: $("hands-free"),
    handsFreeLabel: $("hands-free-label"),
    handsFreeStatus: $("hands-free-status"),
    voiceStatus: $("voice-status"),
    countState: $("count-state"),
    countTotal: $("count-total"),
    countDetail: $("count-detail"),
    countToggle: $("count-toggle"),
    countUndo: $("count-undo"),
    countReset: $("count-reset"),
    countAdd: $("count-add"),
    vad: $("vad"),
    vadLabel: $("vad-label"),
    vadLevel: $("vad-level"),
    agentLog: $("agent-log"),
    composer: $("composer"),
    textInput: $("text-input"),
    globalStatus: $("global-status"),
    thresholdInline: $("threshold-inline"),
    liveAnnouncer: $("live-announcer"),
    toast: $("toast"),
    readView: $("read-view"),
    openOnboarding: $("open-onboarding"),
    guideStart: $("guide-start"),
    tabs: Array.from(document.querySelectorAll(".tab")),
    views: {
      now: $("view-now"),
      chats: $("view-chats"),
      metrics: $("view-metrics"),
      settings: $("view-settings"),
      help: $("view-help"),
    },
    chatsRefresh: $("chats-refresh"),
    chatsExportMd: $("chats-export-md"),
    chatsExportJson: $("chats-export-json"),
    chatsClear: $("chats-clear"),
    chatSearch: $("chat-search"),
    chatsCount: $("chats-count"),
    chatList: $("chat-list"),
    chatDetail: $("chat-detail"),
    chatDetailEmpty: $("chat-detail-empty"),
    chatDetailContent: $("chat-detail-content"),
    chatDetailTitle: $("chat-detail-title"),
    chatDetailMeta: $("chat-detail-meta"),
    chatDetailMessages: $("chat-detail-messages"),
    chatContinue: $("chat-continue"),
    chatRepeat: $("chat-repeat"),
    chatReask: $("chat-reask"),
    chatDelete: $("chat-delete"),
    chatBack: $("chat-back"),
    metricsRefresh: $("metrics-refresh"),
    metricsExportJson: $("metrics-export-json"),
    metricsExportCsv: $("metrics-export-csv"),
    metricsReset: $("metrics-reset"),
    selfTestRun: $("self-test-run"),
    selfTestResult: $("self-test-result"),
    metricsUpdated: $("metrics-updated"),
    metricAgentCalls: $("metric-agent-calls"),
    metricHandsfree: $("metric-handsfree"),
    metricSuccess: $("metric-success"),
    metricVisionMs: $("metric-vision-ms"),
    metricAgentMs: $("metric-agent-ms"),
    metricTtsMs: $("metric-tts-ms"),
    modelMetrics: $("model-metrics"),
    agentMetrics: $("agent-metrics"),
    voiceMetrics: $("voice-metrics"),
    uiMetrics: $("ui-metrics"),
    diagnostics: $("diagnostics"),
    metricsRecent: $("metrics-recent"),
    settingsForm: $("settings-form"),
    settingThreshold: $("setting-threshold"),
    settingThresholdValue: $("setting-threshold-value"),
    settingFps: $("setting-fps"),
    settingAnnounce: $("setting-announce"),
    settingInterfaceVoice: $("setting-interface-voice"),
    settingLowPower: $("setting-low-power"),
    settingContext: $("setting-context"),
    settingTheme: $("setting-theme"),
    settingText: $("setting-text"),
    settingsSaveStatus: $("settings-save-status"),
    testMic: $("test-mic"),
    testMicStatus: $("test-mic-status"),
    micLevel: $("mic-level"),
    testSpeaker: $("test-speaker"),
    testSpeakerStatus: $("test-speaker-status"),
    testCamera: $("test-camera"),
    testCameraStatus: $("test-camera-status"),
    settingsClearChats: $("settings-clear-chats"),
    settingsResetLedger: $("settings-reset-ledger"),
    settingsClearReminders: $("settings-clear-reminders"),
    settingsClearExpenses: $("settings-clear-expenses"),
    settingsResetOnboarding: $("settings-reset-onboarding"),
    settingsHealth: $("settings-health"),
    settingsDiagnostics: $("settings-diagnostics"),
    settingsRefreshHealth: $("settings-refresh-health"),
    settingsExportChats: $("settings-export-chats"),
    settingsExportMetrics: $("settings-export-metrics"),
    helpOnboarding: $("help-onboarding"),
    helpSettings: $("help-settings"),
    helpSettings2: $("help-settings-2"),
    helpMetrics: $("help-metrics"),
    helpTitle: $("help-title"),
    onboarding: $("onboarding"),
    onboardingTitle: $("onboarding-title"),
    onboardingStepLabel: $("onboarding-step-label"),
    onboardingBody: $("onboarding-body"),
    onboardingPrev: $("onboarding-prev"),
    onboardingSpeak: $("onboarding-speak"),
    onboardingNext: $("onboarding-next"),
    onboardingSkip: $("onboarding-skip"),
    confirmDialog: $("confirm-dialog"),
    confirmTitle: $("confirm-title"),
    confirmBody: $("confirm-body"),
    confirmCancel: $("confirm-cancel"),
    confirmOk: $("confirm-ok"),
    lastCallMeta: $("last-call-meta"),
    newChat: $("new-chat"),
  };

  const photoButtonLabel = dom.photoButton.querySelector("span");
  const modelElements = new Map(
    Array.from(document.querySelectorAll(".model")).map((el) => [el.dataset.model, el])
  );

  const UI_VERSION = (() => {
    try {
      const script = document.querySelector('script[src*="app.js"]');
      const match = script && script.src.match(/[?&]v=([^&]+)/);
      return match ? match[1] : "dev";
    } catch (err) {
      return "dev";
    }
  })();
  const MODEL_META = ["vision", "asr", "tts", "ocr", "agent"];
  const MAX_FRAME_WAIT = 7000;
  const MAX_SPEECH_QUEUE = 6;
  const VAD_SILENCE_MS = 900;
  const VAD_MAX_MS = 6000;
  const VAD_NO_SPEECH_MS = 7000;
  const VAD_MIN_RMS = 0.004;
  const SILENT_WAV =
    "data:audio/wav;base64,UklGRmQBAABXQVZFZm10IBAAAAABAAEAgD4AAAB9AAACABAAZGF0YUABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==";
  const COP_FMT = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 });
  const fpsFmt = new Intl.NumberFormat("es-CO", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });

  const state = {
    view: "now",
    health: null,
    settingsRevision: 0,
    settings: {
      confidence_threshold: 0.9,
      candidate_threshold: 0.55,
      camera_fps: 6,
      announce_detections: true,
      interface_voice: true,
      context_mode: "off",
      low_power: false,
      theme: "dark",
      text_scale: 1,
    },
    camera: {
      stream: null,
      active: false,
      starting: false,
      paused: false,
      deviceId: "",
      epoch: 0,
      photoBusy: false,
      photoEpoch: 0,
      snapshotUrl: null,
      detections: [],
      inFlight: false,
      sentAt: 0,
      lastFrameAt: 0,
      raf: 0,
      frameCanvas: document.createElement("canvas"),
      lastSceneText: "",
      lastSceneMode: "",
    },
    vision: {
      ws: null,
      open: false,
      epoch: 0,
      attempts: 0,
      reconnectTimer: 0,
      openTimer: 0,
      manualClose: false,
      raf: 0,
    },
    metrics: {
      times: [],
      inference: null,
      liveInference: false,
    },
    speech: {
      queue: [],
      playing: false,
      fetching: false,
      audio: null,
      url: null,
      abort: null,
      epoch: 0,
      lastText: "",
      currentText: "",
      ctx: null,
      source: null,
      element: null,
      unlocked: false,
    },
    asr: {
      phase: "idle",
      ws: null,
      stream: null,
      ctx: null,
      source: null,
      worklet: null,
      sink: null,
      finalTimer: 0,
      finalized: false,
      handsFree: false,
      awaitingWake: false,
      wakeTimer: 0,
      wakeUntil: 0,
      discardFinal: false,
      manualStop: false,
      lastPartial: "",
      startedAt: 0,
      segmentStartedAt: 0,
      handsFreeSince: 0,
      partialCount: 0,
      analyser: null,
      highpass: null,
      vadRaf: 0,
      vadEndTimer: 0,
      vad: {
        noiseFloor: 0.006,
        speech: false,
        speechStartedAt: 0,
        lastVoiceAt: 0,
        listenStartedAt: 0,
        lastResetAt: 0,
        ending: false,
        frames: 0,
        levels: [],
        loudFrames: 0,
      },
    },
    agent: {
      history: [],
      pending: 0,
      chain: Promise.resolve(),
      chatId: null,
      lastChat: null,
      lastAnswer: "",
    },
    count: {
      counting: false,
      total: 0,
      count: 0,
      by_denomination: {},
    },
    reminders: {
      timer: 0,
    },
    chats: {
      items: [],
      selectedId: null,
      query: "",
      loaded: false,
    },
    dashboard: {
      data: null,
      diagnostics: null,
      loading: false,
      timer: 0,
      lastUpdated: 0,
    },
    onboarding: {
      step: 0,
      open: false,
      done: false,
      spoken: false,
    },
    telemetry: {
      queue: [],
      timer: 0,
      started: false,
    },
    micTest: {
      stream: null,
      ctx: null,
      raf: 0,
    },
    confirm: {
      resolve: null,
    },
  };

  let healthTimer = 0;

  /* ---------- utilities ---------- */

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function frameInterval() {
    const fps = state.settings.low_power ? 2 : Number(state.settings.camera_fps) || 6;
    return 1000 / Math.max(2, Math.min(8, fps));
  }

  function wsUrl(path) {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${window.location.host}${path}`;
  }

  function focusElement(element) {
    if (!element || typeof element.focus !== "function") return;
    try {
      element.focus({ preventScroll: true });
    } catch (err) {
      element.focus();
    }
  }

  function formatMs(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    const rounded = number < 10 ? Math.round(number * 10) / 10 : Math.round(number);
    return `${String(rounded).replace(".", ",")} ms`;
  }

  function formatPct(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    const pct = number <= 1 ? number * 100 : number;
    return `${Math.round(pct)} %`;
  }

  function denominationText(value) {
    if (value === null || value === undefined || value === "") return "Billete";
    let numeric = NaN;
    if (typeof value === "number") {
      numeric = value;
    } else {
      const digits = String(value).replace(/\D/g, "");
      if (digits) numeric = Number(digits);
    }
    if (Number.isFinite(numeric) && numeric > 0) {
      return `${COP_FMT.format(numeric)} COP`;
    }
    return String(value);
  }

  function joinEs(items) {
    if (!items.length) return "";
    if (items.length === 1) return items[0];
    return `${items.slice(0, -1).join(", ")} y ${items[items.length - 1]}`;
  }

  let toastTimer = 0;

  function formatClock(epoch) {
    const value = Number(epoch);
    if (!Number.isFinite(value)) return "—";
    return new Intl.DateTimeFormat("es-CO", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(value * 1000));
  }

  function formatDate(epoch) {
    const value = Number(epoch);
    if (!Number.isFinite(value)) return "—";
    return new Intl.DateTimeFormat("es-CO", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(value * 1000));
  }

  function formatDuration(ms) {
    const value = Number(ms);
    if (!Number.isFinite(value)) return "—";
    if (value < 1000) return `${Math.round(value)} ms`;
    return `${(value / 1000).toFixed(1).replace(".", ",")} s`;
  }

  function formatNumber(value) {
    const number = Number(value);
    return Number.isFinite(number) ? COP_FMT.format(number) : "—";
  }

  function formatBytes(value) {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return "—";
    if (number >= 1024 ** 3) return `${(number / 1024 ** 3).toFixed(1).replace(".", ",")} GB`;
    if (number >= 1024 ** 2) return `${Math.round(number / 1024 ** 2)} MB`;
    return `${Math.round(number / 1024)} KB`;
  }

  function setText(element, text) {
    if (element) element.textContent = text == null ? "" : String(text);
  }

  function showToast(text, tone = "ok") {
    if (!dom.toast) return;
    dom.toast.textContent = String(text || "");
    dom.toast.dataset.tone = tone;
    dom.toast.hidden = false;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => {
      dom.toast.hidden = true;
    }, 4200);
  }

  function announce(text, { speak = true, interrupt = false } = {}) {
    const clean = String(text == null ? "" : text).trim();
    if (!clean) return;
    if (dom.liveAnnouncer) {
      dom.liveAnnouncer.textContent = "";
      window.setTimeout(() => {
        dom.liveAnnouncer.textContent = clean;
      }, 30);
    }
    if (speak && state.settings.interface_voice) {
      if (interrupt) haltPlayback({ clearQueue: true });
      enqueueSpeech(clean);
    }
  }

  function track(name, data = {}) {
    if (!name) return;
    state.telemetry.queue.push({ name: String(name), data: data || {}, at: Date.now() });
    if (state.telemetry.queue.length > 60) {
      state.telemetry.queue = state.telemetry.queue.slice(-60);
    }
    if (!state.telemetry.timer) {
      state.telemetry.timer = window.setTimeout(flushTelemetry, 2500);
    }
  }

  function flushTelemetry() {
    state.telemetry.timer = 0;
    const items = state.telemetry.queue.splice(0);
    for (const item of items) {
      const payload = JSON.stringify({ name: item.name, data: item.data });
      try {
        if (navigator.sendBeacon) {
          const sent = navigator.sendBeacon(
            "/api/metrics/event",
            new Blob([payload], { type: "application/json" })
          );
          if (sent) continue;
        }
      } catch (err) {
        /* fall through to fetch */
      }
      fetch("/api/metrics/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      }).catch(() => {});
    }
  }

  function setGlobalStatus(text) {
    setText(dom.globalStatus, text);
  }

  function viewSummary(name = state.view) {
    if (name === "chats") {
      const total = state.chats.items.length;
      return `Estás en Chats. Hay ${total} ${total === 1 ? "llamada" : "llamadas"} guardadas. Cada llamada al agente está en un chat aparte. Puedes buscar, abrir, repetir o exportar.`;
    }
    if (name === "metrics") {
      const data = state.dashboard.data;
      const calls = data && data.totals ? data.totals.agent_calls : 0;
      return `Estás en Métricas. ${calls} llamadas al agente registradas. Aquí ves el modelo, la interfaz y la mecánica de manos libres. Puedes ejecutar el autodiagnóstico y exportar los datos.`;
    }
    if (name === "settings") {
      const threshold = Math.round(Number(state.settings.confidence_threshold || 0.9) * 100);
      return `Estás en Ajustes. El umbral de confianza está en ${threshold} por ciento. Puedes cambiar la voz, la cámara, el tamaño del texto y probar el micrófono, la voz y la cámara.`;
    }
    if (name === "help") {
      return "Estás en Ayuda. La guía explica cómo activar manos libres, encender la cámara, contar billetes y usar las órdenes de voz. También puedes abrir la guía hablada.";
    }
    const camera = state.camera.active ? "La cámara está encendida." : "La cámara está apagada.";
    const hands = state.asr.handsFree ? "Manos libres está activo." : "Manos libres está desactivado.";
    return `Estás en Ahora. ${camera} ${hands} Pulsa el botón Manos libres y habla, o escribe tu pregunta abajo.`;
  }

  function openView(name, { focus = true, speak = false } = {}) {
    const target = dom.views[name] ? name : "now";
    state.view = target;
    for (const [key, view] of Object.entries(dom.views)) {
      if (view) view.hidden = key !== target;
    }
    for (const tab of dom.tabs) {
      const selected = tab.dataset.view === target;
      tab.setAttribute("aria-selected", selected ? "true" : "false");
      tab.tabIndex = selected ? 0 : -1;
    }
    if (target === "chats") loadChats();
    if (target === "metrics") loadMetrics(true);
    if (target === "settings") loadSettingsPanel();
    if (target === "help" && dom.helpTitle) focusElement(dom.helpTitle);
    track("view_open", { view: target });
    if (focus) {
      try {
        window.scrollTo({ top: 0, left: 0, behavior: "auto" });
      } catch (err) {
        window.scrollTo(0, 0);
      }
      const view = dom.views[target];
      const heading = view ? view.querySelector("h1, h2") : null;
      if (heading) {
        heading.setAttribute("tabindex", "-1");
        focusElement(heading);
      }
    }
    if (speak) announce(viewSummary(target));
    if (window.location.hash.slice(1) !== target) {
      try {
        history.replaceState(null, "", `#${target}`);
      } catch (err) {
        /* embedded browsers may reject history changes */
      }
    }
  }

  function openConfirm(title, body, okLabel = "Sí, continuar") {
    if (!dom.confirmDialog || typeof dom.confirmDialog.showModal !== "function") {
      return Promise.resolve(window.confirm(`${title}\n\n${body}`));
    }
    setText(dom.confirmTitle, title);
    setText(dom.confirmBody, body);
    setText(dom.confirmOk, okLabel);
    try {
      dom.confirmDialog.showModal();
    } catch (err) {
      return Promise.resolve(window.confirm(`${title}\n\n${body}`));
    }
    focusElement(dom.confirmCancel);
    return new Promise((resolve) => {
      state.confirm.resolve = resolve;
    });
  }

  function resolveConfirm(value) {
    const resolve = state.confirm.resolve;
    state.confirm.resolve = null;
    if (dom.confirmDialog && dom.confirmDialog.open) dom.confirmDialog.close();
    if (resolve) resolve(value);
  }

  function renderCount(data) {
    if (!data) return;
    const by = data.by_denomination && typeof data.by_denomination === "object"
      ? data.by_denomination
      : {};
    state.count = {
      counting: Boolean(data.counting),
      total: Number(data.total) || 0,
      count: Number(data.count) || 0,
      by_denomination: by,
    };
    dom.countTotal.textContent = `${COP_FMT.format(state.count.total)} COP`;
    dom.countState.textContent = state.count.counting ? "Activo" : "Inactivo";
    dom.countState.dataset.state = state.count.counting ? "active" : "idle";
    dom.countToggle.textContent = state.count.counting ? "Terminar conteo" : "Empezar a contar";
    dom.countToggle.setAttribute("aria-pressed", state.count.counting ? "true" : "false");
    dom.countUndo.disabled = state.count.count === 0;
    dom.countReset.disabled = state.count.count === 0;
    if (dom.countAdd) dom.countAdd.disabled = !state.count.counting;
    const parts = Object.entries(by)
      .sort((a, b) => Number(b[0]) - Number(a[0]))
      .map(([value, amount]) => `${amount} de ${denominationText(Number(value))}`);
    dom.countDetail.textContent = parts.length
      ? parts.join(" · ")
      : "Sin billetes contados.";
  }

  async function refreshLedger() {
    try {
      const response = await fetchWithTimeout("/api/ledger", { cache: "no-store" }, 4000);
      if (response.ok) renderCount(await response.json());
    } catch (err) {
      /* the panel keeps its last known value */
    }
  }

  async function changeLedger(path) {
    try {
      const response = await fetchWithTimeout(
        `/api/ledger/${path}`,
        { method: "POST" },
        5000
      );
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      renderCount(await response.json());
      return true;
    } catch (err) {
      addTurn("system", "No pude actualizar el conteo. Revisa el servidor local.");
      enqueueSpeech("No pude actualizar el conteo. Revisa el servidor local.");
      return false;
    }
  }

  function countSummary() {
    if (!state.count.count) return "Todavía no has contado billetes.";
    return `Llevas ${COP_FMT.format(state.count.total)} pesos en ${state.count.count} billetes.`;
  }

  async function toggleCount() {
    const starting = !state.count.counting;
    const ok = await changeLedger(starting ? "start" : "stop");
    if (!ok) return;
    const text = starting
      ? "Modo conteo activado. Conteo en cero. Muestra un billete a la vez."
      : `Conteo terminado. ${countSummary()}`;
    addTurn("assistant", text);
    enqueueSpeech(text);
  }

  async function countCurrentBill() {
    if (!state.count.counting) {
      const message = "Primero activa el modo contar. Pulsa B o di empieza a contar.";
      setListenStatus(message, "warn");
      enqueueSpeech(message);
      return;
    }
    try {
      const response = await fetchWithTimeout(
        "/api/ledger/count",
        { method: "POST" },
        6000
      );
      let data = null;
      try {
        data = await response.json();
      } catch (err) {
        data = null;
      }
      if (!response.ok) {
        const message =
          data && data.detail
            ? String(data.detail)
            : "No pude contar ese billete. Acércalo y vuelve a intentar.";
        setListenStatus(message, "warn");
        enqueueSpeech(message);
        return;
      }
      renderCount(data);
      const text = `Conté ${denominationText(data.added)}. ${countSummary()}`;
      addTurn("assistant", text);
      enqueueSpeech(text);
      track("count_manual", { denomination: data.added });
    } catch (err) {
      const message = "No pude contar el billete. Revisa el servidor local.";
      setListenStatus(message, "error");
      enqueueSpeech(message);
    }
  }

  async function undoCount() {
    if (!state.count.count) return;
    const ok = await changeLedger("undo");
    if (!ok) return;
    const text = `Quité el último billete. ${countSummary()}`;
    addTurn("assistant", text);
    enqueueSpeech(text);
  }

  async function resetCount() {
    const ok = await changeLedger("reset");
    if (!ok) return;
    const text = "Conteo reiniciado. Llevas cero pesos.";
    addTurn("assistant", text);
    enqueueSpeech(text);
  }

  async function pollReminders() {
    try {
      const response = await fetchWithTimeout("/api/reminders/due", { cache: "no-store" }, 4000);
      if (response.ok) {
        const data = await response.json();
        for (const item of (data && data.reminders) || []) {
          const kind = item.kind === "alarma" ? "Alarma" : item.kind === "temporizador" ? "Temporizador" : "Recordatorio";
          const body = String(item.text || "").trim();
          const done = kind === "Alarma" ? "Alarma cumplida." : kind === "Temporizador" ? "Temporizador cumplido." : "Recordatorio cumplido.";
          const text = body && body.toLowerCase() !== kind.toLowerCase()
            ? `${kind}: ${body}`
            : done;
          addTurn("system", text);
          enqueueSpeech(text);
        }
      }
    } catch (err) {
      /* offline: try again on the next tick */
    } finally {
      state.reminders.timer = window.setTimeout(pollReminders, 5000);
    }
  }

  function cameraError(code, message) {
    const err = new Error(message);
    err.code = code;
    return err;
  }

  function photoError(message) {
    const err = new Error(message);
    err.code = "photo";
    err.userMessage = message;
    return err;
  }

  function asrError(code, message) {
    const err = new Error(message);
    err.code = code;
    return err;
  }

  // Chrome can keep getUserMedia pending for a long time when the permission
  // prompt is ignored. Cap the wait so the interface can explain what to do.
  function getUserMediaWithTimeout(constraints, { code, message, timeout = 15000 }) {
    let settled = false;
    return new Promise((resolve, reject) => {
      const timer = window.setTimeout(() => {
        if (settled) return;
        settled = true;
        reject(cameraError(code, message));
      }, timeout);
      navigator.mediaDevices.getUserMedia(constraints).then(
        (stream) => {
          if (settled) {
            for (const track of stream.getTracks()) {
              try {
                track.stop();
              } catch (err) {
                /* the late stream is discarded either way */
              }
            }
            return;
          }
          settled = true;
          window.clearTimeout(timer);
          resolve(stream);
        },
        (err) => {
          if (settled) return;
          settled = true;
          window.clearTimeout(timer);
          reject(err);
        }
      );
    });
  }

  async function permissionState(name) {
    try {
      if (!navigator.permissions || typeof navigator.permissions.query !== "function") {
        return "unknown";
      }
      const status = await navigator.permissions.query({ name });
      return status && status.state ? status.state : "unknown";
    } catch (err) {
      return "unknown";
    }
  }

  function agentError(code, message) {
    const err = new Error(message);
    err.code = code;
    return err;
  }

  async function fetchWithTimeout(url, options = {}, timeout = 15000) {
    const controller = new AbortController();
    const external = options.signal;
    const abortFromExternal = () => controller.abort();
    if (external) {
      if (external.aborted) controller.abort();
      else external.addEventListener("abort", abortFromExternal, { once: true });
    }
    const timer = window.setTimeout(() => controller.abort(), timeout);
    try {
      return await fetch(url, { ...options, signal: controller.signal });
    } finally {
      window.clearTimeout(timer);
      if (external) external.removeEventListener("abort", abortFromExternal);
    }
  }

  function ensureSecureContext() {
    if (window.isSecureContext) return;
    throw cameraError(
      "insecure",
      "Los navegadores solo permiten cámara y micrófono en localhost o con HTTPS."
    );
  }

  /* ---------- health ---------- */

  async function refreshHealth() {
    window.clearTimeout(healthTimer);
    try {
      const response = await fetchWithTimeout("/api/health", { cache: "no-store" }, 5000);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      state.health = data;
      renderModels(data);
      if (data && data.vision && state.settingsRevision === 0) {
        state.settings.confidence_threshold = Number(data.vision.threshold) || state.settings.confidence_threshold;
        state.settings.camera_fps = Number(data.vision.camera_fps) || state.settings.camera_fps;
        state.settings.announce_detections = data.vision.announce !== false;
      }
      setThreshold(data && data.vision ? data.vision.threshold : undefined);
      const baseline = data && data.vision ? Number(data.vision.inference_ms) : NaN;
      if (Number.isFinite(baseline) && !state.metrics.liveInference) {
        setMetricMs(baseline, false);
      }
      if (state.view === "settings") syncSettingsControls();
    } catch (err) {
      state.health = null;
      renderModels(null);
      setGlobalStatus("Sin conexión con el servidor local");
    } finally {
      healthTimer = window.setTimeout(refreshHealth, 30000);
    }
  }

  function renderModels(health) {
    let ready = 0;
    for (const key of MODEL_META) {
      const element = modelElements.get(key);
      if (!element) continue;
      const stateText = element.querySelector(".model__state-text");
      if (!stateText) continue;
      if (!health) {
        element.dataset.state = "unknown";
        stateText.textContent = "Sin datos";
        continue;
      }
      const isReady = Boolean(health[key] && health[key].ready);
      element.dataset.state = isReady ? "ready" : "down";
      stateText.textContent = isReady ? "Listo" : "No disponible";
      if (isReady) ready += 1;
    }
    const summary = health
      ? `${ready} de ${MODEL_META.length} modelos listos.`
      : "No pude consultar el estado de los modelos.";
    if (dom.modelsSummary.textContent !== summary) {
      dom.modelsSummary.textContent = summary;
    }
    if (!health) {
      setGlobalStatus("Sin conexión con el servidor local");
    } else if (ready === MODEL_META.length) {
      setGlobalStatus(`Sistema listo · ${ready} de ${MODEL_META.length} modelos`);
    } else {
      setGlobalStatus(`Sistema parcial · ${ready} de ${MODEL_META.length} modelos`);
    }
  }

  function setThreshold(value) {
    let pct = 90;
    const number = Number(value);
    if (Number.isFinite(number) && number > 0) {
      pct = number <= 1 ? number * 100 : number;
    }
    dom.metricThreshold.textContent = `${Math.round(pct)} %`;
    if (dom.thresholdInline) dom.thresholdInline.textContent = `${Math.round(pct)} %`;
  }

  /* ---------- scene and metrics ---------- */

  function setScene(text, mode = "idle") {
    const clean = String(text == null ? "" : text);
    if (clean === state.camera.lastSceneText && mode === state.camera.lastSceneMode) return;
    state.camera.lastSceneText = clean;
    state.camera.lastSceneMode = mode;
    dom.sceneText.textContent = clean;
    dom.sceneStatus.dataset.state = mode;
  }

  function setMetricMs(value, live) {
    const number = Number(value);
    if (!Number.isFinite(number)) {
      dom.metricMs.textContent = "—";
      return;
    }
    state.metrics.inference = number;
    if (live) state.metrics.liveInference = true;
    dom.metricMs.textContent = formatMs(number);
  }

  function setMetricFps(value) {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) {
      dom.metricFps.textContent = "—";
      return;
    }
    dom.metricFps.textContent = `${fpsFmt.format(number)} fps`;
  }

  function resetMetrics() {
    state.metrics.times.length = 0;
    state.metrics.inference = null;
    state.metrics.liveInference = false;
    dom.metricMs.textContent = "—";
    dom.metricFps.textContent = "—";
  }

  function recordFrameTime() {
    const now = performance.now();
    const times = state.metrics.times;
    times.push(now);
    while (times.length > 1 && now - times[0] > 3000) times.shift();
    if (times.length >= 2) {
      const span = (times[times.length - 1] - times[0]) / 1000;
      if (span > 0) setMetricFps((times.length - 1) / span);
    }
  }

  /* ---------- camera surface ---------- */

  function setStageRatio(width, height) {
    const w = Number(width);
    const h = Number(height);
    if (!(w > 0 && h > 0)) return;
    dom.stage.style.setProperty("--ar", (w / h).toFixed(6));
  }

  function syncCanvas(width, height) {
    const w = Math.max(1, Math.round(Number(width) || 0));
    const h = Math.max(1, Math.round(Number(height) || 0));
    if (dom.overlay.width !== w) dom.overlay.width = w;
    if (dom.overlay.height !== h) dom.overlay.height = h;
    clearOverlay();
    if (state.camera.detections.length && w > 1 && h > 1) {
      drawDetections(state.camera.detections);
    }
  }

  function clearOverlay() {
    const ctx = dom.overlay.getContext("2d");
    if (ctx) ctx.clearRect(0, 0, dom.overlay.width, dom.overlay.height);
  }

  function showBadge(text, kind) {
    dom.viewBadgeText.textContent = text;
    dom.viewBadge.dataset.state = kind;
    dom.viewBadge.hidden = false;
  }

  function hideBadge() {
    dom.viewBadge.hidden = true;
  }

  function showCameraIdle({ title, copy, button }) {
    dom.cameraEmpty.hidden = false;
    dom.cameraEmptyTitle.textContent = title;
    dom.cameraEmptyCopy.textContent = copy;
    dom.cameraStartLabel.textContent = button;
    dom.cameraStart.disabled = false;
    hideBadge();
    updateCameraButtons();
  }

  function showCameraStarting() {
    if (!state.camera.snapshotUrl) {
      dom.cameraEmpty.hidden = false;
      dom.cameraEmptyTitle.textContent = "Abriendo la cámara…";
      dom.cameraEmptyCopy.textContent = "Acepta el permiso del navegador.";
      dom.cameraStartLabel.textContent = "Abriendo…";
      hideBadge();
    }
    updateCameraButtons();
  }

  function clearCameraError() {
    dom.cameraError.hidden = true;
  }

  function describeCameraError(err) {
    const code = err && typeof err.code === "string" ? err.code : "";
    if (code === "insecure") {
      return {
        title: "La cámara necesita una conexión segura",
        short: "Abre la página en localhost o con HTTPS.",
        message:
          "Los navegadores solo permiten usar la cámara en localhost o con HTTPS. Abre esta página en http://localhost o en una dirección segura.",
      };
    }
    if (code === "unsupported") {
      return {
        title: "Este navegador no puede abrir la cámara",
        short: "Prueba con un navegador actualizado.",
        message:
          "Este navegador no ofrece acceso a la cámara. Prueba con Chrome, Edge, Firefox o Safari actualizados.",
      };
    }
    if (code === "play" || code === "video") {
      return {
        title: "La cámara no entregó imagen",
        short: "Vuelve a intentar.",
        message:
          "La cámara se abrió, pero el navegador no pudo mostrar el video. Cierra otras aplicaciones que usen la cámara y vuelve a intentar.",
      };
    }
    if (code === "blocked") {
      return {
        title: "El navegador bloqueó la cámara",
        short: "Permite la cámara desde el candado del navegador.",
        message:
          "Esta página tiene la cámara bloqueada. Pulsa el candado de la barra de direcciones, permite la cámara y vuelve a intentar.",
      };
    }
    if (code === "permission-timeout") {
      return {
        title: "No recibí permiso para la cámara",
        short: "Revisa el aviso del navegador y vuelve a intentar.",
        message:
          "El navegador no respondió al permiso de la cámara. Mira el aviso de la barra de direcciones, permite la cámara y pulsa Intentar de nuevo.",
      };
    }
    if (code === "photo") {
      return {
        title: "No pude analizar la foto",
        short: "Prueba con otra imagen.",
        message:
          (err && err.userMessage) ||
          "No pude analizar la foto. Revisa que el servidor de visión esté activo y prueba con otra imagen.",
      };
    }

    const name = err && err.name ? err.name : "";
    if (
      name === "NotAllowedError" ||
      name === "PermissionDeniedError" ||
      name === "SecurityError"
    ) {
      return {
        title: "El navegador bloqueó la cámara",
        short: "Permite la cámara desde el candado del navegador.",
        message:
          "El navegador no tiene permiso para usar la cámara. Abre el candado de la barra de direcciones, permite la cámara y vuelve a intentar.",
      };
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError") {
      return {
        title: "No encontré una cámara",
        short: "Conecta una cámara y vuelve a intentar.",
        message:
          "No hay una cámara conectada o disponible. Conecta una cámara y vuelve a intentar.",
      };
    }
    if (name === "NotReadableError" || name === "TrackStartError") {
      return {
        title: "La cámara está ocupada",
        short: "Cierra la otra aplicación que usa la cámara.",
        message:
          "Otra aplicación está usando la cámara. Ciérrala y vuelve a intentar.",
      };
    }
    if (name === "OverconstrainedError" || name === "ConstraintNotSatisfiedError") {
      return {
        title: "La cámara no acepta esta configuración",
        short: "Vuelve a intentar o usa otra cámara.",
        message:
          "La cámara no admite la resolución solicitada. Vuelve a intentar o conecta otra cámara.",
      };
    }
    if (name === "NotSupportedError") {
      return {
        title: "Este navegador no puede abrir la cámara",
        short: "Prueba con un navegador actualizado.",
        message:
          "Este navegador no puede abrir la cámara. Prueba con Chrome, Edge, Firefox o Safari actualizados.",
      };
    }
    return {
      title: "No pude abrir la cámara",
      short: "Revisa el mensaje de abajo y vuelve a intentar.",
      message:
        "Ocurrió un problema inesperado al abrir la cámara. Revisa que no esté en uso y vuelve a intentar.",
    };
  }

  function showCameraError(err) {
    const info = describeCameraError(err);
    dom.cameraErrorTitle.textContent = info.title;
    dom.cameraErrorText.textContent = info.message;
    dom.cameraError.hidden = false;
    announce(`${info.title}. ${info.short}`);
    track("camera_error", { code: err && err.code, message: info.message });
    const isPhoto = err && err.code === "photo";
    if (!state.camera.snapshotUrl && !isPhoto) {
      dom.cameraEmpty.hidden = false;
      dom.cameraEmptyTitle.textContent = "La cámara no está activa";
      dom.cameraEmptyCopy.textContent = info.short;
      dom.cameraStartLabel.textContent = "Intentar de nuevo";
      dom.cameraStart.disabled = false;
      hideBadge();
    }
    updateCameraButtons();
  }

  function updateCameraButtons() {
    const busy = state.camera.starting || state.camera.photoBusy;
    const live = state.camera.active;
    const hasPhoto = Boolean(state.camera.snapshotUrl);

    dom.cameraToggle.hidden = !(live || hasPhoto);
    dom.cameraToggle.disabled = busy;
    if (state.camera.starting) dom.cameraToggle.textContent = "Abriendo…";
    else if (state.camera.photoBusy) dom.cameraToggle.textContent = "Analizando…";
    else dom.cameraToggle.textContent = live ? "Detener cámara" : "Iniciar cámara";

    dom.photoButton.disabled = busy;
    dom.photoButton.setAttribute("aria-busy", busy ? "true" : "false");
    if (photoButtonLabel) {
      photoButtonLabel.textContent = state.camera.photoBusy ? "Analizando…" : "Usar una foto";
    }

    dom.cameraStart.disabled =
      state.camera.starting || (state.camera.photoBusy && !state.camera.snapshotUrl);
  }

  function stopCameraTracks() {
    const stream = state.camera.stream;
    state.camera.stream = null;
    if (!stream) return;
    for (const track of stream.getTracks()) {
      try {
        track.stop();
      } catch (err) {
        /* already stopped */
      }
    }
  }

  function waitForVideo(video) {
    if (video.readyState >= 1 && video.videoWidth > 0) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const timer = window.setTimeout(() => {
        cleanup();
        reject(cameraError("video", "La cámara no entregó imagen."));
      }, 8000);

      function cleanup() {
        window.clearTimeout(timer);
        video.removeEventListener("loadedmetadata", onLoaded);
        video.removeEventListener("error", onError);
      }

      function onLoaded() {
        if (video.videoWidth > 0) {
          cleanup();
          resolve();
        }
      }

      function onError() {
        cleanup();
        reject(cameraError("video", "La cámara no entregó imagen."));
      }

      video.addEventListener("loadedmetadata", onLoaded);
      video.addEventListener("error", onError);
    });
  }

  async function startCamera() {
    if (state.camera.active || state.camera.starting || state.camera.photoBusy) return;

    state.camera.starting = true;
    const session = ++state.camera.epoch;
    state.camera.photoEpoch += 1;
    clearCameraError();
    showCameraStarting();
    setScene("Abriendo la cámara…", "pending");

    try {
      ensureSecureContext();
      if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
        throw cameraError("unsupported", "Este navegador no puede abrir la cámara.");
      }

      let stream;
      try {
        if ((await permissionState("camera")) === "denied") {
          throw cameraError("blocked", "La cámara está bloqueada para esta página.");
        }
        stream = await getUserMediaWithTimeout(
          {
            video: {
              width: { ideal: 1280 },
              height: { ideal: 720 },
              facingMode: "environment",
            },
            audio: false,
          },
          {
            code: "permission-timeout",
            message: "El navegador no respondió al permiso de la cámara.",
          }
        );
      } catch (err) {
        if (
          err &&
          (err.name === "OverconstrainedError" || err.name === "ConstraintNotSatisfiedError")
        ) {
          stream = await getUserMediaWithTimeout(
            {
              video: {
                width: { ideal: 1280 },
                height: { ideal: 720 },
              },
              audio: false,
            },
            {
              code: "permission-timeout",
              message: "El navegador no respondió al permiso de la cámara.",
            }
          );
        } else {
          throw err;
        }
      }

      if (session !== state.camera.epoch || !state.camera.starting) {
        for (const track of stream.getTracks()) track.stop();
        return;
      }

      state.camera.stream = stream;
      dom.video.srcObject = stream;
      await waitForVideo(dom.video);

      if (session !== state.camera.epoch || !state.camera.starting) {
        stopCameraTracks();
        return;
      }

      try {
        await dom.video.play();
      } catch (err) {
        throw cameraError("play", "El navegador no pudo mostrar la cámara.");
      }

      if (session !== state.camera.epoch || !state.camera.starting) {
        stopCameraTracks();
        return;
      }

      state.camera.active = true;
      state.camera.starting = false;
      state.camera.paused = false;
      state.camera.inFlight = false;
      state.camera.lastFrameAt = 0;
      state.camera.detections = [];

      clearSnapshot();
      dom.video.hidden = false;
      dom.cameraEmpty.hidden = true;
      setStageRatio(dom.video.videoWidth, dom.video.videoHeight);
      syncCanvas(dom.video.videoWidth, dom.video.videoHeight);
      showBadge("En vivo", "live");
      setScene("Buscando billetes…", "live");
      resetMetrics();
      clearCameraError();
      updateCameraButtons();
      connectVision();
      if (state.asr.phase !== "idle") pauseVisionForListening();
      track("camera_start", {});
      focusElement(dom.cameraToggle);
    } catch (err) {
      if (session !== state.camera.epoch) {
        stopCameraTracks();
        return;
      }
      state.camera.starting = false;
      state.camera.active = false;
      stopCameraTracks();
      try {
        dom.video.pause();
      } catch (pauseErr) {
        /* no video yet */
      }
      dom.video.srcObject = null;
      if (!state.camera.snapshotUrl) dom.video.hidden = false;
      updateCameraButtons();
      showCameraError(err);
      setScene("No pude abrir la cámara.", "error");
      if (state.camera.snapshotUrl) focusElement(dom.cameraToggle);
      else focusElement(dom.cameraStart);
    }
  }

  function stopCamera({ focusStart = true } = {}) {
    const hadPhoto = Boolean(state.camera.snapshotUrl);
    if (state.camera.photoBusy) state.camera.photoEpoch += 1;
    state.camera.epoch += 1;
    state.camera.active = false;
    state.camera.starting = false;
    state.camera.paused = false;
    state.camera.inFlight = false;
    state.camera.photoBusy = false;
    state.camera.detections = [];
    closeVision();
    stopCameraTracks();
    track("camera_stop", {});
    try {
      dom.video.pause();
    } catch (err) {
      /* no video */
    }
    dom.video.srcObject = null;
    dom.video.hidden = hadPhoto;
    clearOverlay();
    dom.overlay.width = 1;
    dom.overlay.height = 1;
    resetMetrics();
    dom.visionRetry.hidden = true;
    clearCameraError();
    state.camera.lastFrameAt = 0;

    if (hadPhoto) {
      showBadge("Foto", "photo");
      setScene("Foto en pantalla. La cámara está apagada.", "idle");
      updateCameraButtons();
    } else {
      hideBadge();
      setStageRatio(1280, 720);
      showCameraIdle({
        title: "La cámara está apagada",
        copy: "Enciéndela para reconocer billetes y leer texto.",
        button: "Iniciar cámara",
      });
      setScene("Cámara apagada. Pulsa Iniciar cámara.", "idle");
    }

    updateCameraButtons();
    if (focusStart) focusElement(hadPhoto ? dom.cameraToggle : dom.cameraStart);
  }

  function onVideoResize() {
    if (!state.camera.active) return;
    const width = dom.video.videoWidth;
    const height = dom.video.videoHeight;
    if (!width || !height) return;
    setStageRatio(width, height);
    syncCanvas(width, height);
  }

  /* ---------- drawing ---------- */

  function normalizeDetection(raw) {
    if (!raw || !Array.isArray(raw.box) || raw.box.length < 4) return null;
    const nums = raw.box.slice(0, 4).map(Number);
    if (!nums.every(Number.isFinite)) return null;
    const x1 = Math.min(clamp(nums[0], 0, 1), clamp(nums[2], 0, 1));
    const y1 = Math.min(clamp(nums[1], 0, 1), clamp(nums[3], 0, 1));
    const x2 = Math.max(clamp(nums[0], 0, 1), clamp(nums[2], 0, 1));
    const y2 = Math.max(clamp(nums[1], 0, 1), clamp(nums[3], 0, 1));
    if (x2 - x1 < 0.001 || y2 - y1 < 0.001) return null;
    const confidence = Number(raw.confidence);
    return {
      class_id: raw.class_id,
      denomination: raw.denomination,
      confidence: Number.isFinite(confidence) ? confidence : null,
      box: [x1, y1, x2, y2],
    };
  }

  function drawDetections(detections) {
    const canvas = dom.overlay;
    const width = canvas.width;
    const height = canvas.height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, width, height);
    if (!detections.length || width <= 1 || height <= 1) return;

    const displayWidth = Math.max(1, dom.stage.clientWidth || width);
    const cssScale = width / displayWidth;
    const line = Math.max(2, Math.round(4 * cssScale));
    const lineMid = Math.max(line + 1, Math.round(6 * cssScale));
    const lineOuter = Math.max(lineMid + 1, Math.round(8 * cssScale));
    const fontSize = Math.max(6, Math.round(18 * cssScale));
    const pad = Math.max(2, Math.round(8 * cssScale));
    const bar = Math.max(2, Math.round(5 * cssScale));

    ctx.lineJoin = "miter";
    ctx.lineCap = "butt";
    ctx.font = `600 ${fontSize}px "Plex Sans", system-ui, sans-serif`;
    ctx.textBaseline = "middle";
    ctx.textAlign = "left";

    // The "Foto"/"En vivo" badge floats over the stage; keep chips clear of it.
    const stageRect = dom.stage.getBoundingClientRect();
    const badge = dom.viewBadge && !dom.viewBadge.hidden ? dom.viewBadge.getBoundingClientRect() : null;
    const badgeBox = badge
      ? {
          left: (badge.left - stageRect.left) * cssScale,
          top: (badge.top - stageRect.top) * cssScale,
          right: (badge.right - stageRect.left) * cssScale,
          bottom: (badge.bottom - stageRect.top) * cssScale,
        }
      : null;

    for (const det of detections) {
      const [x1, y1, x2, y2] = det.box;
      const left = Math.round(x1 * width);
      const top = Math.round(y1 * height);
      const boxW = Math.max(1, Math.round((x2 - x1) * width));
      const boxH = Math.max(1, Math.round((y2 - y1) * height));

      ctx.lineWidth = lineOuter;
      ctx.strokeStyle = "#090b0e";
      ctx.strokeRect(left, top, boxW, boxH);

      ctx.lineWidth = lineMid;
      ctx.strokeStyle = "#f7f3e8";
      ctx.strokeRect(left, top, boxW, boxH);

      ctx.lineWidth = line;
      ctx.strokeStyle = "#1f45c8";
      ctx.strokeRect(left, top, boxW, boxH);

      const label = `${denominationText(det.denomination)} · ${formatPct(det.confidence)}`;
      const textWidth = ctx.measureText(label).width;
      const chipW = Math.min(width, Math.ceil(textWidth + pad * 2 + bar));
      const chipH = Math.ceil(fontSize + pad * 1.6);
      let chipX = left;
      if (chipX + chipW > width) chipX = Math.max(0, width - chipW);
      let chipY = top - chipH - Math.round(line / 2) - 4;
      if (chipY < 0) chipY = top + Math.round(line / 2) + 4;
      if (chipY + chipH > height) chipY = Math.max(0, height - chipH);
      if (
        badgeBox &&
        chipX < badgeBox.right + pad &&
        chipX + chipW > badgeBox.left - pad &&
        chipY < badgeBox.bottom + pad &&
        chipY + chipH > badgeBox.top - pad
      ) {
        const below = Math.ceil(badgeBox.bottom + pad);
        if (below + chipH <= height) chipY = below;
      }

      ctx.fillStyle = "#101215";
      ctx.fillRect(chipX, chipY, chipW, chipH);
      ctx.fillStyle = "#1f45c8";
      ctx.fillRect(chipX, chipY, bar, chipH);
      ctx.fillStyle = "#f7f3e8";
      ctx.fillText(label, chipX + bar + pad, chipY + chipH / 2);
    }
  }

  function updateSceneFromDetections(detections, fromPhoto, candidates = []) {
    if (!detections.length) {
      setScene(
        fromPhoto
          ? candidates.length
            ? "Veo un posible billete en la foto, pero sin confianza suficiente."
            : "No veo billetes en la foto."
          : candidates.length
            ? "Veo un posible billete, pero no con suficiente confianza. Acércalo o mejora la luz."
            : "No veo billetes. Acércalos y procura buena luz.",
        "empty"
      );
      return;
    }

    const names = detections.map((det) => denominationText(det.denomination));
    const unique = Array.from(new Set(names));
    const prefix = fromPhoto ? "En la foto veo" : "Veo";

    if (detections.length === 1) {
      setScene(`${prefix} ${names[0]}.`, "single");
      return;
    }

    setScene(
      `${prefix} ${detections.length} billetes: ${joinEs(unique)}. Muestra uno a la vez.`,
      "multiple"
    );
  }

  function handleVisionResult(data, { fromPhoto = false } = {}) {
    if (!fromPhoto && (!state.camera.active || state.camera.paused)) return;
    if (!data || !Array.isArray(data.detections)) return;

    const detections = data.detections.map(normalizeDetection).filter(Boolean);
    const candidates = Array.isArray(data.candidates)
      ? data.candidates.map(normalizeDetection).filter(Boolean)
      : [];
    state.camera.detections = detections;
    if (data && data.count) renderCount(data.count);

    const inference =
      data && data.inference_ms !== null && data.inference_ms !== undefined
        ? Number(data.inference_ms)
        : NaN;
    if (fromPhoto) {
      if (Number.isFinite(inference)) setMetricMs(inference, true);
      setMetricFps(null);
    } else {
      recordFrameTime();
      if (Number.isFinite(inference)) setMetricMs(inference, true);
    }

    drawDetections(detections);
    updateSceneFromDetections(detections, fromPhoto, candidates);

    const announcement = data && data.announcement;
    const text =
      typeof announcement === "string"
        ? announcement
        : announcement && announcement.text
          ? announcement.text
          : "";
    if (String(text).trim()) enqueueSpeech(String(text).trim());
  }

  /* ---------- vision socket ---------- */

  function clearVisionOpenTimer() {
    if (state.vision.openTimer) {
      window.clearTimeout(state.vision.openTimer);
      state.vision.openTimer = 0;
    }
  }

  function connectVision() {
    if (!state.camera.active || state.vision.ws) return;

    state.vision.manualClose = false;
    const epoch = ++state.vision.epoch;
    let ws;
    try {
      ws = new WebSocket(wsUrl("/ws/vision"));
    } catch (err) {
      scheduleVisionReconnect();
      return;
    }

    state.vision.ws = ws;
    ws.binaryType = "arraybuffer";
    clearVisionOpenTimer();
    state.vision.openTimer = window.setTimeout(() => {
      if (state.vision.ws === ws && !state.vision.open) {
        try {
          ws.close();
        } catch (err) {
          /* noop */
        }
      }
    }, 8000);

    ws.onopen = () => {
      if (epoch !== state.vision.epoch) {
        try {
          ws.close();
        } catch (err) {
          /* noop */
        }
        return;
      }
      clearVisionOpenTimer();
      state.vision.open = true;
      state.vision.attempts = 0;
      state.camera.lastFrameAt = 0;
      dom.visionRetry.hidden = true;
      if (!state.camera.paused) setScene("Buscando billetes…", "live");
      startVisionLoop();
    };

    ws.onmessage = (event) => {
      if (epoch !== state.vision.epoch) return;
      state.camera.inFlight = false;
      if (state.camera.paused) return;
      let data;
      try {
        data = JSON.parse(event.data);
      } catch (err) {
        return;
      }
      handleVisionResult(data, { fromPhoto: false });
    };

    ws.onclose = () => {
      if (epoch !== state.vision.epoch) return;
      clearVisionOpenTimer();
      state.vision.open = false;
      state.vision.ws = null;
      state.camera.inFlight = false;
      stopVisionLoop();
      if (state.camera.active && !state.vision.manualClose) {
        scheduleVisionReconnect();
      }
    };

    ws.onerror = () => {
      /* onclose takes care of recovery */
    };
  }

  function scheduleVisionReconnect() {
    if (state.vision.manualClose || state.vision.reconnectTimer) return;
    if (state.vision.attempts >= 4) {
      if (!state.camera.paused) {
        setScene("No puedo analizar la imagen. Pulsa Reintentar detección.", "error");
      }
      dom.visionRetry.hidden = !state.camera.active;
      return;
    }

    state.vision.attempts += 1;
    dom.visionRetry.hidden = true;
    const delay = Math.min(8000, 1200 * state.vision.attempts);
    if (!state.camera.paused) {
      setScene("Se perdió la conexión de visión. Reintentando…", "pending");
    }
    state.vision.reconnectTimer = window.setTimeout(() => {
      state.vision.reconnectTimer = 0;
      if (state.camera.active) connectVision();
    }, delay);
  }

  function retryVision() {
    if (!state.camera.active) return;
    state.vision.attempts = 0;
    dom.visionRetry.hidden = true;
    closeVision();
    state.vision.manualClose = false;
    state.camera.inFlight = false;
    if (!state.camera.paused) setScene("Reconectando la visión…", "pending");
    connectVision();
  }

  function closeVision() {
    state.vision.manualClose = true;
    state.vision.epoch += 1;
    state.vision.attempts = 0;
    clearVisionOpenTimer();
    if (state.vision.reconnectTimer) {
      window.clearTimeout(state.vision.reconnectTimer);
      state.vision.reconnectTimer = 0;
    }
    const ws = state.vision.ws;
    state.vision.ws = null;
    state.vision.open = false;
    state.camera.inFlight = false;
    stopVisionLoop();
    if (ws) {
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      try {
        ws.close();
      } catch (err) {
        /* noop */
      }
    }
    dom.visionRetry.hidden = true;
  }

  function startVisionLoop() {
    if (state.vision.raf) return;
    state.vision.raf = window.requestAnimationFrame(visionTick);
  }

  function stopVisionLoop() {
    if (state.vision.raf) {
      window.cancelAnimationFrame(state.vision.raf);
      state.vision.raf = 0;
    }
  }

  function visionTick(now) {
    if (!state.camera.active || !state.vision.open) {
      state.vision.raf = 0;
      return;
    }

    if (!state.camera.paused && !document.hidden && !state.camera.inFlight) {
      if (
        !state.camera.lastFrameAt ||
        now - state.camera.lastFrameAt >= frameInterval()
      ) {
        state.camera.lastFrameAt = now;
        sendVisionFrame();
      }
    }

    if (
      state.camera.inFlight &&
      now - state.camera.sentAt > MAX_FRAME_WAIT &&
      !state.camera.paused
    ) {
      state.camera.inFlight = false;
      setScene("La visión tarda en responder. Sigo intentando…", "pending");
    }

    state.vision.raf = window.requestAnimationFrame(visionTick);
  }

  function sendVisionFrame() {
    const ws = state.vision.ws;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    if (!state.camera.active || state.camera.paused) return;

    const video = dom.video;
    if (!video.videoWidth || !video.videoHeight || video.readyState < 2) return;

    const epoch = state.camera.epoch;
    const maxWidth = 1280;
    const scale = Math.min(1, maxWidth / video.videoWidth);
    const width = Math.max(1, Math.round(video.videoWidth * scale));
    const height = Math.max(1, Math.round(video.videoHeight * scale));
    const canvas = state.camera.frameCanvas;
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, width, height);

    state.camera.inFlight = true;
    state.camera.sentAt = performance.now();

    canvas.toBlob(
      (blob) => {
        if (
          epoch !== state.camera.epoch ||
          !state.camera.active ||
          state.camera.paused
        ) {
          state.camera.inFlight = false;
          return;
        }
        const socket = state.vision.ws;
        if (!blob || !socket || socket.readyState !== WebSocket.OPEN) {
          state.camera.inFlight = false;
          return;
        }
        try {
          socket.send(blob);
        } catch (err) {
          state.camera.inFlight = false;
        }
      },
      "image/jpeg",
      0.72
    );
  }

  /* ---------- snapshot (photo input) ---------- */

  function clearSnapshot() {
    if (state.camera.snapshotUrl) {
      URL.revokeObjectURL(state.camera.snapshotUrl);
    }
    state.camera.snapshotUrl = null;
    dom.snapshot.hidden = true;
    dom.snapshot.removeAttribute("src");
    dom.video.hidden = false;
  }

  function showSnapshot(blob, width, height) {
    if (state.camera.snapshotUrl) {
      URL.revokeObjectURL(state.camera.snapshotUrl);
    }
    const url = URL.createObjectURL(blob);
    state.camera.snapshotUrl = url;
    dom.snapshot.src = url;
    dom.snapshot.alt = "Foto seleccionada para analizar";
    dom.snapshot.hidden = false;
    dom.video.hidden = true;
    dom.cameraEmpty.hidden = true;
    state.camera.detections = [];
    setStageRatio(width, height);
    syncCanvas(width, height);
    showBadge("Foto", "photo");
    updateCameraButtons();
  }

  function loadImage(file) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(file);
      const image = new Image();
      image.onload = () => {
        URL.revokeObjectURL(url);
        resolve(image);
      };
      image.onerror = () => {
        URL.revokeObjectURL(url);
        reject(photoError("No pude abrir la imagen. Prueba con otra foto."));
      };
      image.src = url;
    });
  }

  async function fileToJpeg(file) {
    let source = null;
    if (typeof createImageBitmap === "function") {
      try {
        source = await createImageBitmap(file);
      } catch (err) {
        source = null;
      }
    }
    if (!source) source = await loadImage(file);

    const sourceW = source.width || source.naturalWidth;
    const sourceH = source.height || source.naturalHeight;
    if (!sourceW || !sourceH) {
      if (typeof source.close === "function") source.close();
      throw photoError("No pude leer la imagen. Prueba con otra foto.");
    }

    const maxSide = 1280;
    const scale = Math.min(1, maxSide / Math.max(sourceW, sourceH));
    const width = Math.max(1, Math.round(sourceW * scale));
    const height = Math.max(1, Math.round(sourceH * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      if (typeof source.close === "function") source.close();
      throw photoError("No pude preparar la foto. Prueba con otra imagen.");
    }
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(source, 0, 0, width, height);
    if (typeof source.close === "function") source.close();

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.72));
    if (!blob) throw photoError("No pude preparar la foto. Prueba con otra imagen.");
    return { blob, width, height };
  }

  async function handlePhotoFile(file) {
    if (!file) {
      dom.photoInput.value = "";
      return;
    }
    if (file.type && !file.type.startsWith("image/")) {
      showCameraError(photoError("El archivo no es una imagen. Elige un JPEG, PNG o WebP."));
      setScene("No pude analizar la foto.", "error");
      dom.photoInput.value = "";
      return;
    }
    if (file.size > 15 * 1024 * 1024) {
      showCameraError(photoError("La foto pesa más de 15 MB. Elige una imagen más liviana."));
      setScene("No pude analizar la foto.", "error");
      dom.photoInput.value = "";
      return;
    }

    clearCameraError();
    if (state.camera.active) stopCamera({ focusStart: false });

    const epoch = ++state.camera.photoEpoch;
    state.camera.photoBusy = true;
    if (state.camera.snapshotUrl) {
      clearSnapshot();
      setStageRatio(1280, 720);
    }
    updateCameraButtons();

    if (!state.camera.snapshotUrl) {
      dom.cameraEmpty.hidden = false;
      dom.cameraEmptyTitle.textContent = "Analizando la foto…";
      dom.cameraEmptyCopy.textContent = "Estoy preparando la imagen.";
      dom.cameraStartLabel.textContent = "Analizando…";
      hideBadge();
    }
    setScene("Preparando la foto…", "pending");

    try {
      const jpeg = await fileToJpeg(file);
      if (epoch !== state.camera.photoEpoch) return;

      showSnapshot(jpeg.blob, jpeg.width, jpeg.height);
      resetMetrics();
      setScene("Analizando la foto…", "pending");

      const response = await fetchWithTimeout(
        "/api/vision",
        {
          method: "POST",
          headers: { "Content-Type": "image/jpeg" },
          body: jpeg.blob,
        },
        20000
      );
      if (epoch !== state.camera.photoEpoch) return;
      if (!response.ok) throw photoError("El servidor de visión respondió con un error.");
      const data = await response.json();
      if (epoch !== state.camera.photoEpoch) return;
      if (!data || !Array.isArray(data.detections)) {
        throw photoError("La respuesta de visión no trajo detecciones. Prueba con otra foto.");
      }
      handleVisionResult(data, { fromPhoto: true });
    } catch (err) {
      if (epoch !== state.camera.photoEpoch) return;
      if (!state.camera.snapshotUrl) {
        showCameraIdle({
          title: "La cámara está apagada",
          copy: "Enciéndela para reconocer billetes y leer texto.",
          button: "Iniciar cámara",
        });
      }
      const message =
        err && err.code === "photo" && err.userMessage
          ? err.userMessage
          : "No pude analizar la foto. Revisa que el servidor de visión esté activo y prueba con otra imagen.";
      showCameraError(photoError(message));
      setScene("No pude analizar la foto.", "error");
    } finally {
      dom.photoInput.value = "";
      if (epoch === state.camera.photoEpoch) {
        state.camera.photoBusy = false;
        updateCameraButtons();
        if (document.activeElement === document.body) focusElement(dom.photoButton);
      }
    }
  }

  /* ---------- speech ---------- */

  function setVoiceStatus(text, tone = "") {
    dom.voiceStatus.textContent = text;
    dom.voiceStatus.dataset.tone = tone;
  }

  function refreshVoiceStatus() {
    const queueLength = state.speech.queue.length;
    if (state.speech.fetching) {
      setVoiceStatus("Preparando la voz…", "active");
      return;
    }
    if (state.speech.playing) {
      if (queueLength) {
        const label =
          queueLength === 1 ? "1 mensaje en espera" : `${queueLength} mensajes en espera`;
        setVoiceStatus(`Leyendo en voz alta. ${label}.`, "active");
      } else {
        setVoiceStatus("Leyendo en voz alta.", "active");
      }
      return;
    }
    if (state.asr.phase === "starting" || state.asr.phase === "stopping") {
      if (queueLength) {
        const label = queueLength === 1 ? "1 mensaje en espera" : `${queueLength} mensajes en espera`;
        setVoiceStatus(`La voz espera mientras procesa. ${label}.`, "idle");
      } else {
        setVoiceStatus("La voz espera mientras procesa.", "idle");
      }
      return;
    }
    if (queueLength) {
      const label = queueLength === 1 ? "1 mensaje en espera" : `${queueLength} mensajes en espera`;
      setVoiceStatus(label, "idle");
      return;
    }
    if (state.speech.lastText) {
      setVoiceStatus("Voz lista. Puedes repetir lo último.", "idle");
      return;
    }
    setVoiceStatus("Voz en espera.", "idle");
  }

  function cleanupSpeechAudio() {
    const source = state.speech.source;
    if (source) {
      source.onended = null;
      try {
        source.stop();
      } catch (err) {
        /* noop */
      }
      try {
        source.disconnect();
      } catch (err) {
        /* noop */
      }
      state.speech.source = null;
    }
    const audio = state.speech.audio;
    if (audio) {
      audio.onended = null;
      audio.onerror = null;
      try {
        audio.pause();
      } catch (err) {
        /* noop */
      }
      try {
        audio.removeAttribute("src");
        audio.load();
      } catch (err) {
        /* noop */
      }
      state.speech.audio = null;
    }
    if (state.speech.url) {
      URL.revokeObjectURL(state.speech.url);
      state.speech.url = null;
    }
  }

  function onSpeechEnded() {
    cleanupSpeechAudio();
    state.speech.playing = false;
    state.speech.currentText = "";
    refreshVoiceStatus();
    playNextSpeech();
    window.setTimeout(maybeResumeHandsFreeWake, 300);
  }

  function onSpeechError() {
    cleanupSpeechAudio();
    state.speech.playing = false;
    state.speech.currentText = "";
    state.speech.queue.length = 0;
    setVoiceStatus("No pude reproducir la voz. El texto sigue en pantalla.", "error");
    window.setTimeout(maybeResumeHandsFreeWake, 500);
  }

  function haltPlayback({ clearQueue = false } = {}) {
    state.speech.epoch += 1;
    if (state.speech.abort) {
      try {
        state.speech.abort.abort();
      } catch (err) {
        /* noop */
      }
    }
    state.speech.abort = null;
    cleanupSpeechAudio();
    state.speech.playing = false;
    state.speech.fetching = false;
    state.speech.currentText = "";
    if (clearQueue) state.speech.queue.length = 0;
    refreshVoiceStatus();
    if (state.asr.awaitingWake) window.setTimeout(maybeResumeHandsFreeWake, 300);
  }

  function unlockSpeechAudio() {
    if (state.speech.unlocked) return;
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx && !state.speech.ctx) state.speech.ctx = new AudioCtx();
      if (state.speech.ctx) state.speech.ctx.resume().catch(() => {});
      const audio = state.speech.element || (state.speech.element = new Audio());
      audio.volume = 0.001;
      audio.src = SILENT_WAV;
      const promise = audio.play();
      if (promise && typeof promise.then === "function") {
        promise
          .then(() => {
            audio.pause();
            audio.currentTime = 0;
            audio.volume = 1;
            state.speech.unlocked = true;
          })
          .catch(() => {
            audio.volume = 1;
          });
      } else {
        state.speech.unlocked = true;
      }
    } catch (err) {
      /* the TTS path still has a fallback */
    }
  }

  async function playNextSpeech() {
    if (state.speech.playing || state.speech.fetching) return;
    if (state.asr.phase === "starting" || state.asr.phase === "stopping") return;

    const text = state.speech.queue.shift();
    if (!text) {
      refreshVoiceStatus();
      return;
    }

    state.speech.lastText = text;
    state.speech.playing = true;
    state.speech.fetching = true;
    state.speech.currentText = text;
    const epoch = state.speech.epoch;
    const controller = new AbortController();
    state.speech.abort = controller;
    setVoiceStatus("Preparando la voz…", "active");

    try {
      const response = await fetchWithTimeout(
        "/api/tts",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
          signal: controller.signal,
        },
        20000
      );
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();

      if (epoch !== state.speech.epoch) return;

      let played = false;
      if (state.speech.ctx) {
        try {
          if (state.speech.ctx.state === "suspended") {
            await state.speech.ctx.resume();
          }
          if (state.speech.ctx.state === "running") {
            const buffer = await state.speech.ctx.decodeAudioData(await blob.arrayBuffer());
            if (epoch !== state.speech.epoch) return;
            const source = state.speech.ctx.createBufferSource();
            source.buffer = buffer;
            source.connect(state.speech.ctx.destination);
            state.speech.source = source;
            state.speech.audio = null;
            state.speech.url = null;
            state.speech.fetching = false;
            state.speech.abort = null;
            source.onended = onSpeechEnded;
            source.start();
            setVoiceStatus("Leyendo en voz alta.", "active");
            played = true;
          }
        } catch (err) {
          played = false;
        }
      }

      if (!played) {
        const url = URL.createObjectURL(blob);
        const audio = state.speech.element || (state.speech.element = new Audio());
        audio.pause();
        audio.preload = "auto";
        audio.src = url;
        audio.volume = 1;
        audio.muted = false;
        state.speech.audio = audio;
        state.speech.url = url;
        state.speech.fetching = false;
        state.speech.abort = null;
        audio.onended = onSpeechEnded;
        audio.onerror = onSpeechError;

        await audio.play();
        if (epoch !== state.speech.epoch || state.speech.audio !== audio) {
          return;
        }
        setVoiceStatus("Leyendo en voz alta.", "active");
      }
    } catch (err) {
      state.speech.fetching = false;
      if (epoch !== state.speech.epoch) return;
      state.speech.playing = false;
      state.speech.abort = null;
      state.speech.currentText = "";
      cleanupSpeechAudio();

      if (err && err.name === "NotAllowedError") {
        state.speech.queue.unshift(text);
        setVoiceStatus("El navegador bloqueó el audio. Pulsa Repetir para oírlo.", "warn");
        return;
      }
      if (err && err.name === "AbortError") {
        state.speech.queue.length = 0;
        setVoiceStatus("La voz tardó demasiado. El texto sigue en pantalla.", "error");
        return;
      }
      state.speech.queue.length = 0;
      setVoiceStatus("No pude reproducir la voz. El texto sigue en pantalla.", "error");
    } finally {
      state.speech.fetching = false;
    }
  }

  function enqueueSpeech(text) {
    const clean = String(text == null ? "" : text).trim();
    if (!clean) return;

    if (state.speech.playing && state.speech.currentText === clean) return;
    const queue = state.speech.queue;
    if (queue.length && queue[queue.length - 1] === clean) return;
    if (queue.length >= MAX_SPEECH_QUEUE) queue.shift();
    queue.push(clean);
    refreshVoiceStatus();
    playNextSpeech();
  }

  function repeatLast() {
    const text = state.speech.lastText;
    if (!text) {
      setVoiceStatus("Todavía no hay nada para repetir.", "warn");
      return;
    }
    if (state.asr.phase === "starting" || state.asr.phase === "stopping") {
      state.speech.queue.unshift(text);
      setVoiceStatus("Lo repito cuando termine de procesar.", "idle");
      return;
    }
    haltPlayback({ clearQueue: false });
    state.speech.queue.unshift(text);
    state.speech.lastText = text;
    playNextSpeech();
  }

  function stopAudio() {
    haltPlayback({ clearQueue: true });
    setVoiceStatus("Audio detenido.", "idle");
  }

  function resumeSpeechQueue() {
    if (state.asr.phase === "starting" || state.asr.phase === "stopping") return;
    refreshVoiceStatus();
    if (state.speech.queue.length && !state.speech.playing) playNextSpeech();
  }

  /* ---------- speech input (ASR) ---------- */

  function setPartial(text) {
    const clean = String(text == null ? "" : text);
    dom.partial.textContent = clean;
    if (clean && clean !== "Te escucho…") dom.partial.dataset.state = "live";
    else dom.partial.removeAttribute("data-state");
  }

  function setListenStatus(text, tone = "") {
    dom.listenStatus.textContent = text;
    dom.listenStatus.dataset.tone = tone;
  }

  function updateListenUI() {
    const phase = state.asr.phase;
    dom.listen.setAttribute("aria-pressed", phase === "idle" ? "false" : "true");
    dom.listen.setAttribute("aria-busy", phase === "starting" || phase === "stopping" ? "true" : "false");
    dom.listenLabel.textContent =
      phase === "idle"
        ? "Hablar"
        : phase === "starting"
          ? "Abriendo…"
          : phase === "stopping"
            ? "Procesando…"
            : "Terminar";
    refreshAgentState();
    refreshVoiceStatus();
  }

  function refreshAgentState() {
    let mode = "idle";
    let text = "En espera";
    if (state.asr.phase === "starting") {
      mode = "listening";
      text = "Abriendo micrófono";
    } else if (state.asr.phase === "listening") {
      mode = "listening";
      text = "Escuchando";
    } else if (state.asr.phase === "stopping") {
      mode = "thinking";
      text = "Procesando";
    } else if (state.agent.pending > 0) {
      mode = "thinking";
      text = "Pensando";
    }
    dom.agentState.dataset.state = mode;
    dom.agentStateText.textContent = text;
  }

  function describeAsrError(err) {
    if (err && err.code === "insecure") {
      return "El micrófono solo funciona en localhost o con HTTPS. Abre esta página en http://localhost o en una dirección segura.";
    }
    if (err && err.code === "unsupported") {
      return "Este navegador no puede usar el micrófono. Prueba con un navegador actualizado.";
    }
    if (err && err.code === "socket") {
      return "No pude conectar con el servicio de escucha. Revisa que esté activo y vuelve a intentar.";
    }
    if (err && err.code === "worklet") {
      return "No pude preparar el audio de la escucha. Recarga la página y vuelve a intentar.";
    }
    if (err && err.code === "blocked-mic") {
      return "Esta página tiene el micrófono bloqueado. Pulsa el candado de la barra de direcciones, permite el micrófono y vuelve a intentar.";
    }
    if (err && err.code === "mic-timeout") {
      return "No recibí permiso para el micrófono. Revisa el aviso del navegador, permítelo y vuelve a intentar.";
    }
    const name = err && err.name ? err.name : "";
    if (name === "NotAllowedError" || name === "PermissionDeniedError") {
      return "El navegador bloqueó el micrófono. Permítelo en el candado de la barra de direcciones y vuelve a intentar.";
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError") {
      return "No encontré un micrófono conectado. Conecta uno y vuelve a intentar.";
    }
    if (name === "NotReadableError" || name === "TrackStartError") {
      return "El micrófono está ocupado por otra aplicación. Ciérrala y vuelve a intentar.";
    }
    if (name === "SecurityError") {
      return "El navegador bloqueó el micrófono por seguridad. Abre la página en localhost o con HTTPS.";
    }
    return "No pude iniciar la escucha. Revisa el micrófono y vuelve a intentar.";
  }

  function showAsrError(err) {
    setPartial("");
    const message = describeAsrError(err);
    setListenStatus(message, "error");
    announce(message);
    track("voice_error", { code: err && err.code, message });
  }

  function waitForSocket(ws, timeout = 6000) {
    return new Promise((resolve, reject) => {
      if (ws.readyState === WebSocket.OPEN) {
        resolve();
        return;
      }
      const timer = window.setTimeout(() => {
        cleanup();
        reject(asrError("socket", "No pude conectar con la escucha."));
      }, timeout);

      function cleanup() {
        window.clearTimeout(timer);
        ws.removeEventListener("open", onOpen);
        ws.removeEventListener("error", onError);
        ws.removeEventListener("close", onClose);
      }

      function onOpen() {
        cleanup();
        resolve();
      }

      function onError() {
        cleanup();
        reject(asrError("socket", "No pude conectar con la escucha."));
      }

      function onClose() {
        cleanup();
        reject(asrError("socket", "No pude conectar con la escucha."));
      }

      ws.addEventListener("open", onOpen);
      ws.addEventListener("error", onError);
      ws.addEventListener("close", onClose);
    });
  }

  function stopAsrCapture() {
    stopVadLoop();
    if (state.asr.analyser) {
      try {
        state.asr.analyser.disconnect();
      } catch (err) {
        /* noop */
      }
      state.asr.analyser = null;
    }
    if (state.asr.highpass) {
      try {
        state.asr.highpass.disconnect();
      } catch (err) {
        /* noop */
      }
      state.asr.highpass = null;
    }
    if (state.asr.worklet) {
      try {
        state.asr.worklet.port.onmessage = null;
        state.asr.worklet.disconnect();
      } catch (err) {
        /* noop */
      }
      state.asr.worklet = null;
    }
    if (state.asr.source) {
      try {
        state.asr.source.disconnect();
      } catch (err) {
        /* noop */
      }
      state.asr.source = null;
    }
    if (state.asr.sink) {
      try {
        state.asr.sink.disconnect();
      } catch (err) {
        /* noop */
      }
      state.asr.sink = null;
    }
    if (state.asr.stream) {
      for (const track of state.asr.stream.getTracks()) {
        try {
          track.stop();
        } catch (err) {
          /* noop */
        }
      }
      state.asr.stream = null;
    }
    if (state.asr.ctx) {
      const ctx = state.asr.ctx;
      state.asr.ctx = null;
      try {
        ctx.close();
      } catch (err) {
        /* noop */
      }
    }
  }

  function closeAsrSocket() {
    const ws = state.asr.ws;
    state.asr.ws = null;
    if (!ws) return;
    ws.onmessage = null;
    ws.onclose = null;
    ws.onerror = null;
    try {
      ws.close();
    } catch (err) {
      /* noop */
    }
  }

  function cleanupAsr() {
    if (state.asr.handsFree) {
      track("hands_free_stop", {
        ms: Math.round(Math.max(0, performance.now() - (state.asr.handsFreeSince || performance.now()))),
      });
    }
    state.asr.finalized = true;
    window.clearTimeout(state.asr.finalTimer);
    state.asr.finalTimer = 0;
    window.clearTimeout(state.asr.vadEndTimer);
    state.asr.vadEndTimer = 0;
    state.asr.vad.ending = false;
    state.asr.vad.speech = false;
    state.asr.awaitingWake = false;
    window.clearTimeout(state.asr.wakeTimer);
    state.asr.wakeTimer = 0;
    stopVadLoop();
    state.asr.handsFree = false;
    state.asr.wakeUntil = 0;
    updateHandsFreeUI();
    stopAsrCapture();
    closeAsrSocket();
    state.asr.phase = "idle";
  }

  /* ---------- voice activity detection ---------- */

  function setVadUI(mode, level = 0) {
    if (dom.vad) dom.vad.dataset.state = mode;
    if (dom.vadLabel) {
      dom.vadLabel.textContent =
        mode === "speech" ? "Voz" : mode === "noise" ? "Ruido" : mode === "ending" ? "Cierre" : "Micrófono";
    }
    if (dom.vadLevel) {
      dom.vadLevel.style.width = `${Math.max(0, Math.min(100, Math.round(level * 100)))}%`;
    }
  }

  function stopVadLoop() {
    if (state.asr.vadRaf) {
      cancelAnimationFrame(state.asr.vadRaf);
      state.asr.vadRaf = 0;
    }
    setVadUI("idle", 0);
  }

  function resetVad() {
    const vad = state.asr.vad;
    vad.speech = false;
    vad.speechStartedAt = 0;
    vad.lastVoiceAt = 0;
    vad.listenStartedAt = performance.now();
    vad.lastResetAt = vad.listenStartedAt;
    vad.ending = false;
    vad.frames = 0;
    vad.levels = [];
    vad.loudFrames = 0;
    window.clearTimeout(state.asr.vadEndTimer);
    state.asr.vadEndTimer = 0;
    setVadUI("idle", 0);
  }

  function startVadLoop() {
    stopVadLoop();
    const vad = state.asr.vad;
    vad.listenStartedAt = performance.now();
    vad.lastResetAt = vad.listenStartedAt;
    vad.speech = false;
    vad.ending = false;
    vad.levels = [];
    vad.loudFrames = 0;
    const tick = () => {
      if (!state.asr.analyser) return;
      if (state.asr.phase !== "listening" && state.asr.phase !== "stopping") return;
      const data = new Float32Array(state.asr.analyser.fftSize);
      state.asr.analyser.getFloatTimeDomainData(data);
      let sum = 0;
      for (const value of data) sum += value * value;
      const rms = Math.sqrt(sum / data.length);
      const now = performance.now();
      const vad = state.asr.vad;

      if (state.speech.playing || vad.ending) {
        // Never treat our own TTS as a command, and don't end twice.
        if (!vad.ending) {
          vad.speech = false;
          vad.listenStartedAt = now;
          vad.lastResetAt = now;
        }
        setVadUI(vad.ending ? "ending" : "idle", 0);
        state.asr.vadRaf = requestAnimationFrame(tick);
        return;
      }

      // A rolling 20th percentile estimates the room noise even while the
      // person is talking. This avoids the old EMA getting stuck when noise
      // itself triggered "speech" and the floor never adapted.
      vad.levels.push(rms);
      if (vad.levels.length > 120) vad.levels.shift();
      const ordered = vad.levels.slice().sort((a, b) => a - b);
      const floor = Math.max(
        0.002,
        Math.min(0.05, ordered[Math.floor(ordered.length * 0.2)] || VAD_MIN_RMS)
      );
      vad.noiseFloor = floor;
      const startThreshold = Math.max(VAD_MIN_RMS, floor * 2.2);
      const endThreshold = Math.max(0.003, floor * 1.4);
      const loud = rms > startThreshold;
      if (loud) {
        vad.loudFrames += 1;
        vad.lastVoiceAt = now;
      } else {
        vad.loudFrames = 0;
      }

      if (!vad.speech && vad.loudFrames >= 2) {
        vad.speech = true;
        vad.speechStartedAt = now;
        vad.lastVoiceAt = now;
        track("vad_speech_start", {
          rms: Math.round(rms * 1000) / 1000,
          floor: Math.round(floor * 1000) / 1000,
        });
      }

      if (vad.speech && rms <= endThreshold && now - vad.lastVoiceAt >= VAD_SILENCE_MS) {
        vad.speech = false;
        finishVoiceSegment("silence");
        return;
      }
      if (vad.speech && now - vad.speechStartedAt >= VAD_MAX_MS) {
        vad.speech = false;
        finishVoiceSegment("max");
        return;
      }

      if (!vad.speech && now - vad.listenStartedAt >= VAD_NO_SPEECH_MS) {
        if (state.asr.handsFree) {
          // Clear Vosk's recognizer when the room has been silent for a while.
          if (now - vad.lastResetAt >= VAD_NO_SPEECH_MS) {
            vad.lastResetAt = now;
            try {
              if (state.asr.worklet) state.asr.worklet.port.postMessage("flush");
            } catch (err) {
              /* noop */
            }
            const ws = state.asr.ws;
            if (ws && ws.readyState === WebSocket.OPEN) {
              try {
                ws.send(JSON.stringify({ type: "stop" }));
              } catch (err) {
                /* noop */
              }
            }
            track("vad_silence_reset", {});
          }
        } else {
          finishVoiceSegment("no-speech");
          return;
        }
      }

      const level = Math.min(1, rms / Math.max(0.02, startThreshold * 2.5));
      setVadUI(vad.speech ? "speech" : rms > endThreshold ? "noise" : "idle", level);
      state.asr.vadRaf = requestAnimationFrame(tick);
    };
    state.asr.vadRaf = requestAnimationFrame(tick);
  }

  function finishVoiceSegment(reason) {
    if (state.asr.phase !== "listening" || state.asr.vad.ending) return;
    const elapsed = Math.round(
      Math.max(0, performance.now() - (state.asr.segmentStartedAt || performance.now()))
    );
    track("vad_end", {
      reason,
      ms: elapsed,
      hands_free: state.asr.handsFree,
    });

    if (!state.asr.handsFree) {
      requestAsrStop(true);
      return;
    }

    state.asr.vad.ending = true;
    setVadUI("ending", 1);
    setListenStatus("Procesando tu orden…", "active");
    try {
      if (state.asr.worklet) state.asr.worklet.port.postMessage("flush");
    } catch (err) {
      /* the flush is best-effort */
    }
    const ws = state.asr.ws;
    if (ws && ws.readyState === WebSocket.OPEN) {
      try {
        ws.send(JSON.stringify({ type: "stop" }));
      } catch (err) {
        /* the fallback below handles a dead socket */
      }
    }
    window.clearTimeout(state.asr.vadEndTimer);
    state.asr.vadEndTimer = window.setTimeout(() => {
      if (!state.asr.vad.ending) return;
      state.asr.vad.ending = false;
      state.asr.vad.speech = false;
      state.asr.vad.listenStartedAt = performance.now();
      setListenStatus("Di “Acompaña” y tu orden. Al terminar, el micrófono se cierra.", "active");
      setVadUI("idle", 0);
      if (state.asr.analyser) startVadLoop();
    }, 2500);
  }

  function resetHandsFreeVadAfterFinal() {
    window.clearTimeout(state.asr.vadEndTimer);
    state.asr.vadEndTimer = 0;
    state.asr.vad.ending = false;
    state.asr.vad.speech = false;
    state.asr.vad.listenStartedAt = performance.now();
    state.asr.vad.lastResetAt = state.asr.vad.listenStartedAt;
    setVadUI("idle", 0);
  }

  function pauseVisionForListening() {
    if (!state.camera.active) return;
    state.camera.paused = true;
    state.camera.inFlight = false;
    state.camera.detections = [];
    clearOverlay();
    setMetricFps(null);
    setScene("Visión en pausa mientras escuchas.", "idle");
  }

  function resumeVisionAfterListening() {
    const wasPaused = state.camera.paused;
    state.camera.paused = false;
    if (!wasPaused || !state.camera.active) return;
    state.camera.lastFrameAt = 0;
    if (state.vision.open) {
      setScene("Buscando billetes…", "live");
      startVisionLoop();
    } else if (!dom.visionRetry.hidden) {
      setScene("No puedo analizar la imagen. Pulsa Reintentar detección.", "error");
    } else {
      setScene("Reconectando la visión…", "pending");
    }
  }

  function updateHandsFreeUI() {
    if (!dom.handsFree) return;
    const active = state.asr.handsFree;
    const waiting = state.asr.awaitingWake;
    if (dom.handsFreeLabel) {
      dom.handsFreeLabel.textContent = active && !waiting ? "Escuchando" : "Manos libres";
    }
    dom.handsFree.setAttribute("aria-pressed", active ? "true" : "false");
    dom.handsFree.setAttribute(
      "aria-label",
      active
        ? waiting
          ? "Manos libres activo. Micrófono cerrado esperando la respuesta. Pulsa para terminar."
          : "Manos libres activo. Di Acompaña y tu orden. Pulsa para terminar."
        : "Activar manos libres. Cada orden empieza con Acompaña."
    );
    if (dom.handsFreeStatus) {
      dom.handsFreeStatus.textContent = active
        ? waiting
          ? "Micrófono cerrado. Esperando la respuesta."
          : "Di “Acompaña” y tu orden."
        : "Pulsa y di “Acompaña”. Cada orden se cierra sola.";
    }
  }

  function normalizeSpeech(text) {
    return String(text || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }

  function closeHandsFreeMic() {
    window.clearTimeout(state.asr.finalTimer);
    state.asr.finalTimer = 0;
    window.clearTimeout(state.asr.vadEndTimer);
    state.asr.vadEndTimer = 0;
    state.asr.vad.ending = false;
    state.asr.vad.speech = false;
    state.asr.wakeUntil = 0;
    stopVadLoop();
    stopAsrCapture();
    closeAsrSocket();
    state.asr.phase = "idle";
    state.asr.finalized = true;
    state.asr.awaitingWake = Boolean(state.asr.handsFree);
    updateListenUI();
    updateHandsFreeUI();
    if (state.asr.awaitingWake) {
      setListenStatus("Micrófono cerrado. Esperando la respuesta…", "active");
      window.clearTimeout(state.asr.wakeTimer);
      state.asr.wakeTimer = window.setTimeout(maybeResumeHandsFreeWake, 12000);
    }
  }

  function processHandsFreeCommand(command, procedure, elapsed) {
    state.asr.wakeUntil = 0;
    setPartial(command);
    setListenStatus("Procesando tu orden…", "active");
    track("voice_final", {
      chars: command.length,
      ms: Math.round(elapsed),
      hands_free: true,
      procedure,
    });
    state.asr.segmentStartedAt = performance.now();
    closeHandsFreeMic();
    askAgent(command);
  }

  function maybeResumeHandsFreeWake() {
    if (!state.asr.handsFree || !state.asr.awaitingWake) return;
    if (state.speech.playing || state.speech.fetching || state.speech.queue.length) return;
    if (state.asr.phase !== "idle") return;
    state.asr.awaitingWake = false;
    window.clearTimeout(state.asr.wakeTimer);
    state.asr.wakeTimer = 0;
    startListening();
  }

  function handleHandsFreeFinal(text) {
    let clean = String(text || "").trim();
    const partial = String(state.asr.lastPartial || "").trim();
    if (partial && partial.split(/\s+/).length > clean.split(/\s+/).length) {
      clean = partial;
    }
    if (!clean) return;
    state.asr.lastPartial = "";
    const elapsed = Math.max(
      0,
      performance.now() - (state.asr.segmentStartedAt || performance.now())
    );
    const terminator = /(?:^|[\s,.;:])((?:termina|termine|termines|terminen|terminar|deja|deje)(?:\s+de\s+escuchar)?|listo|ya|fin|silencio)\s*$/i.exec(
      clean
    );
    if (terminator) {
      const command = clean
        .slice(0, terminator.index)
        .replace(/[\s,.;:]+$/, "")
        .trim();
      if (command && !isWakeOnly(command)) {
        processHandsFreeCommand(command, "terminator", elapsed);
      } else {
        setPartial("");
        setListenStatus("No escuché una orden. Di “Acompaña” y tu orden.", "warn");
      }
      return;
    }

    const folded = normalizeSpeech(clean);
    const wake = /(?:oye\s+)?(?:la\s+)?(?:acompan\w*|compani\w*)/i.exec(folded);
    if (wake) {
      const rest = clean.slice(wake.index + wake[0].length).replace(/^[\s,.;:]+/, "").trim();
      if (rest) {
        processHandsFreeCommand(rest, "wake", elapsed);
      } else {
        state.asr.wakeUntil = Date.now() + 8000;
        setPartial("Te escucho…");
        setListenStatus("Te escucho. Dime tu orden.", "active");
        track("wake_word", {});
        state.asr.segmentStartedAt = performance.now();
      }
      return;
    }

    if (Date.now() < state.asr.wakeUntil) {
      processHandsFreeCommand(clean, "wake-window", elapsed);
      return;
    }

    // No wake word: this is conversation/noise, not a command. Keep the mic
    // in wake-word mode instead of sending it to the agent.
    setPartial("");
    setListenStatus("Di “Acompaña” para hablar. El micrófono no está procesando órdenes.", "idle");
    track("voice_ignored", { chars: clean.length });
  }

  async function toggleHandsFree() {
    unlockSpeechAudio();
    if (state.asr.handsFree) {
      if (state.asr.phase === "listening") {
        requestAsrStop(true);
      } else if (state.asr.phase === "starting" || state.asr.phase === "stopping") {
        state.asr.handsFree = false;
        cleanupAsr();
      } else {
        state.asr.handsFree = false;
        state.asr.awaitingWake = false;
        window.clearTimeout(state.asr.wakeTimer);
        state.asr.wakeTimer = 0;
        haltPlayback({ clearQueue: true });
        setListenStatus("Manos libres desactivado.", "idle");
      }
      updateListenUI();
      updateHandsFreeUI();
      return;
    }
    if (state.asr.phase !== "idle") {
      setListenStatus("Termina la escucha actual antes de activar manos libres.", "warn");
      return;
    }
    state.asr.handsFree = true;
    state.asr.awaitingWake = false;
    state.asr.wakeUntil = 0;
    window.clearTimeout(state.asr.wakeTimer);
    state.asr.wakeTimer = 0;
    state.asr.handsFreeSince = performance.now();
    updateHandsFreeUI();
    track("hands_free_start", {});
    await startListening();
  }

  async function startListening() {
    if (state.asr.phase !== "idle") return;

    state.asr.phase = "starting";
    state.asr.awaitingWake = false;
    window.clearTimeout(state.asr.wakeTimer);
    state.asr.wakeTimer = 0;
    state.asr.wakeUntil = 0;
    state.asr.finalized = false;
    state.asr.lastPartial = "";
    state.asr.manualStop = false;
    state.asr.discardFinal = false;
    updateListenUI();
    setPartial("");
    setListenStatus("Abriendo el micrófono…", "active");
    haltPlayback({ clearQueue: false });

    try {
      ensureSecureContext();
      if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
        throw asrError("unsupported", "Este navegador no puede usar el micrófono.");
      }

      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) {
        throw asrError("unsupported", "Este navegador no puede procesar el audio.");
      }
      const ctx = new AudioCtx();
      state.asr.ctx = ctx;
      if (!ctx.audioWorklet) {
        throw asrError("worklet", "Este navegador no puede procesar el audio de la escucha.");
      }
      try {
        await ctx.resume();
      } catch (err) {
        /* the context may resume again once the stream is connected */
      }

      if ((await permissionState("microphone")) === "denied") {
        throw asrError("blocked-mic", "El micrófono está bloqueado para esta página.");
      }

      const stream = await getUserMediaWithTimeout(
        {
          audio: {
            channelCount: { ideal: 1 },
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        },
        {
          code: "mic-timeout",
          message: "El navegador no respondió al permiso del micrófono.",
        }
      );

      if (state.asr.phase !== "starting") {
        for (const track of stream.getTracks()) track.stop();
        return;
      }
      state.asr.stream = stream;

      try {
        await ctx.audioWorklet.addModule(
          new URL("/audio-worklet.js", window.location.origin).href
        );
      } catch (err) {
        throw asrError("worklet", "No pude cargar el procesador de audio.");
      }
      if (ctx.state === "suspended") {
        try {
          await ctx.resume();
        } catch (err) {
          /* capture may still run in browsers that resume on connect */
        }
      }

      const source = ctx.createMediaStreamSource(stream);
      const highpass = ctx.createBiquadFilter();
      highpass.type = "highpass";
      highpass.frequency.value = 120;
      highpass.Q.value = 0.7;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.35;
      const worklet = new AudioWorkletNode(ctx, "pcm16-downsampler", {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        outputChannelCount: [1],
        processorOptions: { targetRate: 16000 },
      });
      const sink = ctx.createGain();
      sink.gain.value = 0;
      source.connect(highpass);
      highpass.connect(analyser);
      highpass.connect(worklet);
      worklet.connect(sink);
      sink.connect(ctx.destination);
      state.asr.source = source;
      state.asr.highpass = highpass;
      state.asr.analyser = analyser;
      state.asr.worklet = worklet;
      state.asr.sink = sink;

      worklet.port.onmessage = (event) => {
        if (
          (state.asr.phase === "listening" || state.asr.phase === "stopping") &&
          !state.speech.playing &&
          !state.asr.vad.ending &&
          state.asr.ws &&
          state.asr.ws.readyState === WebSocket.OPEN
        ) {
          try {
            state.asr.ws.send(event.data);
          } catch (err) {
            /* keep listening; a dropped chunk is tolerable */
          }
        }
      };

      let ws;
      try {
        ws = new WebSocket(wsUrl("/ws/asr"));
      } catch (err) {
        throw asrError("socket", "No pude conectar con la escucha.");
      }
      ws.binaryType = "arraybuffer";
      state.asr.ws = ws;
      await waitForSocket(ws, 6000);

      if (state.asr.phase !== "starting" || ws.readyState !== WebSocket.OPEN) {
        closeAsrSocket();
        stopAsrCapture();
        state.asr.phase = "idle";
        updateListenUI();
        resumeSpeechQueue();
        return;
      }

      ws.onmessage = handleAsrMessage;
      ws.onclose = handleAsrClose;
      ws.onerror = () => {
        if (state.asr.phase === "listening" || state.asr.phase === "stopping") {
          setListenStatus("La conexión de escucha falló. Intenta de nuevo.", "error");
        }
      };
      if (state.asr.handsFree) {
        ws.send(JSON.stringify({ type: "start" }));
      }

      state.asr.phase = "listening";
      state.asr.awaitingWake = false;
      updateHandsFreeUI();
      state.asr.segmentStartedAt = performance.now();
      resetVad();
      startVadLoop();
      track("voice_start", { hands_free: state.asr.handsFree });
      updateListenUI();
      if (state.asr.handsFree) {
        window.clearTimeout(state.asr.finalTimer);
        state.asr.finalTimer = 0;
        setPartial("Di “Acompaña”…");
        setListenStatus("Di “Acompaña” y tu orden. Al terminar, el micrófono se cierra y la respuesta se dice en voz alta.", "active");
      } else {
        state.asr.finalTimer = window.setTimeout(() => {
          if (state.asr.phase === "listening") {
            setListenStatus("Sigo escuchando. Pulsa Terminar cuando termines.", "active");
          }
        }, 30000);
        setPartial("Te escucho…");
        setListenStatus("Escuchando. Habla ahora.", "active");
        pauseVisionForListening();
      }
    } catch (err) {
      cleanupAsr();
      updateListenUI();
      showAsrError(err);
      resumeVisionAfterListening();
      resumeSpeechQueue();
    }
  }

  function requestAsrStop(manual = true) {
    if (state.asr.phase !== "listening") return;
    const wasHandsFree = state.asr.handsFree;

    window.clearTimeout(state.asr.wakeTimer);
    state.asr.wakeTimer = 0;
    state.asr.awaitingWake = false;
    window.clearTimeout(state.asr.vadEndTimer);
    state.asr.vadEndTimer = 0;
    state.asr.vad.ending = false;
    state.asr.vad.speech = false;
    stopVadLoop();

    if (state.asr.handsFree) {
      state.asr.handsFree = false;
      state.asr.wakeUntil = 0;
      track("hands_free_stop", {
        ms: Math.round(Math.max(0, performance.now() - (state.asr.handsFreeSince || performance.now()))),
      });
      if (manual) {
        state.asr.manualStop = true;
        state.asr.discardFinal = false;
      } else {
        state.asr.manualStop = false;
        state.asr.discardFinal = true;
      }
      updateHandsFreeUI();
    }
    state.asr.phase = "stopping";
    updateListenUI();
    const discarding = state.asr.discardFinal && !state.asr.manualStop;
    setListenStatus(
      discarding
        ? "Desactivando manos libres…"
        : "Procesando lo que dijiste…",
      "active"
    );
    window.clearTimeout(state.asr.finalTimer);
    state.asr.finalTimer = 0;
    try {
      if (state.asr.worklet) state.asr.worklet.port.postMessage("flush");
    } catch (err) {
      /* the flush is best-effort */
    }

    window.setTimeout(() => {
      if (state.asr.phase !== "stopping") return;
      stopAsrCapture();
      const ws = state.asr.ws;
      if (ws && ws.readyState === WebSocket.OPEN) {
        try {
          ws.send(JSON.stringify({ type: "stop" }));
        } catch (err) {
          /* the timeout below handles a dead socket */
        }
      }
      state.asr.finalTimer = window.setTimeout(() => {
        if (state.asr.phase !== "stopping") return;
        closeAsrSocket();
        state.asr.phase = "idle";
        state.asr.finalized = true;
        updateListenUI();
        if (state.asr.manualStop) {
          const text = String(state.asr.lastPartial || "").trim();
          state.asr.manualStop = false;
          if (text) {
            setListenStatus("Procesando tu orden…", "active");
            track("voice_final", {
              chars: text.length,
              ms: Math.round(Math.max(0, performance.now() - (state.asr.segmentStartedAt || performance.now()))),
              hands_free: true,
              procedure: "manual-stop",
            });
            state.asr.segmentStartedAt = performance.now();
            askAgent(text);
          } else {
            setListenStatus("Manos libres desactivado.", "idle");
          }
        } else if (discarding) {
          state.asr.discardFinal = false;
          setListenStatus("Manos libres desactivado.", "idle");
        } else if (wasHandsFree) {
          setListenStatus("Manos libres desactivado.", "idle");
        } else {
          setListenStatus("No escuché nada. Intenta de nuevo.", "warn");
        }
        resumeVisionAfterListening();
        resumeSpeechQueue();
      }, 10000);
    }, 180);
  }

  function isWakeOnly(text) {
    const folded = normalizeSpeech(text).trim();
    return /^(?:oye\s+)?(?:la\s+)?(?:acompan\w*|compani\w*)[\s,.;:]*$/i.test(folded);
  }

  function finalizeAsr(text) {
    if (state.asr.finalized) return;
    if (state.asr.phase !== "listening" && state.asr.phase !== "stopping") return;

    const discard = state.asr.discardFinal;
    const manual = state.asr.manualStop;
    const fallback = state.asr.lastPartial;
    state.asr.discardFinal = false;
    state.asr.manualStop = false;
    state.asr.lastPartial = "";
    state.asr.finalized = true;
    window.clearTimeout(state.asr.finalTimer);
    state.asr.finalTimer = 0;
    stopAsrCapture();

    const ws = state.asr.ws;
    if (ws && ws.readyState === WebSocket.OPEN) {
      try {
        ws.send(JSON.stringify({ type: "stop" }));
      } catch (err) {
        /* closing anyway */
      }
    }
    closeAsrSocket();

    state.asr.phase = "idle";
    updateListenUI();
    resumeVisionAfterListening();
    resumeSpeechQueue();

    let clean = String(text == null ? "" : text).trim() || (manual ? String(fallback || "").trim() : "");
    if (fallback && fallback.split(/\s+/).length > clean.split(/\s+/).length) {
      clean = fallback;
    }
    if (discard) {
      setPartial("");
      setListenStatus("Manos libres desactivado.", "idle");
      updateHandsFreeUI();
      return;
    }
    if (manual && (!clean || isWakeOnly(clean))) {
      setPartial("");
      setListenStatus("Manos libres desactivado.", "idle");
      updateHandsFreeUI();
      return;
    }
    if (clean) {
      setPartial(clean);
      setListenStatus("Entendido.", "active");
      track("voice_final", {
        chars: clean.length,
        ms: Math.round(Math.max(0, performance.now() - (state.asr.segmentStartedAt || performance.now()))),
        hands_free: false,
        procedure: manual ? "manual" : "auto",
      });
      state.asr.segmentStartedAt = performance.now();
      askAgent(clean);
    } else if (manual) {
      setPartial("");
      setListenStatus("Manos libres desactivado.", "idle");
    } else {
      setPartial("");
      setListenStatus("No escuché nada. Intenta de nuevo.", "warn");
    }
  }

  function handleAsrMessage(event) {
    if (typeof event.data !== "string") return;
    let message;
    try {
      message = JSON.parse(event.data);
    } catch (err) {
      return;
    }
    if (!message || typeof message.type !== "string") return;

    if (message.type === "partial") {
      if (state.asr.phase === "listening" || state.asr.phase === "stopping") {
        const text = String(message.text == null ? "" : message.text).trim();
        if (text) {
          state.asr.lastPartial = text;
          setPartial(text);
          if (state.asr.handsFree) {
            const folded = normalizeSpeech(text);
            if (/(?:acompan|compani)/i.test(folded)) {
              state.asr.wakeUntil = Date.now() + 8000;
            }
          }
        }
      }
      return;
    }

    if (message.type === "final") {
      if (state.asr.handsFree) {
        resetHandsFreeVadAfterFinal();
        if (state.asr.phase === "stopping") {
          state.asr.phase = "listening";
          updateListenUI();
        }
        if (state.asr.analyser) startVadLoop();
        const finalText = String(message.text == null ? "" : message.text).trim();
        if (!finalText && !state.asr.awaitingWake) {
          setListenStatus("Di “Acompaña” y tu orden. Al terminar, el micrófono se cierra.", "active");
        }
        handleHandsFreeFinal(finalText);
        return;
      }
      finalizeAsr(message.text);
    }
  }

  function handleAsrClose() {
    if (state.asr.phase === "idle" || state.asr.finalized) return;

    const wasStopping = state.asr.phase === "stopping";
    const discarding = state.asr.discardFinal;
    const manual = state.asr.manualStop;
    const fallback = String(state.asr.lastPartial || "").trim();
    state.asr.discardFinal = false;
    state.asr.manualStop = false;
    state.asr.lastPartial = "";
    state.asr.finalized = true;
    window.clearTimeout(state.asr.finalTimer);
    state.asr.finalTimer = 0;
    window.clearTimeout(state.asr.vadEndTimer);
    state.asr.vadEndTimer = 0;
    state.asr.vad.ending = false;
    state.asr.vad.speech = false;
    state.asr.awaitingWake = false;
    window.clearTimeout(state.asr.wakeTimer);
    state.asr.wakeTimer = 0;
    stopVadLoop();
    if (state.asr.handsFree) {
      track("hands_free_stop", {
        ms: Math.round(Math.max(0, performance.now() - (state.asr.handsFreeSince || performance.now()))),
      });
    }
    state.asr.handsFree = false;
    state.asr.wakeUntil = 0;
    updateHandsFreeUI();
    stopAsrCapture();
    state.asr.ws = null;
    state.asr.phase = "idle";
    updateListenUI();
    resumeVisionAfterListening();
    resumeSpeechQueue();
    if (manual) {
      if (fallback && !isWakeOnly(fallback)) {
        setPartial(fallback);
        setListenStatus("Procesando tu orden…", "active");
        track("voice_final", {
          chars: fallback.length,
          ms: Math.round(Math.max(0, performance.now() - (state.asr.segmentStartedAt || performance.now()))),
          hands_free: true,
          procedure: "socket-close",
        });
        state.asr.segmentStartedAt = performance.now();
        askAgent(fallback);
      } else {
        setPartial("");
        setListenStatus("Manos libres desactivado.", "idle");
      }
      return;
    }
    setListenStatus(
      discarding
        ? "Manos libres desactivado."
        : wasStopping
          ? "No llegó la transcripción. Intenta de nuevo."
          : "Se cortó la escucha. Intenta de nuevo.",
      discarding ? "idle" : "warn"
    );
  }

  /* ---------- agent ---------- */

  function addTurn(role, text, anchor = null) {
    const article = document.createElement("article");
    article.className = "turn";
    article.dataset.role = role;
    const roleEl = document.createElement("p");
    roleEl.className = "turn__role";
    roleEl.textContent = role === "user" ? "Tú" : role === "assistant" ? "Acompaña" : "Sistema";
    const textEl = document.createElement("p");
    textEl.className = "turn__text";
    textEl.textContent = text;
    article.append(roleEl, textEl);
    if (anchor && anchor.parentNode) {
      anchor.replaceWith(article);
      scrollTurnIntoView(article);
    } else {
      dom.agentLog.append(article);
      scrollLog();
    }
    return article;
  }

  function addPendingTurn() {
    const article = document.createElement("article");
    article.className = "turn turn--pending";
    article.dataset.role = "assistant";
    article.setAttribute("aria-hidden", "true");
    const roleEl = document.createElement("p");
    roleEl.className = "turn__role";
    roleEl.textContent = "Acompaña";
    const textEl = document.createElement("p");
    textEl.className = "turn__text";
    textEl.textContent = "Pensando";
    const dots = document.createElement("span");
    dots.className = "pending-dots";
    dots.setAttribute("aria-hidden", "true");
    for (let index = 0; index < 3; index += 1) {
      dots.append(document.createElement("i"));
    }
    textEl.append(dots);
    article.append(roleEl, textEl);
    dom.agentLog.append(article);
    scrollLog();
    return article;
  }

  function scrollLog() {
    dom.agentLog.scrollTop = dom.agentLog.scrollHeight;
  }

  function scrollTurnIntoView(turn) {
    const log = dom.agentLog;
    const logRect = log.getBoundingClientRect();
    const turnRect = turn.getBoundingClientRect();
    const top = turnRect.top - logRect.top + log.scrollTop;
    if (top < log.scrollTop || top + turnRect.height > log.scrollTop + log.clientHeight) {
      log.scrollTop = Math.max(0, top - 8);
    }
  }

  function describeAgentError(err) {
    if (err && err.code === "timeout") {
      return "El asistente tardó demasiado en responder. Intenta de nuevo.";
    }
    if (err && err.code === "http") {
      return "El asistente respondió con un error. Revisa el servidor y vuelve a intentar.";
    }
    return "No pude conectar con el asistente. Revisa que el servidor local esté activo e intenta de nuevo.";
  }

  function handleAgentAction(action) {
    if (action === "inspect_money" && !state.camera.active && !state.camera.snapshotUrl) {
      setScene("La cámara está apagada. Enciéndela para revisar el billete.", "idle");
    }
    if (action === "camera_start" && !state.camera.active && !state.camera.starting) {
      startCamera();
    }
    if (action === "camera_stop" && state.camera.active) {
      stopCamera();
    }
    if (action === "hands_free_start" && !state.asr.handsFree) {
      toggleHandsFree();
    }
    if (action === "hands_free_stop" && state.asr.handsFree) {
      toggleHandsFree();
    }
    if (action === "view_now") openView("now", { speak: false });
    if (action === "view_chats") openView("chats", { speak: false });
    if (action === "view_metrics") openView("metrics", { speak: false });
    if (action === "view_settings") openView("settings", { speak: false });
    if (action === "view_help") openView("help", { speak: false });
    if (action === "read_view") announce(viewSummary(), { interrupt: false });
    if (action === "system_status") speakSystemStatus();
    if (action === "self_test") {
      openView("metrics", { speak: false });
      runSelfTest();
    }
    if (action === "chat_last") {
      openView("chats", { speak: false });
      if (state.chats.items.length) openChat(state.chats.items[0].id);
    }
    if (action === "open_onboarding") openOnboarding(true);
  }

  function agentSource() {
    if (state.asr.handsFree) return "hands_free";
    if (state.asr.phase === "listening" || state.asr.phase === "stopping") return "voice";
    return "text";
  }

  function contextHistory() {
    if (state.settings.context_mode !== "last") return [];
    const chat = state.agent.lastChat;
    if (!chat || !Array.isArray(chat.messages)) return [];
    return chat.messages
      .slice(-8)
      .map((item) => ({ role: item.role, content: item.content }))
      .filter((item) => item.role === "user" || item.role === "assistant");
  }

  async function runAgent(text, pending, options = {}) {
    const history = options.chatId ? [] : contextHistory();
    const source = options.source || agentSource();
    let response;
    try {
      response = await fetchWithTimeout(
        "/api/agent",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text,
            history,
            chat_id: options.chatId || state.agent.chatId || null,
            source,
            view: state.view,
          }),
        },
        45000
      );
    } catch (err) {
      throw agentError(
        err && err.name === "AbortError" ? "timeout" : "network",
        "No pude conectar con el asistente."
      );
    }

    if (!response.ok) {
      throw agentError("http", `El asistente respondió con HTTP ${response.status}.`);
    }

    let data;
    try {
      data = await response.json();
    } catch (err) {
      throw agentError("http", "El asistente devolvió una respuesta ilegible.");
    }

    const answer = String(data && data.response ? data.response : "").trim() || "Listo.";
    addTurn("assistant", answer, pending);

    if (data && data.chat) {
      state.agent.lastChat = data.chat;
      state.agent.lastAnswer = answer;
      state.agent.history = Array.isArray(data.chat.messages)
        ? data.chat.messages.slice(-8).map((item) => ({
            role: item.role,
            content: item.content,
          }))
        : [{ role: "user", content: text }, { role: "assistant", content: answer }];
      if (state.agent.chatId && data.chat.id !== state.agent.chatId) {
        state.agent.chatId = null;
      }
      state.chats.loaded = false;
      if (state.view === "chats") loadChats();
    }

    if (data && data.settings) {
      state.settingsRevision += 1;
      state.settings = { ...state.settings, ...data.settings };
      setThreshold(state.settings.confidence_threshold);
      syncSettingsControls();
      applyUiPreferences();
      setSaveStatus("Ajuste aplicado.");
    }

    const action = data && typeof data.action === "string" ? data.action : "none";
    const speak = data && typeof data.speak === "string" ? data.speak.trim() : "";
    if (data && data.count) renderCount(data.count);

    if (dom.lastCallMeta && data && data.chat) {
      const badgeStatus = data.status === "fallback" ? "Sin agente" : "OK";
      dom.lastCallMeta.hidden = false;
      dom.lastCallMeta.textContent = `${formatDate(data.chat.created_at)} · ${sourceLabel(source)} · ${actionLabel(action)} · ${formatDuration(data.latency_ms)} · ${badgeStatus}`;
    }

    if (action === "stop") haltPlayback({ clearQueue: true });
    if (speak) enqueueSpeech(speak);
    else if (action === "repeat" && state.speech.lastText) {
      enqueueSpeech(state.speech.lastText);
    }
    handleAgentAction(action);
    track("agent_call", {
      action,
      source,
      latency_ms: data && data.latency_ms,
      fallback: Boolean(data && data.fallback),
      chat_id: data && data.chat ? data.chat.id : null,
    });
    if (state.asr.handsFree) {
      if (state.asr.awaitingWake) {
        setListenStatus("Micrófono cerrado. Esperando la respuesta…", "active");
      } else {
        setListenStatus("Di “Acompaña” y tu orden. Al terminar, el micrófono se cierra.", "active");
      }
    }
  }

  async function recordErrorChat(text, message, source) {
    try {
      const response = await fetchWithTimeout(
        "/api/chats",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_text: text,
            answer: message,
            action: "error",
            source: source || "system",
            status: "error",
            meta: { latency_ms: null },
          }),
        },
        6000
      );
      if (response.ok) {
        state.chats.loaded = false;
        if (state.view === "chats") loadChats();
      }
    } catch (err) {
      /* the error is already visible in the live log */
    }
  }

  function askAgent(text, options = {}) {
    const clean = String(text == null ? "" : text).trim();
    if (!clean) return;

    if (dom.agentLog) dom.agentLog.replaceChildren();
    addTurn("user", clean);
    const pending = addPendingTurn();
    state.agent.pending += 1;
    refreshAgentState();
    const source = options.source || agentSource();

    state.agent.chain = state.agent.chain
      .then(() => runAgent(clean, pending, { ...options, source }))
      .catch((err) => {
        const message = describeAgentError(err);
        addTurn("system", message, pending);
        recordErrorChat(clean, message, source);
        track("agent_error", { message, source });
      })
      .finally(() => {
        state.agent.pending = Math.max(0, state.agent.pending - 1);
        refreshAgentState();
        if (state.asr.handsFree && state.asr.awaitingWake) {
          window.setTimeout(maybeResumeHandsFreeWake, 700);
        }
      });
  }

  function sourceLabel(source) {
    return {
      hands_free: "Manos libres",
      voice: "Voz",
      text: "Texto",
      quick: "Acción rápida",
      system: "Sistema",
      self_test: "Autodiagnóstico",
    }[source] || source || "Texto";
  }

  function actionLabel(action) {
    return {
      inspect_money: "Billete",
      read_text: "Lectura",
      count_start: "Conteo",
      count_stop: "Conteo",
      count_total: "Conteo",
      count_add: "Conteo",
      reminder_set: "Recordatorio",
      reminder_list: "Recordatorios",
      reminder_cancel: "Recordatorio",
      reminder_cancel_last: "Recordatorio",
      reminder_reschedule: "Recordatorio",
      reminder_clear: "Recordatorios",
      ledger_undo: "Conteo",
      ledger_reset: "Conteo",
      expense_add: "Gasto",
      expense_total: "Gastos",
      expense_list: "Gastos",
      calc_sum: "Cálculo",
      calc_percent: "Cálculo",
      calc_math: "Cálculo",
      calc_change: "Vueltas",
      time: "Hora",
      time_until: "Hora",
      help: "Ayuda",
      camera_start: "Cámara",
      camera_stop: "Cámara",
      hands_free_start: "Manos libres",
      hands_free_stop: "Manos libres",
      repeat: "Repetir",
      stop: "Silenciar",
      view_chats: "Navegación",
      view_metrics: "Navegación",
      view_settings: "Navegación",
      view_help: "Navegación",
      view_now: "Navegación",
      read_view: "Lectura de pantalla",
      system_status: "Estado",
      self_test: "Autodiagnóstico",
      chat_last: "Chat",
      threshold_set: "Ajuste",
      threshold_delta: "Ajuste",
      announce_on: "Ajuste",
      announce_off: "Ajuste",
      interface_voice_on: "Ajuste",
      interface_voice_off: "Ajuste",
      low_power_on: "Ajuste",
      low_power_off: "Ajuste",
      context_on: "Ajuste",
      context_off: "Ajuste",
      text_large: "Ajuste",
      text_normal: "Ajuste",
      theme_light: "Ajuste",
      theme_dark: "Ajuste",
      error: "Error",
      none: "Conversación",
    }[action] || action || "Conversación";
  }

  /* ---------- chats ---------- */

  async function loadChats() {
    if (!dom.chatList) return;
    const query = dom.chatSearch ? dom.chatSearch.value.trim() : "";
    try {
      const response = await fetchWithTimeout(
        `/api/chats?limit=100&query=${encodeURIComponent(query)}`,
        { cache: "no-store" },
        8000
      );
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      state.chats.items = Array.isArray(data.chats) ? data.chats : [];
      state.chats.loaded = true;
      renderChats(Number(data.total) || state.chats.items.length);
    } catch (err) {
      setText(dom.chatsCount, "No pude cargar los chats.");
    }
  }

  function renderChats(total = null) {
    if (!dom.chatList) return;
    dom.chatList.replaceChildren();
    const items = state.chats.items;
    dom.chatsCount.textContent = total == null
      ? `${items.length} ${items.length === 1 ? "chat" : "chats"}`
      : `${items.length} de ${total} ${total === 1 ? "chat" : "chats"}`;
    if (!items.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "Todavía no hay llamadas guardadas. Pulsa Manos libres y habla, o escribe una pregunta.";
      dom.chatList.append(empty);
      return;
    }
    for (const chat of items) {
      const wrapper = document.createElement("div");
      wrapper.setAttribute("role", "listitem");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "chat-item";
      button.dataset.chatId = chat.id;
      button.setAttribute("aria-current", chat.id === state.chats.selectedId ? "true" : "false");

      const top = document.createElement("span");
      top.className = "chat-item__top";
      const title = document.createElement("span");
      title.className = "chat-item__title";
      title.textContent = chat.title;
      const time = document.createElement("span");
      time.className = "chat-item__time";
      time.textContent = formatClock(chat.created_at);
      top.append(title, time);

      const preview = document.createElement("span");
      preview.className = "chat-item__preview";
      preview.textContent = chat.preview || "";

      const meta = document.createElement("span");
      meta.className = "chat-item__meta";
      const sourceBadge = document.createElement("span");
      sourceBadge.className = "badge";
      sourceBadge.textContent = sourceLabel(chat.source);
      const statusBadge = document.createElement("span");
      statusBadge.className = "badge";
      statusBadge.dataset.tone = chat.status === "error" ? "error" : chat.status === "fallback" ? "warn" : "ok";
      statusBadge.textContent = chat.status === "error" ? "Error" : chat.status === "fallback" ? "Sin agente" : "OK";
      const latency = document.createElement("span");
      latency.textContent = chat.meta && chat.meta.latency_ms ? formatDuration(chat.meta.latency_ms) : "—";
      meta.append(sourceBadge, statusBadge, latency);

      button.append(top, preview, meta);
      button.addEventListener("click", () => openChat(chat.id));
      wrapper.append(button);
      dom.chatList.append(wrapper);
    }
  }

  function updateChatSelection() {
    if (!dom.chatList) return;
    for (const button of dom.chatList.querySelectorAll(".chat-item")) {
      button.setAttribute(
        "aria-current",
        button.dataset.chatId === state.chats.selectedId ? "true" : "false"
      );
    }
  }

  async function openChat(chatId) {
    try {
      const response = await fetchWithTimeout(`/api/chats/${encodeURIComponent(chatId)}`, { cache: "no-store" }, 8000);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const chat = await response.json();
      state.chats.selectedId = chat.id;
      updateChatSelection();
      renderChatDetail(chat);
      track("chat_open", { chat_id: chat.id, action: chat.action, source: chat.source });
    } catch (err) {
      showToast("No pude abrir ese chat.", "error");
      announce("No pude abrir ese chat.");
    }
  }

  function renderChatDetail(chat) {
    if (!dom.chatDetailContent || !dom.chatDetailEmpty) return;
    dom.chatDetailEmpty.hidden = true;
    dom.chatDetailContent.hidden = false;
    const layout = dom.chatDetail.closest(".chats-layout");
    if (layout) layout.dataset.selected = "true";
    dom.chatDetailTitle.textContent = chat.title;
    dom.chatDetailTitle.setAttribute("tabindex", "-1");
    const status = chat.status === "error" ? "Error" : chat.status === "fallback" ? "Sin agente" : "Correcto";
    const latency = chat.meta && chat.meta.latency_ms ? formatDuration(chat.meta.latency_ms) : "—";
    const toolLabel = chat.meta && chat.meta.tool ? ` · ${chat.meta.tool}` : "";
    dom.chatDetailMeta.textContent = `${formatDate(chat.created_at)} · ${sourceLabel(chat.source)} · ${actionLabel(chat.action)} · ${status} · ${latency}${toolLabel}`;

    dom.chatDetailMessages.replaceChildren();
    for (const message of chat.messages || []) {
      const article = document.createElement("article");
      article.className = "message";
      article.dataset.role = message.role;
      const role = document.createElement("p");
      role.className = "message__role";
      role.textContent = message.role === "user" ? "Tú" : "Acompaña";
      const text = document.createElement("p");
      text.className = "message__text";
      text.textContent = message.content;
      article.append(role, text);
      dom.chatDetailMessages.append(article);
    }

    const lastAssistant = [...(chat.messages || [])].reverse().find((item) => item.role === "assistant");
    const firstUser = (chat.messages || []).find((item) => item.role === "user");
    dom.chatContinue.dataset.chatId = chat.id;
    dom.chatRepeat.dataset.answer = lastAssistant ? lastAssistant.content : "";
    dom.chatReask.dataset.text = firstUser ? firstUser.content : "";
    dom.chatDelete.dataset.chatId = chat.id;
    dom.chatBack.hidden = false;
    focusElement(dom.chatDetailTitle);
  }

  function closeChatDetail() {
    if (!dom.chatDetailContent || !dom.chatDetailEmpty) return;
    state.chats.selectedId = null;
    dom.chatDetailContent.hidden = true;
    dom.chatDetailEmpty.hidden = false;
    dom.chatBack.hidden = true;
    const layout = dom.chatDetail.closest(".chats-layout");
    if (layout) layout.dataset.selected = "false";
    updateChatSelection();
    if (dom.chatSearch) focusElement(dom.chatSearch);
  }

  async function deleteChat(chatId) {
    const confirmed = await openConfirm(
      "Eliminar chat",
      "Se borrará esta llamada del historial local. No se puede deshacer.",
      "Eliminar"
    );
    if (!confirmed) return;
    try {
      const response = await fetchWithTimeout(`/api/chats/${encodeURIComponent(chatId)}`, { method: "DELETE" }, 8000);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      if (state.agent.chatId === chatId) state.agent.chatId = null;
      closeChatDetail();
      await loadChats();
      showToast("Chat eliminado.");
      announce("Chat eliminado.");
      track("chat_delete", { chat_id: chatId });
    } catch (err) {
      showToast("No pude eliminar el chat.", "error");
    }
  }

  async function clearChats() {
    const confirmed = await openConfirm(
      "Borrar todos los chats",
      "Se borrarán todas las llamadas del historial local. Las métricas se conservan. No se puede deshacer.",
      "Borrar todos"
    );
    if (!confirmed) return;
    try {
      const response = await fetchWithTimeout("/api/chats", { method: "DELETE" }, 10000);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      state.agent.chatId = null;
      state.agent.lastChat = null;
      state.chats.selectedId = null;
      closeChatDetail();
      await loadChats();
      showToast("Historial de chats borrado.");
      announce("Historial de chats borrado.");
      track("chats_clear", {});
    } catch (err) {
      showToast("No pude borrar los chats.", "error");
    }
  }

  function continueChat(chatId) {
    if (!chatId) return;
    state.agent.chatId = chatId;
    openView("now", { speak: false });
    announce("Continuando este chat. La próxima pregunta se añadirá a la misma conversación.");
    if (dom.newChat) dom.newChat.hidden = false;
    if (dom.textInput) focusElement(dom.textInput);
  }

  function startNewChat() {
    state.agent.chatId = null;
    if (dom.newChat) dom.newChat.hidden = true;
    announce("Chat nuevo. La próxima llamada quedará en un chat aparte.");
    if (dom.textInput) focusElement(dom.textInput);
  }

  /* ---------- metrics ---------- */

  function renderTable(container, headers, rows) {
    if (!container) return;
    container.replaceChildren();
    const table = document.createElement("table");
    table.className = "data-table";
    const thead = document.createElement("thead");
    const headRow = document.createElement("tr");
    for (const label of headers) {
      const th = document.createElement("th");
      th.scope = "col";
      th.textContent = label;
      headRow.append(th);
    }
    thead.append(headRow);
    const tbody = document.createElement("tbody");
    for (const row of rows) {
      const tr = document.createElement("tr");
      for (const cell of row) {
        const td = document.createElement("td");
        if (cell && typeof cell === "object") {
          td.textContent = cell.text;
          if (cell.className) td.className = cell.className;
        } else {
          td.textContent = cell == null ? "—" : String(cell);
        }
        tr.append(td);
      }
      tbody.append(tr);
    }
    table.append(thead, tbody);
    container.append(table);
  }

  function renderBarRows(container, values) {
    if (!container) return;
    container.replaceChildren();
    const entries = Object.entries(values || {})
      .map(([key, value]) => [key, Number(value) || 0])
      .sort((a, b) => b[1] - a[1]);
    if (!entries.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "Sin datos todavía.";
      container.append(empty);
      return;
    }
    const max = Math.max(...entries.map((entry) => entry[1]), 1);
    for (const [label, value] of entries) {
      const row = document.createElement("div");
      row.className = "bar-row";
      const name = document.createElement("span");
      name.textContent = label === "null" ? "Sin clase" : label;
      const track = document.createElement("span");
      track.className = "bar-row__track";
      const fill = document.createElement("span");
      fill.className = "bar-row__fill";
      fill.style.width = `${Math.max(3, Math.round((value / max) * 100))}%`;
      track.append(fill);
      const number = document.createElement("span");
      number.className = "bar-row__value";
      number.textContent = String(value);
      row.append(name, track, number);
      container.append(row);
    }
  }

  function renderResourceGrid(container, diagnostics) {
    if (!container) return;
    container.replaceChildren();
    if (!diagnostics) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "Sin datos del sistema.";
      container.append(empty);
      return;
    }
    const memory = diagnostics.memory || {};
    const disk = diagnostics.disk || {};
    const platform = diagnostics.platform || {};
    const items = [
      ["CPU", platform.cpu_count ? `${platform.cpu_count} núcleos` : "—"],
      ["Carga", diagnostics.cpu ? `${diagnostics.cpu.load_1} / ${diagnostics.cpu.load_5}` : "—"],
      ["Memoria", memory.used_percent != null ? `${memory.used_percent} %` : "—"],
      ["RAM libre", formatBytes(memory.available_bytes)],
      ["Temperatura", diagnostics.temperature_c != null ? `${diagnostics.temperature_c} °C` : "—"],
      ["Disco usado", disk.used_percent != null ? `${disk.used_percent} %` : "—"],
      ["Disco libre", formatBytes(disk.free_bytes)],
      ["Uptime", diagnostics.uptime_s ? formatDuration(diagnostics.uptime_s * 1000) : "—"],
      ["Máquina", `${platform.machine || "—"} · ${platform.system || "—"}`],
      ["Datos chats", formatBytes(diagnostics.data && diagnostics.data.chats_bytes)],
      ["Datos métricas", formatBytes(diagnostics.data && diagnostics.data.metrics_bytes)],
    ];
    const grid = document.createElement("div");
    grid.className = "resource-grid";
    for (const [label, value] of items) {
      const card = document.createElement("div");
      card.className = "resource";
      const labelEl = document.createElement("p");
      labelEl.className = "resource__label";
      labelEl.textContent = label;
      const valueEl = document.createElement("p");
      valueEl.className = "resource__value";
      valueEl.textContent = value;
      card.append(labelEl, valueEl);
      grid.append(card);
    }
    container.append(grid);
    if (Array.isArray(diagnostics.models) && diagnostics.models.length) {
      const title = document.createElement("h3");
      title.textContent = "Archivos de modelos";
      const box = document.createElement("div");
      renderTable(
        box,
        ["Modelo", "Tamaño", "Estado"],
        diagnostics.models.map((model) => [
          model.name,
          formatBytes(model.bytes),
          model.ready ? "Listo" : "Falta",
        ])
      );
      container.append(title, box);
    }
  }

  function renderRecent(container, data) {
    if (!container) return;
    const rows = (data.recent || []).slice(0, 20).map((event) => {
      const details = [];
      for (const key of ["action", "source", "name", "view", "denomination", "confidence", "ms", "ok", "status", "candidates", "detections"]) {
        if (event[key] === undefined || event[key] === null) continue;
        details.push(`${key}=${event[key]}`);
      }
      return [formatClock(event.ts), event.event, details.join(" · ") || "—"];
    });
    renderTable(container, ["Hora", "Evento", "Detalle"], rows);
  }

  function renderMetrics() {
    const data = state.dashboard.data;
    const diagnostics = state.dashboard.diagnostics;
    if (!data) return;
    const totals = data.totals || {};
    const uiNames = (data.ui && data.ui.names) || {};
    setText(dom.metricAgentCalls, String(totals.agent_calls || 0));
    setText(dom.metricHandsfree, String(uiNames.hands_free_start || 0));
    setText(dom.metricSuccess, String((data.vision && data.vision.statuses && data.vision.statuses.single) || 0));
    setText(dom.metricVisionMs, formatDuration(data.vision && data.vision.p50_ms));
    setText(dom.metricAgentMs, formatDuration(data.agent && data.agent.p50_ms));
    setText(dom.metricTtsMs, formatDuration(data.tts && data.tts.p50_ms));

    const threshold = Math.round(Number(state.settings.confidence_threshold || 0.9) * 100);
    const visionRows = [
      ["Umbral actual", `${threshold} %`],
      ["Detector", "YOLO26n 1 clase · mAP50-95 0,9552"],
      ["Clasificador", "YOLO26n-cls · exactitud 0,9959 · vertical 0,9975"],
      ["Muestras de visión", String(totals.vision_frames || 0)],
      ["Anuncios ≥ umbral", String((data.vision && data.vision.statuses && data.vision.statuses.single) || 0)],
      ["Con candidato", String((data.vision && data.vision.candidates_total) || 0)],
      ["Latencia p50 / p95", `${formatDuration(data.vision && data.vision.p50_ms)} / ${formatDuration(data.vision && data.vision.p95_ms)}`],
      ["Confianza media", data.vision && data.vision.confidence_avg != null ? `${Math.round(data.vision.confidence_avg * 100)} %` : "—"],
      ["Confianza p95", data.vision && data.vision.confidence_p95 != null ? `${Math.round(data.vision.confidence_p95 * 100)} %` : "—"],
    ];
    renderTable(dom.modelMetrics, ["Métrica", "Valor"], visionRows);
    const denomBox = document.createElement("div");
    denomBox.className = "metrics-bars";
    renderBarRows(denomBox, data.vision && data.vision.denominations);
    dom.modelMetrics.append(denomBox);

    const actionRows = Object.entries((data.agent && data.agent.actions) || {})
      .sort((a, b) => b[1] - a[1])
      .map(([name, count]) => [actionLabel(name), String(count)]);
    const agentRows = [
      ["Llamadas", String(totals.agent_calls || 0)],
      ["Latencia p50 / p95", `${formatDuration(data.agent && data.agent.p50_ms)} / ${formatDuration(data.agent && data.agent.p95_ms)}`],
      ["Sin agente (fallback)", String((data.agent && data.agent.ok && data.agent.ok.false) || 0)],
      ["Correctas", String((data.agent && data.agent.ok && data.agent.ok.true) || 0)],
    ];
    renderTable(dom.agentMetrics, ["Métrica", "Valor"], agentRows);
    const sourceBox = document.createElement("div");
    sourceBox.className = "metrics-bars";
    renderBarRows(sourceBox, data.agent && data.agent.sources);
    dom.agentMetrics.append(sourceBox);
    const actionsTitle = document.createElement("h3");
    actionsTitle.textContent = "Acciones";
    dom.agentMetrics.append(actionsTitle);
    const actionsBox = document.createElement("div");
    actionsBox.className = "metrics-bars";
    renderBarRows(actionsBox, Object.fromEntries(actionRows.map(([label, count]) => [label, count])));
    dom.agentMetrics.append(actionsBox);

    const voiceRows = [
      ["Finalizaciones de voz", String((data.asr && data.asr.count) || 0)],
      ["Duración media de escucha", formatDuration(data.asr && data.asr.avg_ms)],
      ["Latencia final p95", formatDuration(data.asr_final && data.asr_final.p95_ms)],
      ["Síntesis de voz p50 / p95", `${formatDuration(data.tts && data.tts.p50_ms)} / ${formatDuration(data.tts && data.tts.p95_ms)}`],
      ["Activaciones manos libres", String(uiNames.hands_free_start || 0)],
      ["Comandos por voz", String(uiNames.voice_final || 0)],
      ["Detecciones de voz (VAD)", String(uiNames.vad_speech_start || 0)],
      ["Cortes por VAD", String(uiNames.vad_end || 0)],
      ["Limpiezas por silencio", String(uiNames.vad_silence_reset || 0)],
      ["Conteo manual", String(uiNames.count_manual || 0)],
      ["Errores de voz", String((uiNames.voice_error || 0) + (uiNames.agent_error || 0))],
    ];
    renderTable(dom.voiceMetrics, ["Métrica", "Valor"], voiceRows);

    const uiRows = [
      ["Aperturas de guía", String(uiNames.onboarding_start || 0)],
      ["Guías completadas", String(uiNames.onboarding_done || 0)],
      ["Chats abiertos", String(uiNames.chat_open || 0)],
      ["Ajustes cambiados", String(uiNames.settings_change || 0)],
      ["Errores de cámara", String(uiNames.camera_error || 0)],
      ["Errores de voz", String(uiNames.voice_error || 0)],
      ["Errores del agente", String(uiNames.agent_error || 0)],
      ["Autodiagnósticos", String(totals.self_tests || 0)],
    ];
    renderTable(dom.uiMetrics, ["Métrica", "Valor"], uiRows);
    const viewsTitle = document.createElement("h3");
    viewsTitle.textContent = "Vistas abiertas";
    dom.uiMetrics.append(viewsTitle);
    const viewsBox = document.createElement("div");
    viewsBox.className = "metrics-bars";
    renderBarRows(viewsBox, data.ui && data.ui.views);
    dom.uiMetrics.append(viewsBox);

    renderResourceGrid(dom.diagnostics, diagnostics);
    renderRecent(dom.metricsRecent, data);
    setText(
      dom.metricsUpdated,
      `Actualizado ${new Date().toLocaleTimeString("es-CO")} · ventana: todo el historial`
    );
  }

  async function loadMetrics(force = false) {
    if (state.dashboard.loading && !force) return;
    state.dashboard.loading = true;
    try {
      const [metricsResponse, diagnosticsResponse] = await Promise.all([
        fetchWithTimeout("/api/metrics?limit=20", { cache: "no-store" }, 8000),
        fetchWithTimeout("/api/diagnostics", { cache: "no-store" }, 8000),
      ]);
      if (metricsResponse.ok) state.dashboard.data = await metricsResponse.json();
      if (diagnosticsResponse.ok) state.dashboard.diagnostics = await diagnosticsResponse.json();
      state.dashboard.lastUpdated = Date.now();
      renderMetrics();
      renderSettingsSystem();
    } catch (err) {
      setText(dom.metricsUpdated, "No pude cargar las métricas.");
    } finally {
      state.dashboard.loading = false;
      window.clearTimeout(state.dashboard.timer);
      if (state.view === "metrics" && !document.hidden) {
        state.dashboard.timer = window.setTimeout(() => loadMetrics(true), 5000);
      }
    }
  }

  function renderSelfTest(data) {
    if (!dom.selfTestResult) return;
    dom.selfTestResult.hidden = false;
    dom.selfTestResult.dataset.state = data.ok ? "ok" : "error";
    dom.selfTestResult.replaceChildren();
    const head = document.createElement("div");
    head.className = "self-test__head";
    const title = document.createElement("h3");
    title.textContent = data.ok ? "Autodiagnóstico correcto" : "Autodiagnóstico con fallos";
    const total = document.createElement("span");
    total.className = "badge";
    total.dataset.tone = data.ok ? "ok" : "error";
    total.textContent = `${data.duration_ms} ms`;
    head.append(title, total);
    const list = document.createElement("ul");
    list.className = "check-list";
    for (const check of data.checks || []) {
      const item = document.createElement("li");
      const mark = document.createElement("span");
      mark.className = "check-list__mark";
      mark.dataset.ok = check.ok ? "true" : "false";
      mark.textContent = check.ok ? "OK" : "FALLA";
      const body = document.createElement("span");
      const label = document.createElement("strong");
      label.textContent = check.label;
      const detail = document.createElement("span");
      detail.className = "check-list__detail";
      detail.textContent = ` — ${check.detail} (${check.ms} ms)`;
      body.append(label, detail);
      item.append(mark, body);
      list.append(item);
    }
    dom.selfTestResult.append(head, list);
  }

  async function runSelfTest() {
    if (!dom.selfTestRun) return;
    dom.selfTestRun.disabled = true;
    const original = dom.selfTestRun.textContent;
    dom.selfTestRun.textContent = "Ejecutando…";
    try {
      const response = await fetchWithTimeout("/api/self-test", { cache: "no-store" }, 30000);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      renderSelfTest(data);
      const failed = (data.checks || []).filter((check) => !check.ok);
      if (data.ok) {
        announce("Autodiagnóstico completo. Todo funciona.");
      } else {
        announce(`Autodiagnóstico con ${failed.length} fallos: ${failed.map((check) => check.label).join(", ")}.`);
      }
      track("self_test", { ok: data.ok, checks: (data.checks || []).length });
    } catch (err) {
      dom.selfTestResult.hidden = false;
      dom.selfTestResult.dataset.state = "error";
      dom.selfTestResult.replaceChildren();
      const message = document.createElement("p");
      message.textContent = "No pude ejecutar el autodiagnóstico. Revisa que el servidor local esté activo.";
      dom.selfTestResult.append(message);
      announce(message.textContent);
    } finally {
      dom.selfTestRun.disabled = false;
      dom.selfTestRun.textContent = original;
    }
  }

  async function speakSystemStatus() {
    let diagnostics = state.dashboard.diagnostics;
    if (!diagnostics) {
      try {
        const response = await fetchWithTimeout("/api/diagnostics", { cache: "no-store" }, 6000);
        if (response.ok) diagnostics = await response.json();
      } catch (err) {
        diagnostics = null;
      }
      state.dashboard.diagnostics = diagnostics;
    }
    const ready = MODEL_META.filter((key) => state.health && state.health[key] && state.health[key].ready).length;
    if (!diagnostics) {
      announce(`Sistema local. ${ready} de ${MODEL_META.length} modelos listos. No pude leer los recursos del equipo.`);
      return;
    }
    const memory = diagnostics.memory || {};
    const temperature = diagnostics.temperature_c;
    const disk = diagnostics.disk || {};
    announce(
      `Sistema local. ${ready} de ${MODEL_META.length} modelos listos. ` +
      `Memoria usada ${memory.used_percent != null ? Math.round(memory.used_percent) : "desconocida"} por ciento. ` +
      `Temperatura ${temperature != null ? `${Math.round(temperature)} grados` : "no disponible"}. ` +
      `Disco usado ${disk.used_percent != null ? Math.round(disk.used_percent) : "desconocido"} por ciento.`
    );
  }

  /* ---------- settings ---------- */

  async function loadSettingsPanel() {
    const revision = state.settingsRevision;
    try {
      const [settingsResponse, diagnosticsResponse] = await Promise.all([
        fetchWithTimeout("/api/settings", { cache: "no-store" }, 6000),
        fetchWithTimeout("/api/diagnostics", { cache: "no-store" }, 6000),
      ]);
      let changed = false;
      if (settingsResponse.ok) {
        const data = await settingsResponse.json();
        if (data && data.settings && state.settingsRevision === revision) {
          state.settings = { ...state.settings, ...data.settings };
          changed = true;
        }
      }
      if (diagnosticsResponse.ok) state.dashboard.diagnostics = await diagnosticsResponse.json();
      syncSettingsControls();
      if (changed) applyUiPreferences();
      renderSettingsSystem();
    } catch (err) {
      setText(dom.settingsSaveStatus, "No pude cargar los ajustes del servidor.");
    }
  }

  function syncSettingsControls() {
    const thresholdPct = Math.round(Number(state.settings.confidence_threshold || 0.9) * 100);
    if (dom.settingThreshold) dom.settingThreshold.value = String(thresholdPct);
    setText(dom.settingThresholdValue, `${thresholdPct} %`);
    if (dom.settingFps) dom.settingFps.value = String(state.settings.camera_fps || 6);
    if (dom.settingAnnounce) dom.settingAnnounce.checked = state.settings.announce_detections !== false;
    if (dom.settingInterfaceVoice) dom.settingInterfaceVoice.checked = state.settings.interface_voice !== false;
    if (dom.settingLowPower) dom.settingLowPower.checked = Boolean(state.settings.low_power);
    if (dom.settingContext) dom.settingContext.value = state.settings.context_mode || "off";
    if (dom.settingTheme) dom.settingTheme.value = state.settings.theme || "dark";
    if (dom.settingText) {
      const scale = Number(state.settings.text_scale) || 1;
      dom.settingText.value = scale >= 1.3 ? "1.3" : scale >= 1.15 ? "1.15" : "1";
    }
  }

  function setSaveStatus(text, tone = "ok") {
    if (!dom.settingsSaveStatus) return;
    dom.settingsSaveStatus.textContent = text;
    dom.settingsSaveStatus.dataset.tone = tone;
  }

  async function saveSettings(payload, message = "Guardado.") {
    state.settingsRevision += 1;
    state.settings = { ...state.settings, ...payload };
    applyUiPreferences();
    try {
      const response = await fetchWithTimeout(
        "/api/settings",
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
        8000
      );
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (data && data.settings) state.settings = { ...state.settings, ...data.settings };
      syncSettingsControls();
      setSaveStatus(message);
      setThreshold(state.settings.confidence_threshold);
      track("settings_change", payload);
    } catch (err) {
      setSaveStatus("No pude guardar ese ajuste.", "error");
      announce("No pude guardar ese ajuste.");
    }
  }

  function applyTheme(theme = state.settings.theme) {
    let resolved = theme || "dark";
    if (resolved === "auto") {
      resolved = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches
        ? "light"
        : "dark";
    }
    if (resolved !== "light") resolved = "dark";
    document.documentElement.dataset.theme = resolved;
    try {
      window.localStorage.setItem("acompania.theme", state.settings.theme || resolved);
    } catch (err) {
      /* storage can be unavailable */
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", resolved === "light" ? "#f7f1e4" : "#0c0f12");
  }

  function applyTextSize(scale = state.settings.text_scale) {
    const value = Number(scale) || 1;
    document.documentElement.dataset.textSize =
      value >= 1.3 ? "xlarge" : value >= 1.15 ? "large" : "normal";
    try {
      window.localStorage.setItem("acompania.text", String(value));
    } catch (err) {
      /* storage can be unavailable */
    }
  }

  function applyUiPreferences() {
    applyTheme(state.settings.theme);
    applyTextSize(state.settings.text_scale);
    setThreshold(state.settings.confidence_threshold);
  }

  function renderSettingsSystem() {
    if (!dom.settingsHealth) return;
    const health = state.health;
    const diagnostics = state.dashboard.diagnostics;
    dom.settingsHealth.replaceChildren();
    if (!health) {
      const message = document.createElement("p");
      message.className = "muted";
      message.textContent = "Sin conexión con el servidor local.";
      dom.settingsHealth.append(message);
    } else {
      const rows = MODEL_META.map((key) => {
        const item = health[key] || {};
        const label = key === "vision" ? "Visión" : key === "asr" ? "Escucha" : key === "tts" ? "Voz" : key === "ocr" ? "Texto" : "Agente";
        return [{ text: label }, { text: item.ready ? "Listo" : "No disponible" }];
      });
      renderTable(dom.settingsHealth, ["Servicio", "Estado"], rows);
      const extra = document.createElement("p");
      extra.className = "muted";
      extra.textContent =
        `Agente: ${health.agent && health.agent.model ? health.agent.model : "—"} · ` +
        `Visión: ${health.vision && health.vision.model ? health.vision.model : "—"} · ` +
        `Escucha: ${health.asr && health.asr.model ? health.asr.model : "—"} · ` +
        `Voz: ${health.tts && health.tts.model ? health.tts.model : "—"} · ` +
        `Texto: ${health.ocr && health.ocr.model ? health.ocr.model : "—"}`;
      dom.settingsHealth.append(extra);
      const extra2 = document.createElement("p");
      extra2.className = "muted";
      extra2.textContent = `Versión ${health.version || "—"} · umbral ${Math.round(Number(state.settings.confidence_threshold) * 100)} % · ${state.settings.camera_fps} fps · ${state.settings.low_power ? "bajo consumo" : "consumo normal"}`;
      dom.settingsHealth.append(extra2);
    }
    renderResourceGrid(dom.settingsDiagnostics, diagnostics);
  }

  function stopMicTest() {
    if (state.micTest.raf) {
      cancelAnimationFrame(state.micTest.raf);
      state.micTest.raf = 0;
    }
    if (state.micTest.ctx) {
      try {
        state.micTest.ctx.close();
      } catch (err) {
        /* noop */
      }
      state.micTest.ctx = null;
    }
    if (state.micTest.stream) {
      for (const track of state.micTest.stream.getTracks()) {
        try {
          track.stop();
        } catch (err) {
          /* noop */
        }
      }
      state.micTest.stream = null;
    }
    if (dom.micLevel) dom.micLevel.style.width = "0%";
  }

  async function testMic() {
    stopMicTest();
    setText(dom.testMicStatus, "Pidiendo permiso…");
    try {
      ensureSecureContext();
      const stream = await getUserMediaWithTimeout(
        { audio: { channelCount: { ideal: 1 }, echoCancellation: true, noiseSuppression: true } },
        { code: "mic-test", message: "El navegador no respondió al permiso del micrófono." }
      );
      state.micTest.stream = stream;
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) throw new Error("Este navegador no puede analizar el audio.");
      const ctx = new AudioCtx();
      state.micTest.ctx = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);
      const data = new Uint8Array(analyser.fftSize);
      let peak = 0;
      const tick = () => {
        if (!state.micTest.stream) return;
        analyser.getByteTimeDomainData(data);
        let max = 0;
        for (const value of data) max = Math.max(max, Math.abs(value - 128));
        peak = Math.max(peak, max);
        if (dom.micLevel) dom.micLevel.style.width = `${Math.min(100, Math.round((max / 128) * 100))}%`;
        state.micTest.raf = requestAnimationFrame(tick);
      };
      tick();
      setText(dom.testMicStatus, "Micrófono funcionando. Habla para ver el nivel.");
      window.setTimeout(() => {
        if (!state.micTest.stream) return;
        stopMicTest();
        setText(
          dom.testMicStatus,
          peak > 4
            ? "Micrófono funcionando. Se detectó sonido."
            : "Micrófono abierto, pero no detecté sonido. Acércate y vuelve a probar."
        );
      }, 5000);
      track("mic_test", { ok: true });
    } catch (err) {
      stopMicTest();
      const info = describeAsrError(err);
      setText(dom.testMicStatus, info);
      announce(info);
      track("mic_test", { ok: false, code: err && err.code });
    }
  }

  function testSpeaker() {
    setText(dom.testSpeakerStatus, "Reproduciendo prueba…");
    enqueueSpeech("Prueba de voz. Si me escuchas, el altavoz funciona.");
    window.setTimeout(() => {
      if (dom.testSpeakerStatus && dom.testSpeakerStatus.textContent === "Reproduciendo prueba…") {
        setText(dom.testSpeakerStatus, "Si no lo escuchaste, revisa el volumen y la salida de audio.");
      }
    }, 5000);
    track("speaker_test", {});
  }

  async function testCamera() {
    setText(dom.testCameraStatus, "Encendiendo la cámara…");
    try {
      if (!state.camera.active) await startCamera();
      window.setTimeout(() => {
        setText(
          dom.testCameraStatus,
          state.camera.active
            ? "Cámara encendida. Enfoca un billete para probar la visión."
            : "No pude encender la cámara. Revisa el permiso."
        );
      }, 800);
    } catch (err) {
      const info = describeCameraError(err);
      setText(dom.testCameraStatus, info.message || "No pude encender la cámara.");
    }
  }

  function bindSettingsEvents() {
    if (dom.settingThreshold) {
      dom.settingThreshold.addEventListener("input", () => {
        const pct = Number(dom.settingThreshold.value) || 90;
        state.settings.confidence_threshold = pct / 100;
        setText(dom.settingThresholdValue, `${pct} %`);
        setThreshold(pct / 100);
      });
      dom.settingThreshold.addEventListener("change", () => {
        const pct = Number(dom.settingThreshold.value) || 90;
        saveSettings({ confidence_threshold: pct / 100 }, `Umbral en ${pct} %.`);
      });
    }
    if (dom.settingFps) {
      dom.settingFps.addEventListener("change", () => {
        const fps = Number(dom.settingFps.value) || 6;
        saveSettings({ camera_fps: fps }, `${fps} fotogramas por segundo.`);
      });
    }
    for (const [element, key, message] of [
      [dom.settingAnnounce, "announce_detections", "Anuncios actualizados."],
      [dom.settingInterfaceVoice, "interface_voice", "Voz de la interfaz actualizada."],
      [dom.settingLowPower, "low_power", "Modo bajo consumo actualizado."],
    ]) {
      if (!element) continue;
      element.addEventListener("change", () => {
        saveSettings({ [key]: element.checked }, message);
      });
    }
    if (dom.settingContext) {
      dom.settingContext.addEventListener("change", () => {
        saveSettings({ context_mode: dom.settingContext.value }, "Contexto actualizado.");
      });
    }
    if (dom.settingTheme) {
      dom.settingTheme.addEventListener("change", () => {
        saveSettings({ theme: dom.settingTheme.value }, "Tema actualizado.");
        applyTheme(dom.settingTheme.value);
      });
    }
    if (dom.settingText) {
      dom.settingText.addEventListener("change", () => {
        const scale = Number(dom.settingText.value) || 1;
        saveSettings({ text_scale: scale }, "Tamaño de texto actualizado.");
        applyTextSize(scale);
      });
    }
    if (dom.testMic) dom.testMic.addEventListener("click", testMic);
    if (dom.testSpeaker) dom.testSpeaker.addEventListener("click", testSpeaker);
    if (dom.testCamera) dom.testCamera.addEventListener("click", testCamera);
    if (dom.settingsClearChats) dom.settingsClearChats.addEventListener("click", clearChats);
    if (dom.settingsResetLedger) {
      dom.settingsResetLedger.addEventListener("click", async () => {
        const confirmed = await openConfirm("Reiniciar conteo", "Se borrarán los billetes contados, pero no los chats.", "Reiniciar");
        if (!confirmed) return;
        try {
          const response = await fetchWithTimeout("/api/ledger/reset", { method: "POST" }, 6000);
          if (response.ok) renderCount(await response.json());
          showToast("Conteo reiniciado.");
          announce("Conteo reiniciado.");
        } catch (err) {
          showToast("No pude reiniciar el conteo.", "error");
        }
      });
    }
    if (dom.settingsClearReminders) {
      dom.settingsClearReminders.addEventListener("click", async () => {
        const confirmed = await openConfirm("Borrar recordatorios", "Se borrarán todos los recordatorios, alarmas y temporizadores pendientes.", "Borrar");
        if (!confirmed) return;
        try {
          const response = await fetchWithTimeout("/api/reminders", { method: "DELETE" }, 6000);
          if (response.ok) {
            showToast("Recordatorios borrados.");
            announce("Recordatorios borrados.");
          }
        } catch (err) {
          showToast("No pude borrar los recordatorios.", "error");
        }
      });
    }
    if (dom.settingsClearExpenses) {
      dom.settingsClearExpenses.addEventListener("click", async () => {
        const confirmed = await openConfirm("Borrar gastos", "Se borrarán los gastos anotados hoy.", "Borrar");
        if (!confirmed) return;
        try {
          const response = await fetchWithTimeout("/api/expenses", { method: "DELETE" }, 6000);
          if (response.ok) {
            showToast("Gastos borrados.");
            announce("Gastos borrados.");
          }
        } catch (err) {
          showToast("No pude borrar los gastos.", "error");
        }
      });
    }
    if (dom.settingsResetOnboarding) {
      dom.settingsResetOnboarding.addEventListener("click", () => openOnboarding(true));
    }
    if (dom.settingsRefreshHealth) {
      dom.settingsRefreshHealth.addEventListener("click", async () => {
        setText(dom.settingsSaveStatus, "Comprobando…");
        await refreshHealth();
        await loadSettingsPanel();
        setSaveStatus("Comprobación terminada.");
        announce("Comprobación terminada.");
      });
    }
    for (const link of [dom.settingsExportChats, dom.settingsExportMetrics, dom.chatsExportMd, dom.chatsExportJson, dom.metricsExportJson, dom.metricsExportCsv]) {
      if (link) link.addEventListener("click", () => track("export", { href: link.getAttribute("href") }));
    }
  }

  /* ---------- onboarding ---------- */

  const ONBOARDING_KEY = "acompania.onboarding.v1";

  const ONBOARDING_STEPS = [
    {
      title: "Bienvenido a Acompaña",
      speak:
        "Bienvenido a Acompaña. Soy un asistente local para personas con baja visión. Puedo decirte qué billete tienes, leer texto, contar billetes, poner recordatorios y conversar. Todo funciona sin internet. Pulsa Siguiente para aprender a usarme.",
      html:
        "<p>Estoy hecho para usarse con la voz. No necesitas ver la pantalla para empezar.</p>" +
        "<p class='onboard-callout'>Si prefieres oír esta guía, pulsa <strong>Escuchar</strong>. Puedes repetirla cuando quieras desde Ajustes.</p>" +
        "<p>Todo se queda en este equipo: la cámara, el micrófono, el texto y las respuestas.</p>",
    },
    {
      title: "Manos libres",
      speak:
        "El botón grande y redondo es Manos libres. Al pulsarlo, el micrófono queda abierto esperando la palabra Acompaña. Decí Acompaña y tu orden, por ejemplo: Acompaña, ¿qué billete tengo? Al terminar, el micrófono se cierra, la respuesta se dice en voz alta y para otra orden volvés a decir Acompaña. Pulsa el botón otra vez para terminar.",
      html:
        "<p>El botón grande y redondo es <strong>Manos libres</strong>.</p>" +
        "<ul><li>Púlsalo una vez: el micrófono queda abierto.</li><li>Di <strong>“Acompaña”</strong> y tu orden.</li><li>Vuelve a pulsarlo para terminar.</li></ul>" +
        "<p class='onboard-callout'>Ejemplo: “Acompaña, ¿qué billete tengo?”</p>",
    },
    {
      title: "La cámara",
      speak:
        "Para ver un billete, enciende la cámara y muestra un billete a la vez, a unos treinta centímetros, con luz pareja. Si la confianza no llega al noventa por ciento, te pediré que lo acerques en vez de arriesgar una denominación equivocada.",
      html:
        "<p>Enciende la cámara y muestra <strong>un billete a la vez</strong>, a unos 30 cm.</p>" +
        "<ul><li>Luz pareja, sin reflejos.</li><li>El billete extendido, no arrugado.</li><li>Si no hay confianza suficiente, te pido acercarlo.</li></ul>",
    },
    {
      title: "Órdenes que puedes decir",
      speak:
        "Puedes decir: qué billete tengo, lee el texto, empieza a contar, cuánto llevo, recuérdame a las cuatro y media tomar agua, qué hora es, abre los chats, abre las métricas, sube el umbral, lee la pantalla, estado del sistema, autodiagnóstico, o ayuda.",
      html:
        "<p>Algunas órdenes útiles:</p>" +
        "<ul><li>“¿Qué billete tengo?”</li><li>“Lee el texto”</li><li>“Empieza a contar” / “¿Cuánto llevo?”</li><li>“Recuérdame a las 4 y media tomar agua”</li><li>“Abre los chats” / “Abre las métricas” / “Abre los ajustes”</li><li>“Sube el umbral” / “Pon el umbral en 95”</li><li>“Lee la pantalla” / “Estado del sistema” / “Autodiagnóstico”</li><li>“Ayuda”</li></ul>",
    },
    {
      title: "Prueba los permisos",
      speak:
        "Vamos a probar el micrófono, la voz y la cámara. Pulsa cada botón. Si el navegador pide permiso, pulsa Permitir. En Brave puedes revisar los permisos en el candado de la barra de direcciones.",
      html:
        "<p>Pulsa cada botón. El navegador pedirá permiso la primera vez.</p>" +
        "<div class='onboard-permissions'>" +
        "<button class='btn' id='onboard-test-mic' type='button'>Probar micrófono</button>" +
        "<button class='btn' id='onboard-test-speaker' type='button'>Probar voz</button>" +
        "<button class='btn' id='onboard-test-camera' type='button'>Probar cámara</button>" +
        "</div>" +
        "<p id='onboard-test-status' role='status' aria-live='polite'></p>" +
        "<p class='onboard-callout'>Si el micrófono no abre, abre la página en <strong>localhost</strong> o <strong>127.0.0.1</strong>. Los navegadores exigen un contexto seguro.</p>",
    },
    {
      title: "Listo para empezar",
      speak:
        "La guía terminó. Pulsa Terminar y luego Manos libres. Si necesitas ayuda, di Acompaña, ayuda, o abre la sección Ayuda. Puedes repetir esta guía desde Ajustes.",
      html:
        "<p>Ya conoces lo esencial.</p>" +
        "<ul><li>Pulsa <strong>Manos libres</strong> y habla.</li><li>Enciende la cámara para los billetes.</li><li>Di <strong>“Acompaña, ayuda”</strong> cuando quieras.</li></ul>" +
        "<p class='onboard-callout'>La guía se puede repetir desde Ajustes o desde Ayuda.</p>",
    },
  ];

  function readOnboardingDone() {
    try {
      return window.localStorage.getItem(ONBOARDING_KEY) === "done";
    } catch (err) {
      return false;
    }
  }

  function writeOnboardingDone() {
    try {
      window.localStorage.setItem(ONBOARDING_KEY, "done");
    } catch (err) {
      /* private mode can block storage */
    }
  }

  function openOnboarding(force = false) {
    if (!dom.onboarding) return;
    if (!force && state.onboarding.done) return;
    state.onboarding.step = 0;
    state.onboarding.spoken = false;
    state.onboarding.open = true;
    renderOnboardingStep();
    if (typeof dom.onboarding.showModal === "function") {
      try {
        dom.onboarding.showModal();
      } catch (err) {
        return;
      }
    } else {
      dom.onboarding.setAttribute("open", "");
    }
    focusElement(dom.onboardingTitle);
    track("onboarding_start", { force });
  }

  function renderOnboardingStep() {
    const step = ONBOARDING_STEPS[state.onboarding.step];
    if (!step || !dom.onboardingBody) return;
    dom.onboardingTitle.textContent = step.title;
    dom.onboardingStepLabel.textContent = `Paso ${state.onboarding.step + 1} de ${ONBOARDING_STEPS.length}`;
    dom.onboardingBody.innerHTML = step.html;
    dom.onboardingPrev.disabled = state.onboarding.step === 0;
    dom.onboardingNext.textContent =
      state.onboarding.step === ONBOARDING_STEPS.length - 1
        ? "Terminar"
        : state.onboarding.step === 0
          ? "Empezar"
          : "Siguiente";
    const mic = document.getElementById("onboard-test-mic");
    const speaker = document.getElementById("onboard-test-speaker");
    const camera = document.getElementById("onboard-test-camera");
    if (mic) {
      mic.addEventListener("click", async () => {
        await testMic();
        const status = document.getElementById("onboard-test-status");
        if (status) status.textContent = dom.testMicStatus.textContent;
      });
    }
    if (speaker) {
      speaker.addEventListener("click", () => {
        testSpeaker();
        const status = document.getElementById("onboard-test-status");
        if (status) status.textContent = "Reproduciendo prueba de voz.";
      });
    }
    if (camera) {
      camera.addEventListener("click", async () => {
        await testCamera();
        const status = document.getElementById("onboard-test-status");
        if (status) status.textContent = dom.testCameraStatus.textContent;
      });
    }
  }

  function speakOnboardingStep() {
    const step = ONBOARDING_STEPS[state.onboarding.step];
    if (step) enqueueSpeech(step.speak);
  }

  function nextOnboardingStep() {
    if (state.onboarding.step >= ONBOARDING_STEPS.length - 1) {
      completeOnboarding();
      return;
    }
    state.onboarding.step += 1;
    renderOnboardingStep();
    speakOnboardingStep();
  }

  function previousOnboardingStep() {
    if (state.onboarding.step <= 0) return;
    state.onboarding.step -= 1;
    renderOnboardingStep();
    speakOnboardingStep();
  }

  function closeOnboarding() {
    state.onboarding.open = false;
    if (dom.onboarding && dom.onboarding.open) dom.onboarding.close();
    else if (dom.onboarding) dom.onboarding.removeAttribute("open");
    window.setTimeout(() => {
      if (state.view === "now" && dom.handsFree) {
        focusElement(dom.handsFree);
      } else {
        const view = dom.views[state.view];
        const heading = view ? view.querySelector("h1, h2") : null;
        if (heading) {
          heading.setAttribute("tabindex", "-1");
          focusElement(heading);
        }
      }
    }, 0);
  }

  function completeOnboarding() {
    writeOnboardingDone();
    state.onboarding.done = true;
    state.onboarding.open = false;
    closeOnboarding();
    announce("Guía terminada. Pulsa Manos libres y habla cuando quieras.");
    track("onboarding_done", { step: state.onboarding.step + 1 });
  }

  function onGlobalKeydown(event) {
    if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
    const target = event.target;
    const interactive =
      target instanceof Element &&
      target.closest(
        "input, textarea, select, button, a, summary, [contenteditable]:not([contenteditable='false']), [role='textbox'], [role='button'], [role='link']"
      );
    const dialogOpen = Boolean(document.querySelector("dialog[open]"));

    if (event.code === "Space" || event.key === " ") {
      if (event.shiftKey || interactive || dialogOpen) return;
      if (state.asr.handsFree) {
        if (state.asr.phase === "listening") {
          event.preventDefault();
          requestAsrStop();
        }
        return;
      }
      if (state.asr.phase === "idle") {
        event.preventDefault();
        startListening();
      } else if (state.asr.phase === "listening") {
        event.preventDefault();
        requestAsrStop();
      }
      return;
    }

    if (interactive || dialogOpen) return;
    const key = event.key.toLowerCase();
    if (key === "h") {
      event.preventDefault();
      toggleHandsFree();
      return;
    }
    if (key === "b") {
      event.preventDefault();
      toggleCount();
      return;
    }
    if (key === "enter" && state.count.counting) {
      event.preventDefault();
      countCurrentBill();
      return;
    }
    if (key === "l") {
      event.preventDefault();
      announce(viewSummary());
      return;
    }
    if (key === "r") {
      event.preventDefault();
      repeatLast();
      return;
    }
    if (key === "s") {
      event.preventDefault();
      stopAudio();
      return;
    }
    if (key === "c") {
      event.preventDefault();
      if (state.camera.active) stopCamera();
      else startCamera();
      return;
    }
    if (key === "?") {
      event.preventDefault();
      openView("help", { speak: true });
      return;
    }
    const views = { "1": "now", "2": "chats", "3": "metrics", "4": "settings", "5": "help" };
    if (views[key]) {
      event.preventDefault();
      openView(views[key], { speak: true });
    }
  }

  function onVisibilityChange() {
    if (document.hidden) {
      if (state.asr.phase === "listening") requestAsrStop(false);
      window.clearTimeout(state.dashboard.timer);
      state.dashboard.timer = 0;
    } else {
      state.camera.lastFrameAt = 0;
      if (state.view === "metrics") loadMetrics(true);
    }
  }

  function onPageHide() {
    window.clearTimeout(healthTimer);
    window.clearTimeout(state.reminders.timer);
    window.clearTimeout(state.dashboard.timer);
    window.clearTimeout(state.telemetry.timer);
    stopMicTest();
    flushTelemetry();
    stopCamera({ focusStart: false });
    if (state.asr.phase !== "idle") cleanupAsr();
    haltPlayback({ clearQueue: true });
  }

  function bindEvents() {
    dom.cameraStart.addEventListener("click", () => {
      if (state.camera.starting || state.camera.photoBusy) return;
      startCamera();
    });

    dom.cameraToggle.addEventListener("click", () => {
      if (state.camera.starting || state.camera.photoBusy) return;
      if (state.camera.active) stopCamera();
      else startCamera();
    });

    dom.photoButton.addEventListener("click", () => {
      if (state.camera.starting || state.camera.photoBusy) return;
      dom.photoInput.click();
    });

    dom.photoInput.addEventListener("change", () => {
      const file = dom.photoInput.files && dom.photoInput.files[0];
      if (file) handlePhotoFile(file);
      else dom.photoInput.value = "";
    });

    dom.visionRetry.addEventListener("click", retryVision);

    dom.listen.addEventListener("click", () => {
      if (state.asr.handsFree) {
        toggleHandsFree();
        return;
      }
      if (state.asr.phase === "idle") startListening();
      else if (state.asr.phase === "listening") requestAsrStop();
    });

    dom.readText.addEventListener("click", () => {
      askAgent("Lee el texto que tengo frente a la cámara", { source: "quick" });
    });

    dom.repeat.addEventListener("click", repeatLast);
    dom.stopAudio.addEventListener("click", stopAudio);

    dom.countToggle.addEventListener("click", toggleCount);
    if (dom.countAdd) dom.countAdd.addEventListener("click", countCurrentBill);
    dom.countUndo.addEventListener("click", undoCount);
    dom.countReset.addEventListener("click", resetCount);
    dom.handsFree.addEventListener("click", toggleHandsFree);

    dom.composer.addEventListener("submit", (event) => {
      event.preventDefault();
      const text = dom.textInput.value.trim();
      if (!text) {
        focusElement(dom.textInput);
        return;
      }
      dom.textInput.value = "";
      askAgent(text);
      focusElement(dom.textInput);
    });

    for (const tab of dom.tabs) {
      tab.addEventListener("click", () => openView(tab.dataset.view, { focus: true }));
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const index = dom.tabs.indexOf(tab);
        let next = index;
        if (event.key === "ArrowRight") next = (index + 1) % dom.tabs.length;
        if (event.key === "ArrowLeft") next = (index - 1 + dom.tabs.length) % dom.tabs.length;
        if (event.key === "Home") next = 0;
        if (event.key === "End") next = dom.tabs.length - 1;
        const target = dom.tabs[next];
        target.focus();
        openView(target.dataset.view, { focus: true });
      });
    }

    if (dom.readView) dom.readView.addEventListener("click", () => announce(viewSummary()));
    if (dom.openOnboarding) dom.openOnboarding.addEventListener("click", () => openOnboarding(true));
    if (dom.guideStart) dom.guideStart.addEventListener("click", () => openOnboarding(true));
    if (dom.helpOnboarding) dom.helpOnboarding.addEventListener("click", () => openOnboarding(true));
    if (dom.helpSettings) dom.helpSettings.addEventListener("click", () => openView("settings"));
    if (dom.helpSettings2) dom.helpSettings2.addEventListener("click", () => openView("settings"));
    if (dom.helpMetrics) dom.helpMetrics.addEventListener("click", () => openView("metrics"));

    if (dom.chatsRefresh) {
      dom.chatsRefresh.addEventListener("click", async () => {
        await loadChats();
        announce("Chats actualizados.");
        track("chats_refresh", {});
      });
    }
    if (dom.chatSearch) {
      let timer = 0;
      dom.chatSearch.addEventListener("input", () => {
        window.clearTimeout(timer);
        timer = window.setTimeout(() => loadChats(), 250);
      });
    }
    if (dom.chatsClear) dom.chatsClear.addEventListener("click", clearChats);
    if (dom.chatBack) dom.chatBack.addEventListener("click", closeChatDetail);
    if (dom.chatContinue) {
      dom.chatContinue.addEventListener("click", () => continueChat(dom.chatContinue.dataset.chatId));
    }
    if (dom.chatRepeat) {
      dom.chatRepeat.addEventListener("click", () => {
        const answer = dom.chatRepeat.dataset.answer;
        if (answer) {
          enqueueSpeech(answer);
          track("chat_repeat", {});
        }
      });
    }
    if (dom.chatReask) {
      dom.chatReask.addEventListener("click", () => {
        const text = dom.chatReask.dataset.text || "";
        openView("now", { speak: false });
        if (dom.textInput) {
          dom.textInput.value = text;
          focusElement(dom.textInput);
        }
      });
    }
    if (dom.chatDelete) {
      dom.chatDelete.addEventListener("click", () => deleteChat(dom.chatDelete.dataset.chatId));
    }
    if (dom.newChat) dom.newChat.addEventListener("click", startNewChat);

    if (dom.metricsRefresh) {
      dom.metricsRefresh.addEventListener("click", async () => {
        await loadMetrics(true);
        announce("Métricas actualizadas.");
        track("metrics_refresh", {});
      });
    }
    if (dom.selfTestRun) {
      dom.selfTestRun.addEventListener("click", () => {
        announce("Ejecutando el autodiagnóstico. Esto puede tardar unos segundos.");
        runSelfTest();
      });
    }
    if (dom.metricsReset) {
      dom.metricsReset.addEventListener("click", async () => {
        const confirmed = await openConfirm(
          "Reiniciar métricas",
          "Se borrarán los eventos de evaluación guardados. Los chats no se tocan.",
          "Reiniciar"
        );
        if (!confirmed) return;
        try {
          const response = await fetchWithTimeout("/api/metrics/reset", { method: "POST" }, 8000);
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          await loadMetrics(true);
          showToast("Métricas reiniciadas.");
          announce("Métricas reiniciadas.");
          track("metrics_reset", {});
        } catch (err) {
          showToast("No pude reiniciar las métricas.", "error");
        }
      });
    }

    if (dom.settingsForm) {
      dom.settingsForm.addEventListener("submit", (event) => event.preventDefault());
    }
    bindSettingsEvents();

    if (dom.onboardingPrev) dom.onboardingPrev.addEventListener("click", previousOnboardingStep);
    if (dom.onboardingSpeak) dom.onboardingSpeak.addEventListener("click", speakOnboardingStep);
    if (dom.onboardingNext) dom.onboardingNext.addEventListener("click", nextOnboardingStep);
    if (dom.onboardingSkip) dom.onboardingSkip.addEventListener("click", completeOnboarding);
    if (dom.onboarding) {
      dom.onboarding.addEventListener("close", () => {
        state.onboarding.open = false;
      });
    }

    if (dom.confirmCancel) dom.confirmCancel.addEventListener("click", () => resolveConfirm(false));
    if (dom.confirmOk) dom.confirmOk.addEventListener("click", () => resolveConfirm(true));
    if (dom.confirmDialog) {
      dom.confirmDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        resolveConfirm(false);
      });
      dom.confirmDialog.addEventListener("close", () => {
        if (state.confirm.resolve) resolveConfirm(false);
      });
    }

    window.addEventListener("hashchange", () => {
      const name = window.location.hash.slice(1);
      if (dom.views[name] && name !== state.view) openView(name, { focus: true });
    });

    document.addEventListener("pointerdown", unlockSpeechAudio, { once: true });
    document.addEventListener("keydown", unlockSpeechAudio, { once: true });
    document.addEventListener("keydown", onGlobalKeydown);
    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("pagehide", onPageHide);
    dom.video.addEventListener("resize", onVideoResize);
  }

  function init() {
    state.onboarding.done = readOnboardingDone();
    try {
      const savedTheme = window.localStorage.getItem("acompania.theme");
      const savedText = window.localStorage.getItem("acompania.text");
      if (savedTheme) state.settings.theme = savedTheme;
      if (savedText) state.settings.text_scale = Number(savedText) || 1;
    } catch (err) {
      /* storage can be unavailable */
    }
    applyUiPreferences();
    bindEvents();
    if (document.fonts && typeof document.fonts.load === "function") {
      document.fonts.load('600 20px "Plex Sans"').catch(() => {});
    }
    setText($("ui-version"), UI_VERSION);
    setScene("Cámara apagada. Pulsa Iniciar cámara.", "idle");
    setThreshold(state.settings.confidence_threshold);
    resetMetrics();
    updateListenUI();
    updateCameraButtons();
    updateHandsFreeUI();
    refreshVoiceStatus();
    syncSettingsControls();
    refreshHealth();
    refreshLedger();
    pollReminders();
    loadSettingsPanel();
    loadChats();
    const initial = window.location.hash.slice(1);
    if (dom.views[initial] && initial !== "now") openView(initial, { focus: false });
    track("session_start", {
      view: state.view,
      theme: state.settings.theme,
      ua: navigator.userAgent,
    });
    if (!state.onboarding.done) {
      window.setTimeout(() => openOnboarding(false), 650);
    }
    if ("serviceWorker" in navigator && window.location.protocol.startsWith("http")) {
      navigator.serviceWorker.register("/service-worker.js").catch(() => {});
    }
  }

  // Small, read-mostly hook for kiosk automation and browser verification.
  // It does not bypass permissions or the deterministic agent routes.
  window.Acompania = {
    getState() {
      return {
        view: state.view,
        asr: {
          phase: state.asr.phase,
          handsFree: state.asr.handsFree,
          awaitingWake: state.asr.awaitingWake,
          hasAnalyser: Boolean(state.asr.analyser),
          hasWorklet: Boolean(state.asr.worklet),
          hasSocket: Boolean(state.asr.ws),
          vad: { ...state.asr.vad },
        },
        speech: {
          playing: state.speech.playing,
          fetching: state.speech.fetching,
          queue: state.speech.queue.slice(),
          lastText: state.speech.lastText,
        },
        count: { ...state.count },
        settings: { ...state.settings },
      };
    },
    ask: askAgent,
    simulateFinal: handleHandsFreeFinal,
    count: countCurrentBill,
    toggleCount,
    openView,
    speak: enqueueSpeech,
    stopAudio: stopAudio,
  };

  init();
})();
