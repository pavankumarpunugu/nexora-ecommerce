from django.utils import timezone
from django.db.models import F
from .models import Visit
import stripe
from django.conf import settings
from django.views.decorators.http import require_POST
from . import payments, services
from django.contrib.auth.models import User
from django import forms
from django.core.mail import send_mail
from . import ml
import csv
from decimal import Decimal
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Avg, Count, Sum, Q
from django.http import HttpResponse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from rest_framework import serializers
from .api import OrderSerializer, stats, dashboard_extra, dashboard_more
from .models import Category, Product, Order, OrderItem, Coupon, Review, Wishlist, Brand, Address, ReturnRequest, charges

def active(): return Product.objects.filter(is_active=True).select_related("category")

def track(request):
    if request.user.is_staff: return
    if not request.session.session_key: request.session.save()
    Visit.objects.get_or_create(session=request.session.session_key, day=timezone.localdate())

def home(request):
    track(request)
    qs, g = active(), request.GET
    if g.get("q"): qs = qs.filter(name__icontains=g["q"])
    if g.get("category", "").isdigit(): qs = qs.filter(category_id=g["category"])
    if g.get("sort") in ("price", "-price"): qs = qs.order_by(g["sort"], "id")
    if g.get("min", "").isdigit(): qs = qs.filter(price__gte=g["min"])
    if g.get("max", "").isdigit(): qs = qs.filter(price__lte=g["max"])
    if g.get("brand", "").isdigit(): qs = qs.filter(brand_id=g["brand"])
    if g.get("stock"): qs = qs.filter(stock__gt=0)
    if g.get("rating") in ("3", "4"):
        good = Review.objects.values("product").annotate(a=Avg("rating")).filter(a__gte=g["rating"]).values("product")
        qs = qs.filter(pk__in=good)
    if g.get("off") in ("10", "20"):
        qs = qs.filter(mrp__gte=F("price") * 100 / (100 - int(g["off"])))
    chips = []
    for key in ("q", "category", "brand", "min", "max", "rating", "off", "stock"):
        if g.get(key):
            rest = g.copy(); rest.pop(key); rest.pop("page", None)
            label = {"q": "Search: " + g[key], "category": "Category", "brand": "Brand", "min": "Min ₹" + g[key],
                     "max": "Max ₹" + g[key], "rating": g[key] + "★ and up", "off": g[key] + "% off or more", "stock": "In stock"}[key]
            chips.append((label, rest.urlencode()))
    query = g.copy(); query.pop("page", None)
    with_photo = active().exclude(image="", image_url="")
    categories = list(Category.objects.annotate(n=Count("products", filter=Q(products__is_active=True))).filter(n__gt=0).order_by("name"))
    for c in categories: c.cover = with_photo.filter(category=c).first()
    return render(request, "store/home.html", {"chips": chips, "hero": with_photo.first(), "tiles": categories,"page": Paginator(qs, 12).get_page(g.get("page")),
        "categories": Category.objects.annotate(n=Count("products", filter=Q(products__is_active=True))).order_by("name"),
        "best": active().annotate(sold=Sum("orderitem__quantity", filter=~Q(orderitem__order__status="cancelled"))).filter(sold__gt=0).order_by("-sold")[:4],
        "praise": Review.objects.filter(rating__gte=4).exclude(comment="").select_related("user", "product")[:3],
        "browsing": bool(g), "featured": active().filter(featured=True)[:4], "trending": active().filter(views__gt=0).order_by("-views")[:4], "names": active().values_list("name", flat=True)[:200], "brands": Brand.objects.order_by("name"), "query": query.urlencode()})

def detail(request, pk):
    p = get_object_or_404(active(), pk=pk)
    track(request)
    if not request.user.is_staff: Product.objects.filter(pk=pk).update(views=F("views") + 1)
    specs = [line.split(":", 1) for line in p.specs.splitlines() if ":" in line]
    return render(request, "store/detail.html", {"p": p, "specs": specs, "related": similar(p), "reviews": p.reviews.select_related("user"), "rating": p.reviews.aggregate(a=Avg("rating"))["a"],
        "can_review": bought(request.user, p)})

