import time

from django.core.management.base import BaseCommand

from scraping.scheduler import start_scheduler


class Command(BaseCommand):
    help = "Run the hourly scrape scheduler in the foreground"

    def handle(self, *args, **options):
        start_scheduler()
        self.stdout.write(self.style.SUCCESS("Scheduler is running."))

        try:
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            self.stdout.write("Scheduler stopped.")
