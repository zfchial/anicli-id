"""
Player module — handle streaming & download video
Supports: mpv (direct), mpv + yt-dlp (for protected streams), download via yt-dlp/curl/wget
"""

from __future__ import annotations

import subprocess
import shutil
import sys
import os

from rich import box
from rich.console import Console
from rich.panel import Panel

console = Console()

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _resolve_referer(url: str, referer: str = "") -> str:
    if referer:
        return referer
    url_lower = (url or "").lower()
    if "otakudesu" in url_lower or "desustream" in url_lower:
        return "https://otakudesu.host/"
    if "samehadaku" in url_lower:
        return "https://samehadaku.li/"
    return ""


def _is_likely_direct_stream(url: str) -> bool:
    url_lower = (url or "").lower()
    return any(
        token in url_lower
        for token in (
            ".mp4",
            ".m3u8",
            ".webm",
            ".mkv",
            ".ts",
            "googlevideo",
            "videoplayback",
            "/api/file/",
        )
    )


def _print_now_playing(title: str, quality: str, mode: str):
    body = (
        f"[bold white]{title}[/bold white]\n"
        f"[dim]Kualitas:[/dim] [cyan]{quality}[/cyan]   "
        f"[dim]Mode:[/dim] [magenta]{mode}[/magenta]   "
        f"[dim]│  q: keluar · spasi: pause[/dim]"
    )
    console.print()
    console.print(
        Panel(
            body,
            title="[bold green]▶ Now Playing[/bold green]",
            box=box.ROUNDED,
            border_style="green",
            padding=(0, 2),
        )
    )


def check_mpv_installed() -> bool:
    return shutil.which("mpv") is not None


def check_ytdlp_installed() -> bool:
    return shutil.which("yt-dlp") is not None


def play_video(
    url: str,
    quality: str = "",
    title: str = "",
    use_ytdlp: bool = True,
    audio_url: str = "",
    referer: str = "",
) -> bool:
    """
    Putar video menggunakan mpv.
    
    Jika use_ytdlp=True dan yt-dlp tersedia, gunakan mpv + yt-dlp 
    (direkomendasikan untuk link yang dilindungi/redirect).
    Jika tidak, coba direct stream ke mpv, dengan fallback dua arah jika memungkinkan.
    
    Returns True jika berhasil, False jika gagal.
    """
    if not url or not str(url).strip():
        print("\n[ERROR] URL video kosong!")
        return False

    if not check_mpv_installed():
        print("\n[ERROR] mpv tidak ditemukan!")
        print("  Install dulu:")
        print("  • Debian/Ubuntu: sudo apt install mpv")
        print("  • Arch:         sudo pacman -S mpv")
        print("  • Fedora:       sudo dnf install mpv")
        print("  • macOS:        brew install mpv")
        print("  • Windows:      choco install mpv")
        return False

    if use_ytdlp and not audio_url and check_ytdlp_installed():
        if _play_with_ytdlp(url, quality, title, referer=referer):
            return True
        if _is_likely_direct_stream(url):
            print("       Mencoba fallback ke direct stream...")
            return _play_direct(url, quality, title, audio_url, referer=referer)
        return False

    if _play_direct(url, quality, title, audio_url, referer=referer):
        return True

    if not audio_url and check_ytdlp_installed():
        print("       Mencoba fallback ke mpv + yt-dlp...")
        return _play_with_ytdlp(url, quality, title, referer=referer)

    return False


