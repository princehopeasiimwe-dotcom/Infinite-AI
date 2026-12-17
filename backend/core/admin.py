from django.contrib import admin
from .models import Profile,CVTemplate,CVDocument,ApplicationLetter,Subscription
admin.site.register([Profile,CVTemplate,CVDocument,ApplicationLetter,Subscription])
