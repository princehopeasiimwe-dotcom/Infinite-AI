from django.urls import path

from .views import (AccountExportView, AccountView, ChangePasswordView, CVDetail, CVExport, CVList, Dashboard,
                    DevActivate, GenerateCV, GenerateLetter, Health, LetterDetail, LetterExport, LetterList,
                    JobDetail, JobList, JobsRefresh, ProfileView, ReadAdvert, SubscriptionView, Templates)

urlpatterns = [
    path("health/", Health.as_view()),
    path("account/", AccountView.as_view()),
    path("account/export/", AccountExportView.as_view()),
    path("account/change-password/", ChangePasswordView.as_view()),
    path("profile/", ProfileView.as_view()),
    path("dashboard/", Dashboard.as_view()),
    path("templates/", Templates.as_view()),
    path("cvs/", CVList.as_view()),
    path("cvs/<int:pk>/", CVDetail.as_view()),
    path("cvs/<int:pk>/export/", CVExport.as_view()),
    path("letters/", LetterList.as_view()),
    path("letters/<int:pk>/", LetterDetail.as_view()),
    path("letters/<int:pk>/export/", LetterExport.as_view()),
    path("ai/generate-cv/", GenerateCV.as_view()),
    path("ai/generate-letter/", GenerateLetter.as_view()),
    path("ai/read-advert/", ReadAdvert.as_view()),
    path("jobs/", JobList.as_view()),
    path("jobs/refresh/", JobsRefresh.as_view()),
    path("jobs/<int:pk>/", JobDetail.as_view()),
    path("subscription/", SubscriptionView.as_view()),
    path("subscription/dev-activate/", DevActivate.as_view()),
]