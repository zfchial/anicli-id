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
import html as html_lib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse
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

UNPLAYABLE_HOST_DOMAINS = (
    "mega.nz",
    "megadrive",
    "mediafire.com",
    "acefile.co",
    "gofile.io",
    "zippyshare",
    "kfiles",
)

EMBED_RESOLVE_DOMAINS = (
    "desustream",
    "desudrive",
    "pixeldrain",
    "pdrain",
    "odvidhide",
    "vidhide",
    "filedon",
    "blogger.com",
    "mp4upload",
    "yourupload",
    "ondesu",
    "odstream",
)

IFRAME_NOISE_PATTERNS = (
    "facebook.com",
    "twitter.com",
    "google-analytics",
    "googletagmanager",
    "doubleclick",
    "disqus.com",
    "histats.com",
)


def _normalize_url(url: str, base_url: str = BASE_URL) -> str:
    if not url:
        return ""
    cleaned = url.strip()
    if not cleaned or cleaned.lower() in ("about:blank", "#") or cleaned.lower().startswith("javascript:"):
        return ""
    if cleaned.startswith("//"):
        return "https:" + cleaned
    if cleaned.startswith("/"):
        return urljoin(base_url.rstrip("/") + "/", cleaned)
    return cleaned


def _origin_referer(url: str, fallback: str = BASE_URL + "/") -> str:
    try:
        parsed = urlparse(url)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}/"
    except Exception:
        pass
    return fallback


def _is_direct_stream_url(url: str) -> bool:
    if not url:
        return False
    u = url.lower()
    return (
        "googlevideo" in u
        or "videoplayback" in u
        or u.endswith(".mp4")
        or ".mp4?" in u
        or ".m3u8" in u
        or "/api/file/" in u
    )


def _is_unplayable_host(url: str) -> bool:
    u = (url or "").lower()
    return any(domain in u for domain in UNPLAYABLE_HOST_DOMAINS)


def _resolve_pixeldrain_url(url: str) -> tuple[str, str] | None:
    match = re.search(r"https?://(?:www\.)?pixeldrain\.(?:com|net|dev)/u/([A-Za-z0-9_-]+)", url, re.IGNORECASE)
    if match:
        file_id = match.group(1)
        return f"https://pixeldrain.com/api/file/{file_id}", "https://pixeldrain.com/"
    return None


def _extract_direct_url_from_html(html: str, base_url: str) -> str | None:
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    source = soup.select_one("video source[src]")
    if source:
        src = _normalize_url(source.get("src", ""), base_url)
        if src.startswith("http"):
            return src
    for tag in soup.find_all("video"):
        src = _normalize_url(tag.get("src", ""), base_url)
        if src.startswith("http"):
            return src

    unescaped = (
        html_lib.unescape(html)
        .replace("\\/", "/")
        .replace("\\u0026", "&")
        .replace("\\u003d", "=")
    )
    patterns = [
        r'https?://[^\s"\'<>\\,\]]*googlevideo\.com/videoplayback[^\s"\'<>\\,\]]*',
        r'https?://[^\s"\'<>\\,\]]+?\.(?:mp4|m3u8)(?:\?[^\s"\'<>\\,\]]*)?',
        r'(?:file|src|source)\s*[:=]\s*["\'](https?://[^"\']+(?:\.(?:mp4|m3u8)|videoplayback|/api/file/)[^"\']*)["\']',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, unescaped, re.IGNORECASE)
        for match in matches:
            candidate = _normalize_url(match, base_url)
            if candidate.startswith("http"):
                return candidate
    return None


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


