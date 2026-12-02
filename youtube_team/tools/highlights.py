#!/usr/bin/env python3
"""Video Editor: find highlight moments in a long video and cut 30-45s vertical Shorts.

  highlights.py VIDEO [--subs FILE.srt|vtt] [--count 5] [--min 30] [--max 45] [--dry-run]

Scoring per second = audio energy + scene-change density + hook words in the transcript
(if --subs given) + a bonus when the opening 3 seconds are strong. Clips never overlap.
Use only on videos you own or have rights to.
"""
import argparse
import array
import json
import math
import pathlib
import re
import statistics
import subprocess
import sys

from common import HANDOFF, SHORTS, load_config, write_json, today

HOOK_WORDS = re.compile(r"\b(secret|mistake|never|stop|biggest|best|worst|trick|hack|why|how|first|finally|"
                        r"important|warning|surprising|nobody|truth|\d+)\b", re.I)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)], text=True)
    return float(r.stdout.strip())


def audio_energy(path, dur):
    """Per-second RMS from 8 kHz mono PCM."""
    r = run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
    pcm = array.array("h")
    pcm.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
    out = []
    for s in range(int(dur)):
        seg = pcm[s * 8000:(s + 1) * 8000]
        out.append(math.sqrt(sum(x * x for x in seg) / len(seg)) if seg else 0.0)
    return out


def scene_cuts(path):
    r = run(["ffmpeg", "-v", "info", "-i", str(path), "-an", "-vf", "select='gt(scene,0.3)',showinfo", "-f", "null", "-"], text=True)
    return [float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]


def parse_subs(path):
    """Return [(start, end, text)] from .srt or .vtt."""
    txt = pathlib.Path(path).read_text(encoding="utf-8", errors="ignore")
    cues = []
    for m in re.finditer(r"(\d+):(\d\d):(\d\d)[.,](\d+)\s*-->\s*(\d+):(\d\d):(\d\d)[.,](\d+)[^\n]*\n(.*?)(?:\n\n|\Z)", txt, re.S):
        g = m.groups()
        a = int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) + int(g[3]) / 10 ** len(g[3])
        b = int(g[4]) * 3600 + int(g[5]) * 60 + int(g[6]) + int(g[7]) / 10 ** len(g[7])
        cues.append((a, b, re.sub(r"<[^>]+>|\s+", " ", g[8]).strip()))
    return cues


def text_in(cues, a, b):
    return " ".join(t for s, e, t in cues if e > a and s < b).strip()


def z(xs):
    if len(xs) < 2:
        return [0.0] * len(xs)
    mu, sd = statistics.mean(xs), statistics.pstdev(xs) or 1.0
    return [(x - mu) / sd for x in xs]


def per_second_scores(dur, rms, cuts, cues):
    n = int(dur)
    cut_density = [0.0] * n
    for c in cuts:
        for k in range(max(0, int(c) - 2), min(n, int(c) + 3)):
            cut_density[k] += 1
    hook = [0.0] * n
    for s, e, t in cues:
        w = len(HOOK_WORDS.findall(t))
        for k in range(int(s), min(n, int(e) + 1)):
            hook[k] += w
    zr, zc, zh = z(rms[:n]), z(cut_density), z(hook)
    return [zr[i] + 0.5 * zc[i] + (0.8 * zh[i] if cues else 0) for i in range(n)], rms[:n]


def pick(scores, rms, cuts, lo, hi, count):
    n = len(scores)
    noise = statistics.median(rms) * 0.5 if rms else 0
    cands = []
    for L in range(lo, hi + 1, 5):
        for s in range(0, n - L + 1, 2):
            win = scores[s:s + L]
            silent = sum(1 for r in rms[s:s + L] if r < noise) / L
            opening = statistics.mean(scores[s:s + 3])
            val = statistics.mean(win) + 0.6 * opening - 1.5 * silent
            cands.append((val, s, L))
    cands.sort(reverse=True)
    chosen = []
    for val, s, L in cands:
        if any(s < c[1] + c[2] + 5 and c[1] < s + L + 5 for c in chosen):
            continue
        near = [c for c in cuts if s - 3 <= c <= s]  # snap start to a nearby scene cut
        if near:
            s = max(0, int(min(near, key=lambda c: abs(c - s))))
        chosen.append((val, s, L))
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda c: c[1])


VF = ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg];"
      "[b]scale=1080:1920:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")


def cut(src, start, length, out):
    r = run(["ffmpeg", "-y", "-v", "error", "-ss", str(start), "-t", str(length), "-i", str(src), "-filter_complex", VF,
             "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
             "-movflags", "+faststart", str(out)], text=False)
    if r.returncode:
        sys.exit(r.stderr.decode())


def main():
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--subs")
    ap.add_argument("--count", type=int, default=cfg["shorts_per_source"])
    ap.add_argument("--min", type=int, default=cfg["short_length"]["min"])
    ap.add_argument("--max", type=int, default=cfg["short_length"]["max"])
    ap.add_argument("--dry-run", action="store_true", help="only report picks, don't render")
    a = ap.parse_args()
    src = pathlib.Path(a.video)
    dur = duration(src)
    if dur < a.min:
        sys.exit(f"Video is {dur:.0f}s, shorter than --min {a.min}s.")
    cues = parse_subs(a.subs) if a.subs else []
    scores, rms = per_second_scores(dur, audio_energy(src, dur), scene_cuts(src), cues)
    cuts = scene_cuts(src)
    picks = pick(scores, rms, cuts, a.min, a.max, a.count)
    outdir = SHORTS / src.stem
    clips = []
    for i, (val, s, L) in enumerate(picks, 1):
        out = outdir / f"{src.stem}_short{i:02d}.mp4"
        if not a.dry_run:
            outdir.mkdir(parents=True, exist_ok=True)
            cut(src, s, L, out)
        clips.append({"id": f"{src.stem}_short{i:02d}", "file": str(out), "source": str(src), "start": s, "end": s + L,
                      "length_s": L, "score": round(val, 2), "transcript": text_in(cues, s, s + L)[:600],
                      "summary": ""})  # editor agent fills `summary` after watching the clip
        print(f"short {i}: {s // 60}:{s % 60:02d}-{(s + L) // 60}:{(s + L) % 60:02d} ({L}s) score {val:.2f}")
    manifest = {"created": today(), "source": str(src), "clips": clips}
    if not a.dry_run:
        write_json(outdir / "manifest.json", manifest)
        write_json(HANDOFF / "editor_to_optimizer.json", manifest)
        print(f"Wrote {outdir}/manifest.json and handoff/editor_to_optimizer.json")


if __name__ == "__main__":
    main()
