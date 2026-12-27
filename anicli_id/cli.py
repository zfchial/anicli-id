"""
CLI Interface untuk anicli-id v0.2.0
Mendukung multi-source (Otakudesu, Anoboy) dan auto-play next episode!
"""

import sys
import re
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, IntPrompt, Confirm
from rich.columns import Columns
from rich.text import Text

from .sources import search_all, get_ongoing_all, get_episode_list, get_video_urls, resolve_stream_url
from .scrapers import list_sources
from .player import play_video, play_multiple, download_video, check_mpv_installed, list_available_players
from .rpc import discord_rpc

console = Console()

BANNER = "[bold magenta]ANICLI-ID[/bold magenta] [dim]v0.3.0[/dim]"

SOURCE_COLORS = {
    "otakudesu": "blue",
    "anoboy": "green",
    "samehadaku": "yellow",
    "muse_indonesia": "red",
}


def print_banner():
    console.print(Panel(BANNER, subtitle="Nonton anime dari terminal", border_style="magenta", padding=(0, 2)))


def print_system_info():
    tools = list_available_players()
    table = Table(box=None, show_header=False, padding=(0, 1))
    table.add_column("Label", style="cyan")
    table.add_column("Value")
    table.add_row("Sumber", ", ".join(s["name"] for s in list_sources()))
    table.add_row("Player", "[green]mpv siap[/green]" if tools["mpv"] else "[red]mpv tidak ditemukan[/red]")
    table.add_row("YouTube", "[green]yt-dlp siap[/green]" if tools["yt-dlp"] else "[yellow]yt-dlp tidak ditemukan[/yellow]")
    console.print(Panel(table, title="Status", border_style="dim", padding=(0, 1)))


def print_search_results(results: list[dict], title: str | None = None):
    if not results:
        console.print("\n[yellow]  Tidak ditemukan hasil pencarian.[/yellow]")
        console.print("[dim]Coba gunakan kata kunci lain atau cek ejaan.[/dim]\n")
        return

    table = Table(
        title=title or f"Hasil Pencarian · {len(results)} hasil",
        title_style="bold cyan",
        show_header=True,
        header_style="bold magenta",
        border_style="blue",
        pad_edge=True,
    )
    table.add_column("#", style="dim", width=4, justify="center")
    table.add_column("Judul Anime", style="bold cyan", min_width=36, overflow="ellipsis")
    table.add_column("Sumber", justify="center", min_width=12)
    table.add_column("Info", style="green", justify="center", overflow="ellipsis")

    for i, anime in enumerate(results, 1):
        title = anime["title"]
        title = re.sub(r'\s*Subtitle\s*Indonesia', '', title, flags=re.IGNORECASE).strip()
        
        source_id = anime.get("source", "?")
        color = SOURCE_COLORS.get(source_id, "cyan")
        source_display = f"[{color}]{source_id.upper()}[/{color}]"
        
        table.add_row(
            str(i),
            title,
            source_display,
            anime.get("status") or anime.get("rating") or "-",
        )

    console.print(table)


def print_episode_list(episodes: list[dict], anime_title: str = ""):
    if not episodes:
        console.print("\n[yellow]  Tidak ada episode ditemukan.[/yellow]\n")
        return

    ep_numbers = [ep["episode_num"] for ep in episodes]
    total = len(episodes)
    
    table = Table(
        title=f"Episode · {anime_title[:40]} · {total} tersedia",
        title_style="bold green",
        show_header=True,
        header_style="bold green",
        border_style="green",
    )
    table.add_column("#", style="dim", width=5, justify="center")
    table.add_column("Episode", style="bold", justify="center")
    table.add_column("Judul", style="cyan")

    for i, ep in enumerate(episodes, 1):
        title = ep["title"]
        title = re.sub(r'\s*Subtitle\s*Indonesia', '', title, flags=re.IGNORECASE).strip()
        
        ep_str = f"Episode {ep['episode_num']}"
        if ep == episodes[-1]:
            ep_str += " [bold green][/]"
        
        table.add_row(str(i), ep_str, title[:60])

    console.print(table)
    console.print(f"[dim]Rentang episode: {ep_numbers[0]}–{ep_numbers[-1]} · pilih nomor episode[/dim]")


