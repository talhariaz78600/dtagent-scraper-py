import asyncio
import re
from urllib.parse import urljoin

import aiohttp

from scrapers.base_scraper import BaseScraper


class Adanews(BaseScraper):

    BASE_URL = "https://adanews.ada.org/latest-news"

    def scrape(self):
        return asyncio.run(self._async_scrape())

    async def _async_scrape(self):
        async with aiohttp.ClientSession() as session:
            total_pages = await self._get_total_pages(session)

            listing_articles = []
            seen_urls = set()

            # Fetch all listing pages concurrently
            page_tasks = [
                self.get_soup(session, self._page_url(page_num))
                # for page_num in range(1, total_pages + 1)
                for page_num in range(1, 1 + 1)

            ]

            soups = await asyncio.gather(*page_tasks, return_exceptions=True)

            for soup in soups:
                if isinstance(soup, Exception):
                    continue

                for card in soup.select("div.col-xl-12 div.adan-article-link-lg"):
                    article = self._parse_listing_card(card)
                    if not article or article["url"] in seen_urls:
                        continue
                    seen_urls.add(article["url"])
                    listing_articles.append(article)

            if not listing_articles:
                return []

            # Fetch all article details concurrently
            detail_tasks = [
                self._fetch_article_details(session, article["url"], article)
                for article in listing_articles[:5]  # Limit to first 5 articles for testing
            ]

            detailed_articles = await asyncio.gather(
                *detail_tasks, return_exceptions=True
            )

            return [
                article for article in detailed_articles if isinstance(article, dict)
            ]

    def _page_url(self, page_number):

        if page_number <= 1:
            return self.BASE_URL

        return f"{self.BASE_URL}?page={page_number}"

    async def _get_total_pages(self, session):
        soup = await self.get_soup(session, self.BASE_URL)
        page_numbers = []
        for link in soup.select(".adan-pageination a.page-link"):
            text = link.get_text(strip=True)
            if text.isdigit():
                page_numbers.append(int(text))
        return max(page_numbers) if page_numbers else 1

    def _parse_listing_card(self, card):

        title_link = card.find("a", href=re.compile(r"^/ada-news/"))

        if not title_link:
            return None

        category_link = card.find("a", href=re.compile(r"^/topic/"))

        row = card.find_parent("div", class_=re.compile(r"\brow\b"))
        image = row.find("img") if row else None

        return {
            "title": title_link.get_text(" ", strip=True),
            "url": urljoin(self.BASE_URL, title_link.get("href", "")),
            "category": (
                category_link.get_text(" ", strip=True) if category_link else None
            ),
            "category_url": (
                urljoin(self.BASE_URL, category_link.get("href", ""))
                if category_link
                else None
            ),
            "image_url": (
                urljoin(self.BASE_URL, image.get("src", ""))
                if image and image.get("src")
                else None
            ),
            "image_alt": image.get("alt", "") if image else None,
        }

    async def _fetch_article_details(self, session, url, article):
        try:
            soup = await self.get_soup(session, url)
            article_copy = dict(article)

            article_elem = soup.find("article")
            wrapper = (
                article_elem.find("div", class_="adan-article-wrapper")
                if article_elem
                else None
            )
            root = wrapper or article_elem or soup

            byline = self._clean_text(root.select_one("div.social-article-mobile"))
            author, published_date = self._parse_byline(byline)

            hero_image = root.select_one(
                "figure img, .adan-article-portrait-wrapper img"
            )
            body_paragraphs = [
                self._clean_text(paragraph)
                for paragraph in root.find_all("p", recursive=False)
            ]
            body_paragraphs = [paragraph for paragraph in body_paragraphs if paragraph]

            tags = []
            for link in root.select('a[href*="/topic/"]'):
                tag = self._clean_text(link)
                if tag and tag not in tags:
                    tags.append(tag)

            article_copy.update(
                {
                    "article_title": self._clean_text(root.find("h1")) or None,
                    "subtitle": self._clean_text(
                        root.find("h2", class_="adan-article-subhead")
                    )
                    or None,
                    "author": author,
                    "published_date": published_date,
                    "hero_image_url": (
                        urljoin(self.BASE_URL, hero_image.get("src", ""))
                        if hero_image and hero_image.get("src")
                        else None
                    ),
                    "hero_image_alt": hero_image.get("alt", "") if hero_image else None,
                    "body": "\n\n".join(body_paragraphs) if body_paragraphs else None,
                    "tags": tags,
                }
            )
            return article_copy
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return None

    def _parse_byline(self, byline):

        if not byline:
            return None, None

        match = re.search(
            r"^by\s+(.*?)\s+([A-Z][a-z]+\s+\d{1,2},\s+\d{4})$", byline, re.IGNORECASE
        )

        if match:
            return match.group(1).strip(), match.group(2).strip()

        date_match = re.search(r"([A-Z][a-z]+\s+\d{1,2},\s+\d{4})", byline)

        author = byline

        if author.lower().startswith("by "):
            author = author[3:].strip()

        if date_match:
            published_date = date_match.group(1).strip()
            author = author.replace(published_date, "").strip()
            author = author.replace("by", "", 1).strip(" ,")
        else:
            published_date = None

        return author or None, published_date

    def _clean_text(self, element):

        if not element:
            return ""

        return element.get_text(" ", strip=True)
