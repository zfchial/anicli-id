"""
CLI Interface untuk anicli-id v0.2.0
Mendukung multi-source (Otakudesu, Anoboy) dan auto-play next episode!
"""

from __future__ import annotations

import sys
import re
from rich import box
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, IntPrompt, Confirm
from rich.columns import Columns
from rich.text import Text

from . import __version__
from .sources import (
    search_by_source,
    get_ongoing_all,
    get_genre_list,
    get_anime_by_genre,
    get_anime_detail,
    get_episode_list,
    get_video_urls,
    resolve_stream_url,
)
from .scrapers import list_sources
from .player import (
    play_video,
    play_multiple,
    download_video,
    check_mpv_installed,
    list_available_players,
    sanitize_filename,
)
from .rpc import discord_rpc
from .storage import load_config, save_config, load_history, record_watch
from .updater import run_update, check_for_update
from .troubleshooter import show_playback_help

console = Console()

BANNER_ART = (
    "[bold magenta] ▄▀█ █▄ █ █ █▀▀ █   █   █ █▀▄[/bold magenta]\n"
    f"[bold cyan] █▀█ █ ▀█ █ █▄▄ █▄▄ █   █ █▄▀[/bold cyan]  [dim]v{__version__}[/dim]"
)

SOURCE_COLORS = {
    "otakudesu": "bright_blue",
    "samehadaku": "yellow",
    "muse_indonesia": "red",
}


def print_banner():
    tools = list_available_players()
    cfg = load_config()
    mpv_badge = "[green]● mpv[/green]" if tools["mpv"] else "[red]○ mpv[/red]"
    yt_badge = "[green]● yt-dlp[/green]" if tools["yt-dlp"] else "[yellow]○ yt-dlp[/yellow]"
    src_badge = f"[cyan]{cfg.get('default_source', 'otakudesu')}[/cyan]"
    qual_badge = f"[magenta]{cfg.get('default_quality', '720p')}[/magenta]"

    status_line = f"  {mpv_badge}   {yt_badge}   [dim]│[/dim]  Sumber: {src_badge}   Kualitas: {qual_badge}"
    body = f"{BANNER_ART}\n\n{status_line}"
    console.print()
    console.print(
        Panel(
            body,
            subtitle="[dim]Nonton Anime Sub Indo dari Terminal[/dim]",
            subtitle_align="right",
            box=box.ROUNDED,
            border_style="bright_black",
            padding=(0, 2),
        )
    )

    upd = check_for_update()
    if upd:
        console.print(
            Panel(
                f"[bold yellow]Versi baru tersedia:[/bold yellow] [dim]v{upd['current']}[/dim] → [bold green]v{upd['latest']}[/bold green]\n"
                f"[dim]Pilih [bold cyan]\\[u][/bold cyan] di Menu Utama atau jalankan [cyan]anicli-id --update[/cyan][/dim]",
                title="[bold yellow]★ Update Tersedia[/bold yellow]",
                box=box.ROUNDED,
                border_style="yellow",
                padding=(0, 2),
            )
        )


def print_search_results(results: list[dict], title: str | None = None):
    if not results:
        console.print(
            Panel(
                "[yellow]Tidak ditemukan hasil pencarian.[/yellow]\n"
                "[dim]Coba gunakan kata kunci lain atau cek ejaan.[/dim]",
                box=box.ROUNDED,
                border_style="yellow",
                padding=(0, 2),
            )
        )
        return

    table = Table(
        title=f"[bold cyan]▸[/bold cyan] {title or f'Hasil Pencarian · {len(results)} hasil'}",
        title_justify="left",
        title_style="bold white",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
        border_style="bright_black",
        pad_edge=True,
        padding=(0, 1),
    )
    table.add_column("#", style="bold dim", min_width=2, justify="right", no_wrap=True)
    table.add_column("Judul Anime", style="bold white", max_width=40, no_wrap=True, overflow="ellipsis")
    table.add_column("Sumber", justify="center", min_width=9, no_wrap=True)
    table.add_column("Info", style="green", justify="left", max_width=22, no_wrap=True, overflow="ellipsis")

    for i, anime in enumerate(results, 1):
        clean_title = re.sub(r'\s*Subtitle\s*Indonesia', '', anime["title"], flags=re.IGNORECASE).strip()

        source_id = anime.get("source", "?")
        color = SOURCE_COLORS.get(source_id, "cyan")
        source_display = f"[{color}]{source_id.upper()}[/{color}]"

        table.add_row(
            str(i),
            clean_title,
            source_display,
            anime.get("status") or anime.get("rating") or "-",
        )

    console.print()
    console.print(table)


