from rest_framework import viewsets, permissions, serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from .models import Wishlist, Review, Address, Coupon, StockLog, Product
from .api import ProductSerializer
from .web import bought, similar

def make(model, names, read=()):
    meta = type("Meta", (), {"model": model, "fields": names, "read_only_fields": list(read)})
    return type(f"{model.__name__}Serializer", (serializers.ModelSerializer,), {"Meta": meta})

class Own(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "delete"]
    def get_queryset(self): return self.queryset.filter(user=self.request.user).order_by("id")
    def perform_create(self, s): s.save(user=self.request.user)

class Addresses(Own):
    queryset = Address.objects.all()
    serializer_class = make(Address, ["id", "text"])

class Wishes(Own):
    queryset = Wishlist.objects.all()
    serializer_class = make(Wishlist, ["id", "product"])
    def perform_create(self, s):
        s.instance = Wishlist.objects.get_or_create(user=self.request.user, product=s.validated_data["product"])[0]

class Reviews(Own):
    queryset = Review.objects.all()
    serializer_class = make(Review, ["id", "product", "rating", "comment"])
    def perform_create(self, s):
        d = s.validated_data
        if not bought(self.request.user, d["product"]) or not 1 <= d["rating"] <= 5:
            raise serializers.ValidationError("Buyers only, with a rating from 1 to 5.")
        s.instance = Review.objects.update_or_create(user=self.request.user, product=d["product"],
            defaults={"rating": d["rating"], "comment": d.get("comment", "")})[0]

class Coupons(viewsets.ModelViewSet):
    queryset = Coupon.objects.order_by("id")
    serializer_class = make(Coupon, ["id", "code", "percent", "active"])
    permission_classes = [permissions.IsAdminUser]

class Inventory(viewsets.ReadOnlyModelViewSet):
    queryset = StockLog.objects.order_by("-id")
    serializer_class = make(StockLog, ["id", "product", "change", "reason", "created_at"])
    permission_classes = [permissions.IsAdminUser]

@api_view(["GET"])
def recommendations(request, pk):
    p = get_object_or_404(Product, pk=pk, is_active=True)
    return Response(ProductSerializer(similar(p), many=True).data)
