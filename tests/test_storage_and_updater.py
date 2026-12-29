"""Offline unit tests for anicli_id storage and updater modules."""

from __future__ import annotations

import io
import json
import time
from unittest.mock import MagicMock, patch

from anicli_id import storage, updater


def test_load_and_save_config(tmp_path):
    with patch("anicli_id.storage.get_config_dir", return_value=tmp_path):
        # Defaults when file does not exist
        cfg = storage.load_config()
        assert cfg == storage.DEFAULT_CONFIG

        cfg["default_quality"] = "1080p"
        cfg["auto_play_best"] = False
        storage.save_config(cfg)

        loaded = storage.load_config()
        assert loaded["default_quality"] == "1080p"
        assert loaded["auto_play_best"] is False
        assert loaded["default_source"] == storage.DEFAULT_CONFIG["default_source"]


def test_record_watch_deduplication_and_max_history(tmp_path):
    with patch("anicli_id.storage.get_config_dir", return_value=tmp_path):
        # Insert MAX_HISTORY + 5 distinct items
        total_items = storage.MAX_HISTORY + 5
        for i in range(1, total_items + 1):
            storage.record_watch(
                title=f"Anime {i}",
                url=f"https://example.com/anime/{i}",
                source="otakudesu",
                episode_num=1,
                total_episodes=12,
            )

        history = storage.load_history()
        assert len(history) == storage.MAX_HISTORY
        # Most recent should be first
        assert history[0]["url"] == f"https://example.com/anime/{total_items}"

        # Re-recording an existing URL deduplicates and moves it to index 0
        dup_url = f"https://example.com/anime/{total_items - 3}"
        storage.record_watch(
            title=f"Anime {total_items - 3}",
            url=dup_url,
            source="otakudesu",
            episode_num=5,
            total_episodes=12,
        )
        history_after = storage.load_history()
        assert len(history_after) == storage.MAX_HISTORY
        assert history_after[0]["url"] == dup_url
        assert history_after[0]["last_episode"] == 5
        assert sum(1 for item in history_after if item["url"] == dup_url) == 1


def test_parse_version():
    assert updater._parse_version("0.2.0") == (0, 2, 0)
    assert updater._parse_version("v1.10.3") == (1, 10, 3)
    assert updater._parse_version("") == (0,)
    assert updater._parse_version("1.2.0") > updater._parse_version("0.9.9")


def test_check_for_update_cache_hit_and_miss(tmp_path):
    cache_file = tmp_path / "update_check.json"

    with (
        patch("anicli_id.updater.get_config_dir", return_value=tmp_path),
        patch.object(updater, "__version__", "0.2.0"),
    ):
        # Cache hit (fresh cache -> no network call)
        cache_file.write_text(
            json.dumps({
                "checked_at": time.time(),
                "latest": "0.3.0",
                "url": "https://github.com/zfchial/anicli-id/releases/tag/v0.3.0",
            }),
            encoding="utf-8",
        )
        with patch("anicli_id.updater.urllib.request.urlopen") as mock_urlopen:
            info = updater.check_for_update(force=False)

        mock_urlopen.assert_not_called()
        assert info is not None
        assert info["current"] == "0.2.0"
        assert info["latest"] == "0.3.0"

        # Cache miss (expired cache -> calls urlopen and updates cache)
        cache_file.write_text(
            json.dumps({
                "checked_at": time.time() - updater.CHECK_TTL_SECONDS - 60,
                "latest": "0.2.0",
                "url": "https://example.com/old",
            }),
            encoding="utf-8",
        )
        payload = json.dumps({
            "tag_name": "v0.4.0",
            "html_url": "https://github.com/zfchial/anicli-id/releases/tag/v0.4.0",
        }).encode("utf-8")
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = io.BytesIO(payload)
        mock_resp.__exit__.return_value = False

        with patch("anicli_id.updater.urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
            info2 = updater.check_for_update(force=False)

        mock_urlopen.assert_called_once()
        assert info2 is not None
        assert info2["latest"] == "0.4.0"
        saved = json.loads(cache_file.read_text(encoding="utf-8"))
        assert saved["latest"] == "0.4.0"


def test_run_update_aborts_on_dirty_git_status(tmp_path):
    (tmp_path / ".git").mkdir()

    dirty_status = MagicMock(returncode=0, stdout=" M anicli_id/cli.py\n")

    with (
        patch("anicli_id.updater.check_for_update", return_value=None),
        patch("anicli_id.updater._package_root", return_value=tmp_path),
        patch("anicli_id.updater.shutil.which", return_value="/usr/bin/git"),
        patch("anicli_id.updater.subprocess.run", return_value=dirty_status) as mock_run,
        patch("anicli_id.updater._update_via_zip") as mock_zip,
    ):
        result = updater.run_update()

    assert result is False
    mock_zip.assert_not_called()
    # Only `git status --porcelain` should have been called (no fetch/reset)
    assert mock_run.call_count == 1
    assert "status" in mock_run.call_args[0][0]
    assert "--porcelain" in mock_run.call_args[0][0]
