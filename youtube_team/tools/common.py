"""Shared helpers for the YouTube team tools (stdlib only)."""
import datetime as dt
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

# Windows consoles default to cp1252; titles contain emoji.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RESEARCH = DATA / "research"
ANALYTICS = DATA / "analytics"
SHORTS = DATA / "shorts"
HANDOFF = DATA / "handoff"
PUBLISH = DATA / "publish"
REPORTS = DATA / "reports"
for _d in (RESEARCH, ANALYTICS, SHORTS, HANDOFF, PUBLISH, REPORTS):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULT_CONFIG = {
    "channel_id": "",
    "niche_keywords": [],
    "region": "US",
    "language": "en",
    "lookback_days": 30,
    "max_results_per_keyword": 25,
    "short_length": {"min": 30, "max": 45},
    "shorts_per_source": 5,
    "upload": {"default_privacy": "private", "category_id": "27"},
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    path = ROOT / "config.json"
    if path.exists():
        cfg.update(json.loads(path.read_text(encoding="utf-8")))
    return cfg


def read_json(path, default=None):
    path = pathlib.Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def today():
    return dt.date.today().isoformat()


def yt_api(endpoint, **params):
    """Call the YouTube Data API v3 with the key in $YT_API_KEY."""
    key = os.environ.get("YT_API_KEY")
    if not key:
        raise SystemExit("Set YT_API_KEY (YouTube Data API v3 key) first - see README.")
    params = {k: v for k, v in params.items() if v not in (None, "")}
    url = f"https://www.googleapis.com/youtube/v3/{endpoint}?" + urllib.parse.urlencode({**params, "key": key})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e)["error"]["message"]
        except Exception:
            msg = e.reason
        raise SystemExit(f"YouTube API error {e.code}: {msg}")


def iso_duration_seconds(s):
    """PT1H2M3S -> seconds."""
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def fetch_video_records(video_ids):
    """videos.list in batches of 50 -> normalised records."""
    out = []
    ids = list(dict.fromkeys(video_ids))
    for i in range(0, len(ids), 50):
        resp = yt_api("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
        for it in resp.get("items", []):
            sn, st = it["snippet"], it.get("statistics", {})
            out.append({
                "id": it["id"],
                "title": sn.get("title", ""),
                "description": sn.get("description", ""),
                "tags": sn.get("tags", []),
                "channel_id": sn.get("channelId"),
                "channel": sn.get("channelTitle"),
                "published": sn.get("publishedAt"),
                "duration_s": iso_duration_seconds(it["contentDetails"].get("duration")),
                "views": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)),
            })
    return out
