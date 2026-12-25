from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST
from .models import Ticket, Subscriber

class TicketForm(forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ["email", "subject", "message"]

def contact(request):
    form = TicketForm(request.POST or None, initial={"email": getattr(request.user, "email", "")})
    if form.is_valid():
        ticket = form.save(commit=False)
        if request.user.is_authenticated: ticket.user = request.user
        ticket.save()
        messages.success(request, "Message sent")
        return redirect("contact")
    tickets = Ticket.objects.filter(user=request.user).order_by("-id") if request.user.is_authenticated else []
    return render(request, "store/contact.html", {"form": form, "tickets": tickets})

@require_POST
def subscribe(request):
    email = forms.EmailField(required=False)
    try:
        value = email.clean(request.POST.get("email", ""))
    except forms.ValidationError:
        value = ""
    if value: Subscriber.objects.get_or_create(email=value.lower())
    messages.success(request, "Subscribed" if value else "Enter a valid email address")
    return redirect("home")

@login_required
def notifications(request):
    return render(request, "store/notifications.html", {"notes": request.user.notifications.all()[:30]})
