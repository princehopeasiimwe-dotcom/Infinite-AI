from django.core.management.base import BaseCommand

from core.jobs import SOURCES, refresh_jobs


class Command(BaseCommand):
    help = "Fetch the latest jobs from ReliefWeb and Jooble into the database (run on a schedule)."

    def add_arguments(self, parser):
        parser.add_argument("--source", choices=["all", *SOURCES], default="all")

    def handle(self, *args, **options):
        self.stdout.write(str(refresh_jobs(options["source"])))