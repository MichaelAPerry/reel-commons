# Reel Commons

A browser for public-domain footage. It is the catalogue I pick from for the videos on my channel, The File Format:
films that are public domain in the US, each with the reason, shown as 24 frames from start to finish.

Browse it at https://michaelperry.org/reel-commons/

## What counts

Only films that are public domain in the US for one of these reasons:

- published in 1930 or earlier (more than 95 years ago);
- a US copyright that lapsed: published without a notice, with a defective notice, or never renewed
  (as stated by Wikidata or Wikipedia's "List of films in the public domain in the United States");
- made by the US federal government (the FedFlix collection on archive.org).

Left out on purpose:

- Prelinger Archives. Many of its films are not public domain, and Prelinger says so itself.
- Foreign films made after 1930. The 1994 Uruguay Round Agreements Act restored US copyright on most of them,
  Soviet films included.

Uploads sometimes add modern title cards, logos or a new score. Those are not public domain; cut them out.

## How it is built

```
tools/footage_library.py LIB wikidata       # films Wikidata marks public domain, with an archive.org copy
tools/footage_library.py LIB wikipedia      # Wikipedia's list of lapsed US films
tools/footage_library.py LIB fedflix        # US government films
ONLY=nongov tools/footage_library.py LIB strips   # 24-frame sheets for the non-government films
tools/build_site.py LIB                     # dist/reel-commons/: the page, catalogue.json, s/*.webp
```

`LIB` is the data folder (`~/footage-library`: `library.json` and `strips/`). Sheets for the films made before 1931 and the
lapsed ones come from archive.org's own frame thumbnails, or from a small preview file for short films, and are
hosted with the page. The government films have no hosted sheets: the page loads their frames straight from
archive.org when they scroll into view. Requests to
archive.org name this tool, run four at a time and wait when asked to.

Picks are saved per project by `site/picks.php`. Anyone can read them; saving needs the private key, whose hash is
written to `data/key.php` at build time and never committed. Open the page once as `/reel-commons/#key=...` on a device
to save from it.

`tools/morph.py` renders the "morph" look used in the videos: each frame over a fading echo of the earlier ones,
drifting slightly inward, with the music setting how long the echo lasts.

## Licence

The code is MIT-licensed (see LICENSE). The films are public domain; the frames shown come from archive.org.
