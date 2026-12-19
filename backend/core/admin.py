from django.contrib import admin

from .models import AIUsage, ApplicationLetter, CVDocument, CVTemplate, Profile, Subscription


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "full_name", "location", "career_level", "email_verified", "updated_at")
    list_filter = ("email_verified", "career_level")
    search_fields = ("user__username", "user__email", "full_name")


@admin.register(CVTemplate)
class CVTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "category", "is_active")
    list_filter = ("is_active", "category")


@admin.register(CVDocument)
class CVDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "target_company", "updated_at")
    search_fields = ("title", "user__username", "target_company")


@admin.register(ApplicationLetter)
class ApplicationLetterAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "company", "updated_at")
    search_fields = ("title", "user__username", "company")


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "plan", "provider", "expires_at")
    list_filter = ("status", "plan", "provider")
    search_fields = ("user__username", "user__email", "provider_reference")


@admin.register(AIUsage)
class AIUsageAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "created_at")
    list_filter = ("kind",)
    date_hierarchy = "created_at"