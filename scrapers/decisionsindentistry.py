import asyncio
import re
from urllib.parse import urljoin

import aiohttp

from scrapers.base_scraper import BaseScraper


class DecisionsInDentistryScraper(BaseScraper):
    """Async scraper for Decisions in Dentistry news listing.

    Mirrors the pattern used in `adanews.py` and `dental_tribune.py`:
    fetch listing pages, parse article links, then fetch article detail
    pages concurrently. The `scrape()` method is synchronous for
    compatibility with `main.py`.
    """

    BASE_URL = "https://decisionsindentistry.com/news/"
    CATEGORY_NEWS_URL = "https://decisionsindentistry.com/category/news/"

    def scrape(self):
        return asyncio.run(self._async_scrape())

    async def _async_scrape(self):
        async with aiohttp.ClientSession() as session:
            total_pages = await self._get_total_pages(session)

            print(f"Total pages found: {total_pages}")

            listing_articles = []
            seen_urls = set()

            # Fetch listing pages concurrently (default to first page only,
            # matching the pattern used in adanews.py and dental_tribune.py)
            page_tasks = [
                self.get_soup(session, self._page_url(page_num))
                for page_num in range(1, 1 + 1)
            ]

            soups = await asyncio.gather(*page_tasks, return_exceptions=True)

            for soup in soups:
                if isinstance(soup, Exception) or not soup:
                    continue

                for card in soup.find_all("article", class_=re.compile(r"listing-item")):
                    article = self._parse_listing_card(card)
                    if not article or article["url"] in seen_urls:
                        continue
                    seen_urls.add(article["url"])
                    listing_articles.append(article)

            if not listing_articles:
                return []

            print(f"Found {len(listing_articles)} unique articles")

            # Fetch article details concurrently (limit for testing)
            detail_tasks = [
                self._fetch_article_details(session, article["url"], article)
                for article in listing_articles[:20]
            ]

            detailed_articles = await asyncio.gather(
                *detail_tasks, return_exceptions=True
            )

            return [
                article for article in detailed_articles if isinstance(article, dict)
            ]

    def _page_url(self, page_number):
        if page_number <= 1:
            return self.CATEGORY_NEWS_URL
        return f"{self.CATEGORY_NEWS_URL}page/{page_number}/"

    async def _get_total_pages(self, session):
        try:
            soup = await self.get_soup(session, self.CATEGORY_NEWS_URL)
            if not soup:
                return 1

            # Look for pagination with numbered links
            page_numbers = []
            for a in soup.find_all("a", class_=re.compile(r"page-numbers")):
                text = a.get_text(strip=True)
                if text.isdigit():
                    page_numbers.append(int(text))

            if page_numbers:
                return max(page_numbers)

            # Check for next/prev pagination and probe forward
            has_next = bool(soup.find("a", class_=re.compile(r"next")))
            if not has_next:
                return 1

            # Probe pages to find the last one (capped at 10 for speed)
            max_page = 1
            for p in range(2, 11):
                psoup = await self.get_soup(session, self._page_url(p))
                if psoup and psoup.find(
                    "article", class_=re.compile(r"listing-item")
                ):
                    max_page = p
                else:
                    break
            return max_page
        except Exception as e:
            print(f"Error getting total pages: {e}")
            return 1

    def _parse_listing_card(self, card):
        """Extract article metadata from a listing card."""
        # Find the main article link (not category links)
        title_link = None
        title_el = card.find(["h1", "h2"], class_=re.compile(r"title"))
        if title_el:
            title_link = title_el.find("a", href=re.compile(r"/\d{4}/\d{2}/"))

        if not title_link:
            # Fallback: any link that looks like a post URL
            title_link = card.find("a", href=re.compile(r"/\d{4}/\d{2}/"))

        if not title_link:
            return None

        url = urljoin(self.BASE_URL, title_link.get("href", ""))
        title = self._clean_text(title_link) or None

        # If title is empty, try img alt or title attribute
        if not title:
            img_link = card.find("a", href=re.compile(r"/\d{4}/\d{2}/"), title=True)
            if img_link:
                title = img_link.get("title", "").strip()

        # Image
        img = card.find("img")
        image_url = None
        image_alt = None
        if img:
            image_url = img.get("src") or img.get("data-src")
            if image_url:
                image_url = urljoin(self.BASE_URL, image_url)
            image_alt = img.get("alt", "")

        # Category
        category_link = card.find("a", href=re.compile(r"/category/"))
        category = self._clean_text(category_link) or None

        # Date
        time_el = card.find("time")
        published_date = None
        if time_el and time_el.get("datetime"):
            published_date = time_el["datetime"]
        elif time_el:
            published_date = self._clean_text(time_el)

        return {
            "title": title,
            "url": url,
            "category": category,
            "image_url": image_url,
            "image_alt": image_alt,
            "published_date": published_date,
        }

    async def _fetch_article_details(self, session, url, article):
        try:
            soup = await self.get_soup(session, url)
            article_copy = dict(article)

            # Title from h1
            h1 = soup.find("h1")
            article_title = self._clean_text(h1) or article_copy.get("title")

            # Subtitle: look for excerpt or h2 near h1
            subtitle = None
            excerpt = soup.select_one(".single-post-excerpt")
            if excerpt:
                subtitle = self._clean_text(excerpt)
            elif h1:
                h2 = h1.find_next("h2")
                if h2:
                    subtitle = self._clean_text(h2)

            # Author
            author = None
            meta_author = soup.find("meta", attrs={"name": "author"})
            if meta_author and meta_author.get("content"):
                author = meta_author["content"].strip()
            else:
                author_el = soup.select_one(".post-author, .author-box, .byline")
                author = self._clean_text(author_el) or None

            # Date
            published_date = article_copy.get("published_date")
            time_el = soup.find("time")
            if time_el and time_el.get("datetime"):
                published_date = time_el["datetime"]
            elif time_el:
                published_date = self._clean_text(time_el)

            # Clean up date text (remove "On" prefix if present)
            if published_date and isinstance(published_date, str):
                published_date = re.sub(r"^On\s+", "", published_date).strip()

            # Hero image
            hero = None
            og_image = soup.find("meta", attrs={"property": "og:image"})
            if og_image and og_image.get("content"):
                hero = urljoin(self.BASE_URL, og_image["content"])
            else:
                hero_img = soup.select_one("figure img, .featured img, .post-thumbnail img")
                if hero_img and hero_img.get("src"):
                    hero = urljoin(self.BASE_URL, hero_img["src"])

            # Body paragraphs
            body_selectors = [
                ".entry-content.single-post-content",
                "article .entry-content",
                ".entry-content",
                ".post-content",
                ".article-content",
                "article",
            ]

            paragraphs = []
            for sel in body_selectors:
                if sel == "article":
                    el = soup.find("article")
                else:
                    el = soup.select_one(sel)
                if el and el.find_all("p"):
                    for p in el.find_all("p"):
                        txt = self._clean_text(p)
                        if txt:
                            paragraphs.append(txt)
                    break

            # Tags / categories (scope to article to avoid sidebar/menu noise)
            article_el = soup.find("article")
            scope = article_el or soup

            tags = []
            for link in scope.select('a[href*="/tag/"]'):
                tag = self._clean_text(link)
                if tag and tag not in tags:
                    tags.append(tag)

            # Also include categories as tags if no tags found
            if not tags:
                for link in scope.select('a[href*="/category/"]'):
                    tag = self._clean_text(link)
                    if tag and tag not in tags and tag != "Categories":
                        tags.append(tag)

            article_copy.update(
                {
                    "title": article_title,
                    "article_title": article_title,
                    "subtitle": subtitle,
                    "author": author,
                    "published_date": published_date,
                    "hero_image_url": hero or article_copy.get("image_url"),
                    "hero_image_alt": article_copy.get("image_alt"),
                    "body": "\n\n".join(paragraphs) if paragraphs else None,
                    "tags": tags,
                }
            )
            return article_copy
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return None

    def _clean_text(self, element):
        if not element:
            return ""
        if isinstance(element, str):
            return element.strip()
        return element.get_text(" ", strip=True)
