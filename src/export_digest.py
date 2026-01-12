#!/usr/bin/env python3
"""
Export Digest to Markdown
Generates a markdown file with curated articles for easy reference.
Author: willianpinho
"""

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path


def export_to_markdown(
    db_path: Path = None,
    output_path: Path = None,
    include_summary: bool = True,
    group_by_category: bool = True
) -> str:
    """
    Export curated articles to a markdown file.

    Args:
        db_path: Path to SQLite database
        output_path: Where to save the markdown file
        include_summary: Include article summaries
        group_by_category: Group articles by matched category

    Returns:
        Path to the generated file
    """
    db_path = db_path or Path(__file__).parent.parent / "data" / "articles.db"

    if not db_path.exists():
        print(f"Database not found: {db_path}")
        return None

    # Default output to ~/.claude/curated-articles.md
    if output_path is None:
        claude_dir = Path.home() / ".claude"
        claude_dir.mkdir(exist_ok=True)
        output_path = claude_dir / "curated-articles.md"

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Get all articles, most recent first
    cursor.execute("""
        SELECT url, title, author, publication, summary,
               score, matched_categories, fetched_at
        FROM articles
        ORDER BY fetched_at DESC, score DESC
    """)

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        print("No articles found in database")
        return None

    # Organize articles
    articles_by_category = {}
    all_articles = []

    for row in rows:
        url, title, author, publication, summary, score, categories_json, fetched_at = row
        categories = json.loads(categories_json) if categories_json else ["uncategorized"]

        article = {
            "url": url,
            "title": title,
            "author": author,
            "publication": publication,
            "summary": summary[:200] + "..." if summary and len(summary) > 200 else summary,
            "score": score or 0,
            "categories": categories,
            "fetched_at": fetched_at
        }

        all_articles.append(article)

        # Group by primary category
        primary_cat = categories[0] if categories else "uncategorized"
        if primary_cat not in articles_by_category:
            articles_by_category[primary_cat] = []
        articles_by_category[primary_cat].append(article)

    # Generate markdown
    lines = [
        "# Medium Curated Articles",
        "",
        f"> Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"> Total articles: {len(all_articles)}",
        "",
        "Use this list to improve your Claude agents and find implementation ideas.",
        "",
        "---",
        "",
    ]

    # Category emoji mapping
    category_emoji = {
        "wealth_building": "💰",
        "ai_agents": "🤖",
        "ai_tools": "🛠️",
        "dev_tools": "⚡",
        "software_engineering": "🏗️",
        "emerging_tech": "🚀",
        "platform_tools": "💻",
        "investing": "📈",
        "productivity": "⏱️",
        "business": "💼",
        "technology": "🔧",
        "priority_author": "⭐",
        "priority_publication": "📰",
        "uncategorized": "📄",
    }

    # Category to agent mapping (for reference)
    category_agents = {
        "wealth_building": ["microsaas-specialist-agent", "saas-architect-agent", "business-model-innovator"],
        "ai_agents": ["ai-agent-architect", "multi-agent-coordinator", "ai-engineer"],
        "ai_tools": ["ai-engineer", "prompt-engineer", "llm-architect"],
        "dev_tools": ["cli-developer", "tooling-engineer", "dx-optimizer"],
        "software_engineering": ["backend-architect", "software-architecture-expert", "code-reviewer"],
        "emerging_tech": ["innovation-scout", "tech-radar-analyst"],
        "platform_tools": ["ios-developer", "android-developer", "mobile-developer"],
        "investing": ["quant-analyst", "risk-manager"],
        "productivity": ["workflow-orchestrator", "automation-architect"],
        "business": ["business-analyst", "product-manager", "prd-specialist"],
        "technology": ["cloud-architect", "devops-engineer"],
    }

    if group_by_category:
        # Sort categories by article count
        sorted_cats = sorted(articles_by_category.items(), key=lambda x: len(x[1]), reverse=True)

        # Table of contents
        lines.append("## Table of Contents")
        lines.append("")
        for cat, arts in sorted_cats:
            emoji = category_emoji.get(cat, "📄")
            lines.append(f"- [{emoji} {cat.replace('_', ' ').title()}](#{cat}) ({len(arts)} articles)")
        lines.append("")
        lines.append("---")
        lines.append("")

        # Articles by category
        for cat, arts in sorted_cats:
            emoji = category_emoji.get(cat, "📄")
            lines.append(f"## {emoji} {cat.replace('_', ' ').title()} {{{cat}}}")
            lines.append("")

            # Show related agents
            related_agents = category_agents.get(cat, [])
            if related_agents:
                lines.append(f"**Related Agents:** `{', '.join(related_agents)}`")
                lines.append("")

            for i, art in enumerate(arts, 1):
                lines.append(f"### {i}. [{art['title']}]({art['url']})")
                lines.append(f"**Author:** {art['author']} | **Score:** {art['score']:.0f}")
                if include_summary and art['summary']:
                    lines.append(f"> {art['summary']}")
                lines.append("")
    else:
        # Flat list sorted by score
        lines.append("## All Articles (by score)")
        lines.append("")
        for i, art in enumerate(sorted(all_articles, key=lambda x: x['score'], reverse=True), 1):
            cats = ", ".join(art['categories'][:2])
            lines.append(f"{i}. [{art['title']}]({art['url']}) - {art['author']} [{cats}] (Score: {art['score']:.0f})")

    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Quick Reference: Agent Improvement Ideas")
    lines.append("")
    lines.append("| Category | Look For | Agents to Update |")
    lines.append("|----------|----------|------------------|")
    lines.append("| AI Agents | New agent patterns, MCP ideas | `ai-agent-architect`, `multi-agent-coordinator` |")
    lines.append("| Dev Tools | CLI tools, automation scripts | `cli-developer`, `tooling-engineer` |")
    lines.append("| Wealth Building | SaaS patterns, monetization | `microsaas-specialist-agent`, `saas-architect-agent` |")
    lines.append("| Software Eng | Architecture patterns, best practices | `backend-architect`, `code-reviewer` |")
    lines.append("| Productivity | Workflow automation, tools | `workflow-orchestrator`, `automation-architect` |")
    lines.append("")
    lines.append(f"*Generated by Medium Curator - {datetime.now().strftime('%Y-%m-%d')}*")

    # Write file
    content = "\n".join(lines)
    output_path.write_text(content, encoding="utf-8")

    print(f"Exported {len(all_articles)} articles to {output_path}")
    return str(output_path)


