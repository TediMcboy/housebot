/* HouseBot */
(function () {
  "use strict";

  // ============================================================
  // Waveform visualizer
  // ============================================================
  class WaveformViz {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.analyser = null;
      this.dataArray = null;
      this.state = "idle";
      this._phase = 0;
      this._running = true;
      this._resize();
      this._animate();
    }

    _resize() {
      const dpr = window.devicePixelRatio || 1;
      const rect = this.canvas.getBoundingClientRect();
      if (rect.width === 0) return;
      this.canvas.width = rect.width * dpr;
      this.canvas.height = rect.height * dpr;
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    setAnalyser(analyser, dataArray) {
      this.analyser = analyser;
      this.dataArray = dataArray;
    }

    setAnalyzing(on) {
      this.state = on ? "analyzing" : this.analyser ? "listening" : "idle";
    }

    _animate() {
      if (!this._running) return;
      requestAnimationFrame(() => this._animate());
      this._draw();
    }

    _draw() {
      const dpr = window.devicePixelRatio || 1;
      const W = this.canvas.width / dpr;
      const H = this.canvas.height / dpr;
      this.ctx.clearRect(0, 0, W, H);
      if (this.state === "idle") this._drawIdle(W, H);
      else if (this.state === "listening" && this.analyser) this._drawMic(W, H);
      else if (this.state === "analyzing") this._drawAnalyzing(W, H);
      else if (this.state === "speaking") this._drawSpeaking(W, H);
      else this._drawIdle(W, H);
    }

    _drawIdle(W, H) {
      this._phase += 0.018;
      const ctx = this.ctx;
      ctx.beginPath();
      for (let x = 0; x <= W; x++) {
        const y = H / 2 + Math.sin(x * 0.022 + this._phase) * 5 + Math.sin(x * 0.009 + this._phase * 0.5) * 3;
        x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
      }
      ctx.strokeStyle = "#2a3050";
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    _drawMic(W, H) {
      this.analyser.getByteTimeDomainData(this.dataArray);
      const buf = this.dataArray;
      const slice = W / buf.length;
      const ctx = this.ctx;
      const grad = ctx.createLinearGradient(0, 0, W, 0);
      grad.addColorStop(0, "#4f8ef7");
      grad.addColorStop(1, "#3ddc97");
      ctx.beginPath();
      for (let i = 0; i < buf.length; i++) {
        const y = ((buf[i] / 128.0) * H) / 2;
        i === 0 ? ctx.moveTo(i * slice, y) : ctx.lineTo(i * slice, y);
      }
      ctx.strokeStyle = grad;
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.beginPath();
      for (let i = 0; i < buf.length; i++) {
        const y = H - ((buf[i] / 128.0) * H) / 2;
        i === 0 ? ctx.moveTo(i * slice, y) : ctx.lineTo(i * slice, y);
      }
      ctx.globalAlpha = 0.25;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    _drawSpeaking(W, H) {
      this._phase += 0.042;
      const ctx = this.ctx;
      const grad = ctx.createLinearGradient(0, 0, W, 0);
      grad.addColorStop(0, "#f59e0b");
      grad.addColorStop(0.5, "#ef4444");
      grad.addColorStop(1, "#f59e0b");
      const amp = 20 + Math.sin(this._phase * 0.9) * 9;
      // Three layered waves — warm amber/red color
      for (let layer = 0; layer < 3; layer++) {
        const freq = 0.024 + layer * 0.009;
        const phaseOff = layer * 1.1;
        const layerAmp = amp * (1 - layer * 0.28);
        ctx.beginPath();
        for (let x = 0; x <= W; x++) {
          const y =
            H / 2 +
            Math.sin(x * freq + this._phase + phaseOff) * layerAmp +
            Math.sin(x * (freq * 1.7) + this._phase * 1.2 + phaseOff) * layerAmp * 0.35;
          x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        }
        ctx.globalAlpha = 1 - layer * 0.28;
        ctx.strokeStyle = grad;
        ctx.lineWidth = 2.5 - layer * 0.5;
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
    }

    _drawAnalyzing(W, H) {
      this._phase += 0.055;
      const ctx = this.ctx;
      const grad = ctx.createLinearGradient(0, 0, W, 0);
      grad.addColorStop(0, "#4f8ef7");
      grad.addColorStop(0.5, "#a78bfa");
      grad.addColorStop(1, "#4f8ef7");
      const amp = 18 + Math.sin(this._phase * 0.6) * 10;
      const drawWave = (alpha, lw) => {
        ctx.beginPath();
        for (let x = 0; x <= W; x++) {
          const y = H / 2 + Math.sin(x * 0.028 + this._phase) * amp + Math.sin(x * 0.016 + this._phase * 1.4) * amp * 0.5 + Math.sin(x * 0.007 + this._phase * 0.7) * amp * 0.25;
          x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        }
        ctx.globalAlpha = alpha;
        ctx.strokeStyle = alpha < 1 ? "rgba(167,139,250,0.2)" : grad;
        ctx.lineWidth = lw;
        ctx.stroke();
        ctx.globalAlpha = 1;
      };
      drawWave(1, 2.5);
      drawWave(0.5, 10);
    }
  }

  // ============================================================
  // DOM refs
  // ============================================================
  const camDot = document.getElementById("cam-dot");
  const vlmDot = document.getElementById("vlm-dot");
  const camLabel = document.getElementById("cam-label");
  const vlmLabel = document.getElementById("vlm-label");
  const modelLabel = document.getElementById("model-label");
  const videoFeed = document.getElementById("video-feed");
  const videoFeedFs = document.getElementById("video-feed-fs");
  const noFeed = document.getElementById("no-feed");
  const hudStatus = document.getElementById("hud-status");
  const fsStatus = document.getElementById("fs-status");
  const responseArea = document.getElementById("response-area");
  const transcriptionDisplay = document.getElementById("transcription-display");
  const autoIntervalInput = document.getElementById("auto-interval");
  const elapsedBadge = document.getElementById("elapsed-badge");
  const autoRunningBadge = document.getElementById("auto-running-badge");
  const modelInput = document.getElementById("model-input");
  const modelLoadStatus = document.getElementById("model-load-status");
  const audioInputSel = document.getElementById("audio-input");
  const audioOutputSel = document.getElementById("audio-output");
  const camSelect = document.getElementById("cam-select");
  const camUrlInput = document.getElementById("cam-url");
  const camRtspName = document.getElementById("cam-rtsp-name");
  const camConnectStatus = document.getElementById("cam-connect-status");
  const snapshotToast = document.getElementById("snapshot-toast");
  const speechToast = document.getElementById("speech-toast");
  const logsArea = document.getElementById("logs-area");
  const logsAreaFs = document.getElementById("logs-area-fs");
  const waveformCanvas = document.getElementById("waveform-canvas");
  const waveformCanvasFs = document.getElementById("waveform-canvas-fs");
  const waveformDot = document.getElementById("waveform-dot");
  const waveformDotFs = document.getElementById("waveform-dot-fs");
  const waveformLabel = document.getElementById("waveform-label");
  const waveformLabelFs = document.getElementById("waveform-label-fs");
  const btnMicToggle = document.getElementById("btn-mic-toggle");
  const micGate = document.getElementById("mic-gate");
  const fsFeedOverlay = document.getElementById("fs-feed-overlay");
  const fsWaveOverlay = document.getElementById("fs-wave-overlay");
  const fsLogsOverlay = document.getElementById("fs-logs-overlay");

  // ============================================================
  // Waveform instances
  // ============================================================
  const viz = new WaveformViz(waveformCanvas);
  const vizFs = new WaveformViz(waveformCanvasFs);
  let micActive = false;
  let ttsActive = false;
  let ttsActiveTimeout = null;
  let lastSpokenText = ""; // used to discard mic echo of TTS audio
  let selectedMicId = null;
  let audioCtx = null;
  let analyser = null;
  let dataArray = null;
  let micStream = null;
  let _prevWaveState = "idle";

  function syncWaveformState() {
    const state = viz.state;
    const labels = { idle: "Idle", listening: "Listening", analyzing: "Analyzing", speaking: "Speaking" };
    [waveformDot, waveformDotFs].forEach((d) => {
      d.className = "waveform-dot" + (state !== "idle" ? ` ${state}` : "");
    });
    [waveformLabel, waveformLabelFs].forEach((l) => (l.textContent = labels[state] || "Idle"));
    btnMicToggle.classList.toggle("active", micActive);
  }

  setInterval(() => {
    vizFs.state = viz.state;
    vizFs._phase = viz._phase;
    if (analyser) vizFs.setAnalyser(analyser, dataArray);
  }, 50);

  const ro = new ResizeObserver(() => { viz._resize(); vizFs._resize(); });
  ro.observe(waveformCanvas);
  ro.observe(waveformCanvasFs);

  // ============================================================
  // Mic + Web Audio (shared between waveform and speech reco)
  // ============================================================
  async function startMic(deviceId) {
    try {
      if (micStream) micStream.getTracks().forEach((t) => t.stop());
      if (audioCtx) await audioCtx.close().catch(() => {});

      const constraints = { audio: deviceId ? { deviceId: { exact: deviceId } } : true };
      micStream = await navigator.mediaDevices.getUserMedia(constraints);

      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const source = audioCtx.createMediaStreamSource(micStream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.85;
      source.connect(analyser);
      dataArray = new Uint8Array(analyser.frequencyBinCount);

      viz.setAnalyser(analyser, dataArray);
      viz.state = "listening";
      micActive = true;
      syncWaveformState();
      return true;
    } catch (e) {
      console.error("Mic error:", e);
      micActive = false;
      syncWaveformState();
      return false;
    }
  }

  async function stopMic() {
    if (micStream) { micStream.getTracks().forEach((t) => t.stop()); micStream = null; }
    if (audioCtx) { await audioCtx.close().catch(() => {}); audioCtx = null; }
    analyser = null;
    dataArray = null;
    viz.setAnalyser(null, null);
    viz.state = "idle";
    micActive = false;
    syncWaveformState();
    stopSpeechReco();
  }

  // ============================================================
  // Continuous Speech Recognition
  // ============================================================
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  let recoRunning = false;

  function initSpeechReco() {
    if (!SpeechRec) {
      console.warn("SpeechRecognition not supported in this browser. Use Safari or Chrome.");
      setTranscription("Speech recognition not available in this browser.", false);
      return;
    }
    recognition = new SpeechRec();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-US";
    recognition.maxAlternatives = 1;

    recognition.onresult = (event) => {
      if (ttsActive) return;
      let interim = "";
      let final = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const t = event.results[i][0].transcript;
        if (event.results[i].isFinal) final += t;
        else interim += t;
      }
      if (interim) setTranscription(interim, true);
      if (final.trim()) {
        // Discard if this transcription is an echo of the last TTS output
        if (lastSpokenText && textSimilarity(final.trim(), lastSpokenText) > 0.5) {
          console.log("Discarding echo:", final.trim());
          return;
        }
        setTranscription(final.trim(), false);
        doInfer(final.trim());
      }
    };

    recognition.onerror = (e) => {
      if (e.error === "no-speech") return;
      if (e.error === "not-allowed") {
        showMicGate();
        return;
      }
      console.warn("Speech reco error:", e.error);
    };

    recognition.onend = () => {
      recoRunning = false;
      // Only auto-restart when mic is active AND the agent isn't speaking.
      // If ttsActive, the tts_end handler will restart recognition instead.
      if (micActive && !ttsActive) {
        setTimeout(startSpeechReco, 300);
      }
    };
  }

  function startSpeechReco() {
    if (!recognition || recoRunning) return;
    try {
      recognition.start();
      recoRunning = true;
    } catch (_) {}
  }

  function stopSpeechReco() {
    if (!recognition) return;
    recoRunning = false;
    try { recognition.stop(); } catch (_) {}
  }

  function setTranscription(text, isInterim) {
    transcriptionDisplay.innerHTML = isInterim
      ? `<span class="interim">${escHtml(text)}</span>`
      : `<span class="final">${escHtml(text)}</span>`;
  }

  // ============================================================
  // Mic gate (one-time permission prompt)
  // ============================================================
  function showMicGate() { micGate.classList.remove("hidden"); }
  function hideMicGate() { micGate.classList.add("hidden"); }

  async function enableMicAndStart(deviceId) {
    hideMicGate();
    const ok = await startMic(deviceId);
    if (ok) {
      initSpeechReco();
      startSpeechReco();
      await loadBrowserAudioDevices();
    } else {
      showMicGate();
    }
  }

  // Try auto-start on page load (works if permission already granted)
  async function tryAutoStartMic() {
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const hasMic = devices.some((d) => d.kind === "audioinput");
      if (!hasMic) { showMicGate(); return; }

      // Check if permission is already granted (label present = granted)
      const granted = devices.some((d) => d.kind === "audioinput" && d.label !== "");
      if (granted) {
        await enableMicAndStart(null);
      } else {
        showMicGate();
      }
    } catch (_) {
      showMicGate();
    }
  }

  document.getElementById("btn-enable-mic").addEventListener("click", () => {
    enableMicAndStart(selectedMicId);
  });

  // Manual mic toggle
  btnMicToggle.addEventListener("click", async () => {
    if (micActive) {
      await stopMic();
    } else {
      await enableMicAndStart(selectedMicId);
    }
  });

  // ============================================================
  // WebSocket
  // ============================================================
  let ws = null;
  let wsRetryDelay = 1000;

  function connectWS() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.addEventListener("open", () => { wsRetryDelay = 1000; startPing(); });
    ws.addEventListener("message", (e) => { try { handleMessage(JSON.parse(e.data)); } catch (_) {} });
    ws.addEventListener("close", () => { ws = null; setTimeout(connectWS, wsRetryDelay); wsRetryDelay = Math.min(wsRetryDelay * 2, 10000); });
  }

  function send(obj) { if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj)); }

  let pingTimer = null;
  function startPing() {
    if (pingTimer) clearInterval(pingTimer);
    pingTimer = setInterval(() => send({ type: "ping" }), 3000);
  }

  function clearTtsActive() {
    if (ttsActiveTimeout) { clearTimeout(ttsActiveTimeout); ttsActiveTimeout = null; }
    ttsActive = false;
    viz.state = micActive ? "listening" : "idle";
    vizFs.state = viz.state;
    syncWaveformState();
    // Wait 2s after TTS ends before listening — lets speaker audio fully decay
    if (micActive) setTimeout(startSpeechReco, 2000);
  }

  function handleMessage(msg) {
    if (msg.type === "pong" || msg.type === "connected") {
      setCameraStatus(msg.camera_connected ?? msg.camera);
      setVLMStatus(msg.vlm_loaded ?? msg.vlm);
      if (msg.model) setModelLabel(msg.model);
      // Reset TTS gate on reconnect — a WS blip during speech can leave ttsActive stuck
      clearTtsActive();
    }
    if (msg.type === "vlm_result") {
      viz.setAnalyzing(false);
      syncWaveformState();
      if (msg.error) showResponse("[Error] " + msg.error, "error");
      else {
        showResponse(msg.text);
        if (msg.elapsed_ms) { elapsedBadge.textContent = msg.elapsed_ms + " ms"; elapsedBadge.classList.remove("hidden"); }
        appendResponse(msg);
      }
    }
    if (msg.type === "scene_desc") appendSceneDesc(msg);
    if (msg.type === "scene_status") appendSceneStatus(msg);
    if (msg.type === "voice_input") appendVoiceInput(msg);
    if (msg.type === "tts_start") {
      if (msg.text) lastSpokenText = msg.text; // capture for echo detection
      ttsActive = true;
      _prevWaveState = viz.state === "analyzing" ? "listening" : viz.state;
      viz.state = "speaking";
      vizFs.state = "speaking";
      syncWaveformState();
      if (recoRunning) { try { recognition.stop(); } catch (_) {} recoRunning = false; }
      if (ttsActiveTimeout) clearTimeout(ttsActiveTimeout);
      ttsActiveTimeout = setTimeout(clearTtsActive, 30000);
    }
    if (msg.type === "tts_end") {
      // Keep lastSpokenText alive for 5s after speech ends to catch reverb echo
      setTimeout(() => { lastSpokenText = ""; }, 5000);
      clearTtsActive();
    }
    if (msg.type === "log") appendLog(msg);
    if (msg.type === "ack" && msg.action === "load_model") { setModelStatus("loading", "Loading " + msg.model + "..."); vlmDot.className = "status-dot loading"; }
  }

  // ============================================================
  // Status
  // ============================================================
  function setCameraStatus(ok) {
    camDot.className = "status-dot" + (ok ? " ok" : "");
    camLabel.textContent = ok ? "Camera" : "No Camera";
    hudStatus.textContent = ok ? "LIVE" : "OFFLINE";
    hudStatus.className = "hud-badge" + (ok ? "" : " offline");
    if (fsStatus) { fsStatus.textContent = hudStatus.textContent; fsStatus.className = hudStatus.className; }
    noFeed.classList.toggle("hidden", !!ok);
  }

  function setVLMStatus(ok) {
    vlmDot.className = "status-dot" + (ok ? " ok" : vlmDot.className.includes("loading") ? " loading" : "");
    vlmLabel.textContent = ok ? "VLM Ready" : "VLM Loading";
    document.getElementById("btn-infer").disabled = !ok;
    const fsBtn = document.getElementById("btn-fs-analyze");
    if (fsBtn) fsBtn.disabled = !ok;
    if (ok && modelLoadStatus) modelLoadStatus.className = "model-status hidden";
  }

  function setModelLabel(name) { modelLabel.textContent = name.split("/").pop(); }
  function setModelStatus(state, text) { if (modelLoadStatus) { modelLoadStatus.textContent = text; modelLoadStatus.className = "model-status " + state; } }

  // ============================================================
  // Response
  // ============================================================
  function showResponse(text, type) {
    responseArea.innerHTML = "";
    const el = document.createElement("span");
    el.textContent = text;
    if (type === "error") el.style.color = "var(--red)";
    responseArea.appendChild(el);
  }

  function doInfer(prompt) {
    if (!prompt || !prompt.trim()) return;
    responseArea.innerHTML = '<span class="placeholder-text">Analyzing...</span>';
    elapsedBadge.classList.add("hidden");
    viz.setAnalyzing(true);
    syncWaveformState();
    send({ type: "infer", prompt: prompt.trim() });
  }

  // ============================================================
  // Logs
  // ============================================================
  const MAX_LOG = 300;

  function _appendLogLine(html) {
    [logsArea, logsAreaFs].forEach((area) => {
      if (!area) return;
      const line = document.createElement("div");
      line.className = "log-line";
      line.innerHTML = html;
      area.appendChild(line);
      area.scrollTop = area.scrollHeight;
      while (area.children.length > MAX_LOG) area.removeChild(area.firstChild);
    });
  }

  function _ts(unixSec) {
    return new Date((unixSec || Date.now() / 1000) * 1000)
      .toLocaleTimeString("en", { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function appendLog(msg) {
    const ts = _ts(msg.ts);
    _appendLogLine(
      `<span class="log-ts">${ts}</span>` +
      `<span class="log-level-${msg.level}">[${msg.level.toUpperCase()}]</span> ` +
      `<span class="log-msg">${escHtml(msg.msg)}</span>`
    );
  }

  function appendSceneDesc(msg) {
    _appendLogLine(
      `<span class="log-ts">${_ts(msg.ts)}</span>` +
      `<span class="log-tag log-tag-scene">SCENE</span> ` +
      `<span class="log-scene">${escHtml(msg.text)}</span>`
    );
  }

  function appendSceneStatus(msg) {
    const ts = _ts(msg.ts);
    if (msg.status === "unchanged") {
      _appendLogLine(
        `<span class="log-ts">${ts}</span>` +
        `<span class="log-tag log-tag-silent">SILENT</span> ` +
        `<span class="log-silent">No change (${msg.overlap}% match)</span>`
      );
    } else if (msg.status === "changed") {
      _appendLogLine(
        `<span class="log-ts">${ts}</span>` +
        `<span class="log-tag log-tag-changed">CHANGE</span> ` +
        `<span class="log-changed">Scene changed (${msg.overlap}% overlap)</span>`
      );
    } else if (msg.status === "no_person") {
      _appendLogLine(
        `<span class="log-ts">${ts}</span>` +
        `<span class="log-tag log-tag-silent">EMPTY</span> ` +
        `<span class="log-silent">No person detected</span>`
      );
    }
  }

  function appendVoiceInput(msg) {
    _appendLogLine(
      `<span class="log-ts">${_ts(msg.ts)}</span>` +
      `<span class="log-tag log-tag-user">YOU</span> ` +
      `<span class="log-user">${escHtml(msg.text)}</span>`
    );
  }

  function appendResponse(msg) {
    _appendLogLine(
      `<span class="log-ts">${_ts(msg.ts)}</span>` +
      `<span class="log-tag log-tag-response">BOT</span> ` +
      `<span class="log-response">${escHtml(msg.text)}</span>`
    );
  }

  function clearLogs() { [logsArea, logsAreaFs].forEach((a) => { if (a) a.innerHTML = ""; }); }

  function escHtml(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }

  // Simple word-overlap similarity (0-1). Used to detect TTS echo in mic input.
  function textSimilarity(a, b) {
    if (!a || !b) return 0;
    const wordsA = new Set(a.toLowerCase().split(/\s+/));
    const wordsB = new Set(b.toLowerCase().split(/\s+/));
    let overlap = 0;
    wordsA.forEach((w) => { if (wordsB.has(w)) overlap++; });
    return overlap / Math.max(wordsA.size, wordsB.size);
  }

  // ============================================================
  // Browser audio device enumeration
  // ============================================================
  async function loadBrowserAudioDevices() {
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const inputs = devices.filter((d) => d.kind === "audioinput");
      const outputs = devices.filter((d) => d.kind === "audiooutput");
      populateAudioSelect(audioInputSel, inputs, selectedMicId);
      populateAudioSelect(audioOutputSel, outputs, null);
    } catch (_) {}
  }

  function populateAudioSelect(sel, devices, defaultId) {
    sel.innerHTML = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "-- system default --";
    sel.appendChild(none);
    devices.forEach((d) => {
      const opt = document.createElement("option");
      opt.value = d.deviceId;
      opt.textContent = d.label || `Device ${d.deviceId.slice(0, 8)}`;
      if (d.deviceId === defaultId) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  // ============================================================
  // Camera
  // ============================================================
  async function loadCameraDevices() {
    try {
      const res = await fetch("/api/camera/devices");
      const data = await res.json();
      camSelect.innerHTML = "";
      if (!data.cameras.length) {
        const o = document.createElement("option"); o.value = ""; o.textContent = "-- no cameras found --"; camSelect.appendChild(o); return;
      }
      data.cameras.forEach((c) => {
        const o = document.createElement("option");
        o.value = c.source;
        o.textContent = c.type === "local" ? `${c.name} (${c.resolution})` : `[IP] ${c.name}`;
        if (c.source === data.current) o.selected = true;
        camSelect.appendChild(o);
      });
    } catch (_) {}
  }

  // ============================================================
  // Polling
  // ============================================================
  async function pollVLMStatus() {
    try {
      const res = await fetch("/api/vlm/status");
      const data = await res.json();
      setVLMStatus(data.loaded);
      setModelLabel(data.model);
      if (data.auto_interval != null) { autoIntervalInput.value = data.auto_interval; autoRunningBadge.classList.toggle("hidden", data.auto_interval <= 0); }
      if (data.error && modelLoadStatus) setModelStatus("error", "Error: " + data.error);
    } catch (_) {}
  }

  async function pollCameraStatus() {
    try {
      const res = await fetch("/api/camera/status");
      const data = await res.json();
      setCameraStatus(data.connected);
      if (data.source && camSelect.value !== data.source) camSelect.value = data.source;
    } catch (_) {}
  }

  // ============================================================
  // Snapshot
  // ============================================================
  function takeSnapshot() {
    const canvas = document.createElement("canvas");
    canvas.width = videoFeed.naturalWidth || videoFeed.width;
    canvas.height = videoFeed.naturalHeight || videoFeed.height;
    canvas.getContext("2d").drawImage(videoFeed, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a"); a.href = url; a.download = "housebot-" + Date.now() + ".jpg"; a.click();
      URL.revokeObjectURL(url);
    }, "image/jpeg", 0.92);
    showToast("Snapshot saved", snapshotToast);
  }

  function showToast(msg, el) {
    el.textContent = msg;
    el.classList.remove("hidden");
    setTimeout(() => el.classList.add("hidden"), 2200);
  }

  // ============================================================
  // Fullscreen
  // ============================================================
  function openFeed() { videoFeedFs.src = "/stream"; fsFeedOverlay.classList.remove("hidden"); }
  function closeFeed() { fsFeedOverlay.classList.add("hidden"); videoFeedFs.src = ""; }
  function openWave() { fsWaveOverlay.classList.remove("hidden"); vizFs._resize(); }
  function closeWave() { fsWaveOverlay.classList.add("hidden"); }
  function openLogs() { fsLogsOverlay.classList.remove("hidden"); logsAreaFs.scrollTop = logsAreaFs.scrollHeight; }
  function closeLogs() { fsLogsOverlay.classList.add("hidden"); }

  // ============================================================
  // Event bindings
  // ============================================================
  document.getElementById("btn-infer").addEventListener("click", () => {
    const text = transcriptionDisplay.textContent.trim();
    doInfer(text && text !== "Listening for voice..." ? text : "Describe what you see in detail.");
  });

  document.getElementById("btn-set-interval").addEventListener("click", () => {
    const val = parseFloat(autoIntervalInput.value) || 0;
    send({ type: "set_interval", interval: val });
    autoRunningBadge.classList.toggle("hidden", val <= 0);
  });

  document.getElementById("btn-connect-cam").addEventListener("click", async () => {
    const source = camSelect.value; if (!source) return;
    camConnectStatus.textContent = "Switching...";
    await fetch("/api/camera/connect", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: source }) });
    setTimeout(() => { camConnectStatus.textContent = ""; pollCameraStatus(); }, 2500);
  });

  document.getElementById("btn-connect-rtsp").addEventListener("click", async () => {
    const url = camUrlInput.value.trim(); if (!url) return;
    const name = camRtspName.value.trim() || url;
    camConnectStatus.textContent = "Connecting...";
    await fetch("/api/camera/add_rtsp", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url, name }) });
    await fetch("/api/camera/connect", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
    await loadCameraDevices(); camSelect.value = url;
    setTimeout(() => { camConnectStatus.textContent = ""; pollCameraStatus(); }, 3000);
  });

  audioInputSel.addEventListener("change", async () => {
    selectedMicId = audioInputSel.value || null;
    if (micActive) { await startMic(selectedMicId); startSpeechReco(); }
  });

  audioOutputSel.addEventListener("change", () => {
    const id = audioOutputSel.value || null;
    document.querySelectorAll("audio, video").forEach((el) => {
      if (el.setSinkId && id) el.setSinkId(id).catch(() => {});
    });
  });

  document.getElementById("btn-load-model").addEventListener("click", () => {
    const model = modelInput.value.trim(); if (!model) return;
    send({ type: "load_model", model }); setModelLabel(model);
    setModelStatus("loading", "Loading " + model + "..."); vlmDot.className = "status-dot loading";
  });

  document.querySelectorAll(".btn-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      const model = btn.dataset.model; modelInput.value = model;
      send({ type: "load_model", model }); setModelLabel(model);
      setModelStatus("loading", "Loading " + model + "..."); vlmDot.className = "status-dot loading";
    });
  });

  document.getElementById("btn-snapshot").addEventListener("click", takeSnapshot);
  document.getElementById("btn-expand-feed").addEventListener("click", openFeed);
  document.getElementById("btn-close-fs-feed").addEventListener("click", closeFeed);
  document.getElementById("btn-expand-wave").addEventListener("click", openWave);
  document.getElementById("btn-close-fs-wave").addEventListener("click", closeWave);
  document.getElementById("btn-expand-logs").addEventListener("click", openLogs);
  document.getElementById("btn-close-fs-logs").addEventListener("click", closeLogs);
  document.getElementById("btn-clear-response").addEventListener("click", () => {
    responseArea.innerHTML = '<span class="placeholder-text">Say something or click Analyze...</span>';
    elapsedBadge.classList.add("hidden");
  });
  document.getElementById("btn-clear-logs").addEventListener("click", clearLogs);
  document.getElementById("btn-clear-logs-fs").addEventListener("click", clearLogs);

  const fsFsAnalyze = document.getElementById("btn-fs-analyze");
  if (fsFsAnalyze) {
    fsFsAnalyze.addEventListener("click", () => {
      const t = transcriptionDisplay.textContent.trim();
      doInfer(t || "Describe what you see in detail.");
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closeFeed(); closeWave(); closeLogs(); }
  });

  videoFeed.addEventListener("error", () => setCameraStatus(false));
  videoFeed.addEventListener("load", () => setCameraStatus(true));

  // ============================================================
  // Init
  // ============================================================
  setInterval(pollVLMStatus, 4000);
  setInterval(pollCameraStatus, 5000);

  connectWS();
  loadCameraDevices();
  pollVLMStatus();
  pollCameraStatus();

  // Warn if browser doesn't support Web Speech API
  if (!window.SpeechRecognition && !window.webkitSpeechRecognition) {
    const warn = document.getElementById("browser-warn");
    if (warn) warn.style.display = "block";
  }

  // Try to auto-start mic (works if permission was previously granted)
  tryAutoStartMic();
})();
