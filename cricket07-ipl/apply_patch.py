#!/usr/bin/env python3
"""Apply an IPL patch pack onto your own Cricket 07 folder, then load that folder in cricket07-browser.

  apply_patch.py <game_folder> <patch_pack_folder> [--out DIR] [--dry-run]

Every file under the patch pack overwrites (or adds) the file at the same relative path in a COPY of the
game folder (default: <game_folder>_ipl). The original is never modified. Originals that get replaced are
checksummed in ipl_patch_report.json so you can see exactly what changed.
Paths match case-insensitively, since the game is Windows software.
"""
import argparse, hashlib, json, os, shutil, sys

def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

def index(root):
    return {os.path.relpath(os.path.join(d, f), root).replace("\\", "/").lower():
            os.path.relpath(os.path.join(d, f), root)
            for d, _, fs in os.walk(root) for f in fs}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("game"); ap.add_argument("pack")
    ap.add_argument("--out"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not os.path.isdir(a.game) or not os.path.isdir(a.pack):
        sys.exit("game folder and patch pack must both be directories")
    out = a.out or a.game.rstrip("/\\") + "_ipl"
    if os.path.exists(out):
        sys.exit(f"{out} already exists; remove it or pass --out")
    pack = {k: v for k, v in index(a.pack).items() if k not in ("readme.md", "readme.txt", ".gitkeep")}
    if not pack:
        sys.exit("patch pack is empty: put the patch files in patch_pack/ using game-relative paths")
    game = index(a.game)
    report = {"replaced": [], "added": []}
    for key, rel in sorted(pack.items()):
        target = game.get(key)
        src = os.path.join(a.pack, rel)
        if target:
            report["replaced"].append({"path": target, "original_md5": md5(os.path.join(a.game, target)), "patch_md5": md5(src)})
        else:
            report["added"].append({"path": rel, "patch_md5": md5(src)})
    print(f"{len(report['replaced'])} files replaced, {len(report['added'])} added")
    if a.dry_run:
        return
    shutil.copytree(a.game, out)
    for e in report["replaced"] + report["added"]:
        dest = os.path.join(out, e["path"])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(os.path.join(a.pack, pack[e["path"].lower()]), dest)
    with open(os.path.join(out, "ipl_patch_report.json"), "w") as f:
        json.dump(report, f, indent=1)
    print(f"Patched copy: {out}\nNow open cricket07-browser and pick that folder (use the reset option if you loaded one before).")

if __name__ == "__main__":
    main()
