from .models import Coupon
from django.contrib.auth.models import User
from rest_framework.test import APITestCase
from .models import Category, Product, Order

class FlowTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("u", password="pass12345")
        self.p = Product.objects.create(category=Category.objects.create(name="C"), name="P", price=100, stock=3)
    def order(self, q):
        return self.client.post("/api/orders/", {"address": "a", "items": [{"product": self.p.id, "quantity": q}]}, format="json")
    def test_order_and_stock(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.order(2).status_code, 201)
        self.assertEqual(self.order(2).status_code, 400)
        self.p.refresh_from_db()
        self.assertEqual((self.p.stock, Order.objects.count()), (1, 1))
    def test_admin_only(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/analytics/").status_code, 403)
        self.user.is_staff = True
        self.assertEqual(self.client.get("/api/analytics/").status_code, 200)

class StorefrontTests(APITestCase):
    def test_shop_flow(self):
        User.objects.create_user("s", password="pass12345")
        p = Product.objects.create(category=Category.objects.create(name="C"), name="Shirt", price=100, stock=3)
        for url in ["/", f"/product/{p.pk}/", "/cart/", "/signup/", "/accounts/login/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.login(username="s", password="pass12345")
        self.client.post("/cart/", {"product": p.pk, "qty": 2, "action": "add"})
        self.assertContains(self.client.get("/checkout/"), "200")
        self.assertRedirects(self.client.post("/checkout/", {"address": "Home"}), "/orders/")
        self.assertContains(self.client.get("/orders/"), "Shirt")
        p.refresh_from_db()
        self.assertEqual(p.stock, 1)

class FeatureTests(APITestCase):
    def test_coupon_review_wishlist_dashboard(self):
        u = User.objects.create_user("f", password="pass12345", is_staff=True)
        cat = Category.objects.create(name="C")
        p = Product.objects.create(category=cat, name="Blue Shirt", price=100, stock=5)
        Product.objects.create(category=cat, name="Red Shirt", price=90, stock=5)
        Coupon.objects.create(code="TEN", percent=10)
        self.client.login(username="f", password="pass12345")
        self.client.post("/cart/", {"product": p.pk, "qty": 1, "action": "add"})
        self.client.post("/checkout/", {"address": "x", "coupon": "ten"})
        self.assertEqual(float(Order.objects.get().total), 205.2)  # 90 + 18% tax + 99 shipping
        self.assertEqual(self.client.get("/profile/").status_code, 200)
        self.client.post("/profile/", {"address": "Flat 1"})
        self.assertEqual(u.addresses.count(), 1)
        self.assertContains(self.client.get("/?max=95"), "Red Shirt")
        self.client.post(f"/product/{p.pk}/review/", {"rating": "5"})
        self.client.post("/wishlist/", {"product": p.pk})
        for url in ["/wishlist/", f"/product/{p.pk}/", "/dashboard/", "/dashboard/orders.csv", "/api/analytics/"]:
            if url.startswith("/api"): self.client.force_authenticate(u)
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(p.reviews.count(), 1)

class InsightTests(APITestCase):
    def test_insights_with_and_without_data(self):
        from django.core.management import call_command
        from django.test import override_settings
        User.objects.create_user("boss", password="pass12345", is_staff=True)
        self.client.login(username="boss", password="pass12345")
        self.assertContains(self.client.get("/dashboard/insights/"), "Needs at least 21 days")
        call_command("seed", verbosity=0)
        with override_settings(DEBUG=True):
            call_command("demo_data", verbosity=0)
        r = self.client.get("/dashboard/insights/")
        self.assertIsNotNone(r.context["f"])
        self.assertTrue(r.context["segments"])
        self.assertEqual(self.client.get("/accounts/password_reset/").status_code, 200)

class PaymentTests(APITestCase):
    def test_card_return_refund(self):
        from unittest.mock import patch, MagicMock
        from django.test import override_settings
        from .models import ReturnRequest, StockLog
        from . import services
        User.objects.create_user("c", password="pass12345")
        p = Product.objects.create(category=Category.objects.create(name="C"), name="P", price=100, stock=3)
        self.client.login(username="c", password="pass12345")
        self.client.post("/cart/", {"product": p.pk, "qty": 1, "action": "add"})
        with override_settings(STRIPE_SECRET_KEY="sk_test_x"), patch("stripe.checkout.Session.create", return_value=MagicMock(id="cs_1", url="https://pay.test/")):
            self.client.post("/checkout/", {"address": "x", "method": "card"})
        self.assertEqual(Order.sales().count(), 0)
        with override_settings(STRIPE_SECRET_KEY="sk_test_x"), patch("stripe.checkout.Session.retrieve", return_value=MagicMock(payment_status="paid", payment_intent="pi_1")):
            self.client.get("/payment/success/?session_id=cs_1")
        o = Order.objects.get()
        self.assertTrue(o.paid)
        Order.objects.filter(pk=o.pk).update(status="delivered")
        self.client.post(f"/orders/{o.pk}/return/", {"reason": "size"})
        self.assertEqual(ReturnRequest.objects.count(), 1)
        with patch("stripe.Refund.create") as r:
            self.assertTrue(services.close(o, "refunded"))
            self.assertFalse(services.close(o, "refunded"))
            r.assert_called_once()
        p.refresh_from_db()
        self.assertEqual((p.stock, StockLog.objects.count()), (3, 2))
        self.assertEqual(self.client.post("/stripe/webhook/", {}).status_code, 503)

class ExtraTests(APITestCase):
    def test_support_api_alerts_limits(self):
        from django.core.cache import cache
        from .models import Ticket, Subscriber, Notification
        cache.clear()
        u = User.objects.create_user("e", password="pass12345")
        p = Product.objects.create(category=Category.objects.create(name="C"), name="P", price=100, stock=3)
        self.client.post("/contact/", {"email": "a@b.com", "subject": "s", "message": "m"})
        self.client.post("/subscribe/", {"email": "a@b.com"})
        self.assertEqual((Ticket.objects.count(), Subscriber.objects.count()), (1, 1))
        o = Order.objects.create(user=u, address="x")
        o.status = "shipped"; o.save()
        self.assertEqual(Notification.objects.count(), 1)
        self.client.force_authenticate(u)
        self.assertEqual(self.client.post("/api/wishlist/", {"product": p.pk}).status_code, 201)
        self.assertEqual(self.client.post("/api/reviews/", {"product": p.pk, "rating": 5}).status_code, 400)
        self.assertEqual(self.client.get("/api/coupons/").status_code, 403)
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)
        codes = [self.client.post("/subscribe/", {"email": "a@b.com"}).status_code for _ in range(11)]
        self.assertEqual(codes[-1], 429)

class DemoPayTests(APITestCase):
    def test_decline_then_success(self):
        User.objects.create_user("d", password="pass12345")
        p = Product.objects.create(category=Category.objects.create(name="C"), name="P", price=100, stock=3)
        self.client.login(username="d", password="pass12345")
        self.client.post("/cart/", {"product": p.pk, "qty": 1, "action": "add"})
        r = self.client.post("/checkout/", {"address": "x", "method": "card"})
        o = Order.objects.get()
        url = f"/pay/{o.pk}/"
        self.assertRedirects(r, url)
        self.client.post(url, {"outcome": "decline"})
        o.refresh_from_db(); self.assertFalse(o.paid)
        self.client.post(url, {"outcome": "success"})
        o.refresh_from_db(); self.assertTrue(o.paid)

class ShopExtraTests(APITestCase):
    def test_views_discount_express(self):
        User.objects.create_user("x", password="pass12345")
        User.objects.create_user("adm", password="pass12345", is_staff=True)
        p = Product.objects.create(category=Category.objects.create(name="C"), name="P", price=100, mrp=200, stock=3, specs="Material: Cotton")
        self.assertContains(self.client.get(f"/product/{p.pk}/"), "Cotton")
        p.refresh_from_db()
        self.assertEqual((p.views, p.discount), (1, 50))
        self.client.login(username="x", password="pass12345")
        self.client.post("/cart/", {"product": p.pk, "qty": 1, "action": "add"})
        self.client.post("/checkout/", {"address": "a", "delivery": "express"})
        self.assertEqual(float(Order.objects.get().shipping), 248)
        self.client.login(username="adm", password="pass12345")
        self.assertContains(self.client.get("/dashboard/"), "Conversion rate")

class ImageTests(APITestCase):
    def test_strict_match_and_seed(self):
        import json
        from unittest.mock import patch
        from django.core.management import call_command
        from store.management.commands.fetch_images import find
        def page(title): return {"query": {"pages": {"1": {"title": title, "imageinfo": [{"mime": "image/jpeg", "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"}}}]}}}}
        with patch("store.management.commands.fetch_images.get", return_value=json.dumps(page("File:iPhone 14 front.jpg"))):
            self.assertIsNone(find("iPhone 15"))
        with patch("store.management.commands.fetch_images.get", return_value=json.dumps(page("File:iPhone 15 front.jpg"))):
            self.assertIsNotNone(find("iPhone 15"))
        call_command("seed", verbosity=0); call_command("seed", verbosity=0)
        self.assertEqual(Product.objects.filter(name="iPhone 15").count(), 1)
        self.assertEqual(self.client.get("/image-credits/").status_code, 200)

