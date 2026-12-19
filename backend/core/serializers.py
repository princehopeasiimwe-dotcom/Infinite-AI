from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .models import ApplicationLetter, CVDocument, CVTemplate, Profile, Subscription
from .validators import clean_cv_content, clean_letter_content, clean_profile_list


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    full_name = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=180)
    email = serializers.EmailField(required=True)
    accept_terms = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = User
        fields = ("id", "username", "email", "password", "full_name", "accept_terms")

    def validate_username(self, value):
        value = value.strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        candidate = User(username=attrs.get("username", ""), email=attrs.get("email", ""))
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        if settings.REQUIRE_TERMS_ACCEPTANCE and not attrs.get("accept_terms"):
            raise serializers.ValidationError({"accept_terms": "You must accept the terms and privacy policy."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        name = validated_data.pop("full_name", "").strip()
        accepted = validated_data.pop("accept_terms", False)
        user = User.objects.create_user(**validated_data)  # signal creates Profile + Subscription
        updates = {}
        if name:
            updates["full_name"] = name
        if accepted:
            updates["terms_accepted_at"] = timezone.now()
        if updates:
            Profile.objects.filter(user=user).update(**updates)
        return user


def _validated_new_password(value, user):
    try:
        validate_password(value, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return value


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(write_only=True)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_old_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        return _validated_new_password(value, self.context["request"].user)


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        exclude = ("user", "updated_at")
        # Server-controlled: a user must never be able to mark themselves verified.
        read_only_fields = ("email_verified", "terms_accepted_at")

    def validate_education(self, v): return clean_profile_list("education", v)
    def validate_experience(self, v): return clean_profile_list("experience", v)
    def validate_skills(self, v): return clean_profile_list("skills", v)
    def validate_certifications(self, v): return clean_profile_list("certifications", v)
    def validate_projects(self, v): return clean_profile_list("projects", v)
    def validate_languages(self, v): return clean_profile_list("languages", v)
    def validate_references(self, v): return clean_profile_list("references", v)


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = CVTemplate
        fields = ("id", "name", "slug", "category", "description")


class CVSerializer(serializers.ModelSerializer):
    template_name = serializers.CharField(source="template.name", read_only=True, default="")
    template = serializers.PrimaryKeyRelatedField(
        queryset=CVTemplate.objects.filter(is_active=True), required=False, allow_null=True
    )

    class Meta:
        model = CVDocument
        fields = ("id", "title", "target_role", "target_company", "job_description", "template",
                  "template_name", "content", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at", "template_name")

    def validate_job_description(self, value):
        if len(value) > 12000:
            raise serializers.ValidationError("Job description is too long (maximum 12000 characters).")
        return value

    def validate_content(self, value):
        return clean_cv_content(value)


class LetterSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationLetter
        fields = ("id", "cv", "title", "target_role", "company", "content", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_cv(self, value):
        # A letter may only be linked to one of the caller's own CVs.
        if value is not None and value.user_id != self.context["request"].user.id:
            raise serializers.ValidationError("Invalid CV.")
        return value

    def validate_content(self, value):
        return clean_letter_content(value)


class SubscriptionSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = Subscription
        fields = ("status", "plan", "provider", "started_at", "expires_at", "is_active")