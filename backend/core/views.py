import hmac
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .ai import AIError, ai_enabled, generate_cv, generate_letter, read_advert
from .documents import make_docx, make_pdf
from .emails import (send_password_reset_email, send_verification_email, user_from_reset_token,
                     user_from_verify_token)
from .models import ApplicationLetter, CVDocument, CVTemplate, Job, Profile, Subscription
from .jobs import SOURCES, refresh_jobs
from .matching import profile_ready, profile_terms, score_job
from .security import revoke_all_tokens
from .serializers import (ChangePasswordSerializer, CVSerializer, LetterSerializer, PasswordResetConfirmSerializer,
                          PasswordResetRequestSerializer, ProfileSerializer, RegisterSerializer,
                          SubscriptionSerializer, TemplateSerializer, _validated_new_password)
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

    def perform_create(self, serializer):
        user = serializer.save()
        send_verification_email(user)  # never raises; failures are logged


class LoginView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class LogoutView(APIView):
    """Revoke a refresh token. Always answers 200 so it is safe to call with an expired token."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, r):
        token = r.data.get("refresh")
        if isinstance(token, str) and token:
            try:
                RefreshToken(token).blacklist()
            except TokenError:
                pass
        return Response({"detail": "Signed out."})


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "verify"

    def post(self, r):
        token = r.data.get("token")
        user = user_from_verify_token(token) if isinstance(token, str) else None
        if user is None:
            return Response({"detail": "This verification link is invalid or has expired."}, status=400)
        Profile.objects.filter(user=user).update(email_verified=True)
        return Response({"detail": "Email verified."})


class ResendVerificationView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle, ScopedRateThrottle]
    throttle_scope = "verify"

    def post(self, r):
        if _profile(r.user).email_verified:
            return Response({"detail": "Your email is already verified."})
        send_verification_email(r.user)
        return Response({"detail": "Verification email sent."})


class PasswordResetRequestView(APIView):
    """Always answers the same way, so it cannot be used to discover which emails have accounts."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reset"

    def post(self, r):
        s = PasswordResetRequestSerializer(data=r.data)
        s.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=s.validated_data["email"].strip(), is_active=True).first()
        if user:
            send_password_reset_email(user)
        return Response({"detail": "If an account exists for that email, a reset link has been sent."})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reset"

    def post(self, r):
        s = PasswordResetConfirmSerializer(data=r.data)
        s.is_valid(raise_exception=True)
        user = user_from_reset_token(s.validated_data["uid"], s.validated_data["token"])
        if user is None:
            return Response({"detail": "This reset link is invalid or has expired."}, status=400)
        try:
            _validated_new_password(s.validated_data["password"], user)
        except ValidationError as exc:
            return Response({"password": exc.detail}, status=400)
        user.set_password(s.validated_data["password"])
        user.save(update_fields=["password"])  # also invalidates this reset link
        revoke_all_tokens(user)
        return Response({"detail": "Password updated. You can now sign in."})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, r):
        s = ChangePasswordSerializer(data=r.data, context={"request": r})
        s.is_valid(raise_exception=True)
        r.user.set_password(s.validated_data["new_password"])
        r.user.save(update_fields=["password"])
        revoke_all_tokens(r.user)
        return Response({"detail": "Password changed. Please sign in again."})


class AccountView(APIView):
    """GET: basic account info. DELETE: permanently delete the account and all of its data."""
    permission_classes = [IsAuthenticated]

    def get(self, r):
        return Response({"username": r.user.get_username(), "email": r.user.email,
                         "email_verified": _profile(r.user).email_verified,
                         # The frontend only nags about verification when it actually blocks AI generation.
                         "verification_required": bool(settings.REQUIRE_VERIFIED_EMAIL and ai_enabled())})

    def delete(self, r):
        password = r.data.get("password")
        if not isinstance(password, str) or not r.user.check_password(password):
            return Response({"detail": "Password is incorrect."}, status=400)
        r.user.delete()  # cascades to profile, CVs, letters, subscription, usage
        return Response(status=204)


class AccountExportView(APIView):
    """Download everything we hold about the user, as JSON (a data-access request)."""
    permission_classes = [IsAuthenticated]

    def get(self, r):
        p = _profile(r.user)
        data = {
            "account": {"username": r.user.get_username(), "email": r.user.email,
                        "joined": r.user.date_joined, "email_verified": p.email_verified,
                        "terms_accepted_at": p.terms_accepted_at},
            "profile": ProfileSerializer(p).data,
            "cvs": CVSerializer(CVDocument.objects.filter(user=r.user), many=True).data,
            "letters": LetterSerializer(ApplicationLetter.objects.filter(user=r.user), many=True).data,
            "subscription": SubscriptionSerializer(_subscription(r.user)).data,
            "ai_usage": usage_summary(r.user),
        }
        response = Response(data)
        response["Content-Disposition"] = 'attachment; filename="infinite-ai-my-data.json"'
        return response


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
        """A refusal if the user may not spend AI credits right now (demo mode is free)."""
        if not ai_enabled():
            return None
        if settings.REQUIRE_VERIFIED_EMAIL and not user.is_staff and not _profile(user).email_verified:
            return Response({"detail": "Please verify your email address before generating with AI. "
                                       "Check your inbox, or request a new link.",
                             "code": "email_not_verified"}, status=403)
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
    template = getattr(getattr(obj, "template", None), "slug", None)  # letters have no template
    if fmt == "docx" and not sub.is_active:
        # A watermark in an editable Word file is trivial to delete, so DOCX is a Premium feature.
        return Response({"detail": "DOCX export is available to Premium members. Free accounts can export PDF."},
                        status=403)
    maker = make_pdf if fmt == "pdf" else make_docx
    data = maker(_profile(request.user), obj.content or {}, kind, not sub.is_active, request.user.email, template)
    response = HttpResponse(data.getvalue(), content_type=MIME[fmt])
    response["Content-Disposition"] = f'attachment; filename="infinite-ai-{kind}-{obj.pk}.{fmt}"'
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