def print_video_options(videos: list[dict]):
    if not videos:
        console.print("\n[red] Tidak ada link video tersedia.[/red]\n")
        return

    table = Table(
        title=f"Sumber Video · {len(videos)} pilihan",
        title_style="bold yellow",
        show_header=True,
        header_style="bold yellow",
        border_style="yellow",
    )
    table.add_column("#", style="dim", width=4, justify="center")
    table.add_column("Type / Kualitas", style="bold", min_width=22)
    table.add_column("Mirror / Sumber", style="cyan", min_width=16)

    for i, vid in enumerate(videos, 1):
        quality = vid.get("quality", "unknown")
        mirror = vid.get("mirror_name", vid.get("source", "unknown"))
        
        if "STREAM" in quality.upper():
            quality = f"[bold green] {quality}[/bold green]"
            mirror = f"[bold green]{mirror}[/bold green]"
        elif "360" in quality:
            quality = f"[dim]{quality}[/dim]"
        elif "1080" in quality:
            quality = f"[bold]{quality}[/bold]"
        
        table.add_row(str(i), quality, mirror[:20])

    console.print(table)



def select_source() -> str | None:
    sources = list_sources()
    
    console.print("\n[bold cyan]Sumber Streaming[/bold cyan]")
    console.print("[dim]Pilih sumber untuk mencari judul anime[/dim]\n")
    
    for i, s in enumerate(sources, 1):
        color = SOURCE_COLORS.get(s["id"], "cyan")
        console.print(f"  [{color}]{i}[/{color}] [bold {color}]{s['name']}[/bold {color}] — [dim]{s['description']}[/dim]")
    
    console.print("  [yellow]A[/yellow] [bold]Semua sumber[/bold] — [dim]gabungkan hasil pencarian[/dim]")
    console.print()
    
    choice = Prompt.ask("Pilihan", default="1")
    
    if choice.upper() == "A":
        return "all"
    
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(sources):
            return sources[idx]["id"]
    except ValueError:
        pass
    
    return "all"


def _pick_best_video(videos: list[dict]) -> int:
    """
    Pilih indeks video terbaik untuk streaming.
    Prioritas: direct_stream 720p > direct_stream 480p > direct lainnya > embed
    """
    if not videos:
        return 0

    preferred = ["720p", "480p", "1080p", "360p"]

    for q in preferred:
        for i, v in enumerate(videos):
            if q in v.get("quality", "").lower() and v.get("source") == "direct_stream":
                return i

    for i, v in enumerate(videos):
        if v.get("source") == "direct_stream":
            return i

    for q in preferred:
        for i, v in enumerate(videos):
            if q in v.get("quality", "").lower():
                return i

    return 0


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


def flow_ongoing(source_id: str = "all", limit: int = 20):
    """
    Browse daftar anime ongoing / rilisan terbaru lalu lanjut ke flow pilih episode & play.
    """
    print_banner()
    print_system_info()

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

    _flow_select_anime_and_play(results, table_title=f"Anime Ongoing · {len(results)} tersedia")


def flow_search_and_play():
    """
    Flow utama interaktif:
    Pilih Menu (Search / Ongoing) → Pilih Anime → Pilih Episode(s) → Pilih Kualitas → Play/Download
    """
    print_banner()
    print_system_info()

    if not check_mpv_installed():
        console.print("\n[bold red]  mpv tidak terinstall![/bold red]")
        console.print("[dim]Install: [cyan]sudo apt install mpv[/cyan][/dim]\n")
        if not Confirm.ask("Lanjutkan tanpa mpv?"):
            return

    console.print("\n[bold cyan]Menu Utama[/bold cyan]")
    console.print("  [cyan]1[/cyan] [bold]Cari judul anime[/bold]")
    console.print("  [green]2[/green] [bold]Browse Ongoing / Rilisan Terbaru[/bold]")
    console.print()
    menu_choice = Prompt.ask("Pilihan", choices=["1", "2"], default="1")

    if menu_choice == "2":
        with console.status("[bold green] Mengambil daftar anime ongoing...[/bold green]"):
            results = get_ongoing_all(source_id="all", limit=20)
        if not results:
            console.print("\n[yellow]  Gagal mengambil daftar ongoing.[/yellow]\n")
            return
        _flow_select_anime_and_play(results, table_title=f"Anime Ongoing · {len(results)} tersedia")
        return

    source_id = select_source()
    if not source_id:
        return

    console.print("\n[bold] Cari anime[/bold]")
    query = Prompt.ask("   Masukkan judul").strip()

    if not query:
        console.print("[yellow]Query kosong.[/yellow]")
        return

    discord_rpc.set_searching(query)
    with console.status("[bold green] Mencari di semua sumber...[/bold green]"):
        if source_id == "all":
            results = search_all(query)
        else:
            from .scrapers import SOURCES
            module = SOURCES[source_id]["module"]
            results = module.search_anime(query)
            for r in results:
                r["source"] = source_id

    _flow_select_anime_and_play(results)


