#!/usr/bin/env python3
"""Michael's public-domain footage library: one store of films to pick from for every video.

Usage:
  footage_library.py LIB wikidata     films Wikidata marks public domain (with a reason) that have an archive.org copy
  footage_library.py LIB wikipedia    Wikipedia's "List of films in the public domain in the United States"
  footage_library.py LIB fedflix      US government films (FedFlix collection; federal works are public domain by law)
  footage_library.py LIB strips       24-frame sheets (8 x 3 at 160 x 120) for films that lack one, from archive.org's
                                      own frame thumbnails; ONLY=nongov or ONLY=<word> limits which films

LIB/library.json holds one entry per archive.org item: id (archive.org identifier), title, year, country, genres,
source, why (why it is public domain in the US), page, seconds, and strip (LIB/strips/<n>.jpg once made).

What counts as public domain in the US here, and nothing else:
  - published 1930 or earlier (published more than 95 years ago);
  - copyright not renewed, no copyright notice, or a defective notice (stated by Wikidata or Wikipedia);
  - a work of the US federal government.
Prelinger Archives items are excluded (Michael, 2026-12-08). Foreign films count only through one of the reasons
above: copyright restored by the 1994 URAA makes most foreign films after 1930 unsafe.

Requests to archive.org are polite: a descriptive User-Agent, at most 4 at a time, and 429/5xx are retried after the
Retry-After time.
"""
import html
import os
import io
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

UA = "AUM-footage-library/1.0 (python-urllib; Claude Code agent, claude-opus-5-5; personal public-domain footage research)"
US_REASONS = {"copyright not renewed": "Copyright not renewed",
              "no copyright due to missing copyright notice": "Published without a copyright notice",
              "no copyright due to error in copyright notice": "Defective copyright notice",
              "work of the federal government of the United States": "US federal government work"}
PRELINGER = re.compile(r"prelinger", re.I)


def fetch(url, data=None, headers=None, tries=5):
    wait = 5
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(int(e.headers.get("Retry-After") or wait)); wait *= 2; continue
            raise
        except Exception:  # noqa: BLE001
            time.sleep(wait); wait *= 2
    raise RuntimeError(url)


def load(lib):
    p = lib / "library.json"
    return {f["id"]: f for f in json.loads(p.read_text())} if p.exists() else {}


def save(lib, films):
    (lib / "library.json").write_text(json.dumps(sorted(films.values(), key=lambda f: (f.get("year") or 9999, f["title"])), indent=1))


def add(films, f):
    if PRELINGER.search(f["id"]) or f["id"] in films and films[f["id"]].get("why"):
        return False
    old = films.get(f["id"], {})
    films[f["id"]] = {**old, **f, "n": old.get("n", max([x.get("n", 0) for x in films.values()], default=0) + 1)}
    return True


def wikidata(lib, films):
    q = """
SELECT ?film ?filmLabel ?ia (SAMPLE(?why) AS ?w) (MIN(YEAR(?date)) AS ?y)
       (GROUP_CONCAT(DISTINCT ?gl; separator="|") AS ?genres) (GROUP_CONCAT(DISTINCT ?cl; separator="|") AS ?countries) WHERE {
  ?film wdt:P31/wdt:P279* wd:Q11424; wdt:P724 ?ia.
  ?film p:P6216 ?st. ?st ps:P6216 wd:Q19652; pq:P459 ?wq. ?wq rdfs:label ?why. FILTER(LANG(?why) = "en")
  OPTIONAL { ?film wdt:P577 ?date. }
  OPTIONAL { ?film wdt:P136 ?g. ?g rdfs:label ?gl. FILTER(LANG(?gl) = "en") }
  OPTIONAL { ?film wdt:P495 ?c. ?c rdfs:label ?cl. FILTER(LANG(?cl) = "en") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
} GROUP BY ?film ?filmLabel ?ia"""
    r = json.loads(fetch("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q}),
                         headers={"Accept": "application/sparql-results+json"}))["results"]["bindings"]
    n = 0
    for b in r:
        why, y = b["w"]["value"], int(b["y"]["value"]) if "y" in b else None
        if why in US_REASONS:
            reason = US_REASONS[why]
        elif y and y <= 1930:
            reason = f"Published {y}, more than 95 years ago"
        else:
            continue
        n += add(films, dict(id=b["ia"]["value"], title=b["filmLabel"]["value"], year=y,
                             country=b["countries"]["value"].split("|")[0] if b["countries"]["value"] else "",
                             genres=[g for g in b["genres"]["value"].split("|") if g], source="Wikidata " + b["film"]["value"].rsplit("/", 1)[1],
                             why=reason, page="https://archive.org/details/" + b["ia"]["value"]))
    print("wikidata:", len(r), "rows,", n, "added")


