"""
Error solver & diagnostic helper untuk anicli-id.
Mendiagnosis error umum (jaringan, domain, mpv/yt-dlp, dependency, bug kode)
dan menampilkan langkah perbaikan + panduan lapor ke GitHub Issues.
"""

import os
import platform
import shutil
import sys
import traceback
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .storage import get_config_dir

console = Console()

ISSUES_URL = "https://github.com/zfchial/anicli-id/issues/new"


def _save_error_log(exc: BaseException, context: str = "") -> Path | None:
    try:
        log_dir = get_config_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "last_error.log"
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        content = (
            f"Timestamp : {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
            f"Version   : anicli-id v{__version__}\n"
            f"OS        : {platform.system()} {platform.release()} ({platform.machine()})\n"
            f"Python    : {platform.python_version()}\n"
            f"Context   : {context or '-'}\n"
            f"Error     : {type(exc).__name__}: {exc}\n\n"
            f"{tb}"
        )
        log_path.write_text(content, encoding="utf-8")
        return log_path
    except Exception:
        return None


def _build_issue_link(exc: BaseException, context: str = "") -> str:
    title = f"[Bug] {type(exc).__name__}: {str(exc)[:60]}"
    body = (
        f"**Versi:** anicli-id v{__version__}\n"
        f"**OS:** {platform.system()} {platform.release()}\n"
        f"**Python:** {platform.python_version()}\n"
        f"**Konteks:** {context or '-'}\n"
        f"**Error:** `{type(exc).__name__}: {exc}`\n\n"
        f"**Langkah untuk mereproduksi:**\n1. ...\n"
    )
    params = urllib.parse.urlencode({"title": title, "body": body})
    return f"{ISSUES_URL}?{params}"


def _install_hint_for_os(tool: str) -> str:
    sys_name = platform.system()
    if sys_name == "Windows":
        if tool == "mpv":
            return "Jalankan ulang install.bat, atau: winget install mpv.io.mpv"
        return "pip install -U yt-dlp"
    if sys_name == "Darwin":
        return f"brew install {tool}"
    if shutil.which("apt-get"):
        return f"sudo apt install {tool}"
    if shutil.which("pacman"):
        return f"sudo pacman -S {tool}"
    if shutil.which("dnf"):
        return f"sudo dnf install {tool}"
    return f"Pasang '{tool}' lewat package manager distro kamu"


def diagnose_error(exc: BaseException, context: str = "") -> dict:
    """
    Klasifikasikan exception dan kembalikan dict:
    {category, summary, steps: list[str], is_code_bug: bool}
    """
    err_name = type(exc).__name__
    err_msg = str(exc)
    msg_lower = err_msg.lower()

    # 1. Network / DNS / HTTP / SSL errors
    net_names = (
        "ConnectionError", "Timeout", "ConnectTimeout", "ReadTimeout",
        "SSLError", "HTTPError", "RequestException", "URLError",
    )
    if err_name in net_names or any(k in msg_lower for k in (
        "name or service not known", "failed to resolve", "nodename nor servname",
        "timed out", "connection refused", "ssl", "403 forbidden", "502 bad gateway", "503",
    )):
        return {
            "category": "Koneksi / Domain Bermasalah",
            "summary": f"{err_name}: {err_msg or 'Gagal terhubung ke server sumber'}",
            "steps": [
                "Cek koneksi internet kamu.",
                "Jika situs diblokir ISP, coba pakai DNS 1.1.1.1 / 8.8.8.8 atau VPN.",
                "Domain Otakudesu/Samehadaku mungkin berubah — jalankan: [cyan]anicli-id --update[/cyan]",
                "Atau coba sumber lain sementara: [cyan]anicli-id -s samehadaku[/cyan] / [cyan]-s muse_indonesia[/cyan]",
            ],
            "is_code_bug": False,
        }

    # 2. Missing external binary (mpv / yt-dlp / git)
    if isinstance(exc, FileNotFoundError):
        for tool in ("mpv", "yt-dlp", "git"):
            if tool in msg_lower:
                return {
                    "category": f"Aplikasi '{tool}' Tidak Ditemukan",
                    "summary": f"Program '{tool}' belum terpasang atau tidak ada di PATH.",
                    "steps": [
                        f"Pasang {tool}: [cyan]{_install_hint_for_os(tool)}[/cyan]",
                        "Setelah terpasang, tutup dan buka ulang terminal lalu coba lagi.",
                    ],
                    "is_code_bug": False,
                }

    # 3. Missing Python module
    if isinstance(exc, (ModuleNotFoundError, ImportError)):
        return {
            "category": "Paket Python Tidak Lengkap",
            "summary": f"{err_name}: {err_msg}",
            "steps": [
                "Jalankan [cyan]anicli-id --update[/cyan] untuk memasang ulang dependensi.",
                "Atau jalankan ulang installer (install.bat / install.sh).",
            ],
            "is_code_bug": False,
        }

    # 4. Permission / Disk space error
    if isinstance(exc, PermissionError) or "permission denied" in msg_lower:
        return {
            "category": "Izin Akses File Ditolak",
            "summary": f"{err_name}: {err_msg}",
            "steps": [
                "Pastikan kamu punya izin tulis di folder tujuan (misalnya saat download).",
                "Coba pindah ke folder rumah (`cd ~`) lalu jalankan ulang anicli-id.",
            ],
            "is_code_bug": False,
        }

    if "no space left on device" in msg_lower:
        return {
            "category": "Ruang Disk Penuh",
            "summary": err_msg,
            "steps": [
                "Kosongkan sebagian ruang penyimpanan lalu coba lagi.",
            ],
            "is_code_bug": False,
        }

    # 5. Default: likely an internal code/parsing bug
    return {
        "category": "Kemungkinan Bug di Kode anicli-id",
        "summary": f"{err_name}: {err_msg or '(tanpa pesan)'}",
        "steps": [
            "Coba update dulu ke versi terbaru: [cyan]anicli-id --update[/cyan]",
            "Jika masih terjadi, laporkan bug ini ke GitHub Issues agar segera diperbaiki.",
        ],
        "is_code_bug": True,
    }