def _get_nonce(session, nonce_action, episode_url: str = ""):
    if not nonce_action:
        return None
    try:
        headers = {
            "Referer": episode_url or (BASE_URL + "/"),
            "X-Requested-With": "XMLHttpRequest",
        }
        resp = session.post(AJAX_URL, data={"action": nonce_action}, headers=headers, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            return data.get("data", "")
    except Exception:
        pass
    return None


def _resolve_mirror_ajax(session, mirror_action, nonce, mirror_data, episode_url: str = ""):
    if not mirror_action or not nonce:
        return None
    try:
        headers = {
            "Referer": episode_url or (BASE_URL + "/"),
            "X-Requested-With": "XMLHttpRequest",
        }
        post_data = {**mirror_data, "nonce": nonce, "action": mirror_action}
        resp = session.post(AJAX_URL, data=post_data, headers=headers, timeout=15)
        if resp.status_code == 200:
            result = resp.json()
            html_b64 = result.get("data", "")
            if html_b64:
                decoded = base64.b64decode(html_b64).decode(errors="ignore")
                s = BeautifulSoup(decoded, "html.parser")
                iframe = s.select_one("iframe")
                if iframe:
                    return _normalize_url(iframe.get("src", ""), BASE_URL) or None
    except Exception:
        pass
    return None


def _resolve_embed(embed_url: str, referer: str = "", _depth: int = 0) -> tuple[str, str]:
    normalized = _normalize_url(embed_url, BASE_URL)
    default_referer = referer or (BASE_URL + "/")
    if not normalized:
        return "", default_referer

    pdrain = _resolve_pixeldrain_url(normalized)
    if pdrain:
        return pdrain

    if _is_direct_stream_url(normalized):
        return normalized, default_referer

    if _depth >= 2 or _is_unplayable_host(normalized):
        return normalized, default_referer

    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        session.headers["Referer"] = default_referer
        resp = session.get(normalized, timeout=15, allow_redirects=True)
        if resp.status_code != 200:
            return normalized, default_referer

        final_page_url = _normalize_url(getattr(resp, "url", "") or normalized, BASE_URL) or normalized
        embed_referer = _origin_referer(final_page_url, default_referer)

        pdrain_redirect = _resolve_pixeldrain_url(final_page_url)
        if pdrain_redirect:
            return pdrain_redirect

        if _is_direct_stream_url(final_page_url):
            return final_page_url, embed_referer

        direct = _extract_direct_url_from_html(resp.text, final_page_url)
        if direct:
            return direct, embed_referer

        soup = BeautifulSoup(resp.text, "html.parser")
        for iframe in soup.find_all("iframe"):
            nested_src = _normalize_url(iframe.get("src", ""), final_page_url)
            if not nested_src or nested_src == normalized or nested_src == final_page_url:
                continue
            if any(noise in nested_src.lower() for noise in IFRAME_NOISE_PATTERNS):
                continue
            return _resolve_embed(nested_src, referer=embed_referer, _depth=_depth + 1)

        return normalized, default_referer
    except Exception:
        return normalized, default_referer


def _resolve_desustream(embed_url):
    if not embed_url:
        return None
    resolved, _ = _resolve_embed(embed_url, referer=BASE_URL + "/")
    return resolved or _normalize_url(embed_url, BASE_URL) or None


def _resolve_single_mirror(mirror_action, nonce, mirror_data, cookies=None, episode_url: str = ""):
    worker_session = requests.Session()
    worker_session.headers.update(HEADERS)
    if cookies:
        worker_session.cookies.update(cookies)

    embed_url = _resolve_mirror_ajax(worker_session, mirror_action, nonce, mirror_data, episode_url=episode_url)
    if not embed_url:
        return None

    embed_lower = embed_url.lower()
    if any(dom in embed_lower for dom in EMBED_RESOLVE_DOMAINS):
        final_url, stream_referer = _resolve_embed(embed_url, referer=episode_url or (BASE_URL + "/"))
        return final_url or embed_url, embed_url, stream_referer

    return embed_url, embed_url, episode_url or (BASE_URL + "/")


def get_video_urls(episode_url: str) -> list[dict]:
    """
    Ambil URL video streaming dari halaman episode.
    Flow: load page → extract mirror data → fetch nonce → resolve mirrors via AJAX (parallel)
    → resolve desustream/embed → direct video URL + referer.

    Returns list of dict: {quality, url, embed_url, referer, source, mirror_name}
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
    nonce = _get_nonce(session, nonce_action, episode_url=episode_url)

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
                        _resolve_single_mirror, mirror_action, nonce, mirror_data, cookies, episode_url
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
                item = resolved.get(idx)
                if not item:
                    continue
                final_url, embed_url, stream_referer = item
                if not final_url or final_url in seen_urls:
                    continue
                seen_urls.add(final_url)

                if _is_direct_stream_url(final_url):
                    vid_source = "direct_stream"
                elif _is_unplayable_host(final_url):
                    vid_source = "download_link"
                else:
                    vid_source = "embed_stream"

                videos.append({
                    "quality": quality_label,
                    "url": final_url,
                    "embed_url": embed_url,
                    "referer": stream_referer,
                    "source": vid_source,
                    "mirror_name": mirror_name,
                })

    if not videos:
        pembed = soup.select_one("div#pembed") or soup.select_one("div.player-embed")
        if pembed:
            iframe = pembed.select_one("iframe")
            if iframe:
                src = _normalize_url(iframe.get("src", ""), BASE_URL)
                if src and src not in seen_urls:
                    final_url, stream_referer = _resolve_embed(src, referer=episode_url)
                    final_url = final_url or src
                    vid_source = "direct_stream" if _is_direct_stream_url(final_url) else "embed_stream"
                    videos.append({
                        "quality": "STREAM",
                        "url": final_url,
                        "embed_url": src,
                        "referer": stream_referer,
                        "source": vid_source,
                        "mirror_name": "DesuStream Player",
                    })

    return videos


def resolve_stream_url(embed_url: str) -> str | None:
    normalized = _normalize_url(embed_url, BASE_URL)
    if not normalized:
        return None
    if _is_direct_stream_url(normalized):
        return normalized
    if any(dom in normalized.lower() for dom in EMBED_RESOLVE_DOMAINS):
        resolved, _ = _resolve_embed(normalized, referer=BASE_URL + "/")
        return resolved or normalized
    return normalized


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
