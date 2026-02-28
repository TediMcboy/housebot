import asyncio
import logging
import time
from typing import Optional

from PIL import Image

import config

logger = logging.getLogger(__name__)


class VLMEngine:
    """Wraps mlx-vlm for async, non-blocking inference."""

    def __init__(self):
        self._model = None
        self._processor = None
        self._model_name: str = config.VLM_MODEL
        self._loaded = False
        self._loading = False
        self._load_error: Optional[str] = None
        self._lock = asyncio.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    @property
    def model_name(self) -> str:
        return self._model_name

    async def load(self, model_name: Optional[str] = None):
        if model_name:
            self._model_name = model_name
        self._loading = True
        self._loaded = False
        self._load_error = None
        logger.info(f"Loading VLM model: {self._model_name}")
        try:
            model, processor = await asyncio.get_event_loop().run_in_executor(
                None, self._load_model_sync, self._model_name
            )
            self._model = model
            self._processor = processor
            self._loaded = True
            logger.info(f"Model loaded: {self._model_name}")
        except Exception as e:
            self._load_error = str(e)
            logger.error(f"Failed to load model: {e}")
        finally:
            self._loading = False

    def _load_model_sync(self, model_name: str):
        from mlx_vlm import load
        model, processor = load(model_name)
        return model, processor

    async def infer(
        self,
        image: Image.Image,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = None,
        temperature: float = 0.9,
    ) -> dict:
        if not self._loaded:
            return {"error": "Model not loaded.", "text": "", "elapsed_ms": 0}

        if max_tokens is None:
            max_tokens = config.VLM_MAX_TOKENS

        sys_prompt = system_prompt if system_prompt else config.DEFAULT_SYSTEM_PROMPT

        # Serialize all inference calls — concurrent MLX GPU ops crash Metal on Apple Silicon
        async with self._lock:
            t0 = time.perf_counter()
            try:
                text = await asyncio.get_event_loop().run_in_executor(
                    None,
                    self._infer_sync,
                    image,
                    prompt,
                    sys_prompt,
                    max_tokens,
                    temperature,
                )
                elapsed = int((time.perf_counter() - t0) * 1000)
                return {"text": text, "elapsed_ms": elapsed, "error": None}
            except Exception as e:
                logger.error(f"VLM inference error: {e}")
                return {"text": "", "elapsed_ms": 0, "error": str(e)}

    def _infer_sync(
        self,
        image: Image.Image,
        prompt: str,
        system_prompt: str,
        max_tokens: int,
        temperature: float = 0.9,
    ) -> str:
        from mlx_vlm import generate
        from mlx_vlm.prompt_utils import apply_chat_template
        from mlx_vlm.utils import load_config
        import inspect

        try:
            # Resize to at most 512px on the longest side — VLMs don't need full resolution
            # and smaller images cut inference time dramatically on Apple Silicon
            max_dim = getattr(config, "VLM_IMAGE_SIZE", 512)
            if image.width > max_dim or image.height > max_dim:
                image = image.copy()
                image.thumbnail((max_dim, max_dim), Image.LANCZOS)

            model_config = load_config(self._model_name)
            # mlx-vlm 0.3.x ignores system_prompt= kwarg — must pass as messages list
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ]
            formatted = apply_chat_template(
                self._processor,
                model_config,
                messages,
                num_images=1,
            )

            # mlx-vlm 0.3.x swapped positional args: generate(model, processor, prompt, image)
            # mlx-vlm 0.1.x was:                      generate(model, processor, image, prompt)
            # Use keyword args when supported, fall back to positional for old versions.
            sig = inspect.signature(generate)
            params = list(sig.parameters.keys())
            if len(params) >= 3 and params[2] == "prompt":
                # 0.3.x signature
                result = generate(
                    self._model,
                    self._processor,
                    formatted,
                    image=image,
                    max_tokens=max_tokens,
                    temp=temperature,
                    verbose=False,
                )
            else:
                # 0.1.x / 0.2.x signature
                result = generate(
                    self._model,
                    self._processor,
                    image,
                    formatted,
                    max_tokens=max_tokens,
                    temp=temperature,
                    verbose=False,
                )
            # mlx-vlm 0.3.x returns a GenerationResult object, not a plain string
            if hasattr(result, "text"):
                return result.text
            return str(result)
        except Exception as e:
            raise RuntimeError(f"Inference failed: {e}") from e
