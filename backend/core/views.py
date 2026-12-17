from datetime import timedelta
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.utils import timezone
from django.conf import settings
from rest_framework import generics,permissions
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .models import Profile,CVDocument,ApplicationLetter,CVTemplate,Subscription
from .serializers import RegisterSerializer,ProfileSerializer,CVSerializer,LetterSerializer,TemplateSerializer,SubscriptionSerializer
from .ai import generate_cv,generate_letter
from .documents import make_pdf,make_docx
class RegisterView(generics.CreateAPIView):
    queryset=User.objects.all(); serializer_class=RegisterSerializer; permission_classes=[permissions.AllowAny]
class ProfileView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,r): return Response(ProfileSerializer(Profile.objects.get_or_create(user=r.user)[0]).data)
    def patch(self,r):
        p=Profile.objects.get_or_create(user=r.user)[0]; s=ProfileSerializer(p,data=r.data,partial=True); s.is_valid(raise_exception=True); s.save(); return Response(s.data)
class CVList(generics.ListCreateAPIView):
    serializer_class=CVSerializer
    def get_queryset(self): return CVDocument.objects.filter(user=self.request.user).order_by("-updated_at")
    def perform_create(self,s): s.save(user=self.request.user)
class CVDetail(generics.RetrieveUpdateDestroyAPIView):
    serializer_class=CVSerializer
    def get_queryset(self): return CVDocument.objects.filter(user=self.request.user)
class LetterList(generics.ListCreateAPIView):
    serializer_class=LetterSerializer
    def get_queryset(self): return ApplicationLetter.objects.filter(user=self.request.user).order_by("-updated_at")
    def perform_create(self,s): s.save(user=self.request.user)
class LetterDetail(generics.RetrieveUpdateDestroyAPIView):
    serializer_class=LetterSerializer
    def get_queryset(self): return ApplicationLetter.objects.filter(user=self.request.user)
class Templates(generics.ListAPIView):
    serializer_class=TemplateSerializer; queryset=CVTemplate.objects.filter(is_active=True)
class GenerateCV(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,r):
        p=Profile.objects.get_or_create(user=r.user)[0]; role=str(r.data.get("target_role","")).strip()
        if not role: return Response({"detail":"Target role is required."},status=400)
        if not p.full_name: return Response({"detail":"Add your full name to your profile first."},status=400)
        company=str(r.data.get("target_company","")).strip(); job=str(r.data.get("job_description",""))[:12000]
        content=generate_cv(p,role,company,job); template=CVTemplate.objects.filter(slug=r.data.get("template_slug","modern"),is_active=True).first()
        obj=CVDocument.objects.create(user=r.user,title=f"{role} CV",target_role=role,target_company=company,job_description=job,template=template,content=content)
        return Response(CVSerializer(obj).data,status=201)
class GenerateLetter(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,r):
        p=Profile.objects.get_or_create(user=r.user)[0]; role=str(r.data.get("target_role","")).strip()
        if not role: return Response({"detail":"Target role is required."},status=400)
        company=str(r.data.get("company","")).strip(); job=str(r.data.get("job_description",""))[:12000]
        cv=CVDocument.objects.filter(pk=r.data.get("cv_id"),user=r.user).first() if r.data.get("cv_id") else None
        content=generate_letter(p,role,company,job,cv.content if cv else None)
        obj=ApplicationLetter.objects.create(user=r.user,cv=cv,title=f"{role} Application Letter",target_role=role,company=company,content=content)
        return Response(LetterSerializer(obj).data,status=201)
class SubscriptionView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,r): return Response(SubscriptionSerializer(Subscription.objects.get_or_create(user=r.user)[0]).data)
class DevActivate(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,r):
        if not settings.DEBUG: return Response({"detail":"Unavailable."},status=404)
        s=Subscription.objects.get_or_create(user=r.user)[0]; s.status="active"; s.plan="premium"; s.provider="development"; s.started_at=timezone.now(); s.expires_at=timezone.now()+timedelta(days=30); s.save()
        return Response(SubscriptionSerializer(s).data)
def export_doc(request,obj,kind,fmt):
    sub=Subscription.objects.get_or_create(user=request.user)[0]; marked=not sub.is_active; profile=Profile.objects.get_or_create(user=request.user)[0]
    data=make_pdf(profile,obj.content or {},kind,marked) if fmt=="pdf" else make_docx(profile,obj.content or {},kind,marked)
    mime="application/pdf" if fmt=="pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    response=HttpResponse(data.getvalue(),content_type=mime); response["Content-Disposition"]=f'attachment; filename="careerforge-{kind}-{obj.pk}.{fmt}"'; return response
class CVExport(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,r,pk):
        obj=CVDocument.objects.filter(pk=pk,user=r.user).first()
        if not obj: return Response({"detail":"Not found."},status=404)
        fmt=r.query_params.get("format","pdf").lower()
        if fmt not in ("pdf","docx"): return Response({"detail":"Use pdf or docx."},status=400)
        return export_doc(r,obj,"cv",fmt)
class LetterExport(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,r,pk):
        obj=ApplicationLetter.objects.filter(pk=pk,user=r.user).first()
        if not obj: return Response({"detail":"Not found."},status=404)
        fmt=r.query_params.get("format","pdf").lower()
        if fmt not in ("pdf","docx"): return Response({"detail":"Use pdf or docx."},status=400)
        return export_doc(r,obj,"letter",fmt)
class Dashboard(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,r):
        s=Subscription.objects.get_or_create(user=r.user)[0]; p=Profile.objects.filter(user=r.user).first()
        return Response({"cv_count":CVDocument.objects.filter(user=r.user).count(),"letter_count":ApplicationLetter.objects.filter(user=r.user).count(),"profile_complete":bool(p and p.full_name),"subscription":SubscriptionSerializer(s).data})
