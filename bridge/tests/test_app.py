import time

import pytest
from fastapi.testclient import TestClient

from bridge import app as bridge_app


@pytest.fixture(autouse=True)
def clear_search_cache():
    bridge_app.SEARCH_CACHE.clear()
    yield
    bridge_app.SEARCH_CACHE.clear()


@pytest.fixture
def client():
    return TestClient(bridge_app.app)


def install_fake_ydl(monkeypatch, responses):
    """Replace yt_dlp.YoutubeDL and record every extract_info call.

    ``responses`` can be a value returned for every call, a list indexed by
    call number, or a callable ``(url, opts, call_index) -> result``.
    An exception instance in the result position is raised instead of returned.
    """
    calls = []

    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            index = len(calls)
            calls.append({"url": url, "download": download, "opts": dict(self.opts)})
            if callable(responses):
                result = responses(url, self.opts, index)
            elif isinstance(responses, list):
                result = responses[index]
            else:
                result = responses
            if isinstance(result, Exception):
                raise result
            return result

    monkeypatch.setattr(bridge_app.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    return calls


def search_response(*entries):
    return {"entries": list(entries)}


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_search_returns_paginated_items(client, monkeypatch):
    calls = install_fake_ydl(
        monkeypatch,
        search_response(
            {"id": "a", "title": "Alpha"},
            {"id": "b", "title": "Beta"},
        ),
    )

    response = client.get("/search", params={"q": "cats", "offset": 0, "limit": 1})

    assert response.status_code == 200
    assert response.json() == {
        "items": [{"id": "a", "title": "Alpha"}],
        "offset": 0,
        "limit": 1,
        "total": 2,
        "has_more": True,
    }
    assert calls[0]["url"] == "ytsearch75:cats"
    assert calls[0]["download"] is False
    assert calls[0]["opts"]["extract_flat"] is True
    assert calls[0]["opts"]["noplaylist"] is True


def test_search_last_page_has_no_more(client, monkeypatch):
    install_fake_ydl(
        monkeypatch,
        search_response(
            {"id": "a", "title": "Alpha"},
            {"id": "b", "title": "Beta"},
        ),
    )

    response = client.get("/search", params={"q": "cats", "offset": 1, "limit": 1})

    assert response.status_code == 200
    assert response.json()["items"] == [{"id": "b", "title": "Beta"}]
    assert response.json()["has_more"] is False


def test_search_deduplicates_and_normalizes_entries(client, monkeypatch):
    install_fake_ydl(
        monkeypatch,
        search_response(
            {"id": "a", "title": "Alpha"},
            {"id": "a", "title": "Duplicate"},
            {"id": "b", "title": None},
            {"title": "No id"},
            {"id": "c"},
        ),
    )

    response = client.get("/search", params={"q": "cats"})

    assert response.status_code == 200
    assert response.json()["items"] == [
        {"id": "a", "title": "Alpha"},
        {"id": "b", "title": "No title"},
        {"id": "c", "title": "No title"},
    ]
    assert response.json()["total"] == 3


def test_search_uses_cache_for_repeated_query(client, monkeypatch):
    calls = install_fake_ydl(
        monkeypatch,
        search_response({"id": "a", "title": "Alpha"}),
    )

    client.get("/search", params={"q": "cats", "limit": 1})
    response = client.get("/search", params={"q": "  CATS  ", "limit": 1})

    assert response.status_code == 200
    assert response.json()["items"] == [{"id": "a", "title": "Alpha"}]
    assert len(calls) == 1


def test_search_refetches_when_cache_expired(client, monkeypatch):
    bridge_app.SEARCH_CACHE["cats"] = (
        time.time() - bridge_app.SEARCH_CACHE_TTL - 1,
        [{"id": "old", "title": "Old"}],
    )
    calls = install_fake_ydl(
        monkeypatch,
        search_response({"id": "new", "title": "New"}),
    )

    response = client.get("/search", params={"q": "cats"})

    assert response.status_code == 200
    assert response.json()["items"] == [{"id": "new", "title": "New"}]
    assert len(calls) == 1


def test_search_refetches_when_page_exceeds_cached_items(client, monkeypatch):
    bridge_app.SEARCH_CACHE["cats"] = (time.time(), [{"id": "a", "title": "A"}])
    calls = install_fake_ydl(
        monkeypatch,
        search_response({"id": "a", "title": "A"}),
    )

    response = client.get("/search", params={"q": "cats", "offset": 100, "limit": 30})

    assert response.status_code == 200
    assert calls[0]["url"] == "ytsearch130:cats"


def test_search_returns_502_on_yt_dlp_error(client, monkeypatch):
    install_fake_ydl(monkeypatch, RuntimeError("network down"))

    response = client.get("/search", params={"q": "cats"})

    assert response.status_code == 502
    assert response.json()["detail"] == "Search failed: network down"


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": ""},
        {"q": "cats", "offset": -1},
        {"q": "cats", "limit": 0},
        {"q": "cats", "limit": 31},
    ],
)
def test_search_validates_query_params(client, params):
    response = client.get("/search", params=params)

    assert response.status_code == 422


def test_stream_returns_direct_url(client, monkeypatch):
    calls = install_fake_ydl(
        monkeypatch,
        {
            "url": "https://cdn.example/video.mp4",
            "title": "Video",
            "format_id": "18",
            "ext": "mp4",
        },
    )

    response = client.get("/stream", params={"id": "abc123"})

    assert response.status_code == 200
    assert response.json() == {
        "id": "abc123",
        "url": "https://cdn.example/video.mp4",
        "title": "Video",
        "format_id": "18",
        "ext": "mp4",
    }
    assert calls[0]["url"] == "https://www.youtube.com/watch?v=abc123"
    assert calls[0]["opts"]["format"] == "best[acodec!=none][vcodec!=none]"
    assert calls[0]["opts"]["extractor_args"] == {
        "youtube": {"player_client": ["android"]}
    }


def test_stream_tries_fallbacks_until_success(client, monkeypatch):
    calls = install_fake_ydl(
        monkeypatch,
        [
            None,
            RuntimeError("boom"),
            None,
            {"url": "https://cdn.example/video.mp4"},
        ],
    )

    response = client.get("/stream", params={"id": "abc123"})

    assert response.status_code == 200
    assert response.json()["url"] == "https://cdn.example/video.mp4"
    assert len(calls) == 4
    assert [call["opts"]["format"] for call in calls[:3]] == [
        "best[acodec!=none][vcodec!=none]",
        "best",
        "bestvideo+bestaudio/best",
    ]
    assert calls[3]["opts"]["extractor_args"] == {
        "youtube": {"player_client": ["tv_embedded"]}
    }


def test_stream_returns_502_when_no_format_found(client, monkeypatch):
    calls = install_fake_ydl(monkeypatch, None)

    response = client.get("/stream", params={"id": "abc123"})

    assert response.status_code == 502
    assert response.json()["detail"] == "Stream resolve failed: No playable format"
    assert len(calls) == 9


def test_stream_reports_last_error(client, monkeypatch):
    install_fake_ydl(monkeypatch, RuntimeError("last failure"))

    response = client.get("/stream", params={"id": "abc123"})

    assert response.status_code == 502
    assert response.json()["detail"] == "Stream resolve failed: last failure"


@pytest.mark.parametrize("params", [{}, {"id": ""}])
def test_stream_validates_id(client, params):
    response = client.get("/stream", params=params)

    assert response.status_code == 422