def cart_lines(request):
    cart = request.session.get("cart", {})
    lines = [{"p": p, "qty": cart[str(p.pk)], "sum": p.price * cart[str(p.pk)]} for p in active().filter(pk__in=cart)]
    return lines, sum(l["sum"] for l in lines)

def cart(request):
    if request.method == "POST":
        items = request.session.get("cart", {})
        p = get_object_or_404(active(), pk=request.POST.get("product", "0") or 0)
        try: qty = int(request.POST.get("qty", 1))
        except ValueError: qty = 1
        if request.POST.get("action") in ("add", "buy"): qty += items.get(str(p.pk), 0)
        qty = min(max(qty, 0), p.stock)
        if qty: items[str(p.pk)] = qty
        else: items.pop(str(p.pk), None)
        request.session["cart"] = items
        if request.POST.get("action") == "buy" and qty:
            return redirect("checkout")
        messages.success(request, "Cart updated")
        return redirect("cart")
    lines, total = cart_lines(request)
    return render(request, "store/cart.html", {"lines": lines, "total": total})

@login_required
def checkout(request):
    lines, total = cart_lines(request)
    if not lines: return redirect("cart")
    if request.method == "POST":
        code = request.POST.get("coupon", "").strip()
        coupon = Coupon.objects.filter(code__iexact=code, active=True).first()
        if code and not coupon:
            messages.error(request, "That coupon code is not valid.")
            return redirect("checkout")
        address = (request.POST.get("address") or request.POST.get("saved", "")).strip()
        s = OrderSerializer(data={"address": address, "delivery": request.POST.get("delivery", "standard"),
            "items": [{"product": l["p"].pk, "quantity": l["qty"]} for l in lines]}, context={"percent": coupon.percent if coupon else 0})
        try:
            s.is_valid(raise_exception=True)
            method = "card" if request.POST.get("method") == "card" else "cod"
            order = s.save(user=request.user, payment_method=method)
        except serializers.ValidationError:
            messages.error(request, "Order not placed. Check the address and quantities in your cart.")
        else:
            request.session["cart"] = {}
            if request.POST.get("save"): Address.objects.get_or_create(user=request.user, text=address)
            if request.user.email:
                send_mail(f"Order #{order.pk} placed", f"Total: Rs {order.total}. {order.get_payment_method_display()}.", None, [request.user.email], fail_silently=True)
            if method == "card":
                try:
                    return redirect(payments.start(request, order))
                except stripe.StripeError:
                    services.close(order, "cancelled")
                    messages.error(request, "Card payment could not start. Your order was cancelled.")
                    return redirect("cart")
            messages.success(request, "Order placed. Pay cash on delivery.")
            return redirect("orders")
    return render(request, "store/checkout.html", {"lines": lines, "total": total, "c": charges(total), "addresses": request.user.addresses.all(), "stripe_on": bool(settings.STRIPE_SECRET_KEY)})

@login_required
def orders(request):
    return render(request, "store/orders.html", {"orders": request.user.orders.prefetch_related("items__product")})

def signup(request):
    form = SignupForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect("home")
    return render(request, "registration/login.html", {"form": form, "title": "Create account"})

def similar(p, n=4):
    """Content-based recommendations: TF-IDF + cosine similarity."""
    others = list(active().exclude(pk=p.pk))
    if not others: return []
    text = [f"{x.name} {x.category.name} {x.category.name} {x.description}" for x in [p] + others]
    matrix = TfidfVectorizer().fit_transform(text)
    scores = cosine_similarity(matrix[0], matrix[1:])[0]
    return [x for _, x in sorted(zip(scores, others), key=lambda t: -t[0])[:n]]

