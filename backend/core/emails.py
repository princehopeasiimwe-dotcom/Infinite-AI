"""Transactional emails: address verification and password reset.

Links point at the frontend (settings.FRONTEND_URL). Sending never raises: a mail-server outage must
not make sign-up or "forgot password" return a 500; it is logged instead.
"""
import logging
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

logger = logging.getLogger(__name__)

VERIFY_SALT = "core.verify-email"
VERIFY_MAX_AGE = 3 * 24 * 3600  # 3 days


def make_verify_token(user):
    # The email is part of the payload, so changing the address invalidates old links.
    return signing.dumps({"uid": user.pk, "email": user.email}, salt=VERIFY_SALT)


def user_from_verify_token(token):
    """Return the user a verification token belongs to, or None if it is invalid, expired or stale."""
    try:
        data = signing.loads(token, salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)
        return User.objects.filter(pk=data["uid"], email__iexact=data["email"], is_active=True).first()
    except (signing.BadSignature, KeyError, TypeError):
        return None


def user_from_reset_token(uid, token):
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)), is_active=True)
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        return None
    return user if default_token_generator.check_token(user, token) else None


def _name(user):
    profile = getattr(user, "profile", None)
    return (profile.full_name if profile and profile.full_name else user.get_username())


def _send(user, subject, body):
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
        return True
    except Exception:
        logger.exception("Could not send email %r to user %s", subject, user.pk)
        return False


def send_verification_email(user):
    link = f"{settings.FRONTEND_URL}/verify-email?token={quote(make_verify_token(user), safe='')}"
    return _send(user, "Verify your email for CareerForge AI",
                 f"Hello {_name(user)},\n\nPlease confirm your email address to start generating CVs:\n\n{link}\n\n"
                 "This link works for 3 days. If you did not create an account, you can ignore this email.\n")


def send_password_reset_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={quote(default_token_generator.make_token(user), safe='')}"
    return _send(user, "Reset your CareerForge AI password",
                 f"Hello {_name(user)},\n\nUse this link to choose a new password:\n\n{link}\n\n"
                 "The link works once and expires after a few days. If you did not ask for this, ignore this email; "
                 "your password has not changed.\n")