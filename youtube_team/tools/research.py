#!/usr/bin/env python3
"""Content Analyst: scrape niche content and mine top hooks / titles / keywords.

  research.py scrape            # search YouTube for config.niche_keywords (needs YT_API_KEY)
  research.py analyze [FILE]    # mine hooks, title patterns, niche terms -> handoff for the Optimizer
"""
import argparse
import collections
import math
import re
import statistics
import sys

from common import (HANDOFF, REPORTS, RESEARCH, fetch_video_records, load_config,
                    read_json, today, write_json, yt_api)
import datetime as dt

# (name, regex on title, human description)
HOOK_PATTERNS = [
    ("number_list", r"\b\d+\b", "Contains a number (listicle / specific claim)"),
    ("question", r"\?|^(how|why|what|which|can|does|is|are)\b", "Asks a question"),
    ("how_to", r"^how to\b|\bhow to\b", "How-to promise"),
    ("warning_mistake", r"\b(stop|never|mistake|worst|wrong|don'?t|avoid|quit)\b", "Warning / mistake"),
    ("curiosity_gap", r"\b(secret|nobody|no one|truth|hidden|actually|real reason|they don'?t)\b", "Curiosity gap"),
    ("first_person_story", r"^i\b|\bi (tried|made|built|spent|learned|quit)\b|\bmy\b", "First-person story"),
    ("time_boxed", r"\b(in|under|within)\s+\d+\s*(seconds?|minutes?|mins?|hours?|days?|weeks?)\b|\b\d+\s*(seconds?|minutes?|mins?|hours?|days?)\b", "Time-boxed result"),
    ("versus", r"\bvs\.?\b|\bversus\b|\bor\b.*\?", "Comparison"),
    ("superlative", r"\b(best|ultimate|easiest|fastest|simple|only)\b", "Superlative"),
    ("beginner", r"\b(beginner|for beginners|from scratch|101|basics)\b", "Beginner angle"),
]
STOP = set("""a an the and or but if of to in on for with from by at as is are was were be been it its this that these those
you your yours i me my we our they them their he she his her not no do does did can will just so than then there here
how what why when who which about into out up down over more most very new get got make made like video videos
shorts short full part vs""".split())


def classify(title):
    t = title.lower().strip()
    return [n for n, rx, _ in HOOK_PATTERNS if re.search(rx, t)]


