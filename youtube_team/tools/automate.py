#!/usr/bin/env python3
"""Unattended pipeline run (schedule this): research -> channel report -> cut Shorts from NEW source videos -> standup.

  automate.py            # everything that needs no creative judgement
  automate.py --no-clips # skip the video step
The creative steps (titles, descriptions, upload) stay with the youtube-optimizer agent and need YOUR approval.
Config: set "source_dir" in config.json to a folder of your own long videos; new files are cut once.
"""
import argparse
import datetime as dt
import pathlib
import subprocess
import sys

from common import DATA, ROOT, load_config, read_json, write_json

TOOLS = pathlib.Path(__file__).parent
LOG = DATA / "logs"
LOG.mkdir(parents=True, exist_ok=True)
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


def step(name, *args):
    r = subprocess.run([sys.executable, str(TOOLS / args[0]), *args[1:]], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=TOOLS)
    ok = r.returncode == 0
    with open(LOG / f"{dt.date.today()}.log", "a", encoding="utf-8") as f:
        f.write(f"\n=== {dt.datetime.now():%H:%M:%S} {name} -> {'ok' if ok else 'FAILED'}\n{r.stdout}\n{r.stderr}\n")
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {(r.stderr or r.stdout).strip().splitlines()[-1:]}"))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-clips", action="store_true")
    a = ap.parse_args()
    cfg = load_config()
    step("analyst: scrape niche", "research.py", "scrape") and step("analyst: analyze hooks", "research.py", "analyze")
    if cfg.get("channel_id"):
        step("analyst: channel snapshot", "analytics.py", "fetch") and step("analyst: dashboard + report", "analytics.py", "build")
    if not a.no_clips and cfg.get("source_dir"):
        done_path = DATA / "processed.json"
        done = set(read_json(done_path, []))
        for f in sorted(pathlib.Path(cfg["source_dir"]).glob("*")):
            if f.suffix.lower() in VIDEO_EXT and str(f) not in done:
                subs = next((str(s) for s in (f.with_suffix(".srt"), f.with_suffix(".vtt")) if s.exists()), None)
                if step(f"editor: cut Shorts from {f.name}", "highlights.py", str(f), *(["--subs", subs] if subs else [])):
                    done.add(str(f))
                    write_json(done_path, sorted(done))
    step("standup page", "standup.py")


if __name__ == "__main__":
    main()
