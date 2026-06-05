from datetime import datetime, timezone

from db.mongo import create_article, find_article
from scrapers.adanews import Adanews
from scrapers.conexiant import ConexiantScraper
from scrapers.decisionsindentistry import DecisionsInDentistryScraper
from scrapers.dental_tribune import DentalTribuneScraper
from utils.error_handler import ErrorCollector, safe_run

SOURCES = {
    "ada_news": ("ADA News", Adanews),
    "dental_tribune": ("Dental Tribune", DentalTribuneScraper),
    "decisions_in_dentistry": ("Decisions in Dentistry", DecisionsInDentistryScraper),
    "conexiant": ("Conexiant", ConexiantScraper),
}


def run_scraper(source_id, collector: ErrorCollector):
    _, scraper_class = SOURCES[source_id]
    return safe_run(
        scraper_class().scrape,
        default=[],
        message=f"Failed to fetch articles from {source_id}",
        context={"source": source_id},
        collector=collector,
    )


def _build_document(source_id, article_data, now):
    
    return {
        "source": source_id,
        "title": article_data.get("title"),
        "article_title": article_data.get("article_title"),
        "subtitle": article_data.get("subtitle"),
        "url": article_data["url"],
        "author": article_data.get("author"),
        "published_date": article_data.get("published_date"),
        "category": article_data.get("category"),
        "category_url": article_data.get("category_url"),
        "image_url": article_data.get("image_url"),
        "image_alt": article_data.get("image_alt"),
        "hero_image_url": article_data.get("hero_image_url"),
        "hero_image_alt": article_data.get("hero_image_alt"),
        "body": article_data.get("body"),
        "tags": article_data.get("tags") or [],
        "publisher_source": article_data.get("source"),
        "teaser": article_data.get("teaser"),
        "scraped_at": now,
        "updated_at": now,
    }


def _save_single_article(source_id, article_data, now, collector: ErrorCollector):
    if not isinstance(article_data, dict) or not article_data.get("url"):
        return False

    url = article_data["url"]

    existing = safe_run(
        find_article,
        url,
        default=None,
        message="Failed to check if article already exists",
        context={"source": source_id, "url": url},
        collector=collector,
    )
    if existing:
        return False

    document = _build_document(source_id, article_data, now)

    created = safe_run(
        create_article,
        document,
        default=None,
        message="Failed to save article to MongoDB",
        context={"source": source_id, "url": url},
        collector=collector,
    )
    return created is not None


def save_articles(source_id, articles, collector: ErrorCollector):
    now = datetime.now(timezone.utc)
    new_count = 0

    for article_data in articles:
        saved = _save_single_article(source_id, article_data, now, collector)
        if saved:
            new_count += 1

    return new_count, len(articles)


def scrape_source(source_id, collector=None):
    collector = collector or ErrorCollector()

    articles = run_scraper(source_id, collector)
    new_count, total = save_articles(source_id, articles, collector)

    return {
        "source": source_id,
        "scraped_count": total,
        "new_count": new_count,
        "errors": collector.summary(),
        "error_count": collector.count(),
    }


def scrape_all_sources():
    return [scrape_source(source_id) for source_id in SOURCES]
