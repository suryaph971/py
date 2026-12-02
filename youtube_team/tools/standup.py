#!/usr/bin/env python3
"""Team standup: each agent's status, built from the files they produce.

  standup.py            # print to terminal and write data/reports/standup.html (auto-refreshes every 30s)
Open the HTML in a browser and share your screen in Google Meet.
"""
import datetime as dt
import html
import pathlib

from common import (ANALYTICS, HANDOFF, PUBLISH, REPORTS, RESEARCH, SHORTS, load_config, read_json)

GREEN, AMBER, RED = "ok", "warn", "bad"


def age(path):
    if not path:
        return "never"
    d = (dt.datetime.now() - dt.datetime.fromtimestamp(pathlib.Path(path).stat().st_mtime)).total_seconds()
    return f"{int(d // 60)} min ago" if d < 3600 else f"{int(d // 3600)} h ago" if d < 86400 else f"{int(d // 86400)} d ago"


def latest(folder, pattern):
    files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def analyst():
    cfg = load_config()
    ins = latest(RESEARCH, "insights-*.json")
    snap = latest(ANALYTICS, "snapshot-*.json")
    lines, state = [], GREEN
    if ins:
        d = read_json(ins)
        top = d["hook_patterns"][0] if d["hook_patterns"] else None
        lines.append(f"Last research {age(ins)}: {d['n_videos']} videos analysed")
        if top:
            lines.append(f"Best hook right now: {top['pattern']} (median {top['median_views']:,} views)")
        lines.append("Top terms: " + ", ".join(d["niche_terms"][:5]))
    else:
        lines.append("No research yet"); state = RED
    if snap:
        lines.append(f"Channel snapshot {age(snap)} - dashboard ready" if (REPORTS / "dashboard.html").exists() else "Snapshot taken, dashboard not built")
    elif cfg["channel_id"]:
        lines.append("Channel snapshot not taken yet"); state = AMBER
    else:
        lines.append("BLOCKED: channel_id missing in config.json (needed for dashboard)"); state = AMBER
    return "Content Analyst", state, lines


def editor():
    mans = sorted(SHORTS.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime)
    cfg = load_config()
    lines, state = [], GREEN
    if mans:
        total = sum(len(read_json(m)["clips"]) for m in mans)
        last = read_json(mans[-1])
        lines.append(f"{total} Shorts cut from {len(mans)} source video(s); last batch {age(mans[-1])}")
        lines.append(f"Latest source: {pathlib.Path(last['source']).name} ({len(last['clips'])} clips)")
        unsum = sum(1 for c in last["clips"] if not c.get("summary"))
        if unsum:
            lines.append(f"{unsum} clip(s) still need a summary for titling"); state = AMBER
    else:
        lines.append("No Shorts cut yet"); state = AMBER
    if not cfg.get("source_dir"):
        lines.append("Waiting on: source_dir in config.json (folder of YOUR long videos to watch)")
    return "Video Editor", state, lines


def optimizer():
    q = read_json(PUBLISH / "queue.json", {"items": []})["items"]
    c = {}
    for i in q:
        c[i["status"]] = c.get(i["status"], 0) + 1
    lines = [f"{n} {s.replace('_', ' ')}" for s, n in sorted(c.items())] or ["Queue empty"]
    state = GREEN
    if c.get("pending_approval"):
        lines.append(f"WAITING ON MANAGER: approve {c['pending_approval']} Short(s)"); state = AMBER
    if c.get("failed"):
        state = RED
    for i in q:
        if i["status"] == "uploaded":
            lines.append(f"Live: {i['title']} -> {i.get('url', '')}")
    return "YouTube Optimizer", state, lines[:8]


def main():
    cards = [analyst(), editor(), optimizer()]
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    print(f"TEAM STANDUP - {now}")
    for name, st, lines in cards:
        print(f"\n[{ {GREEN: 'OK', AMBER: 'ATTENTION', RED: 'BLOCKED'}[st] }] {name}")
        print("\n".join("  - " + x for x in lines))
    cls = {GREEN: "ok", AMBER: "warn", RED: "bad"}
    body = "".join(f"<div class='card {cls[st]}'><h2>{html.escape(n)}</h2><ul>" +
                   "".join(f"<li>{html.escape(x)}</li>" for x in ls) + "</ul></div>" for n, st, ls in cards)
    (REPORTS / "standup.html").write_text(f"""<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=30>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Team standup</title><style>
:root{{--bg:#fff;--fg:#1a1a1a;--card:#f4f5f7;--ok:#1a7f4b;--warn:#b26b00;--bad:#b3261e}}
@media(prefers-color-scheme:dark){{:root{{--bg:#16171a;--fg:#eee;--card:#222428;--ok:#5fd397;--warn:#ffb74d;--bad:#ff8a80}}}}
body{{font:18px system-ui;background:var(--bg);color:var(--fg);max-width:1000px;margin:0 auto;padding:20px}}
.card{{background:var(--card);border-radius:12px;padding:6px 20px;margin:14px 0;border-left:8px solid}}
.ok{{border-color:var(--ok)}}.warn{{border-color:var(--warn)}}.bad{{border-color:var(--bad)}}h2{{margin:12px 0 4px}}li{{margin:4px 0}}
p{{opacity:.6}}</style><h1>Team standup</h1><p>{now} - refreshes every 30s</p>{body}""", encoding="utf-8")
    print(f"\nOpen: {REPORTS / 'standup.html'}")


if __name__ == "__main__":
    main()
