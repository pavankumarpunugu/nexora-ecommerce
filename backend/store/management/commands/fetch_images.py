import csv, json, re, time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from django.core.management.base import BaseCommand
from django.utils.html import strip_tags
from django.utils.text import slugify
from store import catalog

AGENT = {"User-Agent": "NexoraPortfolio/1.0 (student project)"}

def get(url):
    return urlopen(Request(url, headers=AGENT), timeout=30).read()

def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())

def find(name):
    query = urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": name, "gsrnamespace": 6,
        "gsrlimit": 20, "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": 800})
    pages = json.loads(get("https://commons.wikimedia.org/w/api.php?" + query)).get("query", {}).get("pages", {})
    for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
        info = page["imageinfo"][0]
        meta = info.get("extmetadata", {})
        licence = meta.get("LicenseShortName", {}).get("value", "")
        # the file title must contain the exact product words, in order
        title = " " + " ".join(words(page["title"])) + " "
        if (info["mime"] == "image/jpeg" and f" {' '.join(words(name))} " in title
                and licence.lower().startswith(("cc0", "cc by", "public domain"))
                and not any(x in licence.lower() for x in ("nc", "nd"))):
            return info, strip_tags(meta.get("Artist", {}).get("value", "Unknown")).strip(), licence

class Command(BaseCommand):
    help = "Download freely licensed product photos from Wikimedia Commons"
    def handle(self, *args, **kwargs):
        catalog.DIR.mkdir(parents=True, exist_ok=True)
        rows = {r["sku"]: r for r in catalog.manifest() if (catalog.DIR / r["file"]).exists()}
        for _, _, name, _ in catalog.items():
            sku = slugify(name)
            if sku in rows: continue
            try:
                found = find(name)
                if not found:
                    self.stdout.write(f"NO MATCH  {name}"); continue
                info, author, licence = found
                (catalog.DIR / f"{sku}.jpg").write_bytes(get(info["thumburl"]))
                rows[sku] = dict(zip(catalog.FIELDS, [sku, name, f"{sku}.jpg", info["descriptionurl"], author, licence]))
                self.stdout.write(f"SAVED     {name}")
            except Exception as e:
                self.stdout.write(f"FAILED    {name}: {e}")
            time.sleep(1)
        with catalog.MANIFEST.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, catalog.FIELDS); w.writeheader(); w.writerows(rows.values())
        self.stdout.write(f"{len(rows)} of {len(catalog.items())} products have photos")
