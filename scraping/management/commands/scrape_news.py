from django.core.management.base import BaseCommand

from services import SOURCES, scrape_all_sources, scrape_source


class Command(BaseCommand):
    help = "Manually scrape dental news and save to MongoDB"

    def add_arguments(self, parser):
        parser.add_argument(
            "--source",
            type=str,
            default="all",
            help="ada_news, dental_tribune, decisions_in_dentistry, conexiant, or all",
        )

    def handle(self, *args, **options):
        source = options["source"]

        if source == "all":
            results = scrape_all_sources()
            for result in results:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"{result['source']}: scraped {result['scraped_count']}, "
                        f"new {result['new_count']}, errors {result['error_count']}"
                    )
                )
            return

        if source not in SOURCES:
            valid = ", ".join(sorted(SOURCES)) + ", all"
            self.stderr.write(self.style.ERROR(f"Invalid source '{source}'. Valid: {valid}"))
            return

        result = scrape_source(source)
        self.stdout.write(
            self.style.SUCCESS(
                f"{result['source']}: scraped {result['scraped_count']}, "
                f"new {result['new_count']}, errors {result['error_count']}"
            )
        )