def scrape(cfg):
    kws = cfg["niche_keywords"]
    if not kws:
        sys.exit("Add niche_keywords to config.json first.")
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=cfg["lookback_days"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = []
    for kw in kws:
        for order in ("viewCount", "relevance"):
            resp = yt_api("search", part="id", q=kw, type="video", order=order, publishedAfter=after,
                          maxResults=min(50, cfg["max_results_per_keyword"]),
                          regionCode=cfg["region"], relevanceLanguage=cfg["language"])
            ids += [i["id"]["videoId"] for i in resp.get("items", [])
                    if isinstance(i.get("id"), dict) and i["id"].get("videoId")]
    records = fetch_video_records(ids)
    # subscriber counts -> outlier score (views relative to channel size)
    chans = {r["channel_id"] for r in records}
    subs = {}
    cl = list(chans)
    for i in range(0, len(cl), 50):
        for it in yt_api("channels", part="statistics", id=",".join(cl[i:i + 50])).get("items", []):
            subs[it["id"]] = int(it["statistics"].get("subscriberCount", 0))
    for r in records:
        r["subs"] = subs.get(r["channel_id"], 0)
        r["is_short"] = 0 < r["duration_s"] <= 60
    path = write_json(RESEARCH / f"scrape-{today()}.json", {"scraped": today(), "keywords": kws, "videos": records})
    print(f"Scraped {len(records)} videos -> {path}")


def outlier(v):
    """Views relative to channel size: a 500-sub channel with 50k views is a strong signal."""
    return v["views"] / max(v.get("subs", 0), 1000)


def terms(text):
    words = [w for w in re.findall(r"[a-z][a-z0-9']+", text.lower()) if w not in STOP and len(w) > 2]
    return words, [f"{a} {b}" for a, b in zip(words, words[1:]) if a != b]


def analyze(path=None):
    path = path or sorted(RESEARCH.glob("scrape-*.json"))[-1:]  # latest
    if isinstance(path, list):
        if not path:
            sys.exit("No scrape file found. Run `research.py scrape` first.")
        path = path[0]
    data = read_json(path)
    vids = [v for v in data["videos"] if v["views"] > 0]
    if not vids:
        sys.exit("Scrape file has no videos.")
    for v in vids:
        v["outlier"] = outlier(v)
        v["patterns"] = classify(v["title"])

    # --- hook patterns ranked by median outlier score
    pat = []
    for name, _, desc in HOOK_PATTERNS:
        grp = [v for v in vids if name in v["patterns"]]
        if len(grp) < 2:
            continue
        top = sorted(grp, key=lambda v: -v["outlier"])[:3]
        pat.append({
            "pattern": name, "description": desc, "count": len(grp),
            "median_views": int(statistics.median(v["views"] for v in grp)),
            "median_outlier": round(statistics.median(v["outlier"] for v in grp), 2),
            "examples": [{"title": v["title"], "views": v["views"], "channel": v["channel"], "id": v["id"]} for v in top],
        })
    pat.sort(key=lambda p: -p["median_outlier"])

    # --- opening words of top titles (hook openers)
    top_q = sorted(vids, key=lambda v: -v["outlier"])[:max(5, len(vids) // 5)]
    openers = collections.Counter(" ".join(v["title"].lower().split()[:2]) for v in top_q)

    # --- niche terms weighted by log(views)
    uni, bi = collections.Counter(), collections.Counter()
    tags = collections.Counter()
    hashtags = collections.Counter()
    for v in vids:
        w = math.log10(v["views"] + 10)
        u, b = terms(v["title"] + " " + " ".join(v["tags"]))
        for x in set(u):
            uni[x] += w
        for x in set(b):
            bi[x] += w
        for t in v["tags"]:
            tags[t.lower()] += w
        for h in re.findall(r"#\w+", v["description"] + " " + v["title"]):
            hashtags[h.lower()] += w
    top_titles = sorted(vids, key=lambda v: -v["outlier"])[:15]
    shorts = [v for v in vids if v.get("is_short")]
    insights = {
        "source": str(path), "analyzed": today(), "n_videos": len(vids),
        "hook_patterns": pat,
        "title_openers": openers.most_common(8),
        "niche_terms": [t for t, _ in bi.most_common(20)],
        "niche_keywords": [t for t, _ in uni.most_common(20)],
        "top_tags": [t for t, _ in tags.most_common(20)],
        "top_hashtags": [t for t, _ in hashtags.most_common(15)],
        "top_titles": [{"title": v["title"], "views": v["views"], "subs": v["subs"], "outlier": round(v["outlier"], 1),
                        "patterns": v["patterns"], "channel": v["channel"], "id": v["id"]} for v in top_titles],
        "median_title_len_top": int(statistics.median(len(v["title"]) for v in top_titles)),
        "shorts_share": round(len(shorts) / len(vids), 2),
    }
    write_json(RESEARCH / f"insights-{today()}.json", insights)
    # handoff file the Optimizer reads
    write_json(HANDOFF / "analyst_to_optimizer.json", {
        "updated": today(),
        "winning_patterns": [p["pattern"] for p in pat[:4]],
        "top_titles": insights["top_titles"][:10],
        "title_length_target": insights["median_title_len_top"],
        "keywords": insights["niche_terms"][:10] + insights["niche_keywords"][:10],
        "hashtags": insights["top_hashtags"][:10],
        "tags": insights["top_tags"][:15],
    })
    md = [f"# Niche research - {today()}", f"{len(vids)} videos analysed ({insights['shorts_share']:.0%} Shorts)\n",
          "## Top hook patterns (by median views-vs-channel-size)"]
    for p in pat[:6]:
        md.append(f"- **{p['pattern']}** ({p['description']}) - {p['count']} videos, median {p['median_views']:,} views, outlier x{p['median_outlier']}")
        md += [f"    - \"{e['title']}\" - {e['views']:,} views" for e in p["examples"][:2]]
    md += ["", "## Hot niche terms", ", ".join(insights["niche_terms"][:12]),
           "", "## Top hashtags", " ".join(insights["top_hashtags"][:10]), "", "## Top outlier titles"]
    md += [f"- {t['title']} ({t['views']:,} views, {t['subs']:,} subs)" for t in insights["top_titles"][:10]]
    out = REPORTS / f"research-{today()}.md"
    out.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\nWrote {out}\nWrote {HANDOFF / 'analyst_to_optimizer.json'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["scrape", "analyze"])
    ap.add_argument("file", nargs="?")
    a = ap.parse_args()
    if a.cmd == "scrape":
        scrape(load_config())
    else:
        analyze(a.file)
