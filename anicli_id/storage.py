"""
Local storage untuk riwayat tontonan (watch history) dan preferensi pengguna.
Disimpan di ~/.config/anicli-id/ (Linux/macOS) atau %APPDATA%/anicli-id/ (Windows).
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

MAX_HISTORY = 20

DEFAULT_CONFIG = {
    "default_quality": "720p",
    "auto_play_best": True,
    "default_source": "otakudesu",
}


def get_config_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / "anicli-id"
    return Path.home() / ".config" / "anicli-id"


def _history_path() -> Path:
    return get_config_dir() / "history.json"


def _config_path() -> Path:
    return get_config_dir() / "config.json"


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    path = _config_path()
    if not path.exists():
        return cfg
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            cfg.update(data)
    except Exception:
        pass
    return cfg


def save_config(cfg: dict) -> None:
    path = _config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def load_history() -> list[dict]:
    path = _history_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict) and item.get("url")]
    except Exception:
        pass
    return []


def record_watch(
    title: str,
    url: str,
    source: str,
    episode_num: int,
    total_episodes: int = 0,
) -> None:
    if not url or not title:
        return

    history = load_history()
    history = [item for item in history if item.get("url") != url]
    history.insert(0, {
        "title": title,
        "url": url,
        "source": source,
        "last_episode": episode_num,
        "total_episodes": total_episodes,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    history = history[:MAX_HISTORY]

    path = _history_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
