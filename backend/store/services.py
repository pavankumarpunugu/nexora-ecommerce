import stripe
from django.conf import settings
from django.db import transaction
from django.db.models import F
from .models import Order, Product, StockLog

@transaction.atomic
def close(order, status):
    """Cancel or refund once, and put the stock back."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status in ("cancelled", "refunded"): return False
    if status == "cancelled" and order.paid: raise ValueError("Paid orders need a refund")
    for i in order.items.all():
        Product.objects.filter(pk=i.product_id).update(stock=F("stock") + i.quantity)
        StockLog.objects.create(product_id=i.product_id, change=i.quantity, reason=f"Order #{order.pk} {status}")
    order.status = status
    order.save(update_fields=["status"])
    if status == "refunded" and order.payment_intent:
        stripe.Refund.create(payment_intent=order.payment_intent, api_key=settings.STRIPE_SECRET_KEY, idempotency_key=f"refund-{order.pk}")
    return True
