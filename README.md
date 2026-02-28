# HouseBot

Real-time AI security camera monitor using a local uncensored VLM on Apple Silicon (M4 Max).

## Stack

- **Video**: Amcrest IP camera via RTSP, or built-in Mac camera (index 0) — OpenCV
- **AI**: mlx-vlm (Apple MLX framework, runs entirely on-device, no internet after first download)
- **Audio**: sounddevice (selectable — built-in mic/speakers or Bluetooth)
- **Backend**: FastAPI + WebSockets
- **UI**: Browser-based, served at `http://localhost:8080`

## Setup

### 1. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

The install script handles the mlx-vlm/Python 3.9 compatibility issue (mlx-vlm pulls in
gradio which requires Python 3.10+, so we install it without that dependency).

**First time only — make the script executable, then run it:**

```bash
chmod +x install.sh
./install.sh
```

On subsequent installs (e.g. after pulling changes) you can just re-run:

```bash
./install.sh
```

### 3. Configure

```bash
cp .env.example .env
```

Open `.env` and set at minimum:

- `CAMERA_URL` — `0` for built-in Mac camera, or your Amcrest RTSP URL
- `VLM_MODEL` — model to load on startup (see options below)

### 4. Run

```bash
python main.py
```

Open `http://localhost:8080` in your browser.

The VLM downloads from Hugging Face on first run (~14 GB for a 7B model) and caches to
`~/.cache/huggingface`. After that it runs fully offline.

---

## Camera

**Built-in Mac camera** (default): set `CAMERA_URL=0` in `.env`.

**Amcrest IP camera**: log into the camera's web interface under
`Setup > Camera > Video > Main Stream` to find the RTSP URL. Typical format:

```
rtsp://admin:YOUR_PASSWORD@192.168.1.X:554/cam/realmonitor?channel=1&subtype=0
```

You can also switch cameras live in the UI without restarting.

---

## Models

| Model | Speed | Notes |
|---|---|---|
| `mlx-community/moondream2` | Fastest | ~2B params, good for continuous real-time |
| `mlx-community/Qwen2.5-VL-7B-Instruct-4bit` | Fast | Best balance of speed and quality |
| `huihui-ai/Qwen2.5-VL-7B-Instruct-abliterated` | Fast | Fully uncensored, no refusals |
| `mlx-community/Llama-3.2-11B-Vision-Instruct-4bit` | Moderate | High quality |

Paste any Hugging Face model ID directly into the **Model** field in the UI to load it
without restarting. Search for `abliterated` or `uncensored` on Hugging Face for
unrestricted variants.

---

## Audio

The UI lists all available audio devices including Bluetooth. Select input and output
then click **Apply**. To set a persistent default, add the device name (or a substring)
to `.env`:

```
DEFAULT_INPUT_DEVICE=MacBook Pro Microphone
DEFAULT_OUTPUT_DEVICE=MacBook Pro Speakers
```

---

## Usage

1. The built-in camera starts immediately on launch
2. The VLM loads in the background — the header dot turns green when ready
3. Type any prompt and press **Enter** or **Analyze Now** to analyze the current frame
4. Set **Auto Analysis** to a number of seconds for continuous automatic analysis
5. Edit **System Prompt** to control the AI's behavior — no restrictions enforced
6. Click the expand icon on the video feed for fullscreen view with a prompt bar
