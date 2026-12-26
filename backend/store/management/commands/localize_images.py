import csv
from pathlib import Path
from urllib.request import Request, urlopen
from django.conf import settings
from django.core.management.base import BaseCommand
from store.models import Product

DIR = Path(settings.BASE_DIR) / "store" / "static" / "store" / "products"
TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
LIMIT = 2 * 1024 * 1024

def download(url):
    with urlopen(Request(url, headers={"User-Agent": "NexoraPortfolio/1.0"}), timeout=30) as r:
        return r.headers.get_content_type(), r.read(LIMIT + 1)

class Command(BaseCommand):
    help = "Save product photos locally and write the image manifest"
    def handle(self, *args, **kwargs):
        DIR.mkdir(parents=True, exist_ok=True)
        rows = []
        for p in Product.objects.filter(is_active=True).order_by("pk"):
            source = p.source_url or (p.image_url if p.image_url.startswith("https://") else "")
            file = ""
            if source:
                try:
                    found = list(DIR.glob(f"{p.pk}.*"))
                    if found:
                        file = found[0].name
                    else:
                        kind, data = download(source)
                        if kind in TYPES and len(data) <= LIMIT:
                            file = f"{p.pk}.{TYPES[kind]}"
                            (DIR / file).write_bytes(data)
                except Exception as e:
                    self.stdout.write(f"FAILED {p.name}: {e}")
                p.source_url = source
                p.image_url = f"/static/store/products/{file}" if file else source
                p.save(update_fields=["source_url", "image_url"])
            rows.append([f"NX-{p.pk:05d}", p.name, file, source])
        out = Path(settings.BASE_DIR) / "docs"
        out.mkdir(exist_ok=True)
        with (out / "LOCAL_IMAGES.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["sku", "product", "file", "source"]); w.writerows(rows)
        self.stdout.write(f"{sum(bool(r[2]) for r in rows)} of {len(rows)} photos stored locally")
