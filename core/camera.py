import asyncio
import base64
import logging
from typing import Optional, Union

import cv2
import numpy as np
from PIL import Image

import config

logger = logging.getLogger(__name__)


def _parse_source(raw: str) -> Union[int, str]:
    """Return int for local index, str for RTSP/HTTP URLs."""
    try:
        return int(raw)
    except (ValueError, TypeError):
        return str(raw)


def enumerate_local_cameras(max_index: int = 4) -> list[dict]:
    """
    Probe local camera indices synchronously.
    Returns a list of dicts for every index that opens successfully.
    Safe to call once at startup; takes ~0.5s on macOS.
    """
    found = []
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx)
        if cap.isOpened():
            name = "Built-in Camera" if idx == 0 else f"Camera {idx}"
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            found.append({
                "source": str(idx),
                "name": name,
                "type": "local",
                "resolution": f"{w}x{h}" if w else "unknown",
            })
        cap.release()
    return found


class CameraManager:
    """Manages video capture from a local index or RTSP/HTTP URL."""

    def __init__(self):
        self._source: Union[int, str] = _parse_source(config.CAMERA_SOURCE)
        self._cap: Optional[cv2.VideoCapture] = None
        self._running = False
        self._latest_frame: Optional[np.ndarray] = None
        self._latest_jpeg: Optional[bytes] = None
        self._frame_count = 0
        self._lock = asyncio.Lock()
        self._task: Optional[asyncio.Task] = None

    # ---- source property ----

    @property
    def source(self) -> Union[int, str]:
        return self._source

    @property
    def source_str(self) -> str:
        return str(self._source)

    def set_source(self, raw: str):
        """Accept a string from the UI; parse to int or keep as RTSP string."""
        self._source = _parse_source(raw)

    # kept for backward compat with existing app.py calls
    def set_url(self, raw: str):
        self.set_source(raw)

    @property
    def url(self) -> str:
        return self.source_str

    # ---- lifecycle ----

    def start(self):
        self._running = True
        self._task = asyncio.create_task(self._capture_loop())

    def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
        if self._cap:
            self._cap.release()
            self._cap = None

    # ---- capture loop (unchanged pipeline) ----

    async def _capture_loop(self):
        interval = 1.0 / config.CAPTURE_FPS
        while self._running:
            if self._cap is None or not self._cap.isOpened():
                await self._connect()
                if self._cap is None:
                    await asyncio.sleep(config.CAMERA_RECONNECT_DELAY)
                    continue

            ret, frame = await asyncio.get_event_loop().run_in_executor(
                None, self._cap.read
            )

            if not ret or frame is None:
                logger.warning("Frame read failed, reconnecting...")
                self._cap.release()
                self._cap = None
                await asyncio.sleep(1)
                continue

            async with self._lock:
                self._latest_frame = frame
                self._latest_jpeg = self._encode_jpeg(frame)
                self._frame_count += 1

            await asyncio.sleep(interval)

    async def _connect(self):
        logger.info(f"Connecting to camera source: {self._source!r}")
        source = self._source
        cap = await asyncio.get_event_loop().run_in_executor(
            None, lambda: cv2.VideoCapture(source)
        )
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self._cap = cap
            logger.info("Camera connected.")
        else:
            logger.error(f"Failed to open camera: {self._source!r}")
            cap.release()
            self._cap = None

    # ---- encoding (unchanged) ----

    def _encode_jpeg(self, frame: np.ndarray) -> bytes:
        encode_params = [cv2.IMWRITE_JPEG_QUALITY, config.STREAM_JPEG_QUALITY]
        _, buf = cv2.imencode(".jpg", frame, encode_params)
        return buf.tobytes()

    # ---- frame access (unchanged) ----

    async def get_jpeg(self) -> Optional[bytes]:
        async with self._lock:
            return self._latest_jpeg

    async def get_pil_image(self) -> Optional[Image.Image]:
        async with self._lock:
            if self._latest_frame is None:
                return None
            rgb = cv2.cvtColor(self._latest_frame, cv2.COLOR_BGR2RGB)
            return Image.fromarray(rgb)

    async def get_jpeg_b64(self) -> Optional[str]:
        jpeg = await self.get_jpeg()
        if jpeg is None:
            return None
        return base64.b64encode(jpeg).decode()

    # ---- status ----

    @property
    def frame_count(self) -> int:
        return self._frame_count

    @property
    def is_connected(self) -> bool:
        return self._cap is not None and self._cap.isOpened()
