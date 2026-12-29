"""
Scraper module untuk Otakudesu
Menangani: search anime, daftar episode, dan ekstrak URL video streaming

Struktur HTML Otakudesu (terbaru):
- Search results: ul.chivsrc > li
  - img (thumbnail)  
  - h2 > a (judul + URL anime) — Hanya /anime/, skip /episode/
  - div.set (Genres, Status, Rating)

- Anime detail page:
  - div.episodelist > ul > li > a (daftar episode)

- Episode page:
  - div#pembed (class: player-embed) > iframe (video embed/stream)
  - div.download > ul > li 
    - <strong> = kualitas (Mp4 360p, Mp4 480p, dll.)
    - <a> = mirror link (ODFiles, Mega, dll.)
    - <i> = file size
"""

from __future__ import annotations

import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://otakudesu.host"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
}

VALID_MIRROR_DOMAINS = [
    "desustream.com", "kwik.cx", "kwik.si",
    "mega.nz", "megadrive", "mediafire.com", "gofile.io",
    "acefile.co", "odfiles", "pdrain", "kfiles",
    "zippyshare", "drive.google.com", "cloud",
]

NOISE_PATTERNS = [
    "facebook.com", "twitter.com", "otakudesu.host/genre",
    "otakudesu.host/episode", "sharer.php", "/wp-content/",
]


def _is_valid_video_url(url: str) -> bool:
    url_lower = url.lower()
    
    for pattern in NOISE_PATTERNS:
        if pattern in url_lower:
            return False
    
    for domain in VALID_MIRROR_DOMAINS:
        if domain in url_lower:
            return True
    
    if any(p in url_lower for p in ["stream", "dstream", "player", "embed"]):
        return True
    
    return False


