from django.core.cache import cache
from django.http import HttpResponse

PATHS = ("/accounts/login/", "/accounts/password_reset/", "/admin/login/", "/api/login/", "/api/register/", "/signup/", "/contact/", "/subscribe/")

def rate_limit(get_response):
    def middleware(request):
        if request.method == "POST" and request.path in PATHS:
            ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[-1].strip()
            key = f"rl:{ip}:{request.path}"
            cache.add(key, 0, 60)
            if cache.incr(key) > 10:
                return HttpResponse("Too many attempts. Try again in a minute.", status=429)
        return get_response(request)
    return middleware