def play_multiple(video_list: list[tuple], title_prefix: str = "") -> bool:
    """
    Putar MULTIPLE video berurutan (auto-play mode).
    video_list: list of (url, quality, title, use_ytdlp[, audio_url[, referer]])
    Setelah satu video selesai, langsung play video berikutnya.
    Pengguna bisa menekan Ctrl+C untuk stop auto-play.
    """
    total = len(video_list)
    
    console.print(f"\n[bold cyan] AUTO-PLAY MODE: {total} episode[/bold cyan]")
    console.print(f"   [dim]Tekan Ctrl+C untuk stop auto-play[/dim]\n")
    
    for i, item in enumerate(video_list, 1):
        url = item[0]
        quality = item[1]
        title = item[2]
        use_ytdlp = item[3] if len(item) > 3 else True
        audio_url = item[4] if len(item) > 4 else ""
        referer = item[5] if len(item) > 5 else ""
        
        full_title = f"{title_prefix} - {title}" if title_prefix else title
        console.print(f"\n[cyan]  [{i}/{total}] {full_title}[/cyan]")
        
        try:
            play_kwargs = {
                "quality": quality,
                "title": full_title,
                "use_ytdlp": use_ytdlp,
                "audio_url": audio_url,
            }
            if referer:
                play_kwargs["referer"] = referer
            success = play_video(url, **play_kwargs)
            if not success:
                console.print(f"[yellow]  Gagal memutar episode {i}. Skip ke berikutnya...[/yellow]")
        except KeyboardInterrupt:
            console.print("\n[yellow]  Auto-play dihentikan.[/yellow]")
            return False
    
    console.print(f"\n[green] Auto-play selesai! ({total} episode)[/green]")
    return True


def _play_with_ytdlp(url: str, quality: str = "", title: str = "", referer: str = "") -> bool:
    display_title = title or "Anime"
    effective_referer = _resolve_referer(url, referer)
    
    fmt = _get_ytdlp_format(quality)
    cmd = [
        "mpv",
        f"--title={display_title}",
        "--force-window=immediate",
        f"--user-agent={DEFAULT_USER_AGENT}",
        "--ytdl",
        f"--ytdl-format={fmt}",
        f"--ytdl-raw-options-append=user-agent={DEFAULT_USER_AGENT}",
    ]
    if effective_referer:
        cmd.append(f"--referrer={effective_referer}")
        cmd.append(f"--ytdl-raw-options-append=referer={effective_referer}")
    cmd.extend(["--", url])

    _print_now_playing(display_title, quality or "auto", "mpv + yt-dlp")

    try:
        process = subprocess.run(cmd)
        return process.returncode == 0
    except KeyboardInterrupt:
        print("\n  Dihentikan oleh user.")
        return True
    except Exception as e:
        print(f"\n[ERROR] Gagal memutar (yt-dlp mode): {e}")
        return False


def _play_direct(
    url: str,
    quality: str = "",
    title: str = "",
    audio_url: str = "",
    referer: str = "",
) -> bool:
    display_title = title or "Anime"
    effective_referer = _resolve_referer(url, referer)
    
    cmd = [
        "mpv",
        f"--title={display_title}",
        "--force-window=immediate",
        f"--user-agent={DEFAULT_USER_AGENT}",
    ]
    if effective_referer:
        cmd.append(f"--referrer={effective_referer}")
    if audio_url:
        cmd.append(f"--audio-file={audio_url}")
    cmd.extend(["--", url])

    _print_now_playing(display_title, quality or "default", "Direct stream")

    try:
        process = subprocess.run(cmd)
        return process.returncode == 0
    except KeyboardInterrupt:
        print("\n  Dihentikan oleh user.")
        return True
    except Exception as e:
        print(f"\n[ERROR] Gagal memutar video: {e}")
        return False


def _get_ytdlp_format(quality: str) -> str:
    """
    Tentukan format string untuk yt-dlp berdasarkan quality label.
    """
    q_lower = quality.lower() if quality else ""
    
    if "1080" in q_lower:
        return "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
    elif "720" in q_lower:
        return "bestvideo[height<=720]+bestaudio/best[height<=720]/best"
    elif "480" in q_lower:
        return "bestvideo[height<=480]+bestaudio/best[height<=480]/best"
    elif "360" in q_lower:
        return "bestvideo[height<=360]+bestaudio/best[height<=360]/best"
    else:
        return "best"


