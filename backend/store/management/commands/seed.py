import os
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from store import catalog
from store.models import Brand, Category, Product, Coupon

class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        data = {"Fashion": [("Oversized Blazer", 2999, 25), ("Cotton Polo", 999, 40), ("Floral Wrap Dress", 1799, 20), ("Denim Jacket", 2299, 18), ("Linen Shirt", 1299, 30)],
                "Footwear": [("Minimal Sneakers", 2499, 4), ("Running Shoes", 3299, 22), ("Leather Loafers", 2799, 12)],
                "Accessories": [("Leather Tote", 1899, 15), ("Canvas Backpack", 1499, 25), ("Classic Watch", 3999, 9)]}
        for cat, items in data.items():
            c, _ = Category.objects.get_or_create(name=cat)
            for name, price, stock in items:
                Product.objects.get_or_create(name=name, defaults={"category": c, "price": price, "stock": stock})
        Coupon.objects.get_or_create(code="WELCOME10", defaults={"percent": 10})
        for cat, brand, name, price in catalog.items():
            c, _ = Category.objects.get_or_create(name=cat)
            b, _ = Brand.objects.get_or_create(name=brand)
            Product.objects.get_or_create(name=name, defaults={"category": c, "brand": b, "price": int(price),
                "stock": 20, "description": f"{name} by {brand}. Demo listing for a portfolio store."})
        for row in catalog.manifest():
            if (catalog.DIR / row["file"]).exists():
                for p in Product.objects.filter(name=row["product"], image="", image_url=""):
                    p.image_url = "/static/store/products/" + row["file"]
                    p.save(update_fields=["image_url"])
        pw = os.getenv("ADMIN_PASSWORD")
        if pw and not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "", pw)
        self.stdout.write("Seeded")
