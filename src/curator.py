#!/usr/bin/env python3
"""
Medium Content Curator
Automated curation of Medium articles based on interests.
Author: willianpinho
"""

import asyncio
import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import aiohttp
import feedparser
import yaml
from bs4 import BeautifulSoup


@dataclass
class Article:
    """Represents a Medium article."""
    url: str
    title: str
    author: str
    publication: str
    summary: str
    published_date: datetime
    reading_time: int = 0
    claps: int = 0
    tags: list[str] = field(default_factory=list)
    score: float = 0.0
    matched_categories: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        """Generate unique ID from URL."""
        return hashlib.md5(self.url.encode()).hexdigest()


class MediumCurator:
    """Main curator class for fetching and scoring Medium articles."""

    # Medium RSS feed templates
    RSS_TEMPLATES = {
        "tag": "https://medium.com/feed/tag/{tag}",
        "publication": "https://medium.com/feed/{publication}",
        "user": "https://medium.com/feed/@{username}",
    }

    def __init__(self, config_path: Optional[Path] = None):
        """Initialize curator with configuration."""
        self.config_path = config_path or Path(__file__).parent.parent / "config" / "interests.yaml"
        self.config = self._load_config()
        self.db_path = Path(__file__).parent.parent / "data" / "articles.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _load_config(self) -> dict:
        """Load configuration from YAML file."""
        with open(self.config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _init_db(self):
        """Initialize SQLite database for tracking articles."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS articles (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                author TEXT,
                publication TEXT,
                summary TEXT,
                published_date TEXT,
                reading_time INTEGER,
                claps INTEGER,
                tags TEXT,
                score REAL,
                matched_categories TEXT,
                fetched_at TEXT,
                sent_at TEXT
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_published ON articles(published_date)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_score ON articles(score)
        """)
        conn.commit()
        conn.close()

    def _article_exists(self, article_id: str) -> bool:
        """Check if article already exists in database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM articles WHERE id = ?", (article_id,))
        exists = cursor.fetchone() is not None
        conn.close()
        return exists

    def _save_article(self, article: Article):
        """Save article to database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO articles
            (id, url, title, author, publication, summary, published_date,
             reading_time, claps, tags, score, matched_categories, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            article.id,
            article.url,
            article.title,
            article.author,
            article.publication,
            article.summary,
            article.published_date.isoformat() if article.published_date else None,
            article.reading_time,
            article.claps,
            json.dumps(article.tags),
            article.score,
            json.dumps(article.matched_categories),
            datetime.now().isoformat()
        ))
        conn.commit()
        conn.close()

    def _mark_as_sent(self, article_ids: list[str]):
        """Mark articles as sent in email."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.executemany(
            "UPDATE articles SET sent_at = ? WHERE id = ?",
            [(now, aid) for aid in article_ids]
        )
        conn.commit()
        conn.close()

    def score_article(self, article: Article) -> float:
        """
        Score an article based on configured interests.
        Returns a score between 0-100.
        """
        score = 0.0
        matched = []

        # Combine title and summary for matching
        text = f"{article.title} {article.summary}".lower()

        for category, config in self.config["categories"].items():
            weight = config["weight"]
            keywords = config["keywords"]
            negative = config.get("negative_keywords", [])

            # Check for negative keywords first
            if any(str(neg).lower() in text for neg in negative):
                continue

            # Count keyword matches
            matches = sum(1 for kw in keywords if str(kw).lower() in text)
            if matches > 0:
                # Diminishing returns for multiple matches
                category_score = weight * min(matches / len(keywords) * 2, 1.0)
                score += category_score
                matched.append(category)

        # Bonus for priority publications
        if article.publication in self.config.get("priority_publications", []):
            score *= 1.2
            matched.append("priority_publication")

        # Bonus for priority authors
        if article.author in self.config.get("priority_authors", []):
            score *= 1.3
            matched.append("priority_author")

        # Normalize to 0-100
        article.score = min(score, 100.0)
        article.matched_categories = matched

        return article.score

    async def fetch_rss_feed(self, session: aiohttp.ClientSession, url: str) -> list[Article]:
        """Fetch and parse an RSS feed."""
        articles = []
        try:
            async with session.get(url, timeout=30) as response:
                if response.status == 200:
                    content = await response.text()
                    feed = feedparser.parse(content)

                    for entry in feed.entries:
                        # Extract publication from feed title or URL
                        publication = feed.feed.get("title", "Medium")

                        # Parse author
                        author = entry.get("author", "Unknown")
                        if author.startswith("@"):
                            author = author[1:]

                        # Parse published date
                        pub_date = None
                        if hasattr(entry, "published_parsed") and entry.published_parsed:
                            pub_date = datetime(*entry.published_parsed[:6])

                        # Extract reading time from content if available
                        reading_time = 0
                        if hasattr(entry, "content"):
                            content_text = entry.content[0].value if entry.content else ""
                            word_count = len(content_text.split())
                            reading_time = max(1, word_count // 200)  # ~200 words per minute

                        # Clean summary
                        summary = entry.get("summary", "")
                        summary = BeautifulSoup(summary, "html.parser").get_text()[:500]

                        # Extract tags
                        tags = [tag.term for tag in entry.get("tags", [])]

                        article = Article(
                            url=entry.link,
                            title=entry.title,
                            author=author,
                            publication=publication,
                            summary=summary,
                            published_date=pub_date,
                            reading_time=reading_time,
                            tags=tags
                        )
                        articles.append(article)

        except Exception as e:
            print(f"Error fetching {url}: {e}")

        return articles

    async def fetch_all_feeds(self) -> list[Article]:
        """Fetch articles from all configured sources."""
        all_articles = []
        urls = []

        # Build feed URLs from tags
        for tag in self.config.get("medium_tags", []):
            urls.append(self.RSS_TEMPLATES["tag"].format(tag=tag))

        # Add priority authors
        for author in self.config.get("priority_authors", []):
            urls.append(self.RSS_TEMPLATES["user"].format(username=author))

        # Fetch all feeds concurrently
        async with aiohttp.ClientSession(
            headers={"User-Agent": "MediumCurator/1.0"}
        ) as session:
            tasks = [self.fetch_rss_feed(session, url) for url in urls]
            results = await asyncio.gather(*tasks)

            for articles in results:
                all_articles.extend(articles)

        # Deduplicate by URL
        seen = set()
        unique_articles = []
        for article in all_articles:
            if article.url not in seen:
                seen.add(article.url)
                unique_articles.append(article)

        return unique_articles

    async def curate(self, days_back: int = 1, use_scraper: bool = True) -> list[Article]:
        """
        Main curation pipeline.

        1. Fetch articles from RSS feeds
        2. Fetch articles from web scraper (Featured, Topics)
        3. Filter by date
        4. Score each article
        5. Filter by minimum score
        6. Return top articles
        """
        print(f"Fetching articles from the last {days_back} day(s)...")

        # Fetch from RSS feeds
        articles = await self.fetch_all_feeds()
        print(f"Found {len(articles)} articles from RSS feeds")

        # Fetch from web scraper (Featured + Topics)
        if use_scraper:
            try:
                from medium_scraper import MediumScraper
                scraper = MediumScraper()
                scraped = await scraper.scrape_all()

                # Convert scraped articles to Article format
                for s in scraped:
                    # Skip if already have this URL
                    if any(a.url == s.url for a in articles):
                        continue

                    article = Article(
                        url=s.url,
                        title=s.title,
                        author=s.author,
                        publication=s.publication or s.source,
                        summary=s.summary,
                        published_date=datetime.now(),  # Scraped don't have dates
                        reading_time=s.reading_time,
                        claps=s.claps,
                        tags=s.tags
                    )
                    articles.append(article)

                print(f"After scraper: {len(articles)} total articles")
            except Exception as e:
                print(f"Scraper error (continuing with RSS only): {e}")

        # Filter by date
        cutoff = datetime.now() - timedelta(days=days_back)
        articles = [
            a for a in articles
            if a.published_date and a.published_date > cutoff
        ]
        print(f"After date filter: {len(articles)} articles")

        # Filter out already processed articles
        articles = [a for a in articles if not self._article_exists(a.id)]
        print(f"After dedup filter: {len(articles)} new articles")

        # Score articles
        for article in articles:
            self.score_article(article)

        # Filter by minimum score
        min_score = self.config["scoring"]["min_score_threshold"]
        articles = [a for a in articles if a.score >= min_score]
        print(f"After score filter (>= {min_score}): {len(articles)} articles")

        # Sort by score and limit (0 = unlimited)
        articles.sort(key=lambda a: a.score, reverse=True)
        max_articles = self.config["scoring"]["max_articles_per_digest"]
        if max_articles > 0:
            articles = articles[:max_articles]

        # Save to database
        for article in articles:
            self._save_article(article)

        print(f"Curated {len(articles)} articles")
        return articles

    def get_unsent_articles(self) -> list[Article]:
        """Get articles that haven't been sent yet."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        max_articles = self.config["scoring"]["max_articles_per_digest"]

        if max_articles > 0:
            cursor.execute("""
                SELECT url, title, author, publication, summary, published_date,
                       reading_time, claps, tags, score, matched_categories
                FROM articles
                WHERE sent_at IS NULL AND score >= ?
                ORDER BY score DESC
                LIMIT ?
            """, (
                self.config["scoring"]["min_score_threshold"],
                max_articles
            ))
        else:
            cursor.execute("""
                SELECT url, title, author, publication, summary, published_date,
                       reading_time, claps, tags, score, matched_categories
                FROM articles
                WHERE sent_at IS NULL AND score >= ?
                ORDER BY score DESC
            """, (
                self.config["scoring"]["min_score_threshold"],
            ))

        articles = []
        for row in cursor.fetchall():
            article = Article(
                url=row[0],
                title=row[1],
                author=row[2],
                publication=row[3],
                summary=row[4],
                published_date=datetime.fromisoformat(row[5]) if row[5] else None,
                reading_time=row[6] or 0,
                claps=row[7] or 0,
                tags=json.loads(row[8]) if row[8] else [],
                score=row[9] or 0.0,
                matched_categories=json.loads(row[10]) if row[10] else []
            )
            articles.append(article)

        conn.close()
        return articles


async def main():
    """Test the curator."""
    curator = MediumCurator()
    articles = await curator.curate(days_back=2)

    print("\n" + "=" * 60)
    print("CURATED ARTICLES")
    print("=" * 60)

    for i, article in enumerate(articles, 1):
        print(f"\n{i}. [{article.score:.1f}] {article.title}")
        print(f"   Author: {article.author} | Publication: {article.publication}")
        print(f"   Categories: {', '.join(article.matched_categories)}")
        print(f"   URL: {article.url}")


if __name__ == "__main__":
    asyncio.run(main())
