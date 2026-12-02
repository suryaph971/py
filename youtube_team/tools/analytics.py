#!/usr/bin/env python3
"""Content Analyst: pull your channel's stats, build the dashboard + manager report.

  analytics.py fetch [--sample FILE]   # snapshot own videos (needs YT_API_KEY + config.channel_id)
  analytics.py build                   # data/reports/dashboard.html + report-DATE.md from latest snapshot
Public stats only (views/likes/comments). Watch time & retention need the YouTube Analytics API (OAuth).
"""
import argparse
import datetime as dt
import html
import statistics
import sys

from common import (ANALYTICS, PUBLISH, REPORTS, fetch_video_records, load_config, read_json, today,
                    write_json, yt_api)
from research import classify


def fetch(cfg, sample=None):
    if sample:
        vids = read_json(sample)["videos"]
    else:
        if not cfg["channel_id"]:
            sys.exit("Set channel_id in config.json")
        ch = yt_api("channels", part="contentDetails,statistics", id=cfg["channel_id"])["items"][0]
        pl, ids, tok = ch["contentDetails"]["relatedPlaylists"]["uploads"], [], None
        while len(ids) < 200:
            r = yt_api("playlistItems", part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok)
            ids += [i["contentDetails"]["videoId"] for i in r["items"]]
            tok = r.get("nextPageToken")
            if not tok:
                break
        vids = fetch_video_records(ids)
    write_json(ANALYTICS / f"snapshot-{today()}.json", {"date": today(), "videos": vids})
    print(f"snapshot of {len(vids)} videos saved")


def enrich(v, team_ids):
    v["is_short"] = 0 < v["duration_s"] <= 60
    v["engagement"] = (v["likes"] + v["comments"]) / max(v["views"], 1)
    v["patterns"] = classify(v["title"])
    v["by_team"] = v["id"] in team_ids
    d = dt.datetime.fromisoformat(v["published"].replace("Z", "+00:00"))
    v["weekday"], v["hour"] = d.strftime("%A"), d.hour
    return v


def med(xs):
    return statistics.median(xs) if xs else 0


def group_median(vids, keyfn):
    g = {}
    for v in vids:
        for k in keyfn(v):
            g.setdefault(k, []).append(v["views"])
    return {k: (int(med(x)), len(x)) for k, x in g.items() if len(x) >= 2}