def print_anime_detail(info: dict, fallback_title: str = "", source: str = ""):
    """
    Tampilkan kartu detail anime (Judul, Skor, Genre, Studio, Produser, Status, dll.).
    """
    title = re.sub(
        r'\s*Subtitle\s*Indonesia',
        '',
        info.get("title") or fallback_title or "Anime",
        flags=re.IGNORECASE,
    ).strip()
    japanese = info.get("japanese", "")
    score = info.get("score") or info.get("rating") or ""
    status = info.get("status", "")
    anime_type = info.get("type", "")
    total_ep = info.get("total_episodes", "")
    duration = info.get("duration", "")
    release = info.get("release_date", "")
    studio = info.get("studio", "")
    producer = info.get("producer", "")
    genres = info.get("genres", "")
    synopsis = info.get("synopsis", "")

    header_lines = [f"[bold cyan]{title}[/bold cyan]"]
    if japanese:
        jp_display = japanese if len(japanese) <= 32 else japanese[:31].rstrip() + "…"
        header_lines.append(f"[dim]{jp_display}[/dim]")

    meta = Table(box=None, show_header=False, padding=(0, 1))
    meta.add_column(style="dim", width=10, no_wrap=True)
    meta.add_column(max_width=24, overflow="fold")
    meta.add_column(style="dim", width=10, no_wrap=True)
    meta.add_column(max_width=24, overflow="fold")

    pairs = []
    if score:
        pairs.append(("Skor", f"[bold yellow]★ {score}[/bold yellow]"))
    if status:
        pairs.append(("Status", f"[green]{status}[/green]"))
    if anime_type:
        pairs.append(("Tipe", f"[white]{anime_type}[/white]"))
    if total_ep:
        pairs.append(("Total Ep", f"[white]{total_ep}[/white]"))
    if studio:
        pairs.append(("Studio", f"[bold white]{studio}[/bold white]"))
    if duration:
        pairs.append(("Durasi", f"[white]{duration}[/white]"))
    if producer:
        pairs.append(("Produser", f"[white]{producer}[/white]"))
    if release:
        pairs.append(("Rilis", f"[white]{release}[/white]"))

    for i in range(0, len(pairs), 2):
        k1, v1 = pairs[i]
        k2, v2 = pairs[i + 1] if i + 1 < len(pairs) else ("", "")
        meta.add_row(k1, v1, k2, v2)

    from rich.console import Group

    parts = [Text.from_markup("\n".join(header_lines))]
    if pairs:
        parts.append(Text(""))
        parts.append(meta)
    if genres:
        parts.append(Text.from_markup(f"\n[dim]Genre    :[/dim] [cyan]{genres}[/cyan]"))
    if synopsis:
        clean_syn = re.sub(r"\s+", " ", synopsis).strip()
        if len(clean_syn) > 420:
            cut = clean_syn[:420]
            last_dot = cut.rfind(".")
            if last_dot > 200:
                clean_syn = cut[:last_dot + 1]
            else:
                clean_syn = cut.rsplit(" ", 1)[0].rstrip(",;:") + "…"
        parts.append(Text.from_markup(f"\n[dim]Sinopsis :[/dim]\n[white]{clean_syn}[/white]"))

    subtitle = f"[dim]Sumber: {source.upper()}[/dim]" if source else None
    panel_width = min(console.width, 78)
    console.print()
    console.print(
        Panel(
            Group(*parts),
            title="[bold white]▸ Detail Anime[/bold white]",
            subtitle=subtitle,
            subtitle_align="right",
            box=box.ROUNDED,
            border_style="bright_black",
            width=panel_width,
            padding=(0, 2),
        )
    )


def print_episode_list(episodes: list[dict], anime_title: str = ""):
    if not episodes:
        console.print("\n[yellow]Tidak ada episode ditemukan.[/yellow]\n")
        return

    ep_numbers = [ep["episode_num"] for ep in episodes]
    total = len(episodes)

    table = Table(
        title=f"[bold green]▸[/bold green] Episode · {anime_title[:42]} [dim]({total} tersedia)[/dim]",
        title_justify="left",
        title_style="bold white",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold green",
        border_style="bright_black",
        padding=(0, 1),
    )
    table.add_column("#", style="bold dim", min_width=2, justify="right", no_wrap=True)
    table.add_column("Episode", style="bold white", justify="left", min_width=14, no_wrap=True)
    table.add_column("Judul", style="cyan", max_width=52, no_wrap=True, overflow="ellipsis")

    for i, ep in enumerate(episodes, 1):
        clean_title = re.sub(r'\s*Subtitle\s*Indonesia', '', ep["title"], flags=re.IGNORECASE).strip()

        ep_str = f"Episode {ep['episode_num']}"
        if ep == episodes[-1]:
            ep_str += " [bold green]NEW[/bold green]"

        table.add_row(str(i), ep_str, clean_title[:62])

    console.print()
    console.print(table)
    console.print(f"[dim]  Rentang episode: Ep {ep_numbers[0]}–{ep_numbers[-1]}[/dim]")


def print_video_options(videos: list[dict]):
    if not videos:
        console.print("\n[red]Tidak ada link video tersedia.[/red]\n")
        return

    table = Table(
        title=f"[bold yellow]▸[/bold yellow] Sumber Video [dim]({len(videos)} pilihan)[/dim]",
        title_justify="left",
        title_style="bold white",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold yellow",
        border_style="bright_black",
        padding=(0, 1),
    )
    table.add_column("#", style="bold dim", width=4, justify="right")
    table.add_column("Kualitas", style="bold", min_width=12)
    table.add_column("Tipe", justify="center", min_width=8)
    table.add_column("Mirror", style="cyan", min_width=16)

    for i, vid in enumerate(videos, 1):
        quality = vid.get("quality", "unknown")
        mirror = vid.get("mirror_name", vid.get("source", "unknown"))
        is_direct = vid.get("source") == "direct_stream"
        if is_direct:
            type_badge = "[green]DIRECT[/green]"
        elif _is_unplayable_video(vid):
            type_badge = "[yellow]DL-ONLY[/yellow]"
        else:
            type_badge = "[dim]EMBED[/dim]"

        if "STREAM" in quality.upper():
            quality = f"[bold green]{quality}[/bold green]"
            mirror = f"[bold green]{mirror}[/bold green]"
        elif "360" in quality:
            quality = f"[dim]{quality}[/dim]"
        elif "1080" in quality or "720" in quality:
            quality = f"[bold white]{quality}[/bold white]"

        table.add_row(str(i), quality, type_badge, mirror[:22])

    console.print()
    console.print(table)



UNPLAYABLE_HOST_DOMAINS = (
    "mega.nz",
    "megadrive",
    "mediafire.com",
    "acefile.co",
    "gofile.io",
    "zippyshare",
    "kfiles",
)


def _is_unplayable_video(vid: dict) -> bool:
    source = (vid.get("source") or "").lower()
    if source in ("download_link", "page_fallback"):
        return True
    url_lower = (vid.get("url") or "").lower()
    return any(domain in url_lower for domain in UNPLAYABLE_HOST_DOMAINS)


def _rank_videos(videos: list[dict], preferred_quality: str | None = None) -> list[int]:
    """
    Urutkan indeks video dari paling reliable & sesuai kualitas ke paling rendah.
    Tier: direct_stream > embed playable > unplayable/download_link.
    """
    if not videos:
        return []

    default_q = (preferred_quality or load_config().get("default_quality") or "720p").lower()
    base_order = ["720p", "480p", "1080p", "360p"]
    preferred = [default_q] + [q for q in base_order if q != default_q]

    def _sort_key(idx: int) -> tuple[int, int, int]:
        v = videos[idx]
        if v.get("source") == "direct_stream" and not _is_unplayable_video(v):
            tier = 0
        elif not _is_unplayable_video(v):
            tier = 1
        else:
            tier = 2

        q_lower = (v.get("quality") or "").lower()
        q_rank = len(preferred)
        for rank, q in enumerate(preferred):
            if q in q_lower:
                q_rank = rank
                break

        return (tier, q_rank, idx)

    return sorted(range(len(videos)), key=_sort_key)


