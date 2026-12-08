#!/usr/bin/env python3
"""Build the public page into dist/reel-commons/ from the library.

Usage: build_site.py LIB [DIST]   (DIST defaults to dist/footage next to this repo)

Writes index.html and picks.php (from site/), films.json (films with a sheet), gov.json (government films without
one, loaded only when asked for), s/<n>.webp sheets, and data/.htaccess closing data/ to the web. data/key.php (the
SHA-256 of the private key in ~/.config/michaelperry/reel-commons-key) is written here too; it is never committed
(dist/ is ignored). Prints which sheet files are new, so a deploy uploads only those.
"""
import hashlib, json, shutil, sys
from pathlib import Path
from PIL import Image

repo = Path(__file__).resolve().parent.parent
lib = Path(sys.argv[1]); dist = Path(sys.argv[2]) if len(sys.argv) > 2 else repo / "dist" / "reel-commons"
(dist / "s").mkdir(parents=True, exist_ok=True); (dist / "data").mkdir(exist_ok=True)
films = json.loads((lib / "library.json").read_text())
short = lambda f: {k: v for k, v in dict(i=f["id"], t=f["title"], y=f.get("year"), c=f.get("country") or None,
                                          g=f.get("genres") or None, w=f["why"], s=f.get("seconds") or None,
                                          f=f.get("frames"), n=f["strip"][:-4] if f.get("strip") else None).items() if v}
with_sheet = [short(f) for f in films if f.get("strip")]
gov = [short(f) for f in films if not f.get("strip") and "government" in f["why"]]
(dist / "films.json").write_text(json.dumps(with_sheet, separators=(",", ":"), ensure_ascii=False))
(dist / "gov.json").write_text(json.dumps(gov, separators=(",", ":"), ensure_ascii=False))
new = []
for f in films:
    if f.get("strip"):
        out = dist / "s" / (f["strip"][:-4] + ".webp")
        if not out.exists():
            Image.open(lib / "strips" / f["strip"]).save(out, "WEBP", quality=70, method=6); new.append(out.name)
for name in ("index.html", "picks.php"):
    shutil.copy(repo / "site" / name, dist / name)
(dist / "data" / ".htaccess").write_text("Require all denied\n<IfModule !mod_authz_core.c>\nDeny from all\n</IfModule>\n")
keyf = Path.home() / ".config/michaelperry/reel-commons-key"
if keyf.exists():
    sha = hashlib.sha256(keyf.read_text().strip().encode()).hexdigest()
    (dist / "data" / "key.php").write_text(f"<?php define('FOOTAGE_KEY_SHA256', '{sha}');\n")
print(len(with_sheet), "with sheets,", len(gov), "government without;", len(new), "new sheets")
