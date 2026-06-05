import asyncio
from urllib.parse import urljoin, urlparse
import re

import aiohttp


from scrapers.base_scraper import BaseScraper


class DentalTribuneScraper(BaseScraper):
    """Async scraper for the Dental Tribune news listing.

    This mirrors the pattern used in `adanews.py`: fetch listing pages,
    parse article links, then fetch article detail pages concurrently.
    The `scrape()` method is synchronous for compatibility with `main.py`.
    """

    BASE_URL = "https://us.dental-tribune.com/news"

    def scrape(self):
        return asyncio.run(self._async_scrape())

    def _is_article_url(self, url):
        path = urlparse(url).path.rstrip("/")
        if not path:
            return False
        if path.endswith("/news"):
            return False
        if "/news/page/" in path:
            return False
        return "/news/" in path

    async def _async_scrape(self):
        async with aiohttp.ClientSession() as session:
            total_pages = await self._get_total_pages(session)

            print(f"Total pages found: {total_pages}")

            listing_articles = []
            seen = set()

            page_tasks = [
                self.get_soup(session, self._page_url(p))
                for p in range(1, 1 + 1)

            ]

            soups = await asyncio.gather(*page_tasks, return_exceptions=True)

            for soup in soups:
                if isinstance(soup, Exception) or not soup:
                    continue

                # Try common card selectors then fallback to anchor links
                cards = soup.select("article, .post, .news-item, .c-card")

                if cards:
                    for card in cards:
                        a = card.find("a", href=True)
                        if not a:
                            continue
                        href = a.get("href")
                        url = urljoin(self.BASE_URL, href)
                        if not self._is_article_url(url):
                            continue
                        if url in seen:
                            continue
                        seen.add(url)
                        title = (
                            a.get_text(" ", strip=True)
                            or card.find("h2")
                            and card.find("h2").get_text(" ", strip=True)
                        )
                        img = card.find("img")
                        listing_articles.append(
                            {
                                "title": title,
                                "url": url,
                                "image_url": (
                                    urljoin(self.BASE_URL, img.get("src"))
                                    if img and img.get("src")
                                    else None
                                ),
                                "image_alt": img.get("alt") if img else None,
                            }
                        )
                else:
                    for a in soup.select('a[href*="/news/"]'):
                        href = a.get("href")
                        url = urljoin(self.BASE_URL, href)
                        if not self._is_article_url(url):
                            continue
                        if url in seen:
                            continue
                        seen.add(url)
                        title = a.get_text(" ", strip=True)
                        listing_articles.append({"title": title, "url": url})

            if not listing_articles:
                return []

            # Fetch details concurrently (limit to first 100 to avoid runaway scraping)
            detail_tasks = [
                self._fetch_article_details(session, art["url"], art)
                for art in listing_articles[:10]
            ]

            results = await asyncio.gather(*detail_tasks, return_exceptions=True)

            out = [r for r in results if isinstance(r, dict)]
            return out

    def _page_url(self, page_number):
        if page_number <= 1:
            return self.BASE_URL
        # The site uses path-based pagination like /news/page/2/
        return f"{self.BASE_URL}/page/{page_number}/"

    async def _get_total_pages(self, session):
        try:
            soup = await self.get_soup(session, self.BASE_URL)
            if not soup:
                return 1

            # Common pagination container selectors to inspect
            container_selectors = [
                ".pagination",
                ".pager",
                ".page-numbers",
                ".paging",
                ".wp-pagenavi",
                "nav[aria-label*='pagination']",
                "ul.pagination",
                ".nav-links",
            ]

            page_numbers = set()

            # Extract numeric page links from container anchors (text or href)
            for sel in container_selectors:
                for cont in soup.select(sel):
                    for a in cont.find_all("a", href=True):
                        txt = a.get_text(strip=True)
                        if txt.isdigit():
                            page_numbers.add(int(txt))
                        href = a.get("href") or ""
                        m = re.search(r"[?&]page=(\d+)", href)
                        if not m:
                            m = re.search(r"/page/(\d+)", href)
                        if m:
                            page_numbers.add(int(m.group(1)))

            # Broader fallback: scan all anchors on the page for page-like hrefs or numeric text
            if not page_numbers:
                for a in soup.find_all("a", href=True):
                    txt = a.get_text(strip=True)
                    if txt.isdigit():
                        page_numbers.add(int(txt))
                    href = a.get("href") or ""
                    m = re.search(r"[?&]page=(\d+)", href) or re.search(
                        r"/page/(\d+)", href
                    )
                    if m:
                        page_numbers.add(int(m.group(1)))

            # Check for rel="last" anchors
            last_a = soup.find("a", attrs={"rel": "last"})
            if last_a and last_a.get("href"):
                href = last_a.get("href")
                m = re.search(r"[?&]page=(\d+)", href) or re.search(
                    r"/page/(\d+)", href
                )
                if m:
                    page_numbers.add(int(m.group(1)))

            if page_numbers:
                return max(page_numbers)

            # Final fallback: probe page 2 and iterate forward with a small limit
            probe = await self.get_soup(session, self._page_url(2))
            if not probe:
                return 1

            max_page = 2
            for p in range(3, 21):
                psoup = await self.get_soup(session, self._page_url(p))
                if psoup:
                    max_page = p
                else:
                    break
            return max_page
        except Exception:
            return 1

    async def _fetch_article_details(self, session, url, article):
        try:
            soup = await self.get_soup(session, url)
            data = dict(article)

            # Title
            title = self._clean_text(soup.find("h1")) or data.get("title")

            # Subtitle (sometimes h2)
            subtitle = self._clean_text(soup.find("h2"))

            # Author: try meta or common selectors
            author = None
            author_meta = soup.find("meta", attrs={"name": "author"})
            if author_meta and author_meta.get("content"):
                author = author_meta.get("content").strip()
            else:
                auth_el = soup.select_one(".author, .byline, .article-author")
                author = self._clean_text(auth_el) or None

            # Date: time tag or meta
            published_date = None
            time_el = soup.find("time")
            if time_el and time_el.get_text(strip=True):
                published_date = time_el.get_text(" ", strip=True)
            else:
                pub_meta = soup.find(
                    "meta", attrs={"property": "article:published_time"}
                )
                if pub_meta and pub_meta.get("content"):
                    published_date = pub_meta.get("content")

            # Hero image: og:image or first figure img
            hero = None
            og = soup.find("meta", attrs={"property": "og:image"})
            if og and og.get("content"):
                hero = urljoin(self.BASE_URL, og.get("content"))
            else:
                img = soup.select_one("figure img, .article-image img")
                if img and img.get("src"):
                    hero = urljoin(self.BASE_URL, img.get("src"))

            # Body: gather paragraphs inside article container (robust selectors)
            body_selectors = [
                "#content .main",
                "#content .intro",
                "#content",
                "article",
                ".article-content",
                ".entry-content",
                ".post-content",
                ".article-body",
                ".dti-article__content",
                ".article__content",
                ".article-text",
                ".td-post-content",
                ".content",
                ".main",
                ".intro",
                ".grid.article.full",
            ]

            body_el = None
            for sel in body_selectors:
                if sel == "article":
                    el = soup.find("article")
                else:
                    el = soup.select_one(sel)
                # prefer elements that actually contain paragraph or list items
                if el and el.find_all(["p", "li"]):
                    body_el = el
                    break

            paragraphs = []
            if body_el:
                # collect from p and li tags first
                for tag in body_el.find_all(["p", "li"]):
                    txt = self._clean_text(tag)
                    if txt:
                        paragraphs.append(txt)

                # fallback: if still empty, use the whole body element text
                if not paragraphs:
                    whole = self._clean_text(body_el)
                    if whole:
                        paragraphs = [whole]

            # Final fallback: meta description or og:description
            if not paragraphs:
                desc = None
                meta_desc = soup.find("meta", attrs={"name": "description"})
                if meta_desc and meta_desc.get("content"):
                    desc = meta_desc.get("content").strip()
                else:
                    og_desc = soup.find("meta", attrs={"property": "og:description"})
                    if og_desc and og_desc.get("content"):
                        desc = og_desc.get("content").strip()
                if desc:
                    paragraphs = [desc]

            # Tags: look for rel tags or category links
            tags = []
            for t in soup.select("a[href*='/topic/'], a[rel='tag'], .tags a"):
                tag = self._clean_text(t)
                if tag and tag not in tags:
                    tags.append(tag)

            data.update(
                {
                    "title": title,
                    "article_title": title,
                    "subtitle": subtitle or None,
                    "author": author,
                    "published_date": published_date,
                    "hero_image_url": hero,
                    "body": "\n\n".join(paragraphs) if paragraphs else None,
                    "tags": tags,
                }
            )

            return data
        except Exception as e:
            print(f"Error fetching dental tribune {url}: {e}")
            return None

    def _clean_text(self, el):
        if not el:
            return ""
        if isinstance(el, str):
            return el.strip()
        return el.get_text(" ", strip=True)
