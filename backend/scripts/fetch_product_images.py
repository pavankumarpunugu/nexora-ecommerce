"""Fill missing product photos from Pexels. Usage: PEXELS_API_KEY=... python scripts/fetch_product_images.py"""
import csv, io, json, os, sys, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = Path(__file__).resolve().parent.parent
FIELDS = "sku,product_name,brand,folder,filename,source,attribution,license,status".split(",")
MANIFEST = BASE / "docs" / "IMAGE_MANIFEST.csv"
ASSETS = BASE / "static" / "assets" / "products"

def get(url, key=None):
    headers = {"User-Agent": "NexoraPortfolio/1.0"}
    if key: headers["Authorization"] = key
    with urlopen(Request(url, headers=headers), timeout=30) as r:
        return r.read(15 * 1024 * 1024)

def search(query, key):
    url = "https://api.pexels.com/v1/search?" + urlencode({"query": query, "per_page": 1})
    photos = json.loads(get(url, key)).get("photos", [])
    return photos[0] if photos else None

def save(data, path):
    from PIL import Image, ImageOps
    path.parent.mkdir(parents=True, exist_ok=True)
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    image.thumbnail((1200, 900))
    image.save(path, "JPEG", quality=85, optimize=True)

def run(key):
    from django.utils.text import slugify
    from store import catalog
    from store.models import Product
    old = {}
    if MANIFEST.exists():
        with MANIFEST.open(newline="", encoding="utf-8") as f:
            old = {r["sku"]: r for r in csv.DictReader(f)}
    demo = {row[2] for row in catalog.items()}
    rows = []
    for p in Product.objects.select_related("brand", "category").order_by("pk"):
        sku, brand = f"NX-{p.pk:05d}", p.brand.name if p.brand else ""
        folder, filename = slugify(p.category.name), f"{sku.lower()}.jpg"
        row = old.get(sku) or dict(zip(FIELDS, [sku, p.name, brand, folder, filename, "", "", "", "pending"]))
        rows.append(row)
        ours = p.image_url.startswith("/static/assets/")
        if p.image or p.source_url or (p.image_url and not ours):
            row["status"] = "existing"
            continue
        path = ASSETS / folder / filename
        try:
            if not (path.exists() and row["source"]):
                query = p.name if brand.lower() in p.name.lower() else f"{brand} {p.name}"
                photo = search(query.strip(), key)
                if not photo:
                    row["status"] = "not_found"
                    continue
                save(get(photo["src"]["large2x"]), path)
                row.update(source=photo["url"], attribution=f"Photo by {photo['photographer']} on Pexels",
                           license="Pexels License", status="needs_review")
                time.sleep(0.5)
            p.image_url = f"/static/assets/products/{folder}/{filename}"
            if p.name in demo: p.is_active = True
            p.save(update_fields=["image_url", "is_active"])
        except Exception as e:
            row["status"] = "failed"
            print(f"FAILED {p.name}: {e}")
    MANIFEST.parent.mkdir(exist_ok=True)
    with MANIFEST.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS); w.writeheader(); w.writerows(rows)
    print(f"{sum(r['status'] == 'needs_review' for r in rows)} Pexels photos to review")

if __name__ == "__main__":
    key = os.getenv("PEXELS_API_KEY")
    if not key:
        print("PEXELS_API_KEY is not set; skipping")
        sys.exit(0)
    sys.path.insert(0, str(BASE))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    run(key)
