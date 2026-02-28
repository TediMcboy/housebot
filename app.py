import asyncio
import json
import logging
import os
import queue as _queue
import time
from contextlib import asynccontextmanager
from typing import Optional, Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import config
from core.camera import CameraManager, enumerate_local_cameras
from core.vlm import VLMEngine
from core.tts import TTSEngine
from core import audio

# ---- Log broadcasting ----

_log_q: _queue.SimpleQueue = _queue.SimpleQueue()


class _WSLogHandler(logging.Handler):
    """Puts formatted log records onto a queue so the async flush loop can broadcast them."""

    def emit(self, record: logging.LogRecord):
        try:
            _log_q.put_nowait({
                "type": "log",
                "level": record.levelname.lower(),
                "name": record.name,
                "msg": self.format(record),
                "ts": time.time(),
            })
        except Exception:
            pass


_ws_log_handler = _WSLogHandler()
_ws_log_handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logging.getLogger().addHandler(_ws_log_handler)
logger = logging.getLogger(__name__)


async def _log_flush_loop():
    """Drains the log queue and broadcasts messages to all WebSocket clients."""
    while True:
        msgs = []
        while not _log_q.empty():
            try:
                msgs.append(_log_q.get_nowait())
            except Exception:
                break
        if msgs:
            for m in msgs:
                await broadcast(m)
        await asyncio.sleep(0.15)


# ---- Core state ----

camera = CameraManager()
vlm = VLMEngine()
tts = TTSEngine()
active_ws: Set[WebSocket] = set()
auto_task: Optional[asyncio.Task] = None
_local_cameras: list[dict] = []
_rtsp_cameras: list[dict] = []


async def _tts_speak(text: str) -> None:
    """Broadcast tts_start (with text for echo detection), speak, then broadcast tts_end."""
    await broadcast({"type": "tts_start", "text": text})
    try:
        await tts.speak(text)
    finally:
        await broadcast({"type": "tts_end"})


async def broadcast(msg: dict):
    payload = json.dumps(msg)
    dead = set()
    for ws in active_ws:
        try:
            await ws.send_text(payload)
        except Exception:
            dead.add(ws)
    active_ws.difference_update(dead)


_system_prompt = config.DEFAULT_SYSTEM_PROMPT
_last_spoken_text: str = ""
_last_spoken_ts: float = 0.0
_last_scene_desc: str = ""
_last_scene_fact: str = ""
_scene_history: list = []       # rolling factual snapshots for motion detection
_recent_quips: list = []        # last 5 spoken responses — injected to prevent repetition
_angle_idx: int = 0             # cycles through insult angles
_recent_angle_idxs: list = []   # last N angle indices used — prevents reusing same angle too soon

# Rotating insult angles — each forces a completely different observation style
_INSULT_ANGLES = [
    "Notice their feet or shoes specifically — are they barefoot, wearing socks, weird shoes?",
    "Look at exactly what their hands are carrying or touching right now.",
    "Comment on their specific outfit or what's missing from it.",
    "React to the physical action they're in the middle of — moving, carrying, lifting, sitting.",
    "Find the most specific weird or embarrassing detail visible and go after it.",
    "Mock the fact they're doing this particular thing at this particular moment.",
    "Use a creative comparison — they remind you of something pathetic.",
    "Call out their facial expression or head position.",
    "React to whatever object or item is most prominent in the scene.",
    "Roast their energy — are they slouching, rushing, dragging themselves around?",
    "Notice a physical detail most people would miss — a stain, their hair, their posture.",
    "Make a joke about WHERE they are or what kind of person does this thing.",
]

_infer_session_lock = asyncio.Lock()

_NO_PERSON_SIGNALS = ("nobody", "no person", "no one", "empty", "no human", "not visible")

_DESCRIBE_SYSTEM = "You are a security camera. Be factual and brief. No opinions."


def _word_overlap(a: str, b: str) -> float:
    """Word-overlap similarity 0-1. Used to detect unchanged scenes."""
    if not a or not b:
        return 0.0
    wa = set(a.lower().split())
    wb = set(b.lower().split())
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / max(len(wa), len(wb))


