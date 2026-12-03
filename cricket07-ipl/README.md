# Cricket 07 IPL patch kit

Tooling for putting an IPL patch on top of [cricket07-browser](https://github.com/Dhaiwat10/cricket07-browser).
That project ships no game files, so an IPL patch has to be applied to **your own copy** of Cricket 07.

## What is and isn't here

- `apply_patch.py` copies your game folder and overlays a patch pack onto the copy. It never touches the original and writes a checksum report.
- `tools/ea_assets.py` (from cricket07-browser, MIT) lists, extracts and converts the game's BIG archives, RefPack data and FSH textures. Use it to find which files hold team names, kits and logos.
- `ipl_teams.json` has the 10 franchises with their colors, for building kits and logos.
- `patch_pack/` is empty. Put an IPL mod's files there, using the same relative paths as the game folder.

I did not write the IPL content (kits, logos, squads). It needs artwork and the game's file formats, and I had no game files to test against. Squads are left out on purpose, since they change every season.

## Use

```bash
python3 apply_patch.py /path/to/Cricket07 patch_pack      # --dry-run to preview
cd cricket07-browser && python3 web/serve.py              # then pick /path/to/Cricket07_ipl
```

If you loaded a folder before, reset the browser's stored game files first so the patched copy is copied in.

## Making your own patch

```bash
python3 tools/ea_assets.py list <archive.big>
python3 tools/ea_assets.py extract <archive.big> out --recursive
python3 tools/ea_assets.py fsh2png out png     # view the textures
```

Edit what you find, then put the changed files in `patch_pack/`.
