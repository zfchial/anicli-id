"""
Main entry point untuk anicli-id CLI v0.2.0
Multi-source + Auto-play next episode!
"""

import sys
import argparse

from . import __version__
from .cli import flow_search_and_play, flow_ongoing, flow_genre, flow_continue, flow_quick_play, flow_download_only, console
from .scrapers import list_sources
from .rpc import discord_rpc
from .updater import run_update
from .troubleshooter import handle_error, run_doctor


def main():
    sources_info = "\n".join(
        f"  {s['id']:12s} — {s['name']:12s} {s['description']}"
        for s in list_sources()
    )
    
    parser = argparse.ArgumentParser(
        prog="anicli-id",
        description=(
            " Nonton anime subtitle Indonesia langsung dari terminal\n"
            "Multi-source: Otakudesu + Samehadaku\n"
            "Auto-play: marathon mode!"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            f"\nSource Tersedia:\n"
            f"{sources_info}\n"
            f"\nContoh:\n"
            f"  %(prog)s                          # Mode interaktif (search / ongoing / riwayat)\n"
            f"  %(prog)s -o                       # Browse anime ongoing terbaru\n"
            f"  %(prog)s -g                       # Browse anime berdasarkan genre\n"
            f"  %(prog)s -g action                # Langsung buka genre Action\n"
            f"  %(prog)s -c                       # Lanjut nonton dari riwayat\n"
            f"  %(prog)s --update                 # Update anicli-id ke versi terbaru\n"
            f"  %(prog)s --doctor                 # Cek koneksi, mpv, yt-dlp & diagnosis error\n"
            f"  %(prog)s \"frieren\"                # Quick play\n"
            f"  %(prog)s \"frieren\" -e 10          # Play episode 10\n"
            f"  %(prog)s \"frieren\" -d -e 10       # Download episode 10\n"
        ),
    )
    
    parser.add_argument(
        "query",
        nargs="?",
        default=None,
        help="Judul anime (quick mode)",
    )
    
    parser.add_argument(
        "-e", "--episode",
        type=int,
        default=None,
        help="Nomor episode",
    )
    
    parser.add_argument(
        "-d", "--download",
        action="store_true",
        help="Download mode (perlu --episode)",
    )
    
    parser.add_argument(
        "-q", "--quality",
        type=str,
        default="720p",
        choices=["360p", "480p", "720p", "1080p", "best"],
        help="Kualitas video (default: 720p)",
    )
    
    parser.add_argument(
        "-s", "--source",
        type=str,
        default="otakudesu",
        choices=[s["id"] for s in list_sources()] + ["all"],
        help="Source anime (default: otakudesu)",
    )
    
    parser.add_argument(
        "-o", "--ongoing",
        action="store_true",
        help="Browse daftar anime ongoing / rilisan terbaru",
    )

    parser.add_argument(
        "-g", "--genre",
        nargs="?",
        const="",
        default=None,
        help="Browse anime berdasarkan genre (contoh: -g atau -g action)",
    )

    parser.add_argument(
        "-c", "--continue",
        dest="continue_watch",
        action="store_true",
        help="Lanjut nonton dari riwayat tontonan",
    )

    parser.add_argument(
        "--update",
        action="store_true",
        help="Update anicli-id ke versi terbaru dari GitHub",
    )

    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Cek kesehatan sistem (Python, mpv, yt-dlp, koneksi Otakudesu)",
    )

    parser.add_argument(
        "-m", "--marathon",
        action="store_true",
        help="Marathon mode: play from --episode to latest",
    )
    
    parser.add_argument(
        "-v", "--version",
        action="version",
        version=f"%(prog)s v{__version__} — Anime Sub Indo Multi-Source",
    )

    args = parser.parse_args()

    try:
        if args.doctor:
            ok = run_doctor()
            sys.exit(0 if ok else 1)
        elif args.update:
            ok = run_update()
            sys.exit(0 if ok else 1)
        elif args.continue_watch:
            discord_rpc.connect()
            flow_continue(standalone=True)
        elif args.ongoing:
            discord_rpc.connect()
            flow_ongoing(args.source)
        elif args.genre is not None:
            discord_rpc.connect()
            flow_genre(genre_query=args.genre or None, source_id=args.source, standalone=True)
        elif args.query:
            if args.download:
                if not args.episode:
                    console.print("[red] Download mode perlu nomor episode (-e / --episode)[/red]")
                    console.print("[dim]Contoh: anicli-id \"frieren\" -d -e 10[/dim]\n")
                    sys.exit(1)
                discord_rpc.connect()
                flow_download_only(args.query, args.episode, args.quality, args.source)
            else:
                discord_rpc.connect()
                flow_quick_play(args.query, args.episode, args.source, quality=args.quality, marathon=args.marathon)
        else:
            discord_rpc.connect()
            flow_search_and_play()
    except KeyboardInterrupt:
        console.print("\n[dim]Dihentikan oleh pengguna.[/dim]")
    except Exception as exc:
        handle_error(exc, context="cli")
        sys.exit(1)
    finally:
        discord_rpc.close()


if __name__ == "__main__":
    main()
