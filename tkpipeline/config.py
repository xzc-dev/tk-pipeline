"""配置加载：TOML -> 带默认值的字典对象，缺项自动补默认，避免每个模块重复判空。"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, dict[str, Any]] = {
    "paths": {
        "input_dir": "assets/inbox",
        "build_dir": "build",
        "output_dir": "assets/out",
        "manifest": "build/manifest.json",
    },
    "collect": {
        "source": "local",
        "douk_base": "http://127.0.0.1:5555",
        "douk_endpoint": "",
        "limit": 5,
        "extensions": [".mp4", ".mov", ".mkv"],
    },
    "dedup": {
        "enabled": True,
        "mirror": True,
        "scale": 1.02,
        "noise": 3,
        "speed": 1.03,
        "crf": 23,
        "preset": "medium",
    },
    "publish": {
        "enabled": False,
        "account": "main",
        "cookie_file": "secrets/cookies.txt",
        "schedule_utc": "",
        "product_id": "",
        "caption": "",
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    """点号取值的只读配置，例如 cfg.get("dedup.crf", 23)。"""

    def __init__(self, data: dict, root: Path):
        self.data = _merge(DEFAULTS, data)
        self.root = root

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def path(self, dotted: str) -> Path:
        raw = str(self.get(dotted))
        p = Path(raw)
        return p if p.is_absolute() else (self.root / p)

    @classmethod
    def load(cls, path: Path) -> "Config":
        if not path.exists():
            return cls({}, Path.cwd())
        with path.open("rb") as fh:
            return cls(tomllib.load(fh), path.parent)
