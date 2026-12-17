import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .ai import AIError, ai_enabled, generate_cv, generate_letter
from .documents import make_docx, make_pdf
from .models import ApplicationLetter, CVDocument, CVTemplate, Profile, Subscription
from .serializers import (CVSerializer, LetterSerializer, ProfileSerializer, RegisterSerializer,
                          SubscriptionSerializer, TemplateSerializer)
from .usage import record_usage, usage_summary
from .validators import clean_text

logger = logging.getLogger(__name__)

MAX_JOB_DESCRIPTION = 12000
MAX_ROLE = 150


def _profile(user):
    return Profile.objects.get_or_create(user=user)[0]


def _subscription(user):
    return Subscription.objects.get_or_create(user=user)[0]


def _field(request, name, max_len):
    """A trimmed text field from the request body; rejects non-text and over-long values."""
    return clean_text(request.data.get(name), name.replace("_", " ").capitalize(), max_len)


# --- Auth ------------------------------------------------------------------------------------
class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"


class LoginView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class AccountView(APIView):
    """GET: basic account info. DELETE: permanently delete the account and all of its data."""
    permission_classes = [IsAuthenticated]

    def get(self, r):
        return Response({"username": r.user.get_username(), "email": r.user.email})

    def delete(self, r):
        password = r.data.get("password")
        if not isinstance(password, str) or not r.user.check_password(password):
            return Response({"detail": "Password is incorrect."}, status=400)
        r.user.delete()  # cascades to profile, CVs, letters, subscription, usage
        return Response(status=204)


class Health(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, r):
        return Response({"status": "ok"})