def handle_error(exc: BaseException, context: str = "") -> None:
    """
    Tampilkan panel bantuan error yang ramah pengguna + simpan crash log.
    """
    diag = diagnose_error(exc, context=context)
    log_path = _save_error_log(exc, context=context)

    lines = [
        f"[bold red]{diag['category']}[/bold red]",
        f"[dim]{diag['summary']}[/dim]",
        "",
        "[bold white]Cara memperbaiki:[/bold white]",
    ]
    for i, step in enumerate(diag["steps"], 1):
        lines.append(f"  [cyan]{i}.[/cyan] {step}")

    if diag["is_code_bug"]:
        issue_url = _build_issue_link(exc, context=context)
        lines.extend([
            "",
            "[bold yellow]Lapor ke GitHub:[/bold yellow]",
            f"  Link : [underline cyan]{ISSUES_URL}[/underline cyan]",
            f"  Info : [dim]anicli-id v{__version__} · {platform.system()} · Python {platform.python_version()} · {type(exc).__name__}[/dim]",
        ])
        if log_path:
            lines.append(f"  Log  : [dim]{log_path}[/dim] (lampirkan isi file ini jika perlu)")
    else:
        lines.extend([
            "",
            f"[dim]Masih bermasalah? Jalankan 'anicli-id --doctor' atau lapor ke {ISSUES_URL}[/dim]",
        ])

    console.print()
    console.print(
        Panel(
            "\n".join(lines),
            title="[bold red]⚠ Error Solver[/bold red]",
            box=box.ROUNDED,
            border_style="red",
            padding=(0, 2),
        )
    )


def show_playback_help(anime_title: str = "") -> None:
    """
    Bantuan cepat jika semua mirror gagal diputar oleh mpv.
    """
    lines = [
        "[bold yellow]Semua mirror gagal diputar untuk episode ini.[/bold yellow]",
        "",
        "[bold white]Yang bisa dicoba:[/bold white]",
        "  [cyan]1.[/cyan] Tekan [bold cyan][m][/bold cyan] untuk memilih mirror / kualitas lain secara manual.",
        "  [cyan]2.[/cyan] Update yt-dlp (mirror embed sering butuh yt-dlp terbaru): [cyan]pip install -U yt-dlp[/cyan]",
        "  [cyan]3.[/cyan] Cek koneksi / DNS (1.1.1.1) jika host mirror diblokir ISP.",
        f"  [cyan]4.[/cyan] Jika semua episode gagal, kemungkinan struktur situs berubah — lapor ke [underline cyan]{ISSUES_URL}[/underline cyan]",
    ]
    console.print()
    console.print(
        Panel(
            "\n".join(lines),
            title="[bold yellow]⚠ Bantuan Playback[/bold yellow]",
            box=box.ROUNDED,
            border_style="yellow",
            padding=(0, 2),
        )
    )


def run_doctor() -> bool:
    """
    Cek kesehatan environment anicli-id (Python, mpv, yt-dlp, koneksi Otakudesu).
    """
    import requests
    from .scrapers import otakudesu

    table = Table(
        title=f"[bold cyan]▸[/bold cyan] anicli-id Doctor [dim](v{__version__})[/dim]",
        title_justify="left",
        box=box.ROUNDED,
        border_style="bright_black",
        padding=(0, 1),
    )
    table.add_column("Komponen", style="bold white", min_width=20)
    table.add_column("Status", min_width=14)
    table.add_column("Detail / Saran", style="dim")

    all_ok = True

    py_ok = sys.version_info >= (3, 9)
    table.add_row(
        "Python",
        "[green]● OK[/green]" if py_ok else "[red]○ Lama[/red]",
        platform.python_version() + ("" if py_ok else " (butuh 3.9+)"),
    )
    if not py_ok:
        all_ok = False

    mpv_path = shutil.which("mpv")
    table.add_row(
        "mpv player",
        "[green]● OK[/green]" if mpv_path else "[red]○ Hilang[/red]",
        mpv_path or _install_hint_for_os("mpv"),
    )
    if not mpv_path:
        all_ok = False

    ytdlp_path = shutil.which("yt-dlp")
    table.add_row(
        "yt-dlp",
        "[green]● OK[/green]" if ytdlp_path else "[yellow]○ Opsional[/yellow]",
        ytdlp_path or "Disarankan untuk mirror embed: pip install -U yt-dlp",
    )

    try:
        r = requests.get(otakudesu.BASE_URL, headers=otakudesu.HEADERS, timeout=10)
        if r.status_code == 200:
            table.add_row("Otakudesu", "[green]● Terhubung[/green]", otakudesu.BASE_URL)
        else:
            all_ok = False
            table.add_row(
                "Otakudesu",
                f"[yellow]○ HTTP {r.status_code}[/yellow]",
                f"{otakudesu.BASE_URL} — coba 'anicli-id --update' atau lapor ke GitHub",
            )
    except Exception as e:
        all_ok = False
        table.add_row(
            "Otakudesu",
            "[red]○ Gagal[/red]",
            f"{type(e).__name__}: cek koneksi/DNS atau jalankan 'anicli-id --update'",
        )

    console.print()
    console.print(table)
    if not all_ok:
        console.print(f"[dim]  Butuh bantuan lebih lanjut? Lapor ke {ISSUES_URL}[/dim]\n")
    return all_ok
