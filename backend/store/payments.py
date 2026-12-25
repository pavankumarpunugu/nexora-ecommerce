import time
import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from .models import Order
from . import services

def start(request, order):
    if not settings.STRIPE_SECRET_KEY:
        order.pay_url = reverse("demo_pay", args=[order.pk])
        order.save(update_fields=["pay_url"])
        return order.pay_url
    session = stripe.checkout.Session.create(
        api_key=settings.STRIPE_SECRET_KEY, mode="payment", expires_at=int(time.time()) + 1860,
        line_items=[{"quantity": 1, "price_data": {"currency": "inr", "unit_amount": int(order.total * 100),
                     "product_data": {"name": f"Nexora order #{order.pk}"}}}],
        success_url=request.build_absolute_uri(reverse("paid")) + "?session_id={CHECKOUT_SESSION_ID}",
        cancel_url=request.build_absolute_uri(reverse("orders")))
    order.stripe_session, order.pay_url = session.id, session.url
    order.save(update_fields=["stripe_session", "pay_url"])
    return session.url

def mark_paid(session_id, intent):
    Order.objects.filter(stripe_session=session_id, status="pending").update(paid=True, payment_intent=intent or "", status="processing")

@login_required
def success(request):
    order = get_object_or_404(request.user.orders.exclude(stripe_session=""), stripe_session=request.GET.get("session_id", ""))
    try:
        s = stripe.checkout.Session.retrieve(order.stripe_session, api_key=settings.STRIPE_SECRET_KEY)
        if s.payment_status == "paid":
            mark_paid(order.stripe_session, s.payment_intent)
            messages.success(request, "Payment received")
    except stripe.StripeError:
        messages.error(request, "We could not confirm the payment yet.")
    return redirect("orders")

@csrf_exempt
def webhook(request):
    if not settings.STRIPE_WEBHOOK_SECRET: return HttpResponse(status=503)
    try:
        event = stripe.Webhook.construct_event(request.body, request.headers.get("Stripe-Signature", ""), settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponse(status=400)
    obj = event["data"]["object"]
    if event["type"] == "checkout.session.completed" and obj["payment_status"] == "paid":
        mark_paid(obj["id"], obj["payment_intent"])
    elif event["type"] == "checkout.session.expired":
        order = Order.objects.filter(stripe_session=obj["id"], paid=False).first()
        if order: services.close(order, "cancelled")
    return HttpResponse(status=200)

@login_required
def demo_pay(request, pk):
    """Stand-in payment page. No card details are read or stored."""
    if settings.STRIPE_SECRET_KEY: return redirect("orders")
    order = get_object_or_404(request.user.orders, pk=pk, payment_method="card", paid=False, status="pending")
    if request.method == "POST":
        if request.POST.get("outcome") == "success":
            order.paid, order.status = True, "processing"
            order.save(update_fields=["paid", "status"])
            messages.success(request, "Demo payment successful")
            return redirect("orders")
        messages.error(request, "Demo card declined. Try again or cancel the order.")
        return redirect("demo_pay", pk=pk)
    return render(request, "store/demo_pay.html", {"order": order})
