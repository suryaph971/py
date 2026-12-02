#!/usr/bin/env python3
"""Publish queue with a manager approval gate.

  publish_queue.py add --id ID --file clip.mp4 --title "..." --description "..." --tags a,b --hashtags "#x #y" [--publish-at ISO]
  publish_queue.py list
  publish_queue.py validate            # check YouTube limits + Shorts rules for every pending item
  publish_queue.py approve ID|--all    # MANAGER ONLY: allows the uploader to publish
  publish_queue.py reject ID
Statuses: pending_approval -> approved -> uploaded  (or rejected / failed)
"""
import argparse
import re
import sys

from common import PUBLISH, load_config, read_json, write_json

QUEUE = PUBLISH / "queue.json"


def load():
    return read_json(QUEUE, {"items": []})


def save(q):
    write_json(QUEUE, q)


def problems(it):
    p = []
    title = it["title"]
    if len(title) > 100:
        p.append(f"title {len(title)}>100 chars")
    if len(title) > 70:
        p.append("title >70 chars gets truncated in many surfaces (warning)")
    if len(it["description"]) > 5000:
        p.append("description >5000 chars")
    if "#shorts" not in (it["description"] + title).lower():
        p.append("missing #Shorts")
    tags = [t for t in it["tags"] if t]
    if sum(len(t) + 1 for t in tags) > 500:
        p.append("tags exceed 500 chars total")
    if len(re.findall(r"#\w+", it["description"])) > 15:
        p.append(">15 hashtags: YouTube ignores all hashtags on the video")
    import pathlib
    if not pathlib.Path(it["file"]).exists():
        p.append(f"file not found: {it['file']}")
    return p


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add")
    add.add_argument("--id", required=True)
    add.add_argument("--file", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--description", required=True)
    add.add_argument("--tags", default="")
    add.add_argument("--hashtags", default="")
    add.add_argument("--publish-at", default="")
    sub.add_parser("list")
    sub.add_parser("validate")
    ap_ = sub.add_parser("approve")
    ap_.add_argument("id", nargs="?")
    ap_.add_argument("--all", action="store_true")
    rj = sub.add_parser("reject")
    rj.add_argument("id")
    a = ap.parse_args()
    q = load()
    items = q["items"]

    if a.cmd == "add":
        desc = a.description.strip()
        if a.hashtags and a.hashtags not in desc:
            desc += "\n\n" + a.hashtags
        if "#shorts" not in desc.lower():
            desc += " #Shorts"
        it = {"id": a.id, "file": a.file, "title": a.title, "description": desc,
              "tags": [t.strip() for t in a.tags.split(",") if t.strip()],
              "publish_at": a.publish_at, "privacy": load_config()["upload"]["default_privacy"],
              "status": "pending_approval"}
        items[:] = [i for i in items if i["id"] != a.id] + [it]
        save(q)
        pr = problems(it)
        print(f"queued {a.id}" + (f"  PROBLEMS: {pr}" if pr else ""))
    elif a.cmd == "list":
        for i in items:
            print(f"{i['status']:17} {i['id']:28} {i['title']}" + (f"  -> {i['url']}" if i.get("url") else ""))
    elif a.cmd == "validate":
        bad = 0
        for i in items:
            if i["status"] == "pending_approval":
                pr = problems(i)
                bad += bool([x for x in pr if "warning" not in x])
                print(f"{i['id']}: " + ("OK" if not pr else "; ".join(pr)))
        sys.exit(1 if bad else 0)
    elif a.cmd == "approve":
        n = 0
        for i in items:
            if (a.all or i["id"] == a.id) and i["status"] == "pending_approval":
                if [x for x in problems(i) if "warning" not in x]:
                    print(f"skip {i['id']}: fails validation")
                    continue
                i["status"] = "approved"
                n += 1
        save(q)
        print(f"approved {n}")
    elif a.cmd == "reject":
        for i in items:
            if i["id"] == a.id:
                i["status"] = "rejected"
        save(q)


if __name__ == "__main__":
    main()
