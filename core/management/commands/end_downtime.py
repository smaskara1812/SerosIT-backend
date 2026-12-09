"""Opens the system from the server when a downtime is running and nobody can reach the Planned Downtime page (for example no App Admin can sign in).

    python manage.py end_downtime            ends the running downtime
    python manage.py end_downtime --cancel   marks it cancelled instead (no "back online" mail either way)
"""

from django.core.management.base import BaseCommand

from core import downtime
from core.models import Downtime


class Command(BaseCommand):
    help = "End (or cancel) the running downtime so everyone can sign in again."

    def add_arguments(self, parser):
        parser.add_argument("--cancel", action="store_true")

    def handle(self, *args, **opts):
        running = list(Downtime.objects.filter(status="active"))
        if not running:
            self.stdout.write("No downtime is running.")
            return
        for d in running:
            (downtime.cancel if opts["cancel"] else downtime.end)(d, "server command")
            self.stdout.write(f"{'Cancelled' if opts['cancel'] else 'Ended'}: {d.title}")
        downtime.clear_cache()