def _flow_select_anime_and_play(results: list[dict], table_title: str | None = None):
    if not results:
        print_search_results(results, title=table_title)
        return

    while True:
        print_search_results(results, title=table_title)
        console.print()
        choice = IntPrompt.ask(
            "Pilih nomor anime",
            default=1,
            choices=[str(i) for i in range(1, len(results) + 1)],
        )

        selected = results[choice - 1]
        src = selected.get("source", "otakudesu")
        anime_title = re.sub(r'\s*Subtitle\s*Indonesia', '', selected['title'], flags=re.IGNORECASE).strip()

        console.print(f"\n[bold green][/bold green] [bold cyan]{anime_title}[/bold cyan]")
        console.print(f"   [dim]Source: {src.upper()} | Status: {selected.get('status', '-')}[/dim]")

        with console.status("[bold green] Mengambil episode...[/bold green]"):
            episodes = get_episode_list(src, selected["url"])

        if not episodes:
            print_episode_list(episodes, anime_title)
            if len(results) > 1 and Confirm.ask("Pilih anime lain?", default=True):
                continue
            return

        nav = _episode_session_loop(episodes, anime_title, src, allow_change_anime=len(results) > 1)
        if nav != "change_anime":
            return


def _prompt_post_episode_nav(
    episodes: list[dict],
    current_ep_num: int | None,
    allow_change_anime: bool = True,
) -> tuple[str, dict | None]:
    """
    Menu navigasi setelah selesai memutar/download/batal agar bisa langsung ganti episode
    tanpa mengulang dari awal.
    Returns: (action, target_ep_or_None)
    """
    ep_index = None
    if current_ep_num is not None:
        for idx, ep in enumerate(episodes):
            if ep["episode_num"] == current_ep_num:
                ep_index = idx
                break

    next_ep = episodes[ep_index + 1] if ep_index is not None and ep_index + 1 < len(episodes) else None
    prev_ep = episodes[ep_index - 1] if ep_index is not None and ep_index > 0 else None

    console.print("\n[bold cyan]Navigasi Episode[/bold cyan]")
    choices = []
    if next_ep:
        console.print(f"  [green]n[/green] Next episode (Ep {next_ep['episode_num']})")
        choices.append("n")
    if prev_ep:
        console.print(f"  [yellow]p[/yellow] Prev episode (Ep {prev_ep['episode_num']})")
        choices.append("p")
    console.print("  [cyan]e[/cyan] Pilih episode lain")
    choices.append("e")
    if allow_change_anime:
        console.print("  [magenta]a[/magenta] Ganti anime")
        choices.append("a")
    console.print("  [dim]q[/dim] Keluar")
    choices.append("q")

    default_choice = "n" if next_ep else "e"
    nav = Prompt.ask("Lanjut", choices=choices, default=default_choice).lower()

    if nav == "n" and next_ep:
        return ("episode", next_ep)
    if nav == "p" and prev_ep:
        return ("episode", prev_ep)
    return (nav, None)


