"""
Sources abstraction layer — unified API untuk semua source anime.
CLI cukup panggil satu fungsi, semua source akan dipanggil otomatis.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from .scrapers import SOURCES, list_sources


def search_all(query: str, limit: int = 20) -> list[dict]:
    """
    Cari anime di SEMUA source yang tersedia.
    Returns list of dict: {title, url, status, rating, genres, image, source}
    
    Source ditandai di field 'source' (otakudesu / samehadaku / muse_indonesia).
    Hasil diurutkan: source mana yang duluan return.
    """
    all_results = []
    
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as executor:
        futures = {}
        for source_id, source_info in SOURCES.items():
            future = executor.submit(_search_source, source_id, source_info, query, limit)
            futures[future] = source_id
        
        for future in as_completed(futures):
            try:
                results = future.result()
                all_results.extend(results)
            except Exception as e:
                source_id = futures[future]
    
    return all_results


def _search_source(source_id: str, source_info: dict, query: str, limit: int) -> list[dict]:
    try:
        module = source_info["module"]
        results = module.search_anime(query, limit)
        
        for r in results:
            if "source" not in r or not r["source"]:
                r["source"] = source_id
        
        return results
    except Exception:
        return []


def search_by_source(query: str, source_id: str = "otakudesu", limit: int = 20) -> list[dict]:
    """
    Cari anime di satu source tertentu, atau semua source jika source_id == "all".
    Returns list of dict: {title, url, status, rating, genres, image, source}
    """
    if source_id == "all" or source_id not in SOURCES:
        return search_all(query, limit=limit)
    try:
        results = SOURCES[source_id]["module"].search_anime(query, limit=limit)
        for r in results:
            if "source" not in r or not r["source"]:
                r["source"] = source_id
        return results
    except Exception:
        return []


def get_ongoing_all(source_id: str = "otakudesu", limit: int = 20) -> list[dict]:
    """
    Ambil daftar anime ongoing dari source yang mendukung get_ongoing_anime().
    """
    targets = (
        [(source_id, SOURCES[source_id])]
        if source_id != "all" and source_id in SOURCES
        else list(SOURCES.items())
    )
    all_results = []

    with ThreadPoolExecutor(max_workers=max(1, len(targets))) as executor:
        futures = {}
        for sid, sinfo in targets:
            module = sinfo["module"]
            if hasattr(module, "get_ongoing_anime"):
                futures[executor.submit(module.get_ongoing_anime, limit)] = sid

        for future in as_completed(futures):
            sid = futures[future]
            try:
                results = future.result()
                for r in results:
                    if "source" not in r or not r["source"]:
                        r["source"] = sid
                all_results.extend(results)
            except Exception:
                pass

    return all_results


def get_genre_list(source_id: str = "otakudesu") -> list[dict]:
    """
    Ambil daftar genre dari source yang mendukung get_genre_list().
    Default: otakudesu.
    """
    module = _get_module(source_id) if source_id != "all" else _get_module("otakudesu")
    if not module or not hasattr(module, "get_genre_list"):
        module = _get_module("otakudesu")
    if module and hasattr(module, "get_genre_list"):
        try:
            return module.get_genre_list()
        except Exception:
            return []
    return []


def get_anime_by_genre(
    genre_slug_or_url: str,
    source_id: str = "otakudesu",
    limit: int = 20,
    page: int = 1,
) -> list[dict]:
    """
    Ambil daftar anime berdasarkan genre dari source (default: otakudesu).
    """
    module = _get_module(source_id) if source_id != "all" else _get_module("otakudesu")
    if not module or not hasattr(module, "get_anime_by_genre"):
        module = _get_module("otakudesu")
    if module and hasattr(module, "get_anime_by_genre"):
        try:
            results = module.get_anime_by_genre(genre_slug_or_url, limit=limit, page=page)
            for r in results:
                if "source" not in r or not r["source"]:
                    r["source"] = "otakudesu"
            return results
        except Exception:
            return []
    return []


def get_anime_detail(source_id: str, anime_url: str) -> tuple[dict, list[dict]]:
    """
    Ambil info detail anime + daftar episode (1 request jika scraper mendukung).
    """
    module = _get_module(source_id)
    if not module:
        return {}, []

    try:
        if hasattr(module, "get_anime_detail"):
            info, episodes = module.get_anime_detail(anime_url)
            episodes = [ep for ep in episodes if ep["episode_num"] > 0]
            return info, sorted(episodes, key=lambda x: x["episode_num"])
        episodes = get_episode_list(source_id, anime_url)
        return {}, episodes
    except Exception as e:
        print(f"[ERROR] Gagal ambil detail anime dari {source_id}: {e}")
        return {}, []


def get_episode_list(source_id: str, anime_url: str) -> list[dict]:
    module = _get_module(source_id)
    if not module:
        return []
    
    try:
        episodes = module.get_episode_list(anime_url)
        episodes = [ep for ep in episodes if ep["episode_num"] > 0]
        return sorted(episodes, key=lambda x: x["episode_num"])
    except Exception as e:
        print(f"[ERROR] Gagal ambil episode dari {source_id}: {e}")
        return []


def get_video_urls(source_id: str, episode_url: str) -> list[dict]:
    module = _get_module(source_id)
    if not module:
        return []
    
    try:
        return module.get_video_urls(episode_url)
    except Exception as e:
        print(f"[ERROR] Gagal ambil video URL dari {source_id}: {e}")
        return []


def resolve_stream_url(source_id: str, embed_url: str) -> str | None:
    module = _get_module(source_id)
    if not module:
        return embed_url
    
    try:
        if hasattr(module, "resolve_stream_url"):
            return module.resolve_stream_url(embed_url)
        return embed_url
    except Exception:
        return embed_url


def _get_module(source_id: str):
    source = SOURCES.get(source_id)
    if source:
        return source["module"]
    
    for sid, sinfo in SOURCES.items():
        if source_id in sid or sid in source_id:
            return sinfo["module"]
    
    return None


search_anime = search_all
