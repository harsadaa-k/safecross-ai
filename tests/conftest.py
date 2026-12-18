import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from safecross.config import load_config  # noqa: E402
from safecross.geometry.zones import CrossingZones  # noqa: E402
from safecross.simulation import scene  # noqa: E402


@pytest.fixture
def config():
    cfg = load_config()
    cfg.zones = scene.zones_config()
    cfg.calibration = scene.calibration_config()
    return cfg


@pytest.fixture
def zones():
    return CrossingZones.from_dict(scene.zones_config(), (scene.FRAME_W, scene.FRAME_H))