def _pick_best_video(videos: list[dict], preferred_quality: str | None = None) -> int:
    """
    Pilih indeks video terbaik untuk streaming berdasarkan preferensi kualitas.
    Prioritas: direct_stream kualitas pilihan > direct lainnya > embed kualitas pilihan > download_link
    """
    ranked = _rank_videos(videos, preferred_quality=preferred_quality)
    return ranked[0] if ranked else 0


def _select_video_for_episode(videos: list[dict], preferred_vid: dict, vid_idx: int) -> dict | None:
    """
    Pilih video yang paling sesuai dengan pilihan user di episode pertama,
    tanpa risiko IndexError jika jumlah/urutan mirror antar episode berbeda.
    """
    if not videos:
        return None

    pref_quality = (preferred_vid.get("quality") or "").lower()
    pref_mirror = (preferred_vid.get("mirror_name") or "").lower()

    for v in videos:
        if (v.get("quality") or "").lower() == pref_quality and (v.get("mirror_name") or "").lower() == pref_mirror:
            return v

    for v in videos:
        if (v.get("quality") or "").lower() == pref_quality and v.get("source") == "direct_stream":
            return v

    for v in videos:
        if (v.get("quality") or "").lower() == pref_quality:
            return v

    if 0 <= vid_idx < len(videos):
        return videos[vid_idx]

    return videos[_pick_best_video(videos)]


def print_history(history: list[dict]):
    if not history:
        console.print("\n[yellow]  Belum ada riwayat tontonan.[/yellow]\n")
        return

    table = Table(
        title=f"[bold cyan]▸[/bold cyan] Riwayat Tontonan [dim]({len(history)} anime)[/dim]",
        title_justify="left",
        title_style="bold white",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
        border_style="bright_black",
        padding=(0, 1),
    )
    table.add_column("#", style="bold dim", min_width=2, justify="right", no_wrap=True)
    table.add_column("Judul Anime", style="bold white", max_width=42, no_wrap=True, overflow="ellipsis")
    table.add_column("Terakhir", style="green", justify="center", no_wrap=True)
    table.add_column("Sumber", justify="center", min_width=9, no_wrap=True)

    for i, item in enumerate(history, 1):
        source_id = item.get("source", "?")
        color = SOURCE_COLORS.get(source_id, "cyan")
        last_ep = item.get("last_episode", 0)
        total_ep = item.get("total_episodes", 0)
        ep_label = f"Ep {last_ep}/{total_ep}" if total_ep else f"Ep {last_ep}"
        table.add_row(
            str(i),
            item.get("title", "-"),
            ep_label,
            f"[{color}]{source_id.upper()}[/{color}]",
        )

    console.print(table)


def print_genre_list(genres: list[dict]):
    if not genres:
        console.print("\n[yellow]  Gagal mengambil daftar genre.[/yellow]\n")
        return

    cols = 3
    rows = (len(genres) + cols - 1) // cols
    table = Table(
        title=f"[bold cyan]▸[/bold cyan] Daftar Genre [dim]({len(genres)} tersedia)[/dim]",
        title_justify="left",
        title_style="bold white",
        box=box.ROUNDED,
        show_header=False,
        border_style="bright_black",
        pad_edge=True,
        padding=(0, 1),
    )
    for _ in range(cols):
        table.add_column(min_width=20)

    for r in range(rows):
        row_cells = []
        for c in range(cols):
            idx = r + c * rows
            if idx < len(genres):
                g = genres[idx]
                row_cells.append(f"[dim]{idx + 1:>2}.[/dim] [cyan]{g['name']}[/cyan]")
            else:
                row_cells.append("")
        table.add_row(*row_cells)

    console.print(table)


def flow_genre(
    genre_query: str | None = None,
    source_id: str = "otakudesu",
    standalone: bool = True,
) -> str:
    """
    Browse anime berdasarkan genre (default: Otakudesu).
    """
    if standalone:
        print_banner()
        if not check_mpv_installed():
            console.print("\n[bold red]  mpv tidak terinstall![/bold red]")
            console.print("[dim]Install: [cyan]sudo apt install mpv[/cyan][/dim]\n")
            if not Confirm.ask("Lanjutkan tanpa mpv?"):
                return "quit"

    with console.status("[bold green] Mengambil daftar genre...[/bold green]"):
        genres = get_genre_list(source_id=source_id)

    if not genres:
        console.print("\n[yellow]  Tidak bisa mengambil daftar genre.[/yellow]\n")
        return "quit" if standalone else "menu"

    if genre_query:
        q = genre_query.strip().lower()
        matched = next(
            (g for g in genres if g["slug"].lower() == q or g["name"].lower() == q),
            None,
        ) or next((g for g in genres if q in g["name"].lower() or q in g["slug"].lower()), None)
        if not matched:
            console.print(f"[red] Genre '{genre_query}' tidak ditemukan.[/red]")
            print_genre_list(genres)
            return "quit" if standalone else "menu"

        with console.status(f"[bold green] Mengambil anime genre {matched['name']}...[/bold green]"):
            results = get_anime_by_genre(matched["url"], source_id=source_id, limit=20)
        if not results:
            console.print(f"\n[yellow]  Tidak ada anime ditemukan untuk genre {matched['name']}.[/yellow]\n")
            return "quit" if standalone else "menu"
        return _flow_select_anime_and_play(
            results,
            table_title=f"Genre: {matched['name']} · {len(results)} anime",
            allow_main_menu=not standalone,
        )

    while True:
        print_genre_list(genres)
        back_hint = "0 untuk keluar" if standalone else "0 untuk kembali ke Menu Utama"
        console.print(f"[dim]Pilih nomor atau ketik nama genre ({back_hint})[/dim]")
        raw = Prompt.ask("Pilih genre", default="1").strip()

        if raw == "0":
            return "quit" if standalone else "menu"

        selected_genre = None
        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(genres):
                selected_genre = genres[idx]
        else:
            q = raw.lower()
            selected_genre = next(
                (g for g in genres if g["slug"].lower() == q or g["name"].lower() == q),
                None,
            ) or next((g for g in genres if q in g["name"].lower() or q in g["slug"].lower()), None)

        if not selected_genre:
            console.print(f"[red] Genre '{raw}' tidak ditemukan.[/red]")
            continue

        page = 1
        while True:
            with console.status(
                f"[bold green] Mengambil anime genre {selected_genre['name']} (hal. {page})...[/bold green]"
            ):
                results = get_anime_by_genre(selected_genre["url"], source_id=source_id, limit=20, page=page)

            if not results:
                console.print(f"\n[yellow]  Tidak ada anime lagi di halaman {page}.[/yellow]\n")
                break

            nav = _flow_select_anime_and_play(
                results,
                table_title=f"Genre: {selected_genre['name']} (Hal. {page}) · {len(results)} anime",
                allow_main_menu=True,
                allow_next_page=True,
            )
            if nav == "next_page":
                page += 1
                continue
            if nav == "quit":
                return "quit"
            break


