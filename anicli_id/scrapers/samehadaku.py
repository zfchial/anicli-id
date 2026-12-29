"""
Scraper module untuk Samehadaku (https://samehadaku.li/)
Menangani: search anime, daftar episode, dan ekstrak URL video streaming

Catatan: Samehadaku menggunakan Cloudflare + JS protection.
- Search & episode list bisa dari HTML langsung
- Video player di-load via JS — gunakan mpv+yt-dlp untuk streaming
"""

from __future__ import annotations

import html as html_lib
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse
import html as html_lib
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://samehadaku.li"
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

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": BASE_URL,
}


def _fetch(url: str, timeout: int = 15, params: dict | None = None) -> BeautifulSoup | None:
    try:
        resp = requests.get(url, headers=HEADERS, params=params, timeout=timeout)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {url}: {e}")
        return None


def search_anime(query: str, limit: int = 12) -> list[dict]:
    """
    Cari anime di Samehadaku.
    URL pattern: /anime/slug/
    Returns list of dict: {title, url, status, genres, rating, source}
    """
    soup = _fetch(f"{BASE_URL}/", params={"s": query})
    if not soup:
        return []

    results = []
    seen_urls = set()

    for article in soup.find_all("article"):
        a_tag = article.select_one('a[itemprop="url"]')
        if not a_tag:
            continue

        href = a_tag.get("href", "")
        title = a_tag.get("title", "") or a_tag.get_text(strip=True)

        if not title or not href:
            continue
        if "/anime/" not in href.lower():
            continue
        if href in seen_urls:
            continue

        seen_urls.add(href)

        status_el = article.select_one(".status")
        status = status_el.get_text(strip=True) if status_el else ""

        rating = ""

        results.append({
            "title": title,
            "url": href,
            "genres": "",
            "status": status,
            "rating": rating,
            "image": "",
            "source": "samehadaku",
        })

        if len(results) >= limit:
            break

    return results


def get_episode_list(anime_url: str) -> list[dict]:
    """
    Ambil daftar episode dari halaman detail anime Samehadaku.
    Episode links: /slug-episode-N-subtitle-indo
    Returns list of dict: {episode_num, url, title}
    """
    soup = _fetch(anime_url)
    if not soup:
        return []

    episodes = []
    seen_eps = set()

    for a_tag in soup.find_all("a", href=True):
        href = a_tag.get("href", "")
        title = a_tag.get_text(strip=True)

        if not href or not title:
            continue
        if "episode" not in href.lower() and "episode" not in title.lower():
            continue
        if href == "#" or "javascript" in href:
            continue

        ep_match = re.search(r'(?:episode|ep)\s*(\d+)', title, re.IGNORECASE)
        if not ep_match:
            ep_match = re.search(r'(?:episode|ep)\s*(\d+)', href, re.IGNORECASE)
        ep_num = int(ep_match.group(1)) if ep_match else 0

        if ep_num <= 0 or ep_num in seen_eps:
            continue

        seen_eps.add(ep_num)

        if not href.startswith("http"):
            href = BASE_URL + href if href.startswith("/") else f"{BASE_URL}/{href}"

        episodes.append({
            "episode_num": ep_num,
            "url": href,
            "title": title,
        })

    episodes.sort(key=lambda x: x["episode_num"])
    return episodes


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


def _is_direct_stream_url(url: str) -> bool:
    u = (url or "").lower()
    return (
        "googlevideo" in u
        or "videoplayback" in u
        or u.endswith(".mp4")
        or ".mp4?" in u
        or ".m3u8" in u
        or "/api/file/" in u
    )


def _resolve_pixeldrain_url(url: str) -> tuple[str, str] | None:
    match = re.search(r"https?://(?:www\.)?pixeldrain\.(?:com|net|dev)/u/([A-Za-z0-9_-]+)", url, re.IGNORECASE)
    if match:
        file_id = match.group(1)
        return f"https://pixeldrain.com/api/file/{file_id}", "https://pixeldrain.com/"
    return None


def _infer_quality(text: str, default: str = "STREAM") -> str:
    lower_all = (text or "").lower()
    if "1080" in lower_all:
        return "1080p"
    if "720" in lower_all:
        return "720p"
    if "480" in lower_all:
        return "480p"
    if "360" in lower_all:
        return "360p"
    return default


