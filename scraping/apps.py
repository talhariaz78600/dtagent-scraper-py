import os
import sys

from django.apps import AppConfig


class ScrapingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "scraping"

    def ready(self):
        is_runserver = "runserver" in sys.argv
        if is_runserver and os.environ.get("RUN_MAIN") == "true":
            from scraping.scheduler import start_scheduler

            start_scheduler()
