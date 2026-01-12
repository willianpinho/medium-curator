#!/usr/bin/env python3
"""
Medium Curator - Main Entry Point
Automated curation of Medium articles with AI scoring and email delivery.
Author: willianpinho
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from curator import MediumCurator
from email_sender import EmailSender


async def run_curation(
    days_back: int = 1,
    send_email: bool = True,
    recipient: str = None,
    dry_run: bool = False
) -> int:
    """
    Run the complete curation pipeline.

    Returns: Number of articles curated
    """
    print("=" * 60)
    print(f"MEDIUM CURATOR - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # Initialize components
    curator = MediumCurator()

    # Run curation
    articles = await curator.curate(days_back=days_back)

    if not articles:
        print("\nNo new articles found matching your interests.")
        return 0

    # Display results
    print("\n" + "-" * 60)
    print(f"CURATED {len(articles)} ARTICLES")
    print("-" * 60)

    for i, article in enumerate(articles[:10], 1):  # Show top 10
        print(f"\n{i}. [{article.score:.0f}] {article.title}")
        print(f"   Author: {article.author}")
        print(f"   Categories: {', '.join(article.matched_categories[:3])}")
        print(f"   URL: {article.url}")

    if len(articles) > 10:
        print(f"\n... and {len(articles) - 10} more articles")

    # Export to markdown BEFORE sending email (so we can attach files)
    attachments = []
    try:
        from export_digest import export_to_markdown, export_links_only
        print("\n" + "-" * 60)
        print("EXPORTING TO MARKDOWN")
        print("-" * 60)

        # Export full markdown with summaries
        md_path = export_to_markdown()
        if md_path:
            print(f"Full digest: {md_path}")
            attachments.append({
                "path": md_path,
                "filename": f"medium-curator-{datetime.now().strftime('%Y-%m-%d')}.md"
            })

        # Export simple links list
        txt_path = export_links_only()
        if txt_path:
            print(f"Links only: {txt_path}")
            attachments.append({
                "path": txt_path,
                "filename": f"medium-links-{datetime.now().strftime('%Y-%m-%d')}.txt"
            })

    except Exception as e:
        print(f"Export error (non-fatal): {e}")

    # Send email if requested
    if send_email and not dry_run:
        print("\n" + "-" * 60)
        print("SENDING EMAIL DIGEST")
        print("-" * 60)

        sender = EmailSender()
        success = sender.send_digest(articles, recipient=recipient, attachments=attachments)

        if success:
            # Mark articles as sent
            curator._mark_as_sent([a.id for a in articles])
            print("Email sent and articles marked as delivered.")
        else:
            print("Email delivery failed. Articles will be included in next digest.")

    elif dry_run:
        print("\n[DRY RUN] Skipping email delivery")

    return len(articles)


def setup_environment():
    """Setup environment and create necessary directories."""
    project_dir = Path(__file__).parent.parent
    dirs = ["data", "config", "logs"]

    for d in dirs:
        (project_dir / d).mkdir(parents=True, exist_ok=True)

    print(f"Project directory: {project_dir}")
    print(f"Created directories: {', '.join(dirs)}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Medium Curator - Automated content curation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run curation and send email
  python main.py

  # Dry run (no email)
  python main.py --dry-run

  # Curate last 3 days
  python main.py --days 3

  # Send to specific email
  python main.py --email your@email.com

  # Setup environment
  python main.py --setup
        """
    )

    parser.add_argument(
        "--days", "-d",
        type=int,
        default=1,
        help="Number of days to look back (default: 1)"
    )
    parser.add_argument(
        "--email", "-e",
        type=str,
        default=None,
        help="Override recipient email"
    )
    parser.add_argument(
        "--no-email",
        action="store_true",
        help="Skip email delivery"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without sending email or saving state"
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="Setup environment and exit"
    )

    args = parser.parse_args()

    if args.setup:
        setup_environment()
        return 0

    # Run curation
    try:
        count = asyncio.run(run_curation(
            days_back=args.days,
            send_email=not args.no_email,
            recipient=args.email,
            dry_run=args.dry_run
        ))
        return 0  # Success even with 0 articles (not an error)
    except KeyboardInterrupt:
        print("\nCuration cancelled by user")
        return 130
    except Exception as e:
        print(f"\nError: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
