"""Configuration loading (FR-14).

Settings live in ``config/``. Site-specific files (``crossing_zones.json``,
``calibration.json``) are git-ignored; when absent, the ``*.example.json``
versions are used so the project runs out of the box.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"


def resolve_path(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else REPO_ROOT / p


def _with_example_fallback(path: Path) -> Path:
    if path.exists():
        return path
    example = path.with_name(path.stem + ".example" + path.suffix)
    if example.exists():
        return example
    raise FileNotFoundError(f"Configuration file not found: {path} (and no {example.name})")


def load_yaml(path: str | Path) -> Dict[str, Any]:
    with open(resolve_path(path), "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def local_override_path(path: str | Path) -> Path:
    """``config/x.yaml`` -> ``config/x.local.yaml`` (git-ignored operator overrides)."""
    p = resolve_path(path)
    return p.with_name(p.stem + ".local" + p.suffix)


def load_yaml_with_local(path: str | Path) -> Dict[str, Any]:
    data = load_yaml(path)
    local = local_override_path(path)
    if local.exists():
        data = deep_merge(data, load_yaml(local))
    return data


def load_json(path: str | Path) -> Dict[str, Any]:
    with open(resolve_path(path), "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: str | Path, data: Dict[str, Any]) -> Path:
    p = resolve_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    return p


def save_yaml(path: str | Path, data: Dict[str, Any]) -> Path:
    p = resolve_path(path)
    with open(p, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False)
    return p


@dataclass
class AppConfig:
    settings: Dict[str, Any]
    zones: Dict[str, Any]
    calibration: Dict[str, Any]
    risk: Dict[str, Any]
    zones_path: Optional[Path] = None
    calibration_path: Optional[Path] = None
    risk_path: Optional[Path] = None
    overrides: Dict[str, Any] = field(default_factory=dict)

    def copy(self) -> "AppConfig":
        return copy.deepcopy(self)

    @property
    def video_source(self):
        src = self.settings.get("video", {}).get("source")
        if isinstance(src, str) and src.strip().lstrip("-").isdigit():
            return int(src)
        return src


def load_config(
    settings_path: str | Path = CONFIG_DIR / "settings.yaml",
    zones_path: str | Path | None = None,
    calibration_path: str | Path | None = None,
    risk_path: str | Path | None = None,
) -> AppConfig:
    settings = load_yaml_with_local(settings_path)
    zp = _with_example_fallback(resolve_path(zones_path or settings.get("zones_file", "config/crossing_zones.json")))
    cp = _with_example_fallback(
        resolve_path(calibration_path or settings.get("calibration_file", "config/calibration.json"))
    )
    rp = resolve_path(risk_path or settings.get("risk_parameters_file", "config/risk_parameters.yaml"))
    return AppConfig(
        settings=settings,
        zones=load_json(zp),
        calibration=load_json(cp),
        risk=load_yaml_with_local(rp),
        zones_path=zp,
        calibration_path=cp,
        risk_path=rp,
    )
