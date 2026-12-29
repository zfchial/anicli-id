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
