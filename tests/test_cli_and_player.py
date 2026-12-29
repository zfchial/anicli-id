"""Offline unit tests for anicli_id CLI, entry point, and player."""

from __future__ import annotations

import subprocess
import sys
from unittest.mock import MagicMock, patch

from anicli_id import __version__, cli, player


def test_pick_best_video_prefers_direct_and_quality():
    videos = [
        {"quality": "1080p", "source": "embed_stream", "url": "https://e/1080"},
        {"quality": "480p", "source": "direct_stream", "url": "https://d/480.mp4"},
        {"quality": "720p", "source": "direct_stream", "url": "https://d/720.mp4"},
    ]

    assert cli._pick_best_video(videos, preferred_quality="720p") == 2
    assert cli._pick_best_video(videos, preferred_quality="480p") == 1
    # 1080p is embed only; direct_stream fallback still beats embed
    assert cli._pick_best_video(videos, preferred_quality="1080p") == 2

    embed_only = [
        {"quality": "480p", "source": "embed_stream", "url": "https://e/480"},
        {"quality": "1080p", "source": "embed_stream", "url": "https://e/1080"},
    ]
    assert cli._pick_best_video(embed_only, preferred_quality="1080p") == 1
    assert cli._pick_best_video([]) == 0


def test_select_video_for_episode_matches_mirror_and_avoids_index_error():
    preferred = {"quality": "720p", "mirror_name": "DesuStream", "source": "direct_stream"}

    ep_videos = [
        {"quality": "480p", "mirror_name": "Other", "source": "embed_stream", "url": "u1"},
        {"quality": "720p", "mirror_name": "DesuStream", "source": "direct_stream", "url": "u2"},
    ]
    picked = cli._select_video_for_episode(ep_videos, preferred, vid_idx=5)
    assert picked is ep_videos[1]

    # Different mirror name, same quality direct_stream
    ep_videos_2 = [
        {"quality": "720p", "mirror_name": "MirrorB", "source": "direct_stream", "url": "u3"},
    ]
    picked2 = cli._select_video_for_episode(ep_videos_2, preferred, vid_idx=5)
    assert picked2 is ep_videos_2[0]

    # No matching quality and out-of-range vid_idx -> falls back safely without IndexError
    ep_videos_3 = [
        {"quality": "480p", "mirror_name": "MirrorC", "source": "direct_stream", "url": "u4"},
    ]
    picked3 = cli._select_video_for_episode(ep_videos_3, preferred, vid_idx=99)
    assert picked3 is ep_videos_3[0]

    assert cli._select_video_for_episode([], preferred, vid_idx=0) is None


def test_sanitize_filename_and_alias():
    assert player.sanitize_filename("Re:Zero / Ep 1? *Sub*") == "ReZero__Ep_1_Sub"
    assert player.sanitize_filename("   ///   ") == "anime"
    assert len(player.sanitize_filename("a" * 300)) == 200
    assert player._sanitize_filename is player.sanitize_filename


