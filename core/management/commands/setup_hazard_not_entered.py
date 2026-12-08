"""Sets up the Hazard Card Not Entered mail (safe to run again): the scheduler's job row, the alert "Hazard Card Not Entered" (when it does not exist: Window 7 days,
every 1 day at 17:00, Next Mail tomorrow, Amit Katiyar as To) and the Notification Triggers row that connects the mail to it. Nothing that exists is changed.

NOTE: once this has run the scheduler sends the mail at 17:00 from the alert's Next Mail date, to each rig's recipients (Masters > Rig Alert Recipients: add the rig's
HSE person or group there as Cc, for this alert) and the alert's own (Alert To Users). Check Report Mails > Send a test first.

    python manage.py setup_hazard_not_entered
    python manage.py setup_hazard_not_entered --alert 400"""

from django.core.management.base import BaseCommand

from core import hazard_not_entered


class Command(BaseCommand):
    help = "Set up the Hazard Card Not Entered alert, trigger and scheduler job."

    def add_arguments(self, parser):
        parser.add_argument("--alert", type=int, default=None, help="use this existing alert's id (default: the alert named 'Hazard Card Not Entered', created when missing)")

    def handle(self, *args, **opts):
        did = hazard_not_entered.ensure_setup(opts["alert"])
        self.stdout.write("Done: " + (", ".join(did) if did else "nothing to change (already set up)"))
        for w in hazard_not_entered.JOB.get_setup()["warnings"]:
            self.stdout.write(self.style.WARNING("Note: " + w))
