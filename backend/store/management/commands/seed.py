import os
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from store.models import Category, Product, Coupon

class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        data = {"Fashion": [("Oversized Blazer", 2999, 25), ("Cotton Polo", 999, 40)],
                "Footwear": [("Minimal Sneakers", 2499, 4)],
                "Accessories": [("Leather Tote", 1899, 15)]}
        for cat, items in data.items():
            c, _ = Category.objects.get_or_create(name=cat)
            for name, price, stock in items:
                Product.objects.get_or_create(name=name, defaults={"category": c, "price": price, "stock": stock})
        Coupon.objects.get_or_create(code="WELCOME10", defaults={"percent": 10})
        pw = os.getenv("ADMIN_PASSWORD")
        if pw and not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "", pw)
        self.stdout.write("Seeded")
