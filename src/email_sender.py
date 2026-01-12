#!/usr/bin/env python3
"""
Email Delivery System for Medium Curator
Supports multiple providers: SMTP, Resend, SendGrid
Author: willianpinho
"""

import os
import smtplib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

import yaml


@dataclass
class EmailConfig:
    """Email configuration."""
    provider: str  # "smtp", "resend", "sendgrid"
    recipient: str
    sender: str
    sender_name: str = "Medium Curator"
    # SMTP specific
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True
    # API specific (Resend, SendGrid)
    api_key: Optional[str] = None


class EmailProvider(ABC):
    """Abstract base class for email providers."""

    @abstractmethod
    def send(self, to: str, subject: str, html_body: str, text_body: str, attachments: list = None) -> bool:
        """Send an email. Returns True on success."""
        pass


class SMTPProvider(EmailProvider):
    """Send emails via SMTP (Gmail, Outlook, etc.)."""

    def __init__(self, config: EmailConfig):
        self.config = config

    def send(self, to: str, subject: str, html_body: str, text_body: str, attachments: list = None) -> bool:
        from email.mime.base import MIMEBase
        from email import encoders

        try:
            msg = MIMEMultipart("mixed")
            msg["Subject"] = subject
            msg["From"] = f"{self.config.sender_name} <{self.config.sender}>"
            msg["To"] = to

            # Create alternative part for text/html
            alt_part = MIMEMultipart("alternative")
            alt_part.attach(MIMEText(text_body, "plain"))
            alt_part.attach(MIMEText(html_body, "html"))
            msg.attach(alt_part)

            # Add attachments
            if attachments:
                for attachment in attachments:
                    filepath = Path(attachment["path"])
                    if filepath.exists():
                        part = MIMEBase("application", "octet-stream")
                        part.set_payload(filepath.read_bytes())
                        encoders.encode_base64(part)
                        part.add_header(
                            "Content-Disposition",
                            f"attachment; filename={attachment['filename']}"
                        )
                        msg.attach(part)

            # Connect and send
            if self.config.smtp_use_tls:
                server = smtplib.SMTP(self.config.smtp_host, self.config.smtp_port)
                server.starttls()
            else:
                server = smtplib.SMTP_SSL(self.config.smtp_host, self.config.smtp_port)

            server.login(self.config.smtp_user, self.config.smtp_password)
            server.send_message(msg)
            server.quit()
            return True

        except Exception as e:
            print(f"SMTP send failed: {e}")
            return False


class ResendProvider(EmailProvider):
    """Send emails via Resend API (recommended)."""

    def __init__(self, config: EmailConfig):
        self.config = config
        self.api_key = config.api_key or os.getenv("RESEND_API_KEY")

    def send(self, to: str, subject: str, html_body: str, text_body: str, attachments: list = None) -> bool:
        import base64
        try:
            import resend
            resend.api_key = self.api_key

            params = {
                "from": f"{self.config.sender_name} <{self.config.sender}>",
                "to": [to],
                "subject": subject,
                "html": html_body,
                "text": text_body,
            }

            # Add attachments (Resend format)
            if attachments:
                resend_attachments = []
                for attachment in attachments:
                    filepath = Path(attachment["path"])
                    if filepath.exists():
                        content = filepath.read_bytes()
                        resend_attachments.append({
                            "filename": attachment["filename"],
                            "content": list(content),  # Resend expects list of bytes
                        })
                if resend_attachments:
                    params["attachments"] = resend_attachments

            resend.Emails.send(params)
            return True

        except Exception as e:
            print(f"Resend send failed: {e}")
            return False


class SendGridProvider(EmailProvider):
    """Send emails via SendGrid API."""

    def __init__(self, config: EmailConfig):
        self.config = config
        self.api_key = config.api_key or os.getenv("SENDGRID_API_KEY")

    def send(self, to: str, subject: str, html_body: str, text_body: str, attachments: list = None) -> bool:
        import base64
        try:
            from sendgrid import SendGridAPIClient
            from sendgrid.helpers.mail import Mail, Email, To, Content, Attachment, FileContent, FileName, FileType, Disposition

            message = Mail(
                from_email=Email(self.config.sender, self.config.sender_name),
                to_emails=To(to),
                subject=subject,
            )
            message.add_content(Content("text/plain", text_body))
            message.add_content(Content("text/html", html_body))

            # Add attachments
            if attachments:
                for attachment in attachments:
                    filepath = Path(attachment["path"])
                    if filepath.exists():
                        content = filepath.read_bytes()
                        encoded = base64.b64encode(content).decode()
                        sg_attachment = Attachment(
                            FileContent(encoded),
                            FileName(attachment["filename"]),
                            FileType("text/plain"),
                            Disposition("attachment")
                        )
                        message.add_attachment(sg_attachment)

            sg = SendGridAPIClient(self.api_key)
            response = sg.send(message)
            return response.status_code in (200, 201, 202)

        except Exception as e:
            print(f"SendGrid send failed: {e}")
            return False


