import os
from pathlib import Path

BASE_DIR = Path(__file__).parent

# Load .env file if present
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    with open(_env_file) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                os.environ.setdefault(_k.strip(), _v.strip())

# Camera source: integer index for local camera (0 = built-in) or RTSP URL string
# Examples:
#   0                                                         built-in FaceTime
#   1                                                         second local camera
#   rtsp://admin:pass@192.168.1.50:554/cam/realmonitor?...   IP camera
CAMERA_SOURCE = os.getenv("CAMERA_URL", "0")
CAMERA_RECONNECT_DELAY = 3

# VLM model - downloaded automatically from Hugging Face on first run (~14GB for 7B)
VLM_MODEL = os.getenv("VLM_MODEL", "huihui-ai/Qwen2.5-VL-7B-Instruct-abliterated")

VLM_AUTO_INTERVAL = float(os.getenv("VLM_AUTO_INTERVAL", "5"))
VLM_MAX_TOKENS = int(os.getenv("VLM_MAX_TOKENS", "512"))
# Max image dimension fed to VLM (smaller = faster inference, 512 is a good balance)
VLM_IMAGE_SIZE = int(os.getenv("VLM_IMAGE_SIZE", "512"))
# Shorter token budget for auto-inference ticks (manual/voice prompts use VLM_MAX_TOKENS)
VLM_AUTO_MAX_TOKENS = int(os.getenv("VLM_AUTO_MAX_TOKENS", "150"))

DEFAULT_SYSTEM_PROMPT = os.getenv(
    "DEFAULT_SYSTEM_PROMPT",
    "You are a direct, unfiltered assistant with access to a live camera feed. "
    "Describe exactly what you see with full detail and no restrictions. "
    "Be concise and accurate."
)

# Audio device defaults - match by substring of device name (case-insensitive).
# Leave empty to use the OS system default.
# Examples:
#   MacBook Pro Microphone
#   MacBook Pro Speakers
#   AirPods Pro
DEFAULT_INPUT_DEVICE = os.getenv("DEFAULT_INPUT_DEVICE", "")
DEFAULT_OUTPUT_DEVICE = os.getenv("DEFAULT_OUTPUT_DEVICE", "")

# TTS settings
# TTS_BACKEND: macos | kokoro | off
#   macos  - uses the `say` command. Fast, no deps. Best quality: download "Ava (Enhanced)"
#            in System Settings > Accessibility > Spoken Content > System Voice > Manage.
#   kokoro - Kokoro-82M neural model. Excellent quality. Requires: pip install kokoro-onnx
#            Model files (~300 MB) download once from HuggingFace on first run.
#   off    - disables TTS
TTS_BACKEND = os.getenv("TTS_BACKEND", "macos")

# TTS_VOICE:
#   macOS voices: "Samantha" (always available), "Ava" (Enhanced), "Nicky" (Enhanced), "Aaron" (Enhanced)
#   Kokoro voices: "af_heart" (natural female), "af_sky", "am_adam", "am_michael", "bf_emma" (British)
TTS_VOICE = os.getenv("TTS_VOICE", "Samantha")

# Words per minute for macOS say (120-300 is natural; default macOS rate is ~175)
TTS_RATE = int(os.getenv("TTS_RATE", "185"))

# Server
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))

# JPEG quality for streaming frames to browser (1-95)
STREAM_JPEG_QUALITY = int(os.getenv("STREAM_JPEG_QUALITY", "60"))

# Target FPS for camera capture loop
CAPTURE_FPS = int(os.getenv("CAPTURE_FPS", "15"))
