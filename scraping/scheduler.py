import logging

from apscheduler.schedulers.background import BackgroundScheduler
from django.conf import settings

from services import scrape_all_sources

logger = logging.getLogger(__name__)

_scheduler = None
_started = False


def run_scrape_job():
    logger.info("Starting scrape job...")
    results = scrape_all_sources()

    for result in results:
        logger.info(
            "%s: scraped=%s new=%s errors=%s",
            result["source"],
            result["scraped_count"],
            result["new_count"],
            result["error_count"],
        )
        for error in result["errors"]:
            logger.error(
                "%s | %s | context=%s",
                error["message"],
                error["details"],
                error["context"],
            )


def start_scheduler():
    global _scheduler, _started

    if _started:
        return

    _scheduler = BackgroundScheduler(timezone=settings.TIME_ZONE)
    interval_hours = settings.SCRAPE_INTERVAL_HOURS

    run_scrape_job()

    _scheduler.add_job(
        run_scrape_job,
        trigger="interval",
        hours=interval_hours,
        id="scrape_all_sources",
        replace_existing=True,
        max_instances=1,
    )
    _scheduler.start()
    _started = True

    logger.info("Scheduler started. Scraping every %s hour(s).", interval_hours)