def download_video(
    url: str,
    output_path: str | None = None,
    title: str = "",
    quality: str = "",
    referer: str = "",
) -> bool:
    """
    Download video.
    Priority: yt-dlp > curl > wget
    
    Returns True jika berhasil.
    """
    if not url or not str(url).strip():
        print("[ERROR] URL download kosong!")
        return False

    if not output_path:
        safe_title = sanitize_filename(title or "anime_episode")
        output_path = f"./{safe_title}.mp4"

    if check_ytdlp_installed():
        return _download_with_ytdlp(url, output_path, quality, referer=referer)

    if shutil.which("curl"):
        return _download_curl(url, output_path, referer=referer)

    if shutil.which("wget"):
        return _download_wget(url, output_path, referer=referer)

    print("[ERROR] Tidak ada downloader yang tersedia!")
    print("  Install salah satu: yt-dlp (recommended), curl, atau wget")
    print("  yt-dlp: pip install yt-dlp")
    return False


def _download_with_ytdlp(
    url: str,
    output_path: str,
    quality: str = "",
    referer: str = "",
) -> bool:
    fmt = _get_ytdlp_format(quality)
    effective_referer = _resolve_referer(url, referer)
    
    cmd = [
        "yt-dlp",
        "-o", output_path,
        "--format", fmt,
        "--no-playlist",
        "--user-agent", DEFAULT_USER_AGENT,
    ]
    if effective_referer:
        cmd.extend(["--referer", effective_referer])
    cmd.append(url)

    print(f"\n Mendownload: {output_path}")
    print(f"   Format: {quality or 'best'}")
    print()

    try:
        result = subprocess.run(cmd)
        if result.returncode == 0:
            print(f"\n Download selesai: {output_path}")
            return True
        else:
            print(f"\n Download gagal dengan kode: {result.returncode}")
            return False
    except KeyboardInterrupt:
        print("\n  Download dibatalkan.")
        return False
    except Exception as e:
        print(f"[ERROR] yt-dlp gagal: {e}")
        return False


def _download_curl(url: str, output_path: str, referer: str = "") -> bool:
    effective_referer = _resolve_referer(url, referer)
    cmd = [
        "curl",
        "-L",           # Follow redirects
        "-o", output_path,
        "-H", f"User-Agent: {DEFAULT_USER_AGENT}",
        "--progress-bar",
    ]
    if effective_referer:
        cmd.extend(["-H", f"Referer: {effective_referer}"])
    cmd.append(url)

    print(f"\n Mendownload (curl): {output_path}")

    try:
        result = subprocess.run(cmd)
        return result.returncode == 0
    except Exception as e:
        print(f"[ERROR] curl gagal: {e}")
        return False


def _download_wget(url: str, output_path: str, referer: str = "") -> bool:
    effective_referer = _resolve_referer(url, referer)
    cmd = [
        "wget",
        "-O", output_path,
        f"--user-agent={DEFAULT_USER_AGENT}",
    ]
    if effective_referer:
        cmd.append(f"--referer={effective_referer}")
    cmd.append(url)

    print(f"\n Mendownload (wget): {output_path}")

    try:
        result = subprocess.run(cmd)
        return result.returncode == 0
    except Exception as e:
        print(f"[ERROR] wget gagal: {e}")
        return False


def sanitize_filename(name: str) -> str:
    import re
    name = re.sub(r'[^\w\s\-_.()\[\]]', '', name)
    name = name.replace(' ', '_')
    if len(name) > 200:
        name = name[:200]
    return name.strip('_') or "anime"


_sanitize_filename = sanitize_filename


def list_available_players() -> dict:
    return {
        "mpv": check_mpv_installed(),
        "yt-dlp": check_ytdlp_installed(),
        "curl": shutil.which("curl") is not None,
        "wget": shutil.which("wget") is not None,
    }
