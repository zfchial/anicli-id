"""Offline unit tests for anicli_id scrapers and sources abstraction."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from bs4 import BeautifulSoup

from anicli_id import sources
from anicli_id.scrapers import SOURCES, otakudesu, samehadaku


def test_anoboy_removed():
    scrapers_dir = Path(otakudesu.__file__).resolve().parent
    assert not (scrapers_dir / "anoboy.py").exists()
    assert "anoboy" not in SOURCES


def test_otakudesu_search_anime_uses_params_and_parses_html():
    html = """
    <html><body>
      <ul class="chivsrc">
        <li>
          <img src="https://img.example/frieren.jpg" />
          <h2><a href="https://otakudesu.host/anime/frieren-sub-indo/">Sousou no Frieren</a></h2>
          <div class="set"><b>Genres</b> : <a>Adventure</a>, <a>Fantasy</a></div>
          <div class="set"><b>Status</b> : Completed</div>
          <div class="set"><b>Rating</b> : 9.1</div>
        </li>
        <li>
          <h2><a href="https://otakudesu.host/episode/frieren-ep-1/">Episode 1</a></h2>
        </li>
      </ul>
    </body></html>
    """
    mock_resp = MagicMock()
    mock_resp.text = html
    mock_resp.raise_for_status = MagicMock()

    with patch("anicli_id.scrapers.otakudesu.requests.get", return_value=mock_resp) as mock_get:
        results = otakudesu.search_anime("re:zero & fate/stay")

    mock_get.assert_called_once()
    call_args, call_kwargs = mock_get.call_args
    assert call_args[0] == f"{otakudesu.BASE_URL}/"
    assert call_kwargs["params"] == {"s": "re:zero & fate/stay", "s_type": "all"}

    assert len(results) == 1
    assert results[0]["title"] == "Sousou no Frieren"
    assert results[0]["url"] == "https://otakudesu.host/anime/frieren-sub-indo/"
    assert results[0]["genres"] == "Adventure, Fantasy"
    assert results[0]["status"] == "Completed"
    assert results[0]["rating"] == "9.1"
    assert results[0]["image"] == "https://img.example/frieren.jpg"


def test_otakudesu_parse_episode_list():
    html = """
    <div class="episodelist">
      <ul>
        <li><a href="https://otakudesu.host/episode/ep-10/">Frieren Episode 10 Sub Indo</a></li>
        <li><a href="https://otakudesu.host/episode/ep-2/">Frieren Episode 2 Sub Indo</a></li>
        <li><a href="https://otakudesu.host/batch/frieren/">Batch Download</a></li>
      </ul>
    </div>
    """
    soup = BeautifulSoup(html, "html.parser")
    episodes = otakudesu._parse_episode_list(soup)

    assert [ep["episode_num"] for ep in episodes] == [0, 2, 10]
    assert episodes[1]["url"] == "https://otakudesu.host/episode/ep-2/"
    assert episodes[2]["title"] == "Frieren Episode 10 Sub Indo"


def test_otakudesu_parse_anime_info():
    html = """
    <html><body>
      <div class="jdlrx"><h1>Sousou no Frieren Subtitle Indonesia</h1></div>
      <div class="fotoanime"><img src="https://img.example/cover.jpg" /></div>
      <div class="infozingle">
        <p><span><b>Judul</b>: Sousou no Frieren</span></p>
        <p><span><b>Japanese</b>: 葬送のフリーレン</span></p>
        <p><span><b>Skor</b>: 9.14</span></p>
        <p><span><b>Produser</b>: Aniplex, Dentsu</span></p>
        <p><span><b>Tipe</b>: TV</span></p>
        <p><span><b>Status</b>: Completed</span></p>
        <p><span><b>Total Episode</b>: 28</span></p>
        <p><span><b>Durasi</b>: 24 Menit</span></p>
        <p><span><b>Tanggal Rilis</b>: Sep 29, 2023</span></p>
        <p><span><b>Studio</b>: Madhouse</span></p>
        <p><span><b>Genre</b>: Adventure, Drama, Fantasy</span></p>
      </div>
      <div class="sinopc"><p>Kisah perjalanan penyihir elf Frieren.</p></div>
    </body></html>
    """
    soup = BeautifulSoup(html, "html.parser")
    info = otakudesu._parse_anime_info(soup)

    assert info["title"] == "Sousou no Frieren"
    assert info["japanese"] == "葬送のフリーレン"
    assert info["score"] == "9.14"
    assert info["rating"] == "9.14"
    assert info["producer"] == "Aniplex, Dentsu"
    assert info["type"] == "TV"
    assert info["status"] == "Completed"
    assert info["total_episodes"] == "28"
    assert info["duration"] == "24 Menit"
    assert info["release_date"] == "Sep 29, 2023"
    assert info["studio"] == "Madhouse"
    assert info["genres"] == "Adventure, Drama, Fantasy"
    assert "penyihir elf Frieren" in info["synopsis"]
    assert info["image"] == "https://img.example/cover.jpg"


def test_samehadaku_search_anime_uses_params_and_parses_html():
    html = """
    <html><body>
      <article>
        <a itemprop="url" href="https://samehadaku.li/anime/frieren/" title="Frieren">Frieren</a>
        <div class="status">Completed</div>
        <div class="typez">TV</div>
      </article>
      <article>
        <a itemprop="url" href="https://samehadaku.li/anime/frieren/" title="Frieren">Duplicate</a>
      </article>
      <article>
        <a itemprop="url" href="https://samehadaku.li/blog/news/" title="Not Anime">Not Anime</a>
      </article>
    </body></html>
    """
    mock_resp = MagicMock()
    mock_resp.text = html
    mock_resp.raise_for_status = MagicMock()

    with patch("anicli_id.scrapers.samehadaku.requests.get", return_value=mock_resp) as mock_get:
        results = samehadaku.search_anime("frieren & elf?")

    mock_get.assert_called_once()
    call_args, call_kwargs = mock_get.call_args
    assert call_args[0] == f"{samehadaku.BASE_URL}/"
    assert call_kwargs["params"] == {"s": "frieren & elf?"}

    assert len(results) == 1
    assert results[0]["title"] == "Frieren"
    assert results[0]["url"] == "https://samehadaku.li/anime/frieren/"
    assert results[0]["status"] == "Completed"
    assert results[0]["source"] == "samehadaku"


def test_sources_search_by_source_single_and_all():
    fake_ota = MagicMock()
    fake_ota.search_anime.return_value = [{"title": "Frieren", "url": "https://ota/frieren"}]
    fake_same = MagicMock()
    fake_same.search_anime.return_value = [{"title": "Frieren S", "url": "https://same/frieren"}]

    fake_sources = {
        "otakudesu": {"module": fake_ota},
        "samehadaku": {"module": fake_same},
    }

    with patch.object(sources, "SOURCES", fake_sources):
        single = sources.search_by_source("frieren", source_id="otakudesu", limit=10)
        assert len(single) == 1
        assert single[0]["source"] == "otakudesu"
        fake_ota.search_anime.assert_called_once_with("frieren", limit=10)
        fake_same.search_anime.assert_not_called()

        all_res = sources.search_by_source("frieren", source_id="all", limit=10)
        assert len(all_res) == 2
        assert {r["source"] for r in all_res} == {"otakudesu", "samehadaku"}


def test_otakudesu_resolve_embed_handles_protocol_relative_escaped_googlevideo_and_nested_iframe():
    # Protocol-relative URL -> nested iframe -> JSON-escaped googlevideo URL
    outer_html = '<html><body><iframe src="//player.example/inner?id=1"></iframe></body></html>'
    inner_html = (
        '<script>var cfg = {"file":"https:\\/\\/rr1---sn.googlevideo.com\\/videoplayback?id=abc&itag=22"};</script>'
    )

    resp_outer = MagicMock(status_code=200, text=outer_html, url="https://desustream.com/embed/1")
    resp_inner = MagicMock(status_code=200, text=inner_html, url="https://player.example/inner?id=1")

    fake_session = MagicMock()
    fake_session.headers = {}
    fake_session.get.side_effect = [resp_outer, resp_inner]

    with patch("anicli_id.scrapers.otakudesu.requests.Session", return_value=fake_session):
        resolved_url, ref = otakudesu._resolve_embed("//desustream.com/embed/1", referer="https://otakudesu.host/ep/1/")

    assert resolved_url == "https://rr1---sn.googlevideo.com/videoplayback?id=abc&itag=22"
    assert ref == "https://player.example/"
    assert fake_session.get.call_args_list[0][0][0] == "https://desustream.com/embed/1"
    assert fake_session.get.call_args_list[1][0][0] == "https://player.example/inner?id=1"


def test_otakudesu_resolve_pixeldrain_and_protocol_relative_resolve_stream_url():
    assert otakudesu.resolve_stream_url("//pixeldrain.com/u/AbCdEf12") == "https://pixeldrain.com/api/file/AbCdEf12"
    assert otakudesu.resolve_stream_url("   ") is None
    assert otakudesu.resolve_stream_url("about:blank") is None


def test_otakudesu_pembed_fallback_classifies_direct_stream_and_sets_referer():
    ep_html = '<html><body><div id="pembed"><iframe src="//desustream.com/dstream/123"></iframe></div></body></html>'
    ep_resp = MagicMock(status_code=200, text=ep_html)
    ep_resp.raise_for_status = MagicMock()

    fake_session = MagicMock()
    fake_session.headers = {}
    fake_session.get.return_value = ep_resp

    with (
        patch("anicli_id.scrapers.otakudesu.requests.Session", return_value=fake_session),
        patch(
            "anicli_id.scrapers.otakudesu._resolve_embed",
            return_value=("https://cdn.example/video.mp4?token=1", "https://desustream.com/"),
        ),
    ):
        videos = otakudesu.get_video_urls("https://otakudesu.host/episode/frieren-1/")

    assert len(videos) == 1
    assert videos[0]["source"] == "direct_stream"
    assert videos[0]["url"] == "https://cdn.example/video.mp4?token=1"
    assert videos[0]["embed_url"] == "https://desustream.com/dstream/123"
    assert videos[0]["referer"] == "https://desustream.com/"


def test_samehadaku_get_video_urls_uses_player_ajax_and_ignores_json_ld():
    ep_html = """
    <html>
      <head>
        <script type="application/ld+json">{"@type":"Article","url":"https://samehadaku.li/not-a-video/"}</script>
        <script>var meta = {"url": "https://samehadaku.li/random-page/"};</script>
      </head>
      <body>
        <div class="east_player_option" data-post="123" data-nume="1" data-type="schtml">Pixeldrain 720p</div>
        <div class="download-eps">
          <a href="https://mega.nz/file/abc123">Mega 720p</a>
        </div>
      </body>
    </html>
    """
    ep_resp = MagicMock(status_code=200, text=ep_html)
    ep_resp.raise_for_status = MagicMock()

    ajax_resp = MagicMock(
        status_code=200,
        text='<iframe src="//pixeldrain.com/u/XyZ789"></iframe>',
    )

    fake_session = MagicMock()
    fake_session.headers = {}
    fake_session.cookies.get_dict.return_value = {"cf": "ok"}
    fake_session.get.return_value = ep_resp
    fake_session.post.return_value = ajax_resp

    with patch("anicli_id.scrapers.samehadaku.requests.Session", return_value=fake_session):
        videos = samehadaku.get_video_urls("https://samehadaku.li/frieren-episode-1/")

    # JSON-LD & random meta "url" must NOT appear
    urls = [v["url"] for v in videos]
    assert "https://samehadaku.li/not-a-video/" not in urls
    assert "https://samehadaku.li/random-page/" not in urls

    # player_ajax pixeldrain direct stream comes BEFORE download_link
    assert len(videos) == 2
    assert videos[0]["source"] == "direct_stream"
    assert videos[0]["url"] == "https://pixeldrain.com/api/file/XyZ789"
    assert videos[0]["quality"] == "720p"
    assert videos[0]["referer"] == "https://pixeldrain.com/"
    assert videos[1]["source"] == "download_link"
    assert "mega.nz" in videos[1]["url"]


def test_otakudesu_extract_direct_url_handles_html_entities_and_unicode_escapes():
    # Simulates Inertia data-page attribute (&quot;) like filedon.co and Blogger \u0026
    filedon_html = (
        '<div id="app" data-page="{&quot;props&quot;:{&quot;ziggy&quot;:{&quot;url&quot;:&quot;https://filedon.co&quot;},'
        '&quot;video&quot;:&quot;https:\\/\\/cdn.filedon.co\\/stream\\/ep1.mp4?tok=1&amp;exp=2&quot;}}"></div>'
    )
    assert (
        otakudesu._extract_direct_url_from_html(filedon_html, "https://filedon.co/embed/1")
        == "https://cdn.filedon.co/stream/ep1.mp4?tok=1&exp=2"
    )

    blogger_html = (
        '<div data-cfg="[&quot;https://youtube.googleapis.com/iframe_api&quot;,'
        '[&quot;https://rr1---sn.googlevideo.com/videoplayback?id=abc\\u0026itag=18&quot;]]"></div>'
    )
    assert (
        otakudesu._extract_direct_url_from_html(blogger_html, "https://www.blogger.com/video.g")
        == "https://rr1---sn.googlevideo.com/videoplayback?id=abc&itag=18"
    )