class ImportPhotoTests(APITestCase):
    def test_import_is_safe_to_rerun(self):
        from unittest.mock import patch
        from django.core.management import call_command
        item = {"title": "Phone X", "category": "smartphones", "price": 10, "discountPercentage": 20,
                "thumbnail": "https://e.com/t.jpg", "images": ["https://e.com/1.jpg", "https://e.com/2.jpg"]}
        with patch("store.management.commands.import_photos.fetch", return_value=[item]):
            call_command("import_photos", verbosity=0); call_command("import_photos", verbosity=0)
        p = Product.objects.get(name="Phone X")
        self.assertEqual((p.image_url, p.gallery.count(), p.discount > 0), ("https://e.com/1.jpg", 1, True))

class LocalImageTests(APITestCase):
    def test_localize_filter_and_upload_rules(self):
        import tempfile, pathlib
        from unittest.mock import patch
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.core.management import call_command
        from django.test import override_settings
        from .validators import check_image
        cat = Category.objects.create(name="C")
        p = Product.objects.create(category=cat, name="Phone", price=80, mrp=100, stock=1, image_url="https://e.com/a.jpg")
        tmp = pathlib.Path(tempfile.mkdtemp())
        with override_settings(BASE_DIR=tmp), patch("store.management.commands.localize_images.DIR", tmp), patch("store.management.commands.localize_images.download", return_value=("image/jpeg", b"x")):
            call_command("localize_images", verbosity=0)
        p.refresh_from_db()
        self.assertEqual((p.image_url, p.source_url), (f"/static/store/products/{p.pk}.jpg", "https://e.com/a.jpg"))
        self.assertContains(self.client.get("/?off=20"), "20% off or more")
        with self.assertRaises(ValidationError): check_image(SimpleUploadedFile("a.svg", b"x"))

