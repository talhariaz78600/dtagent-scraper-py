import aiohttp
from bs4 import BeautifulSoup


class BaseScraper:

    HEADERS = {"User-Agent": "Mozilla/5.0"}

    async def fetch_html(self, session, url):
        async with session.get(
            url, headers=self.HEADERS, timeout=aiohttp.ClientTimeout(total=20)
        ) as response:
            response.raise_for_status()
            return await response.text()

    async def get_soup(self, session, url):
        html = await self.fetch_html(session, url)
        return BeautifulSoup(html, "html.parser")