def _image_type(head):
    """The real image type from the file's first bytes (the filename and declared type are not trusted)."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


class ReadAdvert(APIView):
    """Photo or flyer of a job advert in, job title / company / description text out.
    Does not use up a monthly generation: the user reviews the text, then generates as usual."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle, ScopedRateThrottle]
    throttle_scope = "ai"
    parser_classes = [MultiPartParser]

    def post(self, r):
        upload = r.FILES.get("image")
        if upload is None:
            return Response({"detail": "Please choose a photo or image of the advert."}, status=400)
        if upload.size > settings.MAX_ADVERT_IMAGE_BYTES:
            return Response({"detail": "That image is too large. Please use one under "
                                       f"{settings.MAX_ADVERT_IMAGE_BYTES // (1024 * 1024)} MB."}, status=400)
        data = upload.read()
        mime = _image_type(data[:16])
        if not mime:
            return Response({"detail": "Unsupported file. Please upload a JPG, PNG or WebP image."}, status=400)
        if ai_enabled() and settings.REQUIRE_VERIFIED_EMAIL and not r.user.is_staff \
                and not _profile(r.user).email_verified:
            return Response({"detail": "Please verify your email address before using AI.",
                             "code": "email_not_verified"}, status=403)
        try:
            return Response(read_advert(data, mime))
        except AIError:
            return Response({"detail": "Could not read the advert right now. Please try again, "
                                       "or paste the text instead."}, status=502)


# --- Jobs ------------------------------------------------------------------------------------
SOURCE_LABELS = {"reliefweb": "ReliefWeb", "jooble": "Jooble"}


def _job_data(job, full=False):
    data = {"id": job.id, "title": job.title, "company": job.company, "location": job.location,
            "source": job.source, "source_label": SOURCE_LABELS.get(job.source, job.source), "url": job.url,
            "posted_at": job.posted_at, "closing_at": job.closing_at}
    if full:
        data["description"] = job.description
    else:  # the list only shows a short excerpt; the full text opens at the original site
        data["excerpt"] = " ".join(job.description.split())[:280]
    return data


class JobList(APIView):
    """Open vacancies ranked by how well they fit the signed-in user's profile."""
    permission_classes = [IsAuthenticated]

    def get(self, r):
        terms = profile_terms(_profile(r.user))
        if not profile_ready(terms):
            return Response({"profile_ready": False, "results": [], "total": 0})
        try:
            min_score = max(0, min(100, int(r.query_params.get("min_score", 20))))
            offset = max(0, int(r.query_params.get("offset", 0)))
        except ValueError:
            return Response({"detail": "Invalid number."}, status=400)
        q = " ".join(str(r.query_params.get("q", "")).lower().split())[:80]
        jobs = Job.objects.filter(is_active=True).order_by("-posted_at", "-id")[:800]
        scored = []
        for job in jobs:
            if q and q not in f"{job.title} {job.company} {job.location}".lower():
                continue
            score, matched = score_job(terms, job)
            if score >= min_score:
                scored.append((score, job, matched))
        scored.sort(key=lambda t: t[0], reverse=True)  # stable: newest first among equal scores
        page = [{**_job_data(j), "match": s, "matched": m} for s, j, m in scored[offset:offset + 30]]
        return Response({"profile_ready": True, "results": page, "total": len(scored)})


class JobDetail(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, r, pk):
        job = Job.objects.filter(pk=pk, is_active=True).first()
        if job is None:
            return Response({"detail": "This job is no longer available."}, status=404)
        return Response(_job_data(job, full=True))


class JobsRefresh(APIView):
    """Called by an outside scheduler (see README) with the secret token; there is no user login here."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"  # same strict limit as sign-in, so guessing the token is impractical

    def post(self, r):
        expected = settings.JOBS_REFRESH_TOKEN
        given = r.headers.get("X-Refresh-Token", "")
        if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
            return Response({"detail": "Not found."}, status=404)  # do not reveal that the endpoint exists
        source = r.query_params.get("source", "all")
        if source != "all" and source not in SOURCES:
            return Response({"detail": "Unknown source."}, status=400)
        return Response(refresh_jobs(source))


# --- Dashboard -------------------------------------------------------------------------------
class Dashboard(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, r):
        p = Profile.objects.filter(user=r.user).first()
        return Response({
            "cv_count": CVDocument.objects.filter(user=r.user).count(),
            "letter_count": ApplicationLetter.objects.filter(user=r.user).count(),
            "profile_complete": bool(p and p.full_name),
            "email_verified": bool(p and p.email_verified),
            "subscription": SubscriptionSerializer(_subscription(r.user)).data,
            "ai_usage": usage_summary(r.user),
        })