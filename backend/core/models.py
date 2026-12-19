from django.conf import settings
from django.db import models
from django.utils import timezone


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=180, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    location = models.CharField(max_length=120, blank=True)
    headline = models.CharField(max_length=180, blank=True)
    website = models.URLField(blank=True)
    linkedin = models.URLField(blank=True)
    career_level = models.CharField(max_length=30, default="graduate")
    professional_summary = models.TextField(blank=True)
    education = models.JSONField(default=list, blank=True)
    experience = models.JSONField(default=list, blank=True)
    skills = models.JSONField(default=list, blank=True)
    certifications = models.JSONField(default=list, blank=True)
    projects = models.JSONField(default=list, blank=True)
    languages = models.JSONField(default=list, blank=True)
    references = models.JSONField(default=list, blank=True)
    email_verified = models.BooleanField(default=False)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.full_name or self.user.get_username()


class CVTemplate(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    category = models.CharField(max_length=40, default="standard")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class CVDocument(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cvs")
    title = models.CharField(max_length=180)
    target_role = models.CharField(max_length=180, blank=True)
    target_company = models.CharField(max_length=180, blank=True)
    job_description = models.TextField(blank=True)
    template = models.ForeignKey(CVTemplate, null=True, blank=True, on_delete=models.SET_NULL)
    content = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class ApplicationLetter(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="letters")
    cv = models.ForeignKey(CVDocument, null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField(max_length=180)
    target_role = models.CharField(max_length=180, blank=True)
    company = models.CharField(max_length=180, blank=True)
    content = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class Subscription(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscription")
    status = models.CharField(max_length=20, default="free")
    plan = models.CharField(max_length=40, default="free")
    provider = models.CharField(max_length=40, blank=True)
    provider_reference = models.CharField(max_length=180, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_active(self):
        return self.status == "active" and (self.expires_at is None or self.expires_at > timezone.now())

    def __str__(self):
        return f"{self.user} ({self.status})"


class AIUsage(models.Model):
    """One row per successful real-AI generation; used to enforce monthly quotas."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_usage")
    kind = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "created_at"])]

    def __str__(self):
        return f"{self.user} {self.kind} {self.created_at:%Y-%m-%d}"


class Job(models.Model):
    """A vacancy collected from an outside job feed. We store a normalised copy and always link back to the source."""
    source = models.CharField(max_length=20)            # "reliefweb" or "jooble"
    external_id = models.CharField(max_length=120)
    title = models.CharField(max_length=255)
    company = models.CharField(max_length=255, blank=True)
    location = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    url = models.URLField(max_length=1000)
    posted_at = models.DateTimeField(null=True, blank=True)
    closing_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "external_id"], name="unique_job_per_source")]
        indexes = [models.Index(fields=["is_active", "-posted_at"])]

    def __str__(self):
        return f"{self.title} ({self.source})"