from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import F, Sum, Count, Avg, Q
from django.db.models.functions import TruncDate
from rest_framework import serializers, viewsets, generics, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from .models import Category, Product, Order, OrderItem, StockLog, charges

class AdminOrRead(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.method in permissions.SAFE_METHODS or bool(request.user and request.user.is_staff)

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    class Meta: model = User; fields = ["username", "email", "password"]
    def create(self, data): return User.objects.create_user(**data)

class Register(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

class CategorySerializer(serializers.ModelSerializer):
    class Meta: model = Category; fields = "__all__"

class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    class Meta: model = Product; fields = "__all__"

class Categories(viewsets.ModelViewSet):
    queryset = Category.objects.order_by("name")
    serializer_class = CategorySerializer
    permission_classes = [AdminOrRead]

class Products(viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    permission_classes = [AdminOrRead]
    def get_queryset(self):
        qs = Product.objects.select_related("category")
        if not self.request.user.is_staff: qs = qs.filter(is_active=True)
        p = self.request.query_params
        if p.get("search"): qs = qs.filter(name__icontains=p["search"])
        if p.get("category", "").isdigit(): qs = qs.filter(category_id=p["category"])
        order = {"price": "price", "-price": "-price"}.get(p.get("sort"))
        return qs.order_by(order, "id") if order else qs
    def perform_destroy(self, obj):  # keep order history intact
        obj.is_active = False; obj.save()

class ItemSerializer(serializers.ModelSerializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.filter(is_active=True))
    quantity = serializers.IntegerField(min_value=1)
    class Meta: model = OrderItem; fields = ["product", "quantity", "price"]; read_only_fields = ["price"]

class OrderSerializer(serializers.ModelSerializer):
    items = ItemSerializer(many=True, allow_empty=False)
    class Meta: model = Order; fields = ["id", "address", "delivery", "status", "total", "created_at", "items"]; read_only_fields = ["status", "total"]
    @transaction.atomic
    def create(self, data):
        items = data.pop("items")
        order = Order.objects.create(**data)
        for i in items:
            product, qty = i["product"], i["quantity"]
            if not Product.objects.filter(pk=product.pk, stock__gte=qty).update(stock=F("stock") - qty):
                raise serializers.ValidationError(f"Not enough stock for {product.name}")
            OrderItem.objects.create(order=order, product=product, quantity=qty, price=product.price)
            StockLog.objects.create(product=product, change=-qty, reason=f"Order #{order.pk}")
            order.total += product.price * qty
        c = charges(order.total, self.context.get("percent", 0))
        if order.delivery == "express":
            c["shipping"] += 149
            c["total"] += 149
        order.total, order.tax, order.shipping = c["total"], c["tax"], c["shipping"]
        order.save()
        return order

class Orders(generics.ListCreateAPIView):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_queryset(self): return Order.objects.filter(user=self.request.user).prefetch_related("items")
    def perform_create(self, s): s.save(user=self.request.user)

def stats():
    orders = Order.sales()
    sold = OrderItem.objects.filter(order__in=Order.sales())
    k = orders.aggregate(revenue=Sum("total"), orders=Count("id"), average=Avg("total"))
    return {
        "revenue": k["revenue"] or 0, "orders": k["orders"], "average_order": round(k["average"] or 0, 2),
        "customers": User.objects.filter(is_staff=False).count(),
        "by_category": list(sold.values(name=F("product__category__name")).annotate(units=Sum("quantity")).order_by("-units")),
        "daily": list(orders.annotate(day=TruncDate("created_at")).values("day").annotate(revenue=Sum("total")).order_by("day")),
        "top_products": list(sold.values(name=F("product__name")).annotate(units=Sum("quantity")).order_by("-units")[:5]),
        "low_stock": list(Product.objects.filter(is_active=True, stock__lte=5).values("name", "stock")),
        "repeat_customers": orders.values("user").annotate(n=Count("id")).filter(n__gt=1).count(),
    }

@api_view(["GET"])
@permission_classes([permissions.IsAdminUser])
def analytics(request):
    return Response(stats())

def dashboard_extra():
    from datetime import timedelta
    from django.utils import timezone
    from django.db.models.functions import TruncMonth
    now = timezone.now()
    good = Order.sales()
    def period(start, end):
        o = good.filter(created_at__gte=start, created_at__lt=end)
        a = o.aggregate(revenue=Sum("total"), n=Count("id"), avg=Avg("total"))
        units = OrderItem.objects.filter(order__in=o).aggregate(u=Sum("quantity"))["u"]
        joined = User.objects.filter(is_staff=False, date_joined__gte=start, date_joined__lt=end).count()
        return [a["revenue"] or 0, a["n"], round(a["avg"] or 0), units or 0, joined]
    current = period(now - timedelta(30), now)
    previous = period(now - timedelta(60), now - timedelta(30))
    labels = ["Revenue (₹)", "Orders", "Average order (₹)", "Products sold", "New customers"]
    return {
        "kpis": [{"label": l, "value": round(c), "change": round((c - p) / p * 100) if p else None} for l, c, p in zip(labels, current, previous)],
        "monthly": [{"month": r["m"].strftime("%b %Y"), "revenue": r["t"]} for r in good.annotate(m=TruncMonth("created_at")).values("m").annotate(t=Sum("total")).order_by("m")],
        "status": list(Order.objects.values("status").annotate(n=Count("id")).order_by("status")),
    }

def dashboard_more():
    from datetime import timedelta
    from django.db.models.functions import TruncWeek, TruncYear
    from django.utils import timezone
    from .models import Visit
    since = timezone.now() - timedelta(30)
    visitors = Visit.objects.filter(day__gte=since.date()).values("session").distinct().count()
    orders = Order.sales().filter(created_at__gte=since, user__is_staff=False).count()
    def by(trunc, fmt):
        rows = Order.sales().annotate(p=trunc("created_at")).values("p").annotate(t=Sum("total")).order_by("p")
        return [{"label": r["p"].strftime(fmt), "revenue": r["t"]} for r in rows]
    return {"visitors": visitors, "conversion": round(orders * 100 / visitors, 1) if visitors else None,
            "weekly": by(TruncWeek, "%d %b %y"), "yearly": by(TruncYear, "%Y"),
            "viewed": list(Product.objects.filter(views__gt=0).order_by("-views").values("name", "views")[:5])}
