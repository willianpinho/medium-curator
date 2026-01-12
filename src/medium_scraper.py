#!/usr/bin/env python3
"""
Medium Web Scraper
Scrapes For You, Featured, and Topic pages from Medium.
Author: willianpinho
"""

import asyncio
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from urllib.parse import urljoin

import aiohttp
from bs4 import BeautifulSoup


@dataclass
class ScrapedArticle:
    """Article scraped from Medium web pages."""
    url: str
    title: str
    author: str
    author_url: str
    summary: str
    publication: str
    claps: int
    responses: int
    reading_time: int
    image_url: Optional[str]
    tags: list[str]
    source: str  # "for_you", "featured", "topic"


class MediumScraper:
    """
    Scrapes Medium pages for articles.

    Note: For You page requires authentication via cookies.
    Featured and Topic pages work without auth.
    """

    BASE_URL = "https://medium.com"

    # URLs to scrape
    PAGES = {
        "for_you": "https://medium.com/?feed=following",  # Requires auth
        "featured": "https://medium.com/featured",
        "trending": "https://medium.com/tag/trending",
    }

    # Topic pages (public, no auth needed)
    TOPICS = [
        "artificial-intelligence",
        "programming",
        "startup",
        "productivity",
        "technology",
        "software-engineering",
        "business",
        "self-improvement",
        "money",
        "entrepreneurship",
        "data-science",
        "machine-learning",
        "python",
        "javascript",
        "devops",
    ]

    def __init__(self, session_cookie: Optional[str] = None):
        """
        Initialize scraper.

        Args:
            session_cookie: Medium 'sid' cookie for authenticated requests.
                           Get this from browser dev tools after logging in.
        """
        self.session_cookie = session_cookie or os.getenv("MEDIUM_SESSION_COOKIE")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }

    def _get_cookies(self) -> dict:
        """Get cookies for authenticated requests."""
        if self.session_cookie:
            return {"sid": self.session_cookie}
        return {}

    async def _fetch_page(self, session: aiohttp.ClientSession, url: str) -> Optional[str]:
        """Fetch a page and return HTML content."""
        try:
            cookies = self._get_cookies()
            async with session.get(
                url,
                headers=self.headers,
                cookies=cookies,
                timeout=30,
                allow_redirects=True
            ) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(f"Failed to fetch {url}: {response.status}")
                    return None
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return None

    def _parse_article_card(self, card, source: str) -> Optional[ScrapedArticle]:
        """Parse an article card from Medium HTML."""
        try:
            # Try to find article link
            link = card.find("a", {"data-action": "open-post"}) or card.find("a", href=re.compile(r"/@[\w-]+/[\w-]+"))
            if not link:
                # Try alternative selector
                link = card.find("a", href=True)
                if not link or "/@" not in link.get("href", ""):
                    return None

            url = link.get("href", "")
            if not url.startswith("http"):
                url = urljoin(self.BASE_URL, url)

            # Remove query params for cleaner URL
            url = url.split("?")[0]

            # Get title
            title_elem = card.find("h2") or card.find("h3") or card.find("h1")
            title = title_elem.get_text(strip=True) if title_elem else ""
            if not title:
                return None

            # Get author
            author_elem = card.find("a", href=re.compile(r"/@[\w-]+$"))
            author = author_elem.get_text(strip=True) if author_elem else "Unknown"
            author_url = author_elem.get("href", "") if author_elem else ""
            if author_url and not author_url.startswith("http"):
                author_url = urljoin(self.BASE_URL, author_url)

            # Get summary/subtitle
            summary_elem = card.find("h3") if title_elem and title_elem.name == "h2" else card.find("p")
            summary = summary_elem.get_text(strip=True)[:300] if summary_elem else ""

            # Get publication
            pub_elem = card.find("a", href=re.compile(r"^/[\w-]+$"))
            publication = pub_elem.get_text(strip=True) if pub_elem else ""

            # Get reading time
            reading_time = 0
            time_elem = card.find(string=re.compile(r"\d+\s*min\s*read"))
            if time_elem:
                match = re.search(r"(\d+)\s*min", time_elem)
                if match:
                    reading_time = int(match.group(1))

            # Get claps (if visible)
            claps = 0
            clap_elem = card.find(string=re.compile(r"^\d+$"))
            if clap_elem:
                try:
                    claps = int(clap_elem.strip())
                except:
                    pass

            # Get image
            img_elem = card.find("img", src=True)
            image_url = img_elem.get("src") if img_elem else None

            return ScrapedArticle(
                url=url,
                title=title,
                author=author,
                author_url=author_url,
                summary=summary,
                publication=publication,
                claps=claps,
                responses=0,
                reading_time=reading_time,
                image_url=image_url,
                tags=[],
                source=source
            )

        except Exception as e:
            print(f"Error parsing article card: {e}")
            return None

    def _parse_page(self, html: str, source: str) -> list[ScrapedArticle]:
        """Parse Medium page HTML and extract articles."""
        articles = []
        soup = BeautifulSoup(html, "lxml")

        # Medium uses various article card structures
        # Try multiple selectors

        # Selector 1: Article elements
        for article in soup.find_all("article"):
            parsed = self._parse_article_card(article, source)
            if parsed:
                articles.append(parsed)

        # Selector 2: Div with specific classes (Medium's common pattern)
        for div in soup.find_all("div", class_=re.compile(r"(postArticle|streamItem|js-block)")):
            parsed = self._parse_article_card(div, source)
            if parsed and parsed.url not in [a.url for a in articles]:
                articles.append(parsed)

        # Selector 3: Look for links to articles
        seen_urls = {a.url for a in articles}
        for link in soup.find_all("a", href=re.compile(r"/@[\w-]+/[\w-]+-[a-f0-9]+$")):
            url = link.get("href", "")
            if not url.startswith("http"):
                url = urljoin(self.BASE_URL, url)
            url = url.split("?")[0]

            if url not in seen_urls:
                # Get title from link text or nearby h2/h3
                title = link.get_text(strip=True)
                parent = link.parent
                if len(title) < 10 and parent:
                    title_elem = parent.find("h2") or parent.find("h3")
                    if title_elem:
                        title = title_elem.get_text(strip=True)

                if title and len(title) > 10:
                    articles.append(ScrapedArticle(
                        url=url,
                        title=title,
                        author="Unknown",
                        author_url="",
                        summary="",
                        publication="",
                        claps=0,
                        responses=0,
                        reading_time=0,
                        image_url=None,
                        tags=[],
                        source=source
                    ))
                    seen_urls.add(url)

        return articles

    async def scrape_featured(self, session: aiohttp.ClientSession) -> list[ScrapedArticle]:
        """Scrape the Featured page."""
        print("Scraping Featured page...")
        html = await self._fetch_page(session, self.PAGES["featured"])
        if html:
            articles = self._parse_page(html, "featured")
            print(f"Found {len(articles)} articles from Featured")
            return articles
        return []

    async def scrape_for_you(self, session: aiohttp.ClientSession) -> list[ScrapedArticle]:
        """Scrape the For You page (requires authentication)."""
        if not self.session_cookie:
            print("Skipping For You page - no session cookie provided")
            return []

        print("Scraping For You page...")
        html = await self._fetch_page(session, self.PAGES["for_you"])
        if html:
            articles = self._parse_page(html, "for_you")
            print(f"Found {len(articles)} articles from For You")
            return articles
        return []

    async def scrape_topic(self, session: aiohttp.ClientSession, topic: str) -> list[ScrapedArticle]:
        """Scrape a topic page."""
        url = f"{self.BASE_URL}/tag/{topic}"
        html = await self._fetch_page(session, url)
        if html:
            articles = self._parse_page(html, f"topic:{topic}")
            return articles
        return []

    async def scrape_topics(self, session: aiohttp.ClientSession, topics: list[str] = None) -> list[ScrapedArticle]:
        """Scrape multiple topic pages concurrently."""
        topics = topics or self.TOPICS
        print(f"Scraping {len(topics)} topic pages...")

        tasks = [self.scrape_topic(session, topic) for topic in topics]
        results = await asyncio.gather(*tasks)

        all_articles = []
        seen_urls = set()

        for articles in results:
            for article in articles:
                if article.url not in seen_urls:
                    all_articles.append(article)
                    seen_urls.add(article.url)

        print(f"Found {len(all_articles)} unique articles from topics")
        return all_articles

    async def scrape_all(self) -> list[ScrapedArticle]:
        """Scrape all sources."""
        all_articles = []
        seen_urls = set()

        async with aiohttp.ClientSession() as session:
            # Scrape For You (if authenticated)
            for_you = await self.scrape_for_you(session)
            for article in for_you:
                if article.url not in seen_urls:
                    all_articles.append(article)
                    seen_urls.add(article.url)

            # Scrape Featured
            featured = await self.scrape_featured(session)
            for article in featured:
                if article.url not in seen_urls:
                    all_articles.append(article)
                    seen_urls.add(article.url)

            # Scrape Topics
            topics = await self.scrape_topics(session)
            for article in topics:
                if article.url not in seen_urls:
                    all_articles.append(article)
                    seen_urls.add(article.url)

        print(f"\nTotal unique articles scraped: {len(all_articles)}")
        return all_articles


def convert_to_curator_article(scraped: ScrapedArticle):
    """Convert ScrapedArticle to format compatible with curator."""
    from curator import Article

    return Article(
        url=scraped.url,
        title=scraped.title,
        author=scraped.author,
        publication=scraped.publication or scraped.source,
        summary=scraped.summary,
        published_date=datetime.now(),  # Scraped articles don't have dates easily
        reading_time=scraped.reading_time,
        claps=scraped.claps,
        tags=scraped.tags
    )


async def main():
    """Test the scraper."""
    # To use For You, set MEDIUM_SESSION_COOKIE env var
    scraper = MediumScraper()
    articles = await scraper.scrape_all()

    print("\n" + "=" * 60)
    print("SCRAPED ARTICLES")
    print("=" * 60)

    for i, article in enumerate(articles[:20], 1):
        print(f"\n{i}. [{article.source}] {article.title}")
        print(f"   Author: {article.author}")
        print(f"   URL: {article.url}")


if __name__ == "__main__":
    asyncio.run(main())