def _build_react_prompt(desc: str, user_speech: str = "") -> str:
    """
    Pure reaction prompt. Rotating angle with cooldown so the same angle
    can't fire within the last 6 cycles. Full sentence injection to
    prevent repetition. Multi-frame sequence for action inference.
    """
    global _angle_idx, _recent_angle_idxs
    n = len(_INSULT_ANGLES)
    # Advance until we find an angle not recently used (up to n attempts)
    for _ in range(n):
        candidate = _angle_idx % n
        if candidate not in _recent_angle_idxs:
            break
        _angle_idx += 1
    current_idx = _angle_idx % n
    angle = _INSULT_ANGLES[current_idx]
    _angle_idx += 1
    _recent_angle_idxs.append(current_idx)
    if len(_recent_angle_idxs) > 6:
        _recent_angle_idxs.pop(0)

    # Multi-frame sequence context — helps model infer ongoing actions
    motion_ctx = ""
    if len(_scene_history) >= 2:
        seq = " → ".join(_scene_history[-4:])
        motion_ctx = (
            f"Observation sequence (oldest→newest): {seq}. "
            "Use this to identify what action is in progress across frames "
            "(e.g. leaning down, walking away, picking something up, cleaning). "
            "React to the ACTION, not just the last snapshot. "
        )

    # Inject full recent sentences so the model avoids the entire style/structure
    avoid = ""
    if _recent_quips:
        examples = " | ".join(f'"{q}"' for q in _recent_quips[-5:])
        avoid = f"Do NOT sound like any of these recent responses: {examples}. Completely different angle, vocabulary, structure. "

    if user_speech:
        action = (
            f'Latest scene: "{desc}". They just said: "{user_speech}". '
            f"{angle} "
            "ONE sentence to them using 'you'. React to what they said AND what you see. "
        )
    else:
        action = (
            f'Latest scene: "{desc}". '
            f"{angle} "
            "ONE sentence directly to them. Pick the most specific/interesting detail — not generic. "
            "Name gestures explicitly (middle finger, not 'gesture'). "
        )

    return (
        f"{motion_ctx}{avoid}{action}"
        "Sound like a real person. No filler openers. Profanity where it fits naturally."
    )


def _update_scene(desc: str, quip: str) -> None:
    global _last_scene_desc, _last_scene_fact, _scene_history, _recent_quips
    _scene_history.append(desc)
    if len(_scene_history) > 5:
        _scene_history.pop(0)
    _last_scene_fact = desc
    _last_scene_desc = quip
    _recent_quips.append(quip)
    if len(_recent_quips) > 5:
        _recent_quips.pop(0)


