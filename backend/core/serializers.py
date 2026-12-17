from django.contrib.auth.models import User
from rest_framework import serializers
from .models import Profile,CVDocument,ApplicationLetter,CVTemplate,Subscription
class RegisterSerializer(serializers.ModelSerializer):
    password=serializers.CharField(write_only=True,min_length=8); full_name=serializers.CharField(write_only=True,required=False,allow_blank=True)
    class Meta:
        model=User; fields=("id","username","email","password","full_name")
    def create(self,validated_data):
        name=validated_data.pop("full_name",""); user=User.objects.create_user(**validated_data)
        Profile.objects.create(user=user,full_name=name); Subscription.objects.create(user=user); return user
class ProfileSerializer(serializers.ModelSerializer):
    class Meta: model=Profile; exclude=("user","updated_at")
class TemplateSerializer(serializers.ModelSerializer):
    class Meta: model=CVTemplate; fields=("id","name","slug","category","description")
class CVSerializer(serializers.ModelSerializer):
    template_name=serializers.CharField(source="template.name",read_only=True)
    class Meta:
        model=CVDocument; fields=("id","title","target_role","target_company","job_description","template","template_name","content","created_at","updated_at")
        read_only_fields=("id","created_at","updated_at","template_name")
class LetterSerializer(serializers.ModelSerializer):
    class Meta:
        model=ApplicationLetter; fields=("id","cv","title","target_role","company","content","created_at","updated_at")
        read_only_fields=("id","created_at","updated_at")
class SubscriptionSerializer(serializers.ModelSerializer):
    is_active=serializers.BooleanField(read_only=True)
    class Meta: model=Subscription; fields=("status","plan","provider","started_at","expires_at","is_active")