class EmailSender:
    """Main email sender class with template support."""

    def __init__(self, config_path: Optional[Path] = None):
        """Initialize email sender."""
        self.config_path = config_path or Path(__file__).parent.parent / "config" / "email.yaml"
        self.template_path = Path(__file__).parent.parent / "templates"
        self.config = self._load_config()
        self.provider = self._get_provider()

    def _load_config(self) -> EmailConfig:
        """Load email configuration."""
        # Try to load from file
        if self.config_path.exists():
            with open(self.config_path, "r") as f:
                data = yaml.safe_load(f)
                return EmailConfig(**data)

        # Fall back to environment variables
        smtp_port_str = os.getenv("SMTP_PORT", "") or "587"
        return EmailConfig(
            provider=os.getenv("EMAIL_PROVIDER", "smtp"),
            recipient=os.getenv("EMAIL_RECIPIENT", ""),
            sender=os.getenv("EMAIL_SENDER", ""),
            smtp_host=os.getenv("SMTP_HOST") or "smtp.gmail.com",
            smtp_port=int(smtp_port_str),
            smtp_user=os.getenv("SMTP_USER", ""),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            api_key=os.getenv("EMAIL_API_KEY") or os.getenv("RESEND_API_KEY", ""),
        )

    def _get_provider(self) -> EmailProvider:
        """Get the appropriate email provider."""
        providers = {
            "smtp": SMTPProvider,
            "resend": ResendProvider,
            "sendgrid": SendGridProvider,
        }
        provider_class = providers.get(self.config.provider, SMTPProvider)
        return provider_class(self.config)

    def render_digest(self, articles: list, date: datetime = None) -> tuple[str, str]:
        """
        Render email digest from articles.

        Returns: (html_body, text_body)
        """
        date = date or datetime.now()
        date_str = date.strftime("%Y-%m-%d")

        # Group articles by category for better organization
        categories = {}
        for article in articles:
            main_category = article.matched_categories[0] if article.matched_categories else "other"
            if main_category not in categories:
                categories[main_category] = []
            categories[main_category].append(article)

        # Render HTML
        html = self._render_html(articles, categories, date_str)

        # Render plain text
        text = self._render_text(articles, categories, date_str)

        return html, text

    def _render_html(self, articles: list, categories: dict, date_str: str) -> str:
        """Render HTML email body."""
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
            "priority_author": "⭐",
            "priority_publication": "📰",
            "other": "📄",
        }

        html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Medium Digest - {date_str}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 700px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            background-color: #fff;
            border-radius: 8px;
            padding: 30px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #1a1a1a;
            border-bottom: 3px solid #00ab6c;
            padding-bottom: 15px;
            margin-bottom: 30px;
        }}
        h2 {{
            color: #00ab6c;
            margin-top: 30px;
            margin-bottom: 15px;
        }}
        .article {{
            margin-bottom: 25px;
            padding: 15px;
            background-color: #f9f9f9;
            border-radius: 6px;
            border-left: 4px solid #00ab6c;
        }}
        .article-title {{
            font-size: 18px;
            font-weight: 600;
            color: #1a1a1a;
            text-decoration: none;
            display: block;
            margin-bottom: 8px;
        }}
        .article-title:hover {{
            color: #00ab6c;
        }}
        .article-meta {{
            font-size: 13px;
            color: #666;
            margin-bottom: 8px;
        }}
        .article-summary {{
            font-size: 14px;
            color: #444;
        }}
        .score {{
            display: inline-block;
            background-color: #00ab6c;
            color: white;
            padding: 2px 8px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
        }}
        .tags {{
            margin-top: 10px;
        }}
        .tag {{
            display: inline-block;
            background-color: #e8e8e8;
            color: #666;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            margin-right: 5px;
        }}
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #ddd;
            font-size: 12px;
            color: #666;
            text-align: center;
        }}
        .stats {{
            background-color: #f0f7f4;
            padding: 15px;
            border-radius: 6px;
            margin-bottom: 30px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📚 Medium Digest</h1>
        <p style="color: #666;">{date_str} | {len(articles)} articles curated for you</p>

        <div class="stats">
            <strong>Today's Focus:</strong>
            {' • '.join([f"{category_emoji.get(cat, '📄')} {cat.replace('_', ' ').title()} ({len(arts)})"
                         for cat, arts in categories.items()])}
        </div>
"""

        # Add articles by category
        for category, cat_articles in categories.items():
            emoji = category_emoji.get(category, "📄")
            html += f"""
        <h2>{emoji} {category.replace('_', ' ').title()}</h2>
"""
            for article in cat_articles:
                score_color = "#00ab6c" if article.score >= 70 else "#f5a623" if article.score >= 50 else "#999"
                html += f"""
        <div class="article">
            <a href="{article.url}" class="article-title">{article.title}</a>
            <div class="article-meta">
                <span class="score" style="background-color: {score_color}">{article.score:.0f}</span>
                by <strong>{article.author}</strong>
                {f'in {article.publication}' if article.publication else ''}
                {f'• {article.reading_time} min read' if article.reading_time else ''}
            </div>
            <div class="article-summary">{article.summary[:200]}...</div>
            <div class="tags">
                {' '.join([f'<span class="tag">{tag}</span>' for tag in (article.tags or [])[:5]])}
            </div>
        </div>
"""

        html += """
        <div class="footer">
            <p>Curated by <strong>Medium Curator</strong> | Powered by Claude AI</p>
            <p>Focus on what matters: business, technology, wealth building</p>
        </div>
    </div>
</body>
</html>
"""
        return html

    def _render_text(self, articles: list, categories: dict, date_str: str) -> str:
        """Render plain text email body."""
        lines = [
            f"MEDIUM DIGEST - {date_str}",
            f"{len(articles)} articles curated for you",
            "=" * 50,
            "",
        ]

        for category, cat_articles in categories.items():
            lines.append(f"\n## {category.replace('_', ' ').upper()}")
            lines.append("-" * 40)

            for article in cat_articles:
                lines.append(f"\n[{article.score:.0f}] {article.title}")
                lines.append(f"    By: {article.author}")
                lines.append(f"    URL: {article.url}")
                lines.append(f"    {article.summary[:150]}...")

        lines.extend([
            "",
            "=" * 50,
            "Curated by Medium Curator | Powered by Claude AI",
        ])

        return "\n".join(lines)

    def send_digest(
        self,
        articles: list,
        recipient: Optional[str] = None,
        attachments: list = None
    ) -> bool:
        """
        Send digest email with curated articles.

        Args:
            articles: List of Article objects
            recipient: Email recipient (optional, uses config if not provided)
            attachments: List of dicts with 'path' and 'filename' keys

        Returns True on success.
        """
        if not articles:
            print("No articles to send")
            return False

        recipient = recipient or self.config.recipient
        date = datetime.now()
        date_str = date.strftime("%Y-%m-%d")

        subject = f"[Medium Curator] - {date_str} - {len(articles)} Artigos"
        html_body, text_body = self.render_digest(articles, date)

        success = self.provider.send(recipient, subject, html_body, text_body, attachments)

        if success:
            print(f"Digest sent successfully to {recipient}")
            if attachments:
                print(f"  Attachments: {[a['filename'] for a in attachments]}")
        else:
            print(f"Failed to send digest to {recipient}")

        return success


# Example email config file
EMAIL_CONFIG_TEMPLATE = """
# Email Configuration for Medium Curator
# Choose one provider and configure it

provider: "smtp"  # Options: smtp, resend, sendgrid

# Recipient (your email)
recipient: "your-email@gmail.com"

# Sender (for transactional emails)
sender: "curator@yourdomain.com"
sender_name: "Medium Curator"

# SMTP Configuration (for Gmail, use App Password)
smtp_host: "smtp.gmail.com"
smtp_port: 587
smtp_user: "your-gmail@gmail.com"
smtp_password: "your-app-password"
smtp_use_tls: true

# API Key (for Resend or SendGrid)
# api_key: "re_xxxx" or "SG.xxxx"
"""


def create_config_template():
    """Create email config template file."""
    config_path = Path(__file__).parent.parent / "config" / "email.yaml"
    if not config_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w") as f:
            f.write(EMAIL_CONFIG_TEMPLATE)
        print(f"Created email config template at {config_path}")


if __name__ == "__main__":
    create_config_template()
