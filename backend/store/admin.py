from django.contrib import admin
from .models import ProductImage, Category, Product, Order, OrderItem

class Items(admin.TabularInline):
    model = OrderItem
    extra = 0

class Photos(admin.TabularInline):
    model = ProductImage
    extra = 2

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    inlines = [Photos]
    list_display = ["name", "category", "price", "stock", "is_active"]
    list_editable = ["price", "stock", "is_active"]
    search_fields = ["name"]

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "total", "status", "created_at"]
    list_filter = ["status"]
    inlines = [Items]

admin.site.register(Category)

from .models import Coupon, Review
admin.site.register(Coupon)
admin.site.register(Review)

from .models import Brand
admin.site.register(Brand)

from django import forms
from django.contrib import messages
from django.db import transaction
from .models import StockLog, ReturnRequest
from . import services

class OrderForm(forms.ModelForm):
    def clean_status(self):
        new, old = self.cleaned_data["status"], self.instance.status
        closed = ("cancelled", "refunded")
        if new != old and (new in closed or old in closed):
            raise forms.ValidationError("Use the cancel action or a return request.")
        return new

@admin.action(description="Cancel and restock (unpaid only)")
def cancel(modeladmin, request, queryset):
    for o in queryset:
        try: services.close(o, "cancelled")
        except ValueError as e: messages.error(request, f"#{o.pk}: {e}")

OrderAdmin.form = OrderForm
OrderAdmin.actions = [cancel]
OrderAdmin.list_display = ["id", "user", "total", "status", "paid", "tracking_number", "created_at"]
OrderAdmin.readonly_fields = ["paid", "stripe_session", "payment_intent", "pay_url"]

def save_product(self, request, obj, form, change):
    old = type(obj).objects.get(pk=obj.pk).stock if change else 0
    obj.save()
    if obj.stock != old: StockLog.objects.create(product=obj, change=obj.stock - old, reason=f"Edited by {request.user.username}"[:60])
ProductAdmin.save_model = save_product

@admin.action(description="Approve and refund")
def refund(modeladmin, request, queryset):
    for r in queryset.filter(status="requested"):
        try:
            with transaction.atomic():
                services.close(r.order, "refunded")
                r.status = "refunded"; r.save()
        except Exception as e:
            messages.error(request, f"Order #{r.order_id}: {e}")

@admin.action(description="Reject")
def reject(modeladmin, request, queryset):
    queryset.filter(status="requested").update(status="rejected")

@admin.register(ReturnRequest)
class ReturnAdmin(admin.ModelAdmin):
    list_display = ["order", "reason", "status", "created_at"]
    readonly_fields = ["order", "status"]
    actions = [refund, reject]

@admin.register(StockLog)
class StockLogAdmin(admin.ModelAdmin):
    list_display = ["product", "change", "reason", "created_at"]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False

from .models import Ticket, Subscriber
admin.site.register(Ticket)
admin.site.register(Subscriber)

admin.site.site_header = "Nexora Store Manager"
admin.site.site_title = "Nexora"
admin.site.index_title = "Manage your store"
admin.site.site_url = "/"