def insights(vids, prev):
    good, bad = [], []
    pat = group_median(vids, lambda v: v["patterns"])
    if len(pat) >= 2:
        best = max(pat, key=lambda k: pat[k][0])
        worst = min(pat, key=lambda k: pat[k][0])
        good.append(f"Title pattern **{best}** performs best: median {pat[best][0]:,} views over {pat[best][1]} videos.")
        bad.append(f"Pattern **{worst}** lags (median {pat[worst][0]:,} views, {pat[worst][1]} videos) - use it less or rework the hook.")
    sh = [v["views"] for v in vids if v["is_short"]]
    lo = [v["views"] for v in vids if not v["is_short"]]
    if sh and lo:
        a, b = med(sh), med(lo)
        (good if a >= b else bad).append(f"Shorts median {int(a):,} views vs long-form {int(b):,}"
                                        + (" - Shorts are pulling their weight." if a >= b else " - Shorts underperform; sharpen hooks/first 3s."))
    day = group_median(vids, lambda v: [v["weekday"]])
    if len(day) >= 3:
        bd = max(day, key=lambda k: day[k][0])
        good.append(f"Best publish day so far: **{bd}** (median {day[bd][0]:,} views). Schedule more uploads then.")
    top = sorted(vids, key=lambda v: -v["views"])
    q = max(1, len(top) // 4)
    tl = med([len(v["title"]) for v in top[:q]])
    ol = med([len(v["title"]) for v in top[-q:]])
    if abs(tl - ol) >= 8:
        (good).append(f"Top-quartile titles average ~{int(tl)} chars vs ~{int(ol)} for the bottom quartile - aim near {int(tl)}.")
    eng_top, eng_bot = med([v["engagement"] for v in top[:q]]), med([v["engagement"] for v in top[-q:]])
    if eng_top > eng_bot * 1.3:
        good.append("Winning videos also get more likes+comments per view - ask for comments in the first 5s / pinned comment.")
    if prev:
        pt = sum(v["views"] for v in prev["videos"] if v["id"] in {x["id"] for x in vids})
        nt = sum(v["views"] for v in vids)
        if pt:
            ch = (nt - pt) / pt
            (good if ch > 0 else bad).append(f"Total views on existing videos changed {ch:+.1%} since {prev['date']}.")
    team = [v for v in vids if v["by_team"]]
    if team:
        tm, rest = med([v["views"] for v in team]), med([v["views"] for v in vids if not v["by_team"]])
        (good if tm >= rest else bad).append(f"Team-produced Shorts median {int(tm):,} views vs rest {int(rest):,}.")
    return good, bad, top


def bars(rows, fmt="{:,}"):
    mx = max((v for _, v in rows), default=1) or 1
    return "".join(f"<div class=r><span class=l>{html.escape(str(k))}</span><span class=b style='width:{max(2, v / mx * 100):.0f}%'></span>"
                   f"<span class=n>{fmt.format(v)}</span></div>" for k, v in rows)


def build():
    snaps = sorted(ANALYTICS.glob("snapshot-*.json"))
    if not snaps:
        sys.exit("No snapshot. Run analytics.py fetch first.")
    cur = read_json(snaps[-1])
    prev = read_json(snaps[-2]) if len(snaps) > 1 else None
    queue = read_json(PUBLISH / "queue.json", {"items": []})["items"]
    team_ids = {i.get("video_id") for i in queue if i.get("video_id")}
    vids = [enrich(v, team_ids) for v in cur["videos"]]
    good, bad, top = insights(vids, prev)
    pat = sorted(group_median(vids, lambda v: v["patterns"]).items(), key=lambda kv: -kv[1][0])
    day = sorted(group_median(vids, lambda v: [v["weekday"]]).items(), key=lambda kv: -kv[1][0])
    tot = sum(v["views"] for v in vids)
    md = lambda t: html.escape(t).replace("**", "")  # noqa: E731
    page = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Channel dashboard {cur['date']}</title><style>
:root{{--bg:#fff;--fg:#1a1a1a;--mut:#666;--card:#f4f5f7;--acc:#2f6fed;--ok:#1a7f4b;--bad:#b3261e}}
@media(prefers-color-scheme:dark){{:root{{--bg:#16171a;--fg:#eee;--mut:#9a9a9a;--card:#222428;--acc:#6b9bff;--ok:#5fd397;--bad:#ff8a80}}}}
body{{font:15px system-ui;background:var(--bg);color:var(--fg);margin:0 auto;max-width:960px;padding:16px}}
.k{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}.c{{background:var(--card);border-radius:10px;padding:14px}}
.c b{{display:block;font-size:24px}}.c span{{color:var(--mut)}}h2{{margin:26px 0 8px}}
.r{{display:flex;align-items:center;gap:8px;margin:4px 0}}.l{{width:150px;color:var(--mut)}}.b{{background:var(--acc);height:14px;border-radius:3px}}
ul{{padding-left:18px}}.g li::marker{{color:var(--ok)}}.x li::marker{{color:var(--bad)}}table{{width:100%;border-collapse:collapse}}td,th{{text-align:left;padding:6px;border-bottom:1px solid var(--card)}}
</style><h1>Channel dashboard</h1><p style=color:var(--mut)>Snapshot {cur['date']}</p>
<div class=k><div class=c><b>{len(vids)}</b><span>videos</span></div><div class=c><b>{tot:,}</b><span>total views</span></div>
<div class=c><b>{int(med([v['views'] for v in vids])):,}</b><span>median views</span></div>
<div class=c><b>{sum(v['is_short'] for v in vids)}</b><span>Shorts</span></div>
<div class=c><b>{sum(v['by_team'] for v in vids)}</b><span>team uploads</span></div></div>
<h2>What went well</h2><ul class=g>{''.join(f'<li>{md(t)}</li>' for t in good) or '<li>Not enough data yet.</li>'}</ul>
<h2>What to do better</h2><ul class=x>{''.join(f'<li>{md(t)}</li>' for t in bad) or '<li>Nothing flagged yet.</li>'}</ul>
<h2>Median views by hook pattern</h2>{bars([(k, v[0]) for k, v in pat])}
<h2>Median views by publish day</h2>{bars([(k, v[0]) for k, v in day])}
<h2>Top videos</h2><table><tr><th>Title<th>Views<th>Engagement<th>Type</tr>
{''.join(f"<tr><td>{html.escape(v['title'])}<td>{v['views']:,}<td>{v['engagement']:.1%}<td>{'Short' if v['is_short'] else 'Long'}" for v in top[:10])}</table>"""
    (REPORTS / "dashboard.html").write_text(page, encoding="utf-8")
    rep = [f"# Manager report - {cur['date']}", f"{len(vids)} videos, {tot:,} total views.\n", "## What went well"]
    rep += [f"- {t}" for t in good] or ["- Not enough data yet."]
    rep += ["", "## What to do better"] + ([f"- {t}" for t in bad] or ["- Nothing flagged yet."])
    rep += ["", "## Suggested next cycle", "- Re-run research with the winning patterns above.",
            "- Editor: cut next batch of Shorts from the best long-form performers.",
            "- Optimizer: A/B the second-best pattern against the best one."]
    (REPORTS / f"report-{cur['date']}.md").write_text("\n".join(rep), encoding="utf-8")
    print("\n".join(rep))
    print(f"\nDashboard: {REPORTS / 'dashboard.html'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "build"])
    ap.add_argument("--sample")
    a = ap.parse_args()
    fetch(load_config(), a.sample) if a.cmd == "fetch" else build()