def export_links_only(output_path: Path = None) -> str:
    """Export just the links in a simple format for quick scanning."""
    db_path = Path(__file__).parent.parent / "data" / "articles.db"

    if not db_path.exists():
        return None

    output_path = output_path or Path.home() / ".claude" / "curated-links.txt"

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT title, url, score, matched_categories
        FROM articles
        ORDER BY score DESC
    """)

    lines = [
        "# Medium Curated Links",
        f"# Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "#" + "=" * 50,
        ""
    ]

    for row in cursor.fetchall():
        title, url, score, cats = row
        categories = json.loads(cats) if cats else []
        cat_str = categories[0] if categories else "misc"
        lines.append(f"[{score:.0f}] [{cat_str}] {title}")
        lines.append(f"    {url}")
        lines.append("")

    conn.close()

    content = "\n".join(lines)
    output_path.write_text(content, encoding="utf-8")

    print(f"Exported links to {output_path}")
    return str(output_path)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Export curated articles to markdown")
    parser.add_argument("--output", "-o", help="Output file path")
    parser.add_argument("--links-only", action="store_true", help="Export just links (txt format)")
    parser.add_argument("--no-summary", action="store_true", help="Exclude summaries")
    parser.add_argument("--flat", action="store_true", help="Flat list instead of grouped")

    args = parser.parse_args()

    output = Path(args.output) if args.output else None

    if args.links_only:
        export_links_only(output)
    else:
        export_to_markdown(
            output_path=output,
            include_summary=not args.no_summary,
            group_by_category=not args.flat
        )
