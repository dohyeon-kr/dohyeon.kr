#!/usr/bin/env python3
"""Small loopback-only visitor counter compatible with the legacy Astro DB."""

from __future__ import annotations

import json
import math
import base64
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from contextlib import contextmanager
import hashlib
import hmac
import os
import re
import secrets
import signal
import sqlite3
import threading
import time
import unicodedata
import uuid
from http.client import HTTPConnection
from datetime import datetime, date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit, parse_qs, quote, urlencode
from zoneinfo import ZoneInfo


KST = ZoneInfo("Asia/Seoul")

# Search engines, link previews, AI crawlers and automated browsers, told apart by User-Agent. Some run
# the page's scripts, so without this every page they crawl counts as a visit. Their requests get the
# usual answer but only a per-day count per reason (bot_visits). In-app browsers (KAKAOTALK, Instagram,
# NAVER(inapp, FBAN/FBAV ...) are people and match none of these.
# Same list as dohyeon-kr/metrics api/src/bots.js; change them together.
BOT_RULES = (
    ("meta", re.compile(r"meta-webindexer|meta-externalagent|meta-externalfetcher|meta-externalads|agent\.meta\.ai|facebookexternalhit|facebookcatalog|facebot", re.I)),
    ("google", re.compile(r"googlebot|google-inspectiontool|googleother|google-extended|adsbot-google|mediapartners-google|apis-google|feedfetcher-google|google-read-aloud|storebot-google|google-pagerenderer|google-site-verification|google-safety|google-adwords|google-structured-data|googleproducer", re.I)),
    ("bing", re.compile(r"bingbot|bingpreview|msnbot|adidxbot", re.I)),
    ("naver", re.compile(r"\byeti\b|ads-naver", re.I)),
    ("daum", re.compile(r"\bdaumoa\b|\bdaum/\d", re.I)),
    ("ai", re.compile(r"gptbot|chatgpt-user|oai-searchbot|claudebot|claude-user|claude-searchbot|anthropic-ai|perplexitybot|perplexity-user|bytespider|ccbot|amazonbot|cohere-ai|diffbot|youbot|mistralai-user|duckassistbot|ai2bot|timpibot|imagesiftbot", re.I)),
    ("search", re.compile(r"applebot|yandex(bot|images|metrika|mobilebot)|baiduspider|duckduckbot|duckduckgo-favicons|sogou|seznambot|petalbot|qwantify|mojeekbot|coccocbot", re.I)),
    ("preview", re.compile(r"twitterbot|slackbot|slack-imgproxy|discordbot|telegrambot|linkedinbot|pinterestbot|skypeuripreview|redditbot|embedly|iframely|kakaotalk-scrap|kakaostory-og-reader|whatsapp/|bluesky cardyb|mastodon/|vkshare|tumblr/|snapchat/|viber/|line-poker|zoombot", re.I)),
    ("seo", re.compile(r"ahrefs|semrush|mj12bot|dotbot|blexbot|serpstat|dataforseo|screaming frog|sitebulb|seokicks|barkrowler|megaindex|linkdex", re.I)),
    ("monitor", re.compile(r"uptimerobot|pingdom|statuscake|site24x7|gtmetrix|chrome-lighthouse|lighthouse|pagespeed|\bptst\b|datadog|checkly|newrelicpinger|better ?uptime|freshping|hetrixtools|gatus", re.I)),
    ("scanner", re.compile(r"censysinspect|zgrab|l9scan|leakix|netcraft|paloaltonetworks|expanse|img2dataset|pimeyes|check-host|globalping|validator\.nu|(?<![a-z])scanner(?![a-z])", re.I)),
    ("headless", re.compile(r"headlesschrome|phantomjs|puppeteer|playwright|selenium|webdriver|prerender|splash\b|\bslimerjs", re.I)),
    ("other", re.compile(r"(?:bot|crawl|crawler|crawling|spider|scraper)(?![a-z])", re.I)),
)


def bot_reason(user_agent: object) -> str | None:
    if not isinstance(user_agent, str) or not user_agent:
        return None
    text = re.sub(r"\bcubot\b", "phone", user_agent[:512], flags=re.I)  # a phone maker
    for reason, pattern in BOT_RULES:
        if pattern.search(text):
            return reason
    return None


class VisitStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._featured_lock = threading.Lock()
        self._featured_snapshot = None
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS stats_total (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    total INTEGER NOT NULL CHECK (total >= 0),
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS stats_daily (
                    day TEXT PRIMARY KEY,
                    total INTEGER NOT NULL CHECK (total >= 0),
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS stats_post_views (
                    slug TEXT PRIMARY KEY,
                    total INTEGER NOT NULL CHECK (total >= 0),
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bot_visits (
                    day TEXT NOT NULL, reason TEXT NOT NULL, total INTEGER NOT NULL,
                    PRIMARY KEY (day, reason)
                );
                CREATE TABLE IF NOT EXISTS stats_post_daily (
                    day TEXT NOT NULL, slug TEXT NOT NULL, total INTEGER NOT NULL,
                    PRIMARY KEY (day, slug)
                );
                CREATE TABLE IF NOT EXISTS post_likes (
                    post_slug TEXT NOT NULL,
                    visitor_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (post_slug, visitor_hash)
                );
                CREATE INDEX IF NOT EXISTS post_likes_post
                    ON post_likes (post_slug, created_at);
                CREATE TABLE IF NOT EXISTS post_shares (
                    post_slug TEXT PRIMARY KEY,
                    total INTEGER NOT NULL CHECK (total >= 0),
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dashboard_meta (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS comment_moderation (
                    comment_id TEXT PRIMARY KEY REFERENCES anonymous_comments(id),
                    hidden INTEGER NOT NULL DEFAULT 0 CHECK (hidden IN (0, 1))
                );
                CREATE TABLE IF NOT EXISTS anonymous_comments (
                    id TEXT PRIMARY KEY,
                    post_slug TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    body TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('visible', 'deleted')),
                    delete_token_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    deleted_at TEXT
                );
                CREATE INDEX IF NOT EXISTS anonymous_comments_post
                    ON anonymous_comments (post_slug, status, created_at);
                """
            )
            connection.execute(
                "INSERT OR IGNORE INTO dashboard_meta VALUES ('post_daily_since', ?)",
                (datetime.now(KST).isoformat(),),
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO stats_total (id, total, updated_at)
                VALUES (1, 0, ?)
                """,
                (datetime.now().astimezone().isoformat(),),
            )

    @staticmethod
    def _day(now: datetime | None = None) -> str:
        current = now or datetime.now(KST)
        return current.astimezone(KST).date().isoformat()

    def get(self, now: datetime | None = None) -> dict[str, int]:
        day = self._day(now)
        with self._connect() as connection:
            total_row = connection.execute(
                "SELECT total FROM stats_total WHERE id = 1"
            ).fetchone()
            today_row = connection.execute(
                "SELECT total FROM stats_daily WHERE day = ?", (day,)
            ).fetchone()
        return {
            "today": int(today_row[0]) if today_row else 0,
            "total": int(total_row[0]) if total_row else 0,
        }

    def count_bot(self, reason: str, now: datetime | None = None) -> None:
        """Counts a visit or post view a bot asked for, instead of counting it as a visit."""
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO bot_visits VALUES (?, ?, 1) "
                "ON CONFLICT(day, reason) DO UPDATE SET total = total + 1",
                (self._day(now), reason),
            )

    def increment(self, now: datetime | None = None) -> dict[str, int]:
        current = now or datetime.now(KST)
        day = self._day(current)
        updated_at = current.astimezone().isoformat()

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                UPDATE stats_total
                SET total = total + 1, updated_at = ?
                WHERE id = 1
                """,
                (updated_at,),
            )
            connection.execute(
                """
                INSERT INTO stats_daily (day, total, updated_at)
                VALUES (?, 1, ?)
                ON CONFLICT(day) DO UPDATE SET
                    total = total + 1,
                    updated_at = excluded.updated_at
                """,
                (day, updated_at),
            )
            total = connection.execute(
                "SELECT total FROM stats_total WHERE id = 1"
            ).fetchone()[0]
            today = connection.execute(
                "SELECT total FROM stats_daily WHERE day = ?", (day,)
            ).fetchone()[0]
        return {"today": int(today), "total": int(total)}

    @staticmethod
    def valid_slug(slug: str) -> bool:
        return re.fullmatch(r"[A-Za-z0-9_-]{1,191}", slug) is not None

    def get_post(self, slug: str) -> dict[str, int]:
        if not self.valid_slug(slug):
            raise ValueError("invalid post slug")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT total FROM stats_post_views WHERE slug = ?", (slug,)
            ).fetchone()
        return {"total": int(row[0]) if row else 0}

    def increment_post(
        self, slug: str, now: datetime | None = None
    ) -> dict[str, int]:
        if not self.valid_slug(slug):
            raise ValueError("invalid post slug")
        current = now or datetime.now(KST)
        updated_at = current.astimezone().isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT INTO stats_post_views (slug, total, updated_at)
                VALUES (?, 1, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    total = total + 1,
                    updated_at = excluded.updated_at
                """,
                (slug, updated_at),
            )
            connection.execute(
                "INSERT INTO stats_post_daily VALUES (?, ?, 1) "
                "ON CONFLICT(day, slug) DO UPDATE SET total = total + 1",
                (self._day(current), slug),
            )
            total = connection.execute(
                "SELECT total FROM stats_post_views WHERE slug = ?", (slug,)
            ).fetchone()[0]
        return {"total": int(total)}

    @staticmethod
    def valid_visitor_id(visitor_id: object) -> bool:
        return (
            isinstance(visitor_id, str)
            and re.fullmatch(r"[A-Za-z0-9_-]{16,128}", visitor_id) is not None
        )

    def get_post_likes(self, slug: str) -> dict[str, int]:
        if not self.valid_slug(slug):
            raise ValueError("invalid post slug")
        with self._connect() as connection:
            total = connection.execute(
                "SELECT COUNT(*) FROM post_likes WHERE post_slug = ?", (slug,)
            ).fetchone()[0]
        return {"total": int(total)}

    def set_post_like(
        self, slug: str, visitor_id: object, liked: object
    ) -> dict[str, int | bool]:
        if not self.valid_slug(slug):
            raise ValueError("invalid post slug")
        if not self.valid_visitor_id(visitor_id) or not isinstance(liked, bool):
            raise ValueError("invalid like")
        visitor_hash = hashlib.sha256(visitor_id.encode()).hexdigest()
        created_at = datetime.now().astimezone().isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if liked:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO post_likes
                        (post_slug, visitor_hash, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (slug, visitor_hash, created_at),
                )
            else:
                connection.execute(
                    "DELETE FROM post_likes WHERE post_slug = ? AND visitor_hash = ?",
                    (slug, visitor_hash),
                )
            total = connection.execute(
                "SELECT COUNT(*) FROM post_likes WHERE post_slug = ?", (slug,)
            ).fetchone()[0]
        return {"total": int(total), "liked": liked}

    def increment_post_share(self, slug: str) -> dict[str, int]:
        if not self.valid_slug(slug):
            raise ValueError("invalid post slug")
        updated_at = datetime.now().astimezone().isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT INTO post_shares (post_slug, total, updated_at)
                VALUES (?, 1, ?)
                ON CONFLICT(post_slug) DO UPDATE SET
                    total = total + 1,
                    updated_at = excluded.updated_at
                """,
                (slug, updated_at),
            )
            total = connection.execute(
                "SELECT total FROM post_shares WHERE post_slug = ?", (slug,)
            ).fetchone()[0]
        return {"total": int(total)}

    def post_engagement(self, slugs: object) -> dict[str, dict[str, int]]:
        if not isinstance(slugs, list) or not 1 <= len(slugs) <= 100:
            raise ValueError("invalid slugs")
        if any(not isinstance(slug, str) or not self.valid_slug(slug) for slug in slugs):
            raise ValueError("invalid slugs")
        unique = list(dict.fromkeys(slugs))
        placeholders = ",".join("?" for _ in unique)
        with self._connect() as connection:
            views = dict(connection.execute(
                f"SELECT slug, total FROM stats_post_views WHERE slug IN ({placeholders})",
                unique,
            ))
            likes = dict(connection.execute(
                f"SELECT post_slug, COUNT(*) FROM post_likes WHERE post_slug IN ({placeholders}) GROUP BY post_slug",
                unique,
            ))
            shares = dict(connection.execute(
                f"SELECT post_slug, total FROM post_shares WHERE post_slug IN ({placeholders})",
                unique,
            ))
            comments = dict(connection.execute(
                f"""
                SELECT c.post_slug, COUNT(*)
                FROM anonymous_comments c
                LEFT JOIN comment_moderation m ON m.comment_id = c.id
                WHERE c.post_slug IN ({placeholders})
                  AND c.status = 'visible'
                  AND COALESCE(m.hidden, 0) = 0
                GROUP BY c.post_slug
                """,
                unique,
            ))
        return {
            slug: {
                "views": int(views.get(slug, 0)),
                "comments": int(comments.get(slug, 0)),
                "likes": int(likes.get(slug, 0)),
                "shares": int(shares.get(slug, 0)),
            }
            for slug in unique
        }

    @staticmethod
    def normalize_comment(display_name: object, body: object) -> tuple[str, str]:
        if not isinstance(display_name, str) or not isinstance(body, str):
            raise ValueError("invalid comment")
        name = unicodedata.normalize("NFC", display_name).strip() or "익명"
        text = unicodedata.normalize("NFC", body).strip()
        if len(name) > 30 or any(ord(char) < 32 for char in name):
            raise ValueError("invalid display name")
        if not 2 <= len(text) <= 2000:
            raise ValueError("invalid comment body")
        if any(ord(char) < 32 and char not in "\n\t" for char in text):
            raise ValueError("invalid comment body")
        if len(re.findall(r"https?://", text, flags=re.IGNORECASE)) > 2:
            raise ValueError("too many links")
        return name, text

    def list_comments(self, slug: str) -> list[dict[str, str]]:
        if not self.valid_slug(slug):
            raise ValueError("invalid post slug")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, display_name, body, created_at
                FROM anonymous_comments
                WHERE post_slug = ? AND status = 'visible'
                AND NOT EXISTS (SELECT 1 FROM comment_moderation m WHERE m.comment_id = anonymous_comments.id AND m.hidden = 1)
                ORDER BY created_at ASC, id ASC
                """,
                (slug,),
            ).fetchall()
        return [
            {"id": row[0], "displayName": row[1], "body": row[2], "createdAt": row[3]}
            for row in rows
        ]

    def create_comment(
        self, slug: str, display_name: object, body: object
    ) -> tuple[dict[str, str], str]:
        if not self.valid_slug(slug):
            raise ValueError("invalid post slug")
        name, text = self.normalize_comment(display_name, body)
        comment_id = uuid.uuid4().hex
        delete_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(delete_token.encode()).hexdigest()
        created_at = datetime.now().astimezone().isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO anonymous_comments
                    (id, post_slug, display_name, body, status, delete_token_hash, created_at)
                VALUES (?, ?, ?, ?, 'visible', ?, ?)
                """,
                (comment_id, slug, name, text, token_hash, created_at),
            )
        return ({"id": comment_id, "displayName": name, "body": text, "createdAt": created_at}, delete_token)

    def delete_comment(self, slug: str, comment_id: str, delete_token: object) -> bool:
        if not self.valid_slug(slug) or not re.fullmatch(r"[0-9a-f]{32}", comment_id):
            raise ValueError("invalid comment")
        if not isinstance(delete_token, str) or len(delete_token) > 128:
            return False
        with self._connect() as connection:
            row = connection.execute(
                "SELECT delete_token_hash FROM anonymous_comments WHERE id = ? AND post_slug = ? AND status = 'visible'",
                (comment_id, slug),
            ).fetchone()
            supplied = hashlib.sha256(delete_token.encode()).hexdigest()
            if row is None or not hmac.compare_digest(row[0], supplied):
                return False
            connection.execute(
                "UPDATE anonymous_comments SET status = 'deleted', display_name = '', body = '', deleted_at = ? WHERE id = ?",
                (datetime.now().astimezone().isoformat(), comment_id),
            )
        return True

    def admin_list_comments(self, limit: int = 500, offset: int = 0) -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, post_slug, display_name, body, status, created_at,
                       COALESCE(deleted_at, ''),
                       COALESCE((SELECT hidden FROM comment_moderation WHERE comment_id = anonymous_comments.id), 0)
                FROM anonymous_comments
                ORDER BY created_at DESC, id DESC
                LIMIT ? OFFSET ?
                """, (limit, offset)
            ).fetchall()
        return [
            {
                "id": row[0],
                "postSlug": row[1],
                "displayName": row[2],
                "body": row[3],
                "status": "hidden" if row[4] == "visible" and row[7] else row[4],
                "createdAt": row[5],
                "deletedAt": row[6],
            }
            for row in rows
        ]

    def moderate_comment(self, comment_id: str, hidden: bool) -> bool:
        if not re.fullmatch(r"[0-9a-f]{32}", comment_id):
            raise ValueError("invalid comment")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT status FROM anonymous_comments WHERE id = ?", (comment_id,)).fetchone()
            if not row or row[0] != "visible":
                return False
            connection.execute(
                "INSERT INTO comment_moderation VALUES (?, ?) ON CONFLICT(comment_id) DO UPDATE SET hidden = excluded.hidden",
                (comment_id, int(hidden)),
            )
        return True

    def dashboard(self, start: str, end: str, slug: str | None = None) -> dict:
        if slug is not None and not self.valid_slug(slug):
            raise ValueError("invalid slug")
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if first > last or (last - first).days > 365 or last > datetime.now(KST).date():
            raise ValueError("invalid date range")
        length = (last - first).days + 1
        previous_start = (first - timedelta(days=length)).isoformat()
        with self._connect() as connection:
            visits = dict(connection.execute("SELECT day, total FROM stats_daily WHERE day BETWEEN ? AND ?", (previous_start, end)))
            views = dict(connection.execute("SELECT day, SUM(total) FROM stats_post_daily WHERE day BETWEEN ? AND ? GROUP BY day", (previous_start, end)))
            if slug is not None:
                views = dict(connection.execute("SELECT day, total FROM stats_post_daily WHERE day BETWEEN ? AND ? AND slug = ?", (previous_start, end, slug)))
            since = connection.execute("SELECT value FROM dashboard_meta WHERE key = 'post_daily_since'").fetchone()[0]
            visits_since = connection.execute("SELECT MIN(day) FROM stats_daily").fetchone()[0]
            posts = connection.execute(
                "SELECT p.slug, p.total, "
                "COALESCE(SUM(CASE WHEN d.day BETWEEN ? AND ? THEN d.total ELSE 0 END), 0), "
                "COALESCE(SUM(CASE WHEN d.day >= ? AND d.day < ? THEN d.total ELSE 0 END), 0) "
                "FROM stats_post_views p LEFT JOIN stats_post_daily d ON d.slug = p.slug AND d.day >= ? "
                "GROUP BY p.slug ORDER BY 3 DESC, p.slug", (start, end, previous_start, start, previous_start)
            ).fetchall()
            comments = dict(connection.execute(
                "SELECT CASE WHEN status = 'deleted' THEN 'deleted' WHEN COALESCE(m.hidden, 0) = 1 THEN 'hidden' ELSE 'visible' END, COUNT(*) "
                "FROM anonymous_comments c LEFT JOIN comment_moderation m ON m.comment_id = c.id GROUP BY 1"
            ))
        def point(day):
            key = day.isoformat()
            return {"day": key, "visits": visits.get(key, 0) if visits_since and key >= visits_since else None,
                    "views": views.get(key, 0) if key >= since[:10] else None}
        current = [point(first + timedelta(days=i)) for i in range(length)]
        previous = [point(first - timedelta(days=length) + timedelta(days=i)) for i in range(length)]
        return {"start": start, "end": end, "daily": current, "previous": previous,
                "posts": [{"slug": r[0], "lifetime": r[1], "views": r[2] if end >= since[:10] else None,
                           "previous": r[3] if previous_start > since[:10] else None} for r in posts],
                "comments": {"visible": comments.get("visible", 0), "hidden": comments.get("hidden", 0), "deleted": comments.get("deleted", 0)},
                "coverage": {"visitsSince": visits_since, "postDailySince": since},
                "updatedAt": datetime.now(KST).isoformat(), "timezone": "Asia/Seoul"}

    def featured_week(self, candidates: object, now: datetime | None = None) -> dict:
        """Read-only ranking; metadata is public Ghost template input, never persisted."""
        current = (now or datetime.now(KST)).astimezone(KST)
        hour = current.replace(minute=0, second=0, microsecond=0)
        if not isinstance(candidates, list) or len(candidates) > 1000:
            raise ValueError("invalid candidates")
        updated = {}
        for candidate in candidates:
            if not isinstance(candidate, dict):
                raise ValueError("invalid candidate")
            slug, stamp = candidate.get("slug"), candidate.get("updatedAt")
            if not isinstance(slug, str) or not self.valid_slug(slug) or slug in updated:
                raise ValueError("invalid candidate slug")
            try:
                if not isinstance(stamp, str) or len(stamp) > 40:
                    raise ValueError("invalid modification date")
                modification = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if modification.tzinfo is None or modification > current:
                    raise ValueError("invalid modification date")
            except (ValueError, TypeError, OverflowError) as error:
                raise ValueError("invalid modification date") from error
            updated[slug] = modification
        end = current.date()
        start = end - timedelta(days=6)
        # Snapshot reactions on the first request of each KST hour. The cache is
        # global, independent of untrusted candidate input, and bounded to one hour.
        with self._featured_lock:
            if self._featured_snapshot is None or self._featured_snapshot[0] != hour:
                with self._connect() as connection:
                    views = dict(connection.execute(
                        "SELECT slug, SUM(total) FROM stats_post_daily "
                        "WHERE day BETWEEN ? AND ? GROUP BY slug",
                        (start.isoformat(), end.isoformat())))
                    comments = dict(connection.execute(
                        "SELECT c.post_slug, COUNT(*) FROM anonymous_comments c "
                        "LEFT JOIN comment_moderation m ON m.comment_id = c.id "
                        "WHERE c.status = 'visible' AND COALESCE(m.hidden, 0) = 0 "
                        "AND julianday(c.created_at) >= julianday(?) "
                        "AND julianday(c.created_at) <= julianday(?) GROUP BY c.post_slug",
                        (datetime.combine(start, datetime.min.time(), KST).isoformat(),
                         current.isoformat())))
                    since = connection.execute(
                        "SELECT value FROM dashboard_meta WHERE key = 'post_daily_since'"
                    ).fetchone()[0]
                self._featured_snapshot = (hour, views, comments, since, current.isoformat())
            _, views, comments, since, computed_at = self._featured_snapshot
        posts = []
        for slug, modification in updated.items():
            age = max(0, (hour - modification).total_seconds() / 86400)
            view_count = max(0, views.get(slug, 0))
            comment_count = comments.get(slug, 0)
            reaction = 10 * math.log1p(view_count + 8 * comment_count)
            freshness = 20 * 2 ** (-age / 3)
            posts.append({"slug": slug, "views": view_count, "comments": comment_count,
                          "reactionScore": reaction, "freshnessScore": freshness,
                          "score": reaction + freshness})
        posts.sort(key=lambda post: (-post["score"], -updated[post["slug"]].timestamp(), post["slug"]))
        return {"posts": posts[:3], "start": start.isoformat(), "end": end.isoformat(),
                "timezone": "Asia/Seoul", "postDailySince": since,
                "computedAt": computed_at, "algorithm": "engagement-updated-v2"}

    def admin_delete_comment(self, comment_id: str) -> bool:
        if not re.fullmatch(r"[0-9a-f]{32}", comment_id):
            raise ValueError("invalid comment")
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE anonymous_comments
                SET status = 'deleted', display_name = '', body = '', deleted_at = ?
                WHERE id = ? AND status = 'visible'
                """,
                (datetime.now().astimezone().isoformat(), comment_id),
            )
        return cursor.rowcount == 1


class CommentGuard:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._challenges: dict[str, float] = {}
        self._submissions: dict[str, list[float]] = {}

    def issue(self, client_key: str) -> str:
        token = secrets.token_urlsafe(24)
        now = time.monotonic()
        with self._lock:
            self._challenges[token] = now
            self._challenges = {key: issued_at for key, issued_at in self._challenges.items() if now - issued_at < 3600}
        return token

    def consume(self, token: object, client_key: str) -> bool:
        if not isinstance(token, str):
            return False
        now = time.monotonic()
        with self._lock:
            issued_at = self._challenges.pop(token, None)
            if issued_at is None or not 1 <= now - issued_at <= 3600:
                return False
            recent = [stamp for stamp in self._submissions.get(client_key, []) if now - stamp < 600]
            if len(recent) >= 8:
                self._submissions[client_key] = recent
                return False
            recent.append(now)
            self._submissions[client_key] = recent
        return True


class GoogleReports:
    """Read-only reports; credentials and tokens never leave the server."""

    def __init__(self, config_path="/etc/dlog/google-reports.json"):
        self.config_path = Path(config_path)
        self._token = ""
        self._expires = 0
        self._token_lock = threading.Lock()
        self._locks = {name: threading.Lock() for name in ("ga4", "searchConsole")}
        self._cache = {name: {} for name in self._locks}

    @staticmethod
    def _json_request(url, body, headers):
        request = Request(url, data=body, headers=headers)
        with urlopen(request, timeout=8) as response:
            return json.load(response)

    def _access_token(self, config):
        with self._token_lock:
            if self._token and time.monotonic() < self._expires:
                return self._token
            key = json.loads(Path(config.get("credentials", "/etc/dlog/google-service-account.json")).read_text())
            def encode(value):
                return base64.urlsafe_b64encode(value).rstrip(b"=")
            now = int(time.time())
            claims = {"iss": key["client_email"], "aud": "https://oauth2.googleapis.com/token",
                      "scope": "https://www.googleapis.com/auth/analytics.readonly https://www.googleapis.com/auth/webmasters.readonly",
                      "iat": now, "exp": now + 3600}
            unsigned = encode(b'{"alg":"RS256","typ":"JWT"}') + b"." + encode(json.dumps(claims).encode())
            with tempfile.NamedTemporaryFile() as private:
                private.write(key["private_key"].encode())
                private.flush()
                signed = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-sign", private.name],
                                        input=unsigned, capture_output=True, check=True, timeout=5).stdout
            token = self._json_request("https://oauth2.googleapis.com/token", urlencode({
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": (unsigned + b"." + encode(signed)).decode(),
            }).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
            self._token = token["access_token"]
            self._expires = time.monotonic() + max(0, int(token["expires_in"]) - 120)
            return self._token

    def _post(self, url, body, config):
        return self._json_request(url, json.dumps(body).encode(), {
            "Authorization": "Bearer " + self._access_token(config), "Content-Type": "application/json"})

    def report(self, provider, start, end):
        if provider not in self._locks:
            raise ValueError("invalid provider")
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if first > last or (last - first).days > 365 or last > datetime.now(KST).date():
            raise ValueError("invalid date range")
        # Canonical dates prevent alternate representations from filling the cache.
        start, end = first.isoformat(), last.isoformat()
        with self._locks[provider]:
            cache = self._cache[provider]
            cached = cache.get((start, end))
            if cached and cached[0] > time.monotonic():
                return cached[1]
            try:
                config = json.loads(self.config_path.read_text())
                data = self._ga4(start, end, config) if provider == "ga4" else self._search(start, end, config)
                result = {"status": "connected", "start": start, "end": end,
                          "updatedAt": datetime.now(KST).isoformat(), **data}
                ttl = 300
            except HTTPError as error:
                messages = {401: "Google 인증이 만료되었습니다. 서버 인증 설정을 확인해 주세요.",
                            403: self._forbidden_message(provider, error),
                            429: "Google 조회 한도에 도달했습니다. 잠시 후 다시 시도해 주세요."}
                result = {"status": "error", "message": messages.get(error.code, "Google 통계를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.")}
                ttl = 30
                if error.code == 401:
                    with self._token_lock:
                        self._expires = 0
            except FileNotFoundError:
                result = {"status": "error", "message": "서버의 Google 인증 설정이 필요합니다."}
                ttl = 30
            except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
                result = {"status": "error", "message": "Google 연결을 확인할 수 없습니다. 잠시 후 다시 시도해 주세요."}
                ttl = 30
            if len(cache) >= 32:
                cache.pop(next(iter(cache)))
            cache[(start, end)] = (time.monotonic() + ttl, result)
            return result

    @staticmethod
    def _forbidden_message(provider, error):
        """Map Google's 403 reason to the setting the owner must change, without echoing Google's text."""
        try:
            body = json.loads(error.read() or b"{}").get("error", {})
        except (OSError, ValueError, AttributeError):
            body = {}
        if not isinstance(body, dict):
            body = {}
        reasons = {item.get("reason") for key in ("errors", "details")
                   for item in body.get(key) or [] if isinstance(item, dict)}
        product = "Search Console" if provider == "searchConsole" else "GA4"
        print(f"google-reports: {provider} HTTP 403 reasons={sorted(r for r in reasons if isinstance(r, str))}",
              file=sys.stderr, flush=True)
        if reasons & {"SERVICE_DISABLED", "accessNotConfigured"}:
            return f"Google Cloud에서 {product} API가 사용 중지되어 있습니다. API를 사용 설정해 주세요."
        if "sufficient permission" in str(body.get("message", "")) or reasons & {"forbidden", "insufficientPermissions"}:
            return f"서비스 계정이 이 {product} 속성을 볼 수 없습니다. 속성 사용자에 서비스 계정을 추가해 주세요."
        return "Google API 사용 설정과 속성 읽기 권한을 확인해 주세요."

    def _ga4(self, start, end, config):
        property_id = str(config["ga4PropertyId"])
        if not re.fullmatch(r"\d+", property_id):
            raise ValueError("invalid property")
        url = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
        def query(dimensions, metrics, limit, order=None):
            body = {"dateRanges": [{"startDate": start, "endDate": end}],
                    "dimensions": [{"name": name} for name in dimensions],
                    "metrics": [{"name": name} for name in metrics], "limit": str(limit)}
            if order:
                body["orderBys"] = [{"metric": {"metricName": order}, "desc": True}]
            return self._post(url, body, config)
        metrics = ["totalUsers", "sessions", "screenPageViews", "userEngagementDuration"]
        summary = query([], metrics, 1)
        daily = query(["date"], metrics, 366)
        sources = query(["sessionSourceMedium"], ["sessions", "userEngagementDuration"], 10000, "sessions")
        def values(row):
            return [float(value["value"]) for value in row["metricValues"]]
        totals = values(summary["rows"][0]) if summary.get("rows") else [0, 0, 0, 0]
        days = []
        for row in daily.get("rows", []):
            day = datetime.strptime(row["dimensionValues"][0]["value"], "%Y%m%d").date().isoformat()
            users, sessions, views, engagement = values(row)
            days.append({"day": day, "users": users, "sessions": sessions, "views": views})
        source_rows = []
        social = {}
        for row in sources.get("rows", []):
            source = row["dimensionValues"][0]["value"]
            sessions, engagement = values(row)
            source_rows.append({"source": source, "sessions": sessions,
                                "averageEngagementSeconds": engagement / sessions if sessions else None})
            host = source.split(" / ")[0].strip().lower()
            channel = None
            for label, aliases, domains in [
                ("Instagram", {"ig", "instagram"}, {"instagram.com"}),
                ("Threads", {"threads"}, {"threads.com", "threads.net"}),
                ("Facebook", {"fb", "facebook"}, {"facebook.com", "fb.com"}),
            ]:
                if host in aliases or any(host == d or host.endswith("." + d) for d in domains):
                    channel = label
                    break
            if channel:
                item = social.setdefault(channel, {"source": channel, "sessions": 0, "engagement": 0})
                item["sessions"] += sessions
                item["engagement"] += engagement
        social_rows = [{"source": item["source"], "sessions": item["sessions"],
                        "averageEngagementSeconds": item["engagement"] / item["sessions"] if item["sessions"] else None}
                       for item in social.values()]
        metadata = summary.get("metadata", {})
        return {"propertyId": property_id, "timezone": metadata.get("timeZone", "속성 시간대"),
                "summary": {**dict(zip(["users", "sessions", "views"], totals[:3])), "averageEngagementSeconds": totals[3] / totals[1] if totals[1] else None}, "daily": sorted(days, key=lambda x: x["day"]),
                "sources": source_rows[:20],
                "social": sorted(social_rows, key=lambda x: x["sessions"], reverse=True),
                "sourcesTruncated": sources.get("rowCount", len(source_rows)) > len(source_rows),
                "thresholded": any(r.get("metadata", {}).get("subjectToThresholding", False) for r in [summary, daily, sources])}

    def _search(self, start, end, config):
        site = config["searchConsoleSite"]
        url = "https://www.googleapis.com/webmasters/v3/sites/" + quote(site, safe="") + "/searchAnalytics/query"
        def query(dimensions, limit):
            return self._post(url, {"startDate": start, "endDate": end, "type": "web",
                                   "dataState": "final", "dimensions": dimensions, "rowLimit": limit}, config)
        # Totals are queried independently: anonymized queries are absent from the query table.
        summary = query([], 1)
        daily = query(["date"], 366)
        queries = query(["query"], 50)
        query_pages = query(["query", "page"], 1000)
        def values(row):
            return {key: row[key] for key in ("clicks", "impressions", "ctr", "position")}
        return {"site": site, "timezone": "America/Los_Angeles",
                "summary": values(summary["rows"][0]) if summary.get("rows") else None,
                "daily": sorted([{"day": row["keys"][0], **values(row)} for row in daily.get("rows", [])], key=lambda x: x["day"]),
                "queries": [{"query": row["keys"][0], **values(row)} for row in queries.get("rows", [])],
                "queryPages": [{"query": row["keys"][0], "page": row["keys"][1], **values(row)}
                               for row in query_pages.get("rows", []) if len(row.get("keys", [])) >= 2]}


class VisitServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], store: VisitStore) -> None:
        super().__init__(address, VisitHandler)
        self.store = store
        self.comment_guard = CommentGuard()
        self.google_reports = GoogleReports()


class VisitHandler(BaseHTTPRequestHandler):
    server: VisitServer
    server_version = "VisitorCounter/1"
    sys_version = ""

    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _path(self) -> str:
        return urlsplit(self.path).path

    def _post_action_slug(self, suffix: str) -> str | None:
        prefix = "/api/visit/post/"
        path = self._path()
        if not path.startswith(prefix) or not path.endswith(suffix):
            return None
        try:
            slug = unquote(path[len(prefix) : -len(suffix)], errors="strict")
        except UnicodeDecodeError:
            return None
        return slug if self.server.store.valid_slug(slug) else None

    def _post_like_slug(self) -> str | None:
        return self._post_action_slug("/like")

    def _post_share_slug(self) -> str | None:
        return self._post_action_slug("/share")

    def _post_slug(self) -> str | None:
        prefix = "/api/visit/post/"
        path = self._path()
        if not path.startswith(prefix):
            return None
        try:
            slug = unquote(path[len(prefix) :], errors="strict")
        except UnicodeDecodeError:
            return None
        return slug if self.server.store.valid_slug(slug) else None

    def _comment_route(self) -> tuple[str, str | None] | None:
        parts = self._path().removeprefix("/api/comments/").split("/")
        if not self._path().startswith("/api/comments/") or len(parts) not in (1, 2):
            return None
        try:
            slug = unquote(parts[0], errors="strict")
        except UnicodeDecodeError:
            return None
        if not self.server.store.valid_slug(slug):
            return None
        comment_id = parts[1] if len(parts) == 2 else None
        return slug, comment_id

    def _comment_admin_id(self) -> str | None:
        prefix = "/ghost/api/comments-admin/"
        path = self._path()
        if not path.startswith(prefix):
            return None
        comment_id = path[len(prefix) :]
        return comment_id if re.fullmatch(r"[0-9a-f]{32}", comment_id) else None

    def _is_ghost_admin(self) -> bool:
        cookie = self.headers.get("Cookie")
        if not cookie or len(cookie) > 8192:
            return False
        connection = HTTPConnection("127.0.0.1", 2368, timeout=3)
        try:
            connection.request(
                "GET",
                "/ghost/api/admin/users/me/?include=roles",
                headers={
                    "Cookie": cookie,
                    "Host": "dohyeon.kr",
                    "X-Forwarded-Proto": "https",
                    "User-Agent": self.headers.get("User-Agent", "comment-admin"),
                },
            )
            response = connection.getresponse()
            payload = json.loads(response.read()) if response.status == 200 else {}
            users = payload.get("users", [])
            return any(role.get("name") in ("Owner", "Administrator") for user in users for role in user.get("roles", []))
        except (OSError, ValueError, TypeError):
            return False
        finally:
            connection.close()

    def _client_key(self) -> str:
        value = f"{self.headers.get('X-Real-IP', self.client_address[0])}|{self.headers.get('User-Agent', '')}"
        return hashlib.sha256(value.encode()).hexdigest()

    def _read_json(self, limit: int = 4096) -> dict[str, object] | None:
        if self.headers.get_content_type() != "application/json":
            return None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if not 0 < length <= limit:
            return None
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        return payload if isinstance(payload, dict) else None

    def _valid_origin(self) -> bool:
        return self.headers.get("Origin") == "https://dohyeon.kr"

    def do_GET(self) -> None:  # noqa: N802
        if self._path() == "/healthz":
            self._send_json(200, {"status": "ok"})
            return
        if self._path() == "/api/visit":
            self._send_json(200, self.server.store.get())
            return
        if self._path() == "/api/visit/engagement":
            query = parse_qs(urlsplit(self.path).query)
            slugs = [slug for slug in query.get("slugs", [""])[0].split(",") if slug]
            try:
                posts = self.server.store.post_engagement(slugs)
            except ValueError:
                self._send_json(400, {"error": "invalid_slugs"})
                return
            self._send_json(200, {"posts": posts})
            return
        if self._path() == "/ghost/api/dashboard/google":
            if not self._is_ghost_admin():
                self._send_json(401, {"error": "ghost_admin_required"})
                return
            query = parse_qs(urlsplit(self.path).query)
            try:
                result = self.server.google_reports.report(query.get("provider", [""])[0],
                                                          query.get("start", [""])[0], query.get("end", [""])[0])
            except ValueError:
                self._send_json(400, {"error": "invalid_report_query"})
                return
            self._send_json(200, result)
            return
        if self._path() in ("/ghost/api/dashboard", "/ghost/api/dashboard/post"):
            if not self._is_ghost_admin():
                self._send_json(401, {"error": "ghost_admin_required"})
                return
            query = parse_qs(urlsplit(self.path).query)
            try:
                result = self.server.store.dashboard(query.get("start", [""])[0], query.get("end", [""])[0], query.get("slug", [""])[0] if self._path().endswith("/post") else None)
            except ValueError:
                self._send_json(400, {"error": "invalid_date_range"})
                return
            self._send_json(200, result)
            return
        if self._path() == "/ghost/api/comments-admin":
            if not self._is_ghost_admin():
                self._send_json(401, {"error": "ghost_admin_required"})
                return
            query = parse_qs(urlsplit(self.path).query)
            try:
                offset = int(query.get("offset", ["0"])[0])
                if offset < 0:
                    raise ValueError()
            except ValueError:
                self._send_json(400, {"error": "invalid_offset"})
                return
            comments = self.server.store.admin_list_comments(offset=offset)
            self._send_json(200, {"comments": comments, "count": len(comments)})
            return
        like_slug = self._post_like_slug()
        if like_slug is not None:
            self._send_json(200, self.server.store.get_post_likes(like_slug))
            return
        post_slug = self._post_slug()
        if post_slug is not None:
            self._send_json(200, self.server.store.get_post(post_slug))
            return
        comment_route = self._comment_route()
        if comment_route is not None and comment_route[1] is None:
            slug = comment_route[0]
            self._send_json(200, {"comments": self.server.store.list_comments(slug), "challenge": self.server.comment_guard.issue(self._client_key())})
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        if self._path() == "/api/visit/featured":
            if not self._valid_origin():
                self._send_json(403, {"error": "invalid_origin"})
                return
            payload = self._read_json(limit=131072)
            try:
                result = self.server.store.featured_week(payload.get("candidates") if payload else None)
            except ValueError:
                self._send_json(400, {"error": "invalid_candidates"})
                return
            self._send_json(200, result)
            return
        like_slug = self._post_like_slug()
        if like_slug is not None:
            if not self._valid_origin():
                self._send_json(403, {"error": "invalid_origin"})
                return
            payload = self._read_json()
            try:
                result = self.server.store.set_post_like(
                    like_slug,
                    payload.get("visitorId") if payload else None,
                    payload.get("liked") if payload else None,
                )
            except ValueError:
                self._send_json(400, {"error": "invalid_like"})
                return
            self._send_json(200, result)
            return
        share_slug = self._post_share_slug()
        if share_slug is not None:
            if not self._valid_origin():
                self._send_json(403, {"error": "invalid_origin"})
                return
            if self._read_json(128) is None:
                self._send_json(400, {"error": "invalid_request"})
                return
            self._send_json(200, self.server.store.increment_post_share(share_slug))
            return
        admin_comment_id = self._comment_admin_id()
        if admin_comment_id is not None:
            if not self._valid_origin() or not self._is_ghost_admin():
                self._send_json(401, {"error": "ghost_admin_required"})
                return
            payload = self._read_json()
            if not payload or payload.get("action") not in ("hide", "restore"):
                self._send_json(400, {"error": "invalid_action"})
                return
            if not self.server.store.moderate_comment(admin_comment_id, payload["action"] == "hide"):
                self._send_json(404, {"error": "comment_not_found"})
                return
            self._send_json(200, {"status": "ok"})
            return
        comment_route = self._comment_route()
        if comment_route is not None and comment_route[1] is None:
            if not self._valid_origin():
                self._send_json(403, {"error": "invalid_origin"})
                return
            payload = self._read_json()
            if payload is None or payload.get("website"):
                self._send_json(400, {"error": "invalid_request"})
                return
            if not self.server.comment_guard.consume(payload.get("challenge"), self._client_key()):
                self._send_json(429, {"error": "retry_required"})
                return
            try:
                comment, delete_token = self.server.store.create_comment(comment_route[0], payload.get("displayName", ""), payload.get("body"))
            except ValueError:
                self._send_json(400, {"error": "invalid_comment"})
                return
            self._send_json(201, {"comment": comment, "deleteToken": delete_token})
            return
        post_slug = self._post_slug()
        if self._path() != "/api/visit" and post_slug is None:
            self._send_json(404, {"error": "not_found"})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "invalid_content_length"})
            return
        if content_length > 1024:
            self._send_json(413, {"error": "payload_too_large"})
            return
        if content_length:
            self.rfile.read(content_length)
        bot = bot_reason(self.headers.get("User-Agent"))
        if bot is not None:
            self.server.store.count_bot(bot)
            self._send_json(200, self.server.store.get_post(post_slug) if post_slug is not None else self.server.store.get())
            return
        if post_slug is not None:
            self._send_json(200, self.server.store.increment_post(post_slug))
        else:
            self._send_json(200, self.server.store.increment())

    def do_DELETE(self) -> None:  # noqa: N802
        admin_comment_id = self._comment_admin_id()
        if admin_comment_id is not None:
            if not self._valid_origin() or not self._is_ghost_admin():
                self._send_json(401, {"error": "ghost_admin_required"})
                return
            if not self.server.store.admin_delete_comment(admin_comment_id):
                self._send_json(404, {"error": "comment_not_found"})
                return
            self._send_json(200, {"status": "deleted"})
            return
        comment_route = self._comment_route()
        if comment_route is None or comment_route[1] is None:
            self._send_json(404, {"error": "not_found"})
            return
        if not self._valid_origin():
            self._send_json(403, {"error": "invalid_origin"})
            return
        payload = self._read_json(512)
        if payload is None or not self.server.store.delete_comment(comment_route[0], comment_route[1], payload.get("deleteToken")):
            self._send_json(403, {"error": "invalid_delete_token"})
            return
        self._send_json(200, {"status": "deleted"})

    def log_message(self, message: str, *args: object) -> None:
        print(f"visitor-counter: {self.address_string()} {message % args}", flush=True)


def main() -> None:
    host = os.environ.get("VISIT_COUNTER_HOST", "127.0.0.1")
    if host != "127.0.0.1":
        raise SystemExit("VISIT_COUNTER_HOST must be 127.0.0.1")

    port = int(os.environ.get("VISIT_COUNTER_PORT", "2370"))
    database_path = Path(
        os.environ.get("VISIT_COUNTER_DB", "/var/lib/dohyeon-kr/visits.sqlite")
    )
    server = VisitServer((host, port), VisitStore(database_path))
    def stop(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()


