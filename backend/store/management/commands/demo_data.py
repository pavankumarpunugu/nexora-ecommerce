import random
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from store.models import Product, Order, OrderItem

class Command(BaseCommand):
    help = "Fake order history for local demos only"
    def handle(self, *args, **kwargs):
        if not settings.DEBUG: raise CommandError("Demo data is blocked when DEBUG=0")
        products = list(Product.objects.all())
        if not products: raise CommandError("Run seed first")
        if User.objects.filter(username__startswith="demo_").exists(): return
        random.seed(7)
        users = [User.objects.create_user(f"demo_{i}") for i in range(12)]
        for day in range(60, 0, -1):
            for _ in range(random.randint(0, 3)):
                p, qty = random.choice(products), random.randint(1, 3)
                o = Order.objects.create(user=random.choice(users), address="Demo", status="delivered", total=p.price * qty)
                OrderItem.objects.create(order=o, product=p, quantity=qty, price=p.price)
                Order.objects.filter(pk=o.pk).update(created_at=timezone.now() - timedelta(days=day))
        self.stdout.write("Demo orders created")
