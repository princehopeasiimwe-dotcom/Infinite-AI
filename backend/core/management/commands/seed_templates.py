from django.core.management.base import BaseCommand
from core.models import CVTemplate
class Command(BaseCommand):
    def handle(self,*args,**kwargs):
        data=[("Modern Professional","modern","modern","Clean contemporary professional CV."),("Corporate Classic","corporate-classic","corporate","Formal corporate and management layout."),("Graduate Starter","graduate-starter","graduate","Education and projects-first layout."),("Academic CV","academic","academic","Research and academic profile."),("Simple ATS","simple-ats","standard","Simple single-column ATS-friendly layout.")]
        for name,slug,category,description in data: CVTemplate.objects.update_or_create(slug=slug,defaults={"name":name,"category":category,"description":description,"is_active":True})
        self.stdout.write(self.style.SUCCESS("Starter templates created."))