def search_anime(query: str, limit: int = 12) -> list[dict]:
    """
    Cari anime berdasarkan query.
    Returns list of dict: {title, url, genres, status, rating, image}
    
    Hanya mengembalikan hasil anime (URL /anime/), bukan episode (/episode/).
    """
    try:
        resp = requests.get(
            f"{BASE_URL}/",
            params={"s": query, "s_type": "all"},
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {BASE_URL}/: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []

    for item in soup.select("ul.chivsrc > li"):
        if len(results) >= limit:
            break
            
        try:
            h2_tag = item.select_one("h2 a")
            if not h2_tag:
                continue

            href = h2_tag.get("href", "")
            title = h2_tag.get_text(strip=True)

            if "/episode/" in href.lower():
                continue

            set_divs = item.select("div.set")
            genres = ""
            status = ""
            rating = ""
            
            for div in set_divs:
                text = div.get_text(strip=True)
                bold_tag = div.select_one("b")
                label = bold_tag.get_text(strip=True) if bold_tag else ""
                
                if "Genre" in label:
                    genre_links = [a.get_text(strip=True) for a in div.select("a")]
                    genres = ", ".join(genre_links)
                elif "Status" in label:
                    status = text.replace(label, "").replace(":", "").strip()
                elif "Rating" in label:
                    rating = text.replace(label, "").replace(":", "").strip()

            img_tag = item.select_one("img")
            image = img_tag.get("src", "") if img_tag else ""

            results.append({
                "title": title,
                "url": href,
                "genres": genres,
                "status": status,
                "rating": rating,
                "image": image,
            })
        except Exception as e:
            continue

    return results


def get_ongoing_anime(limit: int = 20, page: int = 1) -> list[dict]:
    """
    Ambil daftar anime ongoing / rilisan terbaru dari Otakudesu.
    Returns list of dict: {title, url, genres, status, rating, image, source}
    """
    url = f"{BASE_URL}/ongoing-anime/" if page <= 1 else f"{BASE_URL}/ongoing-anime/page/{page}/"

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {url}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []

    for item in soup.select("div.venz ul li"):
        if len(results) >= limit:
            break

        try:
            title_tag = item.select_one("h2.jdlflm")
            link_tag = item.select_one("div.thumb a")
            if not title_tag or not link_tag:
                continue

            title = title_tag.get_text(strip=True)
            href = link_tag.get("href", "")
            if not title or not href:
                continue

            ep_tag = item.select_one("div.epz")
            day_tag = item.select_one("div.epztipe")
            ep_text = ep_tag.get_text(strip=True) if ep_tag else ""
            day_text = day_tag.get_text(strip=True) if day_tag else ""
            status_parts = [p for p in (ep_text, day_text) if p]
            status = " · ".join(status_parts) if status_parts else "Ongoing"

            img_tag = item.select_one("div.thumbz img")
            image = img_tag.get("src", "") if img_tag else ""

            results.append({
                "title": title,
                "url": href,
                "genres": "",
                "status": status,
                "rating": "",
                "image": image,
                "source": "otakudesu",
            })
        except Exception:
            continue

    return results


def get_genre_list() -> list[dict]:
    """
    Ambil daftar semua genre anime yang tersedia di Otakudesu.
    Returns list of dict: {name, slug, url}
    """
    url = f"{BASE_URL}/genre-list/"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {url}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    genres = []
    seen = set()

    for a_tag in soup.select("ul.genres li a"):
        name = a_tag.get_text(strip=True)
        href = a_tag.get("href", "").strip()
        if not name or not href:
            continue
        full_url = href if href.startswith("http") else f"{BASE_URL}{href if href.startswith('/') else '/' + href}"
        slug = full_url.rstrip("/").split("/")[-1]
        if slug in seen:
            continue
        seen.add(slug)
        genres.append({
            "name": name,
            "slug": slug,
            "url": full_url,
        })

    return genres


def get_anime_by_genre(genre_slug_or_url: str, limit: int = 20, page: int = 1) -> list[dict]:
    """
    Ambil daftar anime berdasarkan genre dari Otakudesu.
    Returns list of dict: {title, url, genres, status, rating, image, source}
    """
    if genre_slug_or_url.startswith("http"):
        base_genre_url = genre_slug_or_url.rstrip("/")
    else:
        slug = genre_slug_or_url.strip().lower().replace(" ", "-")
        base_genre_url = f"{BASE_URL}/genres/{slug}"

    url = f"{base_genre_url}/" if page <= 1 else f"{base_genre_url}/page/{page}/"

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {url}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []

    for card in soup.select("div.col-anime"):
        if len(results) >= limit:
            break

        try:
            title_a = card.select_one("div.col-anime-title a")
            if not title_a:
                continue

            title = title_a.get_text(strip=True)
            href = title_a.get("href", "")
            if not title or not href:
                continue

            eps_tag = card.select_one("div.col-anime-eps")
            rating_tag = card.select_one("div.col-anime-rating")
            eps_text = eps_tag.get_text(strip=True) if eps_tag else ""
            rating_text = rating_tag.get_text(strip=True) if rating_tag else ""

            status_parts = []
            if rating_text:
                status_parts.append(f"★ {rating_text}")
            if eps_text and eps_text.lower() != "unknown eps":
                status_parts.append(eps_text)
            status = " · ".join(status_parts) if status_parts else (eps_text or "-")

            genre_tags = [a.get_text(strip=True) for a in card.select("div.col-anime-genre a")]
            img_tag = card.select_one("div.col-anime-cover img")
            image = img_tag.get("src", "") if img_tag else ""

            results.append({
                "title": title,
                "url": href,
                "genres": ", ".join(genre_tags),
                "status": status,
                "rating": rating_text,
                "image": image,
                "source": "otakudesu",
            })
        except Exception:
            continue

    return results


def _parse_episode_list(soup: BeautifulSoup) -> list[dict]:
    episodes = []

    for li in soup.select("div.episodelist ul li"):
        a_tag = li.select_one("a")
        if not a_tag:
            continue

        href = a_tag.get("href", "")
        title = a_tag.get_text(strip=True)

        ep_match = re.search(r"Episode\s*(\d+)", title, re.IGNORECASE)
        ep_num = int(ep_match.group(1)) if ep_match else 0

        episodes.append({
            "episode_num": ep_num,
            "url": href,
            "title": title,
        })

    episodes.sort(key=lambda x: x["episode_num"])
    return episodes


def get_episode_list(anime_url: str) -> list[dict]:
    """
    Ambil daftar episode dari halaman detail anime.
    Returns list of dict: {episode_num, url, title}
    """
    try:
        resp = requests.get(anime_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {anime_url}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    return _parse_episode_list(soup)


AJAX_URL = f"{BASE_URL}/wp-admin/admin-ajax.php"


def _fetch_nonce_and_actions(soup):
    nonce_action = None
    mirror_action = None
    for script in soup.find_all("script"):
        txt = script.string or ""
        if "nonce" in txt and "ajax" in txt:
            actions = re.findall(r'action:"([a-f0-9]+)"', txt)
            if len(actions) >= 2:
                mirror_action = actions[0]
                nonce_action = actions[1]
            elif len(actions) == 1:
                nonce_action = actions[0]
            break
    return nonce_action, mirror_action


def _get_nonce(session, nonce_action):
    if not nonce_action:
        return None
    try:
        resp = session.post(AJAX_URL, data={"action": nonce_action}, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            return data.get("data", "")
    except Exception:
        pass
    return None


def _resolve_mirror_ajax(session, mirror_action, nonce, mirror_data):
    if not mirror_action or not nonce:
        return None
    try:
        post_data = {**mirror_data, "nonce": nonce, "action": mirror_action}
        resp = session.post(AJAX_URL, data=post_data, timeout=15)
        if resp.status_code == 200:
            result = resp.json()
            html_b64 = result.get("data", "")
            if html_b64:
                import base64
                decoded = base64.b64decode(html_b64).decode()
                s = BeautifulSoup(decoded, "html.parser")
                iframe = s.select_one("iframe")
                if iframe:
                    return iframe.get("src", "")
    except Exception:
        pass
    return None


def _resolve_desustream(embed_url):
    if not embed_url:
        return None
    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        session.headers["Referer"] = BASE_URL + "/"
        resp = session.get(embed_url, timeout=15)
        if resp.status_code != 200:
            return embed_url
        soup = BeautifulSoup(resp.text, "html.parser")
        source = soup.select_one("video source[src]")
        if source:
            src = source.get("src", "")
            if src.startswith("http"):
                return src
        for tag in soup.find_all("video"):
            src = tag.get("src", "")
            if src.startswith("http"):
                return src
        for script in soup.find_all("script"):
            txt = script.string or ""
            urls = re.findall(r'https?://[^\s"\'<>]+\.(?:mp4|m3u8)(?:\?[^\s"\'<>]*)?', txt)
            if urls:
                return urls[0]
        return embed_url
    except Exception:
        return embed_url


def _resolve_single_mirror(mirror_action, nonce, mirror_data, cookies=None):
    worker_session = requests.Session()
    worker_session.headers.update(HEADERS)
    if cookies:
        worker_session.cookies.update(cookies)

    embed_url = _resolve_mirror_ajax(worker_session, mirror_action, nonce, mirror_data)
    if not embed_url:
        return None

    direct_url = None
    if "desustream" in embed_url.lower():
        direct_url = _resolve_desustream(embed_url)

    return direct_url or embed_url


def get_video_urls(episode_url: str) -> list[dict]:
    """
    Ambil URL video streaming dari halaman episode.
    Flow: load page → extract mirror data → fetch nonce → resolve mirrors via AJAX (parallel)
    → resolve desustream embed → direct video URL.

    Returns list of dict: {quality, url, source, mirror_name}
    """
    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        resp = session.get(episode_url, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {episode_url}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    videos = []
    seen_urls = set()

    nonce_action, mirror_action = _fetch_nonce_and_actions(soup)
    nonce = _get_nonce(session, nonce_action)

    mirror_div = soup.select_one("div.mirrorstream")
    if mirror_div and nonce and mirror_action:
        quality_map = {
            "m360p": "360p",
            "m480p": "480p",
            "m720p": "720p",
            "m1080p": "1080p",
        }
        tasks = []
        for ul in mirror_div.find_all("ul"):
            ul_classes = " ".join(ul.get("class", []))
            quality_label = "Unknown"
            for cls, qlabel in quality_map.items():
                if cls in ul_classes:
                    quality_label = qlabel
                    break

            for a_tag in ul.find_all("a", attrs={"data-content": True}):
                mirror_name = a_tag.get_text(strip=True)
                try:
                    dc = a_tag["data-content"]
                    mirror_data = json.loads(base64.b64decode(dc))
                except Exception:
                    continue
                tasks.append((len(tasks), quality_label, mirror_name, mirror_data))

        if tasks:
            cookies = session.cookies.get_dict()
            resolved = {}
            max_workers = min(6, len(tasks))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_map = {
                    executor.submit(
                        _resolve_single_mirror, mirror_action, nonce, mirror_data, cookies
                    ): idx
                    for idx, _, _, mirror_data in tasks
                }
                for future in as_completed(future_map):
                    idx = future_map[future]
                    try:
                        resolved[idx] = future.result()
                    except Exception:
                        resolved[idx] = None

            for idx, quality_label, mirror_name, _ in tasks:
                final_url = resolved.get(idx)
                if not final_url or final_url in seen_urls:
                    continue
                seen_urls.add(final_url)

                is_direct = final_url and (
                    "googlevideo" in final_url
                    or final_url.endswith(".mp4")
                    or ".mp4?" in final_url
                    or ".m3u8" in final_url
                )
                vid_source = "direct_stream" if is_direct else "embed_stream"

                videos.append({
                    "quality": quality_label,
                    "url": final_url,
                    "source": vid_source,
                    "mirror_name": mirror_name,
                })

    if not videos:
        pembed = soup.select_one("div#pembed") or soup.select_one("div.player-embed")
        if pembed:
            iframe = pembed.select_one("iframe")
            if iframe:
                src = iframe.get("src", "")
                if src and src not in seen_urls:
                    direct = _resolve_desustream(src) if "desustream" in src.lower() else src
                    videos.append({
                        "quality": "STREAM",
                        "url": direct or src,
                        "source": "embed_stream",
                        "mirror_name": "DesuStream Player",
                    })

    return videos


def resolve_stream_url(embed_url: str) -> str | None:
    if not embed_url:
        return None
    if "googlevideo" in embed_url or ".mp4" in embed_url or ".m3u8" in embed_url:
        return embed_url
    if "desustream" in embed_url.lower():
        return _resolve_desustream(embed_url) or embed_url
    return embed_url


def _parse_anime_info(soup: BeautifulSoup) -> dict:
    info = {}

    for sel in [".jdlrx h1", "h1", ".jdlz", ".title"]:
        tag = soup.select_one(sel)
        if tag:
            info["title"] = tag.get_text(strip=True)
            break

    info_lines = []
    infozingle = soup.select_one(".infozingle")
    if infozingle:
        for p in infozingle.find_all("p"):
            txt = p.get_text(" ", strip=True)
            if txt:
                info_lines.append(txt)
    else:
        for sel in [".infoz", ".info"]:
            info_div = soup.select_one(sel)
            if info_div:
                info_lines = [line.strip() for line in info_div.get_text(separator="\n", strip=True).split("\n") if line.strip()]
                break

    for line in info_lines:
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key_lower = key.strip().lower()
        value = re.sub(r"\s*,\s*", ", ", value.strip())
        if not value:
            continue
        if key_lower == "judul":
            info["title"] = value
        elif "japanese" in key_lower:
            info["japanese"] = value
        elif "skor" in key_lower or "rating" in key_lower:
            info["score"] = value
            info["rating"] = value
        elif "produser" in key_lower or "producer" in key_lower:
            info["producer"] = value
        elif "tipe" in key_lower or key_lower == "type":
            info["type"] = value
        elif "status" in key_lower:
            info["status"] = value
        elif "episode" in key_lower:
            info["total_episodes"] = value
        elif "durasi" in key_lower or "duration" in key_lower:
            info["duration"] = value
        elif "rilis" in key_lower or "release" in key_lower:
            info["release_date"] = value
        elif "studio" in key_lower:
            info["studio"] = value
        elif "genre" in key_lower:
            info["genres"] = value

    for sel in [".sinopc", ".sinopsis", ".desc", ".summary"]:
        sinop = soup.select_one(sel)
        if sinop:
            txt = sinop.get_text(" ", strip=True)
            if txt:
                info["synopsis"] = txt
                break

    for sel in [".fotoanime img", "div.thumb img", ".image img"]:
        img = soup.select_one(sel)
        if img:
            info["image"] = img.get("src", "")
            break

    return info


def get_anime_detail(anime_url: str) -> tuple[dict, list[dict]]:
    """
    Ambil info lengkap DAN daftar episode dalam 1 request HTTP.
    Returns: (info_dict, episodes_list)
    """
    try:
        resp = requests.get(anime_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {anime_url}: {e}")
        return {}, []

    soup = BeautifulSoup(resp.text, "html.parser")
    return _parse_anime_info(soup), _parse_episode_list(soup)


def get_anime_info(anime_url: str) -> dict:
    """
    Ambil info lengkap dari halaman detail anime.
    Returns: {title, japanese, score, producer, type, status, total_episodes, duration, release_date, studio, genres, synopsis, image}
    """
    info, _ = get_anime_detail(anime_url)
    return info
