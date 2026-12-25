from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from .models import Order, Notification

@receiver(post_save, sender=User)
def welcome(sender, instance, created, **kwargs):
    if created and instance.email:
        send_mail("Welcome to Nexora", "Your account is ready.", None, [instance.email], fail_silently=True)

@receiver(pre_save, sender=Order)
def status_changed(sender, instance, **kwargs):
    old = Order.objects.filter(pk=instance.pk).values_list("status", flat=True).first() if instance.pk else None
    if old and old != instance.status:
        text = f"Order #{instance.pk} is now {instance.status}."
        Notification.objects.create(user_id=instance.user_id, text=text)
        if instance.user.email:
            send_mail("Order update", text, None, [instance.user.email], fail_silently=True)
