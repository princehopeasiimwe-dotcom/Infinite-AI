from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenRefreshView
from django.http import JsonResponse
def root(request):
    return JsonResponse({"service": "CareerForge AI API", "status": "ok"})


from core.views import (LoginView, LogoutView, PasswordResetConfirmView, PasswordResetRequestView, RegisterView,
                        ResendVerificationView, VerifyEmailView)

urlpatterns = [
    path("", root),
    path("admin/", admin.site.urls),
    path("api/auth/register/", RegisterView.as_view()),
    path("api/auth/token/", LoginView.as_view()),
    path("api/auth/token/refresh/", TokenRefreshView.as_view()),
    path("api/auth/logout/", LogoutView.as_view()),
    path("api/auth/verify-email/", VerifyEmailView.as_view()),
    path("api/auth/resend-verification/", ResendVerificationView.as_view()),
    path("api/auth/password-reset/", PasswordResetRequestView.as_view()),
    path("api/auth/password-reset/confirm/", PasswordResetConfirmView.as_view()),
    path("api/", include("core.urls")),
]