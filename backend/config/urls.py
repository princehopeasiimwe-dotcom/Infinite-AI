from django.contrib import admin
from django.urls import include, path
from django.http import JsonResponse
from rest_framework_simplejwt.views import TokenRefreshView

from core.views import LoginView, RegisterView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/register/", RegisterView.as_view()),
    path("api/auth/token/", LoginView.as_view()),
    path("api/auth/token/refresh/", TokenRefreshView.as_view()),
    path("api/", include("core.urls")),
]
def home(request):
    return JsonResponse({
        "message": "CareerForge AI API is running successfully",
        "status": "online"
    })


urlpatterns = [
    path("", home, name="home"),
    path("admin/", admin.site.urls),

]