def flow_settings():
    cfg = load_config()
    available_sources = [s["id"] for s in list_sources()] + ["all"]
    while True:
        auto_str = "[green]● ON[/green]" if cfg.get("auto_play_best", True) else "[yellow]○ OFF[/yellow]"
        qual_str = f"[cyan]{cfg.get('default_quality', '720p')}[/cyan]"
        src_val = cfg.get("default_source", "otakudesu")
        src_str = f"[bright_blue]{src_val}[/bright_blue]"

        grid = Table(box=None, show_header=False, padding=(0, 1))
        grid.add_column(width=5, justify="center")
        grid.add_column(min_width=36)
        grid.add_column(justify="right")
        grid.add_row("[bold cyan][1][/bold cyan]", "Auto-play kualitas terbaik", auto_str)
        grid.add_row("[bold cyan][2][/bold cyan]", "Kualitas default", qual_str)
        grid.add_row("[bold cyan][3][/bold cyan]", "Sumber default", src_str)
        grid.add_row("[dim][0][/dim]", "[dim]Kembali ke Menu Utama[/dim]", "")

        console.print()
        console.print(Panel(grid, title="[bold white]Pengaturan[/bold white]", box=box.ROUNDED, border_style="bright_black", padding=(0, 1)))

        choice = Prompt.ask("Pilihan", choices=["1", "2", "3", "0"], default="0")
        if choice == "1":
            cfg["auto_play_best"] = not cfg.get("auto_play_best", True)
            save_config(cfg)
            console.print("[green]Pengaturan disimpan.[/green]")
        elif choice == "2":
            q = Prompt.ask(
                "Pilih kualitas default",
                choices=["360p", "480p", "720p", "1080p"],
                default=cfg.get("default_quality", "720p"),
            )
            cfg["default_quality"] = q
            save_config(cfg)
            console.print(f"[green]Kualitas default diubah ke {q}.[/green]")
        elif choice == "3":
            s = Prompt.ask(
                "Pilih sumber default",
                choices=available_sources,
                default=src_val if src_val in available_sources else "otakudesu",
            )
            cfg["default_source"] = s
            save_config(cfg)
            console.print(f"[green]Sumber default diubah ke {s}.[/green]")
        else:
            return


def flow_continue(standalone: bool = True) -> str:
    """
    Lanjut nonton dari riwayat tontonan.
    """
    if standalone:
        print_banner()
        if not check_mpv_installed():
            console.print("\n[bold red]  mpv tidak terinstall![/bold red]")
            console.print("[dim]Install: [cyan]sudo apt install mpv[/cyan][/dim]\n")
            if not Confirm.ask("Lanjutkan tanpa mpv?"):
                return "quit"

    history = load_history()
    if not history:
        console.print("\n[yellow]  Belum ada riwayat tontonan.[/yellow]")
        console.print("[dim]Tonton 1 episode dulu agar muncul di sini.[/dim]\n")
        return "menu"

    while True:
        print_history(history)
        console.print("[dim]Ketik 0 untuk kembali[/dim]")
        valid = ["0"] + [str(i) for i in range(1, len(history) + 1)]
        choice = IntPrompt.ask("Pilih nomor anime", default=1, choices=valid)
        if choice == 0:
            return "menu"

        item = history[choice - 1]
        src = item.get("source", "otakudesu")
        anime_title = item["title"]
        anime_url = item["url"]
        last_ep = item.get("last_episode", 0)

        console.print(f"\n[bold cyan]{anime_title}[/bold cyan] [dim](terakhir: Ep {last_ep})[/dim]")
        with console.status("[bold green] Mengambil episode...[/bold green]"):
            episodes = get_episode_list(src, anime_url)

        if not episodes:
            console.print("[yellow]  Gagal mengambil daftar episode.[/yellow]")
            if standalone:
                return "quit"
            continue

        target_ep = next((e for e in episodes if e["episode_num"] == last_ep + 1), None)
        if not target_ep:
            target_ep = next((e for e in episodes if e["episode_num"] == last_ep), episodes[-1])

        console.print(f"[green]Melanjutkan ke Episode {target_ep['episode_num']}...[/green]")
        nav = _episode_session_loop(
            episodes,
            anime_title,
            src,
            anime_url=anime_url,
            allow_change_anime=len(history) > 1,
            allow_main_menu=not standalone,
            initial_ep=target_ep,
            quick_mode=load_config().get("auto_play_best", True),
        )
        if nav == "change_anime":
            history = load_history()
            continue
        return nav


def flow_ongoing(source_id: str = "otakudesu", limit: int = 20):
    """
    Browse daftar anime ongoing / rilisan terbaru lalu lanjut ke flow pilih episode & play.
    """
    print_banner()

    if not check_mpv_installed():
        console.print("\n[bold red]  mpv tidak terinstall![/bold red]")
        console.print("[dim]Install: [cyan]sudo apt install mpv[/cyan][/dim]\n")
        if not Confirm.ask("Lanjutkan tanpa mpv?"):
            return

    with console.status("[bold green] Mengambil daftar anime ongoing...[/bold green]"):
        results = get_ongoing_all(source_id=source_id, limit=limit)

    if not results:
        console.print("\n[yellow]  Tidak ada daftar anime ongoing dari source yang dipilih.[/yellow]\n")
        return

    _flow_select_anime_and_play(
        results,
        table_title=f"Anime Ongoing · {len(results)} tersedia",
        allow_main_menu=False,
    )


