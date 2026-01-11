#!/usr/bin/env python3
"""
AI-Powered Content Scorer
Uses Claude API for intelligent article relevance scoring.
Author: willianpinho
"""

import os
from dataclasses import dataclass
from typing import Optional

import anthropic


@dataclass
class AIScore:
    """Result from AI scoring."""
    relevance_score: float  # 0-100
    categories: list[str]
    reasoning: str
    actionable_insights: list[str]
    wealth_potential: str  # "high", "medium", "low", "none"


class AIScorer:
    """
    Uses Claude to intelligently score article relevance.
    More accurate than keyword matching for nuanced content.
    """

    SYSTEM_PROMPT = """You are an expert content curator for a developer/entrepreneur focused on:

1. **Wealth Building** (HIGHEST PRIORITY):
   - Passive income strategies
   - MicroSaaS and indie hacking
   - Investment strategies for tech professionals
   - Building profitable digital products
   - Reaching millionaire/billionaire level wealth

2. **AI/ML Mastery**:
   - Claude Code, MCP servers, AI agents
   - Practical AI tool usage
   - Automation with AI
   - Prompt engineering

3. **Developer Productivity**:
   - CLI tools (cross-platform: Windows, Mac)
   - Automation scripts (Python preferred)
   - Modern dev tools
   - Open-source alternatives

4. **Software Excellence**:
   - Architecture patterns
   - Best practices from senior/staff engineers
   - System design

5. **Emerging Tech**:
   - Cutting-edge technology to get ahead
   - 2025-2026 trends

Score articles on a 0-100 scale where:
- 90-100: Must-read, directly applicable to wealth building or cutting-edge AI
- 70-89: Highly relevant, actionable content
- 50-69: Interesting but may not be immediately actionable
- 30-49: Tangentially related
- 0-29: Not relevant

Respond in JSON format only."""

    USER_PROMPT_TEMPLATE = """Analyze this Medium article for relevance:

**Title:** {title}
**Author:** {author}
**Publication:** {publication}
**Summary:** {summary}
**Tags:** {tags}

Respond with this exact JSON structure:
{{
  "relevance_score": <0-100>,
  "categories": ["category1", "category2"],
  "reasoning": "Brief explanation of the score",
  "actionable_insights": ["insight1", "insight2"],
  "wealth_potential": "<high|medium|low|none>"
}}"""

    def __init__(self, api_key: Optional[str] = None):
        """Initialize with Anthropic API key."""
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY not found. Set it as environment variable or pass to constructor."
            )
        self.client = anthropic.Anthropic(api_key=self.api_key)

    async def score_article(
        self,
        title: str,
        author: str,
        publication: str,
        summary: str,
        tags: list[str]
    ) -> AIScore:
        """
        Score a single article using Claude.

        Uses claude-3-haiku for cost efficiency.
        """
        import json

        prompt = self.USER_PROMPT_TEMPLATE.format(
            title=title,
            author=author,
            publication=publication,
            summary=summary[:1000],  # Limit summary length
            tags=", ".join(tags)
        )

        try:
            message = self.client.messages.create(
                model="claude-3-5-haiku-20241022",
                max_tokens=500,
                system=self.SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}]
            )

            # Parse JSON response
            response_text = message.content[0].text
            # Clean up response if needed
            if response_text.startswith("```"):
                response_text = response_text.split("```")[1]
                if response_text.startswith("json"):
                    response_text = response_text[4:]

            data = json.loads(response_text)

            return AIScore(
                relevance_score=float(data.get("relevance_score", 0)),
                categories=data.get("categories", []),
                reasoning=data.get("reasoning", ""),
                actionable_insights=data.get("actionable_insights", []),
                wealth_potential=data.get("wealth_potential", "none")
            )

        except Exception as e:
            print(f"AI scoring error: {e}")
            # Return conservative default
            return AIScore(
                relevance_score=50.0,
                categories=["unscored"],
                reasoning=f"Error during scoring: {str(e)}",
                actionable_insights=[],
                wealth_potential="none"
            )

    async def batch_score(
        self,
        articles: list[dict],
        batch_size: int = 5
    ) -> list[AIScore]:
        """
        Score multiple articles in batches.
        Uses async for efficiency.
        """
        import asyncio

        scores = []

        for i in range(0, len(articles), batch_size):
            batch = articles[i:i + batch_size]
            tasks = [
                self.score_article(
                    title=a["title"],
                    author=a["author"],
                    publication=a["publication"],
                    summary=a["summary"],
                    tags=a.get("tags", [])
                )
                for a in batch
            ]
            batch_scores = await asyncio.gather(*tasks)
            scores.extend(batch_scores)

            # Small delay between batches to respect rate limits
            if i + batch_size < len(articles):
                await asyncio.sleep(0.5)

        return scores