async def _run_auto_infer():
    """
    Two-pass with change gate:
      Pass 1 (always, ~30 tok): neutral factual description.
      Pass 2 (only if scene changed, ~60 tok): reaction/insult.
    If nothing changed, stay completely silent — no TTS, no broadcast.
    """
    global _last_spoken_text, _last_spoken_ts, _last_scene_fact
    if not vlm.is_loaded or not camera.is_connected:
        return False
    if _infer_session_lock.locked():
        return False

    async with _infer_session_lock:
        image = await camera.get_pil_image()
        if image is None:
            return False

        # Pass 1 — detailed factual snapshot at higher resolution for better visual grounding.
        # Low temperature keeps it consistent. Never suggest specific items — model hallucinates them.
        desc_prompt = (
            "Is there a person visible in this image?\n"
            "If NO: say only: nobody\n"
            "If YES: describe in 2 sentences what you actually see:\n"
            "1. Their exact action right now (e.g. walking, carrying a suitcase, sitting, waving, pointing)\n"
            "2. Specific visible details: what they're wearing (including feet — shoes, socks, or barefoot), "
            "anything they're holding, and one notable background detail.\n"
            "Only state things clearly visible. Do not guess."
        )
        # Use higher resolution for Pass 1 so details like bare feet / held objects are visible
        from PIL import Image as _PILImage
        desc_image = image.copy()
        desc_image.thumbnail((480, 480), _PILImage.LANCZOS)
        d = await vlm.infer(desc_image, desc_prompt, _DESCRIBE_SYSTEM, 55, temperature=0.1)
        desc = d.get("text", "").strip()
        logger.info("Scene desc: %s", desc)

        if d.get("error") or not desc:
            return False

        # Broadcast scene description so the log panel can show it
        await broadcast({"type": "scene_desc", "text": desc, "ts": time.time()})

        if any(s in desc.lower() for s in _NO_PERSON_SIGNALS):
            _last_scene_fact = ""
            _scene_history.clear()
            await broadcast({"type": "scene_status", "status": "no_person", "ts": time.time()})
            return False  # nobody visible — stay silent

        # Change gate — skip reaction if scene is same as last cycle
        similarity = _word_overlap(desc, _last_scene_fact)
        if _last_scene_fact and similarity >= 0.72:
            logger.info("Scene unchanged (%.0f%% overlap) — staying silent", similarity * 100)
            await broadcast({"type": "scene_status", "status": "unchanged", "overlap": round(similarity * 100), "ts": time.time()})
            return False

        await broadcast({"type": "scene_status", "status": "changed", "overlap": round(similarity * 100), "ts": time.time()})

        # Pass 2 — reaction (only runs when something actually changed)
        r = await vlm.infer(image, _build_react_prompt(desc), _system_prompt, 60, temperature=0.9)
        quip = r.get("text", "").strip()
        logger.info("Quip: %s", quip)

        if r.get("error") or not quip:
            return False

        _update_scene(desc, quip)

        await broadcast({
            "type": "vlm_result",
            "source": "auto",
            "text": quip,
            "elapsed_ms": d["elapsed_ms"] + r["elapsed_ms"],
            "error": None,
            "ts": time.time(),
        })
        now = time.time()
        cooldown = float(os.getenv("TTS_AUTO_COOLDOWN", "12"))
        if now - _last_spoken_ts >= cooldown:
            _last_spoken_text = quip
            _last_spoken_ts = now
            asyncio.create_task(_tts_speak(quip))
        return True


async def auto_inference_loop():
    global _system_prompt
    # Wait until VLM and camera are both ready, then fire immediately
    while not vlm.is_loaded or not camera.is_connected:
        await asyncio.sleep(1)
    logger.info("VLM and camera ready — running first auto-inference now")
    await _run_auto_infer()

    while True:
        interval = config.VLM_AUTO_INTERVAL
        if interval <= 0:
            await asyncio.sleep(1)
            continue
        await asyncio.sleep(interval)
        await _run_auto_infer()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global auto_task, _local_cameras
    _local_cameras = await asyncio.get_event_loop().run_in_executor(None, enumerate_local_cameras)
    audio.apply_config_defaults()
    camera.start()
    _vlm_load_task = asyncio.create_task(vlm.load())  # noqa: F841
    _tts_load_task = asyncio.create_task(tts.load())  # noqa: F841
    auto_task = asyncio.create_task(auto_inference_loop())
    _log_task = asyncio.create_task(_log_flush_loop())  # noqa: F841
    yield
    camera.stop()
    if auto_task:
        auto_task.cancel()


