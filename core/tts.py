"""TTS engine for HouseBot.

Backends (configure via TTS_BACKEND in .env):

  edge    Microsoft Edge neural TTS (default). Free, no API key, sounds great.
          Requires internet. pip install edge-tts (already in venv).
          Voices: en-US-AriaNeural, en-US-GuyNeural, en-US-JennyNeural, etc.
          Audio plays via macOS afplay (built-in).

  macos   macOS `say` command. No internet needed, but robotic quality.
          Voice set by TTS_VOICE= (Samantha, Nicky, Karen, etc.)

  kokoro  Kokoro-82M neural TTS. Best quality, fully local.
          Requires: pip install kokoro-onnx  (needs onnxruntime-silicon first)

  off     Disable TTS entirely.
"""

import asyncio
import logging
from typing import Optional

import config

logger = logging.getLogger(__name__)


class TTSEngine:
    def __init__(self) -> None:
        self._backend: str = config.TTS_BACKEND
        self._voice: str = config.TTS_VOICE
        self._rate: int = config.TTS_RATE
        self._kokoro = None
        self._loaded = False
        self._speaking = False
        self._speak_task: Optional[asyncio.Task] = None

    async def load(self) -> None:
        if self._backend == "kokoro":
            await self._load_kokoro()
        else:
            self._loaded = True
            if self._backend == "edge":
                logger.info("TTS ready (backend=edge, voice=%s)", self._voice)
            elif self._backend == "macos":
                logger.info(
                    "TTS ready (backend=macos, voice=%s, rate=%d wpm)",
                    self._voice,
                    self._rate,
                )

    async def _load_kokoro(self) -> None:
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._load_kokoro_sync)
            self._loaded = True
            logger.info("TTS ready (backend=kokoro, voice=%s)", self._voice)
        except ImportError:
            logger.warning(
                "kokoro-onnx not installed (run: pip install kokoro-onnx). "
                "Falling back to macOS say."
            )
            self._backend = "macos"
            self._loaded = True
        except Exception as exc:
            logger.error("Kokoro TTS failed to load: %s. Falling back to macOS say.", exc)
            self._backend = "macos"
            self._loaded = True

    def _load_kokoro_sync(self) -> None:
        import huggingface_hub
        from kokoro_onnx import Kokoro

        logger.info("Downloading Kokoro TTS model files (one-time, ~300 MB)...")
        model_path = huggingface_hub.hf_hub_download(
            "hexgrad/Kokoro-82M-v1.1-onnx", "kokoro-v1_1.onnx"
        )
        voices_path = huggingface_hub.hf_hub_download(
            "hexgrad/Kokoro-82M-v1.1-onnx", "voices.bin"
        )
        self._kokoro = Kokoro(model_path, voices_path)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def speak(self, text: str) -> None:
        """Synthesize and play text. Cancels any in-progress speech first."""
        if self._backend == "off" or not text.strip():
            return

        # Cancel ongoing speech so new response interrupts the old one
        if self._speak_task and not self._speak_task.done():
            self._speak_task.cancel()
            try:
                await self._speak_task
            except asyncio.CancelledError:
                pass

        self._speak_task = asyncio.create_task(self._speak(text))
        await self._speak_task

    async def _speak(self, text: str) -> None:
        self._speaking = True
        try:
            if self._backend == "edge":
                await self._speak_edge(text)
            elif self._backend == "kokoro" and self._kokoro is not None:
                await self._speak_kokoro(text)
            else:
                await self._speak_macos(text)
        finally:
            self._speaking = False

    async def _speak_edge(self, text: str) -> None:
        """
        Stream edge-tts audio directly into afplay via stdin — no temp file,
        audio starts playing as soon as the first chunks arrive from the API.
        ffmpeg is used to convert the mp3 stream to a raw PCM stream that afplay
        can consume from stdin (afplay -f caff doesn't handle piped mp3 well).
        Falls back to file-based approach if ffmpeg is unavailable.
        """
        import shutil
        proc = None
        try:
            import edge_tts
            await asyncio.sleep(0.35)  # let browser mute mic before audio starts

            communicate = edge_tts.Communicate(text, self._voice)

            if shutil.which("ffmpeg"):
                # Stream: edge-tts → ffmpeg (mp3 decode) → afplay (raw pcm via stdin)
                ffmpeg = await asyncio.create_subprocess_exec(
                    "ffmpeg", "-hide_banner", "-loglevel", "error",
                    "-i", "pipe:0",          # read mp3 from stdin
                    "-f", "s16le",           # signed 16-bit little-endian PCM
                    "-ar", "24000",
                    "-ac", "1",
                    "pipe:1",               # output raw PCM to stdout
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                proc = await asyncio.create_subprocess_exec(
                    "afplay", "-f", "LEI16", "-r", "24000", "-c", "1", "-",
                    stdin=ffmpeg.stdout,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        ffmpeg.stdin.write(chunk["data"])
                ffmpeg.stdin.close()
                await ffmpeg.wait()
                await proc.wait()
            else:
                # Fallback: collect all audio then play (adds ~0.5-1s latency)
                import tempfile, os as _os
                tmpfile = None
                try:
                    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
                        tmpfile = f.name
                    await communicate.save(tmpfile)
                    proc = await asyncio.create_subprocess_exec(
                        "afplay", tmpfile,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    await proc.wait()
                finally:
                    if tmpfile:
                        try: _os.unlink(tmpfile)
                        except OSError: pass

        except asyncio.CancelledError:
            if proc and proc.returncode is None:
                proc.kill()
                try: await proc.wait()
                except Exception: pass
            raise
        except Exception as exc:
            logger.error("Edge TTS failed: %s", exc)

    async def _speak_macos(self, text: str) -> None:
        try:
            # Brief pause so the browser has time to mute the mic before audio starts
            await asyncio.sleep(0.4)
            proc = await asyncio.create_subprocess_exec(
                "say", "-v", self._voice, "-r", str(self._rate), "--", text,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await proc.wait()
        except asyncio.CancelledError:
            if proc:
                proc.kill()
            raise
        except Exception as exc:
            logger.error("macOS say failed: %s", exc)

    async def _speak_kokoro(self, text: str) -> None:
        try:
            loop = asyncio.get_event_loop()
            samples, sr = await loop.run_in_executor(None, self._synth_kokoro, text)
            await loop.run_in_executor(None, self._play_audio, samples, sr)
        except asyncio.CancelledError:
            import sounddevice as sd  # noqa: PLC0415
            sd.stop()
            raise
        except Exception as exc:
            logger.error("Kokoro speak failed: %s", exc)
            raise

    def _synth_kokoro(self, text: str):
        samples, sr = self._kokoro.create(
            text, voice=self._voice, speed=1.0, lang="en-us"
        )
        return samples, sr

    def _play_audio(self, samples, sr: int) -> None:
        import sounddevice as sd
        sd.play(samples, sr)
        sd.wait()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    @property
    def backend(self) -> str:
        return self._backend
