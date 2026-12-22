"""Load frames.py without importing the package (whose __init__ needs Home Assistant)."""

import importlib.util
import sys
from pathlib import Path

_path = Path(__file__).parent.parent / "custom_components" / "meatmeet" / "frames.py"
_spec = importlib.util.spec_from_file_location("meatmeet_frames", _path)
frames = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = frames  # dataclasses looks the module up here
_spec.loader.exec_module(frames)