class PexelsTests(APITestCase):
    def test_fetch_writes_resized_jpeg_and_manifest(self):
        import io, csv, tempfile, pathlib
        from unittest.mock import patch
        from PIL import Image
        from scripts import fetch_product_images as f
        buf = io.BytesIO(); Image.new("RGBA", (2400, 2400)).save(buf, "PNG")
        p = Product.objects.create(category=Category.objects.create(name="Home"), name="Lamp", price=10, stock=1)
        tmp = pathlib.Path(tempfile.mkdtemp())
        photo = {"url": "https://pexels.com/p/1", "photographer": "A", "src": {"large2x": "x"}}
        with patch.object(f, "ASSETS", tmp), patch.object(f, "MANIFEST", tmp / "m.csv"), patch.object(f, "search", return_value=photo), patch.object(f, "get", return_value=buf.getvalue()):
            f.run("key")
        p.refresh_from_db()
        self.assertTrue(p.image_url.startswith("/static/assets/products/home/"))
        self.assertEqual(Image.open(next(tmp.glob("home/*.jpg"))).size, (900, 900))
        self.assertEqual(next(csv.DictReader((tmp / "m.csv").open()))["status"], "needs_review")

class BuyNowTests(APITestCase):
    def test_buy_now_home_and_admin_name(self):
        User.objects.create_superuser("boss2", "", "pass12345")
        p = Product.objects.create(category=Category.objects.create(name="C"), name="P", price=10, stock=2)
        self.assertContains(self.client.get(f"/product/{p.pk}/"), "Buy now")
        r = self.client.post("/cart/", {"product": p.pk, "qty": 1, "action": "buy"})
        self.assertEqual(r.url, "/checkout/")
        self.assertContains(self.client.get("/"), ">Home</a>")
        self.client.login(username="boss2", password="pass12345")
        page = self.client.get("/admin/")
        self.assertContains(page, "Nexora Store Manager")
        self.assertNotContains(page, "Django administration")