def wikipedia(lib, films):
    t = json.loads(fetch("https://en.wikipedia.org/w/api.php?action=parse&page=List_of_films_in_the_public_domain_in_the_United_States"
                         "&prop=text&format=json&formatversion=2"))["parse"]["text"]
    clean = lambda c: re.sub(r"\[[^\]]*\]", "", re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", "", c)))).strip()
    n = 0
    for tb in re.findall(r'<table class="wikitable.*?</table>', t, re.S):
        for tr in re.findall(r"<tr>(.*?)</tr>", tb, re.S):
            c = [clean(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if len(c) < 6 or not c[1].isdigit() or not c[5] or "missing" in c[5].lower():
                continue
            title, year, reason = c[0], int(c[1]), c[5]
            q = f'title:("{title}") AND mediatype:movies AND (year:{year} OR date:{year}*)'
            docs = json.loads(fetch("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
                {"q": q, "fl[]": ["identifier", "title", "downloads"], "sort[]": "downloads desc", "rows": 5, "output": "json"}, doseq=True)))["response"]["docs"]
            docs = [d for d in docs if title.lower() in str(d.get("title", "")).lower() and not PRELINGER.search(d["identifier"])]
            if docs:
                n += add(films, dict(id=docs[0]["identifier"], title=title, year=year, country="United States", genres=[],
                                     source="Wikipedia list of US public-domain films", why=reason + f" ({c[3]})",
                                     page="https://archive.org/details/" + docs[0]["identifier"]))
            time.sleep(1)
    print("wikipedia:", n, "added")


def fedflix(lib, films):
    n, cursor = 0, None
    while True:
        p = {"q": "collection:FedFlix AND mediatype:movies", "fields": "identifier,title,year,subject", "count": 1000}
        if cursor:
            p["cursor"] = cursor
        r = json.loads(fetch("https://archive.org/services/search/v1/scrape?" + urllib.parse.urlencode(p)))
        for d in r.get("items", []):
            if PRELINGER.search(d["identifier"]):
                continue
            subj = d.get("subject", []); subj = subj if isinstance(subj, list) else [subj]
            y = str(d.get("year", ""))[:4]
            n += add(films, dict(id=d["identifier"], title=str(d.get("title", "")), year=int(y) if y.isdigit() else None,
                                 country="United States", genres=[str(x) for x in subj][:6], source="FedFlix (US government films)",
                                 why="US federal government work", page="https://archive.org/details/" + d["identifier"]))
        cursor = r.get("cursor")
        if not cursor:
            break
        time.sleep(1)
    print("fedflix:", n, "added", flush=True)


def video_frames(lib, f, v):
    """24 frames cut from a small preview file, which is deleted afterwards."""
    tmp = lib / "tmp" / (re.sub(r"\W", "_", f["id"]) + ".mp4"); tmp.parent.mkdir(exist_ok=True)
    tmp.write_bytes(fetch(f"https://archive.org/download/{f['id']}/{urllib.parse.quote(v['name'])}"))
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(tmp)],
                                   capture_output=True, text=True, timeout=60).stdout.strip() or 0)
        f["seconds"] = f.get("seconds") or round(dur)
        out = []
        for i in range(24):
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{dur * (i + 0.5) / 24:.2f}", "-i", str(tmp), "-frames:v", "1",
                                "-vf", "scale=320:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"], capture_output=True, timeout=60)
            if r.stdout:
                out.append(Image.open(io.BytesIO(r.stdout)))
        return out
    finally:
        tmp.unlink(missing_ok=True)