def _episode_session_loop(
    episodes: list[dict],
    anime_title: str,
    src: str,
    allow_change_anime: bool = True,
    initial_ep: dict | None = None,
    quick_mode: bool = False,
) -> str:
    video_cache: dict[str, list[dict]] = {}
    ep_numbers = [ep["episode_num"] for ep in episodes]
    direct_ep = initial_ep
    show_list = initial_ep is None

    def _fetch_videos(ep_item: dict) -> list[dict]:
        ep_url = ep_item["url"]
        if ep_url in video_cache:
            return video_cache[ep_url]
        with console.status(f"[bold green] Mengambil link: Ep {ep_item['episode_num']}...[/bold green]"):
            vids = get_video_urls(src, ep_url)
        if vids:
            video_cache[ep_url] = vids
        return vids

    while True:
        last_ep_num = None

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
            console.print()

            mode = Prompt.ask("Pilih", choices=["1", "m", "M"], default="1").lower()
            start_ep = episodes[-1]["episode_num"]

            if mode == "1":
                console.print(f"\n[dim]Tersedia: Ep {ep_numbers[0]} – {ep_numbers[-1]}[/dim]")
                ep_choice = IntPrompt.ask("Nomor episode", default=start_ep)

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

            if quick_mode and mode == "1":
                vid_choice = _pick_best_video(first_videos) + 1
                action = "play"
            else:
                print_video_options(first_videos)
                console.print()
                default_video_idx = _pick_best_video(first_videos)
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
                vid = first["videos"][vid_choice - 1]
                stream_url = resolve_stream_url(src, vid["url"])

                ep_title = first["title"]
                play_title = f"{anime_title} - {ep_title}"
                discord_rpc.set_watching(anime_title, first["ep"]["episode_num"], src)
                needs_ytdlp = vid.get("source") != "direct_stream"

                ok = play_video(stream_url, quality=vid["quality"], title=play_title, use_ytdlp=needs_ytdlp, audio_url=vid.get("audio_url", ""))
                if not ok:
                    for alt in first["videos"]:
                        if alt is vid:
                            continue
                        alt_url = resolve_stream_url(src, alt["url"])
                        alt_needs_ytdlp = alt.get("source") != "direct_stream"
                        if play_video(alt_url, quality=alt["quality"], title=play_title, use_ytdlp=alt_needs_ytdlp):
                            break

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
                    needs_ytdlp = vid.get("source") != "direct_stream"
                    video_list.append((stream_url, vid["quality"], ep_data["title"], needs_ytdlp))

                play_multiple(video_list, title_prefix=anime_title)

            elif action == "download":
                ep_data = selected_videos[0]
                vid = ep_data["videos"][vid_choice - 1]

                safe_filename = re.sub(r'[^\w\s\-_.()]', '', title_full).replace(' ', '_')
                output_path = f"./{safe_filename}.mp4"
                download_video(vid["url"], output_path=output_path, title=title_full, quality=vid["quality"])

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
        )
        if nav == "episode" and target_ep:
            direct_ep = target_ep
            continue
        if nav == "e":
            quick_mode = False
            continue
        if nav == "a" and allow_change_anime:
            return "change_anime"
        return "quit"


def _auto_play_remaining(remaining_videos: list, preferred_vid: dict, vid_idx: int, anime_title: str, src: str):
    video_list = []
    for ep_data in remaining_videos:
        vid = _select_video_for_episode(ep_data["videos"], preferred_vid, vid_idx)
        if not vid:
            continue
        stream_url = resolve_stream_url(src, vid["url"])
        needs_ytdlp = vid.get("source") != "direct_stream"
        video_list.append((stream_url, vid["quality"], ep_data["title"], needs_ytdlp))
    
    if video_list:
        play_multiple(video_list, title_prefix=anime_title)


def flow_quick_play(anime_query: str, episode_num: int | None = None, source_filter: str = "all"):
    with console.status(f"[bold green] Mencari: {anime_query}...[/bold green]"):
        if source_filter == "all":
            results = search_all(anime_query)
        else:
            from .scrapers import SOURCES
            if source_filter in SOURCES:
                module = SOURCES[source_filter]["module"]
                results = module.search_anime(anime_query)
                for r in results:
                    r["source"] = source_filter
            else:
                results = search_all(anime_query)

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
        allow_change_anime=False,
        initial_ep=ep,
        quick_mode=True,
    )


def flow_download_only(anime_query: str, episode_num: int, quality: str = "720p"):
    with console.status(f"[bold green] Mencari: {anime_query}...[/bold green]"):
        results = search_all(anime_query)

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

    vid = None
    q_lower = quality.lower()
    for v in videos:
        if q_lower in v.get("quality", "").lower() and v.get("source") == "download_mirror":
            vid = v
            break
    if not vid:
        for v in videos:
            if v.get("source") == "download_mirror":
                vid = v
                break
    if not vid:
        vid = videos[0]

    title_full = f"{anime_title} - {ep_title}"
    safe_filename = re.sub(r'[^\w\s\-_.()]', '', title_full).replace(' ', '_')
    output_path = f"./{safe_filename}.mp4"
    download_video(vid["url"], output_path=output_path, title=title_full, quality=vid["quality"])


def main():
    flow_search_and_play()