def flow_search_and_play():
    """
    Flow utama interaktif dengan Menu Utama berulang (Search / Ongoing / Lanjut Nonton / Pengaturan / Update).
    """
    print_banner()

    if not check_mpv_installed():
        console.print("\n[bold red]  mpv tidak terinstall![/bold red]")
        console.print("[dim]Install: [cyan]sudo apt install mpv[/cyan][/dim]\n")
        if not Confirm.ask("Lanjutkan tanpa mpv?"):
            return

    while True:
        history = load_history()
        cfg = load_config()
        auto_label = "ON" if cfg.get("auto_play_best", True) else "OFF"
        qual_label = cfg.get("default_quality", "720p")
        default_source = cfg.get("default_source", "otakudesu")

        menu = Table(box=None, show_header=False, padding=(0, 1))
        menu.add_column(width=5, justify="center")
        menu.add_column(min_width=28)
        menu.add_column(style="dim")

        menu.add_row("[bold cyan][1][/bold cyan]", "[bold white]Cari judul anime[/bold white]", f"default: {default_source}")
        menu.add_row("[bold green][2][/bold green]", "[bold white]Browse Ongoing[/bold white]", "rilisan terbaru")
        menu.add_row("[bold bright_blue][3][/bold bright_blue]", "[bold white]Browse Genre[/bold white]", "action, fantasy, dll.")
        if history:
            last = history[0]
            menu.add_row(
                "[bold yellow][4][/bold yellow]",
                "[bold white]Lanjut Nonton[/bold white]",
                f"{last['title'][:30]} · Ep {last.get('last_episode', '?')}",
            )
        else:
            menu.add_row("[bold yellow][4][/bold yellow]", "[bold white]Lanjut Nonton[/bold white]", "belum ada riwayat")
        menu.add_row(
            "[bold magenta][5][/bold magenta]",
            "[bold white]Pengaturan[/bold white]",
            f"Auto-play {auto_label} · {qual_label} · {default_source}",
        )
        upd = check_for_update()
        if upd:
            menu.add_row(
                "[bold green]\\[u][/bold green]",
                "[bold green]Update anicli-id[/bold green]",
                f"v{upd['latest']} tersedia!",
            )
        else:
            menu.add_row("[dim]\\[u][/dim]", "Update anicli-id", "cek / ambil versi terbaru")
        menu.add_row("[dim][0][/dim]", "[dim]Keluar[/dim]", "")

        console.print()
        console.print(
            Panel(
                menu,
                title="[bold white]Menu Utama[/bold white]",
                box=box.ROUNDED,
                border_style="bright_black",
                padding=(0, 1),
            )
        )

        menu_choice = Prompt.ask(
            "Pilihan",
            choices=["1", "2", "3", "4", "5", "u", "U", "0"],
            default="1",
        ).lower()

        if menu_choice == "0":
            console.print("[dim]Sampai jumpa![/dim]")
            return

        if menu_choice == "u":
            run_update()
            continue

        if menu_choice == "5":
            flow_settings()
            continue

        if menu_choice == "4":
            nav = flow_continue(standalone=False)
            if nav == "quit":
                return
            continue

        if menu_choice == "3":
            nav = flow_genre(source_id=default_source, standalone=False)
            if nav == "quit":
                return
            continue

        if menu_choice == "2":
            with console.status("[bold green] Mengambil daftar anime ongoing...[/bold green]"):
                results = get_ongoing_all(source_id=default_source, limit=20)
            if not results:
                console.print("\n[yellow]  Gagal mengambil daftar ongoing.[/yellow]\n")
                continue
            nav = _flow_select_anime_and_play(
                results,
                table_title=f"Anime Ongoing · {len(results)} tersedia",
                allow_main_menu=True,
            )
            if nav == "quit":
                return
            continue

        console.print(f"\n[bold] Cari anime[/bold] [dim](sumber: {default_source} · kosongkan untuk kembali)[/dim]")
        query = Prompt.ask("   Masukkan judul", default="").strip()

        if not query:
            continue

        discord_rpc.set_searching(query)
        with console.status(f"[bold green] Mencari di {default_source}...[/bold green]"):
            results = search_by_source(query, default_source)

        if not results:
            print_search_results(results)
            continue

        nav = _flow_select_anime_and_play(results, allow_main_menu=True)
        if nav == "quit":
            return


def _flow_select_anime_and_play(
    results: list[dict],
    table_title: str | None = None,
    allow_main_menu: bool = True,
    allow_next_page: bool = False,
) -> str:
    if not results:
        print_search_results(results, title=table_title)
        return "menu"

    while True:
        print_search_results(results, title=table_title)
        hints = []
        if allow_next_page:
            hints.append("n untuk halaman berikutnya")
        hints.append("0 untuk kembali" if allow_main_menu else "0 untuk keluar")
        console.print(f"[dim]Ketik {' · '.join(hints)}[/dim]")
        console.print()
        valid = ["0"] + [str(i) for i in range(1, len(results) + 1)]
        if allow_next_page:
            valid.extend(["n", "N"])
        raw_choice = Prompt.ask(
            "Pilih nomor anime",
            default="1",
            choices=valid,
        ).lower()
        if raw_choice == "n" and allow_next_page:
            return "next_page"
        choice = int(raw_choice)
        if choice == 0:
            return "menu" if allow_main_menu else "quit"

        selected = results[choice - 1]
        src = selected.get("source", "otakudesu")
        anime_title = re.sub(r'\s*Subtitle\s*Indonesia', '', selected['title'], flags=re.IGNORECASE).strip()

        with console.status("[bold green] Mengambil detail & episode...[/bold green]"):
            info, episodes = get_anime_detail(src, selected["url"])

        if info:
            print_anime_detail(info, fallback_title=anime_title, source=src)
        else:
            print_anime_detail(
                {"title": anime_title, "status": selected.get("status", ""), "genres": selected.get("genres", "")},
                fallback_title=anime_title,
                source=src,
            )

        if not episodes:
            print_episode_list(episodes, anime_title)
            if len(results) > 1 and Confirm.ask("Pilih anime lain?", default=True):
                continue
            return "menu" if allow_main_menu else "quit"

        nav = _episode_session_loop(
            episodes,
            anime_title,
            src,
            anime_url=selected["url"],
            allow_change_anime=len(results) > 1,
            allow_main_menu=allow_main_menu,
        )
        if nav != "change_anime":
            return nav