class HybridScorer:
    """
    Combines keyword-based and AI scoring for best results.

    - Keyword scoring: Fast, cheap, catches obvious matches
    - AI scoring: Accurate, catches nuanced content, more expensive

    Strategy:
    1. Run keyword scoring first (free)
    2. For borderline articles (score 40-70), use AI scoring
    3. For high-confidence matches (>70), skip AI
    4. For low-confidence (<40), skip AI (not worth it)
    """

    def __init__(self, keyword_scorer, ai_scorer: Optional[AIScorer] = None):
        """Initialize hybrid scorer."""
        self.keyword_scorer = keyword_scorer
        self.ai_scorer = ai_scorer

    async def score(self, article) -> tuple[float, list[str], str]:
        """
        Score article using hybrid approach.

        Returns: (score, categories, reasoning)
        """
        # First pass: keyword scoring
        keyword_score = self.keyword_scorer(article)
        categories = article.matched_categories

        # High confidence - trust keyword score
        if keyword_score >= 70:
            return (keyword_score, categories, "High keyword match")

        # Low confidence - not worth AI scoring
        if keyword_score < 40:
            return (keyword_score, categories, "Low keyword match")

        # Borderline - use AI if available
        if self.ai_scorer:
            try:
                ai_result = await self.ai_scorer.score_article(
                    title=article.title,
                    author=article.author,
                    publication=article.publication,
                    summary=article.summary,
                    tags=article.tags
                )

                # Combine scores (60% AI, 40% keyword)
                combined = (ai_result.relevance_score * 0.6) + (keyword_score * 0.4)

                # Merge categories
                all_categories = list(set(categories + ai_result.categories))

                return (combined, all_categories, ai_result.reasoning)

            except Exception as e:
                print(f"AI scoring failed, using keyword score: {e}")

        return (keyword_score, categories, "Keyword match (AI unavailable)")


# Cost estimation
def estimate_cost(num_articles: int) -> dict:
    """
    Estimate API costs for AI scoring.

    Claude 3.5 Haiku pricing (as of Jan 2025):
    - Input: $0.001 / 1K tokens
    - Output: $0.005 / 1K tokens

    Average article analysis:
    - Input: ~500 tokens (prompt + article info)
    - Output: ~150 tokens (JSON response)
    """
    input_tokens = num_articles * 500
    output_tokens = num_articles * 150

    input_cost = (input_tokens / 1000) * 0.001
    output_cost = (output_tokens / 1000) * 0.005
    total_cost = input_cost + output_cost

    return {
        "articles": num_articles,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "input_cost": f"${input_cost:.4f}",
        "output_cost": f"${output_cost:.4f}",
        "total_cost": f"${total_cost:.4f}",
        "cost_per_article": f"${total_cost / num_articles:.6f}" if num_articles > 0 else "$0"
    }


if __name__ == "__main__":
    # Cost estimation example
    print("Cost Estimation for AI Scoring:")
    print("-" * 40)
    for n in [10, 50, 100, 500]:
        costs = estimate_cost(n)
        print(f"{n:3d} articles: {costs['total_cost']} ({costs['cost_per_article']}/article)")