def test_cli_help_has_no_rich_markup_and_version_succeeds():
    help_proc = subprocess.run(
        [sys.executable, "-m", "anicli_id", "--help"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert help_proc.returncode == 0
    assert "[bold cyan]" not in help_proc.stdout
    assert "[/bold cyan]" not in help_proc.stdout

    ver_proc = subprocess.run(
        [sys.executable, "-m", "anicli_id", "--version"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert ver_proc.returncode == 0
    assert __version__ in ver_proc.stdout


def test_flow_download_only_respects_quality_and_resolves_stream():
    fake_results = [{"title": "Frieren Subtitle Indonesia", "url": "https://a/frieren", "source": "otakudesu"}]
    fake_episodes = [{"episode_num": 5, "title": "Episode 5 Subtitle Indonesia", "url": "https://a/ep5"}]
    fake_videos = [
        {"quality": "360p", "source": "direct_stream", "url": "https://embed/360"},
        {"quality": "1080p", "source": "direct_stream", "url": "https://embed/1080"},
    ]

    with (
        patch("anicli_id.cli.search_by_source", return_value=fake_results) as mock_search,
        patch("anicli_id.cli.get_episode_list", return_value=fake_episodes),
        patch("anicli_id.cli.get_video_urls", return_value=fake_videos),
        patch("anicli_id.cli.resolve_stream_url", return_value="https://cdn.example/1080.mp4") as mock_resolve,
        patch("anicli_id.cli.download_video") as mock_download,
    ):
        cli.flow_download_only("frieren", episode_num=5, quality="1080p", source_filter="otakudesu")

    mock_search.assert_called_once_with("frieren", "otakudesu")
    mock_resolve.assert_called_once_with("otakudesu", "https://embed/1080")
    mock_download.assert_called_once()
    dl_args, dl_kwargs = mock_download.call_args
    assert dl_args[0] == "https://cdn.example/1080.mp4"
    assert dl_kwargs["quality"] == "1080p"


def test_flow_quick_play_marathon_passes_audio_url_to_play_multiple():
    fake_results = [{"title": "Frieren", "url": "https://a/frieren", "source": "muse_indonesia"}]
    fake_episodes = [
        {"episode_num": 1, "title": "Episode 1", "url": "https://a/ep1"},
        {"episode_num": 2, "title": "Episode 2", "url": "https://a/ep2"},
        {"episode_num": 3, "title": "Episode 3", "url": "https://a/ep3"},
    ]

    def fake_get_videos(src, url):
        ep_tag = url.rsplit("/", 1)[-1]
        return [
            {
                "quality": "720p",
                "source": "direct_stream",
                "url": f"https://v.example/{ep_tag}.mp4",
                "audio_url": f"https://a.example/{ep_tag}.m4a",
            }
        ]

    with (
        patch("anicli_id.cli.search_by_source", return_value=fake_results),
        patch("anicli_id.cli.get_episode_list", return_value=fake_episodes),
        patch("anicli_id.cli.get_video_urls", side_effect=fake_get_videos),
        patch("anicli_id.cli.resolve_stream_url", side_effect=lambda src, u: u),
        patch("anicli_id.cli.record_watch") as mock_record,
        patch("anicli_id.cli.discord_rpc"),
        patch("anicli_id.cli.play_multiple") as mock_play_multiple,
    ):
        cli.flow_quick_play("frieren", episode_num=2, source_filter="muse_indonesia", quality="720p", marathon=True)

    mock_record.assert_called_once_with("Frieren", "https://a/frieren", "muse_indonesia", 3, 3)
    mock_play_multiple.assert_called_once()
    video_list = mock_play_multiple.call_args[0][0]
    assert len(video_list) == 2
    assert video_list[0] == ("https://v.example/ep2.mp4", "720p", "Episode 2", False, "https://a.example/ep2.m4a")
    assert video_list[1] == ("https://v.example/ep3.mp4", "720p", "Episode 3", False, "https://a.example/ep3.m4a")


def test_play_multiple_passes_audio_url_to_play_video():
    items = [
        ("https://v.example/1.mp4", "720p", "Ep 1", False, "https://a.example/1.m4a"),
        ("https://v.example/2.mp4", "720p", "Ep 2", True),
    ]
    with patch("anicli_id.player.play_video", return_value=True) as mock_play:
        ok = player.play_multiple(items, title_prefix="Frieren")

    assert ok is True
    assert mock_play.call_count == 2
    mock_play.assert_any_call(
        "https://v.example/1.mp4",
        quality="720p",
        title="Frieren - Ep 1",
        use_ytdlp=False,
        audio_url="https://a.example/1.m4a",
    )
    mock_play.assert_any_call(
        "https://v.example/2.mp4",
        quality="720p",
        title="Frieren - Ep 2",
        use_ytdlp=True,
        audio_url="",
    )


def test_download_curl_and_wget_referer_only_for_otakudesu_or_desustream():
    ok_res = MagicMock(returncode=0)

    with patch("anicli_id.player.subprocess.run", return_value=ok_res) as mock_run:
        player._download_curl("https://cdn.example/video.mp4", "/tmp/v.mp4")
        cmd_other = mock_run.call_args[0][0]
        assert not any("otakudesu.host" in arg for arg in cmd_other)

        player._download_curl("https://desustream.com/video.mp4", "/tmp/v.mp4")
        cmd_desu = mock_run.call_args[0][0]
        assert any("otakudesu.host" in arg for arg in cmd_desu)

        player._download_wget("https://cdn.example/video.mp4", "/tmp/v.mp4")
        wcmd_other = mock_run.call_args[0][0]
        assert not any("otakudesu.host" in arg for arg in wcmd_other)

        player._download_wget("https://otakudesu.host/video.mp4", "/tmp/v.mp4")
        wcmd_ota = mock_run.call_args[0][0]
        assert any("otakudesu.host" in arg for arg in wcmd_ota)


def test_player_forwards_referer_and_user_agent_to_mpv_and_ytdlp():
    ok_res = MagicMock(returncode=0)

    with patch("anicli_id.player.subprocess.run", return_value=ok_res) as mock_run:
        ok = player._play_with_ytdlp(
            "https://vidhide.example/e/123",
            quality="360p",
            title="Ep 1",
            referer="https://desustream.com/",
        )
        assert ok is True
        cmd = mock_run.call_args[0][0]
        assert "--ytdl-format=bestvideo[height<=360]+bestaudio/best[height<=360]/best" in cmd
        assert "--referrer=https://desustream.com/" in cmd
        assert "--ytdl-raw-options-append=referer=https://desustream.com/" in cmd
        assert any(arg.startswith("--user-agent=Mozilla/5.0") for arg in cmd)
        assert any(arg.startswith("--ytdl-raw-options-append=user-agent=Mozilla/5.0") for arg in cmd)

        ok_direct = player._play_direct(
            "https://cdn.example/video.mp4",
            quality="720p",
            title="Ep 1",
            referer="https://player.example/",
        )
        assert ok_direct is True
        dcmd = mock_run.call_args[0][0]
        assert "--referrer=https://player.example/" in dcmd

        ok_dl = player._download_with_ytdlp(
            "https://vidhide.example/e/123",
            "/tmp/ep1.mp4",
            quality="720p",
            referer="https://desustream.com/",
        )
        assert ok_dl is True
        dlcmd = mock_run.call_args[0][0]
        assert "--referer" in dlcmd and "https://desustream.com/" in dlcmd
        assert "--user-agent" in dlcmd


def test_player_bidirectional_fallback_and_no_double_launch_on_html():
    with (
        patch("anicli_id.player.check_mpv_installed", return_value=True),
        patch("anicli_id.player.check_ytdlp_installed", return_value=True),
        patch("anicli_id.player._play_direct", return_value=False) as mock_direct,
        patch("anicli_id.player._play_with_ytdlp", return_value=True) as mock_ytdlp,
    ):
        # direct -> yt-dlp fallback succeeds
        assert player.play_video("https://cdn.example/stream.m3u8", use_ytdlp=False, referer="https://ref/") is True
        mock_direct.assert_called_once()
        mock_ytdlp.assert_called_once()

    with (
        patch("anicli_id.player.check_mpv_installed", return_value=True),
        patch("anicli_id.player.check_ytdlp_installed", return_value=True),
        patch("anicli_id.player._play_direct", return_value=False) as mock_direct,
        patch("anicli_id.player._play_with_ytdlp", return_value=False) as mock_ytdlp,
    ):
        # yt-dlp fails on HTML embed page -> must NOT double-launch _play_direct
        assert player.play_video("https://vidhide.example/e/abc", use_ytdlp=True) is False
        mock_ytdlp.assert_called_once()
        mock_direct.assert_not_called()

    # Empty URL fails cleanly without invoking mpv
    assert player.play_video("") is False


def test_rank_videos_deprioritizes_unplayable_download_hosts():
    videos = [
        {"quality": "720p", "source": "download_link", "url": "https://mega.nz/file/123"},
        {"quality": "480p", "source": "embed_stream", "url": "https://vidhide.example/e/480"},
        {"quality": "720p", "source": "embed_stream", "url": "https://vidhide.example/e/720"},
        {"quality": "480p", "source": "direct_stream", "url": "https://cdn.example/480.mp4"},
    ]
    ranked = cli._rank_videos(videos, preferred_quality="720p")
    assert ranked == [3, 2, 1, 0]
    assert cli._pick_best_video(videos, preferred_quality="720p") == 3