# --- Profile / documents ---------------------------------------------------------------------
class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, r):
        return Response(ProfileSerializer(_profile(r.user)).data)

    def patch(self, r):
        s = ProfileSerializer(_profile(r.user), data=r.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class CVList(generics.ListCreateAPIView):
    serializer_class = CVSerializer

    def get_queryset(self):
        return CVDocument.objects.filter(user=self.request.user).select_related("template").order_by("-updated_at")

    def perform_create(self, s):
        s.save(user=self.request.user)


class CVDetail(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CVSerializer

    def get_queryset(self):
        return CVDocument.objects.filter(user=self.request.user).select_related("template")


class LetterList(generics.ListCreateAPIView):
    serializer_class = LetterSerializer

    def get_queryset(self):
        return ApplicationLetter.objects.filter(user=self.request.user).order_by("-updated_at")

    def perform_create(self, s):
        s.save(user=self.request.user)


class LetterDetail(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = LetterSerializer

    def get_queryset(self):
        return ApplicationLetter.objects.filter(user=self.request.user)


class Templates(generics.ListAPIView):
    serializer_class = TemplateSerializer
    queryset = CVTemplate.objects.filter(is_active=True).order_by("name")


# --- AI generation ---------------------------------------------------------------------------
class _GenerateBase(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle, ScopedRateThrottle]
    throttle_scope = "ai"
    kind = ""

    def quota_response(self, user):
        """A 429 response if the user is out of AI generations this month (demo mode is free)."""
        if not ai_enabled():
            return None
        u = usage_summary(user)
        if u["remaining"] <= 0:
            return Response({"detail": f"You have used all {u['limit']} AI generations for this month.",
                             "usage": u}, status=429)
        return None

    def run_ai(self, user, fn, *args):
        """Run a generator; count it against the quota only when the real AI answered."""
        try:
            content = fn(*args)
        except AIError:
            return None, Response({"detail": "The AI service is unavailable right now. Please try again shortly."},
                                  status=502)
        if ai_enabled():
            record_usage(user, self.kind)
        return content, None


class GenerateCV(_GenerateBase):
    kind = "cv"

    def post(self, r):
        p = _profile(r.user)
        role = _field(r, "target_role", MAX_ROLE)
        if not role:
            return Response({"detail": "Target role is required."}, status=400)
        if not p.full_name:
            return Response({"detail": "Add your full name to your profile first."}, status=400)
        company = _field(r, "target_company", MAX_ROLE)
        job = _field(r, "job_description", MAX_JOB_DESCRIPTION)
        slug = _field(r, "template_slug", 100) or "modern"
        blocked = self.quota_response(r.user)
        if blocked:
            return blocked
        content, error = self.run_ai(r.user, generate_cv, p, role, company, job)
        if error:
            return error
        template = CVTemplate.objects.filter(slug=slug, is_active=True).first()
        obj = CVDocument.objects.create(user=r.user, title=f"{role} CV", target_role=role, target_company=company,
                                        job_description=job, template=template, content=content)
        return Response(CVSerializer(obj).data, status=201)


class GenerateLetter(_GenerateBase):
    kind = "letter"

    def post(self, r):
        p = _profile(r.user)
        role = _field(r, "target_role", MAX_ROLE)
        if not role:
            return Response({"detail": "Target role is required."}, status=400)
        if not p.full_name:
            return Response({"detail": "Add your full name to your profile first."}, status=400)
        company = _field(r, "company", MAX_ROLE)
        job = _field(r, "job_description", MAX_JOB_DESCRIPTION)
        cv = None
        cv_id = r.data.get("cv_id")
        if cv_id not in (None, ""):
            try:
                cv = CVDocument.objects.filter(pk=int(cv_id), user=r.user).first()
            except (TypeError, ValueError):
                cv = None
            if cv is None:
                return Response({"detail": "CV not found."}, status=400)
        blocked = self.quota_response(r.user)
        if blocked:
            return blocked
        content, error = self.run_ai(r.user, generate_letter, p, role, company, job, cv.content if cv else None)
        if error:
            return error
        obj = ApplicationLetter.objects.create(user=r.user, cv=cv, title=f"{role} Application Letter",
                                               target_role=role, company=company, content=content)
        return Response(LetterSerializer(obj).data, status=201)


# --- Subscription ----------------------------------------------------------------------------
class SubscriptionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, r):
        return Response(SubscriptionSerializer(_subscription(r.user)).data)


class DevActivate(APIView):
    """Development helper only. Hidden (404) unless DEBUG is on. Never a payment."""
    permission_classes = [IsAuthenticated]

    def post(self, r):
        if not settings.DEBUG:
            return Response({"detail": "Unavailable."}, status=404)
        s = _subscription(r.user)
        s.status, s.plan, s.provider = "active", "premium", "development"
        s.started_at = timezone.now()
        s.expires_at = timezone.now() + timedelta(days=30)
        s.save()
        return Response(SubscriptionSerializer(s).data)


# --- Export ----------------------------------------------------------------------------------
MIME = {"pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def export_doc(request, obj, kind, fmt):
    sub = _subscription(request.user)
    if fmt == "docx" and not sub.is_active:
        # A watermark in an editable Word file is trivial to delete, so DOCX is a Premium feature.
        return Response({"detail": "DOCX export is available to Premium members. Free accounts can export PDF."},
                        status=403)
    maker = make_pdf if fmt == "pdf" else make_docx
    data = maker(_profile(request.user), obj.content or {}, kind, not sub.is_active, request.user.email)
    response = HttpResponse(data.getvalue(), content_type=MIME[fmt])
    response["Content-Disposition"] = f'attachment; filename="careerforge-{kind}-{obj.pk}.{fmt}"'
    return response


class _ExportBase(APIView):
    permission_classes = [IsAuthenticated]
    model = None
    kind = ""

    def get(self, r, pk):
        obj = self.model.objects.filter(pk=pk, user=r.user).first()
        if not obj:
            return Response({"detail": "Not found."}, status=404)
        fmt = r.query_params.get("format", "pdf").lower()
        if fmt not in MIME:
            return Response({"detail": "Use pdf or docx."}, status=400)
        return export_doc(r, obj, self.kind, fmt)


class CVExport(_ExportBase):
    model, kind = CVDocument, "cv"


class LetterExport(_ExportBase):
    model, kind = ApplicationLetter, "letter"


# --- Dashboard -------------------------------------------------------------------------------
class Dashboard(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, r):
        p = Profile.objects.filter(user=r.user).first()
        return Response({
            "cv_count": CVDocument.objects.filter(user=r.user).count(),
            "letter_count": ApplicationLetter.objects.filter(user=r.user).count(),
            "profile_complete": bool(p and p.full_name),
            "subscription": SubscriptionSerializer(_subscription(r.user)).data,
            "ai_usage": usage_summary(r.user),
        })