app = FastAPI(title="HouseBot", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    import aiofiles
    async with aiofiles.open("static/index.html") as f:
        return await f.read()


# ---- Camera endpoints ----

class CameraConfig(BaseModel):
    url: str


@app.post("/api/camera/connect")
async def connect_camera(cfg: CameraConfig):
    camera.set_source(cfg.url)
    camera.stop()
    camera.start()
    if cfg.url.startswith("rtsp://") or cfg.url.startswith("http://"):
        existing = [c for c in _rtsp_cameras if c["source"] == cfg.url]
        if not existing:
            _rtsp_cameras.append({"source": cfg.url, "name": cfg.url, "type": "rtsp", "resolution": "unknown"})
    return {"status": "reconnecting", "source": cfg.url}


@app.get("/api/camera/status")
async def camera_status():
    return {
        "connected": camera.is_connected,
        "source": camera.source_str,
        "frame_count": camera.frame_count,
    }


@app.get("/api/camera/devices")
async def list_camera_devices():
    return {
        "cameras": _local_cameras + _rtsp_cameras,
        "current": camera.source_str,
    }


class RtspCamera(BaseModel):
    url: str
    name: Optional[str] = None


@app.post("/api/camera/add_rtsp")
async def add_rtsp_camera(cam: RtspCamera):
    entry = {
        "source": cam.url,
        "name": cam.name or cam.url,
        "type": "rtsp",
        "resolution": "unknown",
    }
    existing = [c for c in _rtsp_cameras if c["source"] == cam.url]
    if not existing:
        _rtsp_cameras.append(entry)
    return {"status": "ok", "camera": entry}


# ---- Audio endpoints ----

@app.get("/api/audio/devices")
async def get_audio_devices():
    return {"devices": audio.list_devices(), "defaults": audio.get_default_devices()}


class AudioConfig(BaseModel):
    input_id: Optional[int] = None
    output_id: Optional[int] = None


@app.post("/api/audio/set")
async def set_audio(cfg: AudioConfig):
    audio.set_default_devices(cfg.input_id, cfg.output_id)
    return {"status": "ok", "input_id": cfg.input_id, "output_id": cfg.output_id}


# ---- VLM endpoints ----

class VLMConfig(BaseModel):
    model: Optional[str] = None
    system_prompt: Optional[str] = None
    auto_prompt: Optional[str] = None
    auto_interval: Optional[float] = None
    max_tokens: Optional[int] = None


@app.post("/api/vlm/configure")
async def configure_vlm(cfg: VLMConfig):
    global _system_prompt
    if cfg.system_prompt is not None:
        _system_prompt = cfg.system_prompt
    if cfg.auto_interval is not None:
        config.VLM_AUTO_INTERVAL = cfg.auto_interval
    if cfg.max_tokens is not None:
        config.VLM_MAX_TOKENS = cfg.max_tokens
    if cfg.model:
        _task = asyncio.create_task(vlm.load(cfg.model))  # noqa: F841
        return {"status": "loading", "model": cfg.model}
    return {"status": "ok"}


@app.get("/api/vlm/status")
async def vlm_status():
    return {
        "loaded": vlm.is_loaded,
        "model": vlm.model_name,
        "error": vlm.load_error,
        "auto_interval": config.VLM_AUTO_INTERVAL,
        "max_tokens": config.VLM_MAX_TOKENS,
        "system_prompt": _system_prompt,
    }


class InferRequest(BaseModel):
    prompt: str
    system_prompt: Optional[str] = None
    max_tokens: Optional[int] = None


@app.post("/api/vlm/infer")
async def manual_infer(req: InferRequest):
    global _last_scene_desc, _last_spoken_text, _last_spoken_ts
    if not vlm.is_loaded:
        return {"error": "Model not loaded yet.", "text": "", "elapsed_ms": 0}
    image = await camera.get_pil_image()
    if image is None:
        return {"error": "No camera frame available.", "text": "", "elapsed_ms": 0}
    user_speech = req.prompt.strip()
    if user_speech and _last_scene_desc:
        prompt = (
            f'You last observed: "{_last_scene_desc}"\n\n'
            f'The person just said: "{user_speech}"\n\n'
            "Look at the current frame. Respond to what they said AND what you see them doing. "
            "ONE sentence, condescending and specific."
        )
    else:
        prompt = req.prompt
    result = await vlm.infer(
        image,
        prompt,
        req.system_prompt or _system_prompt,
        req.max_tokens,
    )
    await broadcast({
        "type": "vlm_result",
        "source": "manual",
        "text": result["text"],
        "elapsed_ms": result["elapsed_ms"],
        "error": result["error"],
        "ts": time.time(),
    })
    if result["text"] and not result.get("error"):
        _last_scene_desc = result["text"]
        _last_spoken_text = result["text"]
        _last_spoken_ts = time.time()
        asyncio.create_task(_tts_speak(result["text"]))
    return result


# ---- TTS endpoints ----

@app.get("/api/tts/status")
async def tts_status():
    return {
        "backend": tts.backend,
        "voice": config.TTS_VOICE,
        "rate": config.TTS_RATE,
        "loaded": tts.is_loaded,
        "speaking": tts.is_speaking,
    }


# ---- MJPEG stream ----

async def mjpeg_generator():
    boundary = b"--frame"
    while True:
        jpeg = await camera.get_jpeg()
        if jpeg:
            yield (
                boundary
                + b"\r\nContent-Type: image/jpeg\r\n\r\n"
                + jpeg
                + b"\r\n"
            )
        await asyncio.sleep(1.0 / config.CAPTURE_FPS)


@app.get("/stream")
async def video_stream():
    return StreamingResponse(
        mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


# ---- WebSocket ----

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    active_ws.add(ws)
    await ws.send_text(json.dumps({
        "type": "connected",
        "vlm_loaded": vlm.is_loaded,
        "camera_connected": camera.is_connected,
        "model": vlm.model_name,
    }))
    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            await _handle_ws_message(ws, msg)
    except WebSocketDisconnect:
        pass
    finally:
        active_ws.discard(ws)


async def _handle_ws_message(ws: WebSocket, msg: dict):
    global _system_prompt, _last_scene_desc, _last_scene_fact, _scene_history, _recent_quips
    mtype = msg.get("type")

    if mtype == "ping":
        await ws.send_text(json.dumps({
            "type": "pong",
            "camera": camera.is_connected,
            "vlm": vlm.is_loaded,
            "ts": time.time(),
        }))

    elif mtype == "infer":
        if not vlm.is_loaded:
            await ws.send_text(json.dumps({"type": "vlm_result", "error": "Model not loaded.", "text": ""}))
            return
        image = await camera.get_pil_image()
        if image is None:
            await ws.send_text(json.dumps({"type": "vlm_result", "error": "No frame.", "text": ""}))
            return
        user_speech = msg.get("prompt", "").strip()
        sys_p = msg.get("system_prompt", _system_prompt)
        max_tok = msg.get("max_tokens", config.VLM_MAX_TOKENS)

        # Echo voice input to the log panel before processing
        if user_speech:
            await broadcast({"type": "voice_input", "text": user_speech, "ts": time.time()})

        # Voice always responds — use last known scene fact as context
        prompt = _build_react_prompt(_last_scene_fact or "unknown", user_speech)
        result = await vlm.infer(image, prompt, sys_p, max_tok, temperature=0.9)
        spoken = result.get("text", "").strip()

        if spoken and not result.get("error"):
            _update_scene(_last_scene_fact or spoken, spoken)

        await broadcast({
            "type": "vlm_result",
            "source": "manual",
            "text": spoken,
            "elapsed_ms": result["elapsed_ms"],
            "error": result["error"],
            "ts": time.time(),
        })
        if spoken and not result.get("error"):
            _last_spoken_text = spoken
            _last_spoken_ts = time.time()
            asyncio.create_task(_tts_speak(spoken))

    elif mtype == "set_prompt":
        _system_prompt = msg.get("system_prompt", _system_prompt)
        await ws.send_text(json.dumps({"type": "ack", "action": "set_prompt"}))

    elif mtype == "set_interval":
        config.VLM_AUTO_INTERVAL = float(msg.get("interval", config.VLM_AUTO_INTERVAL))
        await ws.send_text(json.dumps({"type": "ack", "action": "set_interval"}))

    elif mtype == "load_model":
        model_name = msg.get("model", vlm.model_name)
        _task = asyncio.create_task(vlm.load(model_name))  # noqa: F841
        await ws.send_text(json.dumps({"type": "ack", "action": "load_model", "model": model_name}))
