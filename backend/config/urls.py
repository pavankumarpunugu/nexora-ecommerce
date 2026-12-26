from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from store import api

router = DefaultRouter()
router.register("products", api.Products, basename="product")
router.register("categories", api.Categories)
from django.contrib import admin
from django.contrib.auth import urls as auth_urls
from store import web, payments, support, extra_api
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

for name, view in [("addresses", extra_api.Addresses), ("wishlist", extra_api.Wishes), ("reviews", extra_api.Reviews), ("coupons", extra_api.Coupons), ("inventory", extra_api.Inventory)]:
    router.register(name, view, basename=f"api-{name}")

urlpatterns = [
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("api/products/<int:pk>/recommendations/", extra_api.recommendations),
    path("image-credits/", web.credits, name="credits"),
    path("contact/", support.contact, name="contact"),
    path("subscribe/", support.subscribe, name="subscribe"),
    path("notifications/", support.notifications, name="notifications"),
    path("admin/", admin.site.urls),
    path("accounts/", include(auth_urls)),
    path("", web.home, name="home"),
    path("product/<int:pk>/", web.detail, name="detail"),
    path("cart/", web.cart, name="cart"),
    path("checkout/", web.checkout, name="checkout"),
    path("orders/", web.orders, name="orders"),
    path("wishlist/", web.wishlist, name="wishlist"),
    path("product/<int:pk>/review/", web.review, name="review"),
    path("dashboard/", web.dashboard, name="dashboard"),
    path("dashboard/orders.csv", web.export_csv, name="csv"),
    path("dashboard/insights/", web.insights, name="insights"),
    path("profile/", web.profile, name="profile"),
    path("orders/<int:pk>/cancel/", web.cancel_order, name="cancel"),
    path("orders/<int:pk>/return/", web.return_order, name="return"),
    path("pay/<int:pk>/", payments.demo_pay, name="demo_pay"),
    path("payment/success/", payments.success, name="paid"),
    path("stripe/webhook/", payments.webhook),
    path("signup/", web.signup, name="signup"),
    path("api/", include(router.urls)),
    path("api/register/", api.Register.as_view()),
    path("api/login/", TokenObtainPairView.as_view()),
    path("api/refresh/", TokenRefreshView.as_view()),
    path("api/orders/", api.Orders.as_view()),
    path("api/analytics/", api.analytics),
]

from django.conf import settings
from django.conf.urls.static import static
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
