#!/usr/bin/env python3
"""Build the public page into dist/reel-commons/ from the library.

Usage: build_site.py LIB [DIST]   (DIST defaults to dist/footage next to this repo)

Writes index.html and picks.php (from site/), catalogue.json (every film on the page: those with a hosted sheet, and
the government films, whose frames the page loads from archive.org), s/<n>.webp sheets, and data/.htaccess closing data/ to the web. data/key.php (the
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
AGENCY = {"national archives": "National Archives", "archives.gov": "National Archives", "dod.gov": "Defense",
          "defenseimagery.mil": "Defense", "hhs.gov": "Health and Human Services", "msha.gov": "Mine Safety",
          "ntis.gov": "NTIS", "usda.gov": "Agriculture", "fdr.gov": "FDR Library", "fhwa.dot.gov": "Highways",
          "fjc.gov": "Courts", "uscourts.gov": "Courts", "faa.gov": "Aviation", "faaproductionstudios.com": "Aviation",
          "nifc.gov": "Wildland Fire", "usfa.dhs.gov": "Fire Administration", "fws.gov": "Fish and Wildlife",
          "nasa.gov": "NASA", "noaa.gov": "Weather and Oceans", "nps.gov": "National Parks", "va.gov": "Veterans",
          "epa.gov": "Environment", "energy.gov": "Energy", "doe.gov": "Energy", "usgs.gov": "Geological Survey",
          "army.mil": "Defense", "navy.mil": "Defense", "af.mil": "Defense", "cdc.gov": "Health and Human Services"}
def genres(f):
    if "government" in f["why"]:
        return None
    out = []
    for g in f.get("genres") or []:
        g = g.replace(" film", "").replace("live-action/animated", "animated").strip()
        if g and g not in ("silent", "short", "black-and-white") and g not in out:
            out.append(g[:1].upper() + g[1:])
    return out[:4] or None
def agency(f):
    if "government" not in f["why"]:
        return None
    for g in f.get("genres") or []:
        a = AGENCY.get(str(g).lower().strip())
        if a and a != "National Archives":
            return a
    return "National Archives" if any(str(g).lower().strip() in ("national archives", "archives.gov") for g in f.get("genres") or []) else "Other agencies"
def src(w):
    return "b" if "95 years" in w else "g" if "government" in w else "l"
def short(f):
    d = dict(i=f["id"], t=f["title"], y=f.get("year"), c=None if "government" in f["why"] else (f.get("country") or None),
             g=genres(f), a=agency(f), r=src(f["why"]), w=f["why"], s=f.get("seconds") if 0 < (f.get("seconds") or 0) < 6 * 3600 else None,
             n=f["strip"][:-4] if f.get("strip") else None)
    return {k: v for k, v in d.items() if v}
cat = [short(f) for f in films if f.get("strip") or "government" in f["why"]]
(dist / "catalogue.json").write_text(json.dumps(cat, separators=(",", ":"), ensure_ascii=False))
for old in ("films.json", "gov.json"):
    (dist / old).unlink(missing_ok=True)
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
print(len(cat), "films in the catalogue;", len(new), "new sheets")