def _prompt_post_episode_nav(
    episodes: list[dict],
    current_ep_num: int | None,
    allow_change_anime: bool = True,
    allow_main_menu: bool = True,
) -> tuple[str, dict | None]:
    """
    Menu navigasi setelah selesai memutar/download/batal agar bisa langsung ganti episode,
    ganti mirror, download, atau kembali ke menu utama tanpa mengulang dari awal.
    Returns: (action, target_ep_or_None)
    """
    ep_index = None
    if current_ep_num is not None:
        for idx, ep in enumerate(episodes):
            if ep["episode_num"] == current_ep_num:
                ep_index = idx
                break

    current_ep = episodes[ep_index] if ep_index is not None else None
    next_ep = episodes[ep_index + 1] if ep_index is not None and ep_index + 1 < len(episodes) else None
    prev_ep = episodes[ep_index - 1] if ep_index is not None and ep_index > 0 else None

    items = []
    choices = []
    if next_ep:
        items.append(f"[bold green][n][/bold green] Next (Ep {next_ep['episode_num']})")
        choices.append("n")
    if prev_ep:
        items.append(f"[bold yellow][p][/bold yellow] Prev (Ep {prev_ep['episode_num']})")
        choices.append("p")
    if current_ep:
        items.append(f"[bold cyan][m][/bold cyan] Ganti mirror (Ep {current_ep['episode_num']})")
        items.append(f"[bold bright_blue][d][/bold bright_blue] Download Ep {current_ep['episode_num']}")
        choices.extend(["m", "d"])
    items.append("[bold white][e][/bold white] Pilih episode / Marathon")
    choices.append("e")
    if allow_change_anime:
        items.append("[bold magenta][a][/bold magenta] Ganti anime")
        choices.append("a")
    if allow_main_menu:
        items.append("[dim][0][/dim] Menu Utama")
        choices.append("0")
    items.append("[dim][q][/dim] Keluar")
    choices.append("q")

    nav_grid = Table(box=None, show_header=False, padding=(0, 2))
    nav_grid.add_column(min_width=28)
    nav_grid.add_column(min_width=28)
    for i in range(0, len(items), 2):
        left = items[i]
        right = items[i + 1] if i + 1 < len(items) else ""
        nav_grid.add_row(left, right)

    console.print()
    console.print(
        Panel(
            nav_grid,
            title="[bold white]Navigasi Episode[/bold white]",
            box=box.ROUNDED,
            border_style="bright_black",
            padding=(0, 1),
        )
    )

    default_choice = "n" if next_ep else "e"
    nav = Prompt.ask("Lanjut", choices=choices, default=default_choice).lower()

    if nav == "n" and next_ep:
        return ("episode", next_ep)
    if nav == "p" and prev_ep:
        return ("episode", prev_ep)
    if nav == "m" and current_ep:
        return ("mirror", current_ep)
    if nav == "d" and current_ep:
        return ("download_ep", current_ep)
    return (nav, None)