def _fetch_player_ajax(post_id: str, nume: str, ptype: str, episode_url: str, cookies: dict | None = None) -> str | None:
    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        if cookies:
            session.cookies.update(cookies)
        headers = {
            "Referer": episode_url or (BASE_URL + "/"),
            "X-Requested-With": "XMLHttpRequest",
        }
        resp = session.post(
            AJAX_URL,
            data={
                "action": "player_ajax",
                "post": post_id,
                "nume": nume,
                "type": ptype or "schtml",
            },
            headers=headers,
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        s = BeautifulSoup(resp.text, "html.parser")
        iframe = s.select_one("iframe")
        if iframe:
            return _normalize_url(iframe.get("src", ""), BASE_URL) or None
        video = s.select_one("video source[src]") or s.select_one("video[src]")
        if video:
            return _normalize_url(video.get("src", ""), BASE_URL) or None
    except Exception:
        pass
    return None


def get_video_urls(episode_url: str) -> list[dict]:
    """
    Ambil URL video dari halaman episode Samehadaku.
    Strategi (urut prioritas):
    1. Query WordPress player_ajax dari tombol `.east_player_option`
    2. Iframe player statis di HTML
    3. Direct stream (.mp4/.m3u8/googlevideo) di inline <script> (skip JSON-LD)
    4. Download links (deprioritized di belakang player embeds)
    5. Fallback ke episode_url hanya jika tidak ada satupun sumber lain

    Returns list of dict: {quality, url, embed_url, referer, source, mirror_name}
    """
    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        resp = session.get(episode_url, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
    except requests.RequestException as e:
        print(f"[ERROR] Gagal mengakses {episode_url}: {e}")
        return []

    videos = []
    seen_urls = set()
    cookies = session.cookies.get_dict()

    # 1. WordPress player_ajax embeds (.east_player_option)
    ajax_options = []
    for opt in soup.select(".east_player_option[data-post][data-nume]"):
        post_id = (opt.get("data-post") or "").strip()
        nume = (opt.get("data-nume") or "").strip()
        ptype = (opt.get("data-type") or "schtml").strip()
        label = opt.get_text(" ", strip=True) or f"Server {nume}"
        if post_id and nume:
            ajax_options.append((len(ajax_options), post_id, nume, ptype, label))

    if ajax_options:
        resolved_ajax = {}
        max_workers = min(4, len(ajax_options))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(_fetch_player_ajax, post_id, nume, ptype, episode_url, cookies): idx
                for idx, post_id, nume, ptype, _ in ajax_options
            }
            for future in as_completed(future_map):
                idx = future_map[future]
                try:
                    resolved_ajax[idx] = future.result()
                except Exception:
                    resolved_ajax[idx] = None

        for idx, _, _, _, label in ajax_options:
            embed_url = resolved_ajax.get(idx)
            if not embed_url:
                continue
            pdrain = _resolve_pixeldrain_url(embed_url)
            if pdrain:
                final_url, ref = pdrain
            else:
                final_url, ref = embed_url, episode_url
            if final_url in seen_urls:
                continue
            seen_urls.add(final_url)
            videos.append({
                "quality": _infer_quality(label + " " + final_url, default="STREAM"),
                "url": final_url,
                "embed_url": embed_url,
                "referer": ref,
                "source": "direct_stream" if _is_direct_stream_url(final_url) else "embed_stream",
                "mirror_name": label,
            })

    # 2. Static player iframes
    for sel in ["div.player-embed", "div#pembed", "div.video-embed", "div#player_embed"]:
        container = soup.select_one(sel)
        if container:
            iframe = container.select_one("iframe")
            if iframe:
                src = _normalize_url(iframe.get("src", ""), BASE_URL)
                if src and src not in seen_urls:
                    pdrain = _resolve_pixeldrain_url(src)
                    final_url, ref = pdrain if pdrain else (src, episode_url)
                    seen_urls.add(final_url)
                    videos.append({
                        "quality": _infer_quality(final_url, default="STREAM"),
                        "url": final_url,
                        "embed_url": src,
                        "referer": ref,
                        "source": "direct_stream" if _is_direct_stream_url(final_url) else "embed_iframe",
                        "mirror_name": "Samehadaku Player",
                    })

    # 3. Direct media URLs in non-JSON-LD <script> tags
    for script in soup.find_all("script"):
        script_type = (script.get("type") or "").lower()
        if "ld+json" in script_type:
            continue
        if script.string:
            unescaped = (
                html_lib.unescape(script.string)
                .replace("\\/", "/")
                .replace("\\u0026", "&")
                .replace("\\u003d", "=")
            )
            for pattern in [
                r'https?://[^\s"\'<>\\,\]]*googlevideo\.com/videoplayback[^\s"\'<>\\,\]]*',
                r'https?://[^\s"\'<>\\,\]]+?\.mp4(?:\?[^\s"\'<>\\,\]]*)?',
                r'https?://[^\s"\'<>\\,\]]+?\.m3u8(?:\?[^\s"\'<>\\,\]]*)?',
                r'(?:file|src|source)\s*[:=]\s*["\'](https?://[^"\']+(?:\.(?:mp4|m3u8)|videoplayback|/api/file/)[^"\']*)["\']',
            ]:
                matches = re.findall(pattern, unescaped, re.IGNORECASE)
                for match in matches:
                    candidate = _normalize_url(match, BASE_URL)
                    if candidate and candidate not in seen_urls and candidate.startswith("http"):
                        if any(noise in candidate.lower() for noise in (
                            "wp-content", "wp-admin", "admin-ajax", "push-sdk", "sdk.js",
                            "jquery", "facebook", "twitter", "instagram",
                        )):
                            continue
                        videos.append({
                            "quality": _infer_quality(candidate, default="STREAM"),
                            "url": candidate,
                            "embed_url": candidate,
                            "referer": episode_url,
                            "source": "direct_stream" if _is_direct_stream_url(candidate) else "javascript",
                            "mirror_name": "Detected",
                        })
                        seen_urls.add(candidate)

    # 4. Download links (placed after real players so they are deprioritized)
    for a_tag in soup.find_all("a", href=True):
        href = _normalize_url(a_tag.get("href", ""), BASE_URL)
        text = a_tag.get_text(strip=True)

        if not href or href in seen_urls:
            continue

        if any(domain in href.lower() for domain in [
            "desustream", "kwik", "mega", "gofile", "acefile",
            "odfiles", "pdrain", "pixeldrain", "mediafire", "zippyshare",
            "drive.google", "kfiles", ".mp4", ".m3u8", ".mkv",
        ]):
            pdrain = _resolve_pixeldrain_url(href)
            if pdrain:
                final_url, ref = pdrain
            else:
                final_url, ref = href, episode_url
            if final_url in seen_urls:
                continue

            is_direct = _is_direct_stream_url(final_url)
            videos.append({
                "quality": _infer_quality(text + " " + final_url, default="Unknown"),
                "url": final_url,
                "embed_url": href,
                "referer": ref,
                "source": "direct_stream" if is_direct else "download_link",
                "mirror_name": text or "Mirror",
            })
            seen_urls.add(final_url)

    if not videos:
        videos.append({
            "quality": "PAGE (yt-dlp)",
            "url": episode_url,
            "embed_url": episode_url,
            "referer": BASE_URL + "/",
            "source": "page_fallback",
            "mirror_name": "Episode Page (yt-dlp)",
        })

    return videos


def resolve_stream_url(embed_url: str) -> str | None:
    """
    Resolve stream URL untuk Samehadaku.
    Jika embed_url adalah URL episode (fallback), return as-is (yt-dlp handle).
    """
    normalized = _normalize_url(embed_url, BASE_URL)
    if not normalized:
        return None

    pdrain = _resolve_pixeldrain_url(normalized)
    if pdrain:
        return pdrain[0]

    if _is_direct_stream_url(normalized):
        return normalized

    if "samehadaku" in normalized.lower() and "episode" in normalized.lower():
        return normalized

    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        resp = session.get(normalized, timeout=15, allow_redirects=True)

        if _is_direct_stream_url(resp.url):
            return resp.url

        return normalized
    except Exception:
        return normalized
