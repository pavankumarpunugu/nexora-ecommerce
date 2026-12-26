import json
from decimal import Decimal
from urllib.request import Request, urlopen
from django.core.management.base import BaseCommand
from store import catalog
from store.models import Brand, Category, Product, ProductImage

API = "https://dummyjson.com/products?limit=0"
OLD_DEMO = ["Oversized Blazer", "Cotton Polo", "Floral Wrap Dress", "Denim Jacket", "Linen Shirt", "Minimal Sneakers",
            "Running Shoes", "Leather Loafers", "Leather Tote", "Canvas Backpack", "Classic Watch"]

def fetch():
    request = Request(API, headers={"User-Agent": "NexoraPortfolio/1.0"})
    return json.loads(urlopen(request, timeout=30).read())["products"]

class Command(BaseCommand):
    help = "Import demo products with their own photos from DummyJSON"
    def handle(self, *args, **kwargs):
        try:
            items = fetch()
        except Exception as e:  # never break a deploy because the demo API is down
            self.stdout.write(f"Photo import skipped: {e}")
            return
        for n, item in enumerate(items):
            if not item.get("thumbnail"): continue
            category, _ = Category.objects.get_or_create(name=item["category"].replace("-", " ").title()[:60])
            brand = Brand.objects.get_or_create(name=item["brand"][:60])[0] if item.get("brand") else None
            price = Decimal(str(item["price"])) * 85
            off = Decimal(str(item.get("discountPercentage", 0)))
            images = item.get("images") or [item["thumbnail"]]
            product, made = Product.objects.get_or_create(name=item["title"][:120], defaults={
                "category": category, "brand": brand, "description": item.get("description", ""),
                "price": round(price), "mrp": round(price * 100 / (100 - off)) if off < 90 else None,
                "stock": item.get("stock", 10), "image_url": images[0], "featured": n % 25 == 0})
            if made:
                ProductImage.objects.bulk_create([ProductImage(product=product, url=u) for u in images[1:4]])
        names = OLD_DEMO + [row[2] for row in catalog.items()]
        if items:
            Product.objects.filter(name__in=names, image="", image_url="").update(is_active=False)
        self.stdout.write(f"{Product.objects.filter(is_active=True).exclude(image_url='').count()} products have photos")
