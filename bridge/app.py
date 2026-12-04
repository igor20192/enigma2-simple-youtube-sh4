import time

from fastapi import FastAPI, HTTPException, Query
import yt_dlp

app = FastAPI(
    title="Enigma2 YouTube Bridge",
    telemetry={
        "tracing": False,
        "metrics": False,
        "logs": False,
        "operation_spans": False,
    },
)

BASE_YDL_OPTS = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "noplaylist": True,
}

SEARCH_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}
SEARCH_CACHE_TTL = 600  # 10 minutes
MAX_FETCH = 75


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/search")
def search(
    q: str = Query(..., min_length=1),
    offset: int = Query(0, ge=0),
    limit: int = Query(15, ge=1, le=30),
):
    """Search YouTube for videos matching the query."""
    key = q.strip().lower()
    now = time.time()

    cached = SEARCH_CACHE.get(key)
    if (
        cached
        and (now - cached[0]) < SEARCH_CACHE_TTL
        and len(cached[1]) >= offset + limit
    ):
        all_items = cached[1]
    else:
        fetch_count = max(MAX_FETCH, offset + limit)
        opts = dict(BASE_YDL_OPTS)
        opts["extract_flat"] = True
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"ytsearch{fetch_count}:{q}", download=False)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Search failed: {exc}")

        all_items = []
        seen = set()
        for entry in (info or {}).get("entries") or []:
            vid = entry.get("id")
            title = entry.get("title") or "No title"
            if vid and vid not in seen:
                seen.add(vid)
                all_items.append({"id": str(vid), "title": str(title)})

        SEARCH_CACHE[key] = (now, all_items)

    page = all_items[offset : offset + limit]
    has_more = (offset + len(page)) < len(all_items)
    return {
        "items": page,
        "offset": offset,
        "limit": limit,
        "total": len(all_items),
        "has_more": has_more,
    }


@app.get("/stream")
def stream(id: str = Query(..., min_length=1)):
    """Resolve a YouTube video ID to a direct stream URL."""
    watch_url = f"https://www.youtube.com/watch?v={id}"
    clients = [["android"], ["tv_embedded"], ["web"]]
    formats = [
        "best[acodec!=none][vcodec!=none]",
        "best",
        "bestvideo+bestaudio/best",
    ]

    last_err = None
    for client in clients:
        for fmt in formats:
            opts = dict(BASE_YDL_OPTS)
            opts["format"] = fmt
            opts["extractor_args"] = {"youtube": {"player_client": client}}
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(watch_url, download=False)
                if info and info.get("url"):
                    return {
                        "id": id,
                        "url": info["url"],
                        "title": info.get("title", ""),
                        "format_id": info.get("format_id", ""),
                        "ext": info.get("ext", ""),
                    }
            except Exception as exc:
                last_err = exc

    raise HTTPException(
        status_code=502,
        detail=f"Stream resolve failed: {last_err or 'No playable format'}",
    )
