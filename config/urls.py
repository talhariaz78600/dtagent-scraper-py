from django.http import JsonResponse
from django.urls import path


def health_check(request):
    return JsonResponse({"status": "ok", "service": "news-scraper"})


urlpatterns = [
    path("health/", health_check, name="health"),
]
