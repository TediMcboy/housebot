import logging
from typing import Optional

import config

logger = logging.getLogger(__name__)


def list_devices() -> list[dict]:
    """Return all available audio devices as plain-Python-type dicts."""
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        result = []
        for i, d in enumerate(devices):
            in_ch = int(d["max_input_channels"])
            out_ch = int(d["max_output_channels"])
            result.append({
                "id": i,
                "name": str(d["name"]),
                "hostapi": int(d["hostapi"]),
                "max_input_channels": in_ch,
                "max_output_channels": out_ch,
                "default_samplerate": float(d["default_samplerate"]),
                "is_input": in_ch > 0,
                "is_output": out_ch > 0,
            })
        return result
    except Exception as e:
        logger.error(f"Failed to list audio devices: {e}")
        return []


def get_default_devices() -> dict:
    """Return current sounddevice default input/output indices as plain ints."""
    try:
        import sounddevice as sd
        defaults = sd.default.device
        if isinstance(defaults, (list, tuple)):
            inp = int(defaults[0]) if defaults[0] is not None else None
            out = int(defaults[1]) if defaults[1] is not None else None
        else:
            inp = out = int(defaults) if defaults is not None else None
        return {"input": inp, "output": out}
    except Exception as e:
        logger.error(f"Failed to get default devices: {e}")
        return {"input": None, "output": None}


def find_device_id_by_name(name: str, require_input: bool = False, require_output: bool = False) -> Optional[int]:
    """
    Find a device id whose name contains `name` (case-insensitive).
    Returns None if not found or name is empty.
    """
    if not name:
        return None
    name_lower = name.lower()
    for d in list_devices():
        if name_lower in d["name"].lower():
            if require_input and not d["is_input"]:
                continue
            if require_output and not d["is_output"]:
                continue
            return d["id"]
    logger.warning(f"Audio device not found matching: {name!r}")
    return None


def set_default_devices(input_id: Optional[int], output_id: Optional[int]):
    """Update sounddevice defaults for this session."""
    try:
        import sounddevice as sd
        if input_id is not None:
            sd.default.device[0] = input_id
        if output_id is not None:
            sd.default.device[1] = output_id
        logger.info(f"Audio devices set: input={input_id}, output={output_id}")
    except Exception as e:
        logger.error(f"Failed to set audio devices: {e}")


def apply_config_defaults():
    """
    Apply DEFAULT_INPUT_DEVICE and DEFAULT_OUTPUT_DEVICE from config.
    If they are empty, the OS system default is used (no change needed).
    """
    input_name = config.DEFAULT_INPUT_DEVICE.strip()
    output_name = config.DEFAULT_OUTPUT_DEVICE.strip()

    input_id = find_device_id_by_name(input_name, require_input=True) if input_name else None
    output_id = find_device_id_by_name(output_name, require_output=True) if output_name else None

    if input_id is not None or output_id is not None:
        set_default_devices(input_id, output_id)
    else:
        logger.info("Audio: using OS system defaults (no device names configured)")