def bought(user, p):
    return user.is_authenticated and OrderItem.objects.filter(order__user=user, product=p, order__in=Order.sales()).exists()

@login_required
def wishlist(request):
    if request.method == "POST":
        p = get_object_or_404(active(), pk=request.POST.get("product") or 0)
        item, made = Wishlist.objects.get_or_create(user=request.user, product=p)
        if not made: item.delete()
        messages.success(request, "Added to wishlist" if made else "Removed from wishlist")
        return redirect("wishlist")
    return render(request, "store/wishlist.html", {"items": Wishlist.objects.filter(user=request.user).select_related("product")})

@login_required
def review(request, pk):
    p = get_object_or_404(active(), pk=pk)
    rating = request.POST.get("rating", "")
    if request.method == "POST" and rating in "12345" and len(rating) == 1 and bought(request.user, p):
        Review.objects.update_or_create(user=request.user, product=p, defaults={"rating": int(rating), "comment": request.POST.get("comment", "")[:500]})
        messages.success(request, "Review saved")
    return redirect("detail", pk=pk)

@staff_member_required
def dashboard(request):
    return render(request, "store/dashboard.html", {"s": stats(), "x": dashboard_extra(), "y": dashboard_more()})

@staff_member_required
def export_csv(request):
    response = HttpResponse(content_type="text/csv", headers={"Content-Disposition": 'attachment; filename="orders.csv"'})
    w = csv.writer(response)
    w.writerow(["order", "customer", "status", "total", "date"])
    for o in Order.objects.select_related("user"):
        name = o.user.username
        if name[:1] in "=+-@": name = "'" + name
        w.writerow([o.pk, name, o.status, o.total, o.created_at.date()])
    return response

class SignupForm(UserCreationForm):
    email = forms.EmailField()
    class Meta(UserCreationForm.Meta):
        fields = ("username", "email")

@staff_member_required
def insights(request):
    return render(request, "store/insights.html", {"f": ml.forecast(), "segments": ml.segments(), "sentiment": ml.sentiment()})

@login_required
def profile(request):
    if request.method == "POST":
        if "delete" in request.POST:
            request.user.addresses.filter(pk=request.POST["delete"] if request.POST["delete"].isdigit() else 0).delete()
        elif request.POST.get("address", "").strip():
            Address.objects.get_or_create(user=request.user, text=request.POST["address"].strip()[:300])
        else:
            form = ProfileForm(request.POST, instance=request.user)
            if not form.is_valid():
                return render(request, "store/profile.html", {"form": form, "addresses": request.user.addresses.all()})
            form.save()
        messages.success(request, "Profile updated")
        return redirect("profile")
    return render(request, "store/profile.html", {"form": ProfileForm(instance=request.user), "addresses": request.user.addresses.all()})

class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

@login_required
@require_POST
def cancel_order(request, pk):
    order = get_object_or_404(request.user.orders, pk=pk, paid=False, status__in=["pending", "processing"])
    try:
        if order.stripe_session: stripe.checkout.Session.expire(order.stripe_session, api_key=settings.STRIPE_SECRET_KEY)
        services.close(order, "cancelled")
        messages.success(request, "Order cancelled")
    except stripe.StripeError:
        messages.error(request, "This order cannot be cancelled right now.")
    return redirect("orders")

@login_required
@require_POST
def return_order(request, pk):
    order = get_object_or_404(request.user.orders, pk=pk, status="delivered")
    reason = request.POST.get("reason", "").strip()[:300]
    if reason:
        ReturnRequest.objects.get_or_create(order=order, defaults={"reason": reason})
        messages.success(request, "Return requested")
    return redirect("orders")

def credits(request):
    from .catalog import manifest
    import csv
    path = settings.BASE_DIR / "docs" / "IMAGE_MANIFEST.csv"
    pexels = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            pexels = [r for r in csv.DictReader(f) if r["license"] == "Pexels License"]
    return render(request, "store/credits.html", {"rows": manifest(), "pexels": pexels})