def one_strip(lib, f):
    try:
        md = json.loads(fetch(f"https://archive.org/metadata/{f['id']}"))
        files = md.get("files", [])
        vids = [x for x in files if x["name"].lower().endswith((".mp4", ".ogv", ".mpeg", ".avi", ".mov", ".mkv"))]
        th = sorted(x["name"] for x in files if ".thumbs/" in x["name"] and x["name"].lower().endswith(".jpg"))
        f["seconds"] = round(max([float(x.get("length", 0) or 0) for x in vids], default=0))
        f["video"] = max(vids, key=lambda x: int(x.get("size", 0)))["name"] if vids else None
        small = [x for x in vids if x["name"].lower().endswith(".mp4") and 0 < int(x.get("size", 0)) < 80_000_000]
        if len(th) >= 12:
            pick = [th[round(i * (len(th) - 1) / 23)] for i in range(24)] if len(th) > 24 else th
            frames = (Image.open(io.BytesIO(fetch(f"https://archive.org/download/{f['id']}/{urllib.parse.quote(n)}"))) for n in pick)
        elif small:
            frames = video_frames(lib, f, min(small, key=lambda x: int(x["size"])))
        else:
            f["strip"] = None; return f
        sheet = Image.new("RGB", (8 * 160, 3 * 120), (12, 12, 12))
        pick = []
        for i, im in enumerate(frames):
            pick.append(i); im = im.convert("RGB")
            s = max(160 / im.width, 120 / im.height); im = im.resize((round(im.width * s), round(im.height * s)))
            im = im.crop(((im.width - 160) // 2, (im.height - 120) // 2, (im.width - 160) // 2 + 160, (im.height - 120) // 2 + 120))
            sheet.paste(im, ((i % 8) * 160, (i // 8) * 120))
            time.sleep(0.1)
        out = lib / "strips" / f"{f['n']:05d}.jpg"
        sheet.save(out, quality=78); f["strip"] = out.name; f["frames"] = len(pick)
    except Exception as e:  # noqa: BLE001
        print("skip", f["id"], e, file=sys.stderr); f["strip"] = None
    return f


def strips(lib, films):
    (lib / "strips").mkdir(exist_ok=True)
    match = os.environ.get("ONLY", "")  # e.g. ONLY=nongov, or ONLY=highway (word in title/subjects of government films)
    todo = [f for f in films.values() if "strip" not in f and (
        not match or (match == "nongov" and "government" not in f["why"])
        or (match != "nongov" and match.lower() in (f["title"] + " " + " ".join(f.get("genres", []))).lower()))]
    print(len(todo), "to do", flush=True)
    with ThreadPoolExecutor(4) as ex:
        for i, f in enumerate(ex.map(lambda f: one_strip(lib, f), todo), 1):
            films[f["id"]] = f
            if i % 20 == 0:
                save(lib, films); print(i, "done", flush=True)
    save(lib, films)


def main():
    lib = Path(sys.argv[1]); lib.mkdir(parents=True, exist_ok=True)
    films = load(lib)
    for cmd in sys.argv[2:]:
        try:
            {"wikidata": wikidata, "wikipedia": wikipedia, "fedflix": fedflix, "strips": strips}[cmd](lib, films)
        except Exception as e:  # noqa: BLE001
            print(cmd, "failed:", e, flush=True)
        save(lib, films)
    print(len(films), "films in the library;", sum(1 for f in films.values() if f.get("strip")), "with sheets")


if __name__ == "__main__":
    main()
