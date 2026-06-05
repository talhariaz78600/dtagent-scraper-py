import asyncio
import re
from urllib.parse import urljoin, urlparse

import aiohttp

from scrapers.base_scraper import BaseScraper


class ConexiantScraper(BaseScraper):
    """Async scraper for Conexiant Dental latest headlines.

    Follows the pattern used in other scrapers: fetch listing page,
    parse article cards, then fetch article detail pages concurrently.
    The `scrape()` method is synchronous for compatibility with `main.py`.
    """

    BASE_URL = "https://conexiant.com/dental/latest-headlines"

    def scrape(self):
        return asyncio.run(self._async_scrape())

    def _is_external_url(self, url):
        """Return True if the URL points to an external site."""
        parsed = urlparse(url)
        if parsed.netloc and parsed.netloc not in ("conexiant.com", "www.conexiant.com"):
            return True
        return False

    async def _async_scrape(self):
        async with aiohttp.ClientSession() as session:
            soup = await self.get_soup(session, self.BASE_URL)

            listing_articles = []
            seen_urls = set()

            for card in soup.find_all("article", class_="list-item"):
                article = self._parse_listing_card(card)
                if not article or article["url"] in seen_urls:
                    continue
                seen_urls.add(article["url"])
                listing_articles.append(article)

            if not listing_articles:
                return []

            print(f"Found {len(listing_articles)} unique articles")

            detail_tasks = [
                self._fetch_article_details(session, art["url"], art)
                for art in listing_articles[:20]
            ]

            detailed_articles = await asyncio.gather(
                *detail_tasks, return_exceptions=True
            )

            return [
                article for article in detailed_articles if isinstance(article, dict)
            ]

    def _parse_listing_card(self, card):
        """Extract article metadata from a listing card element."""
        title_link = card.select_one("h5.card__title a")
        if not title_link:
            return None

        url = urljoin(self.BASE_URL, title_link.get("href", ""))
        title = self._clean_text(title_link)

        # Thumbnail image
        thumb_link = card.select_one("a.list-thumb")
        img = thumb_link.find("img") if thumb_link else None
        image_url = None
        image_alt = None
        if img:
            image_url = img.get("src") or img.get("data-src")
            if image_url:
                image_url = urljoin(self.BASE_URL, image_url)
            image_alt = img.get("alt", "")

        # Date (first .tag-texts that isn't a byline)
        published_date = None
        for tag in card.select("p.tag-texts"):
            if "byline" in tag.get("class", []):
                continue
            text = self._clean_text(tag)
            if text:
                published_date = text
                break

        # Source / byline
        byline = card.select_one("p.tag-texts.byline")
        source = self._clean_text(byline) if byline else None

        # Teaser
        teaser = card.select_one("p.card__teaser")
        teaser_text = self._clean_text(teaser) if teaser else None

        return {
            "title": title or None,
            "url": url,
            "source": source,
            "image_url": image_url,
            "image_alt": image_alt,
            "published_date": published_date,
            "teaser": teaser_text,
        }

    async def _fetch_article_details(self, session, url, article):
        try:
            data = dict(article)

            # For external URLs, just use the listing data
            if self._is_external_url(url):
                data.update(
                    {
                        "article_title": data.get("title"),
                        "author": None,
                        "hero_image_url": data.get("image_url"),
                        "hero_image_alt": data.get("image_alt"),
                        "body": data.get("teaser"),
                        "tags": [],
                    }
                )
                return data

            soup = await self.get_soup(session, url)

            # Title
            h1 = soup.find("h1", itemprop="name")
            article_title = self._clean_text(h1) or data.get("title")

            # Date
            published_date = data.get("published_date")
            date_span = soup.select_one("span[itemprop='datePublished']")
            if date_span:
                published_date = self._clean_text(date_span)

            # Author
            author = None
            author_container = soup.find("div", itemprop="author")
            if author_container:
                authors = [
                    self._clean_text(a)
                    for a in author_container.find_all("span", itemprop="name")
                ]
                authors = [a for a in authors if a]
                if authors:
                    author = ", ".join(authors)

            # Hero image
            hero = None
            og_image = soup.find("meta", attrs={"property": "og:image"})
            if og_image and og_image.get("content"):
                hero = urljoin(self.BASE_URL, og_image["content"])
            else:
                hero_img = soup.select_one("figure img, .article-image img")
                if hero_img and hero_img.get("src"):
                    hero = urljoin(self.BASE_URL, hero_img["src"])

            # Body paragraphs
            paragraphs = []
            article_content = soup.select_one("div.article-content")
            if article_content:
                body_article = article_content.find("article", itemprop="articleBody")
                scope = body_article or article_content
                for p in scope.find_all("p"):
                    txt = self._clean_text(p)
                    if txt:
                        paragraphs.append(txt)

            if not paragraphs:
                # Fallback to meta description
                meta_desc = soup.find("meta", attrs={"name": "description"})
                if meta_desc and meta_desc.get("content"):
                    paragraphs = [meta_desc["content"].strip()]
                else:
                    og_desc = soup.find("meta", attrs={"property": "og:description"})
                    if og_desc and og_desc.get("content"):
                        paragraphs = [og_desc["content"].strip()]

            data.update(
                {
                    "title": article_title,
                    "article_title": article_title,
                    "author": author,
                    "published_date": published_date,
                    "hero_image_url": hero or data.get("image_url"),
                    "hero_image_alt": data.get("image_alt"),
                    "body": "\n\n".join(paragraphs) if paragraphs else data.get("teaser"),
                    "tags": [],
                }
            )
            return data
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return None

    def _clean_text(self, element):
        if not element:
            return ""
        if isinstance(element, str):
            return element.strip()
        return element.get_text(" ", strip=True)
