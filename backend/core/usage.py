"""Monthly AI generation quota (the real cost driver of the product)."""
from django.conf import settings
from django.utils import timezone

from .models import AIUsage, Subscription


def _month_start():
    return timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def monthly_limit(user):
    sub = Subscription.objects.filter(user=user).first()
    return settings.AI_MONTHLY_LIMIT_PREMIUM if sub and sub.is_active else settings.AI_MONTHLY_LIMIT_FREE


def used_this_month(user):
    return AIUsage.objects.filter(user=user, created_at__gte=_month_start()).count()


def usage_summary(user):
    limit = monthly_limit(user)
    used = used_this_month(user)
    return {"used": used, "limit": limit, "remaining": max(limit - used, 0)}


def record_usage(user, kind):
    AIUsage.objects.create(user=user, kind=kind)