from .validators import product_path, check_image
from decimal import Decimal
from django.core.validators import MinValueValidator, MaxValueValidator
from django.conf import settings
from django.db import models

class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    def __str__(self): return self.name

class Brand(models.Model):
    name = models.CharField(max_length=60, unique=True)
    def __str__(self): return self.name

class Address(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="addresses")
    text = models.TextField(max_length=300)

class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField(default=0)
    image_url = models.CharField(max_length=300, blank=True)
    mrp = models.DecimalField("original price", max_digits=10, decimal_places=2, null=True, blank=True)
    specs = models.TextField(blank=True, help_text="One per line, like Material: Cotton")
    featured = models.BooleanField(default=False)
    views = models.PositiveIntegerField(default=0, editable=False)

    @property
    def discount(self):
        return int((self.mrp - self.price) * 100 / self.mrp) if self.mrp and self.mrp > self.price else 0
    image = models.ImageField(upload_to=product_path, validators=[check_image], blank=True)
    source_url = models.CharField(max_length=300, blank=True, editable=False)
    brand = models.ForeignKey(Brand, null=True, blank=True, on_delete=models.SET_NULL)

    @property
    def photo(self): return self.image.url if self.image else self.image_url
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-created_at", "-id"]

class Order(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    address = models.TextField()
    status = models.CharField(max_length=12, default="pending", choices=[(s, s.title()) for s in ["pending", "processing", "shipped", "delivered", "cancelled", "refunded"]])
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    shipping = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    payment_method = models.CharField(max_length=4, default="cod", choices=[("cod", "Cash on delivery"), ("card", "Card")])
    paid = models.BooleanField(default=False)
    delivery = models.CharField(max_length=8, default="standard", choices=[("standard", "Standard"), ("express", "Express (+₹149)")])
    stripe_session = models.CharField(max_length=255, blank=True)
    payment_intent = models.CharField(max_length=255, blank=True)
    pay_url = models.TextField(blank=True)
    tracking_number = models.CharField(max_length=60, blank=True)

    @classmethod
    def sales(cls):
        """Orders that count as revenue."""
        return cls.objects.exclude(status__in=["cancelled", "refunded"]).exclude(payment_method="card", paid=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-created_at", "-id"]

class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)

class Coupon(models.Model):
    code = models.CharField(max_length=20, unique=True)
    percent = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(90)])
    active = models.BooleanField(default=True)
    def __str__(self): return self.code

class Wishlist(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    class Meta: constraints = [models.UniqueConstraint(fields=["user", "product"], name="one_wish")]

class Review(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    class Meta: constraints = [models.UniqueConstraint(fields=["user", "product"], name="one_review")]

def charges(subtotal, percent=0):
    """Coupon first, then tax, then shipping (free from the threshold)."""
    cent = Decimal("0.01")
    discounted = (subtotal * (100 - percent) / Decimal(100)).quantize(cent)
    tax = (discounted * settings.TAX_PERCENT / Decimal(100)).quantize(cent)
    shipping = Decimal(0) if discounted >= settings.FREE_SHIPPING_FROM else Decimal(settings.SHIPPING_FEE)
    return {"discount": subtotal - discounted, "tax": tax, "shipping": shipping, "total": discounted + tax + shipping}

class StockLog(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    change = models.IntegerField()
    reason = models.CharField(max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)

class ReturnRequest(models.Model):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="return_request")
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=10, default="requested")
    created_at = models.DateTimeField(auto_now_add=True)

class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    text = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-id"]

class Ticket(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    email = models.EmailField()
    subject = models.CharField(max_length=120)
    message = models.TextField(max_length=2000)
    reply = models.TextField(blank=True)
    status = models.CharField(max_length=8, default="open", choices=[("open", "Open"), ("closed", "Closed")])
    created_at = models.DateTimeField(auto_now_add=True)

class Subscriber(models.Model):
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="gallery")
    url = models.URLField()

class Visit(models.Model):
    session = models.CharField(max_length=40)
    day = models.DateField()
    class Meta: constraints = [models.UniqueConstraint(fields=["session", "day"], name="one_visit")]