def _episode_session_loop(
    episodes: list[dict],
    anime_title: str,
    src: str,
    anime_url: str = "",
    allow_change_anime: bool = True,
    allow_main_menu: bool = True,
    initial_ep: dict | None = None,
    quick_mode: bool = False,
    preferred_quality: str | None = None,
) -> str:
    video_cache: dict[str, list[dict]] = {}
    ep_numbers = [ep["episode_num"] for ep in episodes]
    direct_ep = initial_ep
    force_prompt = False
    direct_download = False
    show_list = initial_ep is None

    def _fetch_videos(ep_item: dict, force_refresh: bool = False) -> list[dict]:
        ep_url = ep_item["url"]
        if force_refresh:
            video_cache.pop(ep_url, None)
        if ep_url in video_cache:
            return video_cache[ep_url]
        with console.status(f"[bold green] Mengambil link: Ep {ep_item['episode_num']}...[/bold green]"):
            vids = get_video_urls(src, ep_url)
        if vids:
            video_cache[ep_url] = vids
        return vids

    while True:
        last_ep_num = None
        cfg = load_config()
        auto_play_best = cfg.get("auto_play_best", True)

        if direct_ep is not None:
            mode = "1"
            selected_eps = [direct_ep]
            direct_ep = None
        else:
            if show_list:
                print_episode_list(episodes, anime_title)
            show_list = True

            console.print("\n[bold] Pilih Mode[/bold]")
            console.print("  [cyan]1[/cyan]. Nonton 1 episode")
            console.print("  [yellow]M[/yellow]. Marathon / Auto-play (nonton berurutan)")
            console.print("  [dim]0[/dim]. Kembali")
            console.print()

            mode = Prompt.ask("Pilih", choices=["1", "m", "M", "0"], default="1").lower()
            if mode == "0":
                return "change_anime" if allow_change_anime else ("menu" if allow_main_menu else "quit")

            start_ep = episodes[-1]["episode_num"]

            if mode == "1":
                console.print(f"\n[dim]Tersedia: Ep {ep_numbers[0]} – {ep_numbers[-1]} (0 untuk kembali)[/dim]")
                ep_choice = IntPrompt.ask("Nomor episode", default=start_ep)
                if ep_choice == 0:
                    continue

                selected_eps = []
                for ep in episodes:
                    if ep["episode_num"] == ep_choice:
                        selected_eps.append(ep)
                        break
                if not selected_eps and 1 <= ep_choice <= len(episodes):
                    selected_eps.append(episodes[ep_choice - 1])

                if not selected_eps:
                    console.print(f"[red] Episode {ep_choice} tidak ditemukan.[/red]")
                    continue
            else:
                console.print(f"\n[dim]Tersedia: Ep {ep_numbers[0]} – {ep_numbers[-1]}[/dim]")
                start = IntPrompt.ask("Mulai dari episode", default=start_ep)
                end = IntPrompt.ask("Sampai episode", default=ep_numbers[-1])

                selected_eps = [ep for ep in episodes if start <= ep["episode_num"] <= end]
                if not selected_eps:
                    console.print("[red] Tidak ada episode dalam range tersebut.[/red]")
                    continue

                console.print(f"[green] Akan memutar {len(selected_eps)} episode (Ep {start} – {end})[/green]")

        selected_videos = []
        for ep in selected_eps:
            ep_title_clean = re.sub(r'\s*Subtitle\s*Indonesia', '', ep['title'], flags=re.IGNORECASE).strip()
            videos = _fetch_videos(ep)
            if videos:
                selected_videos.append({
                    "ep": ep,
                    "title": ep_title_clean,
                    "videos": videos,
                })

        if not selected_videos:
            console.print("[red] Gagal mendapatkan link video.[/red]")
            last_ep_num = selected_eps[-1]["episode_num"]
        else:
            first_videos = selected_videos[0]["videos"]
            last_ep_num = selected_videos[-1]["ep"]["episode_num"]

            if direct_download:
                vid_choice = _pick_best_video(first_videos, preferred_quality=preferred_quality) + 1
                action = "download"
                direct_download = False
            elif (quick_mode or auto_play_best) and mode == "1" and not force_prompt:
                vid_choice = _pick_best_video(first_videos, preferred_quality=preferred_quality) + 1
                action = "play"
            else:
                force_prompt = False
                print_video_options(first_videos)
                console.print()
                default_video_idx = _pick_best_video(first_videos, preferred_quality=preferred_quality)
                vid_choice = IntPrompt.ask(
                    "Pilih sumber video",
                    default=default_video_idx + 1,
                    choices=[str(i) for i in range(1, len(first_videos) + 1)],
                )

                console.print()
                actions = ["play"]
                if mode == "m":
                    actions.append("play-all")
                actions.extend(["download", "copy-url", "batal"])

                default_action = "play" if mode == "1" else "play-all"
                action = Prompt.ask("Aksi", choices=actions, default=default_action)

            title_full = f"{anime_title} - {selected_eps[0]['title']}"
            title_full = re.sub(r'\s*Subtitle\s*Indonesia', '', title_full, flags=re.IGNORECASE).strip()

            if action == "play":
                first = selected_videos[0]
                chosen_idx = vid_choice - 1
                vid = first["videos"][chosen_idx]
                stream_url = resolve_stream_url(src, vid["url"])

                ep_title = first["title"]
                play_title = f"{anime_title} - {ep_title}"
                discord_rpc.set_watching(anime_title, first["ep"]["episode_num"], src)
                if anime_url:
                    record_watch(anime_title, anime_url, src, first["ep"]["episode_num"], len(episodes))
                needs_ytdlp = vid.get("source") != "direct_stream"

                ok = False
                if stream_url:
                    ok = play_video(
                        stream_url,
                        quality=vid["quality"],
                        title=play_title,
                        use_ytdlp=needs_ytdlp,
                        audio_url=vid.get("audio_url", ""),
                        referer=vid.get("referer", ""),
                    )
                if not ok:
                    ranked_indices = _rank_videos(first["videos"], preferred_quality=preferred_quality)
                    for alt_idx in ranked_indices:
                        if alt_idx == chosen_idx:
                            continue
                        alt = first["videos"][alt_idx]
                        alt_url = resolve_stream_url(src, alt["url"])
                        if not alt_url:
                            continue
                        console.print(
                            f"[yellow]  Mencoba mirror lain: {alt.get('mirror_name', 'Mirror')} "
                            f"({alt.get('quality', '?')})...[/yellow]"
                        )
                        alt_needs_ytdlp = alt.get("source") != "direct_stream"
                        if play_video(
                            alt_url,
                            quality=alt["quality"],
                            title=play_title,
                            use_ytdlp=alt_needs_ytdlp,
                            audio_url=alt.get("audio_url", ""),
                            referer=alt.get("referer", ""),
                        ):
                            ok = True
                            break
                if not ok:
                    video_cache.pop(first["ep"]["url"], None)
                    show_playback_help(anime_title)

                if len(selected_videos) > 1:
                    console.print()
                    if Confirm.ask("Lanjut ke episode berikutnya?", default=False):
                        _auto_play_remaining(selected_videos[1:], vid, vid_choice - 1, anime_title, src)

            elif action == "play-all":
                preferred_vid = first_videos[vid_choice - 1]
                video_list = []
                for ep_data in selected_videos:
                    vid = _select_video_for_episode(ep_data["videos"], preferred_vid, vid_choice - 1)
                    if not vid:
                        continue
                    stream_url = resolve_stream_url(src, vid["url"])
                    if not stream_url:
                        continue
                    needs_ytdlp = vid.get("source") != "direct_stream"
                    item = (stream_url, vid["quality"], ep_data["title"], needs_ytdlp, vid.get("audio_url", ""))
                    if vid.get("referer"):
                        item = (*item, vid["referer"])
                    video_list.append(item)

                if anime_url and selected_videos:
                    record_watch(anime_title, anime_url, src, selected_videos[-1]["ep"]["episode_num"], len(episodes))
                play_multiple(video_list, title_prefix=anime_title)

            elif action == "download":
                ep_data = selected_videos[0]
                vid = ep_data["videos"][vid_choice - 1]
                stream_url = resolve_stream_url(src, vid["url"]) or vid["url"]

                safe_filename = sanitize_filename(title_full)
                output_path = f"./{safe_filename}.mp4"
                download_video(
                    stream_url,
                    output_path=output_path,
                    title=title_full,
                    quality=vid["quality"],
                    referer=vid.get("referer", ""),
                )

            elif action == "copy-url":
                ep_data = selected_videos[0]
                vid = ep_data["videos"][vid_choice - 1]
                url = vid["url"]
                console.print(f"\n[cyan]{url}[/cyan]")

                try:
                    import pyperclip
                    pyperclip.copy(url)
                    console.print("[green] URL disalin![/green]")
                except ImportError:
                    pass

            else:
                console.print("[dim]Dibatalkan.[/dim]")

        nav, target_ep = _prompt_post_episode_nav(
            episodes,
            last_ep_num,
            allow_change_anime=allow_change_anime,
            allow_main_menu=allow_main_menu,
        )
        if nav == "episode" and target_ep:
            direct_ep = target_ep
            continue
        if nav == "mirror" and target_ep:
            video_cache.pop(target_ep["url"], None)
            direct_ep = target_ep
            force_prompt = True
            continue
        if nav == "download_ep" and target_ep:
            direct_ep = target_ep
            direct_download = True
            continue
        if nav == "e":
            quick_mode = False
            continue
        if nav == "a" and allow_change_anime:
            return "change_anime"
        if nav == "0" and allow_main_menu:
            return "menu"
        return "quit"


def _auto_play_remaining(remaining_videos: list, preferred_vid: dict, vid_idx: int, anime_title: str, src: str):
    video_list = []
    for ep_data in remaining_videos:
        vid = _select_video_for_episode(ep_data["videos"], preferred_vid, vid_idx)
        if not vid:
            continue
        stream_url = resolve_stream_url(src, vid["url"])
        if not stream_url:
            continue
        needs_ytdlp = vid.get("source") != "direct_stream"
        item = (stream_url, vid["quality"], ep_data["title"], needs_ytdlp, vid.get("audio_url", ""))
        if vid.get("referer"):
            item = (*item, vid["referer"])
        video_list.append(item)
    
    if video_list:
        play_multiple(video_list, title_prefix=anime_title)


def flow_quick_play(
    anime_query: str,
    episode_num: int | None = None,
    source_filter: str = "otakudesu",
    quality: str | None = None,
    marathon: bool = False,
):
    with console.status(f"[bold green] Mencari: {anime_query}...[/bold green]"):
        results = search_by_source(anime_query, source_filter)

    if not results:
        console.print(f"[red] Tidak ditemukan: '{anime_query}'[/red]")
        return

    selected = results[0]
    src = selected.get("source", "otakudesu")
    anime_title = re.sub(r'\s*Subtitle\s*Indonesia', '', selected['title'], flags=re.IGNORECASE).strip()
    console.print(f"[green][/green] [cyan]{anime_title}[/cyan] [dim]({src.upper()})[/dim]")

    with console.status("[bold green] Mengambil episode...[/bold green]"):
        episodes = get_episode_list(src, selected["url"])

    if not episodes:
        console.print("[red] Tidak ada episode.[/red]")
        return

    if marathon:
        if episode_num is None:
            ep_slice = episodes
        else:
            start_idx = next((i for i, e in enumerate(episodes) if e["episode_num"] == episode_num), None)
            if start_idx is None:
                console.print(f"[red] Episode {episode_num} tidak ditemukan.[/red]")
                console.print(f"[dim]Tersedia: Ep {episodes[0]['episode_num']} - {episodes[-1]['episode_num']}[/dim]")
                return
            ep_slice = episodes[start_idx:]

        video_list = []
        last_ep_num = None
        for ep_item in ep_slice:
            ep_title = re.sub(r'\s*Subtitle\s*Indonesia', '', ep_item['title'], flags=re.IGNORECASE).strip()
            with console.status(f"[bold green] Mengambil link: Ep {ep_item['episode_num']}...[/bold green]"):
                videos = get_video_urls(src, ep_item["url"])
            if not videos:
                console.print(f"[yellow] Skip Ep {ep_item['episode_num']} (tidak ada link video).[/yellow]")
                continue
            vid = videos[_pick_best_video(videos, preferred_quality=quality)]
            stream_url = resolve_stream_url(src, vid["url"])
            if not stream_url:
                continue
            needs_ytdlp = vid.get("source") != "direct_stream"
            item = (stream_url, vid["quality"], ep_title, needs_ytdlp, vid.get("audio_url", ""))
            if vid.get("referer"):
                item = (*item, vid["referer"])
            video_list.append(item)
            last_ep_num = ep_item["episode_num"]

        if not video_list:
            console.print("[red] Gagal mendapatkan link video.[/red]")
            return

        if last_ep_num is not None:
            discord_rpc.set_watching(anime_title, ep_slice[0]["episode_num"], src)
            record_watch(anime_title, selected["url"], src, last_ep_num, len(episodes))
        play_multiple(video_list, title_prefix=anime_title)
        return

    if episode_num is None:
        ep = episodes[-1]
    else:
        ep = next((e for e in episodes if e["episode_num"] == episode_num), None)
        if not ep:
            console.print(f"[red] Episode {episode_num} tidak ditemukan.[/red]")
            console.print(f"[dim]Tersedia: Ep {episodes[0]['episode_num']} - {episodes[-1]['episode_num']}[/dim]")
            return

    _episode_session_loop(
        episodes,
        anime_title,
        src,
        anime_url=selected["url"],
        allow_change_anime=False,
        allow_main_menu=False,
        initial_ep=ep,
        quick_mode=True,
        preferred_quality=quality,
    )


def flow_download_only(anime_query: str, episode_num: int, quality: str = "720p", source_filter: str = "otakudesu"):
    with console.status(f"[bold green] Mencari: {anime_query}...[/bold green]"):
        results = search_by_source(anime_query, source_filter)

    if not results:
        console.print(f"[red] Tidak ditemukan: '{anime_query}'[/red]")
        return

    selected = results[0]
    src = selected.get("source", "otakudesu")
    anime_title = re.sub(r'\s*Subtitle\s*Indonesia', '', selected['title'], flags=re.IGNORECASE).strip()
    console.print(f"[green][/green] [cyan]{anime_title}[/cyan] [dim]({src.upper()})[/dim]")

    with console.status("[bold green] Mengambil episode...[/bold green]"):
        episodes = get_episode_list(src, selected["url"])

    if not episodes:
        console.print("[red] Tidak ada episode.[/red]")
        return

    ep = next((e for e in episodes if e["episode_num"] == episode_num), None)
    if not ep:
        console.print(f"[red] Episode {episode_num} tidak ditemukan.[/red]")
        console.print(f"[dim]Tersedia: Ep {episodes[0]['episode_num']} - {episodes[-1]['episode_num']}[/dim]")
        return

    ep_title = re.sub(r'\s*Subtitle\s*Indonesia', '', ep['title'], flags=re.IGNORECASE).strip()
    console.print(f"[green][/green] {ep_title}")

    with console.status("[bold green] Mengambil link video...[/bold green]"):
        videos = get_video_urls(src, ep["url"])

    if not videos:
        console.print("[red] Tidak ada link video.[/red]")
        return

    vid = videos[_pick_best_video(videos, preferred_quality=quality)]
    stream_url = resolve_stream_url(src, vid["url"]) or vid["url"]

    title_full = f"{anime_title} - {ep_title}"
    safe_filename = sanitize_filename(title_full)
    output_path = f"./{safe_filename}.mp4"
    download_video(
        stream_url,
        output_path=output_path,
        title=title_full,
        quality=vid["quality"],
        referer=vid.get("referer", ""),
    )


def main():
    flow_search_and_play()
