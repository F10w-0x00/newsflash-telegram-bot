#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
NewsFlash Telegram Bot
-----------------------
- 33 套二次元伴侣人设无重复袋式轮换（纯净台词，绝无设定标签与自我标称）
- 全局 100% 纯文本极简排版，严格零 Emoji，唯一称谓「主人」
- 主人个人博客专享 ID = 1（列表置顶、专栏置顶、全周期写作活跃度陪伴）
- 每日 06:00 极简早报：日程倒数（支持 24 小时制时间段与提前 24h 提醒）+ 节假 + Codeforces / AtCoder / LeetCode 战绩与上海时间赛程 + 英文今日格言 + 赛前 30 分钟提醒
- 日常记录与每日 08:00 定时邮件：随时 /note 记录日常（支持 Markdown），次日 08:00 自动汇总近 24 小时记录与今日日程/节假发至邮箱（兼容 SMTP 与 Resend 双通道）
- 日程倒数看板：支持 YYYY-MM-DD 与可选 24 小时制时间/时间段（如 12-23 15:05-16:40），到期自动清理，与节假分区清晰展示
- 智能时序晋级周期特刊：日报 / 周报 / 月报 / 年报，每晚 22:00 仅推最高层级 1 张精编卡片
- 自托管 M3E 单页 WebApp 长报引擎 + Telegra.ph 多卷自动降级：零分卷、零重复、等宽精确时间戳、卡片内直达阅读
- 并发 RSS/Atom 静默轮询（支持 ETag / Last-Modified 条件请求、源健康度监控、自动清理过期缓存）
- 原地切换式交互控制中心与全功能原生菜单：订阅增删、OPML 拖拽导入导出、日程增删、关键词动态 + 追溯屏蔽、ACM 账号管理一步直达
- 原生零依赖 .env 环境变量加载，代码库与生产环境完全同源、零硬编码凭据
"""

import asyncio
import base64
import datetime as dt_module
import gc
import html
import io
import ipaddress
import json
import logging
import math
import os
import random
import re
import secrets
import smtplib
import sqlite3
import ssl
import sys
import time
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from logging.handlers import RotatingFileHandler
from types import SimpleNamespace
from urllib.parse import quote, unquote, urlparse
from zoneinfo import ZoneInfo

try:
    from dateutil.rrule import rrulestr as _dateutil_rrulestr
except ImportError:
    _dateutil_rrulestr = None

import feedparser
import httpx
from telegram import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    MenuButtonCommands,
    ReplyKeyboardRemove,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, NetworkError, RetryAfter, TimedOut
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ==================== 环境变量加载与配置区 ====================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(env_path: str) -> None:
    """零外部依赖的轻量 .env 加载器（已存在的系统环境变量优先生效）"""
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if not key:
                    continue
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                    value = value[1:-1]
                os.environ.setdefault(key, value)
    except Exception as exc:
        sys.stderr.write(f"[Config Warning] Failed to load {env_path}: {exc}\n")


load_dotenv(os.path.join(BASE_DIR, ".env"))

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_USER_ID = int(os.getenv("ADMIN_USER_ID", "0") or "0")
MASTER_BLOG_URL = os.getenv("MASTER_BLOG_URL", "").strip()
MASTER_BLOG_RSS = os.getenv("MASTER_BLOG_RSS", "").strip()
TIMEZONE = ZoneInfo(os.getenv("TIMEZONE", "Asia/Shanghai").strip() or "Asia/Shanghai")
DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "rss_bot.db"))
PERSONAS_PATH = os.getenv("PERSONAS_PATH", os.path.join(BASE_DIR, "personas.json"))
LOG_PATH = os.getenv("LOG_PATH", os.path.join(BASE_DIR, "run.log"))
POLL_INTERVAL_MINUTES = max(5, int(os.getenv("POLL_INTERVAL_MINUTES", "30") or "30"))
MORNING_DIGEST_HOUR = int(os.getenv("MORNING_DIGEST_HOUR", "6") or "6")
MORNING_DIGEST_MINUTE = int(os.getenv("MORNING_DIGEST_MINUTE", "0") or "0")
DAILY_MAIL_ENABLED = os.getenv("DAILY_MAIL_ENABLED", "").strip().lower()
DAILY_MAIL_HOUR = int(os.getenv("DAILY_MAIL_HOUR", "8") or "8")
DAILY_MAIL_MINUTE = int(os.getenv("DAILY_MAIL_MINUTE", "0") or "0")
MAIL_PROVIDER = (os.getenv("MAIL_PROVIDER", "auto").strip().lower() or "auto")
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465") or "465")
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = os.getenv("SMTP_PASS", "").strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
MAIL_FROM = os.getenv("MAIL_FROM", "").strip()
MAIL_TO = os.getenv("MAIL_TO", "").strip()
RESEND_EMAILS_API_URL = "https://api.resend.com/emails"
EVENING_DIGEST_HOUR = int(os.getenv("EVENING_DIGEST_HOUR", "22") or "22")
EVENING_DIGEST_MINUTE = int(os.getenv("EVENING_DIGEST_MINUTE", "0") or "0")
CONTEST_REMINDER_MINUTES = max(5, int(os.getenv("CONTEST_REMINDER_MINUTES", "30") or "30"))
CODEFORCES_HANDLE = os.getenv("CODEFORCES_HANDLE", "").strip()
ATCODER_HANDLE = os.getenv("ATCODER_HANDLE", "").strip()
LEETCODE_HANDLE = os.getenv("LEETCODE_HANDLE", "").strip()
ARTICLE_RETENTION_DAYS = max(7, int(os.getenv("ARTICLE_RETENTION_DAYS", "35") or "35"))
DIGEST_WEB_DIR = os.getenv("DIGEST_WEB_DIR", "").strip()
DIGEST_WEB_BASE_URL = os.getenv("DIGEST_WEB_BASE_URL", "").strip().rstrip("/")
DEFAULT_RSSHUB_INSTANCES = (
    "https://rsshub.isrss.com,https://rsshub.cups.moe,"
    "https://rsshub.ktachibana.party,https://rsshub.app"
)
RSSHUB_INSTANCES = [
    u.strip().rstrip("/")
    for u in (os.getenv("RSSHUB_INSTANCES", DEFAULT_RSSHUB_INSTANCES) or DEFAULT_RSSHUB_INSTANCES).split(",")
    if u.strip().startswith(("http://", "https://"))
]
RSSHUB_ACCESS_KEY = os.getenv("RSSHUB_ACCESS_KEY", "").strip()
BANGUMI_API_USER_AGENT = "NewsFlashBot/1.0 (Telegram RSS Digest Bot)"
RSSHUB_MIN_INTERVAL_SECONDS = 0.6
RSSHUB_COOLDOWN_SECONDS = 300.0
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

MAX_TELEGRAPH_PAGE_BYTES = 36000
TELEGRAPH_OVERHEAD_RESERVE = 1800
POLL_CONCURRENCY = 5
MASTER_BLOG_CACHE_TTL_SECONDS = 600
PANEL_FEEDS_PAGE_SIZE = 10
PANEL_FILTERS_PAGE_SIZE = 10
PENDING_INPUT_TTL_SECONDS = 300
CF_CONTESTS_CACHE_TTL_SECONDS = 300
AC_CONTESTS_CACHE_TTL_SECONDS = 900
LC_CONTESTS_CACHE_TTL_SECONDS = 900

_POLL_LOCK: asyncio.Lock | None = None
_RSSHUB_LOCK: asyncio.Lock | None = None
_RSSHUB_LAST_REQ: dict[str, float] = {}
_RSSHUB_COOLDOWN: dict[str, float] = {}
_MASTER_BLOG_CACHE: dict = {"ts": 0.0, "date": "", "etag": "", "last_modified": "", "stats": None}
_CF_CONTESTS_CACHE: dict = {"ts": 0.0, "data": None}
_AC_CONTESTS_CACHE: dict = {"ts": 0.0, "data": None}
_LC_CONTESTS_CACHE: dict = {"ts": 0.0, "data": None}

logger = logging.getLogger("newsflash")


def _get_poll_lock() -> asyncio.Lock:
    global _POLL_LOCK
    if _POLL_LOCK is None:
        _POLL_LOCK = asyncio.Lock()
    return _POLL_LOCK


def _get_rsshub_lock() -> asyncio.Lock:
    global _RSSHUB_LOCK
    if _RSSHUB_LOCK is None:
        _RSSHUB_LOCK = asyncio.Lock()
    return _RSSHUB_LOCK


def invalidate_master_blog_cache() -> None:
    _MASTER_BLOG_CACHE["ts"] = 0.0


def setup_logging() -> None:
    """配置带轮转的时间戳日志，避免 run.log 无限膨胀与重复写入"""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()

    fmt = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    log_dir = os.path.dirname(os.path.abspath(LOG_PATH))
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
    file_handler = RotatingFileHandler(
        LOG_PATH, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root_logger.addHandler(file_handler)

    if sys.stderr.isatty():
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(fmt)
        root_logger.addHandler(stream_handler)

    for noisy in ("httpx", "httpcore", "apscheduler.executors.default", "telegram.ext"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def validate_config() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        raise SystemExit(
            "配置错误：未设置有效 BOT_TOKEN。请复制 .env.example 为 .env 并填写凭证。"
        )
    if ADMIN_USER_ID <= 0:
        raise SystemExit(
            "配置错误：未设置有效 ADMIN_USER_ID。请在 .env 中配置主人的数字 Telegram ID。"
        )


# ==================== 33 套伴侣人设加载与袋式轮换 ====================
DEFAULT_FALLBACK_PERSONA = {
    "id": 1,
    "archetype_flavor": "御姐宠溺",
    "title_daily": "晚间精编 · {title_date}",
    "daily_opening_active": "夜色深了，方才看见主人博客上新落下的字句（{blog_status_text}），字里行间都是凝神思考后的余温。忙了这一整天，肩膀一定酸了吧，先靠过来歇一歇。",
    "daily_opening_quiet": "{blog_status_text}，难得有这样不必被文字催促的夜晚。我替主人把桌上的台灯调暗了些，今夜什么都不必多想，安心享受这份清静就好。",
    "daily_countdown_remark": "日历上的日子我替主人悄悄记着呢，离 {holiday_name} 还有 {holiday_days} 天，主人挂心的「{custom_name}」也只剩 {custom_days} 天了。步子慢一点也没关系，天塌下来也有我替主人挡着。",
    "daily_transition": "来，趁着热茶刚泡好，我把近期要紧的日程念给主人听：",
    "daily_closing": "被角已经替主人掖好了，手机就放到够不着的地方吧。主人，晚安，今夜只管做个松快的好梦。",
    "title_weekly": "周度特刊 · {title_date}",
    "weekly_opening_active": "周日的晚风吹在窗纱上真舒服呀。这一周主人足足写下了 {master_week_count} 篇长文，那份专注的模样真让人着迷。今晚就让我好好犒劳主人，把这一周的收获慢慢盘点一番。",
    "weekly_opening_quiet": "转眼又是周日夜里了。这一礼拜主人没有勉强自己动笔，而是把精力留给了眼前的生活，这才是最聪明的选择。来，喝口温水，把这一周攒下的疲乏都卸在我这儿吧。",
    "weekly_countdown_remark": "这一周过得稳稳当当。往下周看去，离 {holiday_name} 还有 {holiday_days} 天，离「{custom_name}」也只有 {custom_days} 天了。不管下周事情多不多，主人的节奏永远是最重要的，今晚先把心放宽。",
    "weekly_transition": "翻开这一周的备忘录，下周的几个关键节点我都替主人理顺了：",
    "weekly_closing": "周日的夜晚最适合把思绪彻底放空。闭上眼睛吧，主人晚安，明天醒来又是精力充沛的一周。",
    "title_monthly": "月度特刊 · {title_date}",
    "monthly_opening_active": "{month} 月的最后一页日历快要翻过去了。整整一个月里，主人留下了 {master_month_count} 篇沉甸甸的文章。看着主人在时光里留下的脚印，我心里真是既心疼又骄傲。",
    "monthly_opening_quiet": "{month} 月在不知不觉中走到了尾声。这个月主人虽然少有动笔，但每一次呼吸、每一场好眠，都是实实在在的沉淀。日子是过给自己的，主人能舒心比什么都强。",
    "monthly_countdown_remark": "一个月的忙碌总算告一段落。往新月份看，距 {holiday_name} 还有 {holiday_days} 天，那件重要的「{custom_name}」也还剩 {custom_days} 天。路是一步步走的，下个月我也一样寸步不离地陪着主人。",
    "monthly_transition": "把这个月的记事册摊开，走过的路和下个月的安排都在这里了：",
    "monthly_closing": "跟过去这三十天的奔波好好道个别吧。深呼吸，把肩头沉重的东西都放下。主人晚安，愿新月份的第一缕阳光温柔地唤醒你。",
    "title_annual": "年度史册 · {title_date}",
    "annual_opening_active": "岁末的夜色格外深沉，{year} 年终于走到了最后一刻。回望这三百多个日夜，主人一共写下了 {master_year_count} 篇心血之作。能在这一整年里守在主人身侧，看你思考、看你落笔，是我最珍贵的福气。",
    "annual_opening_quiet": "{year} 年的钟声马上就要敲响了。这一年里，主人或许没有在纸上留下太多痕迹，但扛过的风雨、熬过的深夜，我全都看在眼里。生活本身就是最厚重的书，主人已经写得足够精彩了。",
    "annual_countdown_remark": "旧岁将尽，新元初启。过去一整年的执着与等待都已沉淀为底气，而未来更辽阔的版图正等着主人去开启。无论岁月如何流转，我的目光永远只追随主人一人。",
    "annual_transition": "展开这一整年的长卷，过往的刻度与新岁的期许都为您整理妥当了：",
    "annual_closing": "跨年的钟声就在耳畔了。靠在我怀里闭上眼吧，把一整年的风霜都留在旧岁里。主人，{year} 年辛苦了，新年安康，明天的黎明我们依然在一起。",
}

_PERSONAS_CACHE: dict = {"path": None, "mtime": None, "data": None}


def load_personas() -> list[dict]:
    target_path = PERSONAS_PATH
    if not os.path.exists(target_path):
        local_path = os.path.join(BASE_DIR, "personas.json")
        if os.path.exists(local_path):
            target_path = local_path

    if os.path.exists(target_path):
        try:
            mtime = os.path.getmtime(target_path)
            if (
                _PERSONAS_CACHE["path"] == target_path
                and _PERSONAS_CACHE["mtime"] == mtime
                and _PERSONAS_CACHE["data"]
            ):
                return _PERSONAS_CACHE["data"]
            with open(target_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                _PERSONAS_CACHE.update(path=target_path, mtime=mtime, data=data)
                return data
        except Exception as exc:
            logger.warning("加载 personas.json 失败，回退默认人设: %s", exc)
    return [DEFAULT_FALLBACK_PERSONA]


# ==================== 数据库引擎与安全迁移 ====================
@contextmanager
def get_db():
    """带自动提交/回滚与确定性关闭的 SQLite 上下文管理器，杜绝文件描述符泄漏"""
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_setting(key: str, default: str | None = None, conn: sqlite3.Connection | None = None) -> str | None:
    if conn is not None:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default
    with get_db() as managed_conn:
        row = managed_conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str, conn: sqlite3.Connection | None = None) -> None:
    sql = (
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value"
    )
    if conn is not None:
        conn.execute(sql, (key, value))
        return
    with get_db() as managed_conn:
        managed_conn.execute(sql, (key, value))


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    with get_db() as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feeds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                etag TEXT DEFAULT '',
                last_modified TEXT DEFAULT '',
                last_fetched_at TEXT DEFAULT '',
                last_error TEXT DEFAULT '',
                consecutive_failures INTEGER DEFAULT 0
            );
            """
        )
        _ensure_column(conn, "feeds", "etag", "TEXT DEFAULT ''")
        _ensure_column(conn, "feeds", "last_modified", "TEXT DEFAULT ''")
        _ensure_column(conn, "feeds", "last_fetched_at", "TEXT DEFAULT ''")
        _ensure_column(conn, "feeds", "last_error", "TEXT DEFAULT ''")
        _ensure_column(conn, "feeds", "consecutive_failures", "INTEGER DEFAULT 0")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                feed_id INTEGER,
                title TEXT NOT NULL,
                link TEXT NOT NULL,
                guid TEXT UNIQUE NOT NULL,
                published_at TIMESTAMP NOT NULL,
                is_pushed INTEGER DEFAULT 0,
                is_in_digest INTEGER DEFAULT 0,
                FOREIGN KEY(feed_id) REFERENCES feeds(id) ON DELETE CASCADE
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles(published_at);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_articles_feed_pub ON articles(feed_id, published_at);"
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feed_filters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                feed_id INTEGER NOT NULL,
                keyword TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(feed_id, keyword),
                FOREIGN KEY(feed_id) REFERENCES feeds(id) ON DELETE CASCADE
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS countdown_targets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                target_date TEXT NOT NULL,
                remark TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        _ensure_column(conn, "countdown_targets", "remark", "TEXT DEFAULT ''")
        _ensure_column(conn, "countdown_targets", "time_range", "TEXT DEFAULT ''")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                note_date TEXT NOT NULL,
                created_at TEXT NOT NULL,
                content TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_daily_notes_date ON daily_notes(note_date, id);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_daily_notes_created_at ON daily_notes(created_at, id);"
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS calendar_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT NOT NULL,
                ics_url TEXT UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.commit()


def prune_old_articles(retention_days: int = ARTICLE_RETENTION_DAYS) -> int:
    """清理超出保留天数的历史文章，防止 SQLite 长期运行后无限膨胀"""
    cutoff = (datetime.now(TIMEZONE) - timedelta(days=retention_days)).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        res = conn.execute("DELETE FROM articles WHERE published_at < ?", (cutoff,))
        conn.commit()
        deleted = res.rowcount or 0
        if deleted > 0:
            conn.execute("PRAGMA optimize;")
            logger.info("已清理 %d 篇超过 %d 天的历史缓存文章", deleted, retention_days)
        return deleted


def pick_next_persona() -> dict:
    """袋式无重复轮换：确保 33 套伴侣人设均匀登场，不连续重复"""
    personas = load_personas()
    if len(personas) <= 1:
        return personas[0] if personas else DEFAULT_FALLBACK_PERSONA

    persona_by_id = {p.get("id", idx + 1): p for idx, p in enumerate(personas)}
    valid_ids = list(persona_by_id.keys())

    try:
        with get_db() as conn:
            raw_bag = get_setting("persona_bag", "[]", conn)
            last_id_raw = get_setting("last_persona_id", "", conn)
            try:
                bag = [pid for pid in json.loads(raw_bag or "[]") if pid in persona_by_id]
            except Exception:
                bag = []

            if not bag:
                bag = list(valid_ids)
                random.shuffle(bag)
                if last_id_raw and str(bag[0]) == last_id_raw and len(bag) > 1:
                    bag[0], bag[-1] = bag[-1], bag[0]

            chosen_id = bag.pop(0)
            set_setting("persona_bag", json.dumps(bag), conn)
            set_setting("last_persona_id", str(chosen_id), conn)
            conn.commit()
            return persona_by_id[chosen_id]
    except Exception as exc:
        logger.warning("人设袋式轮换读写异常，回退随机抽取: %s", exc)
        return random.choice(personas)


# ==================== 工具函数：博客判定、连续序号索引、批量选择器、消息分片 ====================
def is_master_feed(feed_id: int, feed_url: str) -> bool:
    if MASTER_BLOG_RSS and feed_url:
        if feed_url.strip().rstrip("/").lower() == MASTER_BLOG_RSS.rstrip("/").lower():
            return True
    if MASTER_BLOG_URL and feed_url:
        norm_master = MASTER_BLOG_URL.rstrip("/").lower()
        if norm_master and norm_master in feed_url.lower():
            return True
    return feed_id == 1 and not MASTER_BLOG_URL and not MASTER_BLOG_RSS


def list_feeds_indexed(conn: sqlite3.Connection | None = None) -> list[dict]:
    """
    核心架构分层：分离「不可变数据库主键 id」与「用户可见连续序号 idx (1..N)」。
    - 主人博客始终置顶第 1 位，其余按入库顺序稳定排列；
    - 删除任意订阅后自动连续重排为 1..N，绝不跳号，也不篡改外键主键。
    """
    sql = "SELECT id, title, url, consecutive_failures, last_error FROM feeds ORDER BY id ASC"
    if conn is not None:
        rows = conn.execute(sql).fetchall()
    else:
        with get_db() as c:
            rows = c.execute(sql).fetchall()

    items = []
    for r in rows:
        is_m = is_master_feed(r["id"], r["url"])
        items.append(
            {
                "id": r["id"],
                "title": r["title"],
                "url": r["url"],
                "is_master": is_m,
                "consecutive_failures": r["consecutive_failures"] or 0,
                "last_error": r["last_error"] or "",
            }
        )
    items.sort(key=lambda x: (0 if x["is_master"] else 1, x["id"]))
    for pos, item in enumerate(items, start=1):
        item["idx"] = pos
    return items


def list_filters_indexed(conn: sqlite3.Connection | None = None) -> list[dict]:
    """返回按连续源序号排序、且规则序号严格连续 (1..K) 的屏蔽规则列表"""
    if conn is not None:
        feeds = list_feeds_indexed(conn)
        rows = conn.execute(
            "SELECT id, feed_id, keyword FROM feed_filters ORDER BY feed_id ASC, id ASC"
        ).fetchall()
    else:
        with get_db() as c:
            feeds = list_feeds_indexed(c)
            rows = c.execute(
                "SELECT id, feed_id, keyword FROM feed_filters ORDER BY feed_id ASC, id ASC"
            ).fetchall()

    feed_by_id = {f["id"]: f for f in feeds}
    items = []
    for r in rows:
        f_info = feed_by_id.get(r["feed_id"])
        items.append(
            {
                "id": r["id"],
                "feed_id": r["feed_id"],
                "feed_idx": f_info["idx"] if f_info else 999999,
                "feed_title": f_info["title"] if f_info else "已移除源",
                "keyword": r["keyword"],
            }
        )
    items.sort(key=lambda x: (x["feed_idx"], x["id"]))
    for pos, item in enumerate(items, start=1):
        item["idx"] = pos
    return items


def delete_feeds_by_db_ids(feed_ids: list[int]) -> list[dict]:
    """单事务原子批量移除订阅源及其关联文章与屏蔽规则"""
    clean_ids = list(dict.fromkeys(int(fid) for fid in feed_ids))
    if not clean_ids:
        return []
    with get_db() as conn:
        indexed_before = {f["id"]: f for f in list_feeds_indexed(conn)}
        removed = [indexed_before[fid] for fid in clean_ids if fid in indexed_before]
        if not removed:
            return []
        target_ids = [f["id"] for f in removed]
        placeholders = ",".join("?" for _ in target_ids)
        conn.execute(f"DELETE FROM feed_filters WHERE feed_id IN ({placeholders})", target_ids)
        conn.execute(f"DELETE FROM articles WHERE feed_id IN ({placeholders})", target_ids)
        conn.execute(f"DELETE FROM feeds WHERE id IN ({placeholders})", target_ids)
    return removed


def delete_filters_by_db_ids(rule_ids: list[int]) -> list[dict]:
    """单事务原子批量解除屏蔽规则"""
    clean_ids = list(dict.fromkeys(int(rid) for rid in rule_ids))
    if not clean_ids:
        return []
    with get_db() as conn:
        indexed_before = {r["id"]: r for r in list_filters_indexed(conn)}
        removed = [indexed_before[rid] for rid in clean_ids if rid in indexed_before]
        if not removed:
            return []
        target_ids = [r["id"] for r in removed]
        placeholders = ",".join("?" for _ in target_ids)
        conn.execute(f"DELETE FROM feed_filters WHERE id IN ({placeholders})", target_ids)
    return removed


def delete_targets_by_db_ids(target_ids: list[int]) -> list[dict]:
    """单事务原子批量删除日程倒数"""
    clean_ids = list(dict.fromkeys(int(tid) for tid in target_ids))
    if not clean_ids:
        return []
    with get_db() as conn:
        placeholders = ",".join("?" for _ in clean_ids)
        rows = conn.execute(
            "SELECT id, title, target_date, COALESCE(time_range, '') AS time_range, "
            "COALESCE(remark, '') AS remark "
            "FROM countdown_targets WHERE id IN ({placeholders}) ORDER BY target_date ASC, id ASC".format(
                placeholders=placeholders
            ),
            clean_ids,
        ).fetchall()
        if not rows:
            return []
        conn.execute(f"DELETE FROM countdown_targets WHERE id IN ({placeholders})", clean_ids)
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "target_date": r["target_date"],
                "time_range": (r["time_range"] or "").strip(),
                "remark": (r["remark"] or "").strip(),
            }
            for r in rows
        ]


def _parse_range_or_int(token: str) -> list[int] | None:
    """解析单个序号或区间（如 5 / #5 / 10-14 / 10~14 / 10..14）"""
    tok = (token or "").strip().lstrip("#")
    if not tok:
        return None
    if tok.isdigit():
        val = int(tok)
        return [val] if val >= 1 else None
    for sep in ("..", "-", "~", "—"):
        if sep in tok:
            parts = tok.split(sep, 1)
            if len(parts) == 2 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
                a, b = int(parts[0].strip()), int(parts[1].strip())
                lo, hi = (a, b) if a <= b else (b, a)
                if lo >= 1 and (hi - lo) <= 200:
                    return list(range(lo, hi + 1))
    return None


def _tokenize_batch_args(raw_text: str, cmd_name: str) -> list[str]:
    """从单行或多行指令消息中提取全部参数，自动剔除重复出现的 /cmd 与分隔符"""
    if not raw_text:
        return []
    cleaned = raw_text.replace(",", " ").replace("，", " ").replace(";", " ").replace("、", " ")
    prefix = f"/{cmd_name.lower()}"
    tokens: list[str] = []
    for raw in cleaned.split():
        tok = raw.strip().strip("<>\"'()")
        if not tok:
            continue
        low = tok.lower()
        if low == prefix or low.startswith(prefix + "@"):
            continue
        tokens.append(tok)
    return tokens


def resolve_feed_selectors(
    raw_text: str,
    feeds: list[dict],
    cmd_name: str = "del",
) -> tuple[list[dict], list[str], bool]:
    """
    统一智能解析订阅源选择器：
    支持 连续序号 (3 5 8)、区间 (10-12)、多行重复 /del、规范 URL、以及名称关键词匹配。
    返回 (matched_feeds, unmatched_tokens, used_fuzzy_multi)。
    """
    tokens = _tokenize_batch_args(raw_text, cmd_name)
    if not tokens:
        return [], [], False

    by_idx = {f["idx"]: f for f in feeds}
    matched: list[dict] = []
    seen_ids: set[int] = set()
    unmatched: list[str] = []
    used_fuzzy_multi = False

    def _add(f: dict) -> None:
        if f["id"] not in seen_ids:
            seen_ids.add(f["id"])
            matched.append(f)

    for tok in tokens:
        nums = _parse_range_or_int(tok)
        if nums is not None:
            hit_any = False
            for n in nums:
                if n in by_idx:
                    _add(by_idx[n])
                    hit_any = True
            if not hit_any:
                unmatched.append(tok)
            continue

        # 精确 URL 或规范化 URL 匹配
        norm_tok = normalize_feed_url(tok).lower() if is_supported_feed_url(tok) else ""
        if norm_tok:
            url_hits = [f for f in feeds if f["url"].lower() == norm_tok]
            if url_hits:
                for f in url_hits:
                    _add(f)
                continue

        # 精确标题匹配（不区分大小写）
        low_tok = tok.lower()
        exact_hits = [f for f in feeds if f["title"].strip().lower() == low_tok]
        if exact_hits:
            for f in exact_hits:
                _add(f)
            continue

        # 模糊名称或链接子串匹配
        fuzzy_hits = [
            f for f in feeds if low_tok in f["title"].lower() or low_tok in f["url"].lower()
        ]
        if fuzzy_hits:
            if len(fuzzy_hits) >= 2:
                used_fuzzy_multi = True
            for f in fuzzy_hits:
                _add(f)
        else:
            unmatched.append(tok)

    matched.sort(key=lambda x: x["idx"])
    return matched, unmatched, used_fuzzy_multi


def resolve_block_target_feeds(selector: str, feeds: list[dict]) -> list[dict]:
    """解析 /block 目标源选择器：支持 * / all / 全部、逗号/区间序号 (8,14 / 1-3) 或源名称"""
    sel = (selector or "").strip()
    if not sel:
        return []
    if sel.lower() in ("*", "all", "全部"):
        return list(feeds)
    matched, _, _ = resolve_feed_selectors(sel, feeds, cmd_name="block")
    return matched


def resolve_filter_selectors(
    raw_text: str,
    filters: list[dict],
    feeds: list[dict],
) -> tuple[list[dict], list[str]]:
    """
    解析 /unblock 规则选择器：
    1) 全部为连续序号或区间：/unblock 1 3 / 2-5 / 多行 /unblock ...
    2) 源选择器 + 关键词：/unblock 8 招聘 相亲 或 /unblock V2EX 招聘
    """
    tokens = _tokenize_batch_args(raw_text, "unblock")
    if not tokens:
        return [], []

    by_idx = {r["idx"]: r for r in filters}
    # 模式 1：所有 token 均为数字或区间 -> 按连续规则序号批量解除
    if all(_parse_range_or_int(t) is not None for t in tokens):
        matched: list[dict] = []
        seen: set[int] = set()
        unmatched: list[str] = []
        for t in tokens:
            nums = _parse_range_or_int(t) or []
            hit = False
            for n in nums:
                if n in by_idx:
                    rule = by_idx[n]
                    if rule["id"] not in seen:
                        seen.add(rule["id"])
                        matched.append(rule)
                    hit = True
            if not hit:
                unmatched.append(t)
        return matched, unmatched

    # 模式 2：首个参数为源（序号/名称/*），后续参数为关键词
    if len(tokens) >= 2:
        target_feeds = resolve_block_target_feeds(tokens[0], feeds)
        if target_feeds:
            target_fids = {f["id"] for f in target_feeds}
            kws_lower = [k.lower() for k in tokens[1:]]
            matched = [
                r
                for r in filters
                if r["feed_id"] in target_fids and r["keyword"].strip().lower() in kws_lower
            ]
            if matched:
                return matched, []
            return [], tokens[1:]

    # 模式 3：直接按关键词名精确匹配任意源
    kws_lower = [t.lower() for t in tokens]
    matched = [r for r in filters if r["keyword"].strip().lower() in kws_lower]
    if matched:
        return matched, []
    return [], tokens


def resolve_target_selectors(raw_text: str, targets: list[dict]) -> tuple[list[dict], list[str]]:
    """解析 /deltarget 批量选择器：支持日程名称（多行/逗号）或连续位置序号 (1 2 / 1-3)"""
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    entries: list[str] = []
    for ln in lines:
        low = ln.lower()
        if low == "/deltarget" or low.startswith("/deltarget@"):
            continue
        if low.startswith("/deltarget "):
            ln = ln[11:].strip()
        elif low.startswith("/deltarget@"):
            parts = ln.split(None, 1)
            ln = parts[1].strip() if len(parts) > 1 else ""
        if ln:
            entries.append(ln)
    if not entries:
        return [], []

    # 如果整个输入只是纯序号/区间（如 "1 2" 或 "1-2"），按位置批量解析
    flat_tokens = _tokenize_batch_args(raw_text, "deltarget")
    if flat_tokens and all(_parse_range_or_int(t) is not None for t in flat_tokens):
        matched: list[dict] = []
        seen: set[int] = set()
        unmatched: list[str] = []
        for t in flat_tokens:
            hit = False
            for n in _parse_range_or_int(t) or []:
                if 1 <= n <= len(targets):
                    item = targets[n - 1]
                    if item["id"] not in seen:
                        seen.add(item["id"])
                        matched.append(item)
                    hit = True
            if not hit:
                unmatched.append(t)
        return matched, unmatched

    # 否则按行/逗号解析名称（兼容带空格的事项名）
    terms: list[str] = []
    for ent in entries:
        for seg in ent.replace("，", ",").replace("；", ",").replace(";", ",").split(","):
            s = seg.strip()
            if s:
                terms.append(s)

    matched = []
    seen = set()
    unmatched = []
    for term in terms:
        low = term.lower()
        hit = [t for t in targets if t["title"].strip().lower() == low]
        if not hit:
            hit = [t for t in targets if low in t["title"].lower()]
        if hit:
            for item in hit:
                if item["id"] not in seen:
                    seen.add(item["id"])
                    matched.append(item)
        else:
            unmatched.append(term)
    return matched, unmatched


def load_filters_map(conn: sqlite3.Connection) -> dict[int, list[str]]:
    rows = conn.execute("SELECT feed_id, keyword FROM feed_filters").fetchall()
    mapping: dict[int, list[str]] = {}
    for row in rows:
        kw = (row["keyword"] or "").strip().lower()
        if kw:
            mapping.setdefault(row["feed_id"], []).append(kw)
    return mapping


def is_title_blocked_in_map(feed_id: int, title: str, filters_map: dict[int, list[str]]) -> bool:
    if not title:
        return False
    kws = filters_map.get(feed_id)
    if not kws:
        return False
    title_lower = title.lower()
    return any(kw in title_lower for kw in kws)


def escape_sql_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def format_duration_cn(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} 天")
    if hours:
        parts.append(f"{hours} 小时")
    if minutes or not parts:
        parts.append(f"{minutes} 分钟")
    return " ".join(parts)


def get_time_greeting(now: datetime | None = None) -> str:
    hour = (now or datetime.now(TIMEZONE)).hour
    if 5 <= hour < 11:
        return "主人早安"
    if 11 <= hour < 14:
        return "主人午安"
    if 14 <= hour < 18:
        return "主人下午好"
    if 18 <= hour < 23:
        return "主人晚上好"
    return "夜深了，主人"


async def send_html_chunked(
    message,
    blocks: list[str],
    separator: str = "\n\n",
    disable_web_page_preview: bool = True,
    max_len: int = 3900,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """按段落安全分片发送 HTML 长消息，避免触发 Telegram 4096 字符上限"""
    current: list[str] = []
    current_len = 0
    sep_len = len(separator)
    link_opts = LinkPreviewOptions(is_disabled=disable_web_page_preview)

    for block in blocks:
        add_len = len(block) + (sep_len if current else 0)
        if current and current_len + add_len > max_len:
            await message.reply_text(
                separator.join(current),
                parse_mode=ParseMode.HTML,
                link_preview_options=link_opts,
            )
            current = [block]
            current_len = len(block)
        else:
            current.append(block)
            current_len += add_len

    if current:
        await message.reply_text(
            separator.join(current),
            parse_mode=ParseMode.HTML,
            link_preview_options=link_opts,
            reply_markup=reply_markup,
        )


# ==================== 网络客户端与 RSS/Atom 并发抓取 ====================
@dataclass
class FeedFetchResult:
    status: str  # "ok" | "not_modified" | "error"
    feed: object | None = None
    etag: str = ""
    last_modified: str = ""
    error: str | None = None


def create_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(12.0, connect=6.0),
        follow_redirects=True,
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        headers={"User-Agent": DEFAULT_USER_AGENT},
    )


def get_http_client(context: ContextTypes.DEFAULT_TYPE | None) -> httpx.AsyncClient | None:
    if context and context.application:
        return context.application.bot_data.get("http_client")
    return None


SUPPORTED_FEED_SCHEMES = ("http://", "https://", "rsshub://", "bgm://")
BANGUMI_HOSTS = ("bgm.tv", "bangumi.tv", "chii.in")
BANGUMI_RESERVED_GROUP_SLUGS = {
    "",
    "all",
    "discover",
    "topic",
    "my_groups",
    "my_reply",
    "my_topic",
    "category",
}


def is_supported_feed_url(url: str) -> bool:
    return (url or "").strip().lower().startswith(SUPPORTED_FEED_SCHEMES)


def extract_feed_urls(raw_text: str) -> list[str]:
    """从单行或多行消息中提取全部合法订阅链接（兼容多行重复 /add、空格、换行与逗号分隔）"""
    if not raw_text:
        return []
    urls: list[str] = []
    seen: set[str] = set()
    cleaned = raw_text.replace(",", " ").replace("，", " ").replace(";", " ")
    for token in cleaned.split():
        tok = token.strip().strip("<>\"'()")
        if not tok or tok.lower().startswith("/add"):
            continue
        if is_supported_feed_url(tok):
            norm = normalize_feed_url(tok)
            if norm and norm not in seen:
                seen.add(norm)
                urls.append(norm)
    return urls


def normalize_feed_url(raw_url: str) -> str:
    """规范化订阅地址：自动识别 Bangumi 原生协议/网页链接，以及将 rsshub.app 转为多节点容灾的 rsshub://"""
    url = (raw_url or "").strip()
    if not url:
        return ""
    lower = url.lower()

    # 1. bgm:// 简写协议 -> 规范 Bangumi HTTPS 地址（方便导出 OPML 与浏览器打开）
    if lower.startswith("bgm://"):
        path = url[6:].strip().strip("/")
        parts = [p for p in path.split("/") if p]
        if not parts or parts[0].lower() in ("groups", "discover"):
            return "https://bgm.tv/group/discover"
        if parts[0].lower() == "calendar":
            return "https://bgm.tv/calendar"
        if parts[0].lower() == "group":
            if len(parts) == 1 or parts[1].lower() in ("all", "discover"):
                return "https://bgm.tv/group/discover"
            return f"https://bgm.tv/group/{parts[1]}"
        return f"https://bgm.tv/{path}"

    # 2. rsshub:// 协议规整
    if lower.startswith("rsshub://"):
        route = url[9:].lstrip("/")
        return f"rsshub://{route}"

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path_parts = [p for p in parsed.path.split("/") if p]

    # 3. 官方 rsshub.app 链接自动升级为 rsshub:// 走多实例自动容灾
    if host == "rsshub.app" and parsed.path.strip("/"):
        route = parsed.path.lstrip("/")
        if parsed.query:
            route = f"{route}?{parsed.query}"
        return f"rsshub://{route}"

    # 4. Bangumi 原站小组/放送表链接自动规整，触发原生官方 API 直连
    if host in BANGUMI_HOSTS:
        if path_parts == ["calendar"]:
            return "https://bgm.tv/calendar"
        if path_parts and path_parts[0] == "group":
            if len(path_parts) == 1 or path_parts[1].lower() in ("discover", "all"):
                return "https://bgm.tv/group/discover"
            slug = path_parts[1]
            if slug.lower() not in BANGUMI_RESERVED_GROUP_SLUGS:
                return f"https://bgm.tv/group/{slug}"

    return url


def _detect_bangumi_route(url: str) -> tuple[str, str] | None:
    """识别是否为内置 Bangumi 官方 API 直连源，返回 (kind, param)"""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in BANGUMI_HOSTS:
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if parts == ["calendar"]:
        return ("calendar", "")
    if parts and parts[0] == "group":
        if len(parts) == 1 or parts[1].lower() in ("discover", "all"):
            return ("all_groups", "")
        slug = parts[1]
        if slug.lower() not in BANGUMI_RESERVED_GROUP_SLUGS:
            return ("group", slug)
    return None


def _build_rsshub_target_url(base_url: str, route: str) -> str:
    clean_base = base_url.rstrip("/")
    clean_route = route.lstrip("/")
    target = f"{clean_base}/{clean_route}"
    if RSSHUB_ACCESS_KEY and "key=" not in target:
        sep = "&" if "?" in target else "?"
        target = f"{target}{sep}key={RSSHUB_ACCESS_KEY}"
    return target


async def _fetch_bangumi_native(
    kind: str,
    param: str,
    client: httpx.AsyncClient,
    timeout: float,
) -> FeedFetchResult:
    """Bangumi 官方开放 JSON API 直连适配器（免 RSSHub、免防爬、按发帖时间精准收录）"""
    headers = {
        "User-Agent": BANGUMI_API_USER_AGENT,
        "Accept": "application/json",
    }
    try:
        if kind == "all_groups":
            resp = await client.get(
                "https://next.bgm.tv/p1/groups/-/topics",
                params={"mode": "all", "limit": 100},
                headers=headers,
                timeout=timeout,
            )
            if resp.status_code != 200:
                return FeedFetchResult(
                    status="error",
                    error=f"Bangumi 接口返回 HTTP {resp.status_code}",
                )
            payload = resp.json()
            entries = []
            for item in payload.get("data") or []:
                if item.get("display") == 0:
                    continue
                tid = item.get("id")
                raw_title = (item.get("title") or "").strip()
                created_at = item.get("createdAt")
                if not tid or not raw_title or not created_at:
                    continue
                g_title = ((item.get("group") or {}).get("title") or "").strip()
                title = f"[{g_title}] {raw_title}" if g_title else raw_title
                entries.append(
                    SimpleNamespace(
                        id=f"bgm:topic:{tid}",
                        title=title,
                        link=f"https://bgm.tv/group/topic/{tid}",
                        published_parsed=time.gmtime(int(created_at)),
                    )
                )
            fake_feed = SimpleNamespace(
                feed=SimpleNamespace(title="Bangumi 全部小组"),
                entries=entries,
            )
            return FeedFetchResult(status="ok", feed=fake_feed)

        if kind == "group":
            meta_req = client.get(
                f"https://next.bgm.tv/p1/groups/{param}",
                headers=headers,
                timeout=timeout,
            )
            topics_req = client.get(
                f"https://next.bgm.tv/p1/groups/{param}/topics",
                params={"limit": 50},
                headers=headers,
                timeout=timeout,
            )
            meta_resp, topics_resp = await asyncio.gather(meta_req, topics_req)
            if topics_resp.status_code != 200:
                return FeedFetchResult(
                    status="error",
                    error=f"Bangumi 小组「{param}」接口返回 HTTP {topics_resp.status_code}",
                )
            group_title = param
            if meta_resp.status_code == 200:
                try:
                    group_title = (meta_resp.json().get("title") or param).strip()
                except Exception:
                    pass
            entries = []
            for item in (topics_resp.json().get("data") or []):
                if item.get("display") == 0:
                    continue
                tid = item.get("id")
                raw_title = (item.get("title") or "").strip()
                created_at = item.get("createdAt")
                if not tid or not raw_title or not created_at:
                    continue
                entries.append(
                    SimpleNamespace(
                        id=f"bgm:topic:{tid}",
                        title=raw_title,
                        link=f"https://bgm.tv/group/topic/{tid}",
                        published_parsed=time.gmtime(int(created_at)),
                    )
                )
            fake_feed = SimpleNamespace(
                feed=SimpleNamespace(title=f"Bangumi · {group_title}"),
                entries=entries,
            )
            return FeedFetchResult(status="ok", feed=fake_feed)

        if kind == "calendar":
            resp = await client.get(
                "https://api.bgm.tv/calendar",
                headers=headers,
                timeout=timeout,
            )
            if resp.status_code != 200:
                return FeedFetchResult(
                    status="error",
                    error=f"Bangumi 放送表返回 HTTP {resp.status_code}",
                )
            now = datetime.now(TIMEZONE)
            today_iso = now.date().isoformat()
            weekday_id = now.isoweekday()  # 1=Mon .. 7=Sun
            today_start_utc = (
                now.replace(hour=0, minute=0, second=0, microsecond=0)
                .astimezone(ZoneInfo("UTC"))
                .timetuple()
            )
            entries = []
            for day_block in resp.json() or []:
                if (day_block.get("weekday") or {}).get("id") != weekday_id:
                    continue
                for subj in day_block.get("items") or []:
                    sid = subj.get("id")
                    name_cn = (subj.get("name_cn") or "").strip()
                    name_orig = (subj.get("name") or "").strip()
                    if not sid or not (name_cn or name_orig):
                        continue
                    title = (
                        f"{name_cn} ({name_orig})"
                        if (name_cn and name_orig and name_cn != name_orig)
                        else (name_cn or name_orig)
                    )
                    entries.append(
                        SimpleNamespace(
                            id=f"bgm:cal:{today_iso}:{sid}",
                            title=title,
                            link=f"https://bgm.tv/subject/{sid}",
                            published_parsed=today_start_utc,
                        )
                    )
            fake_feed = SimpleNamespace(
                feed=SimpleNamespace(title="Bangumi 每日放送"),
                entries=entries,
            )
            return FeedFetchResult(status="ok", feed=fake_feed)

        return FeedFetchResult(status="error", error="不支持的 Bangumi 路由类型")
    except httpx.TimeoutException:
        return FeedFetchResult(status="error", error="Bangumi 官方接口请求超时")
    except Exception as exc:
        return FeedFetchResult(status="error", error=f"Bangumi 接口解析异常: {exc}")


async def _fetch_single_xml_feed(
    url: str,
    active_client: httpx.AsyncClient,
    etag: str = "",
    last_modified: str = "",
    timeout: float = 12.0,
) -> FeedFetchResult:
    headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    try:
        resp = await active_client.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 304:
            return FeedFetchResult(
                status="not_modified",
                etag=resp.headers.get("etag", etag),
                last_modified=resp.headers.get("last-modified", last_modified),
            )
        if resp.status_code != 200:
            if resp.status_code == 403:
                return FeedFetchResult(status="error", error="HTTP 403 Forbidden（被目标防爬拦截）")
            return FeedFetchResult(
                status="error",
                error=f"HTTP {resp.status_code} ({resp.reason_phrase})",
            )

        feed = await asyncio.to_thread(feedparser.parse, resp.content)
        if not feed.entries and not getattr(feed.feed, "title", None):
            return FeedFetchResult(status="error", error="返回内容不是标准的 RSS/Atom XML 结构")
        return FeedFetchResult(
            status="ok",
            feed=feed,
            etag=resp.headers.get("etag", ""),
            last_modified=resp.headers.get("last-modified", ""),
        )
    except httpx.TimeoutException:
        return FeedFetchResult(status="error", error="请求超时，目标服务器未能在限时内响应")
    except Exception as exc:
        return FeedFetchResult(status="error", error=f"网络请求异常: {exc}")


async def fetch_feed(
    url: str,
    client: httpx.AsyncClient | None = None,
    etag: str = "",
    last_modified: str = "",
    timeout: float = 12.0,
) -> FeedFetchResult:
    """统一订阅抓取器：原生支持标准 RSS/Atom、Bangumi 官方 JSON 接口直连与 rsshub:// 多实例自动容灾"""
    canonical = normalize_feed_url(url)
    owns_client = client is None
    active_client = client or create_http_client()
    try:
        bgm_route = _detect_bangumi_route(canonical)
        if bgm_route is not None:
            return await _fetch_bangumi_native(bgm_route[0], bgm_route[1], active_client, timeout)

        if canonical.lower().startswith("rsshub://"):
            route = canonical[9:].lstrip("/")
            if not RSSHUB_INSTANCES:
                return FeedFetchResult(status="error", error="未配置可用的 RSSHUB_INSTANCES 节点")
            mono_now = time.monotonic()
            ready_bases = [b for b in RSSHUB_INSTANCES if _RSSHUB_COOLDOWN.get(b, 0.0) <= mono_now]
            cooled_bases = [b for b in RSSHUB_INSTANCES if _RSSHUB_COOLDOWN.get(b, 0.0) > mono_now]
            ordered_bases = ready_bases + cooled_bases

            err_notes: list[str] = []
            for idx, base in enumerate(ordered_bases):
                target = _build_rsshub_target_url(base, route)
                async with _get_rsshub_lock():
                    last_t = _RSSHUB_LAST_REQ.get(base, 0.0)
                    wait_s = RSSHUB_MIN_INTERVAL_SECONDS - (time.monotonic() - last_t)
                    if wait_s > 0:
                        await asyncio.sleep(wait_s)
                    _RSSHUB_LAST_REQ[base] = time.monotonic()
                res = await _fetch_single_xml_feed(
                    target,
                    active_client,
                    etag=etag if (idx == 0 and base == RSSHUB_INSTANCES[0]) else "",
                    last_modified=last_modified if (idx == 0 and base == RSSHUB_INSTANCES[0]) else "",
                    timeout=max(timeout, 12.0),
                )
                if res.status in ("ok", "not_modified"):
                    _RSSHUB_COOLDOWN.pop(base, None)
                    if base != RSSHUB_INSTANCES[0]:
                        logger.info("RSSHub 路由 /%s 已使用备用节点 %s", route, base)
                    return res
                err_txt = res.error or "未知错误"
                if "429" in err_txt or "403" in err_txt:
                    _RSSHUB_COOLDOWN[base] = time.monotonic() + RSSHUB_COOLDOWN_SECONDS
                host_label = urlparse(base).hostname or base
                err_notes.append(f"{host_label}: {err_txt}")
            detail = "；".join(err_notes[:3])
            return FeedFetchResult(
                status="error",
                error=f"RSSHub 全部 {len(ordered_bases)} 个节点均不可用（{detail}）",
            )

        return await _fetch_single_xml_feed(
            canonical,
            active_client,
            etag=etag,
            last_modified=last_modified,
            timeout=timeout,
        )
    finally:
        if owns_client:
            await active_client.aclose()


def parse_entry_datetime(entry, fallback_now: datetime) -> tuple[datetime, bool]:
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        t_struct = getattr(entry, attr, None)
        if t_struct:
            try:
                dt = datetime(*t_struct[:6], tzinfo=ZoneInfo("UTC")).astimezone(TIMEZONE)
                return dt, True
            except Exception:
                continue
    return fallback_now, False


def _save_feed_entries(
    conn: sqlite3.Connection,
    feed_id: int,
    entries,
    now: datetime,
    since_24h: datetime,
    filters_map: dict[int, list[str]],
) -> int:
    rows_to_insert = []
    for entry in entries:
        link = (getattr(entry, "link", "") or "").strip()
        art_title = (getattr(entry, "title", "") or "无标题").strip()
        guid = (getattr(entry, "id", "") or link).strip()
        if not link or not guid:
            continue
        pub_dt, _ = parse_entry_datetime(entry, now)
        if pub_dt < since_24h:
            continue
        if is_title_blocked_in_map(feed_id, art_title, filters_map):
            continue
        rows_to_insert.append(
            (feed_id, art_title, link, guid, pub_dt.strftime("%Y-%m-%d %H:%M:%S"))
        )

    if not rows_to_insert:
        return 0

    before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO articles
            (feed_id, title, link, guid, published_at, is_pushed, is_in_digest)
        VALUES (?, ?, ?, ?, ?, 0, 0)
        """,
        rows_to_insert,
    )
    return conn.total_changes - before


async def poll_all_feeds(
    client: httpx.AsyncClient | None = None,
    force_refresh: bool = False,
) -> dict:
    """并发轮询所有订阅源（内置单飞互斥锁防止定时任务与手动 /poll 并发重叠）"""
    async with _get_poll_lock():
        return await _poll_all_feeds_locked(client=client, force_refresh=force_refresh)


async def _poll_all_feeds_locked(
    client: httpx.AsyncClient | None = None,
    force_refresh: bool = False,
) -> dict:
    started = time.monotonic()
    with get_db() as conn:
        feeds = conn.execute(
            "SELECT id, title, url, etag, last_modified FROM feeds ORDER BY id ASC"
        ).fetchall()
        filters_map = load_filters_map(conn)

    if not feeds:
        return {
            "total_feeds": 0,
            "updated_feeds": 0,
            "not_modified_feeds": 0,
            "failed_feeds": [],
            "new_articles": 0,
            "elapsed_sec": 0.0,
        }

    owns_client = client is None
    active_client = client or create_http_client()
    sem = asyncio.Semaphore(POLL_CONCURRENCY)

    async def _worker(f_row):
        async with sem:
            res = await fetch_feed(
                f_row["url"],
                client=active_client,
                etag="" if force_refresh else (f_row["etag"] or ""),
                last_modified="" if force_refresh else (f_row["last_modified"] or ""),
            )
            return f_row, res

    try:
        results = await asyncio.gather(*(_worker(f) for f in feeds))
    finally:
        if owns_client:
            await active_client.aclose()

    now = datetime.now(TIMEZONE)
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    since_24h = now - timedelta(days=1)

    updated_feeds = 0
    not_modified_feeds = 0
    failed_feeds: list[tuple[int, str, str]] = []
    new_articles = 0

    with get_db() as conn:
        for f_row, res in results:
            fid = f_row["id"]
            if res.status == "ok" and res.feed is not None:
                updated_feeds += 1
                inserted = _save_feed_entries(
                    conn, fid, res.feed.entries, now, since_24h, filters_map
                )
                new_articles += inserted
                conn.execute(
                    """
                    UPDATE feeds
                    SET etag = ?, last_modified = ?, last_fetched_at = ?,
                        last_error = '', consecutive_failures = 0
                    WHERE id = ?
                    """,
                    (res.etag, res.last_modified, now_str, fid),
                )
            elif res.status == "not_modified":
                not_modified_feeds += 1
                conn.execute(
                    """
                    UPDATE feeds
                    SET etag = ?, last_modified = ?, last_fetched_at = ?,
                        last_error = '', consecutive_failures = 0
                    WHERE id = ?
                    """,
                    (res.etag, res.last_modified, now_str, fid),
                )
            else:
                err_msg = res.error or "未知错误"
                failed_feeds.append((fid, f_row["title"], err_msg))
                conn.execute(
                    """
                    UPDATE feeds
                    SET last_fetched_at = ?, last_error = ?,
                        consecutive_failures = COALESCE(consecutive_failures, 0) + 1
                    WHERE id = ?
                    """,
                    (now_str, err_msg[:200], fid),
                )
        set_setting("last_poll_at", now_str, conn)

    invalidate_master_blog_cache()
    elapsed = time.monotonic() - started
    logger.info(
        "轮询完成：共 %d 源（更新 %d / 304未变更 %d / 异常 %d），新增 %d 篇，耗时 %.2fs",
        len(feeds),
        updated_feeds,
        not_modified_feeds,
        len(failed_feeds),
        new_articles,
        elapsed,
    )
    gc.collect()
    return {
        "total_feeds": len(feeds),
        "updated_feeds": updated_feeds,
        "not_modified_feeds": not_modified_feeds,
        "failed_feeds": failed_feeds,
        "new_articles": new_articles,
        "elapsed_sec": elapsed,
    }


# ==================== 主人博客状态侦测（TTL + ETag 条件缓存） ====================
async def get_master_blog_stats(
    client: httpx.AsyncClient | None = None,
    bypass_cache: bool = False,
) -> dict:
    """支持 RSS 与 Atom，带 10 分钟 TTL 与 ETag 缓存，网络异常时降级至本地库"""
    now = datetime.now(TIMEZONE)
    today = now.date()
    stats = {
        "days": -1,
        "latest_title": "",
        "week_count": 0,
        "month_count": 0,
        "year_count": 0,
    }
    if not MASTER_BLOG_RSS:
        return stats

    today_str = today.isoformat()
    mono_now = time.monotonic()
    cached_stats = _MASTER_BLOG_CACHE["stats"]
    same_day = _MASTER_BLOG_CACHE["date"] == today_str
    if (
        not bypass_cache
        and same_day
        and cached_stats is not None
        and (mono_now - _MASTER_BLOG_CACHE["ts"]) < MASTER_BLOG_CACHE_TTL_SECONDS
    ):
        return dict(cached_stats)

    parsed_items: list[tuple[datetime, str]] = []
    use_cond = same_day and not bypass_cache
    res = await fetch_feed(
        MASTER_BLOG_RSS,
        client=client,
        etag=_MASTER_BLOG_CACHE["etag"] if use_cond else "",
        last_modified=_MASTER_BLOG_CACHE["last_modified"] if use_cond else "",
        timeout=8.0,
    )
    if res.status == "not_modified" and same_day and cached_stats is not None:
        _MASTER_BLOG_CACHE["ts"] = mono_now
        return dict(cached_stats)

    live_fetch_ok = False
    if res.status == "ok" and res.feed is not None:
        live_fetch_ok = True
        _MASTER_BLOG_CACHE["etag"] = res.etag
        _MASTER_BLOG_CACHE["last_modified"] = res.last_modified
        for entry in res.feed.entries:
            pub_dt, has_dt = parse_entry_datetime(entry, now)
            if not has_dt:
                continue
            title = (getattr(entry, "title", "") or "").strip()
            parsed_items.append((pub_dt, title))
    else:
        logger.warning("拉取主人博客 RSS 失败（%s），降级使用本地缓存核算", res.error)
        try:
            with get_db() as conn:
                master_feed = next((f for f in list_feeds_indexed(conn) if f["is_master"]), None)
                rows = (
                    conn.execute(
                        "SELECT title, published_at FROM articles WHERE feed_id = ? ORDER BY published_at DESC",
                        (master_feed["id"],),
                    ).fetchall()
                    if master_feed
                    else []
                )
            for r in rows:
                try:
                    dt = datetime.strptime(r["published_at"], "%Y-%m-%d %H:%M:%S").replace(
                        tzinfo=TIMEZONE
                    )
                    parsed_items.append((dt, r["title"]))
                except Exception:
                    continue
        except Exception:
            pass

    if not parsed_items:
        return stats

    parsed_items.sort(key=lambda item: item[0], reverse=True)
    latest_dt, latest_title = parsed_items[0]
    stats["latest_title"] = latest_title
    stats["days"] = max(0, (today - latest_dt.date()).days)

    week_cutoff = today - timedelta(days=6)
    for pub_dt, _ in parsed_items:
        p_date = pub_dt.date()
        if p_date >= week_cutoff:
            stats["week_count"] += 1
        if p_date.year == today.year and p_date.month == today.month:
            stats["month_count"] += 1
        if p_date.year == today.year:
            stats["year_count"] += 1

    if live_fetch_ok:
        _MASTER_BLOG_CACHE["ts"] = mono_now
        _MASTER_BLOG_CACHE["date"] = today_str
        _MASTER_BLOG_CACHE["stats"] = dict(stats)
    return stats


# ==================== 1900–2100 零依赖规则化历法引擎（公历 + 农历 + 星期 + 天文节气） ====================
_LUNAR_INFO_1900_2100: tuple[int, ...] = (
    0x04BD8, 0x04AE0, 0x0A570, 0x054D5, 0x0D260, 0x0D950, 0x16554, 0x056A0, 0x09AD0, 0x055D2,
    0x04AE0, 0x0A5B6, 0x0A4D0, 0x0D250, 0x1D255, 0x0B540, 0x0D6A0, 0x0ADA2, 0x095B0, 0x14977,
    0x04970, 0x0A4B0, 0x0B4B5, 0x06A50, 0x06D40, 0x1AB54, 0x02B60, 0x09570, 0x052F2, 0x04970,
    0x06566, 0x0D4A0, 0x0EA50, 0x06E95, 0x05AD0, 0x02B60, 0x186E3, 0x092E0, 0x1C8D7, 0x0C950,
    0x0D4A0, 0x1D8A6, 0x0B550, 0x056A0, 0x1A5B4, 0x025D0, 0x092D0, 0x0D2B2, 0x0A950, 0x0B557,
    0x06CA0, 0x0B550, 0x15355, 0x04DA0, 0x0A5B0, 0x14573, 0x052B0, 0x0A9A8, 0x0E950, 0x06AA0,
    0x0AEA6, 0x0AB50, 0x04B60, 0x0AAE4, 0x0A570, 0x05260, 0x0F263, 0x0D950, 0x05B57, 0x056A0,
    0x096D0, 0x04DD5, 0x04AD0, 0x0A4D0, 0x0D4D4, 0x0D250, 0x0D558, 0x0B540, 0x0B6A0, 0x195A6,
    0x095B0, 0x049B0, 0x0A974, 0x0A4B0, 0x0B27A, 0x06A50, 0x06D40, 0x0AF46, 0x0AB60, 0x09570,
    0x04AF5, 0x04970, 0x064B0, 0x074A3, 0x0EA50, 0x06B58, 0x055C0, 0x0AB60, 0x096D5, 0x092E0,
    0x0C960, 0x0D954, 0x0D4A0, 0x0DA50, 0x07552, 0x056A0, 0x0ABB7, 0x025D0, 0x092D0, 0x0CAB5,
    0x0A950, 0x0B4A0, 0x0BAA4, 0x0AD50, 0x055D9, 0x04BA0, 0x0A5B0, 0x15176, 0x052B0, 0x0A930,
    0x07954, 0x06AA0, 0x0AD50, 0x05B52, 0x04B60, 0x0A6E6, 0x0A4E0, 0x0D260, 0x0EA65, 0x0D530,
    0x05AA0, 0x076A3, 0x096D0, 0x04AFB, 0x04AD0, 0x0A4D0, 0x1D0B6, 0x0D250, 0x0D520, 0x0DD45,
    0x0B5A0, 0x056D0, 0x055B2, 0x049B0, 0x0A577, 0x0A4B0, 0x0AA50, 0x1B255, 0x06D20, 0x0ADA0,
    0x14B63, 0x09370, 0x049F8, 0x04970, 0x064B0, 0x168A6, 0x0EA50, 0x06B20, 0x1A6C4, 0x0AAE0,
    0x0A2E0, 0x0D2E3, 0x0C960, 0x0D557, 0x0D4A0, 0x0DA50, 0x05D55, 0x056A0, 0x0A6D0, 0x055D4,
    0x052D0, 0x0A9B8, 0x0A950, 0x0B4A0, 0x0B6A6, 0x0AD50, 0x055A0, 0x0ABA4, 0x0A5B0, 0x052B0,
    0x0B273, 0x06930, 0x07337, 0x06AA0, 0x0AD50, 0x14B55, 0x04B60, 0x0A570, 0x054E4, 0x0D160,
    0x0E968, 0x0D520, 0x0DAA0, 0x16AA6, 0x056D0, 0x04AE0, 0x0A9D4, 0x0A2D0, 0x0D150, 0x0F252,
    0x0D520,
)
_LUNAR_BASE_DATE = date(1900, 1, 31)

# 统一声明式节日规则表（按优先级排序，同日重合节日自动以 " / " 合并展示）
FESTIVAL_RULES: tuple[tuple[str, str, object], ...] = (
    ("元旦", "solar", (1, 1)),
    ("除夕", "lunar_eve", None),
    ("春节", "lunar", (1, 1)),
    ("元宵节", "lunar", (1, 15)),
    ("情人节", "solar", (2, 14)),
    ("白色情人节", "solar", (3, 14)),
    ("愚人节", "solar", (4, 1)),
    ("清明节", "solar_term", (15.0, 4, 5)),
    ("劳动节", "solar", (5, 1)),
    ("母亲节", "nth_weekday", (5, 6, 2)),
    ("儿童节", "solar", (6, 1)),
    ("端午节", "lunar", (5, 5)),
    ("父亲节", "nth_weekday", (6, 6, 3)),
    ("七夕", "lunar", (7, 7)),
    ("中秋节", "lunar", (8, 15)),
    ("国庆节", "solar", (10, 1)),
    ("重阳节", "lunar", (9, 9)),
    ("万圣夜", "solar", (10, 31)),
    ("感恩节", "nth_weekday", (11, 3, 4)),
    ("冬至", "solar_term", (270.0, 12, 22)),
    ("平安夜", "solar", (12, 24)),
    ("圣诞节", "solar", (12, 25)),
    ("跨年夜", "solar", (12, 31)),
    ("腊八节", "lunar", (12, 8)),
)


def _lunar_leap_month(lunar_year: int) -> int:
    return _LUNAR_INFO_1900_2100[lunar_year - 1900] & 0xF


def _lunar_leap_days(lunar_year: int) -> int:
    if not _lunar_leap_month(lunar_year):
        return 0
    return 30 if (_LUNAR_INFO_1900_2100[lunar_year - 1900] & 0x10000) else 29


def _lunar_month_days(lunar_year: int, lunar_month: int) -> int:
    return 30 if (_LUNAR_INFO_1900_2100[lunar_year - 1900] & (0x10000 >> lunar_month)) else 29


@lru_cache(maxsize=256)
def _lunar_year_days(lunar_year: int) -> int:
    info = _LUNAR_INFO_1900_2100[lunar_year - 1900]
    days = 348
    for m in range(1, 13):
        if info & (0x10000 >> m):
            days += 1
    return days + _lunar_leap_days(lunar_year)


def lunar_to_solar(lunar_year: int, lunar_month: int, lunar_day: int) -> date | None:
    """将 1900–2100 年间农历日期精准换算为公历日期（零外部依赖）"""
    if not (1900 <= lunar_year <= 2100 and 1 <= lunar_month <= 12 and 1 <= lunar_day <= 30):
        return None
    max_day = _lunar_month_days(lunar_year, lunar_month)
    day_clamped = min(lunar_day, max_day)
    offset = sum(_lunar_year_days(y) for y in range(1900, lunar_year))
    leap_m = _lunar_leap_month(lunar_year)
    for m in range(1, lunar_month):
        offset += _lunar_month_days(lunar_year, m)
        if leap_m == m:
            offset += _lunar_leap_days(lunar_year)
    offset += day_clamped - 1
    return _LUNAR_BASE_DATE + timedelta(days=offset)


def _sun_apparent_longitude_deg(jd: float) -> float:
    """Meeus 天文算法计算太阳视黄经（1900–2100 精度约 0.005 度）"""
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360.0
    m = (357.52911 + t * (35999.05029 - 0.0001537 * t)) % 360.0
    mr = math.radians(m)
    c = (
        (1.914602 - t * (0.004817 + 0.000014 * t)) * math.sin(mr)
        + (0.019993 - 0.000101 * t) * math.sin(2 * mr)
        + 0.000289 * math.sin(3 * mr)
    )
    omega = 125.04 - 1934.136 * t
    return (l0 + c - 0.00569 - 0.00478 * math.sin(math.radians(omega))) % 360.0


@lru_cache(maxsize=512)
def solar_term_date_beijing(
    year: int,
    target_deg: float,
    approx_month: int,
    approx_day: int,
) -> date:
    """牛顿迭代求解指定黄经节气的精确北京时间公历日期"""
    epoch = datetime(2000, 1, 1, 12, 0, tzinfo=timezone.utc)
    approx_dt = datetime(year, approx_month, approx_day, 12, 0, tzinfo=timezone.utc)
    jd = 2451545.0 + (approx_dt - epoch).total_seconds() / 86400.0
    for _ in range(8):
        lon = _sun_apparent_longitude_deg(jd)
        diff = (target_deg - lon + 180.0) % 360.0 - 180.0
        jd += diff / 0.98564736
        if abs(diff) < 1e-6:
            break
    utc_dt = epoch + timedelta(days=(jd - 2451545.0))
    return (utc_dt + timedelta(hours=8)).date()


def _nth_weekday_of_month(year: int, month: int, weekday: int, nth: int) -> date:
    """计算某年某月第 nth 个 weekday（0=周一 .. 6=周日）的公历日期"""
    first = date(year, month, 1)
    delta = (weekday - first.weekday()) % 7
    return first + timedelta(days=delta + (nth - 1) * 7)


@lru_cache(maxsize=64)
def get_holidays_for_year(year: int) -> tuple[tuple[date, str], ...]:
    """根据声明式规则动态推算任意年份的全部节日（同日双节自动合并，按日期升序返回）"""
    by_date: dict[date, list[str]] = {}

    def _add(d: date | None, name: str) -> None:
        if d is None or d.year != year:
            return
        names = by_date.setdefault(d, [])
        if name not in names:
            names.append(name)

    for name, kind, spec in FESTIVAL_RULES:
        if kind == "solar":
            m, d_num = spec  # type: ignore[misc]
            _add(date(year, m, d_num), name)
        elif kind == "nth_weekday":
            m, wd, nth = spec  # type: ignore[misc]
            _add(_nth_weekday_of_month(year, m, wd, nth), name)
        elif kind == "solar_term":
            deg, approx_m, approx_d = spec  # type: ignore[misc]
            _add(solar_term_date_beijing(year, deg, approx_m, approx_d), name)
        elif kind == "lunar_eve":
            for ly in (year, year + 1):
                cny = lunar_to_solar(ly, 1, 1)
                if cny is not None:
                    _add(cny - timedelta(days=1), name)
        elif kind == "lunar":
            lm, ld = spec  # type: ignore[misc]
            for ly in (year - 1, year):
                _add(lunar_to_solar(ly, lm, ld), name)

    return tuple((d, " / ".join(names)) for d, names in sorted(by_date.items()))


def get_upcoming_holidays(
    today: date | None = None,
    limit: int = 3,
) -> list[tuple[str, int, str]]:
    """零网络延迟的 1900–2100 规则化全节日推算，返回接下来最多 limit 个 (节日名, 剩余天数, YYYY-MM-DD)"""
    now = today or datetime.now(TIMEZONE).date()
    want = max(1, int(limit))
    results: list[tuple[str, int, str]] = []
    for yr in (now.year, now.year + 1, now.year + 2):
        for h_date, name in get_holidays_for_year(yr):
            if h_date >= now:
                results.append((name, (h_date - now).days, h_date.strftime("%Y-%m-%d")))
                if len(results) >= want:
                    return results
    if not results:
        next_new_year = date(now.year + 1, 1, 1)
        results.append(("元旦", (next_new_year - now).days, next_new_year.strftime("%Y-%m-%d")))
    return results


def get_next_holiday(today: date | None = None) -> tuple[str, int, str]:
    """返回最近 1 个节假 (节日名, 剩余天数, YYYY-MM-DD)"""
    return get_upcoming_holidays(today=today, limit=1)[0]


def format_holiday_countdown(days: int) -> str:
    """以轻松自然的天数形式格式化节假倒数（今天 / 还有 X 天），避免小时级倒计时的紧迫感"""
    if days <= 0:
        return "今天"
    return f"还有 {days} 天"


def _extract_target_time_bounds(time_range: str) -> tuple[str, str]:
    tr = (time_range or "").strip()
    if not tr:
        return "", ""
    if "-" in tr:
        s_part, e_part = tr.split("-", 1)
        return s_part.strip(), e_part.strip()
    return tr, ""


def _extract_target_start_time(time_range: str) -> str:
    return _extract_target_time_bounds(time_range)[0]


def format_target_countdown(
    target_date: str,
    time_range: str = "",
    now: datetime | None = None,
    compact: bool = False,
) -> str:
    """将日程距离开始的剩余间隔格式化为精确倒计时（默认「7天16小时」，compact=True 时输出等宽「 7d16h」）"""
    cur_now = (now or datetime.now(TIMEZONE)).astimezone(TIMEZONE)
    try:
        y, m, d = (int(p) for p in target_date.split("-"))
        t_date = date(y, m, d)
    except Exception:
        return ""

    def _fmt_future(secs: int, target_dt: datetime) -> str:
        if secs < 3600:
            mins_left = max(1, (secs + 59) // 60)
            return f"{mins_left}m" if compact else f"{mins_left}分钟"
        cur_min = cur_now.replace(second=0, microsecond=0)
        total_hours = int((target_dt - cur_min).total_seconds()) // 3600
        days_left, hours_left = divmod(total_hours, 24)
        if compact:
            if days_left > 0:
                return f"{days_left:2d}d{hours_left:2d}h"
            return f"{hours_left}h"
        if days_left > 0:
            return f"{days_left}天{hours_left}小时" if hours_left > 0 else f"{days_left}天"
        return f"{hours_left}小时"

    start_hm, end_hm = _extract_target_time_bounds(time_range)
    if start_hm:
        try:
            sh, sm = (int(p) for p in start_hm.split(":"))
            start_dt = datetime(y, m, d, sh, sm, tzinfo=TIMEZONE)
        except Exception:
            start_dt = None
        end_dt = None
        if end_hm:
            try:
                eh, em = (int(p) for p in end_hm.split(":"))
                end_dt = datetime(y, m, d, eh, em, tzinfo=TIMEZONE)
            except Exception:
                end_dt = None

        if start_dt is not None:
            if cur_now < start_dt:
                return _fmt_future(int((start_dt - cur_now).total_seconds()), start_dt)
            if end_dt is not None and cur_now < end_dt:
                return "进行中"
            if cur_now.date() == t_date:
                if compact:
                    return "已结束" if end_dt is not None else "已开始"
                return "今日已结束" if end_dt is not None else "已开始"
            return "已过期"

    if cur_now.date() == t_date:
        return "今天"
    target_midnight = datetime(y, m, d, 0, 0, tzinfo=TIMEZONE)
    if cur_now < target_midnight:
        return _fmt_future(int((target_midnight - cur_now).total_seconds()), target_midnight)
    return "已过期"


def _format_compact_target_dt(
    target_date: str,
    time_range: str = "",
    today: date | None = None,
) -> str:
    """紧凑单行日期时间（同年 MM-DD [HH:MM]，跨年 YY-MM-DD [HH:MM]，仅展示开始时间以适配 TG 宽度）"""
    base = target_date
    if len(target_date) == 10 and target_date[4] == "-":
        ref_today = today or datetime.now(TIMEZONE).date()
        try:
            t_year = int(target_date[:4])
        except ValueError:
            t_year = ref_today.year
        base = target_date[5:] if t_year == ref_today.year else target_date[2:]
    start_hm = _extract_target_start_time(time_range)
    return f"{base} {start_hm}" if start_hm else base


def _format_target_datetime_label(
    target_date: str,
    days: int | None = None,
    time_range: str = "",
    short: bool = True,
    today: date | None = None,
) -> str:
    """组合日程日期与可选 24 小时制时间段（同年 12-23 15:05-16:40，跨年保留 2027-01-04 15:10-16:45）"""
    if short and days is not None:
        base = _format_short_date(target_date, days, today=today)
    else:
        base = target_date
    tr = (time_range or "").strip()
    return f"{base} {tr}" if tr else base


def _format_target_title_with_remark(title: str, remark: str = "", bold_title: bool = True) -> str:
    """统一格式化日程标题与可选备注（空格分隔，HTML 转义安全）"""
    t_esc = html.escape(title)
    t_html = f"<b>{t_esc}</b>" if bold_title else t_esc
    rm = (remark or "").strip()
    return f"{t_html} {html.escape(rm)}" if rm else t_html


def format_target_elapsed(
    target_date: str,
    time_range: str = "",
    now: datetime | None = None,
    compact: bool = True,
) -> str:
    """将已过期日程距结束已经过的时间格式化为等宽「 3d 5h前」/「13h前」/「25m前」"""
    cur_now = (now or datetime.now(TIMEZONE)).astimezone(TIMEZONE)
    try:
        y, m, d = (int(p) for p in target_date.split("-"))
        t_date = date(y, m, d)
    except Exception:
        return ""

    start_hm, end_hm = _extract_target_time_bounds(time_range)
    ref_dt: datetime | None = None
    anchor_hm = end_hm or start_hm
    if anchor_hm:
        try:
            ah, am = (int(p) for p in anchor_hm.split(":"))
            ref_dt = datetime(y, m, d, ah, am, tzinfo=TIMEZONE)
        except Exception:
            ref_dt = None
    if ref_dt is None:
        next_day = t_date + timedelta(days=1)
        ref_dt = datetime(next_day.year, next_day.month, next_day.day, 0, 0, tzinfo=TIMEZONE)

    if cur_now <= ref_dt:
        return "刚刚"

    secs = int((cur_now - ref_dt).total_seconds())
    if secs < 3600:
        mins = max(1, secs // 60)
        return f"{mins}m前" if compact else f"{mins}分钟前"
    cur_min = cur_now.replace(second=0, microsecond=0)
    total_hours = max(1, int((cur_min - ref_dt).total_seconds()) // 3600)
    days_ago, hours_ago = divmod(total_hours, 24)
    if compact:
        if days_ago > 0:
            return f"{days_ago:2d}d{hours_ago:2d}h前"
        return f"{hours_ago}h前"
    if days_ago > 0:
        return f"{days_ago}天{hours_ago}小时前" if hours_ago > 0 else f"{days_ago}天前"
    return f"{hours_ago}小时前"


def get_upcoming_targets(
    today: date | None = None,
    now: datetime | None = None,
) -> list[dict]:
    """返回按日期与开始时间排序的今天及未来日程列表（过期日程永久归档保留，不自动删除）"""
    if now is not None:
        ref_now = now.astimezone(TIMEZONE)
        ref_today = today or ref_now.date()
    elif today is not None:
        cur_dt = datetime.now(TIMEZONE)
        ref_today = today
        ref_now = cur_dt if today == cur_dt.date() else datetime(
            today.year, today.month, today.day, 0, 0, tzinfo=TIMEZONE
        )
    else:
        ref_now = datetime.now(TIMEZONE)
        ref_today = ref_now.date()

    today_str = ref_today.strftime("%Y-%m-%d")
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, title, target_date, COALESCE(time_range, '') AS time_range, "
            "COALESCE(remark, '') AS remark "
            "FROM countdown_targets WHERE target_date >= ? ORDER BY target_date ASC, id ASC",
            (today_str,),
        ).fetchall()

    upcoming: list[dict] = []
    for r in rows:
        try:
            t_date = datetime.strptime(r["target_date"], "%Y-%m-%d").date()
        except ValueError:
            continue
        diff = (t_date - ref_today).days
        if diff >= 0:
            tr = (r["time_range"] or "").strip()
            rm = (r["remark"] or "").strip()
            upcoming.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "target_date": r["target_date"],
                    "time_range": tr,
                    "start_time": _extract_target_start_time(tr),
                    "remark": rm,
                    "days": diff,
                    "countdown": format_target_countdown(r["target_date"], tr, now=ref_now),
                }
            )
    upcoming.sort(
        key=lambda item: (
            item["target_date"],
            1 if not item["start_time"] else 0,
            item["start_time"],
            item["id"],
        )
    )
    return upcoming


def get_past_targets(
    today: date | None = None,
    now: datetime | None = None,
) -> list[dict]:
    """返回全部已过期历史日程（按日期与时间倒序，最近结束排最前，附带已过时长）"""
    if now is not None:
        ref_now = now.astimezone(TIMEZONE)
        ref_today = today or ref_now.date()
    elif today is not None:
        cur_dt = datetime.now(TIMEZONE)
        ref_today = today
        ref_now = cur_dt if today == cur_dt.date() else datetime(
            today.year, today.month, today.day, 0, 0, tzinfo=TIMEZONE
        )
    else:
        ref_now = datetime.now(TIMEZONE)
        ref_today = ref_now.date()

    today_str = ref_today.strftime("%Y-%m-%d")
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, title, target_date, COALESCE(time_range, '') AS time_range, "
            "COALESCE(remark, '') AS remark "
            "FROM countdown_targets WHERE target_date < ? ORDER BY target_date DESC, id DESC",
            (today_str,),
        ).fetchall()

    past: list[dict] = []
    for r in rows:
        try:
            t_date = datetime.strptime(r["target_date"], "%Y-%m-%d").date()
        except ValueError:
            continue
        diff = (ref_today - t_date).days
        if diff > 0:
            tr = (r["time_range"] or "").strip()
            rm = (r["remark"] or "").strip()
            past.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "target_date": r["target_date"],
                    "time_range": tr,
                    "start_time": _extract_target_start_time(tr),
                    "remark": rm,
                    "days_ago": diff,
                    "elapsed": format_target_elapsed(r["target_date"], tr, now=ref_now, compact=True),
                }
            )
    past.sort(
        key=lambda item: (
            item["target_date"],
            item["start_time"] or "99:99",
            item["id"],
        ),
        reverse=True,
    )
    return past


def count_past_targets(today: date | None = None) -> int:
    ref_today = today or datetime.now(TIMEZONE).date()
    with get_db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM countdown_targets WHERE target_date < ?",
            (ref_today.strftime("%Y-%m-%d"),),
        ).fetchone()
    return int(row["c"]) if row else 0


def parse_target_date(date_str: str, today: date | None = None) -> tuple[str | None, str | None]:
    now = today or datetime.now(TIMEZONE).date()
    raw = (date_str or "").strip()
    if re.fullmatch(r"\d{8}", raw):
        try:
            y, m, d = int(raw[:4]), int(raw[4:6]), int(raw[6:8])
            return date(y, m, d).strftime("%Y-%m-%d"), None
        except ValueError as exc:
            return None, f"日期解析失败：{exc}"

    s = (
        raw.replace("年", "-")
        .replace("月", "-")
        .replace("日", "")
        .replace("号", "")
        .replace(".", "-")
        .replace("/", "-")
        .strip()
    )
    parts = [p for p in s.split("-") if p]
    try:
        if len(parts) == 3:
            if len(parts[0]) == 2 and parts[0].isdigit():
                y = 2000 + int(parts[0])
            elif len(parts[0]) == 4 and parts[0].isdigit():
                y = int(parts[0])
            else:
                return None, "年份格式不支持，请使用如 2027-01-04、20270104 或 27-01-04"
            m, d = int(parts[1]), int(parts[2])
        elif len(parts) == 2:
            m, d = int(parts[0]), int(parts[1])
            target_this_year = date(now.year, m, d)
            y = now.year + 1 if target_this_year < now else now.year
        else:
            return None, "日期格式不支持，请使用如 2027-01-04、20270104、27-01-04 或 12-23"
        target_date = date(y, m, d)
        return target_date.strftime("%Y-%m-%d"), None
    except ValueError as exc:
        return None, f"日期解析失败：{exc}"


_TARGET_TIME_LOOKALIKE_RE = re.compile(
    r"^\d{1,2}[:：]\d{1,2}(?:\s*(?:[-~–—]|至|到)\s*\d{1,2}[:：]\d{1,2})?$"
)
_TARGET_TIME_STRICT_RE = re.compile(
    r"^([01]?\d|2[0-3]):([0-5]\d)(?:\s*(?:[-~–—]|至|到)\s*([01]?\d|2[0-3]):([0-5]\d))?$"
)


def parse_target_time_range(token: str) -> tuple[str | None, str | None]:
    """解析 24 小时制时间或时间段（如 15:05 / 15:05-16:40）；非法 24h 格式返回错误信息"""
    raw = (token or "").strip().replace("：", ":")
    m = _TARGET_TIME_STRICT_RE.fullmatch(raw)
    if not m:
        return None, (
            "时间格式无效，请使用 24 小时制（例如 15:05 或 15:05-16:40，小时 00-23，分钟 00-59）。"
        )
    sh, sm = int(m.group(1)), int(m.group(2))
    start_str = f"{sh:02d}:{sm:02d}"
    if m.group(3) is None or m.group(4) is None:
        return start_str, None
    eh, em = int(m.group(3)), int(m.group(4))
    if (eh * 60 + em) <= (sh * 60 + sm):
        return None, "结束时间必须晚于开始时间（例如 15:05-16:40）。"
    return f"{start_str}-{eh:02d}:{em:02d}", None


def parse_target_submission(
    raw_body: str, today: date | None = None
) -> tuple[str | None, str, str, str, str | None]:
    """统一解析日程输入：<日期> [HH:MM | HH:MM-HH:MM] <事项名称> [备注]（支持 | 显式分隔备注）"""
    cleaned = (raw_body or "").strip()
    if cleaned.lower().startswith("/target"):
        cmd_parts = cleaned.split(None, 1)
        cleaned = cmd_parts[1].strip() if len(cmd_parts) > 1 else ""

    parts = cleaned.split(None, 1)
    if len(parts) < 2 or not parts[1].strip():
        return (
            None,
            "",
            "",
            "",
            "请按「日期 [时间] 事项名称 [备注]」格式输入，例如：2026-12-23 15:05-16:40 线性代数 教学2B305",
        )
    date_token, rest = parts[0].strip(), parts[1].strip()
    target_date, err = parse_target_date(date_token, today=today)
    if err or not target_date:
        return None, "", "", "", err or "日期格式无效"

    rest_parts = rest.split(None, 1)
    maybe_time = rest_parts[0].strip().replace("：", ":")
    time_range = ""
    body = rest
    if _TARGET_TIME_LOOKALIKE_RE.fullmatch(maybe_time):
        parsed_tr, t_err = parse_target_time_range(maybe_time)
        if t_err or not parsed_tr:
            return None, "", "", "", t_err or "时间格式无效"
        time_range = parsed_tr
        body = rest_parts[1].strip() if len(rest_parts) > 1 else ""

    if not body:
        return (
            None,
            "",
            "",
            "",
            "事项名称不能为空，请补充后重试（例如：2026-12-23 15:05-16:40 线性代数 教学2B305）。",
        )

    # 1A 规则：优先按显式 | / ｜ 切分备注；无分隔符且存在多个词时取最后一个空白段为备注
    pipe_match = re.search(r"[|｜]", body)
    if pipe_match:
        title = body[: pipe_match.start()].strip()
        remark = body[pipe_match.end() :].strip()
    else:
        split_body = body.rsplit(None, 1)
        if len(split_body) == 2:
            title, remark = split_body[0].strip(), split_body[1].strip()
        else:
            title, remark = body.strip(), ""

    if not title:
        return (
            None,
            "",
            "",
            "",
            "事项名称不能为空，请补充后重试（例如：2026-12-23 15:05-16:40 线性代数 教学2B305）。",
        )
    return target_date, time_range, title, remark, None


# ==================== 竞赛引擎（Codeforces + AtCoder + LeetCode）与 06:00 早报排版 ====================
WEEKDAY_CN = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
WEEKDAY_EN = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
ZENQUOTES_TODAY_URL = "https://zenquotes.io/api/today"
DUMMYJSON_QUOTE_URL = "https://dummyjson.com/quotes/random"
DEFAULT_MORNING_QUOTE = {"q": "Well begun is half done.", "a": "Aristotle"}


def _format_padded_day_badge(days: int) -> str:
    """等宽天数胶囊（今天 /  8天 / 19天），保证多行日程左侧绝对对齐"""
    if days <= 0:
        return "<code>今天</code>"
    if days < 100:
        return f"<code>{days:2d}天</code>"
    return f"<code>{days}天</code>"


def _format_short_date(
    target_date: str,
    days: int,
    today: date | None = None,
) -> str:
    """同自然年省略冗余年份（MM-DD），跨自然年或超一年保留完整 YYYY-MM-DD"""
    if len(target_date) == 10 and target_date[4] == "-":
        ref_today = today or datetime.now(TIMEZONE).date()
        try:
            t_year = int(target_date[:4])
        except ValueError:
            t_year = ref_today.year
        if t_year == ref_today.year and days < 365:
            return target_date[5:]
    return target_date


def is_valid_oj_handle(handle: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.\-]{1,40}", (handle or "").strip()))


def get_cf_handle() -> str:
    val = get_setting("cf_handle", None)
    if val is not None:
        return val.strip()
    return CODEFORCES_HANDLE


def set_cf_handle(handle: str) -> None:
    set_setting("cf_handle", (handle or "").strip())


def get_atcoder_handle() -> str:
    val = get_setting("atcoder_handle", None)
    if val is not None:
        return val.strip()
    return ATCODER_HANDLE


def set_atcoder_handle(handle: str) -> None:
    set_setting("atcoder_handle", (handle or "").strip())


def get_leetcode_handle() -> str:
    val = get_setting("leetcode_handle", None)
    if val is not None:
        return val.strip()
    return LEETCODE_HANDLE


def is_leetcode_explicitly_unbound() -> bool:
    """区分从未配置过（None）与用户主动 /lc off 解绑（空字符串）"""
    val = get_setting("leetcode_handle", None)
    return val is not None and val.strip() == ""


def set_leetcode_handle(handle: str) -> None:
    set_setting("leetcode_handle", (handle or "").strip())


def format_countdown_exact(seconds: float) -> str:
    """紧凑精确到秒倒计时（手机端严格单行不折行）"""
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}天 {hours:02d}:{minutes:02d}:{secs:02d}"
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    if minutes > 0:
        return f"{minutes}分{secs:02d}秒"
    return f"{secs}秒"


def cf_tier_short(rank: str, rating: int = 0) -> str:
    if rating <= 0:
        return "Unrated"
    r_low = (rank or "").strip().lower()
    mapping = {
        "newbie": "灰名",
        "pupil": "绿名",
        "specialist": "青名",
        "expert": "蓝名",
        "candidate master": "紫名",
        "master": "橙名",
        "international master": "橙名",
        "grandmaster": "红名",
        "international grandmaster": "红名",
        "legendary grandmaster": "黑红名",
    }
    if r_low in mapping:
        return mapping[r_low]
    if rating < 1200:
        return "灰名"
    if rating < 1400:
        return "绿名"
    if rating < 1600:
        return "青名"
    if rating < 1900:
        return "蓝名"
    if rating < 2100:
        return "紫名"
    if rating < 2400:
        return "橙名"
    return "红名"


def cf_rank_label_cn(rank: str, rating: int = 0) -> str:
    if rating <= 0:
        return "Unrated"
    r_low = (rank or "").strip().lower()
    mapping = {
        "newbie": "Newbie · 灰名",
        "pupil": "Pupil · 绿名",
        "specialist": "Specialist · 青名",
        "expert": "Expert · 蓝名",
        "candidate master": "Candidate Master · 紫名",
        "master": "Master · 橙名",
        "international master": "International Master · 橙名",
        "grandmaster": "Grandmaster · 红名",
        "international grandmaster": "International GM · 红名",
        "legendary grandmaster": "Legendary GM · 黑红名",
    }
    if r_low in mapping:
        return mapping[r_low]
    return cf_tier_short(rank, rating)


def atcoder_rating_tier(rating: int) -> str:
    if rating <= 0:
        return "Unrated"
    if rating < 400:
        return "灰名"
    if rating < 800:
        return "棕名"
    if rating < 1200:
        return "绿名"
    if rating < 1600:
        return "青名"
    if rating < 2000:
        return "蓝名"
    if rating < 2400:
        return "黄名"
    if rating < 2800:
        return "橙名"
    return "红名"


def classify_cf_contest(name: str, user_rating: int = 0) -> tuple[str, bool]:
    """根据赛制与用户当前分数，返回 (极简标签, 是否推荐计分参赛)"""
    low = (name or "").lower()
    if "div. 4" in low or "div.4" in low:
        if user_rating <= 0 or user_rating < 1400:
            return "推荐", True
        return "非计分", False
    if "div. 3" in low or "div.3" in low:
        if user_rating <= 0 or user_rating < 1600:
            return "推荐", True
        return "非计分", False
    if "div. 1 + div. 2" in low or "div.1 + div.2" in low or "global round" in low:
        return "全员", True
    if "educational" in low:
        if user_rating <= 0 or user_rating < 2100:
            return "推荐", True
        return "练习", False
    if "div. 2" in low or "div.2" in low:
        if user_rating <= 0 or user_rating < 1900:
            return "推荐", True
        return "非计分", False
    if "div. 1" in low or "div.1" in low:
        if user_rating >= 1900:
            return "计分", True
        return "高段", False
    if "kotlin" in low or "april" in low:
        return "趣味", False
    return "公开", True


def _shorten_cf_contest_name(name: str) -> str:
    s = " ".join((name or "").split())
    s = re.sub(r"^Educational Codeforces Round\s+(\d+)\b", r"Edu CF #\1", s)
    s = re.sub(r"^Codeforces Global Round\s+(\d+)\b", r"CF Global #\1", s)
    s = re.sub(r"^Codeforces Round\s+(\d+)\b", r"CF #\1", s)
    s = re.sub(r"^Codeforces Round\b", "CF Round", s)
    s = s.replace("(Rated for Div. 2)", "(Div.2)")
    s = s.replace("Div. 1 + Div. 2", "Div.1+2")
    s = re.sub(r"Div\.\s+(\d)", r"Div.\1", s)
    if len(s) > 20:
        s = s[:19].rstrip() + "…"
    return s


async def fetch_cf_user_summary(
    handle: str,
    client: httpx.AsyncClient | None = None,
    now: datetime | None = None,
) -> dict:
    """并发拉取 Codeforces 用户资料、分数曲线与近 1000 条提交，计算昨日 AC 与连续刷题天数"""
    clean_handle = (handle or "").strip()
    if not clean_handle:
        return {"ok": False, "error": "未提供 Handle"}

    now = now or datetime.now(TIMEZONE)
    today_date = now.date()
    yesterday_date = today_date - timedelta(days=1)

    owns_client = client is None
    active_client = client or create_http_client()
    try:
        info_req = active_client.get(
            "https://codeforces.com/api/user.info",
            params={"handles": clean_handle},
            timeout=10.0,
        )
        rating_req = active_client.get(
            "https://codeforces.com/api/user.rating",
            params={"handle": clean_handle},
            timeout=10.0,
        )
        status_req = active_client.get(
            "https://codeforces.com/api/user.status",
            params={"handle": clean_handle, "from": 1, "count": 1000},
            timeout=12.0,
        )
        info_resp, rating_resp, status_resp = await asyncio.gather(
            info_req, rating_req, status_req, return_exceptions=True
        )
    finally:
        if owns_client:
            await active_client.aclose()

    if isinstance(info_resp, Exception):
        return {"ok": False, "error": f"Codeforces 接口请求失败：{info_resp}"}
    if info_resp.status_code == 400:
        try:
            comment = info_resp.json().get("comment", "未找到该用户")
        except Exception:
            comment = "未找到该用户"
        return {"ok": False, "error": comment}
    if info_resp.status_code != 200:
        return {"ok": False, "error": f"Codeforces 接口返回 HTTP {info_resp.status_code}"}

    try:
        info_payload = info_resp.json()
        if info_payload.get("status") != "OK" or not info_payload.get("result"):
            return {"ok": False, "error": info_payload.get("comment") or "未找到该 Codeforces 用户"}
        u = info_payload["result"][0]
    except Exception as exc:
        return {"ok": False, "error": f"解析 Codeforces 用户资料失败：{exc}"}

    canon_handle = u.get("handle") or clean_handle
    rating = int(u.get("rating", 0) or 0)
    max_rating = int(u.get("maxRating", 0) or 0)
    rank = (u.get("rank") or "").strip()

    last_delta: int | None = None
    contest_count = 0
    if not isinstance(rating_resp, Exception) and rating_resp.status_code == 200:
        try:
            r_payload = rating_resp.json()
            if r_payload.get("status") == "OK":
                r_list = r_payload.get("result") or []
                contest_count = len(r_list)
                if r_list:
                    last_r = r_list[-1]
                    last_delta = int(last_r.get("newRating", 0)) - int(last_r.get("oldRating", 0))
        except Exception:
            pass

    solved_keys: set[str] = set()
    yesterday_solved: set[str] = set()
    today_solved: set[str] = set()
    ok_dates: set[date] = set()

    if not isinstance(status_resp, Exception) and status_resp.status_code == 200:
        try:
            s_payload = status_resp.json()
            if s_payload.get("status") == "OK":
                for sub in s_payload.get("result") or []:
                    if sub.get("verdict") != "OK":
                        continue
                    prob = sub.get("problem") or {}
                    cid = prob.get("contestId")
                    p_idx = prob.get("index") or ""
                    p_key = f"{cid}-{p_idx}" if cid is not None else (prob.get("name") or "")
                    if p_key:
                        solved_keys.add(p_key)
                    cts = sub.get("creationTimeSeconds")
                    if cts:
                        sub_date = datetime.fromtimestamp(int(cts), tz=TIMEZONE).date()
                        ok_dates.add(sub_date)
                        if sub_date == yesterday_date and p_key:
                            yesterday_solved.add(p_key)
                        elif sub_date == today_date and p_key:
                            today_solved.add(p_key)
        except Exception:
            pass

    streak_days = 0
    cur_d: date | None = None
    if today_date in ok_dates:
        cur_d = today_date
    elif yesterday_date in ok_dates:
        cur_d = yesterday_date
    while cur_d is not None and cur_d in ok_dates:
        streak_days += 1
        cur_d -= timedelta(days=1)

    return {
        "ok": True,
        "handle": canon_handle,
        "rating": rating,
        "max_rating": max_rating,
        "rank": rank,
        "rank_cn": cf_rank_label_cn(rank, rating),
        "last_delta": last_delta,
        "contest_count": contest_count,
        "ac_yesterday": len(yesterday_solved),
        "ac_today": len(today_solved),
        "streak_days": streak_days,
        "total_ac": len(solved_keys),
        "solved_keys": solved_keys,
    }


async def fetch_cf_upcoming_contests(
    client: httpx.AsyncClient | None = None,
    user_rating: int = 0,
    bypass_cache: bool = False,
    now: datetime | None = None,
) -> list[dict]:
    """拉取 Codeforces 即将开始的官方比赛（带 5 分钟缓存，倒计时每次动态精确到秒）"""
    now = now or datetime.now(TIMEZONE)
    now_ts = now.timestamp()
    mono_now = time.monotonic()

    raw_list = _CF_CONTESTS_CACHE["data"]
    if (
        bypass_cache
        or raw_list is None
        or (mono_now - _CF_CONTESTS_CACHE["ts"]) >= CF_CONTESTS_CACHE_TTL_SECONDS
    ):
        owns_client = client is None
        active_client = client or create_http_client()
        try:
            resp = await active_client.get(
                "https://codeforces.com/api/contest.list",
                params={"gym": "false"},
                timeout=12.0,
            )
            if resp.status_code == 200:
                payload = resp.json()
                if payload.get("status") == "OK":
                    raw_list = [
                        c for c in (payload.get("result") or []) if c.get("phase") == "BEFORE"
                    ]
                    _CF_CONTESTS_CACHE["ts"] = mono_now
                    _CF_CONTESTS_CACHE["data"] = raw_list
        except Exception as exc:
            logger.warning("拉取 Codeforces 赛程失败: %s", exc)
        finally:
            if owns_client:
                await active_client.aclose()

    if not raw_list:
        return []

    contests: list[dict] = []
    for c in raw_list:
        start_ts = int(c.get("startTimeSeconds") or 0)
        if start_ts <= now_ts:
            continue
        cid = c.get("id")
        name = (c.get("name") or f"CF #{cid}").strip()
        tag, is_rec = classify_cf_contest(name, user_rating=user_rating)
        start_dt = datetime.fromtimestamp(start_ts, tz=SHANGHAI_TZ)
        contests.append(
            {
                "platform": "CF",
                "kind": "cf",
                "key": f"cf:{cid}",
                "id": str(cid),
                "name": name,
                "short_name": _shorten_cf_contest_name(name),
                "start_ts": start_ts,
                "start_dt": start_dt,
                "duration_sec": int(c.get("durationSeconds") or 7200),
                "seconds_left": max(0, int(start_ts - now_ts)),
                "url": f"https://codeforces.com/contest/{cid}",
                "tag": tag,
                "recommended": is_rec,
            }
        )
    contests.sort(key=lambda item: item["start_ts"])
    return contests


def parse_atcoder_upcoming_html(html_text: str, now: datetime | None = None) -> list[dict]:
    """解析 AtCoder 官网即将开始的比赛列表（#contest-table-upcoming）"""
    now = now or datetime.now(TIMEZONE)
    now_ts = now.timestamp()
    if not html_text:
        return []

    m_sec = re.search(
        r'id=["\']contest-table-upcoming["\']([\s\S]*?)</table>',
        html_text,
        re.IGNORECASE,
    )
    if not m_sec:
        return []

    block = m_sec.group(1)
    tbody_m = re.search(r"<tbody>([\s\S]*?)</tbody>", block, re.IGNORECASE)
    rows_html = tbody_m.group(1) if tbody_m else block

    contests: list[dict] = []
    seen_slugs: set[str] = set()
    for tr_m in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", rows_html, re.IGNORECASE):
        row = tr_m.group(1)
        time_m = re.search(
            r"<time[^>]*>\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}[+-]\d{4})\s*</time>",
            row,
            re.IGNORECASE,
        )
        link_m = re.search(
            r'<a\s+href="/contests/([A-Za-z0-9_\-]+)"[^>]*>([^<]+)</a>',
            row,
            re.IGNORECASE,
        )
        if not time_m or not link_m:
            continue

        slug = link_m.group(1).strip()
        if not slug or slug in seen_slugs:
            continue
        raw_name = html.unescape(link_m.group(2)).strip()
        try:
            start_dt = datetime.strptime(time_m.group(1).strip(), "%Y-%m-%d %H:%M:%S%z").astimezone(
                SHANGHAI_TZ
            )
        except ValueError:
            continue

        start_ts = int(start_dt.timestamp())
        if start_ts <= now_ts:
            continue

        seen_slugs.add(slug)
        slug_low = slug.lower()
        name_low = raw_name.lower()
        if slug_low.startswith("abc") or "beginner contest" in name_low:
            kind, tag, is_rec = "abc", "推荐", True
            short_name = f"AtCoder {slug.upper()}" if slug_low.startswith("abc") else raw_name
        elif slug_low.startswith("arc") or "regular contest" in name_low:
            kind, tag, is_rec = "arc", "进阶", True
            short_name = f"AtCoder {slug.upper()}" if slug_low.startswith("arc") else raw_name
        elif slug_low.startswith("agc") or "grand contest" in name_low:
            kind, tag, is_rec = "agc", "高段", False
            short_name = f"AtCoder {slug.upper()}" if slug_low.startswith("agc") else raw_name
        elif slug_low.startswith("ahc") or "heuristic" in name_low:
            kind, tag, is_rec = "ahc", "启发式", False
            short_name = f"AtCoder {slug.upper()}" if slug_low.startswith("ahc") else raw_name
        else:
            kind, tag, is_rec = "other", "公开", False
            short_name = raw_name[:25].rstrip() + "…" if len(raw_name) > 26 else raw_name

        dur_sec = 6000
        dur_m = re.search(r"<td[^>]*>\s*(\d{1,3}):(\d{2})\s*</td>", row)
        if dur_m:
            dur_sec = int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60

        contests.append(
            {
                "platform": "AtCoder",
                "kind": kind,
                "key": f"ac:{slug}",
                "id": slug,
                "name": raw_name,
                "short_name": short_name,
                "start_ts": start_ts,
                "start_dt": start_dt,
                "duration_sec": dur_sec,
                "seconds_left": max(0, int(start_ts - now_ts)),
                "url": f"https://atcoder.jp/contests/{slug}",
                "tag": tag,
                "recommended": is_rec,
            }
        )

    contests.sort(key=lambda item: item["start_ts"])
    return contests


async def fetch_atcoder_upcoming_contests(
    client: httpx.AsyncClient | None = None,
    bypass_cache: bool = False,
    now: datetime | None = None,
) -> list[dict]:
    """拉取 AtCoder 即将开始的比赛（带 15 分钟缓存，倒计时每次动态精确到秒）"""
    now = now or datetime.now(TIMEZONE)
    now_ts = now.timestamp()
    mono_now = time.monotonic()

    cached = _AC_CONTESTS_CACHE["data"]
    if (
        bypass_cache
        or cached is None
        or (mono_now - _AC_CONTESTS_CACHE["ts"]) >= AC_CONTESTS_CACHE_TTL_SECONDS
    ):
        owns_client = client is None
        active_client = client or create_http_client()
        try:
            resp = await active_client.get(
                "https://atcoder.jp/contests/",
                params={"lang": "en"},
                timeout=12.0,
            )
            if resp.status_code == 200:
                cached = parse_atcoder_upcoming_html(resp.text, now=now)
                _AC_CONTESTS_CACHE["ts"] = mono_now
                _AC_CONTESTS_CACHE["data"] = cached
        except Exception as exc:
            logger.warning("拉取 AtCoder 赛程失败: %s", exc)
        finally:
            if owns_client:
                await active_client.aclose()

    if not cached:
        return []

    refreshed: list[dict] = []
    for item in cached:
        if item["start_ts"] <= now_ts:
            continue
        copy_item = dict(item)
        copy_item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        refreshed.append(copy_item)
    return refreshed


async def fetch_atcoder_user_summary(
    handle: str,
    client: httpx.AsyncClient | None = None,
    verify_profile: bool = False,
) -> dict:
    """拉取 AtCoder 账号历史分数；绑定时开启 verify_profile 校验主页 200 防止输错"""
    clean_handle = (handle or "").strip()
    if not clean_handle:
        return {"ok": False, "error": "未提供 AtCoder Handle"}

    owns_client = client is None
    active_client = client or create_http_client()
    try:
        if verify_profile:
            prof_resp = await active_client.get(
                f"https://atcoder.jp/users/{clean_handle}",
                timeout=10.0,
            )
            if prof_resp.status_code == 404:
                return {"ok": False, "error": f"AtCoder 上不存在用户「{clean_handle}」"}
            if prof_resp.status_code != 200:
                return {"ok": False, "error": f"AtCoder 主页返回 HTTP {prof_resp.status_code}"}

        hist_resp = await active_client.get(
            f"https://atcoder.jp/users/{clean_handle}/history/json",
            timeout=10.0,
        )
        if hist_resp.status_code != 200:
            return {"ok": False, "error": f"AtCoder 历史接口返回 HTTP {hist_resp.status_code}"}
        history = hist_resp.json()
        if not isinstance(history, list):
            return {"ok": False, "error": "AtCoder 历史数据格式异常"}
    except Exception as exc:
        return {"ok": False, "error": f"AtCoder 接口请求失败：{exc}"}
    finally:
        if owns_client:
            await active_client.aclose()

    rated = [e for e in history if e.get("IsRated")]
    if rated:
        last_e = rated[-1]
        rating = int(last_e.get("NewRating", 0) or 0)
        max_rating = max(int(e.get("NewRating", 0) or 0) for e in rated)
        last_delta: int | None = rating - int(last_e.get("OldRating", 0) or 0)
    else:
        rating = 0
        max_rating = 0
        last_delta = None

    return {
        "ok": True,
        "handle": clean_handle,
        "rating": rating,
        "max_rating": max_rating,
        "tier": atcoder_rating_tier(rating),
        "last_delta": last_delta,
        "contest_count": len(rated),
    }


LEETCODE_GRAPHQL_URL = "https://leetcode.com/graphql/"
LEETCODE_USER_QUERY = """query getUserFull($username: String!) {
  matchedUser(username: $username) {
    username
    submitStatsGlobal {
      acSubmissionNum { difficulty count }
    }
    userCalendar {
      streak
      totalActiveDays
    }
  }
  userContestRanking(username: $username) {
    attendedContestsCount
    rating
    globalRanking
    topPercentage
    badge { name }
  }
  userContestRankingHistory(username: $username) {
    attended
    rating
  }
}"""
LEETCODE_CONTESTS_QUERY = """query {
  topTwoContests {
    title
    titleSlug
    startTime
    duration
  }
}"""


def _leetcode_headers(referer: str = "https://leetcode.com/") -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "User-Agent": DEFAULT_USER_AGENT,
        "Referer": referer,
        "Origin": "https://leetcode.com",
    }


def parse_leetcode_user_payload(payload: dict, fallback_handle: str = "") -> dict:
    """解析 LeetCode 国际站 (leetcode.com) GraphQL 用户数据"""
    data = (payload or {}).get("data") or {}
    matched = data.get("matchedUser")
    if not isinstance(matched, dict):
        return {"ok": False, "error": f"LeetCode 国际站不存在用户「{fallback_handle}」"}

    canon = (matched.get("username") or fallback_handle).strip()
    ac_nums = ((matched.get("submitStatsGlobal") or {}).get("acSubmissionNum")) or []
    counts: dict[str, int] = {}
    for row in ac_nums:
        if isinstance(row, dict) and row.get("difficulty"):
            counts[str(row["difficulty"]).strip().lower()] = int(row.get("count") or 0)
    easy = counts.get("easy", 0)
    medium = counts.get("medium", 0)
    hard = counts.get("hard", 0)
    total_ac = counts.get("all", easy + medium + hard)

    cal = matched.get("userCalendar") or {}
    streak_days = int(cal.get("streak") or 0)
    active_days = int(cal.get("totalActiveDays") or 0)

    ucr = data.get("userContestRanking") or {}
    contest_count = int(ucr.get("attendedContestsCount") or 0)
    raw_rating = ucr.get("rating")
    rating = round(float(raw_rating)) if (contest_count > 0 and raw_rating) else 0
    badge = ((ucr.get("badge") or {}).get("name") or "").strip()
    global_ranking = int(ucr.get("globalRanking") or 0)
    top_pct = ucr.get("topPercentage")

    hist_raw = data.get("userContestRankingHistory") or []
    attended_ratings = [
        float(h["rating"])
        for h in hist_raw
        if isinstance(h, dict) and h.get("attended") and h.get("rating") is not None
    ]
    if attended_ratings:
        max_rating = max(rating, *(round(r) for r in attended_ratings))
        if len(attended_ratings) >= 2:
            last_delta: int | None = round(attended_ratings[-1] - attended_ratings[-2])
        else:
            last_delta = round(attended_ratings[-1] - 1500.0)
    else:
        max_rating = rating
        last_delta = None

    return {
        "ok": True,
        "handle": canon,
        "rating": rating,
        "max_rating": max_rating,
        "badge": badge,
        "last_delta": last_delta,
        "contest_count": contest_count,
        "global_ranking": global_ranking,
        "top_pct": top_pct,
        "total_ac": total_ac,
        "easy": easy,
        "medium": medium,
        "hard": hard,
        "streak_days": streak_days,
        "active_days": active_days,
    }


async def fetch_leetcode_user_summary(
    handle: str,
    client: httpx.AsyncClient | None = None,
) -> dict:
    """拉取 LeetCode 国际站个人刷题进度、连续打卡与周赛分数"""
    clean_handle = (handle or "").strip()
    if not clean_handle:
        return {"ok": False, "error": "未提供 LeetCode 用户名"}

    owns_client = client is None
    active_client = client or create_http_client()
    try:
        resp = await active_client.post(
            LEETCODE_GRAPHQL_URL,
            json={"query": LEETCODE_USER_QUERY, "variables": {"username": clean_handle}},
            headers=_leetcode_headers(f"https://leetcode.com/u/{clean_handle}/"),
            timeout=12.0,
        )
        if resp.status_code != 200:
            return {"ok": False, "error": f"LeetCode 接口返回 HTTP {resp.status_code}"}
        payload = resp.json()
    except Exception as exc:
        return {"ok": False, "error": f"LeetCode 接口请求失败：{exc}"}
    finally:
        if owns_client:
            await active_client.aclose()

    return parse_leetcode_user_payload(payload, fallback_handle=clean_handle)


def parse_leetcode_contests_payload(
    payload: dict,
    now: datetime | None = None,
) -> list[dict]:
    """解析 LeetCode 国际站即将开始的周赛 / 双周赛列表"""
    now = now or datetime.now(TIMEZONE)
    now_ts = now.timestamp()
    raw_list = ((payload or {}).get("data") or {}).get("topTwoContests") or []
    contests: list[dict] = []
    seen_slugs: set[str] = set()

    for c in raw_list:
        if not isinstance(c, dict):
            continue
        start_ts = int(c.get("startTime") or 0)
        if start_ts <= now_ts:
            continue
        slug = (c.get("titleSlug") or "").strip()
        if not slug or slug in seen_slugs:
            continue
        seen_slugs.add(slug)

        raw_title = (c.get("title") or slug).strip()
        m_bi = re.search(r"Biweekly\s+Contest\s+(\d+)", raw_title, re.IGNORECASE)
        m_wk = re.search(r"Weekly\s+Contest\s+(\d+)", raw_title, re.IGNORECASE)
        if m_bi:
            kind = "lc_biweekly"
            short_name = f"LC 双周赛 #{m_bi.group(1)}"
            tag = "推荐"
        elif m_wk:
            kind = "lc_weekly"
            short_name = f"LC 周赛 #{m_wk.group(1)}"
            tag = "推荐"
        else:
            kind = "lc_other"
            short_name = _short_label(f"LC {raw_title}", 24)
            tag = "公开"

        start_dt = datetime.fromtimestamp(start_ts, tz=SHANGHAI_TZ)
        contests.append(
            {
                "platform": "LeetCode",
                "kind": kind,
                "key": f"lc:{slug}",
                "id": slug,
                "name": raw_title,
                "short_name": short_name,
                "start_ts": start_ts,
                "start_dt": start_dt,
                "duration_sec": int(c.get("duration") or 5400),
                "seconds_left": max(0, int(start_ts - now_ts)),
                "url": f"https://leetcode.com/contest/{slug}/",
                "tag": tag,
                "recommended": True,
            }
        )

    contests.sort(key=lambda item: item["start_ts"])
    return contests


async def fetch_leetcode_upcoming_contests(
    client: httpx.AsyncClient | None = None,
    bypass_cache: bool = False,
    now: datetime | None = None,
) -> list[dict]:
    """拉取 LeetCode 即将开始的周赛 / 双周赛（15 分钟缓存，倒计时每次精确到秒）"""
    now = now or datetime.now(TIMEZONE)
    now_ts = now.timestamp()
    mono_now = time.monotonic()

    cached = _LC_CONTESTS_CACHE["data"]
    if (
        bypass_cache
        or cached is None
        or (mono_now - _LC_CONTESTS_CACHE["ts"]) >= LC_CONTESTS_CACHE_TTL_SECONDS
    ):
        owns_client = client is None
        active_client = client or create_http_client()
        try:
            resp = await active_client.post(
                LEETCODE_GRAPHQL_URL,
                json={"query": LEETCODE_CONTESTS_QUERY},
                headers=_leetcode_headers("https://leetcode.com/contest/"),
                timeout=12.0,
            )
            if resp.status_code == 200:
                cached = parse_leetcode_contests_payload(resp.json(), now=now)
                _LC_CONTESTS_CACHE["ts"] = mono_now
                _LC_CONTESTS_CACHE["data"] = cached
        except Exception as exc:
            logger.warning("拉取 LeetCode 赛程失败: %s", exc)
        finally:
            if owns_client:
                await active_client.aclose()

    if not cached:
        return []

    refreshed: list[dict] = []
    for item in cached:
        if item["start_ts"] <= now_ts:
            continue
        copy_item = dict(item)
        copy_item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        refreshed.append(copy_item)
    return refreshed


def select_morning_featured_contests(
    cf_contests: list[dict],
    ac_contests: list[dict],
    lc_contests: list[dict] | None = None,
) -> list[dict]:
    """精选早报最紧迫的 3 场比赛：最近 1 场推荐 CF + 最近 1 场 AtCoder（ABC 优先）+ 最近 1 场 LeetCode"""
    picked: list[dict] = []
    if cf_contests:
        cf_rec = next((c for c in cf_contests if c.get("recommended")), None)
        picked.append(cf_rec or cf_contests[0])
    if ac_contests:
        ac_abc = next((c for c in ac_contests if c.get("kind") == "abc"), None)
        ac_algo = next((c for c in ac_contests if c.get("kind") in ("abc", "arc", "agc")), None)
        picked.append(ac_abc or ac_algo or ac_contests[0])
    if lc_contests:
        picked.append(lc_contests[0])
    picked.sort(key=lambda item: item["start_ts"])
    return picked


def parse_zenquotes_payload(payload: object) -> dict | None:
    """解析 ZenQuotes 返回，自动过滤限流占位文案"""
    if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
        return None
    item = payload[0]
    q = " ".join(str(item.get("q") or "").split())
    a = " ".join(str(item.get("a") or "").split())
    if not q or "zenquotes.io" in a.lower() or "too many requests" in q.lower():
        return None
    return {"q": q, "a": a or "Unknown"}


def parse_dummyjson_quote_payload(payload: object) -> dict | None:
    """解析 DummyJSON 兜底英文格言返回"""
    if not isinstance(payload, dict):
        return None
    q = " ".join(str(payload.get("quote") or "").split())
    a = " ".join(str(payload.get("author") or "").split())
    if not q:
        return None
    return {"q": q, "a": a or "Unknown"}


async def fetch_daily_english_quote(
    client: httpx.AsyncClient | None = None,
    today: date | None = None,
    force_refresh: bool = False,
) -> dict:
    """拉取当日纯英文格言（主源 ZenQuotes 今日格言 + DummyJSON 自动兜底，按天持久化防闪烁）"""
    today_iso = (today or datetime.now(TIMEZONE).date()).isoformat()
    if not force_refresh:
        saved_date = get_setting("daily_en_quote_date", "")
        saved_raw = get_setting("daily_en_quote_json", "")
        if saved_date == today_iso and saved_raw:
            try:
                obj = json.loads(saved_raw)
                if isinstance(obj, dict) and obj.get("q"):
                    return {"q": str(obj["q"]), "a": str(obj.get("a") or "")}
            except Exception:
                pass

    owns_client = client is None
    active_client = client or create_http_client()
    quote: dict | None = None
    try:
        try:
            resp = await active_client.get(ZENQUOTES_TODAY_URL, timeout=8.0)
            if resp.status_code == 200:
                quote = parse_zenquotes_payload(resp.json())
        except Exception as exc:
            logger.warning("拉取 ZenQuotes 今日格言失败，尝试兜底源: %s", exc)

        if quote is None:
            try:
                fb_resp = await active_client.get(DUMMYJSON_QUOTE_URL, timeout=8.0)
                if fb_resp.status_code == 200:
                    quote = parse_dummyjson_quote_payload(fb_resp.json())
            except Exception as exc:
                logger.warning("拉取 DummyJSON 兜底格言失败: %s", exc)
    finally:
        if owns_client:
            await active_client.aclose()

    if quote is not None:
        try:
            set_setting("daily_en_quote_date", today_iso)
            set_setting("daily_en_quote_json", json.dumps(quote, ensure_ascii=False))
        except Exception:
            pass
        return quote

    return dict(DEFAULT_MORNING_QUOTE)


def _format_lc_stat_lines(lc_summary: dict, show_handle: bool = False) -> list[str]:
    """格式化 LeetCode 战绩（正体数字 + 均匀留白，杜绝斜体数字黏连，手机端单行不折行）"""
    h_prefix = f"<code>{html.escape(lc_summary['handle'])}</code> · " if show_handle else ""
    l_rat = lc_summary.get("rating", 0)
    total_ac = lc_summary.get("total_ac", 0)
    easy = lc_summary.get("easy", 0)
    medium = lc_summary.get("medium", 0)
    hard = lc_summary.get("hard", 0)
    streak = lc_summary.get("streak_days", 0)

    lines: list[str] = []
    if l_rat > 0:
        badge = f" {html.escape(lc_summary['badge'])}" if lc_summary.get("badge") else ""
        delta = lc_summary.get("last_delta")
        d_str = f" {'+' if delta >= 0 else ''}{delta}" if delta is not None else ""
        lines.append(f"<code>LC</code>  {h_prefix}<b>{l_rat}</b>{badge}{d_str}")
        detail = f"{total_ac} 题 · 简 {easy} / 中 {medium} / 难 {hard}"
        if streak > 0 and total_ac < 100:
            detail += f" · 连 {streak} 天"
        lines.append(detail)
    else:
        if streak > 0 or show_handle or total_ac >= 100:
            streak_str = f" · 连 {streak} 天" if streak > 0 else ""
            lines.append(f"<code>LC</code>  {h_prefix}<b>{total_ac}</b> 题{streak_str}")
            lines.append(f"简 {easy} / 中 {medium} / 难 {hard}")
        else:
            lines.append(
                f"<code>LC</code>  <b>{total_ac}</b> 题 · 简 {easy} / 中 {medium} / 难 {hard}"
            )
    return lines


def build_morning_digest_card_html(
    now: datetime,
    holiday_info: tuple[str, int, str],
    upcoming_targets: list[dict],
    cf_handle: str,
    cf_summary: dict | None,
    ac_handle: str,
    ac_summary: dict | None,
    lc_handle: str = "",
    lc_summary: dict | None = None,
    featured_contests: list[dict] | None = None,
    daily_quote: dict | None = None,
    is_preview: bool = False,
    lc_explicitly_off: bool = False,
    upcoming_holidays: list[tuple[str, int, str]] | None = None,
) -> str:
    """
    06:00 晨报刊物正反节奏版（方案 C · 框 / 白 / 框，零冗余前缀，手机端严格单行）：
    - 顶栏：12.04 FRI
    - 卡片 1（框）：等宽对齐日程 + 细线分隔近期节假
    - 中段（白）：战绩（CF / AC / LC）与精确到秒赛程
    - 底部（框）：ZenQuotes 纯英文今日格言
    """
    wd_en = WEEKDAY_EN[now.weekday()]
    preview_badge = " <i>[预览]</i>" if is_preview else ""
    header_line = f"<code>{now.strftime('%m.%d')} {wd_en}</code>{preview_badge}"

    # 卡片 1：日程与节假（方案 B 极简真单行：左列等宽 7d16h + 空格分隔事项、备注与紧凑开始时间）
    holidays_list = upcoming_holidays if upcoming_holidays else [holiday_info]
    h_lines: list[str] = []
    for h_name, h_days, h_date in holidays_list:
        h_compact_dt = _format_compact_target_dt(h_date, "", today=now.date())
        h_cd = format_holiday_countdown(h_days)
        h_lines.append(
            f"<code>{html.escape(h_cd)}</code>  <b>{html.escape(h_name)}</b>  <i>{html.escape(h_compact_dt)}</i>"
        )

    if upcoming_targets:
        cal_lines = ["<b>日程</b>"]
        for t in upcoming_targets:
            dt_lbl = _format_compact_target_dt(
                t["target_date"], t.get("time_range", ""), today=now.date()
            )
            cd_lbl = format_target_countdown(
                t["target_date"], t.get("time_range", ""), now=now, compact=True
            )
            title_part = _format_target_title_with_remark(
                t["title"], t.get("remark", ""), bold_title=False
            )
            cal_lines.append(
                f"<code>{html.escape(cd_lbl)}</code>  {title_part}  <i>{html.escape(dt_lbl)}</i>"
            )
        cal_lines.append("──────────")
        cal_lines.extend(h_lines)
    else:
        cal_lines = ["<b>节假</b>", *h_lines]
    card_calendar = "<blockquote>" + "\n".join(cal_lines) + "</blockquote>"

    # 中段留白：战绩（2 字符等宽平台标齐平）
    stat_lines = ["<b>战绩</b>"]
    if cf_handle:
        if cf_summary and cf_summary.get("ok"):
            c_rat = cf_summary["rating"]
            ac_y = cf_summary.get("ac_yesterday", 0)
            streak = cf_summary.get("streak_days", 0)
            if c_rat > 0:
                tier = html.escape(cf_tier_short(cf_summary.get("rank", ""), c_rat))
                delta = cf_summary.get("last_delta")
                d_str = f" {'+' if delta >= 0 else ''}{delta}" if delta is not None else ""
                if streak > 0:
                    stat_lines.append(f"<code>CF</code>  <b>{c_rat}</b> {tier}{d_str}")
                    stat_lines.append(f"昨 {ac_y} 题 · 连刷 {streak} 天")
                else:
                    stat_lines.append(f"<code>CF</code>  <b>{c_rat}</b> {tier}{d_str} · 昨 {ac_y} 题")
            else:
                if streak > 0:
                    stat_lines.append(f"<code>CF</code>  <b>Unrated</b> · 昨 {ac_y} 题 / 连 {streak} 天")
                else:
                    stat_lines.append(f"<code>CF</code>  <b>Unrated</b> · 昨 {ac_y} 题")
        else:
            stat_lines.append("<code>CF</code>  <i>暂未响应</i>")

    if ac_handle:
        if ac_summary and ac_summary.get("ok"):
            a_rat = ac_summary["rating"]
            if a_rat > 0:
                delta = ac_summary.get("last_delta")
                d_str = f" {'+' if delta >= 0 else ''}{delta}" if delta is not None else ""
                stat_lines.append(f"<code>AC</code>  <b>{a_rat}</b> {html.escape(ac_summary['tier'])}{d_str}")
            else:
                stat_lines.append("<code>AC</code>  <b>Unrated</b>")
        else:
            stat_lines.append("<code>AC</code>  <i>暂未响应</i>")

    if lc_handle:
        if lc_summary and lc_summary.get("ok"):
            stat_lines.extend(_format_lc_stat_lines(lc_summary, show_handle=False))
        else:
            stat_lines.append("<code>LC</code>  <i>暂未响应</i>")
    elif not lc_explicitly_off and (cf_handle or ac_handle):
        stat_lines.append("<code>LC</code>  <i>未绑定 · /lc</i>")

    if not cf_handle and not ac_handle and not lc_handle:
        stat_lines.append("<i>未绑定 · /cf / /atcoder / /lc</i>")
    block_stats = "\n".join(stat_lines)

    # 中段留白：赛程（单行上海时间 + 最简链接，零标签零倒计时）
    sched_acm = ["<b>赛程</b>"]
    if featured_contests:
        for c in featured_contests[:3]:
            st_str = c["start_dt"].astimezone(SHANGHAI_TZ).strftime("%m-%d %H:%M")
            sched_acm.append(
                f'<code>{st_str}</code>  <a href="{c["url"]}">{html.escape(c["short_name"])}</a>'
            )
    else:
        sched_acm.append("<i>近期暂无公开赛</i>")
    block_contests = "\n".join(sched_acm)

    # 底部格言引用卡（ZenQuotes 纯英文）
    q_obj = daily_quote if (isinstance(daily_quote, dict) and daily_quote.get("q")) else DEFAULT_MORNING_QUOTE
    q_text = html.escape(str(q_obj["q"]).strip())
    q_author = html.escape(str(q_obj.get("a") or "").strip())
    if q_author:
        card_quote = f"<blockquote><i>{q_text}</i>\n\n— <b>{q_author}</b></blockquote>"
    else:
        card_quote = f"<blockquote><i>{q_text}</i></blockquote>"

    return "\n\n".join([header_line, card_calendar, block_stats, block_contests, card_quote])


async def build_morning_digest_payload(
    context: ContextTypes.DEFAULT_TYPE | None,
    is_preview: bool = False,
    bypass_contest_cache: bool = False,
) -> tuple[str, InlineKeyboardMarkup]:
    """并发聚合日程、节假、CF/AtCoder/LeetCode 战绩、精确到秒赛程与英文格言，返回 (HTML, 按钮键盘)"""
    now = datetime.now(TIMEZONE)
    http_client = get_http_client(context)
    cf_handle = get_cf_handle()
    ac_handle = get_atcoder_handle()
    lc_handle = get_leetcode_handle()

    cf_user_task = (
        fetch_cf_user_summary(cf_handle, client=http_client, now=now)
        if cf_handle
        else asyncio.sleep(0, result=None)
    )
    ac_user_task = (
        fetch_atcoder_user_summary(ac_handle, client=http_client)
        if ac_handle
        else asyncio.sleep(0, result=None)
    )
    lc_user_task = (
        fetch_leetcode_user_summary(lc_handle, client=http_client)
        if lc_handle
        else asyncio.sleep(0, result=None)
    )
    cf_contests_task = fetch_cf_upcoming_contests(
        client=http_client, user_rating=0, bypass_cache=bypass_contest_cache, now=now
    )
    ac_contests_task = fetch_atcoder_upcoming_contests(
        client=http_client, bypass_cache=bypass_contest_cache, now=now
    )
    lc_contests_task = fetch_leetcode_upcoming_contests(
        client=http_client, bypass_cache=bypass_contest_cache, now=now
    )
    quote_task = fetch_daily_english_quote(client=http_client, today=now.date())

    (
        cf_summary,
        ac_summary,
        lc_summary,
        cf_contests_raw,
        ac_contests,
        lc_contests,
        daily_quote,
    ) = await asyncio.gather(
        cf_user_task,
        ac_user_task,
        lc_user_task,
        cf_contests_task,
        ac_contests_task,
        lc_contests_task,
        quote_task,
    )

    user_cf_rating = cf_summary["rating"] if (cf_summary and cf_summary.get("ok")) else 0

    # 用用户真实分数重算 CF 比赛推荐标签与三平台精确到秒倒计时
    now_fresh = datetime.now(TIMEZONE)
    now_ts = now_fresh.timestamp()
    cf_contests: list[dict] = []
    for c in cf_contests_raw:
        if c["start_ts"] <= now_ts:
            continue
        item = dict(c)
        tag, is_rec = classify_cf_contest(item["name"], user_rating=user_cf_rating)
        item["tag"] = tag
        item["recommended"] = is_rec
        item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        cf_contests.append(item)

    ac_fresh: list[dict] = []
    for c in ac_contests:
        if c["start_ts"] <= now_ts:
            continue
        item = dict(c)
        item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        ac_fresh.append(item)

    lc_fresh: list[dict] = []
    for c in lc_contests:
        if c["start_ts"] <= now_ts:
            continue
        item = dict(c)
        item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        lc_fresh.append(item)

    featured = select_morning_featured_contests(cf_contests, ac_fresh, lc_fresh)

    upcoming_holidays = get_upcoming_holidays(now_fresh.date(), limit=3)
    card_html = build_morning_digest_card_html(
        now=now_fresh,
        holiday_info=upcoming_holidays[0],
        upcoming_targets=get_upcoming_targets(now=now_fresh),
        cf_handle=cf_handle,
        cf_summary=cf_summary,
        ac_handle=ac_handle,
        ac_summary=ac_summary,
        lc_handle=lc_handle,
        lc_summary=lc_summary,
        featured_contests=featured,
        daily_quote=daily_quote,
        is_preview=is_preview,
        lc_explicitly_off=is_leetcode_explicitly_unbound(),
        upcoming_holidays=upcoming_holidays,
    )

    pv_flag = 1 if is_preview else 0
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("刷新早报", callback_data=f"m:ref:{pv_flag}"),
                InlineKeyboardButton("完整赛程", callback_data="p:acm"),
            ],
            [InlineKeyboardButton("控制中心", callback_data="p:home")],
        ]
    )
    return card_html, kb


# ==================== 日常记录与每日定时邮件引擎 ====================
def extract_note_command_body(raw_text: str) -> str:
    """提取 /note 命令后的完整正文（保留用户多行换行、缩进与 Markdown 格式）"""
    text = raw_text or ""
    match = re.match(r"^/note(?:@[A-Za-z0-9_]+)?(?:[ \t]*\r?\n|[ \t]+|$)", text, flags=re.IGNORECASE)
    if not match:
        return text.strip("\r\n").rstrip()
    return text[match.end() :].strip("\r\n").rstrip()


def resolve_note_date_token(token: str, today: date | None = None) -> date | None:
    """解析日常记录日期参数：today/今日、yesterday/昨日、YYYY-MM-DD 或 MM-DD"""
    now_d = today or datetime.now(TIMEZONE).date()
    t = (token or "").strip().lower()
    if not t or t in ("today", "今日", "今天", "t"):
        return now_d
    if t in ("yesterday", "昨日", "昨天", "昨", "y"):
        return now_d - timedelta(days=1)

    norm = (
        t.replace("年", "-")
        .replace("月", "-")
        .replace("日", "")
        .replace(".", "-")
        .replace("/", "-")
        .strip("-")
    )
    parts = [p for p in norm.split("-") if p]
    try:
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        if len(parts) == 2:
            m, d = int(parts[0]), int(parts[1])
            cand = date(now_d.year, m, d)
            if cand > now_d:
                cand = date(now_d.year - 1, m, d)
            return cand
    except ValueError:
        return None
    return None


def mask_email_address(addr: str) -> str:
    """脱敏展示邮箱地址，避免在状态页完整暴露个人邮箱"""
    clean = (addr or "").strip()
    if "@" not in clean:
        return clean
    local, domain = clean.split("@", 1)
    if len(local) <= 1:
        masked_local = "*"
    elif len(local) == 2:
        masked_local = local[0] + "***"
    else:
        masked_local = f"{local[0]}***{local[-1]}"
    return f"{masked_local}@{domain}"


def _note_date_str(target_date: date | str | None = None) -> str:
    if target_date is None:
        return datetime.now(TIMEZONE).strftime("%Y-%m-%d")
    if isinstance(target_date, date):
        return target_date.strftime("%Y-%m-%d")
    return str(target_date).strip()


def add_daily_note(content: str, now: datetime | None = None) -> dict:
    """保存一条带北京时间时间戳的日常记录"""
    clean = (content or "").strip()
    if not clean:
        raise ValueError("日常记录内容不能为空")
    ts = now or datetime.now(TIMEZONE)
    d_str = ts.strftime("%Y-%m-%d")
    created_str = ts.strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO daily_notes (note_date, created_at, content) VALUES (?, ?, ?)",
            (d_str, created_str, clean),
        )
        note_id = cur.lastrowid
        day_count = conn.execute(
            "SELECT COUNT(*) FROM daily_notes WHERE note_date = ?", (d_str,)
        ).fetchone()[0]
    return {
        "id": note_id,
        "note_date": d_str,
        "created_at": created_str,
        "time_hm": created_str[11:16],
        "content": clean,
        "day_count": day_count,
    }


def list_daily_notes(target_date: date | str | None = None) -> list[dict]:
    """按时间升序返回指定日期的日常记录，并附加连续展示序号 1..N"""
    d_str = _note_date_str(target_date)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, note_date, created_at, content FROM daily_notes WHERE note_date = ? ORDER BY id ASC",
            (d_str,),
        ).fetchall()
    result: list[dict] = []
    for idx, r in enumerate(rows, 1):
        created = r["created_at"] or ""
        result.append(
            {
                "idx": idx,
                "id": r["id"],
                "note_date": r["note_date"],
                "created_at": created,
                "time_hm": created[11:16] if len(created) >= 16 else "",
                "content": r["content"],
            }
        )
    return result


def count_daily_notes(target_date: date | str | None = None) -> int:
    d_str = _note_date_str(target_date)
    with get_db() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM daily_notes WHERE note_date = ?", (d_str,)
        ).fetchone()[0]


def get_daily_mail_window(now: datetime | None = None) -> tuple[datetime, datetime]:
    """计算当日定时邮件对应的 24 小时统计窗口 [start, end)
    以当日 DAILY_MAIL_HOUR:DAILY_MAIL_MINUTE 为截止线（默认 [昨日 08:00:00, 今日 08:00:00)），
    完整覆盖昨日白天、昨晚以及今日凌晨（如 00:04）写下的所有记录，不漏发也不跨日重复。
    """
    cur = now or datetime.now(TIMEZONE)
    cutoff_end = cur.replace(
        hour=DAILY_MAIL_HOUR,
        minute=DAILY_MAIL_MINUTE,
        second=0,
        microsecond=0,
    )
    cutoff_start = cutoff_end - timedelta(days=1)
    return cutoff_start, cutoff_end


def get_next_daily_mail_window(now: datetime | None = None) -> tuple[datetime, datetime]:
    """计算下一封即将发出的定时邮件所对应的 24 小时统计窗口 [start, end)"""
    cur = now or datetime.now(TIMEZONE)
    win_start, win_end = get_daily_mail_window(cur)
    if cur < win_end:
        return win_start, win_end
    return win_end, win_end + timedelta(days=1)


def list_daily_notes_in_window(start_dt: datetime, end_dt: datetime) -> list[dict]:
    """按时间升序返回 [start_dt, end_dt) 时间窗口内的全部日常记录"""
    start_str = start_dt.strftime("%Y-%m-%d %H:%M:%S")
    end_str = end_dt.strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, note_date, created_at, content FROM daily_notes "
            "WHERE created_at >= ? AND created_at < ? ORDER BY created_at ASC, id ASC",
            (start_str, end_str),
        ).fetchall()
    result: list[dict] = []
    for idx, r in enumerate(rows, 1):
        created = r["created_at"] or ""
        result.append(
            {
                "idx": idx,
                "id": r["id"],
                "note_date": r["note_date"],
                "created_at": created,
                "time_hm": created[11:16] if len(created) >= 16 else "",
                "content": r["content"],
            }
        )
    return result


def count_daily_notes_in_window(start_dt: datetime, end_dt: datetime) -> int:
    start_str = start_dt.strftime("%Y-%m-%d %H:%M:%S")
    end_str = end_dt.strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM daily_notes WHERE created_at >= ? AND created_at < ?",
            (start_str, end_str),
        ).fetchone()[0]


def delete_daily_notes_by_indices(
    target_date: date | str, indices: list[int]
) -> tuple[list[dict], list[int]]:
    """按当日连续序号 1..N 删除指定日常记录"""
    notes = list_daily_notes(target_date)
    removed: list[dict] = []
    invalid: list[int] = []
    target_ids: list[int] = []
    seen: set[int] = set()
    for idx in indices:
        if 1 <= idx <= len(notes):
            item = notes[idx - 1]
            if item["id"] not in seen:
                seen.add(item["id"])
                target_ids.append(item["id"])
                removed.append(item)
        else:
            if idx not in invalid:
                invalid.append(idx)
    if target_ids:
        with get_db() as conn:
            placeholders = ",".join("?" for _ in target_ids)
            conn.execute(f"DELETE FROM daily_notes WHERE id IN ({placeholders})", target_ids)
    return removed, invalid


def clear_daily_notes(target_date: date | str) -> int:
    d_str = _note_date_str(target_date)
    with get_db() as conn:
        res = conn.execute("DELETE FROM daily_notes WHERE note_date = ?", (d_str,))
        return res.rowcount or 0


EMAIL_ADDR_RE = re.compile(r"^[^\s@<>\"',;]+@[^\s@<>\"',;]+\.[^\s@<>\"',;]{2,}$")


def is_valid_email_address(addr: str) -> bool:
    return bool(EMAIL_ADDR_RE.fullmatch((addr or "").strip()))


def parse_mail_recipients_input(raw: str) -> tuple[list[str], list[str]]:
    """解析用户输入的收件邮箱（支持单个或多个空格/逗号/分号分隔），返回 (合法列表, 非法列表)"""
    tokens = [t.strip() for t in re.split(r"[\s,;，；]+", raw or "") if t.strip()]
    valid: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        if is_valid_email_address(tok):
            low = tok.lower()
            if low not in seen:
                seen.add(low)
                valid.append(tok)
        else:
            invalid.append(tok)
    return valid, invalid


def get_mail_recipients() -> list[str]:
    val = get_setting("mail_to", None)
    raw = val if val is not None else MAIL_TO
    clean = (raw or "").replace(";", ",")
    return [addr.strip() for addr in clean.split(",") if addr.strip()]


def set_mail_recipients(recipients: list[str]) -> None:
    cleaned = [a.strip() for a in recipients if a and a.strip()]
    set_setting("mail_to", ", ".join(cleaned))


def get_active_mail_provider() -> str:
    """解析当前激活的发信驱动：smtp / resend / 空字符串"""
    pref = (MAIL_PROVIDER or "auto").strip().lower()
    has_smtp = bool(SMTP_HOST and SMTP_USER and SMTP_PASS)
    has_resend = bool(RESEND_API_KEY)
    if pref == "smtp":
        return "smtp" if has_smtp else ""
    if pref == "resend":
        return "resend" if has_resend else ""
    if has_smtp:
        return "smtp"
    if has_resend:
        return "resend"
    return ""


def is_daily_mail_schedule_enabled() -> bool:
    if DAILY_MAIL_ENABLED in ("0", "false", "no", "off"):
        return False
    return True


def get_effective_mail_from(provider: str) -> str:
    if MAIL_FROM:
        return MAIL_FROM
    if provider == "smtp":
        return SMTP_USER
    if provider == "resend":
        return "Daily Brief <onboarding@resend.dev>"
    return ""


def is_mail_configured() -> tuple[bool, str]:
    recipients = get_mail_recipients()
    if not recipients:
        return False, "尚未绑定收件邮箱（直接发送 /mail 你的邮箱地址 即可绑定）"
    for addr in recipients:
        if not is_valid_email_address(addr):
            return False, f"收件邮箱格式无效：{addr}"
    provider = get_active_mail_provider()
    if not provider:
        pref = (MAIL_PROVIDER or "auto").strip().lower()
        if pref == "resend":
            return False, "已指定 MAIL_PROVIDER=resend，但未填写 RESEND_API_KEY"
        if pref == "smtp":
            return False, "已指定 MAIL_PROVIDER=smtp，但 SMTP_HOST / SMTP_USER / SMTP_PASS 未填写完整"
        return False, "未配置发信通道（请在 .env 中配置 SMTP_* 或 RESEND_API_KEY）"
    if not get_effective_mail_from(provider):
        return False, "未配置发件地址 MAIL_FROM"
    return True, ""


_MD_INLINE_CODE_RE = re.compile(r"(``+)(.+?)\1|`([^`\n]+)`")
_MD_LINK_RE = re.compile(
    r"\[([^\]]+)\]\(((?:https?://|mailto:)[^\s()<>]+(?:\([^\s()<>]*\)[^\s()<>]*)*)\)"
)
_MD_AUTOLINK_RE = re.compile(r"(?<![A-Za-z0-9_])(https?://[^\s<>\"']+)")
_MD_BOLD_ITALIC_RE = re.compile(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*")
_MD_BOLD_STAR_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_MD_BOLD_UNDER_RE = re.compile(r"(?<![A-Za-z0-9_])__(?=\S)(.+?)(?<=\S)__(?![A-Za-z0-9_])")
_MD_STRIKE_RE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")
_MD_ITALIC_STAR_RE = re.compile(r"(?<!\*)\*(?=\S)([^*\n]+?)(?<=\S)\*(?!\*)")
_MD_ITALIC_UNDER_RE = re.compile(r"(?<![A-Za-z0-9_])_(?=\S)([^_\n]+?)(?<=\S)_(?![A-Za-z0-9_])")

_MD_FENCE_RE = re.compile(r"^\s*(```+|~~~+)(.*)$")
_MD_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*#*\s*$")
_MD_HR_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
_MD_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
_MD_TASK_RE = re.compile(r"^([ \t]*)[-*+]\s+\[([ xX]?)\](?!\()\s*(.+)$")
_MD_UL_RE = re.compile(r"^([ \t]*)[-*+]\s+(.+)$")
_MD_OL_RE = re.compile(r"^([ \t]*)(\d+)[.)]\s+(.+)$")
_MD_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")


def _apply_markdown_emphasis(escaped_text: str) -> str:
    """在已 HTML 转义且占位保护后的文本上渲染加粗、斜体与删除线"""
    s = _MD_BOLD_ITALIC_RE.sub(
        r'<strong style="font-weight:600;color:#1f1b17;"><em>\1</em></strong>', escaped_text
    )
    s = _MD_BOLD_STAR_RE.sub(r'<strong style="font-weight:600;color:#1f1b17;">\1</strong>', s)
    s = _MD_BOLD_UNDER_RE.sub(r'<strong style="font-weight:600;color:#1f1b17;">\1</strong>', s)
    s = _MD_STRIKE_RE.sub(r'<del style="color:#9a9085;">\1</del>', s)
    s = _MD_ITALIC_STAR_RE.sub(r"<em>\1</em>", s)
    s = _MD_ITALIC_UNDER_RE.sub(r"<em>\1</em>", s)
    return s


def _render_markdown_inline(text: str) -> str:
    """将单行内联 Markdown 安全渲染为邮件内联样式 HTML（严格转义原始 HTML，防 XSS）"""
    clean = (text or "").replace("\x00", "")
    stash: list[str] = []

    def _hold(snippet: str) -> str:
        idx = len(stash)
        stash.append(snippet)
        return f"\x00MD{idx}\x00"

    def _repl_code(m: re.Match) -> str:
        if m.group(1):
            code_txt = m.group(2)
            if len(code_txt) >= 2 and code_txt.startswith(" ") and code_txt.endswith(" "):
                code_txt = code_txt[1:-1]
        else:
            code_txt = m.group(3) or ""
        return _hold(
            '<code style="padding:1px 6px;border-radius:4px;background:#f4efe6;'
            'color:#8f3d24;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
            f'font-size:12.5px;">{html.escape(code_txt, quote=False)}</code>'
        )

    s = _MD_INLINE_CODE_RE.sub(_repl_code, clean)
    s = html.escape(s, quote=True)

    def _repl_link(m: re.Match) -> str:
        label_html = _apply_markdown_emphasis(m.group(1))
        url_escaped = m.group(2)
        return _hold(
            f'<a href="{url_escaped}" style="color:#a84a2d;text-decoration:underline;">'
            f"{label_html}</a>"
        )

    s = _MD_LINK_RE.sub(_repl_link, s)

    def _repl_autolink(m: re.Match) -> str:
        raw_url = m.group(1)
        trailing = ""
        while raw_url and raw_url[-1] in ".,;!?)]。，；！？）】":
            if raw_url[-1] == ")" and raw_url.count("(") >= raw_url.count(")"):
                break
            trailing = raw_url[-1] + trailing
            raw_url = raw_url[:-1]
        if not raw_url:
            return m.group(0)
        return (
            _hold(
                f'<a href="{raw_url}" style="color:#a84a2d;text-decoration:underline;'
                f'word-break:break-all;">{raw_url}</a>'
            )
            + trailing
        )

    s = _MD_AUTOLINK_RE.sub(_repl_autolink, s)
    s = _apply_markdown_emphasis(s)

    for idx in range(len(stash) - 1, -1, -1):
        s = s.replace(f"\x00MD{idx}\x00", stash[idx])
    return s


def _split_md_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _is_md_block_starter(lines: list[str], idx: int) -> bool:
    line = lines[idx]
    if not line.strip():
        return True
    if (
        _MD_FENCE_RE.match(line)
        or _MD_HEADING_RE.match(line)
        or _MD_HR_RE.match(line)
        or _MD_QUOTE_RE.match(line)
        or _MD_TASK_RE.match(line)
        or _MD_UL_RE.match(line)
        or _MD_OL_RE.match(line)
    ):
        return True
    if idx + 1 < len(lines) and "|" in line and _MD_TABLE_SEP_RE.match(lines[idx + 1]):
        return True
    return False


def render_note_markdown_html(raw: str, _depth: int = 0) -> str:
    """将日常记录中的 Markdown 渲染为邮件客户端兼容的内联样式 HTML（零外部依赖、零 Emoji、XSS 安全）"""
    text = (raw or "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    n = len(lines)
    i = 0
    blocks: list[str] = []

    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        is_first = len(blocks) == 0

        # 1. 围栏代码块 ``` / ~~~
        m_fence = _MD_FENCE_RE.match(line)
        if m_fence:
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            code_lines: list[str] = []
            i += 1
            while i < n:
                close_m = re.match(
                    rf"^\s*{re.escape(fence_char)}{{{fence_len},}}\s*$", lines[i]
                )
                if close_m:
                    i += 1
                    break
                code_lines.append(lines[i])
                i += 1
            mt = "0" if is_first else "8px"
            code_escaped = html.escape("\n".join(code_lines), quote=False)
            blocks.append(
                f'<pre style="margin:{mt} 0 0;padding:12px 14px;background:#faf8f4;'
                'border:1px solid #eae2d5;border-radius:8px;overflow-x:auto;'
                'font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
                'font-size:12.5px;line-height:1.6;color:#2a241e;white-space:pre-wrap;'
                f'word-break:break-word;"><code>{code_escaped}</code></pre>'
            )
            continue

        # 2. 标题 # .. ######
        m_head = _MD_HEADING_RE.match(line)
        if m_head:
            level = len(m_head.group(1))
            inner = _render_markdown_inline(m_head.group(2))
            mt = "0" if is_first else ("14px" if level <= 2 else "10px")
            if level == 1:
                style = (
                    f"margin:{mt} 0 6px;font-size:16.5px;font-weight:700;"
                    "color:#1f1b17;line-height:1.4;"
                )
            elif level == 2:
                style = (
                    f"margin:{mt} 0 6px;padding-bottom:4px;border-bottom:1px solid #efeae0;"
                    "font-size:15px;font-weight:700;color:#1f1b17;line-height:1.4;"
                )
            else:
                style = (
                    f"margin:{mt} 0 4px;font-size:14px;font-weight:600;"
                    "color:#463e36;line-height:1.45;"
                )
            blocks.append(f'<div style="{style}">{inner}</div>')
            i += 1
            continue

        # 3. 分割线 --- / *** / ___
        if _MD_HR_RE.match(line):
            mt = "0" if is_first else "12px"
            blocks.append(
                f'<div style="height:1px;background:#eae2d5;margin:{mt} 0 6px;"></div>'
            )
            i += 1
            continue

        # 4. 引用块 >
        if _MD_QUOTE_RE.match(line):
            q_lines: list[str] = []
            while i < n:
                mq = _MD_QUOTE_RE.match(lines[i])
                if not mq:
                    break
                q_lines.append(mq.group(1))
                i += 1
            mt = "0" if is_first else "10px"
            if _depth < 2:
                inner_q = render_note_markdown_html("\n".join(q_lines), _depth=_depth + 1)
            else:
                inner_q = "<br>".join(_render_markdown_inline(ql) for ql in q_lines)
            blocks.append(
                f'<div style="margin:{mt} 0 0;padding:8px 14px;border-left:3px solid #d5c8b6;'
                'background:#faf8f4;border-radius:0 6px 6px 0;color:#5c544b;font-size:13.5px;'
                f'line-height:1.68;">{inner_q}</div>'
            )
            continue

        # 5. Markdown 表格
        if i + 1 < n and "|" in line and _MD_TABLE_SEP_RE.match(lines[i + 1]):
            headers = _split_md_table_row(line)
            sep_cells = _split_md_table_row(lines[i + 1])
            aligns: list[str] = []
            for sc in sep_cells:
                if sc.startswith(":") and sc.endswith(":"):
                    aligns.append("center")
                elif sc.endswith(":"):
                    aligns.append("right")
                else:
                    aligns.append("left")
            i += 2
            body_rows: list[list[str]] = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                body_rows.append(_split_md_table_row(lines[i]))
                i += 1
            mt = "0" if is_first else "10px"
            col_count = max(len(headers), max((len(r) for r in body_rows), default=0))
            th_html = []
            for c_idx in range(col_count):
                al = aligns[c_idx] if c_idx < len(aligns) else "left"
                h_txt = _render_markdown_inline(headers[c_idx]) if c_idx < len(headers) else ""
                th_html.append(
                    f'<th style="padding:7px 10px;text-align:{al};background:#faf8f4;'
                    'border-bottom:1px solid #e8e1d5;font-weight:600;color:#5c544b;'
                    f'font-size:12.5px;">{h_txt}</th>'
                )
            tr_html = [f"<tr>{''.join(th_html)}</tr>"]
            for r_cells in body_rows:
                td_html = []
                for c_idx in range(col_count):
                    al = aligns[c_idx] if c_idx < len(aligns) else "left"
                    c_txt = (
                        _render_markdown_inline(r_cells[c_idx]) if c_idx < len(r_cells) else ""
                    )
                    td_html.append(
                        f'<td style="padding:7px 10px;text-align:{al};'
                        'border-top:1px solid #f0ebe2;color:#2a241e;font-size:13.5px;'
                        f'vertical-align:top;">{c_txt}</td>'
                    )
                tr_html.append(f"<tr>{''.join(td_html)}</tr>")
            blocks.append(
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                f'style="border-collapse:collapse;margin:{mt} 0 0;border:1px solid #e8e1d5;">'
                + "".join(tr_html)
                + "</table>"
            )
            continue

        # 6. 列表块（任务清单 - [ ] / - [] / - [x]、无序列表、有序列表）
        if _MD_TASK_RE.match(line) or _MD_UL_RE.match(line) or _MD_OL_RE.match(line):
            list_rows: list[str] = []
            while i < n:
                cur = lines[i]
                m_task = _MD_TASK_RE.match(cur)
                m_ul = None if m_task else _MD_UL_RE.match(cur)
                m_ol = None if (m_task or m_ul) else _MD_OL_RE.match(cur)
                if not (m_task or m_ul or m_ol):
                    break
                i += 1
                if m_task:
                    indent_str, mark_ch, body_txt = m_task.group(1), m_task.group(2), m_task.group(3)
                    item_kind = "task"
                    checked = mark_ch.lower() == "x"
                    marker_num = ""
                elif m_ul:
                    indent_str, body_txt = m_ul.group(1), m_ul.group(2)
                    item_kind = "ul"
                    checked = False
                    marker_num = ""
                else:
                    indent_str, marker_num, body_txt = m_ol.group(1), m_ol.group(2), m_ol.group(3)
                    item_kind = "ol"
                    checked = False

                # 吸收紧随其后的缩进续行
                cont_lines = [body_txt]
                while (
                    i < n
                    and lines[i].strip()
                    and (lines[i].startswith("  ") or lines[i].startswith("\t"))
                    and not _is_md_block_starter(lines, i)
                ):
                    cont_lines.append(lines[i].strip())
                    i += 1

                indent_lvl = min(len(indent_str.expandtabs(2)) // 2, 3)
                pad_left = indent_lvl * 16
                rendered_body = "<br>".join(_render_markdown_inline(cl) for cl in cont_lines)

                if item_kind == "task":
                    if checked:
                        box_html = (
                            '<span style="display:inline-block;width:11px;height:11px;'
                            'border:1.5px solid #6b6156;border-radius:3px;background:#6b6156;'
                            'line-height:11px;font-size:10px;">&nbsp;</span>'
                        )
                        txt_style = (
                            "vertical-align:top;padding:3px 0;font-size:14.5px;line-height:1.68;"
                            "color:#9a9085;text-decoration:line-through;word-break:break-word;"
                        )
                    else:
                        box_html = (
                            '<span style="display:inline-block;width:11px;height:11px;'
                            'border:1.5px solid #b5aa9d;border-radius:3px;background:#ffffff;'
                            'line-height:11px;font-size:10px;">&nbsp;</span>'
                        )
                        txt_style = (
                            "vertical-align:top;padding:3px 0;font-size:14.5px;line-height:1.68;"
                            "color:#2a241e;word-break:break-word;"
                        )
                    list_rows.append(
                        "<tr>"
                        f'<td style="width:{20 + pad_left}px;vertical-align:top;'
                        f'padding:6px 6px 2px {pad_left}px;white-space:nowrap;">{box_html}</td>'
                        f'<td style="{txt_style}">{rendered_body}</td>'
                        "</tr>"
                    )
                elif item_kind == "ul":
                    list_rows.append(
                        "<tr>"
                        f'<td style="width:{14 + pad_left}px;vertical-align:top;'
                        f'padding:3px 5px 3px {pad_left}px;color:#a89e92;font-size:14.5px;'
                        'line-height:1.68;white-space:nowrap;">&bull;</td>'
                        '<td style="vertical-align:top;padding:3px 0;font-size:14.5px;'
                        f'line-height:1.68;color:#2a241e;word-break:break-word;">{rendered_body}</td>'
                        "</tr>"
                    )
                else:
                    list_rows.append(
                        "<tr>"
                        f'<td style="width:{22 + pad_left}px;vertical-align:top;'
                        f'padding:3px 6px 3px {pad_left}px;'
                        'font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
                        f'font-size:12.5px;line-height:1.9;color:#8b8176;white-space:nowrap;">'
                        f"{html.escape(marker_num)}.</td>"
                        '<td style="vertical-align:top;padding:3px 0;font-size:14.5px;'
                        f'line-height:1.68;color:#2a241e;word-break:break-word;">{rendered_body}</td>'
                        "</tr>"
                    )

            mt = "0" if is_first else "6px"
            blocks.append(
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                f'style="border-collapse:collapse;margin:{mt} 0 0;">'
                + "".join(list_rows)
                + "</table>"
            )
            continue

        # 7. 普通段落（连续非块起始行合并为软换行）
        p_lines = [line]
        i += 1
        while i < n and not _is_md_block_starter(lines, i):
            p_lines.append(lines[i])
            i += 1
        mt = "0" if is_first else "8px"
        p_inner = "<br>".join(_render_markdown_inline(pl) for pl in p_lines)
        blocks.append(
            f'<div style="margin:{mt} 0 0;font-size:14.5px;line-height:1.72;'
            f'color:#2a241e;word-break:break-word;">{p_inner}</div>'
        )

    return "".join(blocks)


# ==================== Google 日历（私有 iCal / .ics）集成引擎 ====================
CALENDAR_MAX_BYTES = 5 * 1024 * 1024
CALENDAR_HTTP_TIMEOUT = 15.0
CALENDAR_EVENT_MAX_ITEMS = 20

_WINDOWS_TZ_MAP = {
    "china standard time": "Asia/Shanghai",
    "taipei standard time": "Asia/Taipei",
    "singapore standard time": "Asia/Singapore",
    "tokyo standard time": "Asia/Tokyo",
    "korea standard time": "Asia/Seoul",
    "utc": "UTC",
    "gmt standard time": "Europe/London",
    "w. europe standard time": "Europe/Berlin",
    "central europe standard time": "Europe/Prague",
    "central european standard time": "Europe/Warsaw",
    "romance standard time": "Europe/Paris",
    "pacific standard time": "America/Los_Angeles",
    "mountain standard time": "America/Denver",
    "central standard time": "America/Chicago",
    "eastern standard time": "America/New_York",
    "aus eastern standard time": "Australia/Sydney",
}

_ICS_SECRET_RE = re.compile(r"(private-)[^/\s?#]+", re.IGNORECASE)
_ICS_QUERY_SECRET_RE = re.compile(r"([?&](?:key|token|secret|auth|sig|password)=)[^&#\s]+", re.IGNORECASE)
_ICS_UNESCAPE_RE = re.compile(r"\\([\\,;nN])")
_ICS_DURATION_RE = re.compile(
    r"^([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$",
    re.IGNORECASE,
)


def mask_calendar_url(url: str) -> str:
    """脱敏隐藏私有 iCal 链接中的密钥片段，绝不在日志或界面回显完整秘密地址"""
    s = (url or "").strip()
    if not s:
        return ""
    s = _ICS_SECRET_RE.sub(r"\1***", s)
    s = _ICS_QUERY_SECRET_RE.sub(r"\1***", s)
    return s


def _validate_calendar_https_url(url: str) -> tuple[bool, str]:
    """校验日历 .ics 链接的 HTTPS 协议与防内网 SSRF 安全规则"""
    clean = (url or "").strip()
    if not clean or any(ch.isspace() for ch in clean):
        return False, "链接格式无效，包含空白字符"
    try:
        parsed = urlparse(clean)
    except Exception:
        return False, "无法解析链接格式"
    if parsed.scheme.lower() != "https":
        return False, "仅支持 https:// 安全链接"
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False, "缺少有效域名"
    if host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal", ".localhost")):
        return False, "不允许访问本地或内网地址"
    try:
        ip_obj = ipaddress.ip_address(host)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False, "不允许访问内网或保留 IP 地址"
    except ValueError:
        pass
    return True, ""


def infer_calendar_label(ics_url: str) -> str:
    """从 Google 日历 .ics 链接自动推断可读名称（如 example@gmail.com）"""
    try:
        parsed = urlparse((ics_url or "").strip())
        parts = [p for p in parsed.path.split("/") if p]
        if "ical" in parts:
            idx = parts.index("ical")
            if idx + 1 < len(parts):
                cand = unquote(parts[idx + 1]).strip()
                if cand:
                    return cand[:64]
        host = (parsed.hostname or "").strip()
        if host:
            return host[:64]
    except Exception:
        pass
    return "Google 日历"


def normalize_calendar_input(raw_text: str) -> tuple[str, str, bool, str]:
    """解析 /cal add 参数，返回 (label, ics_url, is_public_guess, err_msg)"""
    cleaned = " ".join((raw_text or "").strip().split())
    if not cleaned:
        return "", "", False, "请提供 Google 日历的 iCal 秘密地址"
    tokens = cleaned.split(" ")
    url_idx = -1
    for i, tok in enumerate(tokens):
        low = tok.lower()
        if low.startswith(("https://", "http://")):
            url_idx = i
            break
    if url_idx >= 0:
        ics_url = tokens[url_idx].strip()
        ok, err = _validate_calendar_https_url(ics_url)
        if not ok:
            return "", "", False, err
        label_tokens = tokens[:url_idx] + tokens[url_idx + 1 :]
        label = " ".join(label_tokens).strip()[:64] or infer_calendar_label(ics_url)
        return label, ics_url, False, ""

    # 若未给链接而直接给邮箱，尝试构造 Google 公开日历 .ics 并在失败时给出私有链接指引
    email_idx = -1
    for i, tok in enumerate(tokens):
        if "@" in tok and "." in tok.split("@", 1)[-1]:
            email_idx = i
            break
    if email_idx >= 0:
        email_addr = tokens[email_idx].strip()
        label_tokens = tokens[:email_idx] + tokens[email_idx + 1 :]
        label = " ".join(label_tokens).strip()[:64] or email_addr[:64]
        ics_url = f"https://calendar.google.com/calendar/ical/{quote(email_addr, safe='')}/public/basic.ics"
        return label, ics_url, True, ""

    return "", "", False, "未识别到有效的 https:// 日历链接或邮箱地址"


def list_calendar_sources_indexed(conn: sqlite3.Connection | None = None) -> list[dict]:
    """按添加顺序返回已绑定日历列表（连续编号 1..N）"""
    def _query(c: sqlite3.Connection) -> list[dict]:
        rows = c.execute(
            "SELECT id, label, ics_url, created_at FROM calendar_sources ORDER BY id ASC"
        ).fetchall()
        out: list[dict] = []
        for idx, r in enumerate(rows, 1):
            out.append(
                {
                    "idx": idx,
                    "id": int(r["id"]),
                    "label": r["label"],
                    "ics_url": r["ics_url"],
                    "masked_url": mask_calendar_url(r["ics_url"]),
                    "created_at": r["created_at"],
                }
            )
        return out

    if conn is not None:
        return _query(conn)
    with get_db() as c:
        return _query(c)


def count_calendar_sources() -> int:
    with get_db() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM calendar_sources").fetchone()[0])


def add_or_update_calendar_source(label: str, ics_url: str) -> tuple[bool, dict]:
    """新增或更新日历源，返回 (is_created, row_dict)"""
    clean_label = (label or "").strip()[:64] or infer_calendar_label(ics_url)
    clean_url = (ics_url or "").strip()
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM calendar_sources WHERE ics_url = ?", (clean_url,)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE calendar_sources SET label = ? WHERE id = ?",
                (clean_label, int(existing["id"])),
            )
            conn.commit()
            created = False
        else:
            conn.execute(
                "INSERT INTO calendar_sources (label, ics_url) VALUES (?, ?)",
                (clean_label, clean_url),
            )
            conn.commit()
            created = True
        indexed = list_calendar_sources_indexed(conn)
    row = next((x for x in indexed if x["ics_url"] == clean_url), indexed[-1])
    return created, row


def delete_calendar_source_by_id(cal_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, label, ics_url FROM calendar_sources WHERE id = ?", (cal_id,)
        ).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM calendar_sources WHERE id = ?", (cal_id,))
        conn.commit()
        return {
            "id": int(row["id"]),
            "label": row["label"],
            "masked_url": mask_calendar_url(row["ics_url"]),
        }


def delete_calendar_sources_by_specs(tokens: list[str]) -> tuple[list[dict], list[str]]:
    """支持 all / 序号 / 区间(1-3) / 名称 批量删除日历源"""
    indexed = list_calendar_sources_indexed()
    if not indexed:
        return [], tokens

    if len(tokens) == 1 and tokens[0].strip().lower() in ("all", "全部", "*"):
        with get_db() as conn:
            conn.execute("DELETE FROM calendar_sources")
            conn.commit()
        return indexed, []

    to_delete_ids: list[int] = []
    seen_ids: set[int] = set()
    not_found: list[str] = []

    for tok in tokens:
        t_clean = tok.strip()
        if not t_clean:
            continue
        rng = _parse_range_or_int(t_clean)
        if rng is not None:
            matched_any = False
            for idx_num in rng:
                hit = next((x for x in indexed if x["idx"] == idx_num), None)
                if hit:
                    matched_any = True
                    if hit["id"] not in seen_ids:
                        seen_ids.add(hit["id"])
                        to_delete_ids.append(hit["id"])
            if not matched_any:
                not_found.append(t_clean)
            continue
        low = t_clean.lower()
        hits = [x for x in indexed if low in x["label"].lower()]
        if hits:
            for h in hits:
                if h["id"] not in seen_ids:
                    seen_ids.add(h["id"])
                    to_delete_ids.append(h["id"])
        else:
            not_found.append(t_clean)

    if not to_delete_ids:
        return [], not_found

    removed = [x for x in indexed if x["id"] in seen_ids]
    with get_db() as conn:
        placeholders = ",".join("?" for _ in to_delete_ids)
        conn.execute(f"DELETE FROM calendar_sources WHERE id IN ({placeholders})", to_delete_ids)
        conn.commit()
    return removed, not_found


def _ics_unescape(text: str) -> str:
    if not text:
        return ""

    def _repl(m: re.Match) -> str:
        ch = m.group(1)
        if ch in ("n", "N"):
            return " "
        return ch

    return " ".join(_ICS_UNESCAPE_RE.sub(_repl, text).split())


def _unfold_ics_lines(raw_text: str) -> list[str]:
    """按 RFC 5545 展开折行（CRLF/LF 后紧跟空格或 Tab）"""
    lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    unfolded: list[str] = []
    for ln in lines:
        if ln.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += ln[1:]
        else:
            unfolded.append(ln)
    return unfolded


def _split_ics_property(line: str) -> tuple[str, dict[str, str], str] | None:
    """解析单行 RFC 5545 属性：NAME;PARAM=VAL:VALUE"""
    in_quotes = False
    colon_idx = -1
    for i, ch in enumerate(line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == ":" and not in_quotes:
            colon_idx = i
            break
    if colon_idx <= 0:
        return None
    left = line[:colon_idx]
    value = line[colon_idx + 1 :]

    # 按引号外的分号切分属性名与参数
    parts: list[str] = []
    cur: list[str] = []
    in_quotes = False
    for ch in left:
        if ch == '"':
            in_quotes = not in_quotes
            cur.append(ch)
        elif ch == ";" and not in_quotes:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))

    name = parts[0].strip().upper()
    if not name:
        return None
    params: dict[str, str] = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.strip().upper()] = v.strip().strip('"')
    return name, params, value


def _resolve_ics_tz(tzid: str | None, default_tz: ZoneInfo = TIMEZONE) -> ZoneInfo | timezone:
    raw = (tzid or "").strip().strip('"')
    if not raw:
        return default_tz
    if raw.upper() in ("UTC", "GMT", "Z", "ETC/UTC", "ETC/GMT"):
        return timezone.utc
    mapped = _WINDOWS_TZ_MAP.get(raw.lower())
    cand = mapped or raw
    try:
        return ZoneInfo(cand)
    except Exception:
        # 兼容带前缀的 TZID（如 /mozilla.org/20050126_1/Asia/Shanghai）
        if "/" in cand:
            tail2 = "/".join(cand.split("/")[-2:])
            try:
                return ZoneInfo(tail2)
            except Exception:
                pass
        return default_tz


def _parse_ics_datetime(
    raw_val: str,
    params: dict[str, str],
    default_tz: ZoneInfo | timezone = TIMEZONE,
) -> tuple[date | datetime | None, bool, ZoneInfo | timezone]:
    """解析 ICS 日期/时间戳，返回 (date_or_dt, is_all_day, orig_tz)"""
    val = (raw_val or "").strip()
    if not val:
        return None, False, default_tz
    val_type = params.get("VALUE", "").upper()
    if val_type == "DATE" or (len(val) == 8 and val.isdigit()):
        try:
            d = date(int(val[0:4]), int(val[4:6]), int(val[6:8]))
            return d, True, default_tz
        except Exception:
            return None, True, default_tz

    is_utc = val.endswith(("Z", "z"))
    core = val[:-1] if is_utc else val
    try:
        dt_naive = datetime.strptime(core, "%Y%m%dT%H%M%S")
    except ValueError:
        try:
            dt_naive = datetime.strptime(core, "%Y%m%dT%H%M")
        except ValueError:
            return None, False, default_tz

    if is_utc:
        return dt_naive.replace(tzinfo=timezone.utc), False, timezone.utc
    orig_tz = _resolve_ics_tz(params.get("TZID"), default_tz=default_tz)
    return dt_naive.replace(tzinfo=orig_tz), False, orig_tz


def _parse_ics_duration(raw_val: str) -> timedelta | None:
    m = _ICS_DURATION_RE.match((raw_val or "").strip())
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    weeks = int(m.group(2) or 0)
    days = int(m.group(3) or 0)
    hours = int(m.group(4) or 0)
    minutes = int(m.group(5) or 0)
    seconds = int(m.group(6) or 0)
    return sign * timedelta(weeks=weeks, days=days, hours=hours, minutes=minutes, seconds=seconds)


def _normalize_rrule_until_for_naive(rrule_str: str, target_tz: ZoneInfo | timezone) -> str:
    """将 RRULE 中的 UNTIL 统一转换为目标时区的无时区本地墙钟格式，避免 dateutil 混用报错"""
    tokens = [t.strip() for t in rrule_str.split(";") if t.strip()]
    out: list[str] = []
    for tok in tokens:
        if tok.upper().startswith("UNTIL="):
            uval = tok.split("=", 1)[1].strip()
            if uval.endswith(("Z", "z")):
                try:
                    u_utc = datetime.strptime(uval[:-1], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
                    u_local = u_utc.astimezone(target_tz).replace(tzinfo=None)
                    out.append("UNTIL=" + u_local.strftime("%Y%m%dT%H%M%S"))
                    continue
                except Exception:
                    pass
            elif len(uval) == 8 and uval.isdigit():
                out.append(f"UNTIL={uval}T235959")
                continue
        out.append(tok)
    return ";".join(out)


def _expand_vevent_occurrences(
    ev: dict,
    win_start: datetime,
    win_end: datetime,
    target_tz: ZoneInfo,
    overridden_keys: set,
) -> list[tuple[date | datetime, date | datetime]]:
    """展开单条或重复 VEVENT 在目标窗口附近的所有有效实例，返回 [(start, end), ...]"""
    is_all_day = ev["is_all_day"]
    dtstart = ev["dtstart"]
    duration = ev["duration"]
    orig_tz = ev["orig_tz"]
    rrule_str = ev.get("rrule", "")
    exdates: set = set(ev.get("exdates") or set()) | overridden_keys
    rdates: list = ev.get("rdates") or []

    if is_all_day:
        dur_days = max(1, duration.days if isinstance(duration, timedelta) else 1)
        search_start_d = win_start.date() - timedelta(days=dur_days + 2)
        search_end_d = win_end.date() + timedelta(days=2)
        occ_dates: list[date] = []

        if rrule_str and _dateutil_rrulestr is not None:
            try:
                norm_rule = _normalize_rrule_until_for_naive(rrule_str, target_tz)
                dt0 = datetime(dtstart.year, dtstart.month, dtstart.day, 0, 0)
                rule = _dateutil_rrulestr(norm_rule, dtstart=dt0)
                s_dt = datetime(search_start_d.year, search_start_d.month, search_start_d.day, 0, 0)
                e_dt = datetime(search_end_d.year, search_end_d.month, search_end_d.day, 23, 59, 59)
                occ_dates.extend(x.date() for x in rule.between(s_dt, e_dt, inc=True))
            except Exception as exc:
                logger.warning("解析全天 RRULE 失败，降级为单次事件: %s", exc)
                occ_dates.append(dtstart)
        else:
            occ_dates.append(dtstart)

        for rd in rdates:
            rd_d = rd.date() if isinstance(rd, datetime) else rd
            if isinstance(rd_d, date) and search_start_d <= rd_d <= search_end_d:
                occ_dates.append(rd_d)

        results: list[tuple[date, date]] = []
        seen_d: set[date] = set()
        for d in occ_dates:
            if d in exdates or d in seen_d:
                continue
            seen_d.add(d)
            results.append((d, d + timedelta(days=dur_days)))
        return results

    # 定时事件
    dur_td = duration if isinstance(duration, timedelta) and duration >= timedelta(0) else timedelta(0)
    pad_before = max(dur_td, timedelta(days=1)) + timedelta(hours=2)
    search_start_utc = (win_start - pad_before).astimezone(timezone.utc)
    search_end_utc = (win_end + timedelta(days=1)).astimezone(timezone.utc)

    occ_dts: list[datetime] = []
    if rrule_str and _dateutil_rrulestr is not None:
        try:
            # 在事件原时区的无时区墙钟坐标系下展开 RRULE，天然正确处理夏令时跨季偏移
            dt0_local = dtstart.astimezone(orig_tz).replace(tzinfo=None)
            norm_rule = _normalize_rrule_until_for_naive(rrule_str, orig_tz)
            rule = _dateutil_rrulestr(norm_rule, dtstart=dt0_local)
            s_local = search_start_utc.astimezone(orig_tz).replace(tzinfo=None) - timedelta(hours=2)
            e_local = search_end_utc.astimezone(orig_tz).replace(tzinfo=None) + timedelta(hours=2)
            for occ_naive in rule.between(s_local, e_local, inc=True):
                occ_aware = occ_naive.replace(tzinfo=orig_tz).astimezone(target_tz)
                occ_dts.append(occ_aware)
        except Exception as exc:
            logger.warning("解析定时 RRULE 失败，降级为单次事件: %s", exc)
            occ_dts.append(dtstart.astimezone(target_tz))
    else:
        occ_dts.append(dtstart.astimezone(target_tz))

    for rd in rdates:
        if isinstance(rd, datetime):
            occ_dts.append(rd.astimezone(target_tz))

    results_dt: list[tuple[datetime, datetime]] = []
    seen_ts: set[int] = set()
    for st_dt in occ_dts:
        ts_key = int(st_dt.astimezone(timezone.utc).timestamp())
        if ts_key in exdates or ts_key in seen_ts:
            continue
        seen_ts.add(ts_key)
        results_dt.append((st_dt, st_dt + dur_td))
    return results_dt


def parse_ics_events_in_window(
    ics_text: str,
    now: datetime,
    calendar_label: str = "",
    window_hours: int = 24,
    tz: ZoneInfo = TIMEZONE,
) -> list[dict]:
    """解析 RFC 5545 .ics 文本，提取未来 window_hours 小时内有效定时日程 + 当日全天日程"""
    if not ics_text or "BEGIN:VEVENT" not in ics_text.upper():
        return []

    cur_now = now.astimezone(tz) if now.tzinfo else now.replace(tzinfo=tz)
    win_start = cur_now
    win_end = cur_now + timedelta(hours=window_hours)
    today = cur_now.date()

    lines = _unfold_ics_lines(ics_text)
    cal_default_tz: ZoneInfo | timezone = tz
    raw_vevents: list[list[tuple[str, dict[str, str], str]]] = []
    in_vevent = False
    nested_depth = 0
    cur_props: list[tuple[str, dict[str, str], str]] = []

    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        upper_s = s.upper()
        if not in_vevent:
            if upper_s == "BEGIN:VEVENT":
                in_vevent = True
                nested_depth = 0
                cur_props = []
            elif upper_s.startswith("X-WR-TIMEZONE"):
                parsed = _split_ics_property(s)
                if parsed:
                    cal_default_tz = _resolve_ics_tz(parsed[2], default_tz=tz)
            continue

        if upper_s == "END:VEVENT" and nested_depth == 0:
            raw_vevents.append(cur_props)
            in_vevent = False
            cur_props = []
            continue
        if upper_s.startswith("BEGIN:"):
            nested_depth += 1
            continue
        if upper_s.startswith("END:"):
            nested_depth = max(0, nested_depth - 1)
            continue
        if nested_depth > 0:
            continue

        parsed = _split_ics_property(s)
        if parsed:
            cur_props.append(parsed)

    # 第一轮：解析所有 VEVENT 并收集 RECURRENCE-ID 覆盖记录（含单次取消）
    parsed_events: list[dict] = []
    overrides_by_uid: dict[str, set] = {}

    for props in raw_vevents:
        uid = ""
        summary = ""
        location = ""
        status = ""
        transp = ""
        rrule_str = ""
        dtstart = None
        dtend = None
        is_all_day = False
        orig_tz: ZoneInfo | timezone = cal_default_tz
        duration_val: timedelta | None = None
        exdates: set = set()
        rdates: list = []
        rec_id_key = None

        for pname, pparams, pval in props:
            if pname == "UID":
                uid = pval.strip()
            elif pname == "SUMMARY":
                summary = _ics_unescape(pval)
            elif pname == "LOCATION":
                location = _ics_unescape(pval)
            elif pname == "STATUS":
                status = pval.strip().upper()
            elif pname == "TRANSP":
                transp = pval.strip().upper()
            elif pname == "RRULE":
                rrule_str = pval.strip()
            elif pname == "DTSTART":
                dtstart, is_all_day, orig_tz = _parse_ics_datetime(pval, pparams, default_tz=cal_default_tz)
            elif pname == "DTEND":
                dtend, _, _ = _parse_ics_datetime(pval, pparams, default_tz=cal_default_tz)
            elif pname == "DURATION":
                duration_val = _parse_ics_duration(pval)
            elif pname == "RECURRENCE-ID":
                rid_val, rid_all_day, _ = _parse_ics_datetime(pval, pparams, default_tz=cal_default_tz)
                if rid_val is not None:
                    if rid_all_day and isinstance(rid_val, date) and not isinstance(rid_val, datetime):
                        rec_id_key = rid_val
                    elif isinstance(rid_val, datetime):
                        rec_id_key = int(rid_val.astimezone(timezone.utc).timestamp())
            elif pname == "EXDATE":
                for piece in pval.split(","):
                    ex_val, ex_all_day, _ = _parse_ics_datetime(piece, pparams, default_tz=cal_default_tz)
                    if ex_val is None:
                        continue
                    if ex_all_day and isinstance(ex_val, date) and not isinstance(ex_val, datetime):
                        exdates.add(ex_val)
                    elif isinstance(ex_val, datetime):
                        exdates.add(int(ex_val.astimezone(timezone.utc).timestamp()))
            elif pname == "RDATE":
                for piece in pval.split(","):
                    rd_val, _, _ = _parse_ics_datetime(piece, pparams, default_tz=cal_default_tz)
                    if rd_val is not None:
                        rdates.append(rd_val)

        if uid and rec_id_key is not None:
            overrides_by_uid.setdefault(uid, set()).add(rec_id_key)

        if status == "CANCELLED" or transp == "TRANSPARENT":
            continue
        if not summary or dtstart is None:
            continue

        if is_all_day:
            if isinstance(dtend, date) and not isinstance(dtend, datetime) and dtend > dtstart:
                dur = dtend - dtstart
            elif isinstance(duration_val, timedelta) and duration_val.days >= 1:
                dur = timedelta(days=duration_val.days)
            else:
                dur = timedelta(days=1)
        else:
            if isinstance(dtend, datetime) and dtend >= dtstart:
                dur = dtend - dtstart
            elif isinstance(duration_val, timedelta) and duration_val >= timedelta(0):
                dur = duration_val
            else:
                dur = timedelta(0)

        parsed_events.append(
            {
                "uid": uid,
                "title": summary,
                "location": location,
                "is_all_day": is_all_day,
                "dtstart": dtstart,
                "duration": dur,
                "orig_tz": orig_tz,
                "rrule": "" if rec_id_key is not None else rrule_str,
                "exdates": exdates,
                "rdates": [] if rec_id_key is not None else rdates,
                "is_override": rec_id_key is not None,
            }
        )

    # 第二轮：展开实例并筛选窗口内的有效事件
    matched: list[dict] = []
    for ev in parsed_events:
        overridden = set() if ev["is_override"] else overrides_by_uid.get(ev["uid"], set())
        occs = _expand_vevent_occurrences(ev, win_start, win_end, tz, overridden)
        for st, ed in occs:
            if ev["is_all_day"]:
                assert isinstance(st, date) and isinstance(ed, date)
                if st <= today < ed:
                    matched.append(
                        {
                            "title": ev["title"],
                            "location": ev["location"],
                            "calendar": calendar_label,
                            "is_all_day": True,
                            "start_date": st,
                            "end_date": ed,
                            "start_dt": None,
                            "end_dt": None,
                        }
                    )
            else:
                assert isinstance(st, datetime) and isinstance(ed, datetime)
                if ed > st:
                    in_win = ed > win_start and st < win_end
                else:
                    in_win = win_start <= st < win_end
                if in_win:
                    matched.append(
                        {
                            "title": ev["title"],
                            "location": ev["location"],
                            "calendar": calendar_label,
                            "is_all_day": False,
                            "start_date": st.date(),
                            "end_date": ed.date(),
                            "start_dt": st,
                            "end_dt": ed,
                        }
                    )

    return matched


async def _fetch_single_ics_text(
    ics_url: str,
    client: httpx.AsyncClient | None = None,
) -> tuple[str | None, str]:
    """安全抓取单个 .ics 订阅文本，返回 (ics_text, error_msg)"""
    ok, err = _validate_calendar_https_url(ics_url)
    if not ok:
        return None, err

    own_client = client is None
    http_client = client or httpx.AsyncClient(
        timeout=CALENDAR_HTTP_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": DEFAULT_USER_AGENT},
    )
    try:
        resp = await http_client.get(ics_url, timeout=CALENDAR_HTTP_TIMEOUT, follow_redirects=True)
        final_url = str(resp.url)
        ok_final, err_final = _validate_calendar_https_url(final_url)
        if not ok_final:
            return None, f"重定向目标不安全：{err_final}"
        if resp.status_code >= 400:
            return None, f"HTTP {resp.status_code}"
        raw_bytes = resp.content
        if len(raw_bytes) > CALENDAR_MAX_BYTES:
            return None, f"日历文件超过大小上限（>{CALENDAR_MAX_BYTES // (1024 * 1024)}MB）"
        text = raw_bytes.decode("utf-8", errors="replace")
        if "BEGIN:VCALENDAR" not in text.upper():
            return None, "返回内容不是有效的 iCal (.ics) 格式"
        return text, ""
    except Exception as exc:
        safe_err = mask_calendar_url(str(exc))
        return None, safe_err or "网络请求超时"
    finally:
        if own_client:
            await http_client.aclose()


async def fetch_upcoming_calendar_events(
    now: datetime | None = None,
    client: httpx.AsyncClient | None = None,
    window_hours: int = 24,
) -> tuple[list[dict], list[tuple[str, str]]]:
    """并发拉取所有已绑定日历在未来 window_hours 小时内的有效日程（含当日全天），返回 (events, errors)"""
    sources = list_calendar_sources_indexed()
    if not sources:
        return [], []

    cur_now = now or datetime.now(TIMEZONE)

    async def _one(src: dict):
        text, err = await _fetch_single_ics_text(src["ics_url"], client=client)
        if err or text is None:
            return [], (src["label"], err or "抓取失败")
        try:
            evs = parse_ics_events_in_window(
                text,
                now=cur_now,
                calendar_label=src["label"],
                window_hours=window_hours,
                tz=TIMEZONE,
            )
            return evs, None
        except Exception as exc:
            return [], (src["label"], f"解析异常：{mask_calendar_url(str(exc))}")

    results = await asyncio.gather(*(_one(s) for s in sources))
    all_events: list[dict] = []
    errors: list[tuple[str, str]] = []
    for evs, err_item in results:
        all_events.extend(evs)
        if err_item is not None:
            errors.append(err_item)

    # 去重并按「全天优先 -> 开始时间升序」排序
    deduped: list[dict] = []
    seen_keys: set = set()
    for ev in all_events:
        if ev["is_all_day"]:
            k = (True, ev["start_date"].isoformat(), ev["end_date"].isoformat(), ev["title"].lower(), ev["location"].lower())
        else:
            k = (
                False,
                int(ev["start_dt"].timestamp()),
                int(ev["end_dt"].timestamp()),
                ev["title"].lower(),
                ev["location"].lower(),
            )
        if k in seen_keys:
            continue
        seen_keys.add(k)
        deduped.append(ev)

    deduped.sort(
        key=lambda e: (
            0 if e["is_all_day"] else 1,
            datetime.min.replace(tzinfo=TIMEZONE) if e["is_all_day"] else e["start_dt"],
            datetime.min.replace(tzinfo=TIMEZONE) if e["is_all_day"] else e["end_dt"],
            e["title"].lower(),
        )
    )
    return deduped[:CALENDAR_EVENT_MAX_ITEMS], errors


def _format_calendar_event_display(
    ev: dict,
    now: datetime,
    show_calendar_name: bool = False,
) -> tuple[str, str, bool]:
    """生成日历条目的 (右侧时间胶囊文本, 次行元信息文本, 是否紧急高亮)"""
    today = now.date()
    tomorrow = today + timedelta(days=1)

    if ev["is_all_day"]:
        badge = "全天"
        end_incl = ev["end_date"] - timedelta(days=1)
        if ev["start_date"] < today or end_incl > today:
            date_lbl = f"{ev['start_date'].strftime('%m-%d')}~{end_incl.strftime('%m-%d')}"
        else:
            date_lbl = f"今日 {today.strftime('%m-%d')}"
        is_urgent = False
    else:
        st: datetime = ev["start_dt"]
        ed: datetime = ev["end_dt"]
        st_hm = st.strftime("%H:%M")
        ed_hm = ed.strftime("%H:%M")
        if ed > st:
            if ed.date() == st.date():
                time_span = f"{st_hm}-{ed_hm}"
            else:
                time_span = f"{st_hm}-{ed.strftime('%m-%d %H:%M')}"
        else:
            time_span = st_hm

        if st.date() == today:
            badge = time_span
            date_lbl = f"今日 {today.strftime('%m-%d')}"
        elif st.date() == tomorrow:
            badge = f"明日 {st_hm}" if ed == st else f"明日 {time_span}"
            date_lbl = f"明日 {tomorrow.strftime('%m-%d')}"
        elif st.date() < today:
            badge = f"进行中至 {ed_hm}" if ed.date() == today else f"进行中至 {ed.strftime('%m-%d %H:%M')}"
            date_lbl = f"{st.strftime('%m-%d %H:%M')} 起"
        else:
            badge = time_span
            date_lbl = st.strftime("%m-%d")

        # 正在进行中或 2 小时内即将开始高亮提醒
        is_urgent = (st <= now < ed) or (timedelta(0) <= (st - now) <= timedelta(hours=2))

    meta_items = [date_lbl]
    loc = (ev.get("location") or "").strip()
    if loc:
        meta_items.append(loc)
    if show_calendar_name and (ev.get("calendar") or "").strip():
        meta_items.append(ev["calendar"].strip())
    return badge, "  ".join(meta_items), is_urgent


def build_calendar_panel_sync(
    events: list[dict] | None = None,
    errors: list[tuple[str, str]] | None = None,
    now: datetime | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    """构建日历管理与未来 24h 日程预览面板"""
    cur_now = now or datetime.now(TIMEZONE)
    sources = list_calendar_sources_indexed()
    lines = ["<b>Google 日历管理</b>", ""]

    if sources:
        src_block = ["<b>已绑定日历</b>"]
        for s in sources:
            src_block.append(f"{s['idx']}. <b>{html.escape(s['label'])}</b>")
            src_block.append(f"   <code>{html.escape(s['masked_url'])}</code>")
        lines.append("<blockquote>" + "\n".join(src_block) + "</blockquote>")
    else:
        lines.append(
            "<blockquote><i>尚未绑定日历。绑定后，每天 08:00 邮件将在倒计时下方自动汇总未来 24 小时日程。</i></blockquote>"
        )

    if sources and events is not None:
        show_cal = len(sources) > 1
        ev_block = ["<b>未来 24 小时日程</b>"]
        if events:
            for ev in events[:12]:
                badge, meta_txt, _ = _format_calendar_event_display(ev, cur_now, show_calendar_name=show_cal)
                loc = (ev.get("location") or "").strip()
                extra = f"  <i>{html.escape(loc)}</i>" if loc else ""
                ev_block.append(f"• <code>{html.escape(badge)}</code>  <b>{html.escape(ev['title'])}</b>{extra}")
        else:
            ev_block.append("<i>未来 24 小时暂无有效日程（邮件中将自动隐藏此板块）。</i>")
        if errors:
            for lbl, err in errors:
                ev_block.append(f"异常（{html.escape(lbl)}）：<code>{html.escape(err)}</code>")
        lines.append("")
        lines.append("<blockquote>" + "\n".join(ev_block) + "</blockquote>")

    lines.extend(
        [
            "",
            "快捷命令：<code>/cal add [别名] &lt;iCal秘密链接&gt;</code> · 删除：<code>/cal del 序号</code>",
        ]
    )

    kb_rows = [
        [
            InlineKeyboardButton("添加 Google 日历", callback_data="i:add_cal"),
            InlineKeyboardButton("刷新 24h 预览", callback_data="p:cal"),
        ]
    ]
    if sources:
        kb_rows.append(
            [
                InlineKeyboardButton("移除日历", callback_data="p:cdel"),
                InlineKeyboardButton("返回日常与邮件", callback_data="p:notes:today"),
            ]
        )
    else:
        kb_rows.append([InlineKeyboardButton("返回日常与邮件", callback_data="p:notes:today")])
    kb_rows.append([InlineKeyboardButton("返回控制中心", callback_data="p:home")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def build_calendar_del_panel() -> tuple[str, InlineKeyboardMarkup]:
    sources = list_calendar_sources_indexed()
    if not sources:
        return build_calendar_panel_sync(events=[])
    lines = ["<b>移除已绑定日历</b>", "", "点击下方对应条目即可立即移除："]
    kb_rows: list[list[InlineKeyboardButton]] = []
    for s in sources:
        kb_rows.append(
            [
                InlineKeyboardButton(
                    f"移除 [{s['idx']}] {_short_label(s['label'], 22)}",
                    callback_data=f"p:cdel_ok:{s['id']}",
                )
            ]
        )
    kb_rows.append([InlineKeyboardButton("返回日历管理", callback_data="p:cal")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


DAILY_EMAIL_HEADER_CID = "daily-header"
DAILY_EMAIL_HEADER_PATH = os.path.join(BASE_DIR, "assets", "email_header.jpg")


def _load_daily_email_header_image() -> tuple[bytes, str, str] | None:
    """读取本地每日邮件头图（用于 CID 内联嵌入，文件不存在时返回 None 并自动优雅降级）"""
    if not os.path.isfile(DAILY_EMAIL_HEADER_PATH):
        return None
    try:
        with open(DAILY_EMAIL_HEADER_PATH, "rb") as f:
            data = f.read()
        if not data:
            return None
        ext = os.path.splitext(DAILY_EMAIL_HEADER_PATH)[1].lower()
        subtype = "png" if ext == ".png" else "jpeg"
        filename = os.path.basename(DAILY_EMAIL_HEADER_PATH)
        return data, subtype, filename
    except Exception as exc:
        logger.warning("读取邮件头图失败，将降级为纯文字抬头: %s", exc)
        return None


def build_daily_email_content(
    now: datetime,
    note_date: date,
    notes: list[dict],
    upcoming_targets: list[dict],
    holiday_info: tuple[str, int, str],
    is_manual: bool = False,
    upcoming_holidays: list[tuple[str, int, str]] | None = None,
    header_cid: str = "",
    calendar_events: list[dict] | None = None,
) -> tuple[str, str, str]:
    """生成暖纸刊物风每日邮件（支持 CID 头图、Markdown 渲染、分层记录/日程/日历/节假、剔除一切元信息与空占位，零 Emoji）"""
    wd_en = WEEKDAY_EN[now.weekday()]
    date_pill = f"{now.strftime('%m.%d')} {wd_en}"
    subject = date_pill
    holidays_list = upcoming_holidays if upcoming_holidays else [holiday_info]
    cal_list = calendar_events or []
    cal_names_distinct = {
        (ev.get("calendar") or "").strip() for ev in cal_list if (ev.get("calendar") or "").strip()
    }
    show_cal_name = len(cal_names_distinct) > 1

    # ---- 纯文本正文 ----
    txt_lines: list[str] = [date_pill]
    if notes:
        txt_lines.extend(["", "记录"])
        for item in notes:
            hm = item.get("time_hm") or "--:--"
            body_lines = (item.get("content") or "").splitlines() or [""]
            txt_lines.append(f"{hm}  {body_lines[0]}")
            for extra_ln in body_lines[1:]:
                txt_lines.append(f"       {extra_ln}")

    if upcoming_targets:
        txt_lines.extend(["", "日程"])
        for t in upcoming_targets:
            d_cnt = int(t["days"])
            badge = t.get("countdown") or format_target_countdown(
                t["target_date"], t.get("time_range", ""), now=now
            )
            dt_lbl = _format_target_datetime_label(
                t["target_date"],
                d_cnt,
                t.get("time_range", ""),
                short=True,
                today=now.date(),
            )
            rm = (t.get("remark") or "").strip()
            title_part = f"{t['title']} {rm}" if rm else t["title"]
            txt_lines.append(f"{badge}  {title_part}  {dt_lbl}")

    if cal_list:
        txt_lines.extend(["", "日历"])
        for ev in cal_list:
            c_badge, c_meta, _ = _format_calendar_event_display(
                ev, now, show_calendar_name=show_cal_name
            )
            txt_lines.append(f"{c_badge}  {ev['title']}  {c_meta}")

    txt_lines.extend(["", "节假"])
    for h_name, h_days, h_date in holidays_list:
        h_badge = format_holiday_countdown(h_days)
        h_short = _format_short_date(h_date, h_days, today=now.date())
        txt_lines.append(f"{h_badge}  {h_name}  {h_short}")
    text_body = "\n".join(txt_lines)

    # ---- Anthropic / 莫兰迪暖纸刊物风 HTML 正文（纯内联样式、移动优先、零 Emoji） ----
    header_banner_html = ""
    if header_cid:
        header_banner_html = (
            '<tr><td style="padding:0;background:#1c1a17;color:#f2eee4;border-bottom:1px solid #efeae0;">'
            f'<img src="cid:{html.escape(header_cid)}" '
            'alt="You become what you practice." '
            'style="display:block;width:100%;max-width:100%;height:auto;border:0;'
            'outline:none;text-decoration:none;">'
            '</td></tr>'
        )

    notes_section_html = ""
    if notes:
        note_blocks: list[str] = []
        for idx_i, item in enumerate(notes):
            hm = html.escape(item.get("time_hm") or "--:--")
            content_html = render_note_markdown_html(item.get("content") or "")
            sep_css = "border-top:1px solid #f0ebe2;padding-top:16px;margin-top:16px;" if idx_i > 0 else ""
            note_blocks.append(
                f'<div style="{sep_css}">'
                '<div style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
                f'font-size:11.5px;letter-spacing:0.06em;color:#9a9085;margin-bottom:6px;">{hm}</div>'
                f'<div>{content_html}</div>'
                '</div>'
            )
        notes_section_html = (
            '<tr><td style="padding:24px 28px 26px;background:#ffffff;border-bottom:1px solid #efeae0;">'
            '<div style="font-size:11px;font-weight:600;letter-spacing:0.14em;color:#8b8176;'
            'margin-bottom:14px;">记录</div>'
            + "".join(note_blocks)
            + '</td></tr>'
        )

    sched_section_html = ""
    if upcoming_targets:
        sched_rows: list[str] = []
        for idx_t, t in enumerate(upcoming_targets):
            d_cnt = int(t["days"])
            badge_txt = t.get("countdown") or format_target_countdown(
                t["target_date"], t.get("time_range", ""), now=now
            )
            is_urgent = d_cnt <= 0 or badge_txt in ("今天", "进行中", "已开始") or (
                "天" not in badge_txt and badge_txt != "今日已结束"
            )
            badge_bg = "#c45d3e" if is_urgent else "#f4efe6"
            badge_fg = "#ffffff" if is_urgent else "#5c544b"
            dt_lbl = html.escape(
                _format_target_datetime_label(
                    t["target_date"],
                    d_cnt,
                    t.get("time_range", ""),
                    short=True,
                    today=now.date(),
                )
            )
            rm = (t.get("remark") or "").strip()
            meta_parts = (
                f'<span style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;">'
                f'{dt_lbl}</span>'
            )
            if rm:
                meta_parts += (
                    f'&nbsp;&nbsp;<span style="color:#6d6359;">{html.escape(rm)}</span>'
                )
            row_border = "border-top:1px solid #f0ebe2;" if idx_t > 0 else ""
            row_pad = "padding:13px 0 0;" if idx_t == len(upcoming_targets) - 1 and idx_t > 0 else (
                "padding:0 0 13px;" if idx_t == 0 and len(upcoming_targets) > 1 else (
                    "padding:0;" if len(upcoming_targets) == 1 else "padding:13px 0;"
                )
            )
            sched_rows.append(
                '<tr>'
                f'<td style="{row_pad}{row_border}">'
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                'style="border-collapse:collapse;"><tr>'
                '<td style="vertical-align:baseline;padding-right:12px;">'
                f'<span style="font-size:15px;font-weight:600;color:#1f1b17;line-height:1.45;">'
                f'{html.escape(t["title"])}</span></td>'
                '<td style="vertical-align:baseline;text-align:right;white-space:nowrap;">'
                f'<span style="display:inline-block;padding:2px 10px;border-radius:999px;'
                f'background:{badge_bg};color:{badge_fg};'
                'font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
                f'font-size:12px;font-weight:500;line-height:1.5;">'
                f'{html.escape(badge_txt)}</span></td>'
                '</tr></table>'
                f'<div style="margin-top:4px;font-size:12.5px;color:#8b8176;line-height:1.5;">'
                f'{meta_parts}</div>'
                '</td></tr>'
            )
        sched_section_html = (
            '<tr><td style="padding:24px 28px 26px;background:#ffffff;border-bottom:1px solid #efeae0;">'
            '<div style="font-size:11px;font-weight:600;letter-spacing:0.14em;color:#8b8176;'
            'margin-bottom:14px;">日程</div>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="border-collapse:collapse;">'
            + "".join(sched_rows)
            + '</table></td></tr>'
        )

    calendar_section_html = ""
    if cal_list:
        cal_rows: list[str] = []
        for idx_c, ev in enumerate(cal_list):
            c_badge, c_meta, c_urgent = _format_calendar_event_display(
                ev, now, show_calendar_name=show_cal_name
            )
            c_badge_bg = "#c45d3e" if c_urgent else "#f4efe6"
            c_badge_fg = "#ffffff" if c_urgent else "#5c544b"
            meta_pieces = c_meta.split("  ")
            date_part = html.escape(meta_pieces[0]) if meta_pieces else ""
            rest_parts = [p for p in meta_pieces[1:] if p]
            c_meta_html = (
                f'<span style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;">'
                f'{date_part}</span>'
            )
            if rest_parts:
                c_meta_html += (
                    f'&nbsp;&nbsp;<span style="color:#6d6359;">{html.escape("  ".join(rest_parts))}</span>'
                )
            c_border = "border-top:1px solid #f0ebe2;" if idx_c > 0 else ""
            c_pad = "padding:13px 0 0;" if idx_c == len(cal_list) - 1 and idx_c > 0 else (
                "padding:0 0 13px;" if idx_c == 0 and len(cal_list) > 1 else (
                    "padding:0;" if len(cal_list) == 1 else "padding:13px 0;"
                )
            )
            cal_rows.append(
                '<tr>'
                f'<td style="{c_pad}{c_border}">'
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                'style="border-collapse:collapse;"><tr>'
                '<td style="vertical-align:baseline;padding-right:12px;">'
                f'<span style="font-size:15px;font-weight:600;color:#1f1b17;line-height:1.45;">'
                f'{html.escape(ev["title"])}</span></td>'
                '<td style="vertical-align:baseline;text-align:right;white-space:nowrap;">'
                f'<span style="display:inline-block;padding:2px 10px;border-radius:999px;'
                f'background:{c_badge_bg};color:{c_badge_fg};'
                'font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
                f'font-size:12px;font-weight:500;line-height:1.5;">'
                f'{html.escape(c_badge)}</span></td>'
                '</tr></table>'
                f'<div style="margin-top:4px;font-size:12.5px;color:#8b8176;line-height:1.5;">'
                f'{c_meta_html}</div>'
                '</td></tr>'
            )
        calendar_section_html = (
            '<tr><td style="padding:24px 28px 26px;background:#ffffff;border-bottom:1px solid #efeae0;">'
            '<div style="font-size:11px;font-weight:600;letter-spacing:0.14em;color:#8b8176;'
            'margin-bottom:14px;">日历</div>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="border-collapse:collapse;">'
            + "".join(cal_rows)
            + '</table></td></tr>'
        )

    holiday_rows: list[str] = []
    for idx_h, (h_name, h_days, h_date) in enumerate(holidays_list):
        h_badge = format_holiday_countdown(h_days)
        h_short = _format_short_date(h_date, h_days, today=now.date())
        h_border = "border-top:1px solid #ebe4d8;" if idx_h > 0 else ""
        h_pad = "padding:10px 0 0;" if idx_h == len(holidays_list) - 1 and idx_h > 0 else (
            "padding:0 0 10px;" if idx_h == 0 and len(holidays_list) > 1 else (
                "padding:0;" if len(holidays_list) == 1 else "padding:10px 0;"
            )
        )
        if h_days <= 0:
            h_right_html = (
                '<span style="display:inline-block;padding:2px 10px;border-radius:999px;'
                'background:#f9ebe6;color:#a84a2d;font-size:12px;font-weight:600;line-height:1.5;">'
                f'{html.escape(h_badge)}</span>'
            )
        else:
            h_right_html = (
                f'<span style="font-size:13px;color:#8a5a44;font-weight:500;">'
                f'{html.escape(h_badge)}</span>'
            )
        holiday_rows.append(
            '<tr>'
            f'<td style="{h_pad}{h_border}vertical-align:middle;padding-right:12px;">'
            f'<span style="font-size:14px;font-weight:500;color:#2a241e;">{html.escape(h_name)}</span>'
            '&nbsp;&nbsp;'
            '<span style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
            f'font-size:12px;color:#91877c;">{html.escape(h_short)}</span>'
            '</td>'
            f'<td style="{h_pad}{h_border}text-align:right;white-space:nowrap;vertical-align:middle;">'
            f'{h_right_html}</td>'
            '</tr>'
        )
    holiday_section_html = (
        '<tr><td style="padding:20px 28px 24px;background:#faf8f4;">'
        '<div style="font-size:11px;font-weight:600;letter-spacing:0.14em;color:#8b8176;'
        'margin-bottom:12px;">节假</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="border-collapse:collapse;">'
        + "".join(holiday_rows)
        + '</table></td></tr>'
    )

    html_body = (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(subject)}</title></head>"
        '<body style="margin:0;padding:28px 14px;background:#f6f3ed;'
        'font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',\'PingFang SC\','
        '\'Hiragino Sans GB\',\'Microsoft YaHei\',sans-serif;color:#1f1b17;'
        '-webkit-font-smoothing:antialiased;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="width:100%;max-width:560px;table-layout:fixed;margin:0 auto;background:#ffffff;'
        'border:1px solid #e8e1d5;border-radius:14px;overflow:hidden;">'
        f"{header_banner_html}"
        '<tr><td style="padding:16px 28px;background:#ffffff;border-bottom:1px solid #efeae0;">'
        '<div style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;'
        f'font-size:12.5px;font-weight:600;letter-spacing:0.14em;color:#5c544b;">{date_pill}</div>'
        '</td></tr>'
        f"{notes_section_html}"
        f"{sched_section_html}"
        f"{calendar_section_html}"
        f"{holiday_section_html}"
        '</table></body></html>'
    )
    return subject, text_body, html_body


def _send_email_smtp_sync(
    subject: str,
    text_body: str,
    html_body: str,
    mail_from: str,
    recipients: list[str],
    host: str,
    port: int,
    user: str,
    password: str,
    inline_image: tuple[str, bytes, str, str] | None = None,
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = ", ".join(recipients)
    msg["Date"] = formatdate(localtime=True)
    _, bare_from = parseaddr(mail_from)
    from_domain = bare_from.split("@", 1)[-1] if "@" in bare_from else None
    msg["Message-ID"] = make_msgid(domain=from_domain)
    msg.set_content(text_body, subtype="plain", charset="utf-8")
    msg.add_alternative(html_body, subtype="html", charset="utf-8")
    if inline_image is not None:
        cid, img_bytes, img_subtype, img_filename = inline_image
        html_part = msg.get_payload()[-1]
        html_part.add_related(
            img_bytes,
            maintype="image",
            subtype=img_subtype,
            cid=f"<{cid}>",
            filename=img_filename,
        )

    ssl_ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20, context=ssl_ctx) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            server.starttls(context=ssl_ctx)
            server.ehlo()
            server.login(user, password)
            server.send_message(msg)


async def _send_email_resend(
    subject: str,
    text_body: str,
    html_body: str,
    mail_from: str,
    recipients: list[str],
    api_key: str,
    client: httpx.AsyncClient | None = None,
    inline_image: tuple[str, bytes, str, str] | None = None,
) -> str:
    payload: dict = {
        "from": mail_from,
        "to": recipients,
        "subject": subject,
        "html": html_body,
        "text": text_body,
    }
    if inline_image is not None:
        cid, img_bytes, img_subtype, img_filename = inline_image
        payload["attachments"] = [
            {
                "filename": img_filename,
                "content": base64.b64encode(img_bytes).decode("ascii"),
                "content_type": f"image/{img_subtype}",
                "content_id": cid,
            }
        ]
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if client is not None:
        resp = await client.post(RESEND_EMAILS_API_URL, json=payload, headers=headers, timeout=20.0)
    else:
        async with httpx.AsyncClient(timeout=20.0) as tmp_client:
            resp = await tmp_client.post(RESEND_EMAILS_API_URL, json=payload, headers=headers)

    if resp.status_code >= 400:
        detail = (resp.text or "")[:240]
        raise RuntimeError(f"Resend HTTP {resp.status_code}: {detail}")
    try:
        return str(resp.json().get("id") or "")
    except Exception:
        return ""


async def send_daily_email_briefing(
    note_date: date | None = None,
    now: datetime | None = None,
    is_manual: bool = False,
    client: httpx.AsyncClient | None = None,
    note_window: tuple[datetime, datetime] | None = None,
) -> dict:
    """汇总指定时间窗口或指定日期的日常记录 + 今日日程与节假，并通过已配置的通道发送邮件"""
    cur_now = now or datetime.now(TIMEZONE)
    if note_window is not None:
        win_start, win_end = note_window
        target_note_date = win_start.date()
        range_label = f"{win_start.strftime('%m-%d %H:%M')}~{win_end.strftime('%m-%d %H:%M')}"
    elif note_date is not None:
        win_start = win_end = None
        target_note_date = note_date
        range_label = target_note_date.strftime("%Y-%m-%d")
    else:
        win_start, win_end = get_daily_mail_window(cur_now)
        target_note_date = win_start.date()
        range_label = f"{win_start.strftime('%m-%d %H:%M')}~{win_end.strftime('%m-%d %H:%M')}"

    ok_cfg, cfg_err = is_mail_configured()
    if not ok_cfg:
        return {
            "ok": False,
            "provider": "",
            "subject": "",
            "note_count": 0,
            "target_count": 0,
            "note_date": range_label,
            "error": cfg_err,
        }

    provider = get_active_mail_provider()
    mail_from = get_effective_mail_from(provider)
    recipients = get_mail_recipients()
    if win_start is not None and win_end is not None:
        notes = list_daily_notes_in_window(win_start, win_end)
    else:
        notes = list_daily_notes(target_note_date)
    upcoming_targets = get_upcoming_targets(now=cur_now)
    upcoming_holidays = get_upcoming_holidays(cur_now.date(), limit=3)
    calendar_events, cal_errors = await fetch_upcoming_calendar_events(
        now=cur_now,
        client=client,
        window_hours=24,
    )
    for cal_lbl, cal_err in cal_errors:
        logger.warning("抓取日历 [%s] 失败（已跳过，不阻塞发信）: %s", cal_lbl, cal_err)

    header_img = _load_daily_email_header_image()
    header_cid = DAILY_EMAIL_HEADER_CID if header_img else ""
    inline_image = (DAILY_EMAIL_HEADER_CID, *header_img) if header_img else None

    subject, text_body, html_body = build_daily_email_content(
        now=cur_now,
        note_date=target_note_date,
        notes=notes,
        upcoming_targets=upcoming_targets,
        holiday_info=upcoming_holidays[0],
        is_manual=is_manual,
        upcoming_holidays=upcoming_holidays,
        header_cid=header_cid,
        calendar_events=calendar_events,
    )

    try:
        if provider == "smtp":
            await asyncio.to_thread(
                _send_email_smtp_sync,
                subject,
                text_body,
                html_body,
                mail_from,
                recipients,
                SMTP_HOST,
                SMTP_PORT,
                SMTP_USER,
                SMTP_PASS,
                inline_image,
            )
        elif provider == "resend":
            await _send_email_resend(
                subject,
                text_body,
                html_body,
                mail_from,
                recipients,
                RESEND_API_KEY,
                client=client,
                inline_image=inline_image,
            )
        else:
            raise RuntimeError(f"未知发信通道: {provider}")
    except Exception as exc:
        err_str = str(exc)
        if SMTP_PASS and SMTP_PASS in err_str:
            err_str = err_str.replace(SMTP_PASS, "***")
        if RESEND_API_KEY and RESEND_API_KEY in err_str:
            err_str = err_str.replace(RESEND_API_KEY, "***")
        return {
            "ok": False,
            "provider": provider,
            "subject": subject,
            "note_count": len(notes),
            "target_count": len(upcoming_targets),
            "calendar_count": len(calendar_events),
            "note_date": range_label,
            "error": err_str,
        }

    set_setting("last_daily_mail_at", cur_now.strftime("%Y-%m-%d %H:%M:%S"))
    return {
        "ok": True,
        "provider": provider,
        "subject": subject,
        "note_count": len(notes),
        "target_count": len(upcoming_targets),
        "calendar_count": len(calendar_events),
        "note_date": range_label,
        "error": "",
    }


def build_mail_status_html(now: datetime | None = None) -> str:
    cur_now = now or datetime.now(TIMEZONE)
    ok_cfg, cfg_err = is_mail_configured()
    provider = get_active_mail_provider()
    recipients = get_mail_recipients()
    masked_to = ", ".join(mask_email_address(a) for a in recipients) if recipients else "未填写"
    mail_from = get_effective_mail_from(provider) if provider else (MAIL_FROM or "未填写")
    last_sent = get_setting("last_daily_mail_at", "尚未发送") or "尚未发送"
    sched_str = (
        f"每天 {DAILY_MAIL_HOUR:02d}:{DAILY_MAIL_MINUTE:02d}（汇总近 24 小时记录 + 今日日程）"
        if is_daily_mail_schedule_enabled()
        else "已关闭定时发送"
    )
    prov_label = (
        f"SMTP（{SMTP_HOST}:{SMTP_PORT}）"
        if provider == "smtp"
        else ("Resend API" if provider == "resend" else "未配置")
    )
    status_line = "已就绪" if ok_cfg else f"未就绪（{cfg_err}）"
    today_cnt = count_daily_notes(cur_now.date())
    yest_cnt = count_daily_notes(cur_now.date() - timedelta(days=1))
    next_win = get_next_daily_mail_window(cur_now)
    next_cycle_cnt = count_daily_notes_in_window(*next_win)
    cal_sources = list_calendar_sources_indexed()
    cal_summary = (
        f"已绑定 {len(cal_sources)} 个（" + " ".join(s["label"] for s in cal_sources[:3]) + "）"
        if cal_sources
        else "未绑定（/cal add 添加 iCal 秘密地址）"
    )

    return (
        "<b>每日邮件配置状态</b>\n\n"
        "<blockquote>"
        f"• 状态：{html.escape(status_line)}\n"
        f"• 发信通道：{html.escape(prov_label)}\n"
        f"• 发件地址：<code>{html.escape(mail_from)}</code>\n"
        f"• 收件地址：<code>{html.escape(masked_to)}</code>\n"
        f"• 定时计划：{html.escape(sched_str)}\n"
        f"• Google 日历：{html.escape(cal_summary)}\n"
        f"• 记录统计：今日 {today_cnt} 条  昨日 {yest_cnt} 条  下期定时 {next_cycle_cnt} 条\n"
        f"• 最近发送：<code>{html.escape(last_sent)}</code>"
        "</blockquote>\n\n"
        "绑定/更换收件邮箱：<code>/mail 你的邮箱地址</code>（解绑：<code>/mail off</code>）\n"
        "管理 Google 日历：<code>/cal</code> · 立即发信：<code>/mail</code>（当前/今日）"
    )


def build_notes_panel(
    mode: str = "today",
    now: datetime | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    cur_now = now or datetime.now(TIMEZONE)
    today = cur_now.date()
    target_d = resolve_note_date_token(mode, today=today) or today
    notes = list_daily_notes(target_d)
    wd_en = WEEKDAY_EN[target_d.weekday()]
    date_label = f"{target_d.strftime('%m.%d')} {wd_en}"

    if target_d == today:
        title_txt = f"今日记录 · {date_label}"
        switch_btn = InlineKeyboardButton("查看昨日记录", callback_data="p:notes:yesterday")
        cur_mode = "today"
    elif target_d == today - timedelta(days=1):
        title_txt = f"昨日记录 · {date_label}"
        switch_btn = InlineKeyboardButton("查看今日记录", callback_data="p:notes:today")
        cur_mode = "yesterday"
    else:
        title_txt = f"日常记录 · {date_label}"
        switch_btn = InlineKeyboardButton("查看今日记录", callback_data="p:notes:today")
        cur_mode = target_d.strftime("%Y-%m-%d")

    lines = [f"<b>{html.escape(title_txt)}</b>", ""]
    if notes:
        block: list[str] = []
        for item in notes:
            hm = html.escape(item["time_hm"] or "--:--")
            body = html.escape(item["content"])
            block.append(f"{item['idx']}. <code>{hm}</code>  {body}")
        lines.append("<blockquote>" + "\n".join(block) + "</blockquote>")
    else:
        lines.append("<blockquote><i>该日期暂无日常记录。</i></blockquote>")

    ok_cfg, _ = is_mail_configured()
    mail_hint = (
        f"每日 {DAILY_MAIL_HOUR:02d}:{DAILY_MAIL_MINUTE:02d} 自动汇总近 24 小时记录与今日日程发至邮箱（支持 Markdown）。"
        if ok_cfg
        else "尚未绑定收件邮箱：发送 <code>/mail 你的邮箱地址</code> 或点下方按钮即可绑定。"
    )
    lines.extend(
        [
            "",
            f"{mail_hint}",
            "快速记录：<code>/note 内容</code> · 删除：<code>/delnote 序号</code>",
        ]
    )

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("新增日常记录", callback_data="i:add_note"),
                switch_btn,
            ],
            [
                InlineKeyboardButton("发今日邮件", callback_data="a:mail:today"),
                InlineKeyboardButton("发今早汇总", callback_data="a:mail:morning"),
            ],
            [
                InlineKeyboardButton("设置收件邮箱", callback_data="i:bind_mail_to"),
                InlineKeyboardButton(f"Google 日历 ({count_calendar_sources()})", callback_data="p:cal"),
            ],
            [
                InlineKeyboardButton("刷新列表", callback_data=f"p:notes:{cur_mode}"),
                InlineKeyboardButton("返回控制中心", callback_data="p:home"),
            ],
        ]
    )
    return "\n".join(lines), kb


# ==================== 鉴权校验 ====================
async def auth_check(update: Update) -> bool:
    user = update.effective_user
    if not user or user.id != ADMIN_USER_ID:
        if update.effective_message:
            await update.effective_message.reply_text("未授权访问。")
        return False
    return True


# ==================== 菜单、实时控制中心与交互辅助 ====================
HELP_TEXT = (
    "<b>指令与交互指南</b>\n\n"
    "<blockquote>推荐直接发送 <code>/menu</code> 打开控制中心，所有查询、增删、ACM 赛程与早晚报预览均可点击按钮原地完成。</blockquote>\n\n"
    "<b>一、 早报、晚报与周期特刊</b>\n"
    "• <code>/morning</code> - 预览今日 06:00 极简早报（日程 + 节假 + 三平台战绩赛程）\n"
    "• <code>/digest</code>（或 <code>/daily</code>）- 预览今日 22:00 晚报\n"
    "• <code>/weekly</code> - 预览周度特刊（每周日晚自动推送）\n"
    "• <code>/monthly</code> - 预览月度特刊（每月末晚自动推送）\n"
    "• <code>/annual</code> - 预览年度特刊（每年 12 月 31 日晚自动推送）\n\n"
    "<b>二、 竞赛战绩与赛程（CF + AtCoder + LeetCode）</b>\n"
    "• <code>/acm</code> - 打开三平台实时战绩与近期赛程面板\n"
    "• <code>/cf [Handle|off]</code> - 绑定、查看或解绑 Codeforces 账号\n"
    "• <code>/atcoder [Handle|off]</code> - 绑定、查看或解绑 AtCoder 账号\n"
    "• <code>/lc [用户名|off]</code> - 绑定、查看或解绑 LeetCode 国际站账号\n"
    "  <i>推荐计分赛开赛前约 30 分钟自动发送温和提醒，绝不刷屏。</i>\n\n"
    "<b>三、 采集与系统运维</b>\n"
    "• <code>/menu</code> - 打开实时控制中心面板\n"
    "• <code>/poll</code> - 立即并发抓取全部订阅源\n"
    "• <code>/status</code> - 查看运行状态、源健康度与下次早晚报倒计时\n\n"
    "<b>四、 订阅管理（自动连续编号 1..N，永不跳号）</b>\n"
    "• <code>/list</code> - 查看订阅列表与健康状态（主人博客置顶第 1 位）\n"
    "• <code>/add &lt;URL...&gt;</code> - 支持单条/多行批量添加（RSS/Atom、<code>rsshub://</code>、<code>bgm://groups</code>）\n"
    "• <code>/del &lt;序号/区间/名称...&gt;</code> - 支持批量移除（如 <code>/del 3 5</code>、<code>/del 10-12</code> 或 <code>/del 源名</code>）\n"
    "• <code>/export</code> - 导出标准 .opml 订阅文件\n"
    "• <b>直接发送 .opml 文件</b> - 并发探测连通性并批量导入\n\n"
    f"<b>五、 日常记录、Google 日历与每日邮件（每天 {DAILY_MAIL_HOUR:02d}:{DAILY_MAIL_MINUTE:02d} 自动送达）</b>\n"
    "• <code>/note &lt;内容&gt;</code> - 随时记录日常信息（支持多行与 Markdown，带时间戳存档）\n"
    "• <code>/notes [yesterday|日期]</code> - 查看今日、昨日或指定日期的日常记录\n"
    "• <code>/delnote [yesterday] &lt;序号/区间/all&gt;</code> - 删除指定日常记录\n"
    "• <code>/cal [add|del]</code> - 绑定/管理 Google 日历（私有 iCal 链接），未来 24 小时日程自动展示在邮件倒计时下方\n"
    "• <code>/mail [邮箱地址|off|morning|today|yesterday|status]</code> - 绑定收件邮箱、手动发信或查看状态\n\n"
    "<b>六、 日程倒数看板</b>\n"
    "• <code>/targets</code> - 查看进行中的日程倒数（精确到天与小时，提前 24h 自动提醒）\n"
    "• <code>/alltargets</code> - 一键查看全部已过期历史日程（倒序归档并显示已过时长）\n"
    "• <code>/target &lt;日期&gt; [时间段] &lt;事项&gt; [备注]</code> - 新增或更新日程（支持年份、24h 制、多行批量与 <code>|</code> 复杂备注）\n"
    "  <i>例：<code>/target 2026-12-23 15:05-16:40 线性代数 教学2B305</code> 或 <code>/target 2027-01-04 思想道德与法治 | 教学3B401 闭卷</code></i>\n"
    "• <code>/deltarget &lt;事项或序号...&gt;</code> - 手动移除一条或多条进行中日程\n\n"
    "<b>七、 关键词屏蔽（规则自动连续编号 #1..#N）</b>\n"
    "• <code>/blocklist</code> - 查看当前屏蔽规则列表\n"
    "• <code>/block &lt;源序号/名称/*&gt; &lt;词...&gt;</code> - 添加屏蔽词并追溯清理历史缓存\n"
    "• <code>/unblock &lt;规则序号/区间...&gt;</code> 或 <code>/unblock &lt;源&gt; &lt;词&gt;</code> - 批量解除屏蔽\n\n"
    f"<i>每日 {MORNING_DIGEST_HOUR:02d}:{MORNING_DIGEST_MINUTE:02d} 送达早报，{DAILY_MAIL_HOUR:02d}:{DAILY_MAIL_MINUTE:02d} 邮件汇总近 24 小时记录与今日日程，全天静默采集，每晚 {EVENING_DIGEST_HOUR:02d}:{EVENING_DIGEST_MINUTE:02d} 准时送达晚报。</i>"
)


def get_bot_commands() -> list[BotCommand]:
    """Telegram 原生左下角全功能分组指令清单（零 Emoji、一眼可扫）"""
    return [
        BotCommand("menu", "控制中心 · 一键管理全部功能"),
        BotCommand("morning", "早报 · 预览今日 06:00 早报"),
        BotCommand("digest", "晚报 · 预览今日 22:00 晚报"),
        BotCommand("note", "日常 · 记录一条日常信息 (/note 内容)"),
        BotCommand("notes", "日常 · 查看今日/昨日日常记录"),
        BotCommand("delnote", "日常 · 删除指定日常记录 (/delnote 序号)"),
        BotCommand("cal", "日历 · 管理 Google 日历与未来 24h 日程"),
        BotCommand("mail", "邮件 · 手动发邮件或查看状态 (/mail)"),
        BotCommand("acm", "竞赛 · 三平台战绩与完整赛程"),
        BotCommand("cf", "竞赛 · 绑定或查看 Codeforces"),
        BotCommand("atcoder", "竞赛 · 绑定或查看 AtCoder"),
        BotCommand("lc", "竞赛 · 绑定或查看 LeetCode"),
        BotCommand("weekly", "特刊 · 预览周度特刊"),
        BotCommand("monthly", "特刊 · 预览月度特刊"),
        BotCommand("annual", "特刊 · 预览年度特刊"),
        BotCommand("poll", "运维 · 立即抓取全部订阅"),
        BotCommand("status", "运维 · 系统状态与源健康度"),
        BotCommand("list", "订阅 · 查看已订阅博客列表"),
        BotCommand("add", "订阅 · 单个或批量添加 (/add URL)"),
        BotCommand("del", "订阅 · 单个或批量移除 (/del 序号/区间/名称)"),
        BotCommand("export", "订阅 · 导出 OPML 备份文件"),
        BotCommand("targets", "日程 · 查看进行中日程倒数"),
        BotCommand("alltargets", "日程 · 查看全部历史日程"),
        BotCommand("target", "日程 · 添加日程 (/target 日期 事项)"),
        BotCommand("deltarget", "日程 · 单个或批量删除日程"),
        BotCommand("blocklist", "屏蔽 · 查看关键词屏蔽列表"),
        BotCommand("block", "屏蔽 · 添加屏蔽词 (/block 源 词)"),
        BotCommand("unblock", "屏蔽 · 批量解除屏蔽 (/unblock 序号)"),
        BotCommand("help", "帮助 · 完整指令与交互指南"),
    ]


def _short_label(text: str, max_len: int = 15) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def _clear_pending(context: ContextTypes.DEFAULT_TYPE | None) -> None:
    if context and getattr(context, "user_data", None) is not None:
        context.user_data.pop("pending_action", None)


def _get_fdel_selection(context: ContextTypes.DEFAULT_TYPE | None) -> set[int]:
    if not context or getattr(context, "user_data", None) is None:
        return set()
    sel = context.user_data.get("fdel_sel")
    if not isinstance(sel, set):
        sel = set(sel) if isinstance(sel, (list, tuple)) else set()
        context.user_data["fdel_sel"] = sel
    return sel


def _clear_fdel_selection(context: ContextTypes.DEFAULT_TYPE | None) -> None:
    if context and getattr(context, "user_data", None) is not None:
        context.user_data.pop("fdel_sel", None)


def _set_pending(context: ContextTypes.DEFAULT_TYPE, action_type: str, **extra) -> None:
    context.user_data["pending_action"] = {
        "type": action_type,
        "ts": time.monotonic(),
        **extra,
    }


def _get_pending(context: ContextTypes.DEFAULT_TYPE) -> dict | None:
    pending = context.user_data.get("pending_action")
    if not isinstance(pending, dict):
        return None
    if (time.monotonic() - float(pending.get("ts", 0.0))) > PENDING_INPUT_TTL_SECONDS:
        context.user_data.pop("pending_action", None)
        return None
    return pending


def _collect_system_snapshot(context: ContextTypes.DEFAULT_TYPE | None = None) -> dict:
    """采集实时运行快照，供控制中心首页与 /status 共用"""
    now = datetime.now(TIMEZONE)
    since_24h_str = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        indexed_feeds = list_feeds_indexed(conn)
        feed_count = len(indexed_feeds)
        unhealthy = [f for f in indexed_feeds if f["consecutive_failures"] >= 2]
        art_total = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        raw_24h = conn.execute(
            "SELECT feed_id, title FROM articles WHERE published_at >= ?", (since_24h_str,)
        ).fetchall()
        filters_map = load_filters_map(conn)
        art_24h = sum(
            1 for r in raw_24h if not is_title_blocked_in_map(r["feed_id"], r["title"], filters_map)
        )
        filter_count = sum(len(kws) for kws in filters_map.values())
        last_poll_at = get_setting("last_poll_at", "尚未记录", conn)

    upcoming = get_upcoming_targets(now=now)
    holiday = get_next_holiday(now.date())
    reader_engine = "自托管单页 WebApp" if is_web_digest_enabled() else "Telegra.ph 多卷"

    started_at = None
    if context and getattr(context, "application", None):
        started_at = context.application.bot_data.get("started_at")
    uptime_str = format_duration_cn(time.monotonic() - started_at) if started_at else "未知"

    next_morning = now.replace(
        hour=MORNING_DIGEST_HOUR, minute=MORNING_DIGEST_MINUTE, second=0, microsecond=0
    )
    if next_morning <= now:
        next_morning += timedelta(days=1)
    next_morning_delta = format_duration_cn((next_morning - now).total_seconds())

    next_digest = now.replace(
        hour=EVENING_DIGEST_HOUR, minute=EVENING_DIGEST_MINUTE, second=0, microsecond=0
    )
    if next_digest <= now:
        next_digest += timedelta(days=1)
    next_digest_delta = format_duration_cn((next_digest - now).total_seconds())

    next_mail = now.replace(
        hour=DAILY_MAIL_HOUR, minute=DAILY_MAIL_MINUTE, second=0, microsecond=0
    )
    if next_mail <= now:
        next_mail += timedelta(days=1)
    next_mail_delta = format_duration_cn((next_mail - now).total_seconds())
    mail_ready, _ = is_mail_configured()
    notes_today_count = count_daily_notes(now.date())
    notes_yesterday_count = count_daily_notes(now.date() - timedelta(days=1))

    return {
        "now": now,
        "feed_count": feed_count,
        "unhealthy": unhealthy,
        "art_total": art_total,
        "art_24h": art_24h,
        "filter_count": filter_count,
        "last_poll_at": last_poll_at or "尚未记录",
        "upcoming": upcoming,
        "holiday": holiday,
        "reader_engine": reader_engine,
        "uptime_str": uptime_str,
        "next_morning": next_morning,
        "next_morning_delta": next_morning_delta,
        "next_digest": next_digest,
        "next_digest_delta": next_digest_delta,
        "next_mail": next_mail,
        "next_mail_delta": next_mail_delta,
        "mail_ready": mail_ready,
        "mail_provider": get_active_mail_provider(),
        "notes_today_count": notes_today_count,
        "notes_yesterday_count": notes_yesterday_count,
        "cf_handle": get_cf_handle(),
        "atcoder_handle": get_atcoder_handle(),
        "leetcode_handle": get_leetcode_handle(),
    }


def _build_pagination_row(prefix: str, page: int, total_pages: int) -> list[InlineKeyboardButton]:
    row: list[InlineKeyboardButton] = []
    if page > 0:
        row.append(InlineKeyboardButton("上一页", callback_data=f"{prefix}:{page - 1}"))
    row.append(InlineKeyboardButton(f"{page + 1} / {total_pages}", callback_data="noop"))
    if page + 1 < total_pages:
        row.append(InlineKeyboardButton("下一页", callback_data=f"{prefix}:{page + 1}"))
    return row


def build_home_panel(
    context: ContextTypes.DEFAULT_TYPE | None = None,
    greeting: str | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    """实时概览 + 分组清晰的一级控制中心首页"""
    snap = _collect_system_snapshot(context)
    feed_cnt = snap["feed_count"]
    bad_cnt = len(snap["unhealthy"])
    upcoming = snap["upcoming"]
    filter_cnt = snap["filter_count"]

    if bad_cnt:
        feed_line = f"• 订阅源：<code>{feed_cnt}</code> 源（健康 {feed_cnt - bad_cnt} / 异常 <b>{bad_cnt}</b>）"
    else:
        feed_line = f"• 订阅源：<code>{feed_cnt}</code> 源（全部健康）"

    if upcoming:
        nearest = upcoming[0]
        cd_txt = format_target_countdown(
            nearest["target_date"], nearest.get("time_range", ""), now=snap["now"], compact=True
        )
        title_rm = _format_target_title_with_remark(
            nearest["title"], nearest.get("remark", ""), bold_title=False
        )
        extra = f"（共 {len(upcoming)} 项）" if len(upcoming) > 1 else ""
        sched_line = f"• 近期日程：<code>{html.escape(cd_txt)}</code>  {title_rm}{extra}"
    else:
        h_name, h_days, _ = snap["holiday"]
        h_cd = format_holiday_countdown(h_days)
        sched_line = f"• 近期日程：暂无（下个节假：{html.escape(h_name)} <code>{html.escape(h_cd)}</code>）"

    acm_parts: list[str] = []
    if snap["cf_handle"]:
        acm_parts.append(f"CF <code>{html.escape(snap['cf_handle'])}</code>")
    if snap["atcoder_handle"]:
        acm_parts.append(f"AtCoder <code>{html.escape(snap['atcoder_handle'])}</code>")
    if snap["leetcode_handle"]:
        acm_parts.append(f"LC <code>{html.escape(snap['leetcode_handle'])}</code>")
    acm_line = "• 竞赛账号：" + (" · ".join(acm_parts) if acm_parts else "未绑定账号")

    engine_short = "WebApp 单页" if is_web_digest_enabled() else "Telegra.ph"
    header = "<b>控制中心</b>"
    if greeting:
        header += f"\n<i>{html.escape(greeting)}，系统一切运转正常。</i>"

    text = (
        f"{header}\n\n"
        f"<blockquote><b>运行概览</b>\n"
        f"{feed_line}\n"
        f"• 待发池：过去 24h 收录 <code>{snap['art_24h']}</code> 篇 · 屏蔽 <code>{filter_cnt}</code> 条\n"
        f"{sched_line}\n"
        f"{acm_line}\n"
        f"• 定时送达：早报 <code>{snap['next_morning'].strftime('%H:%M')}</code>"
        f"（{snap['next_morning_delta']} 后）· 晚报 <code>{snap['next_digest'].strftime('%H:%M')}</code>"
        f"（{snap['next_digest_delta']} 后）· {engine_short}</blockquote>\n\n"
        "<i>点击下方按钮即可原地切换管理页，增删查改与赛程查询全流程免敲命令。</i>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("预览今日早报", callback_data="a:morning"),
                InlineKeyboardButton("预览今日晚报", callback_data="a:dg:daily"),
            ],
            [
                InlineKeyboardButton("竞赛战绩赛程", callback_data="p:acm"),
                InlineKeyboardButton("立即抓取刷新", callback_data="a:poll"),
            ],
            [
                InlineKeyboardButton(f"订阅管理 ({feed_cnt})", callback_data="p:feeds:0"),
                InlineKeyboardButton(f"日程看板 ({len(upcoming)})", callback_data="p:targets"),
            ],
            [
                InlineKeyboardButton(f"日常记录 ({snap['notes_today_count']})", callback_data="p:notes:today"),
                InlineKeyboardButton(f"屏蔽过滤 ({filter_cnt})", callback_data="p:filters:0"),
            ],
            [
                InlineKeyboardButton("周期特刊预览", callback_data="p:digests"),
                InlineKeyboardButton("系统状态详情", callback_data="p:status"),
            ],
            [
                InlineKeyboardButton("完整指令指南", callback_data="p:help"),
                InlineKeyboardButton("刷新总览", callback_data="p:home"),
            ],
        ]
    )
    return text, kb


async def build_acm_panel(
    context: ContextTypes.DEFAULT_TYPE | None = None,
    bypass_cache: bool = False,
) -> tuple[str, InlineKeyboardMarkup]:
    """实时三平台竞赛面板：CF / AtCoder / LeetCode 战绩、完整近期赛程（精确到秒）与账号一键绑定"""
    now = datetime.now(TIMEZONE)
    http_client = get_http_client(context)
    cf_handle = get_cf_handle()
    ac_handle = get_atcoder_handle()
    lc_handle = get_leetcode_handle()

    cf_user_task = (
        fetch_cf_user_summary(cf_handle, client=http_client, now=now)
        if cf_handle
        else asyncio.sleep(0, result=None)
    )
    ac_user_task = (
        fetch_atcoder_user_summary(ac_handle, client=http_client)
        if ac_handle
        else asyncio.sleep(0, result=None)
    )
    lc_user_task = (
        fetch_leetcode_user_summary(lc_handle, client=http_client)
        if lc_handle
        else asyncio.sleep(0, result=None)
    )
    cf_contests_task = fetch_cf_upcoming_contests(
        client=http_client, user_rating=0, bypass_cache=bypass_cache, now=now
    )
    ac_contests_task = fetch_atcoder_upcoming_contests(
        client=http_client, bypass_cache=bypass_cache, now=now
    )
    lc_contests_task = fetch_leetcode_upcoming_contests(
        client=http_client, bypass_cache=bypass_cache, now=now
    )
    (
        cf_summary,
        ac_summary,
        lc_summary,
        cf_contests_raw,
        ac_contests,
        lc_contests,
    ) = await asyncio.gather(
        cf_user_task,
        ac_user_task,
        lc_user_task,
        cf_contests_task,
        ac_contests_task,
        lc_contests_task,
    )

    user_cf_rating = cf_summary["rating"] if (cf_summary and cf_summary.get("ok")) else 0

    now_fresh = datetime.now(TIMEZONE)
    now_ts = now_fresh.timestamp()
    all_upcoming: list[dict] = []
    for c in cf_contests_raw:
        if c["start_ts"] <= now_ts:
            continue
        item = dict(c)
        tag, is_rec = classify_cf_contest(item["name"], user_rating=user_cf_rating)
        item["tag"] = tag
        item["recommended"] = is_rec
        item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        all_upcoming.append(item)
    for c in ac_contests:
        if c["start_ts"] <= now_ts:
            continue
        item = dict(c)
        item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        all_upcoming.append(item)
    for c in lc_contests:
        if c["start_ts"] <= now_ts:
            continue
        item = dict(c)
        item["seconds_left"] = max(0, int(item["start_ts"] - now_ts))
        all_upcoming.append(item)
    all_upcoming.sort(key=lambda x: x["start_ts"])

    # 卡片 1：账号与战绩
    acc_lines = ["<b>战绩</b>"]
    if cf_handle:
        if cf_summary and cf_summary.get("ok"):
            c_h = html.escape(cf_summary["handle"])
            c_r = cf_summary["rating"]
            if c_r > 0:
                tier = html.escape(cf_tier_short(cf_summary.get("rank", ""), c_r))
                delta = cf_summary.get("last_delta")
                d_str = f" {'+' if delta >= 0 else ''}{delta}" if delta is not None else ""
                acc_lines.append(f"<code>CF</code>  <code>{c_h}</code> · <b>{c_r}</b> {tier}{d_str}")
            else:
                acc_lines.append(f"<code>CF</code>  <code>{c_h}</code> · <b>Unrated</b>")
            acc_lines.append(
                f"昨 {cf_summary['ac_yesterday']} · 今 {cf_summary['ac_today']} · 连 {cf_summary['streak_days']} 天 · 累计 {cf_summary['total_ac']}"
            )
        else:
            acc_lines.append(f"<code>CF</code>  <code>{html.escape(cf_handle)}</code> · <i>暂未响应</i>")
    else:
        acc_lines.append("<code>CF</code>  <i>未绑定 · /cf 用户名</i>")

    if ac_handle:
        if ac_summary and ac_summary.get("ok"):
            a_h = html.escape(ac_summary["handle"])
            a_r = ac_summary["rating"]
            if a_r > 0:
                acc_lines.append(
                    f"<code>AC</code>  <code>{a_h}</code> · <b>{a_r}</b> {html.escape(ac_summary['tier'])}"
                )
            else:
                acc_lines.append(f"<code>AC</code>  <code>{a_h}</code> · <b>Unrated</b>")
        else:
            acc_lines.append(f"<code>AC</code>  <code>{html.escape(ac_handle)}</code> · <i>暂未响应</i>")
    else:
        acc_lines.append("<code>AC</code>  <i>未绑定 · /atcoder 用户名</i>")

    if lc_handle:
        if lc_summary and lc_summary.get("ok"):
            acc_lines.extend(_format_lc_stat_lines(lc_summary, show_handle=True))
        else:
            acc_lines.append(f"<code>LC</code>  <code>{html.escape(lc_handle)}</code> · <i>暂未响应</i>")
    else:
        acc_lines.append("<code>LC</code>  <i>未绑定 · /lc 用户名</i>")

    card_acc = "<blockquote>" + "\n".join(acc_lines) + "</blockquote>"

    # 卡片 2：完整近期赛程（上海时间单行对齐，最简链接）
    sched_lines = ["<b>近期赛程</b>"]
    if all_upcoming:
        for c in all_upcoming[:6]:
            st_str = c["start_dt"].astimezone(SHANGHAI_TZ).strftime("%m-%d %H:%M")
            sched_lines.append(
                f'<code>{st_str}</code>  <a href="{c["url"]}">{html.escape(c["short_name"])}</a>'
            )
    else:
        sched_lines.append("<i>暂未获取到未来公开赛</i>")
    card_sched = "<blockquote>" + "\n".join(sched_lines) + "</blockquote>"

    text = (
        "<b>竞赛战绩与赛程</b>\n\n"
        f"{card_acc}\n\n"
        f"{card_sched}"
    )

    cf_btn_lbl = "换绑 CF" if cf_handle else "绑定 CF"
    ac_btn_lbl = "换绑 AtCoder" if ac_handle else "绑定 AtCoder"
    lc_btn_lbl = "换绑 LeetCode" if lc_handle else "绑定 LeetCode"
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(cf_btn_lbl, callback_data="i:bind_cf"),
                InlineKeyboardButton(ac_btn_lbl, callback_data="i:bind_ac"),
            ],
            [
                InlineKeyboardButton(lc_btn_lbl, callback_data="i:bind_lc"),
                InlineKeyboardButton("刷新数据", callback_data="p:acm"),
            ],
            [
                InlineKeyboardButton("预览今日早报", callback_data="a:morning"),
                InlineKeyboardButton("控制中心", callback_data="p:home"),
            ],
        ]
    )
    return text, kb


def build_digests_panel() -> tuple[str, InlineKeyboardMarkup]:
    snap = _collect_system_snapshot(None)
    text = (
        "<b>周期特刊预览</b>\n\n"
        f"<blockquote>• 当前待发池：过去 24h 共 <code>{snap['art_24h']}</code> 篇\n"
        f"• 长报引擎：{snap['reader_engine']}\n"
        "• 自动晋级规则：年报 > 月报 > 周报 > 日报\n"
        f"• 定时推送：每晚 <code>{EVENING_DIGEST_HOUR:02d}:{EVENING_DIGEST_MINUTE:02d}</code> 仅推最高层级 1 封</blockquote>\n\n"
        "<i>预览模式不会标记文章已发，可随时测试各周期排版效果：</i>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("预览今日晚报", callback_data="a:dg:daily"),
                InlineKeyboardButton("预览周度特刊", callback_data="a:dg:weekly"),
            ],
            [
                InlineKeyboardButton("预览月度特刊", callback_data="a:dg:monthly"),
                InlineKeyboardButton("预览年度特刊", callback_data="a:dg:annual"),
            ],
            [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
        ]
    )
    return text, kb


def build_feeds_panel(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    feeds = list_feeds_indexed()

    total = len(feeds)
    if total == 0:
        text = (
            "<b>订阅管理</b>\n\n"
            "当前暂无任何订阅源。\n\n"
            "<i>点击「添加订阅源」输入链接，或直接将 .opml 文件发入聊天窗口批量导入。</i>"
        )
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("添加订阅源", callback_data="i:add_feed")],
                [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
            ]
        )
        return text, kb

    total_pages = max(1, (total + PANEL_FEEDS_PAGE_SIZE - 1) // PANEL_FEEDS_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PANEL_FEEDS_PAGE_SIZE
    slice_feeds = feeds[start : start + PANEL_FEEDS_PAGE_SIZE]

    page_suffix = f" · 第 {page + 1}/{total_pages} 页" if total_pages > 1 else ""
    lines = [f"<b>订阅管理（共 {total} 源{page_suffix}）</b>", ""]
    for f in slice_feeds:
        badges = []
        if f["is_master"]:
            badges.append("主人博客")
        if f["consecutive_failures"] >= 2:
            badges.append(f"异常 {f['consecutive_failures']} 次")
        badge_str = f" <i>({' · '.join(badges)})</i>" if badges else ""
        lines.append(f"• <b>[{f['idx']}]</b> {html.escape(f['title'])}{badge_str}")
        lines.append(f"  <code>{html.escape(f['url'])}</code>")
    lines.append("")
    lines.append("<i>编号始终连续自动重排；支持多选移除、多行 /add 与 /del 区间批量操作。</i>")

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("添加订阅源", callback_data="i:add_feed"),
            InlineKeyboardButton("多选移除订阅", callback_data=f"p:fdel:{page}"),
        ],
        [
            InlineKeyboardButton("导出 OPML", callback_data="a:export"),
            InlineKeyboardButton("立即抓取", callback_data="a:poll"),
        ],
    ]
    if total_pages > 1:
        rows.append(_build_pagination_row("p:feeds", page, total_pages))
    rows.append([InlineKeyboardButton("返回控制中心", callback_data="p:home")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def build_feeds_del_panel(
    page: int = 0,
    selected_ids: set[int] | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    feeds = list_feeds_indexed()

    total = len(feeds)
    if total == 0:
        return build_feeds_panel(0)

    valid_ids = {f["id"] for f in feeds}
    sel = {fid for fid in (selected_ids or set()) if fid in valid_ids}

    total_pages = max(1, (total + PANEL_FEEDS_PAGE_SIZE - 1) // PANEL_FEEDS_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PANEL_FEEDS_PAGE_SIZE
    slice_feeds = feeds[start : start + PANEL_FEEDS_PAGE_SIZE]

    page_suffix = f"（第 {page + 1}/{total_pages} 页）" if total_pages > 1 else ""
    sel_hint = f"已勾选 <b>{len(sel)}</b> 个订阅源" if sel else "可跨页连续勾选多个订阅源后统一移除"
    text = (
        f"<b>多选移除订阅源{page_suffix}</b>\n\n"
        f"{sel_hint}（也支持直接发送如 <code>/del 3 5</code> 或 <code>/del 10-12</code>）："
    )
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for f in slice_feeds:
        is_sel = f["id"] in sel
        mark = "[已选] " if is_sel else ""
        lbl = f"{mark}[{f['idx']}] {_short_label(f['title'], 10 if is_sel else 13)}"
        pair.append(InlineKeyboardButton(lbl, callback_data=f"p:ftog:{f['id']}:{page}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    if sel:
        rows.append(
            [
                InlineKeyboardButton(f"批量移除已选 ({len(sel)})", callback_data=f"p:fdel_cf:{page}"),
                InlineKeyboardButton("清空已选", callback_data=f"p:fclr:{page}"),
            ]
        )
    if total_pages > 1:
        rows.append(_build_pagination_row("p:fdel", page, total_pages))
    rows.append([InlineKeyboardButton("返回订阅管理", callback_data=f"p:feeds:{page}")])
    return text, InlineKeyboardMarkup(rows)


def build_feeds_del_confirm_panel(
    selected_ids: set[int] | list[int],
    page: int = 0,
) -> tuple[str, InlineKeyboardMarkup]:
    feeds = list_feeds_indexed()
    sel_set = set(selected_ids)
    targets = [f for f in feeds if f["id"] in sel_set]
    if not targets:
        return build_feeds_panel(page)

    has_master = any(f["is_master"] for f in targets)
    lines = [f"<b>确认批量移除 {len(targets)} 个订阅源</b>", ""]
    for f in targets[:15]:
        m_tag = " <i>(主人博客)</i>" if f["is_master"] else ""
        lines.append(f"• <b>[{f['idx']}]</b> {html.escape(f['title'])}{m_tag}")
    if len(targets) > 15:
        lines.append(f"• ... 其余 {len(targets) - 15} 个订阅源")
    lines.append("")
    lines.append("移除后将同时清理对应历史缓存与关联屏蔽规则，剩余订阅会自动连续重新编号。")
    if has_master:
        lines.append("\n<b>注意：本次选中了主人博客置顶源，请务必确认。</b>")

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"确认移除 ({len(targets)})", callback_data=f"p:fdel_ok:{page}"),
                InlineKeyboardButton("取消返回", callback_data=f"p:fdel:{page}"),
            ]
        ]
    )
    return "\n".join(lines), kb


def build_targets_panel(now: datetime | None = None) -> tuple[str, InlineKeyboardMarkup]:
    now_dt = (now or datetime.now(TIMEZONE)).astimezone(TIMEZONE)
    now_date = now_dt.date()
    upcoming = get_upcoming_targets(now=now_dt)
    upcoming_holidays = get_upcoming_holidays(now_date, limit=3)

    quote_lines: list[str] = ["<b>近期日程</b>"]
    if upcoming:
        for t in upcoming:
            cd_lbl = format_target_countdown(
                t["target_date"], t.get("time_range", ""), now=now_dt, compact=True
            )
            dt_lbl = _format_compact_target_dt(
                t["target_date"], t.get("time_range", ""), today=now_date
            )
            title_part = _format_target_title_with_remark(
                t["title"], t.get("remark", ""), bold_title=False
            )
            quote_lines.append(
                f"• <code>{html.escape(cd_lbl)}</code>  {title_part} (<code>{html.escape(dt_lbl)}</code>)"
            )
    else:
        quote_lines.append("• 暂无进行中的个人日程")

    quote_lines.append("")
    quote_lines.append("<b>近期节假</b>")
    for h_name, h_days, h_date in upcoming_holidays:
        h_cd = format_holiday_countdown(h_days)
        h_dt = _format_compact_target_dt(h_date, "", today=now_date)
        quote_lines.append(
            f"• <code>{html.escape(h_cd)}</code>  {html.escape(h_name)} (<code>{html.escape(h_dt)}</code>)"
        )

    count_suffix = f"（共 {len(upcoming)} 项）" if upcoming else ""
    past_count = count_past_targets(now_date)
    text = (
        f"<b>日程倒数看板{count_suffix}</b>\n\n"
        f"<blockquote>{chr(10).join(quote_lines)}</blockquote>\n\n"
        "<i>每项日程将提前 24 小时自动提醒；过期后自动归档保留，发送 /alltargets 可随时查看历史。</i>"
    )

    action_row = [InlineKeyboardButton("添加日程", callback_data="i:add_target")]
    if upcoming:
        action_row.append(InlineKeyboardButton("删除日程", callback_data="p:tdel"))
    hist_lbl = f"历史日程 ({past_count})" if past_count > 0 else "历史日程"
    kb = InlineKeyboardMarkup(
        [
            action_row,
            [
                InlineKeyboardButton(hist_lbl, callback_data="p:thist:0"),
                InlineKeyboardButton("返回控制中心", callback_data="p:home"),
            ],
        ]
    )
    return text, kb


PANEL_TARGET_HISTORY_PAGE_SIZE = 15


def build_target_history_panel(
    page: int = 0,
    now: datetime | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    now_dt = (now or datetime.now(TIMEZONE)).astimezone(TIMEZONE)
    now_date = now_dt.date()
    past = get_past_targets(now=now_dt)
    total = len(past)
    if total == 0:
        text = (
            "<b>历史日程归档</b>\n\n"
            "<blockquote><b>已过日程</b>\n"
            "• 暂无已过期的历史日程记录</blockquote>\n\n"
            "<i>日程过期后将自动归档于此，不再自动删除。</i>"
        )
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("查看进行中日程", callback_data="p:targets"),
                    InlineKeyboardButton("返回控制中心", callback_data="p:home"),
                ]
            ]
        )
        return text, kb

    total_pages = max(1, (total + PANEL_TARGET_HISTORY_PAGE_SIZE - 1) // PANEL_TARGET_HISTORY_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PANEL_TARGET_HISTORY_PAGE_SIZE
    slice_items = past[start : start + PANEL_TARGET_HISTORY_PAGE_SIZE]

    page_suffix = f" · 第 {page + 1}/{total_pages} 页" if total_pages > 1 else ""
    quote_lines: list[str] = ["<b>已过日程</b>"]
    for t in slice_items:
        elapsed_lbl = t.get("elapsed") or format_target_elapsed(
            t["target_date"], t.get("time_range", ""), now=now_dt, compact=True
        )
        dt_lbl = _format_compact_target_dt(
            t["target_date"], t.get("time_range", ""), today=now_date
        )
        title_part = _format_target_title_with_remark(
            t["title"], t.get("remark", ""), bold_title=False
        )
        quote_lines.append(
            f"• <code>{html.escape(elapsed_lbl)}</code>  {title_part} (<code>{html.escape(dt_lbl)}</code>)"
        )

    text = (
        f"<b>历史日程归档（共 {total} 项{page_suffix}）</b>\n\n"
        f"<blockquote>{chr(10).join(quote_lines)}</blockquote>\n\n"
        "<i>按日期倒序展示全部已过期日程（不自动删除）。</i>"
    )
    rows: list[list[InlineKeyboardButton]] = []
    if total_pages > 1:
        rows.append(_build_pagination_row("p:thist", page, total_pages))
    rows.append(
        [
            InlineKeyboardButton("查看进行中日程", callback_data="p:targets"),
            InlineKeyboardButton("返回控制中心", callback_data="p:home"),
        ]
    )
    return text, InlineKeyboardMarkup(rows)


def build_targets_del_panel() -> tuple[str, InlineKeyboardMarkup]:
    now_dt = datetime.now(TIMEZONE)
    upcoming = get_upcoming_targets(now=now_dt)
    if not upcoming:
        return build_targets_panel(now=now_dt)

    text = "<b>删除日程</b>\n\n请点击要移除的日程："
    rows: list[list[InlineKeyboardButton]] = []
    for idx, t in enumerate(upcoming, start=1):
        dt_lbl = _format_target_datetime_label(
            t["target_date"],
            t["days"],
            t.get("time_range", ""),
            short=True,
            today=now_dt.date(),
        )
        rm = (t.get("remark") or "").strip()
        base_name = f"{t['title']} {rm}" if rm else t["title"]
        lbl = f"[{idx}] {_short_label(base_name, 15)} ({dt_lbl})"
        rows.append([InlineKeyboardButton(lbl, callback_data=f"p:tdel_cf:{t['id']}")])
    rows.append([InlineKeyboardButton("返回日程看板", callback_data="p:targets")])
    return text, InlineKeyboardMarkup(rows)


def build_target_del_confirm_panel(target_id: int) -> tuple[str, InlineKeyboardMarkup]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, title, target_date, COALESCE(time_range, '') AS time_range, "
            "COALESCE(remark, '') AS remark "
            "FROM countdown_targets WHERE id = ?",
            (target_id,),
        ).fetchone()
    if not row:
        return build_targets_panel()

    dt_lbl = _format_target_datetime_label(
        row["target_date"], None, row["time_range"] or "", short=False
    )
    title_line = _format_target_title_with_remark(
        row["title"], row["remark"] or "", bold_title=True
    )
    text = (
        "<b>确认删除日程</b>\n\n"
        f"<blockquote>{title_line}\n<code>{html.escape(dt_lbl)}</code></blockquote>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("确认删除", callback_data=f"p:tdel_ok:{target_id}"),
                InlineKeyboardButton("取消", callback_data="p:tdel"),
            ]
        ]
    )
    return text, kb


def build_filters_panel(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    rows = list_filters_indexed()

    total = len(rows)
    if total == 0:
        text = (
            "<b>关键词屏蔽过滤</b>\n\n"
            "当前未设置任何标题屏蔽词。\n\n"
            "<i>点击「添加屏蔽词」可直接点选目标订阅源，生效时同步追溯清理历史缓存。</i>"
        )
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("添加屏蔽词", callback_data="p:fpick:0")],
                [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
            ]
        )
        return text, kb

    total_pages = max(1, (total + PANEL_FILTERS_PAGE_SIZE - 1) // PANEL_FILTERS_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PANEL_FILTERS_PAGE_SIZE
    slice_rows = rows[start : start + PANEL_FILTERS_PAGE_SIZE]

    grouped: dict[int, tuple[str, list[tuple[int, str]]]] = {}
    for r in slice_rows:
        f_idx = r["feed_idx"]
        if f_idx not in grouped:
            grouped[f_idx] = (r["feed_title"], [])
        grouped[f_idx][1].append((r["idx"], r["keyword"]))

    page_suffix = f" · 第 {page + 1}/{total_pages} 页" if total_pages > 1 else ""
    lines = [f"<b>关键词屏蔽过滤（共 {total} 条{page_suffix}）</b>", ""]
    for f_idx in sorted(grouped.keys()):
        f_title, kw_list = grouped[f_idx]
        kw_items = [f"#{r_idx} <code>{html.escape(kw)}</code>" for r_idx, kw in kw_list]
        lines.append(f"<b>[{f_idx}] {html.escape(f_title)}</b>\n  " + "，".join(kw_items))
    lines.append("\n<i>支持直接批量解除：如 <code>/unblock 1 3</code> 或 <code>/unblock 1-4</code>。</i>")

    btn_rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("添加屏蔽词", callback_data="p:fpick:0"),
            InlineKeyboardButton("解除屏蔽", callback_data=f"p:frem:{page}"),
        ]
    ]
    if total_pages > 1:
        btn_rows.append(_build_pagination_row("p:filters", page, total_pages))
    btn_rows.append([InlineKeyboardButton("返回控制中心", callback_data="p:home")])
    return "\n".join(lines), InlineKeyboardMarkup(btn_rows)


def build_filter_pick_feed_panel(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    feeds = list_feeds_indexed()

    total = len(feeds)
    if total == 0:
        text = "<b>添加屏蔽词</b>\n\n当前暂无任何订阅源，请先添加订阅源。"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("返回屏蔽过滤", callback_data="p:filters:0")]])
        return text, kb

    total_pages = max(1, (total + PANEL_FEEDS_PAGE_SIZE - 1) // PANEL_FEEDS_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PANEL_FEEDS_PAGE_SIZE
    slice_feeds = feeds[start : start + PANEL_FEEDS_PAGE_SIZE]

    page_suffix = f"（第 {page + 1}/{total_pages} 页）" if total_pages > 1 else ""
    text = f"<b>添加屏蔽词 · 第 1/2 步{page_suffix}</b>\n\n请点选要设置屏蔽规则的订阅源："
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for f in slice_feeds:
        lbl = f"[{f['idx']}] {_short_label(f['title'], 13)}"
        pair.append(InlineKeyboardButton(lbl, callback_data=f"i:add_block:{f['id']}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    if total_pages > 1:
        rows.append(_build_pagination_row("p:fpick", page, total_pages))
    rows.append([InlineKeyboardButton("返回屏蔽过滤", callback_data="p:filters:0")])
    return text, InlineKeyboardMarkup(rows)


def build_filters_rem_panel(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    rows = list_filters_indexed()

    total = len(rows)
    if total == 0:
        return build_filters_panel(0)

    total_pages = max(1, (total + PANEL_FILTERS_PAGE_SIZE - 1) // PANEL_FILTERS_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PANEL_FILTERS_PAGE_SIZE
    slice_rows = rows[start : start + PANEL_FILTERS_PAGE_SIZE]

    page_suffix = f"（第 {page + 1}/{total_pages} 页）" if total_pages > 1 else ""
    text = f"<b>解除屏蔽词{page_suffix}</b>\n\n直接点击下方规则即可立即解除："
    btn_rows: list[list[InlineKeyboardButton]] = []
    for r in slice_rows:
        f_short = _short_label(r["feed_title"], 11)
        kw_short = _short_label(r["keyword"], 13)
        btn_rows.append(
            [
                InlineKeyboardButton(
                    f"解除 #{r['idx']} · {f_short}: {kw_short}",
                    callback_data=f"p:frem_ok:{r['id']}:{page}",
                )
            ]
        )
    if total_pages > 1:
        btn_rows.append(_build_pagination_row("p:frem", page, total_pages))
    btn_rows.append([InlineKeyboardButton("返回屏蔽过滤", callback_data=f"p:filters:{page}")])
    return text, InlineKeyboardMarkup(btn_rows)


def build_status_text(context: ContextTypes.DEFAULT_TYPE | None = None) -> str:
    snap = _collect_system_snapshot(context)
    feed_count = snap["feed_count"]
    unhealthy = snap["unhealthy"]
    acm_parts: list[str] = []
    if snap["cf_handle"]:
        acm_parts.append(f"CF <code>{html.escape(snap['cf_handle'])}</code>")
    if snap["atcoder_handle"]:
        acm_parts.append(f"AtCoder <code>{html.escape(snap['atcoder_handle'])}</code>")
    if snap["leetcode_handle"]:
        acm_parts.append(f"LC <code>{html.escape(snap['leetcode_handle'])}</code>")
    acm_status = " · ".join(acm_parts) if acm_parts else "尚未绑定"

    mail_status_str = (
        f"{snap['next_mail'].strftime('%m-%d %H:%M')}（{snap['mail_provider'].upper()} · 距今 {snap['next_mail_delta']}）"
        if snap["mail_ready"] and is_daily_mail_schedule_enabled()
        else "未配置收件邮箱或通道"
    )
    lines = [
        "<b>系统运转简报</b>",
        "",
        "<blockquote>"
        f"• 持续在线：{snap['uptime_str']}\n"
        f"• 长报引擎：{snap['reader_engine']}\n"
        f"• 订阅源数：<b>{feed_count}</b> 个（健康 {feed_count - len(unhealthy)} / 异常 {len(unhealthy)}）\n"
        f"• 过去 24h 待发池：<b>{snap['art_24h']}</b> 篇（库内累计 {snap['art_total']} 篇）\n"
        f"• 进行中日程：{len(snap['upcoming'])} 项\n"
        f"• 日常记录：今日 {snap['notes_today_count']} 条 · 昨日 {snap['notes_yesterday_count']} 条\n"
        f"• 关键词屏蔽规则：{snap['filter_count']} 条\n"
        f"• ACM 竞赛账号：{acm_status}\n"
        f"• 最近轮询：{html.escape(snap['last_poll_at'])}\n"
        f"• 下次早报：{snap['next_morning'].strftime('%m-%d %H:%M')}（距今 {snap['next_morning_delta']}）\n"
        f"• 下次邮件：{mail_status_str}\n"
        f"• 下次晚报：{snap['next_digest'].strftime('%m-%d %H:%M')}（距今 {snap['next_digest_delta']}）"
        "</blockquote>",
    ]
    if unhealthy:
        lines.append("")
        lines.append("<b>近期连续拉取异常的订阅源：</b>")
        for row in unhealthy:
            lines.append(
                f"• [{row['idx']}] {html.escape(row['title'])} "
                f"（连续失败 {row['consecutive_failures']} 次：{html.escape(row['last_error'] or '未知异常')}）"
            )
    return "\n".join(lines)


def build_status_panel(context: ContextTypes.DEFAULT_TYPE | None = None) -> tuple[str, InlineKeyboardMarkup]:
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("立即抓取刷新", callback_data="a:poll"),
                InlineKeyboardButton("刷新状态", callback_data="p:status"),
            ],
            [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
        ]
    )
    return build_status_text(context), kb


def build_help_panel() -> tuple[str, InlineKeyboardMarkup]:
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("返回控制中心", callback_data="p:home")]])
    return HELP_TEXT, kb


async def _edit_panel(
    query,
    text: str,
    reply_markup: InlineKeyboardMarkup,
    toast: str | None = None,
) -> None:
    try:
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        await query.answer(toast or "")
    except BadRequest as exc:
        if "message is not modified" in str(exc).lower():
            await query.answer(toast or "已是最新状态")
        else:
            raise


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    text, kb = build_home_panel(context, greeting=get_time_greeting())
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    text, kb = build_home_panel(context)
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    text, kb = build_help_panel()
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    text, kb = build_status_panel(context)
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


def _format_poll_summary_html(summary: dict) -> str:
    lines = [
        "<b>订阅源即时抓取完成</b>",
        f"• 扫描订阅源：{summary['total_feeds']} 个（更新 {summary['updated_feeds']} / 无变更 {summary['not_modified_feeds']} / 异常 {len(summary['failed_feeds'])}）",
        f"• 新收录文章：<b>{summary['new_articles']}</b> 篇",
        f"• 总耗时：{summary['elapsed_sec']:.2f} 秒",
    ]
    if summary["failed_feeds"]:
        idx_map = {f["id"]: f["idx"] for f in list_feeds_indexed()}
        lines.append("")
        lines.append("<b>拉取异常列表：</b>")
        for fid, title, err in summary["failed_feeds"][:8]:
            disp_idx = idx_map.get(fid, fid)
            lines.append(f"• [{disp_idx}] {html.escape(title)}：<code>{html.escape(err)}</code>")
    return "\n".join(lines)


async def cmd_poll(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    status_msg = await update.effective_message.reply_text("正在为主人并发刷新全部订阅源...")
    summary = await poll_all_feeds(client=get_http_client(context), force_refresh=False)
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("预览今日晚报", callback_data="a:dg:daily"),
                InlineKeyboardButton("返回控制中心", callback_data="p:home"),
            ]
        ]
    )
    await status_msg.edit_text(
        _format_poll_summary_html(summary),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


# ==================== 订阅管理指令 ====================
async def _execute_add_feed(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    url: str,
    post_kb: InlineKeyboardMarkup | None = None,
) -> None:
    canonical_url = normalize_feed_url(url)
    msg = await message.reply_text("正在探测订阅源连通性...")
    res = await fetch_feed(canonical_url, client=get_http_client(context))
    if res.status != "ok" or res.feed is None:
        await msg.edit_text(
            f"无法添加该订阅源。\n\n原因：<code>{html.escape(res.error or '未知错误')}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=post_kb,
        )
        return

    title = (getattr(res.feed.feed, "title", None) or canonical_url).strip()
    now = datetime.now(TIMEZONE)
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    since_24h = now - timedelta(days=1)

    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO feeds (title, url, etag, last_modified, last_fetched_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title, canonical_url, res.etag, res.last_modified, now_str),
            )
            feed_id = cur.lastrowid
            filters_map = load_filters_map(conn)
            inserted_count = _save_feed_entries(
                conn, feed_id, res.feed.entries, now, since_24h, filters_map
            )
            conn.commit()

        idx_map = {f["id"]: f["idx"] for f in list_feeds_indexed()}
        disp_idx = idx_map.get(feed_id, feed_id)
        await msg.edit_text(
            f"已为主人添加订阅源：\n\n"
            f"<b>[{disp_idx}]</b> {html.escape(title)}\n"
            f"<code>{html.escape(canonical_url)}</code>\n\n"
            f"<i>已同步收录过去 24 小时内的 {inserted_count} 篇最新文章，将在今晚 {EVENING_DIGEST_HOUR:02d}:{EVENING_DIGEST_MINUTE:02d} 晚报中呈现。</i>",
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
            reply_markup=post_kb,
        )
    except sqlite3.IntegrityError:
        await msg.edit_text("该订阅源已在列表中，无需重复添加。", reply_markup=post_kb)


async def _execute_add_feeds_batch(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    urls: list[str],
    post_kb: InlineKeyboardMarkup | None = None,
) -> None:
    """支持单条与多条订阅链接统一添加（自动去重、跳过已有、防 RSSHub 突发限流）"""
    if len(urls) == 1:
        await _execute_add_feed(message, context, urls[0], post_kb=post_kb)
        return

    with get_db() as conn:
        existing_urls = {row["url"] for row in conn.execute("SELECT url FROM feeds").fetchall()}

    to_add = [u for u in urls if u not in existing_urls]
    skipped_cnt = len(urls) - len(to_add)
    if not to_add:
        await message.reply_text(
            f"共识别出 {len(urls)} 个订阅链接，均已在订阅列表中，无需重复添加。",
            reply_markup=post_kb,
        )
        return

    status_msg = await message.reply_text(
        f"共识别出 {len(urls)} 个订阅链接（已有 {skipped_cnt} 个跳过），正在探测新增的 {len(to_add)} 个订阅源..."
    )

    http_client = get_http_client(context)
    sem = asyncio.Semaphore(POLL_CONCURRENCY)

    async def _probe_one(u: str) -> tuple[str, FeedFetchResult]:
        async with sem:
            return u, await fetch_feed(u, client=http_client)

    results = await asyncio.gather(*(_probe_one(u) for u in to_add))

    added_items: list[tuple[int, str, int]] = []
    failed_items: list[tuple[str, str]] = []
    now = datetime.now(TIMEZONE)
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    since_24h = now - timedelta(days=1)

    with get_db() as conn:
        cur = conn.cursor()
        filters_map = load_filters_map(conn)
        for u, res in results:
            if res.status == "ok" and res.feed is not None:
                title = (getattr(res.feed.feed, "title", None) or u).strip()
                try:
                    cur.execute(
                        """
                        INSERT INTO feeds (title, url, etag, last_modified, last_fetched_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (title, u, res.etag, res.last_modified, now_str),
                    )
                    fid = cur.lastrowid
                    art_cnt = _save_feed_entries(
                        conn, fid, res.feed.entries, now, since_24h, filters_map
                    )
                    added_items.append((fid, title, art_cnt))
                except sqlite3.IntegrityError:
                    skipped_cnt += 1
            else:
                failed_items.append((u, res.error or "未知错误"))
        conn.commit()

    total_arts = sum(x[2] for x in added_items)
    lines = [
        "<b>批量添加订阅完成</b>",
        f"• 成功入库：<b>{len(added_items)}</b> 个源（同步收录过去 24h 共 {total_arts} 篇）",
    ]
    if skipped_cnt:
        lines.append(f"• 已在库中跳过：{skipped_cnt} 个源")
    if failed_items:
        lines.append(f"• 添加失败：{len(failed_items)} 个源")

    if added_items:
        idx_map = {f["id"]: f["idx"] for f in list_feeds_indexed()}
        lines.append("")
        lines.append("<b>新增清单：</b>")
        for fid, title, art_cnt in added_items:
            disp_idx = idx_map.get(fid, fid)
            lines.append(f"• <b>[{disp_idx}]</b> {html.escape(title)}（24h 新文 {art_cnt} 篇）")
    if failed_items:
        lines.append("")
        lines.append("<b>失败明细：</b>")
        for u, err in failed_items[:6]:
            lines.append(f"• <code>{html.escape(u)}</code>\n  <i>{html.escape(err)}</i>")

    await status_msg.edit_text(
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=post_kb,
    )


async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    raw_msg = update.effective_message.text or ""
    urls = extract_feed_urls(raw_msg)
    if not urls:
        if not context.args:
            await update.effective_message.reply_text(
                "格式错误，请使用（支持一次粘贴多行批量添加）：\n"
                "• <code>/add https://example.com/feed.xml</code>\n"
                "• <code>/add rsshub://路由路径</code>（多镜像自动容灾）\n"
                "• <code>/add bgm://groups</code>（Bangumi 全部小组直连）",
                parse_mode=ParseMode.HTML,
            )
        else:
            await update.effective_message.reply_text(
                "未识别到有效订阅链接，请输入 <code>http://</code>、<code>https://</code>、<code>rsshub://</code> 或 <code>bgm://</code> 开头的地址。",
                parse_mode=ParseMode.HTML,
            )
        return
    await _execute_add_feeds_batch(update.effective_message, context, urls)


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    feeds = list_feeds_indexed()

    if not feeds:
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("添加订阅源", callback_data="i:add_feed"),
                    InlineKeyboardButton("返回控制中心", callback_data="p:home"),
                ]
            ]
        )
        await update.effective_message.reply_text(
            "当前暂无任何订阅，请发送 <code>/add &lt;URL&gt;</code> 或直接发送 <code>.opml</code> 文件导入。",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    blocks = [f"<b>已订阅博客列表（共 {len(feeds)} 源，编号连续 1-{len(feeds)}）：</b>"]
    for f in feeds:
        badges = []
        if f["is_master"]:
            badges.append("主人博客")
        if f["consecutive_failures"] >= 2:
            badges.append(f"连续异常 {f['consecutive_failures']} 次")
        badge_str = f" <i>({' · '.join(badges)})</i>" if badges else ""
        entry_text = (
            f"<b>[{f['idx']}]</b> {html.escape(f['title'])}{badge_str}\n"
            f"<code>{html.escape(f['url'])}</code>"
        )
        if f["consecutive_failures"] >= 2 and f["last_error"]:
            entry_text += f"\n<i>最近错误：{html.escape(f['last_error'])}</i>"
        blocks.append(entry_text)

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("添加订阅源", callback_data="i:add_feed"),
                InlineKeyboardButton("多选移除订阅", callback_data="p:fdel:0"),
            ],
            [
                InlineKeyboardButton("导出 OPML", callback_data="a:export"),
                InlineKeyboardButton("控制中心", callback_data="p:home"),
            ],
        ]
    )
    await send_html_chunked(update.effective_message, blocks, reply_markup=kb)


async def cmd_del(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    raw_msg = update.effective_message.text or ""
    feeds = list_feeds_indexed()
    if not feeds:
        await update.effective_message.reply_text("当前暂无任何订阅源可移除。")
        return

    matched, unmatched, used_fuzzy_multi = resolve_feed_selectors(raw_msg, feeds, cmd_name="del")
    if not matched and not unmatched:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("多选移除订阅", callback_data="p:fdel:0")]])
        await update.effective_message.reply_text(
            "支持单个或批量移除（序号与 <code>/list</code> 一致，删后自动重排）：\n"
            "• <code>/del 9</code>（按序号）\n"
            "• <code>/del 3 5 8</code> 或 <code>/del 10-12</code>（多选 / 区间）\n"
            "• <code>/del V2EX</code>（按名称或链接）\n"
            "• 也支持一次粘贴多行 <code>/del ...</code>，或点击下方直接多选：",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    if not matched:
        await update.effective_message.reply_text(
            f"未找到匹配的订阅源：<code>{html.escape(', '.join(unmatched))}</code>，请发送 <code>/list</code> 核对当前连续序号。",
            parse_mode=ParseMode.HTML,
        )
        return

    # 安全保护：命中主人博客或模糊名称一次命中多源时，弹出 1 键确认卡片防止误删
    if used_fuzzy_multi or any(f["is_master"] for f in matched):
        sel = _get_fdel_selection(context)
        sel.clear()
        sel.update(f["id"] for f in matched)
        text, kb = build_feeds_del_confirm_panel(sel, page=0)
        await update.effective_message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return

    removed = delete_feeds_by_db_ids([f["id"] for f in matched])
    remaining = len(list_feeds_indexed())
    if len(removed) == 1:
        r0 = removed[0]
        msg_lines = [
            f"已移除订阅源 <b>[{r0['idx']}] {html.escape(r0['title'])}</b> 及其关联屏蔽规则。"
        ]
    else:
        msg_lines = [f"<b>已批量移除 {len(removed)} 个订阅源：</b>"]
        for r in removed:
            msg_lines.append(f"• [{r['idx']}] {html.escape(r['title'])}")
    if unmatched:
        msg_lines.append(f"\n<i>未匹配跳过：<code>{html.escape(', '.join(unmatched))}</code></i>")
    msg_lines.append(f"\n<i>剩余 {remaining} 个订阅已自动连续编号为 1-{remaining}。</i>" if remaining else "\n<i>当前订阅列表已清空。</i>")
    await update.effective_message.reply_text("\n".join(msg_lines), parse_mode=ParseMode.HTML)


def build_opml_xml(feeds, doc_title: str = "NewsFlash RSS Subscriptions") -> str:
    root = ET.Element("opml", version="2.0")
    head = ET.SubElement(root, "head")
    title_elem = ET.SubElement(head, "title")
    title_elem.text = doc_title
    date_elem = ET.SubElement(head, "dateCreated")
    date_elem.text = datetime.now(TIMEZONE).strftime("%a, %d %b %Y %H:%M:%S %z")

    body = ET.SubElement(root, "body")
    outline_group = ET.SubElement(body, "outline", text="Feeds", title="Feeds")
    for f in feeds:
        ET.SubElement(
            outline_group,
            "outline",
            type="rss",
            text=f["title"],
            title=f["title"],
            xmlUrl=f["url"],
            htmlUrl="",
        )
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


async def cmd_export(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    with get_db() as conn:
        feeds = conn.execute("SELECT title, url FROM feeds ORDER BY id ASC").fetchall()

    if not feeds:
        await update.effective_message.reply_text("当前没有订阅源，暂无内容可导出。")
        return

    opml_bytes = io.BytesIO(build_opml_xml(feeds).encode("utf-8"))
    filename = f"subscriptions_{datetime.now(TIMEZONE).strftime('%Y%m%d_%H%M%S')}.opml"

    await update.effective_message.reply_document(
        document=opml_bytes,
        filename=filename,
        caption=f"已导出全部 {len(feeds)} 个订阅源的标准 .opml 文件，可导入任意 RSS 阅读器。",
        parse_mode=ParseMode.HTML,
    )


# ==================== 日程倒数指令 ====================
async def _execute_add_target(
    message,
    raw_input: str,
    post_kb: InlineKeyboardMarkup | None = None,
) -> tuple[bool, str | None]:
    now_dt = datetime.now(TIMEZONE)
    now = now_dt.date()
    raw_lines = [ln.strip() for ln in (raw_input or "").splitlines() if ln.strip()]
    if not raw_lines:
        return (
            False,
            "请按「日期 [时间] 事项名称 [备注]」格式输入，例如：2026-12-23 15:05-16:40 线性代数 教学2B305",
        )

    parsed_entries: list[tuple[str, str, str, str, int]] = []
    errors: list[str] = []
    for idx_line, ln in enumerate(raw_lines, start=1):
        target_date, time_range, title, remark, err = parse_target_submission(ln, today=now)
        if err or not target_date:
            errors.append(f"第 {idx_line} 行：{err or '输入格式无效'}")
            continue
        t_date = datetime.strptime(target_date, "%Y-%m-%d").date()
        diff_days = (t_date - now).days
        if diff_days < 0:
            errors.append(
                f"第 {idx_line} 行：日期 {target_date} 已经过去，日程倒数仅支持今天及以后的日期。"
            )
            continue
        parsed_entries.append((target_date, time_range, title, remark, diff_days))

    if not parsed_entries:
        if len(raw_lines) == 1 and errors:
            return False, errors[0].split("：", 1)[1]
        return False, "\n".join(errors)

    today_str = now.strftime("%Y-%m-%d")
    saved_items: list[dict] = []
    with get_db() as conn:
        cur = conn.cursor()
        for target_date, time_range, title, remark, diff_days in parsed_entries:
            existing = cur.execute(
                "SELECT id FROM countdown_targets WHERE title = ? AND target_date >= ? ORDER BY id DESC LIMIT 1",
                (title, today_str),
            ).fetchone()
            if existing:
                cur.execute(
                    "UPDATE countdown_targets SET target_date = ?, time_range = ?, remark = ? WHERE id = ?",
                    (target_date, time_range, remark, existing["id"]),
                )
                is_update = True
            else:
                cur.execute(
                    "INSERT INTO countdown_targets (title, target_date, time_range, remark) VALUES (?, ?, ?, ?)",
                    (title, target_date, time_range, remark),
                )
                is_update = False
            saved_items.append(
                {
                    "title": title,
                    "target_date": target_date,
                    "time_range": time_range,
                    "remark": remark,
                    "days": diff_days,
                    "countdown": format_target_countdown(target_date, time_range, now=now_dt, compact=True),
                    "is_update": is_update,
                }
            )
        conn.commit()

    if len(saved_items) == 1 and not errors:
        item = saved_items[0]
        action_desc = "已为主人更新日程倒数" if item["is_update"] else "已为主人记入日程倒数"
        dt_lbl = _format_target_datetime_label(
            item["target_date"], item["days"], item["time_range"], short=False
        )
        title_line = _format_target_title_with_remark(
            item["title"], item["remark"], bold_title=True
        )
        remind_hint = (
            "\n<i>将提前 24 小时自动提醒。</i>"
            if item["days"] > 0 or item["time_range"]
            else ""
        )
        await message.reply_text(
            f"{action_desc}：\n"
            f"• <code>{html.escape(item['countdown'])}</code>  {title_line} (<code>{html.escape(dt_lbl)}</code>)"
            f"{remind_hint}",
            parse_mode=ParseMode.HTML,
            reply_markup=post_kb,
        )
        return True, None

    block_lines: list[str] = []
    for item in saved_items:
        dt_lbl = _format_target_datetime_label(
            item["target_date"], item["days"], item["time_range"], short=False
        )
        title_line = _format_target_title_with_remark(
            item["title"], item["remark"], bold_title=False
        )
        tag = "更新" if item["is_update"] else "新增"
        block_lines.append(
            f"• <code>{html.escape(item['countdown'])}</code>  {title_line} (<code>{html.escape(dt_lbl)}</code>) <i>[{tag}]</i>"
        )

    msg_parts = [
        f"<b>已批量处理 {len(saved_items)} 项日程：</b>",
        f"<blockquote>{chr(10).join(block_lines)}</blockquote>",
        "<i>每项日程均将提前 24 小时自动提醒。</i>",
    ]
    if errors:
        err_html = "\n".join(f"• {html.escape(e)}" for e in errors)
        msg_parts.append(f"<i>以下行未能识别已跳过：\n{err_html}</i>")
    await message.reply_text(
        "\n\n".join(msg_parts),
        parse_mode=ParseMode.HTML,
        reply_markup=post_kb,
    )
    return True, None


async def cmd_target(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    raw_msg = (update.effective_message.text or "").strip()
    parts = raw_msg.split(None, 1)
    raw_body = parts[1].strip() if len(parts) > 1 else ""
    if not raw_body:
        await update.effective_message.reply_text(
            "格式：<code>/target &lt;日期&gt; [时间段] &lt;事项&gt; [备注]</code>（支持多行批量录入）\n"
            "<i>示例：\n"
            "• <code>/target 2026-12-23 15:05-16:40 线性代数 教学2B305</code>\n"
            "• <code>/target 2027-01-04 15:10-16:45 思想道德与法治 | 教学3B401 闭卷</code>\n"
            "• <code>/target 20270105 10:45-12:20 高等数学A（一） 教学2B101</code>\n"
            "• <code>/target 12-23 期末考试</code></i>",
            parse_mode=ParseMode.HTML,
        )
        return

    ok, err_msg = await _execute_add_target(update.effective_message, raw_body)
    if not ok and err_msg:
        await update.effective_message.reply_text(html.escape(err_msg), parse_mode=ParseMode.HTML)


async def cmd_targets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    text, kb = build_targets_panel()
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_alltargets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    text, kb = build_target_history_panel(page=0)
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_deltarget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    upcoming = get_upcoming_targets()
    if not upcoming:
        await update.effective_message.reply_text("当前暂无进行中的日程可删除。")
        return

    raw_msg = update.effective_message.text or ""
    matched, unmatched = resolve_target_selectors(raw_msg, upcoming)
    if not matched and not unmatched:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("点选删除日程", callback_data="p:tdel")]])
        await update.effective_message.reply_text(
            "支持按名称或顺序批量移除（如 <code>/deltarget 英语四级</code> 或 <code>/deltarget 1 2</code>），也可直接点选：",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    if not matched:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("查看日程看板", callback_data="p:targets")]])
        await update.effective_message.reply_text(
            f"未找到匹配日程：<code>{html.escape(', '.join(unmatched))}</code>，请打开看板核对。",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    removed = delete_targets_by_db_ids([t["id"] for t in matched])
    if len(removed) == 1:
        r0 = removed[0]
        dt_lbl = _format_target_datetime_label(
            r0["target_date"], None, r0.get("time_range", ""), short=False
        )
        title_line = _format_target_title_with_remark(
            r0["title"], r0.get("remark", ""), bold_title=True
        )
        lines = [f"已从看板中移除 {title_line}（<code>{html.escape(dt_lbl)}</code>）。"]
    else:
        lines = [f"<b>已批量移除 {len(removed)} 项日程：</b>"]
        for r in removed:
            dt_lbl = _format_target_datetime_label(
                r["target_date"], None, r.get("time_range", ""), short=False
            )
            title_line = _format_target_title_with_remark(
                r["title"], r.get("remark", ""), bold_title=False
            )
            lines.append(f"• {title_line}（<code>{html.escape(dt_lbl)}</code>）")
    if unmatched:
        lines.append(f"\n<i>未匹配跳过：<code>{html.escape(', '.join(unmatched))}</code></i>")
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


# ==================== 日常记录与邮件指令 ====================
async def _execute_add_note(message, content: str) -> None:
    saved = add_daily_note(content)
    preview = _short_label(saved["content"].replace("\n", " / "), max_len=80)
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("查看今日记录", callback_data="p:notes:today"),
                InlineKeyboardButton("发送今日邮件", callback_data="a:mail:today"),
            ]
        ]
    )
    await message.reply_text(
        f"已记下（今日第 <b>{saved['day_count']}</b> 条 · <code>{saved['time_hm']}</code>）\n\n"
        f"<blockquote>{html.escape(preview)}</blockquote>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_note(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    body = extract_note_command_body(update.effective_message.text or "")
    if not body:
        _set_pending(context, "add_note")
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("查看今日记录", callback_data="p:notes:today"),
                    InlineKeyboardButton("取消输入", callback_data="i:cancel:notes"),
                ]
            ]
        )
        await update.effective_message.reply_text(
            "<b>新增日常记录</b>\n\n"
            "请直接发送下一条消息作为今日记录（支持多行），或使用 <code>/note 内容</code> 直接记录。\n"
            "5 分钟内有效。",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return
    await _execute_add_note(update.effective_message, body)


async def cmd_notes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    mode = context.args[0].strip() if context.args else "today"
    if context.args and resolve_note_date_token(mode) is None:
        await update.effective_message.reply_text(
            "日期参数无效，支持：<code>/notes</code>、<code>/notes yesterday</code> 或 <code>/notes 2026-12-04</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    text, kb = build_notes_panel(mode)
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_delnote(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    tokens = _tokenize_batch_args(update.effective_message.text or "", "delnote")
    if not tokens:
        await update.effective_message.reply_text(
            "请指定要删除的序号（如 <code>/delnote 1</code>、<code>/delnote 1-3</code>、<code>/delnote all</code>，或删昨日 <code>/delnote yesterday 1</code>）。",
            parse_mode=ParseMode.HTML,
        )
        return

    today = datetime.now(TIMEZONE).date()
    target_d = today
    first_low = tokens[0].lower()
    if (
        len(tokens) >= 2
        and first_low not in ("all", "全部")
        and _parse_range_or_int(tokens[0]) is None
    ):
        parsed_d = resolve_note_date_token(tokens[0], today=today)
        if parsed_d is not None:
            target_d = parsed_d
            tokens = tokens[1:]

    if len(tokens) == 1 and tokens[0].lower() in ("all", "全部", "*"):
        cnt = clear_daily_notes(target_d)
        await update.effective_message.reply_text(
            f"已清空 <code>{target_d.strftime('%Y-%m-%d')}</code> 的日常记录（共 {cnt} 条）。",
            parse_mode=ParseMode.HTML,
        )
        return

    indices: list[int] = []
    bad_tokens: list[str] = []
    for tok in tokens:
        parsed_rng = _parse_range_or_int(tok)
        if parsed_rng is None:
            bad_tokens.append(tok)
        else:
            indices.extend(parsed_rng)

    if not indices:
        await update.effective_message.reply_text(
            f"未识别到有效序号：<code>{html.escape(', '.join(bad_tokens))}</code>，请先发 <code>/notes</code> 核对序号。",
            parse_mode=ParseMode.HTML,
        )
        return

    removed, invalid_idxs = delete_daily_notes_by_indices(target_d, indices)
    if not removed:
        await update.effective_message.reply_text(
            f"<code>{target_d.strftime('%Y-%m-%d')}</code> 没有找到对应序号的记录，请发送 <code>/notes</code> 查看。",
            parse_mode=ParseMode.HTML,
        )
        return

    lines = [f"已删除 <code>{target_d.strftime('%Y-%m-%d')}</code> 的 <b>{len(removed)}</b> 条记录："]
    for item in removed:
        lines.append(
            f"• <code>{item['time_hm']}</code>  {html.escape(_short_label(item['content'], max_len=40))}"
        )
    if invalid_idxs:
        lines.append(f"\n未找到跳过序号：<code>{', '.join(str(x) for x in invalid_idxs)}</code>")
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def _run_manual_mail_send(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    mode: str = "auto",
) -> None:
    now = datetime.now(TIMEZONE)
    mode_low = (mode or "auto").strip().lower()
    note_window: tuple[datetime, datetime] | None = None
    target_d: date | None = None

    if mode_low in ("morning", "cycle", "24h", "今早", "晨间", "近24小时"):
        note_window = get_daily_mail_window(now)
    elif mode_low == "auto":
        win_start, win_end = get_daily_mail_window(now)
        if now < win_end:
            note_window = (win_start, win_end)
        else:
            target_d = now.date()
    else:
        target_d = resolve_note_date_token(mode_low, today=now.date())
        if target_d is None:
            await message.reply_text(
                "日期参数无效，请使用：<code>/mail</code>（当前/今日）、<code>/mail morning</code>（今早 24h 窗口）、<code>/mail yesterday</code>、<code>/mail 2026-12-04</code> 或 <code>/mail status</code>",
                parse_mode=ParseMode.HTML,
            )
            return

    ok_cfg, cfg_err = is_mail_configured()
    if not ok_cfg:
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("设置收件邮箱", callback_data="i:bind_mail_to")]]
        )
        await message.reply_text(
            f"<b>暂无法发送邮件</b>\n\n原因：{html.escape(cfg_err)}\n\n"
            + build_mail_status_html(now),
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    status_msg = await message.reply_text("正在整理日常记录与日程并发送邮件...")
    result = await send_daily_email_briefing(
        note_date=target_d,
        now=now,
        is_manual=True,
        client=get_http_client(context),
        note_window=note_window,
    )
    if result["ok"]:
        recipients = ", ".join(mask_email_address(a) for a in get_mail_recipients())
        cal_cnt = int(result.get("calendar_count") or 0)
        cal_part = f" + 日历 {cal_cnt} 项" if cal_cnt > 0 else ""
        await status_msg.edit_text(
            "<b>邮件已发送</b>\n\n"
            "<blockquote>"
            f"• 主题：{html.escape(result['subject'])}\n"
            f"• 通道：{result['provider'].upper()}\n"
            f"• 收件：<code>{html.escape(recipients)}</code>\n"
            f"• 内容：{result['note_date']} 日常记录 {result['note_count']} 条 + 日程 {result['target_count']} 项{cal_part}与节假"
            "</blockquote>",
            parse_mode=ParseMode.HTML,
        )
    else:
        await status_msg.edit_text(
            "<b>邮件发送失败</b>\n\n"
            f"原因：<code>{html.escape(result['error'])}</code>",
            parse_mode=ParseMode.HTML,
        )


async def _execute_bind_mail_to(message, raw_addr: str) -> None:
    clean_low = (raw_addr or "").strip().lower()
    if clean_low in ("off", "unbind", "clear", "解绑", "none"):
        set_mail_recipients([])
        await message.reply_text("已解绑收件邮箱，每日定时邮件将暂停发送。")
        return

    valid, invalid = parse_mail_recipients_input(raw_addr)
    if not valid or invalid:
        bad_txt = f"（无效项：<code>{html.escape(', '.join(invalid))}</code>）" if invalid else ""
        await message.reply_text(
            f"邮箱格式无效{bad_txt}，请发送正确邮箱地址，例如：<code>/mail you@example.com</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    set_mail_recipients(valid)
    masked = ", ".join(mask_email_address(a) for a in valid)
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("立即发测试邮件", callback_data="a:mail:today"),
                InlineKeyboardButton("查看日常记录", callback_data="p:notes:today"),
            ],
            [InlineKeyboardButton("更换收件邮箱", callback_data="i:bind_mail_to")],
        ]
    )
    await message.reply_text(
        "<b>收件邮箱已绑定</b>\n\n"
        f"<blockquote>• 收件地址：<code>{html.escape(masked)}</code>\n"
        f"• 定时计划：每天 {DAILY_MAIL_HOUR:02d}:{DAILY_MAIL_MINUTE:02d} 自动汇总近 24 小时记录与今日日程</blockquote>\n\n"
        "现在就可以点下方按钮或发送 <code>/mail</code> 实测收信。",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_mail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    args = context.args or []
    if not args:
        await _run_manual_mail_send(update.effective_message, context, mode="auto")
        return

    first = args[0].strip()
    first_low = first.lower()
    if first_low in ("status", "info", "config", "状态"):
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("设置收件邮箱", callback_data="i:bind_mail_to"),
                    InlineKeyboardButton("发今日测试邮件", callback_data="a:mail:today"),
                ]
            ]
        )
        await update.effective_message.reply_text(
            build_mail_status_html(),
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    if first_low in ("off", "unbind", "解绑", "none"):
        await _execute_bind_mail_to(update.effective_message, "off")
        return

    if first_low in ("to", "set", "bind", "绑定"):
        rest = " ".join(args[1:]).strip()
        if not rest:
            _set_pending(context, "bind_mail_to")
            kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("取消并返回", callback_data="i:cancel:notes")]]
            )
            await update.effective_message.reply_text(
                "<b>设置收件邮箱</b>\n\n"
                "请直接发送你的收件邮箱地址（支持逗号分隔多个地址，发送 <code>off</code> 可解绑）。\n"
                "5 分钟内有效。",
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        await _execute_bind_mail_to(update.effective_message, rest)
        return

    if "@" in first:
        await _execute_bind_mail_to(update.effective_message, " ".join(args))
        return

    await _run_manual_mail_send(update.effective_message, context, mode=first_low)


# ==================== Google 日历管理指令 ====================
CALENDAR_ICAL_GUIDE_HTML = (
    "<b>如何获取 Google 日历「iCal 秘密地址」</b>\n"
    "<blockquote>"
    "1. 电脑浏览器打开 <code>calendar.google.com</code>\n"
    "2. 左侧「我的日历」目标日历右侧点菜单 -> <b>设置和共享</b>\n"
    "3. 滑到底部「集成日历」-> 复制<b>iCal 格式的秘密地址</b>\n"
    "4. 直接发送：<code>/cal add 粘贴链接</code>（或 <code>/cal add 别名 粘贴链接</code>）"
    "</blockquote>"
)


async def _execute_add_calendar(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    raw_input: str,
) -> None:
    label, ics_url, is_public_guess, err = normalize_calendar_input(raw_input)
    if err:
        await message.reply_text(
            f"<b>无法添加日历</b>\n\n原因：{html.escape(err)}\n\n{CALENDAR_ICAL_GUIDE_HTML}",
            parse_mode=ParseMode.HTML,
        )
        return

    status_msg = await message.reply_text("正在连通并校验 Google 日历订阅...")
    text, fetch_err = await _fetch_single_ics_text(ics_url, client=get_http_client(context))
    if fetch_err or text is None:
        if is_public_guess:
            await status_msg.edit_text(
                f"<b>无法直接读取私人日历</b>（<code>{html.escape(label)}</code> 返回 {html.escape(fetch_err)}）\n\n"
                "Google 私人日历不会仅凭邮箱开放访问，请改用私有 iCal 链接（无需公开日历、永不过期）：\n\n"
                + CALENDAR_ICAL_GUIDE_HTML,
                parse_mode=ParseMode.HTML,
            )
        else:
            await status_msg.edit_text(
                f"<b>日历校验失败</b>\n\n原因：<code>{html.escape(fetch_err)}</code>\n"
                "请确认复制的是完整的「iCal 格式的秘密地址」（以 <code>https://</code> 开头且以 <code>.ics</code> 结尾）。",
                parse_mode=ParseMode.HTML,
            )
        return

    now = datetime.now(TIMEZONE)
    preview_events = parse_ics_events_in_window(
        text,
        now=now,
        calendar_label=label,
        window_hours=24,
        tz=TIMEZONE,
    )
    created, row = add_or_update_calendar_source(label, ics_url)
    verb = "已绑定" if created else "已更新"
    ev_lines: list[str] = []
    if preview_events:
        for ev in preview_events[:6]:
            badge, _, _ = _format_calendar_event_display(ev, now, show_calendar_name=False)
            ev_lines.append(f"• <code>{html.escape(badge)}</code>  {html.escape(ev['title'])}")
    else:
        ev_lines.append("<i>未来 24 小时暂无有效日程（邮件中无日程时会自动隐藏）。</i>")

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("查看日历管理", callback_data="p:cal"),
                InlineKeyboardButton("立即发测试邮件", callback_data="a:mail:today"),
            ]
        ]
    )
    await status_msg.edit_text(
        f"<b>Google 日历{verb}</b>\n\n"
        "<blockquote>"
        f"• 名称：<b>{html.escape(row['label'])}</b>（序号 #{row['idx']}）\n"
        f"• 地址：<code>{html.escape(row['masked_url'])}</code>\n"
        f"• 未来 24 小时日程（{len(preview_events)} 项）：\n"
        + "\n".join(ev_lines)
        + "</blockquote>\n\n"
        f"每日 {DAILY_MAIL_HOUR:02d}:{DAILY_MAIL_MINUTE:02d} 邮件将在倒计时下方自动展示未来 24 小时日程。",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_cal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    args = context.args or []
    if not args:
        sources = list_calendar_sources_indexed()
        if not sources:
            text, kb = build_calendar_panel_sync(events=[])
            await update.effective_message.reply_text(
                text + "\n\n" + CALENDAR_ICAL_GUIDE_HTML,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        status_msg = await update.effective_message.reply_text("正在刷新已绑定日历的未来 24 小时日程...")
        now = datetime.now(TIMEZONE)
        events, errors = await fetch_upcoming_calendar_events(
            now=now,
            client=get_http_client(context),
            window_hours=24,
        )
        text, kb = build_calendar_panel_sync(events=events, errors=errors, now=now)
        await status_msg.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    first = args[0].strip()
    first_low = first.lower()
    if first_low in ("add", "bind", "set", "添加", "绑定"):
        rest = " ".join(args[1:]).strip()
        if not rest:
            _set_pending(context, "add_cal")
            kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("取消并返回日历管理", callback_data="i:cancel:cal")]]
            )
            await update.effective_message.reply_text(
                "<b>添加 Google 日历</b>\n\n"
                "请直接发送你的 iCal 秘密链接（可选在前面加别名，如 <code>主日历 https://...basic.ics</code>）。\n\n"
                + CALENDAR_ICAL_GUIDE_HTML
                + "\n\n5 分钟内有效。",
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        await _execute_add_calendar(update.effective_message, context, rest)
        return

    if first_low in ("del", "rm", "remove", "unbind", "off", "删除", "移除", "解绑"):
        tokens = args[1:]
        if not tokens:
            await update.effective_message.reply_text(
                "请指定要移除的日历序号或名称（如 <code>/cal del 1</code> 或 <code>/cal del all</code>）。",
                parse_mode=ParseMode.HTML,
            )
            return
        removed, not_found = delete_calendar_sources_by_specs(tokens)
        if not removed:
            await update.effective_message.reply_text(
                "未找到匹配的已绑定日历，请发送 <code>/cal</code> 查看当前列表。",
                parse_mode=ParseMode.HTML,
            )
            return
        lines = [f"已移除 <b>{len(removed)}</b> 个日历："]
        for item in removed:
            lines.append(f"• <b>{html.escape(item['label'])}</b>")
        if not_found:
            lines.append(f"\n未匹配项：<code>{html.escape(', '.join(not_found))}</code>")
        await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)
        return

    if first_low in ("help", "guide", "教程", "帮助"):
        await update.effective_message.reply_text(CALENDAR_ICAL_GUIDE_HTML, parse_mode=ParseMode.HTML)
        return

    # 快捷方式：直接发送 /cal https://...ics 或 /cal 别名 https://...ics
    raw_rest = " ".join(args).strip()
    if "https://" in raw_rest.lower() or "http://" in raw_rest.lower() or "@" in raw_rest:
        await _execute_add_calendar(update.effective_message, context, raw_rest)
        return

    await update.effective_message.reply_text(
        "用法：<code>/cal</code>（查看与预览）、<code>/cal add [别名] &lt;iCal秘密链接&gt;</code> 或 <code>/cal del &lt;序号/名称/all&gt;</code>。",
        parse_mode=ParseMode.HTML,
    )


# ==================== 关键词过滤指令 ====================
async def _execute_add_block_multi(
    message,
    target_feeds: list[dict],
    keywords: list[str],
    post_kb: InlineKeyboardMarkup | None = None,
) -> None:
    if not target_feeds:
        await message.reply_text("未找到目标订阅源，请发送 <code>/list</code> 核对。", parse_mode=ParseMode.HTML, reply_markup=post_kb)
        return

    total_added = 0
    total_existed = 0
    total_purged = 0
    with get_db() as conn:
        for feed in target_feeds:
            fid = feed["id"]
            existing_lower = {
                row["keyword"].strip().lower()
                for row in conn.execute(
                    "SELECT keyword FROM feed_filters WHERE feed_id = ?", (fid,)
                ).fetchall()
            }
            for kw in keywords:
                if kw.lower() in existing_lower:
                    total_existed += 1
                    continue
                try:
                    conn.execute("INSERT INTO feed_filters (feed_id, keyword) VALUES (?, ?)", (fid, kw))
                    total_added += 1
                    existing_lower.add(kw.lower())
                    escaped_kw = escape_sql_like(kw.lower())
                    res = conn.execute(
                        "DELETE FROM articles WHERE feed_id = ? AND lower(title) LIKE ? ESCAPE '\\'",
                        (fid, f"%{escaped_kw}%"),
                    )
                    total_purged += res.rowcount or 0
                except sqlite3.IntegrityError:
                    total_existed += 1

    if len(target_feeds) == 1:
        f0 = target_feeds[0]
        head = f"针对「<b>[{f0['idx']}] {html.escape(f0['title'])}</b>」的屏蔽规则已更新："
    else:
        head = f"针对 <b>{len(target_feeds)}</b> 个订阅源的屏蔽规则已批量更新："
    reply_parts = [
        head,
        f"• 关键词：<code>{html.escape(', '.join(keywords))}</code>（新增 {total_added} 条 / 已存在跳过 {total_existed} 条）",
    ]
    if total_purged > 0:
        reply_parts.append(f"<i>（已追溯清理库中 {total_purged} 篇含屏蔽词的历史文章）</i>")
    await message.reply_text("\n".join(reply_parts), parse_mode=ParseMode.HTML, reply_markup=post_kb)


async def _execute_add_block(
    message,
    feed_id: int,
    keywords: list[str],
    post_kb: InlineKeyboardMarkup | None = None,
) -> None:
    target = [f for f in list_feeds_indexed() if f["id"] == feed_id]
    await _execute_add_block_multi(message, target, keywords, post_kb=post_kb)


async def cmd_block(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    if not context.args or len(context.args) < 2:
        await update.effective_message.reply_text(
            "格式错误，请使用：<code>/block &lt;源序号/名称/*&gt; &lt;关键词1&gt; [关键词2...]</code>\n"
            "<i>例：<code>/block 8 招聘 相亲</code>、<code>/block V2EX 推广</code>、<code>/block 8,14 广告</code> 或 <code>/block * 抽奖</code></i>",
            parse_mode=ParseMode.HTML,
        )
        return
    selector = context.args[0].strip()
    keywords = [kw.strip() for kw in context.args[1:] if kw.strip()]
    if not keywords:
        await update.effective_message.reply_text("请至少输入一个有效的屏蔽关键词。")
        return
    feeds = list_feeds_indexed()
    target_feeds = resolve_block_target_feeds(selector, feeds)
    if not target_feeds:
        await update.effective_message.reply_text(
            f"未找到匹配的订阅源「<code>{html.escape(selector)}</code>」，请发送 <code>/list</code> 核对连续序号或名称。",
            parse_mode=ParseMode.HTML,
        )
        return
    await _execute_add_block_multi(update.effective_message, target_feeds, keywords)


async def cmd_blocklist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    text, kb = build_filters_panel(0)
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    all_filters = list_filters_indexed()
    if not all_filters:
        await update.effective_message.reply_text("当前未设置任何屏蔽规则。")
        return

    raw_msg = update.effective_message.text or ""
    matched, unmatched = resolve_filter_selectors(raw_msg, all_filters, list_feeds_indexed())
    if not matched and not unmatched:
        await update.effective_message.reply_text(
            "支持批量解除屏蔽规则（序号与 <code>/blocklist</code> 一致，删后自动重排）：\n"
            "• <code>/unblock 1 3</code> 或 <code>/unblock 2-5</code>\n"
            "• <code>/unblock &lt;源序号或名称&gt; &lt;关键词&gt;</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    if not matched:
        await update.effective_message.reply_text(
            f"未找到匹配的屏蔽规则：<code>{html.escape(', '.join(unmatched))}</code>，请发送 <code>/blocklist</code> 核对。",
            parse_mode=ParseMode.HTML,
        )
        return

    removed = delete_filters_by_db_ids([r["id"] for r in matched])
    if len(removed) == 1:
        r0 = removed[0]
        lines = [
            f"已解除「<b>{html.escape(r0['feed_title'])}</b>」的屏蔽词：<code>{html.escape(r0['keyword'])}</code>。"
        ]
    else:
        lines = [f"<b>已批量解除 {len(removed)} 条屏蔽规则：</b>"]
        for r in removed:
            lines.append(f"• {html.escape(r['feed_title'])}：<code>{html.escape(r['keyword'])}</code>")
    if unmatched:
        lines.append(f"\n<i>未匹配跳过：<code>{html.escape(', '.join(unmatched))}</code></i>")
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


# ==================== OPML 文件并发导入 ====================
async def handle_opml_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    doc = update.effective_message.document
    if not doc:
        return
    filename = doc.file_name or ""
    if not (
        filename.lower().endswith((".opml", ".xml"))
        or doc.mime_type in ("text/x-opml", "application/xml", "text/xml")
    ):
        return

    status_msg = await update.effective_message.reply_text(
        f"检测到 OPML 文件「{html.escape(filename)}」，正在解析...",
        parse_mode=ParseMode.HTML,
    )
    try:
        tg_file = await context.bot.get_file(doc.file_id)
        content_bytes = await tg_file.download_as_bytearray()
        root = ET.fromstring(bytes(content_bytes))

        extracted_feeds = []
        seen_urls = set()
        for outline in root.iter("outline"):
            raw_xml_url = (
                outline.get("xmlUrl") or outline.get("xmlurl") or outline.get("url") or ""
            ).strip()
            if is_supported_feed_url(raw_xml_url):
                xml_url = normalize_feed_url(raw_xml_url)
                if xml_url not in seen_urls:
                    seen_urls.add(xml_url)
                    title = (outline.get("title") or outline.get("text") or xml_url).strip()
                    extracted_feeds.append({"title": title, "url": xml_url})

        if not extracted_feeds:
            await status_msg.edit_text("未能在该文件中找到有效的 RSS/Atom 订阅节点。")
            return

        with get_db() as conn:
            existing_urls = {row["url"] for row in conn.execute("SELECT url FROM feeds").fetchall()}

        to_probe = [f for f in extracted_feeds if f["url"] not in existing_urls]
        already_in_db = len(extracted_feeds) - len(to_probe)

        if not to_probe:
            await status_msg.edit_text(
                f"共解析出 {len(extracted_feeds)} 个订阅源，已全部在库中，无需重复导入。"
            )
            return

        await status_msg.edit_text(
            f"共解析出 {len(extracted_feeds)} 个订阅源。\n"
            f"• 已在库中：{already_in_db} 个\n"
            f"• 正在并发探测连通性：{len(to_probe)} 个，请主人稍候..."
        )

        http_client = get_http_client(context)
        sem = asyncio.Semaphore(POLL_CONCURRENCY)

        async def _probe_single(item: dict):
            async with sem:
                res = await fetch_feed(item["url"], client=http_client, timeout=10.0)
                if res.status == "ok" and res.feed is not None:
                    real_title = (getattr(res.feed.feed, "title", None) or item["title"]).strip()
                    return {
                        "url": item["url"],
                        "title": real_title,
                        "valid": True,
                        "res": res,
                    }
                return {
                    "url": item["url"],
                    "title": item["title"],
                    "valid": False,
                    "err": res.error or "未知错误",
                }

        probe_results = await asyncio.gather(*(_probe_single(item) for item in to_probe))

        success_list: list[str] = []
        failed_list: list[tuple[str, str]] = []
        now = datetime.now(TIMEZONE)
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        since_24h = now - timedelta(days=1)

        with get_db() as conn:
            cur = conn.cursor()
            filters_map = load_filters_map(conn)
            for r in probe_results:
                if r["valid"]:
                    try:
                        res = r["res"]
                        cur.execute(
                            """
                            INSERT INTO feeds (title, url, etag, last_modified, last_fetched_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (r["title"], r["url"], res.etag, res.last_modified, now_str),
                        )
                        feed_id = cur.lastrowid
                        success_list.append(r["title"])
                        _save_feed_entries(
                            conn, feed_id, res.feed.entries, now, since_24h, filters_map
                        )
                    except sqlite3.IntegrityError:
                        pass
                else:
                    failed_list.append((r["title"], r["err"]))
            conn.commit()

        report = [
            "<b>OPML 批量导入结果</b>",
            f"• 成功入库：<b>{len(success_list)}</b> 个源",
            f"• 已在库中跳过：{already_in_db} 个源",
            f"• 探测失败：{len(failed_list)} 个源",
        ]
        if failed_list:
            report.append("\n<b>探测失败清单（前 5 项）：</b>")
            for t, e in failed_list[:5]:
                report.append(f"- {html.escape(t)}：<code>{html.escape(str(e))}</code>")
        if success_list:
            report.append(
                f"\n<i>新订阅源的最新动态已进入待发池，今晚 {EVENING_DIGEST_HOUR:02d}:{EVENING_DIGEST_MINUTE:02d} 准时送达。</i>"
            )

        post_kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("查看订阅管理", callback_data="p:feeds:0"),
                    InlineKeyboardButton("控制中心", callback_data="p:home"),
                ]
            ]
        )
        await status_msg.edit_text("\n".join(report), parse_mode=ParseMode.HTML, reply_markup=post_kb)
    except Exception as exc:
        logger.exception("处理 OPML 文件异常")
        await status_msg.edit_text(
            f"处理 OPML 文件时发生异常：<code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )


# ==================== 引导式文字输入与控制中心回调分发 ====================
async def handle_pending_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """承接控制中心发起的引导式添加操作（仅在有效待输入态响应，日常消息静默忽略）"""
    user = update.effective_user
    if not user or user.id != ADMIN_USER_ID or not update.effective_message:
        return
    pending = _get_pending(context)
    if not pending:
        return

    raw_text = (update.effective_message.text or "").strip()
    if not raw_text:
        return

    action_type = pending.get("type")
    if action_type == "add_feed":
        urls = extract_feed_urls(raw_text)
        if not urls:
            cancel_kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("取消并返回订阅管理", callback_data="i:cancel:feeds")]]
            )
            await update.effective_message.reply_text(
                "未识别到有效链接（需以 <code>http://</code>、<code>https://</code>、<code>rsshub://</code> 或 <code>bgm://</code> 开头，支持一次发送多行），请重新发送或点击取消：",
                parse_mode=ParseMode.HTML,
                reply_markup=cancel_kb,
            )
            return
        _clear_pending(context)
        post_kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("继续添加", callback_data="i:add_feed"),
                    InlineKeyboardButton("订阅管理", callback_data="p:feeds:0"),
                ],
                [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
            ]
        )
        await _execute_add_feeds_batch(update.effective_message, context, urls, post_kb=post_kb)
        return

    if action_type == "add_target":
        post_kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("继续添加", callback_data="i:add_target"),
                    InlineKeyboardButton("查看日程看板", callback_data="p:targets"),
                ],
                [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
            ]
        )
        ok, err_msg = await _execute_add_target(
            update.effective_message, raw_text, post_kb=post_kb
        )
        if ok:
            _clear_pending(context)
        else:
            cancel_kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("取消并返回日程看板", callback_data="i:cancel:targets")]]
            )
            await update.effective_message.reply_text(
                f"{html.escape(err_msg or '输入有误')}\n请重新输入，或点击下方取消：",
                parse_mode=ParseMode.HTML,
                reply_markup=cancel_kb,
            )
        return

    if action_type == "add_block":
        feed_id = int(pending.get("feed_id", 0))
        keywords = [kw.strip() for kw in raw_text.split() if kw.strip()]
        if not keywords:
            return
        _clear_pending(context)
        post_kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("继续添加屏蔽词", callback_data="p:fpick:0"),
                    InlineKeyboardButton("屏蔽过滤", callback_data="p:filters:0"),
                ],
                [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
            ]
        )
        await _execute_add_block(update.effective_message, feed_id, keywords, post_kb=post_kb)
        return

    if action_type == "bind_cf":
        handle_in = raw_text.split()[0].strip()
        if handle_in.lower() in ("off", "unbind", "解绑", "none"):
            _clear_pending(context)
            set_cf_handle("")
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("返回竞赛面板", callback_data="p:acm")]])
            await update.effective_message.reply_text("已解绑 Codeforces 账号。", reply_markup=kb)
            return
        if not is_valid_oj_handle(handle_in):
            cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton("取消并返回", callback_data="i:cancel:acm")]])
            await update.effective_message.reply_text(
                "Handle 格式有误（仅支持英文、数字、下划线、点或短横线），请重新发送：",
                reply_markup=cancel_kb,
            )
            return
        _clear_pending(context)
        await _execute_bind_cf(update.effective_message, context, handle_in)
        return

    if action_type == "bind_ac":
        handle_in = raw_text.split()[0].strip()
        if handle_in.lower() in ("off", "unbind", "解绑", "none"):
            _clear_pending(context)
            set_atcoder_handle("")
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("返回竞赛面板", callback_data="p:acm")]])
            await update.effective_message.reply_text("已解绑 AtCoder 账号。", reply_markup=kb)
            return
        if not is_valid_oj_handle(handle_in):
            cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton("取消并返回", callback_data="i:cancel:acm")]])
            await update.effective_message.reply_text(
                "AtCoder 用户名格式有误（仅支持英文、数字、下划线或短横线），请重新发送：",
                reply_markup=cancel_kb,
            )
            return
        _clear_pending(context)
        await _execute_bind_atcoder(update.effective_message, context, handle_in)
        return

    if action_type == "bind_lc":
        handle_in = raw_text.split()[0].strip()
        if handle_in.lower() in ("off", "unbind", "解绑", "none"):
            _clear_pending(context)
            set_leetcode_handle("")
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("返回竞赛面板", callback_data="p:acm")]])
            await update.effective_message.reply_text("已解绑 LeetCode 账号。", reply_markup=kb)
            return
        if not is_valid_oj_handle(handle_in):
            cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton("取消并返回", callback_data="i:cancel:acm")]])
            await update.effective_message.reply_text(
                "LeetCode 用户名格式有误（仅支持英文、数字、下划线、点或短横线），请重新发送：",
                reply_markup=cancel_kb,
            )
            return
        _clear_pending(context)
        await _execute_bind_leetcode(update.effective_message, context, handle_in)
        return

    if action_type == "add_note":
        _clear_pending(context)
        await _execute_add_note(update.effective_message, raw_text)
        return

    if action_type == "bind_mail_to":
        clean_low = raw_text.strip().lower()
        if clean_low in ("off", "unbind", "clear", "解绑", "none"):
            _clear_pending(context)
            await _execute_bind_mail_to(update.effective_message, "off")
            return
        valid, invalid = parse_mail_recipients_input(raw_text)
        if not valid or invalid:
            cancel_kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("取消并返回", callback_data="i:cancel:notes")]]
            )
            await update.effective_message.reply_text(
                "邮箱格式有误，请重新发送有效邮箱地址（如 <code>you@example.com</code>），或发送 <code>off</code> 解绑：",
                parse_mode=ParseMode.HTML,
                reply_markup=cancel_kb,
            )
            return
        _clear_pending(context)
        await _execute_bind_mail_to(update.effective_message, raw_text)
        return

    if action_type == "add_cal":
        _clear_pending(context)
        await _execute_add_calendar(update.effective_message, context, raw_text)
        return


LEGACY_CALLBACK_MAP = {
    "menu_digest": "a:dg:daily",
    "menu_weekly": "a:dg:weekly",
    "menu_monthly": "a:dg:monthly",
    "menu_annual": "a:dg:annual",
    "menu_poll": "a:poll",
    "menu_status": "p:status",
    "menu_list": "p:feeds:0",
    "menu_targets": "p:targets",
    "menu_blocklist": "p:filters:0",
    "menu_export": "a:export",
    "menu_help": "p:help",
}

DIGEST_PREVIEW_LABELS = {
    "daily": "今日晚报",
    "weekly": "周度特刊",
    "monthly": "月度特刊",
    "annual": "年度史册特刊",
}


async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    if not await auth_check(update):
        await query.answer("未授权访问。", show_alert=True)
        return

    raw_data = query.data or ""
    if raw_data == "noop":
        await query.answer()
        return

    data = LEGACY_CALLBACK_MAP.get(raw_data, raw_data)
    parts = data.split(":")

    # ---- 一级/二级面板原地导航 ----
    if data == "p:home":
        _clear_pending(context)
        text, kb = build_home_panel(context)
        await _edit_panel(query, text, kb)
        return

    if data == "p:digests":
        _clear_pending(context)
        text, kb = build_digests_panel()
        await _edit_panel(query, text, kb)
        return

    if data == "p:acm":
        _clear_pending(context)
        await query.answer("正在刷新 ACM 战绩与实时赛程...")
        text, kb = await build_acm_panel(context, bypass_cache=False)
        try:
            await query.edit_message_text(
                text,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
        except BadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                raise
        return

    if data == "p:status":
        _clear_pending(context)
        text, kb = build_status_panel(context)
        await _edit_panel(query, text, kb)
        return

    if data == "p:help":
        _clear_pending(context)
        text, kb = build_help_panel()
        await _edit_panel(query, text, kb)
        return

    if data == "p:targets":
        _clear_pending(context)
        text, kb = build_targets_panel()
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "thist" and parts[2].isdigit():
        _clear_pending(context)
        text, kb = build_target_history_panel(page=int(parts[2]))
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "notes":
        _clear_pending(context)
        text, kb = build_notes_panel(parts[2])
        await _edit_panel(query, text, kb)
        return

    if data == "p:cal":
        _clear_pending(context)
        sources = list_calendar_sources_indexed()
        if sources:
            await query.answer("正在刷新未来 24 小时日历...")
            now = datetime.now(TIMEZONE)
            events, errors = await fetch_upcoming_calendar_events(
                now=now,
                client=get_http_client(context),
                window_hours=24,
            )
            text, kb = build_calendar_panel_sync(events=events, errors=errors, now=now)
            try:
                await query.edit_message_text(
                    text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
            except BadRequest as exc:
                if "message is not modified" not in str(exc).lower():
                    raise
        else:
            text, kb = build_calendar_panel_sync(events=[])
            await _edit_panel(query, text, kb)
        return

    if data == "p:cdel":
        _clear_pending(context)
        text, kb = build_calendar_del_panel()
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "cdel_ok" and parts[2].isdigit():
        _clear_pending(context)
        removed = delete_calendar_source_by_id(int(parts[2]))
        toast = f"已移除日历：{removed['label']}" if removed else "该日历已不存在"
        text, kb = build_calendar_panel_sync(events=None)
        await _edit_panel(query, text, kb, toast=toast)
        return

    if data == "p:tdel":
        _clear_pending(context)
        text, kb = build_targets_del_panel()
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "tdel_cf" and parts[2].isdigit():
        _clear_pending(context)
        text, kb = build_target_del_confirm_panel(int(parts[2]))
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "tdel_ok" and parts[2].isdigit():
        _clear_pending(context)
        t_id = int(parts[2])
        with get_db() as conn:
            row = conn.execute("SELECT title FROM countdown_targets WHERE id = ?", (t_id,)).fetchone()
            conn.execute("DELETE FROM countdown_targets WHERE id = ?", (t_id,))
        toast = f"已删除日程：{row['title']}" if row else "日程已不存在"
        text, kb = build_targets_panel()
        await _edit_panel(query, text, kb, toast=toast)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "feeds" and parts[2].isdigit():
        _clear_pending(context)
        _clear_fdel_selection(context)
        text, kb = build_feeds_panel(int(parts[2]))
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "fdel" and parts[2].isdigit():
        _clear_pending(context)
        sel = _get_fdel_selection(context)
        text, kb = build_feeds_del_panel(int(parts[2]), selected_ids=sel)
        await _edit_panel(query, text, kb)
        return

    if (
        len(parts) == 4
        and parts[0] == "p"
        and parts[1] == "ftog"
        and parts[2].isdigit()
        and parts[3].isdigit()
    ):
        _clear_pending(context)
        fid = int(parts[2])
        page = int(parts[3])
        sel = _get_fdel_selection(context)
        if fid in sel:
            sel.remove(fid)
            toast = f"已取消勾选（当前共选 {len(sel)} 个）"
        else:
            sel.add(fid)
            toast = f"已勾选（当前共选 {len(sel)} 个）"
        text, kb = build_feeds_del_panel(page, selected_ids=sel)
        await _edit_panel(query, text, kb, toast=toast)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "fclr" and parts[2].isdigit():
        _clear_pending(context)
        _clear_fdel_selection(context)
        text, kb = build_feeds_del_panel(int(parts[2]), selected_ids=set())
        await _edit_panel(query, text, kb, toast="已清空勾选")
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "fdel_cf" and parts[2].isdigit():
        _clear_pending(context)
        sel = _get_fdel_selection(context)
        if not sel:
            text, kb = build_feeds_del_panel(int(parts[2]), selected_ids=set())
            await _edit_panel(query, text, kb, toast="请先勾选至少一个订阅源")
            return
        text, kb = build_feeds_del_confirm_panel(sel, int(parts[2]))
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "fdel_ok" and parts[2].isdigit():
        _clear_pending(context)
        page = int(parts[2])
        sel = _get_fdel_selection(context)
        removed = delete_feeds_by_db_ids(list(sel))
        _clear_fdel_selection(context)
        toast = f"已移除 {len(removed)} 个订阅源并自动重排编号" if removed else "选中的订阅源已不存在"
        text, kb = build_feeds_panel(page)
        await _edit_panel(query, text, kb, toast=toast)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "filters" and parts[2].isdigit():
        _clear_pending(context)
        text, kb = build_filters_panel(int(parts[2]))
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "fpick" and parts[2].isdigit():
        _clear_pending(context)
        text, kb = build_filter_pick_feed_panel(int(parts[2]))
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "p" and parts[1] == "frem" and parts[2].isdigit():
        _clear_pending(context)
        text, kb = build_filters_rem_panel(int(parts[2]))
        await _edit_panel(query, text, kb)
        return

    if (
        len(parts) == 4
        and parts[0] == "p"
        and parts[1] == "frem_ok"
        and parts[2].isdigit()
        and parts[3].isdigit()
    ):
        _clear_pending(context)
        rid = int(parts[2])
        page = int(parts[3])
        with get_db() as conn:
            row = conn.execute("SELECT keyword FROM feed_filters WHERE id = ?", (rid,)).fetchone()
            conn.execute("DELETE FROM feed_filters WHERE id = ?", (rid,))
        toast = f"已解除屏蔽：{row['keyword']}" if row else "该规则已移除"
        text, kb = build_filters_rem_panel(page)
        await _edit_panel(query, text, kb, toast=toast)
        return

    # ---- 引导式输入流程 ----
    if data == "i:add_feed":
        _set_pending(context, "add_feed")
        text = (
            "<b>添加订阅源</b>\n\n"
            "请直接发送订阅地址，支持以下格式（也可直接拖入 <code>.opml</code> 文件）：\n"
            "• 标准 RSS/Atom：<code>https://example.com/feed.xml</code>\n"
            "• RSSHub 多节点容灾：<code>rsshub://路由路径</code>\n"
            "• Bangumi 全部小组直连：<code>bgm://groups</code>（或 <code>https://bgm.tv/group/discover</code>）\n\n"
            "<i>5 分钟内有效。</i>"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回订阅管理", callback_data="i:cancel:feeds")]]
        )
        await _edit_panel(query, text, kb)
        return

    if data == "i:add_target":
        _set_pending(context, "add_target")
        text = (
            "<b>添加日程倒数</b>\n\n"
            "请直接发送「<code>日期 [24h时间/时间段] 事项 [备注]</code>」（支持一次粘贴多行）：\n"
            "• <code>2026-12-23 15:05-16:40 线性代数 教学2B305</code>\n"
            "• <code>2027-01-04 15:10-16:45 思想道德与法治 | 教学3B401 闭卷</code>\n"
            "• <code>20270105 10:45-12:20 高等数学A（一） 教学2B101</code>\n"
            "• <code>12-23 期末考试</code>\n\n"
            "<i>支持 4 位/2 位年份与 8 位紧凑日期；每项日程会提前 24 小时提醒，同名事项将自动更新（5 分钟内有效）。</i>"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回日程看板", callback_data="i:cancel:targets")]]
        )
        await _edit_panel(query, text, kb)
        return

    if data == "i:add_note":
        _set_pending(context, "add_note")
        text = (
            "<b>新增日常记录</b>\n\n"
            "请直接发送要记录的内容（支持多行），发送后将附带当前北京时间存入今日记录。\n\n"
            "5 分钟内有效。"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回日常记录", callback_data="i:cancel:notes")]]
        )
        await _edit_panel(query, text, kb)
        return

    if data == "i:bind_mail_to":
        _set_pending(context, "bind_mail_to")
        cur_recs = get_mail_recipients()
        cur_hint = (
            f"当前收件邮箱：<code>{html.escape(', '.join(mask_email_address(a) for a in cur_recs))}</code>\n\n"
            if cur_recs
            else ""
        )
        text = (
            "<b>设置收件邮箱</b>\n\n"
            f"{cur_hint}"
            "请直接发送你的收件邮箱地址（如 <code>you@example.com</code>）：\n"
            "• 绑定或更换：直接发送邮箱地址（多个地址可用逗号或空格分隔）\n"
            "• 解除绑定：发送 <code>off</code>\n\n"
            "5 分钟内有效。"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回日常记录", callback_data="i:cancel:notes")]]
        )
        await _edit_panel(query, text, kb)
        return

    if data == "i:add_cal":
        _set_pending(context, "add_cal")
        text = (
            "<b>添加 Google 日历</b>\n\n"
            "请直接发送你的 iCal 秘密链接（可选在前面加别名，如 <code>主日历 https://...basic.ics</code>）：\n\n"
            + CALENDAR_ICAL_GUIDE_HTML
            + "\n\n5 分钟内有效。"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回日历管理", callback_data="i:cancel:cal")]]
        )
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "i" and parts[1] == "add_block" and parts[2].isdigit():
        fid = int(parts[2])
        row = next((f for f in list_feeds_indexed() if f["id"] == fid), None)
        if not row:
            text, kb = build_filters_panel(0)
            await _edit_panel(query, text, kb, toast="该订阅源已不存在")
            return
        _set_pending(context, "add_block", feed_id=fid, feed_title=row["title"])
        text = (
            "<b>添加屏蔽词 · 第 2/2 步</b>\n\n"
            f"已选择订阅源：<b>[{row['idx']}] {html.escape(row['title'])}</b>\n\n"
            "请直接发送要屏蔽的标题关键词（多个词用空格分隔），\n"
            "保存后将同步追溯清理库中已收录的含词文章。\n\n"
            "<i>示例：<code>招聘 相亲 广告</code>（5 分钟内有效）</i>"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回屏蔽过滤", callback_data="i:cancel:filters")]]
        )
        await _edit_panel(query, text, kb)
        return

    if data == "i:bind_cf":
        _set_pending(context, "bind_cf")
        cur_cf = get_cf_handle()
        cur_hint = f"当前已绑定：<code>{html.escape(cur_cf)}</code>\n\n" if cur_cf else ""
        text = (
            "<b>绑定 Codeforces 账号</b>\n\n"
            f"{cur_hint}"
            "请直接发送你的 Codeforces <b>Handle</b>（即个人主页 <code>codeforces.com/profile/后面的名字</code>）：\n"
            "• 绑定或换绑：直接发送用户名\n"
            "• 解除绑定：发送 <code>off</code>\n\n"
            "<i>5 分钟内有效。</i>"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回竞赛面板", callback_data="i:cancel:acm")]]
        )
        await _edit_panel(query, text, kb)
        return

    if data == "i:bind_ac":
        _set_pending(context, "bind_ac")
        cur_ac = get_atcoder_handle()
        cur_hint = f"当前已绑定：<code>{html.escape(cur_ac)}</code>\n\n" if cur_ac else ""
        text = (
            "<b>绑定 AtCoder 账号</b>\n\n"
            f"{cur_hint}"
            "请直接发送你的 AtCoder <b>用户名</b>（即个人主页 <code>atcoder.jp/users/后面的名字</code>）：\n"
            "• 绑定或换绑：直接发送用户名\n"
            "• 解除绑定：发送 <code>off</code>\n\n"
            "<i>5 分钟内有效。</i>"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回竞赛面板", callback_data="i:cancel:acm")]]
        )
        await _edit_panel(query, text, kb)
        return

    if data == "i:bind_lc":
        _set_pending(context, "bind_lc")
        cur_lc = get_leetcode_handle()
        cur_hint = f"当前已绑定：<code>{html.escape(cur_lc)}</code>\n\n" if cur_lc else ""
        text = (
            "<b>绑定 LeetCode 国际站账号</b>\n\n"
            f"{cur_hint}"
            "请直接发送你的 LeetCode <b>用户名</b>（即个人主页 <code>leetcode.com/u/后面的名字</code>）：\n"
            "• 绑定或换绑：直接发送用户名\n"
            "• 解除绑定：发送 <code>off</code>\n\n"
            "<i>5 分钟内有效。</i>"
        )
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("取消并返回竞赛面板", callback_data="i:cancel:acm")]]
        )
        await _edit_panel(query, text, kb)
        return

    if len(parts) == 3 and parts[0] == "i" and parts[1] == "cancel":
        _clear_pending(context)
        target = parts[2]
        if target == "feeds":
            text, kb = build_feeds_panel(0)
        elif target == "targets":
            text, kb = build_targets_panel()
        elif target == "notes":
            text, kb = build_notes_panel("today")
        elif target == "cal":
            text, kb = build_calendar_panel_sync(events=None)
        elif target == "filters":
            text, kb = build_filters_panel(0)
        elif target == "acm":
            await query.answer("已取消输入")
            text, kb = await build_acm_panel(context, bypass_cache=False)
            try:
                await query.edit_message_text(
                    text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
            except BadRequest:
                pass
            return
        else:
            text, kb = build_home_panel(context)
        await _edit_panel(query, text, kb, toast="已取消输入")
        return

    # ---- 早报原地刷新（兼容新版 m:ref:<pv> 与历史消息 m:ref/swap:<pid>:<pv>） ----
    if parts[0] == "m" and (
        (len(parts) == 3 and parts[1] == "ref" and parts[2] in ("0", "1"))
        or (len(parts) == 4 and parts[1] in ("ref", "swap") and parts[3] in ("0", "1"))
    ):
        _clear_pending(context)
        is_pv = parts[-1] == "1"
        toast_txt = "今日一题已移除，已刷新早报" if parts[1] == "swap" else "正在刷新早报..."
        await query.answer(toast_txt)
        text, kb = await build_morning_digest_payload(
            context,
            is_preview=is_pv,
            bypass_contest_cache=False,
        )
        try:
            await query.edit_message_text(
                text,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
        except BadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                raise
        return

    if data == "a:morning":
        _clear_pending(context)
        await query.answer("正在为主人整理今日早报...")
        await _run_morning_preview(update, context)
        return

    if len(parts) == 3 and parts[0] == "a" and parts[1] == "mail" and parts[2] in ("today", "yesterday", "morning", "auto"):
        _clear_pending(context)
        await query.answer("正在发送邮件...")
        await _run_manual_mail_send(query.message, context, mode=parts[2])
        return

    # ---- 即时执行类动作 ----
    if data == "a:poll":
        _clear_pending(context)
        await query.answer("正在抓取全部订阅源...")
        try:
            await query.edit_message_text(
                "<b>订阅源即时抓取中...</b>\n\n<i>正在并发扫描全部订阅源，请稍候。</i>",
                parse_mode=ParseMode.HTML,
            )
        except BadRequest:
            pass
        summary = await poll_all_feeds(client=get_http_client(context), force_refresh=False)
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("预览今日晚报", callback_data="a:dg:daily"),
                    InlineKeyboardButton("系统状态详情", callback_data="p:status"),
                ],
                [InlineKeyboardButton("返回控制中心", callback_data="p:home")],
            ]
        )
        await query.edit_message_text(
            _format_poll_summary_html(summary),
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    if data == "a:export":
        _clear_pending(context)
        await query.answer("正在生成 OPML 订阅文件...")
        await cmd_export(update, context)
        return

    if len(parts) == 3 and parts[0] == "a" and parts[1] == "dg" and parts[2] in DIGEST_PREVIEW_LABELS:
        _clear_pending(context)
        rt = parts[2]
        label = DIGEST_PREVIEW_LABELS[rt]
        await query.answer(f"正在生成{label}预览...")
        await _run_digest_preview(update, context, rt, label)
        return

    await query.answer("该按钮已过期，请发送 /menu 打开最新控制中心。", show_alert=True)


# ==================== 自托管单页静态长报引擎（原生 WebApp · 零 Cocoon · 零分卷） ====================
def is_web_digest_enabled() -> bool:
    return bool(DIGEST_WEB_DIR and DIGEST_WEB_BASE_URL)


def _group_articles_for_digest(valid_articles: list[dict]) -> list[dict]:
    master_articles: list[dict] = []
    grouped: dict[int, dict] = {}
    for art in valid_articles:
        f_id = art["feed_id"]
        if is_master_feed(f_id, art["feed_url"]):
            master_articles.append(art)
            continue
        if f_id not in grouped:
            grouped[f_id] = {"name": art["feed_title"], "items": []}
        grouped[f_id]["items"].append(art)

    source_groups: list[dict] = []
    if master_articles:
        source_groups.append({"name": "主人专栏", "items": master_articles})
    for _, data in sorted(
        grouped.items(),
        key=lambda kv: (
            1 if len(kv[1]["items"]) >= WEB_DIGEST_AUTO_FOLD_THRESHOLD else 0,
            kv[0],
        ),
    ):
        source_groups.append(data)
    return source_groups


_WEB_SOURCE_ACCENTS: list[tuple[str, str]] = [
    ("#b86b52", "#da9b84"),  # Morandi Terracotta
    ("#5c7e6e", "#8fb5a3"),  # Morandi Sage
    ("#5b7a94", "#92b0c9"),  # Morandi Slate Blue
    ("#8f7556", "#c2aa8c"),  # Morandi Oat Brown
    ("#7c6d8a", "#b2a4bf"),  # Morandi Dusty Mauve
    ("#4d7777", "#84aeae"),  # Morandi Pine Teal
    ("#a66a73", "#cf98a0"),  # Morandi Dusty Rose
    ("#737d58", "#a3ad88"),  # Morandi Olive
]
_WEB_MASTER_ACCENT: tuple[str, str] = ("#9e4f39", "#df8464")
WEB_DIGEST_AUTO_FOLD_THRESHOLD = 40


def _extract_web_domain(link: str) -> str:
    try:
        host = (urlparse(link or "").hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def _split_title_tag(title: str) -> tuple[str, str]:
    """提取 Bangumi [小组名] 或 Show HN: / Ask HN: 等前置标签用于精致内联徽章展示"""
    s = (title or "").strip()
    if s.startswith("[") and "]" in s:
        end = s.find("]")
        tag = s[1:end].strip()
        rest = s[end + 1 :].strip()
        if 1 <= len(tag) <= 18 and rest:
            return tag, rest
    for prefix in ("Show HN:", "Ask HN:", "Launch HN:", "Tell HN:"):
        if s.startswith(prefix):
            rest = s[len(prefix) :].strip()
            if rest:
                return prefix[:-1], rest
    return "", s


def _source_monogram(name: str, is_master: bool) -> str:
    if is_master:
        return "主"
    for ch in (name or "").strip():
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff":
            return ch.upper()
    return "N"


def render_web_digest_html(
    page_title: str,
    valid_articles: list[dict],
) -> str:
    """生成 Anthropic 暖纸刊物 × 莫兰迪矿物色 × Apple 克制排印单页 WebApp 阅读器（划线消隐、原生合成音效、五阶全屏烟花、严格零 Emoji）"""
    source_groups = _group_articles_for_digest(valid_articles)
    total_articles = len(valid_articles)
    total_sources = len(source_groups)

    symbol_sprite = (
        '<svg width="0" height="0" style="position:absolute;width:0;height:0;overflow:hidden" aria-hidden="true">'
        '<symbol id="i-chk" viewBox="0 0 18 18">'
        '<path d="M6.9 13.4 2.8 9.3l1.1-1.1 3 3 7.2-7.2 1.1 1.1z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-srch" viewBox="0 0 24 24">'
        '<path d="M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-clr" viewBox="0 0 20 20">'
        '<path d="M15.3 5.7 14.3 4.7 10 9 5.7 4.7 4.7 5.7 9 10l-4.3 4.3 1 1L10 11l4.3 4.3 1-1L11 10z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-up" viewBox="0 0 24 24">'
        '<path d="M12 5.4 5.6 11.8l1.4 1.4 4-4V19h2V9.2l4 4 1.4-1.4z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-ext" viewBox="0 0 18 18">'
        '<path d="M5.2 12.8 11.6 6.4V11h1.5V3.9H6v1.5h4.6L4.2 11.8z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-chev" viewBox="0 0 20 20">'
        '<path d="M5.7 7.7 10 12l4.3-4.3 1.1 1.1L10 14.2 4.6 8.8z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-sun" viewBox="0 0 24 24">'
        '<path d="M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zm0-4.5h-1v2.5h2V2.5h-1zm0 16.5h-1v2.5h2V19h-1zM4.2 5.6l1.8 1.8 1.4-1.4-1.8-1.8-1.4 1.4zm12.4 12.4 1.8 1.8 1.4-1.4-1.8-1.8-1.4 1.4zM2.5 11v2H5v-2H2.5zm16.5 0v2h2.5v-2H19zM5.6 19.8l1.8-1.8-1.4-1.4-1.8 1.8 1.4 1.4zm12.4-12.4 1.8-1.8-1.4-1.4-1.8 1.8 1.4 1.4z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-moon" viewBox="0 0 24 24">'
        '<path d="M12.2 3.1a8.8 8.8 0 1 0 8.7 10.6 7.1 7.1 0 0 1-8.7-10.6z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-vol-on" viewBox="0 0 24 24">'
        '<path d="M14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77zm2.5 8.77c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM3 9v6h4l5 5V4L7 9H3z" fill="currentColor"/>'
        "</symbol>"
        '<symbol id="i-vol-off" viewBox="0 0 24 24">'
        '<path d="M16.5 12c0-1.77-1.02-3.29-2.5-4.03v2.21l2.45 2.45c.03-.2.05-.41.05-.63zm2.5 0c0 .94-.2 1.82-.54 2.64l1.51 1.51C20.63 14.91 21 13.5 21 12c0-4.28-2.99-7.86-7-8.77v2.06c2.89.86 5 3.54 5 6.71zM4.27 3L3 4.27 7.73 9H3v6h4l5 5v-6.73l4.25 4.25c-.67.52-1.42.93-2.25 1.18v2.06c1.38-.31 2.63-.95 3.69-1.81L19.73 21 21 19.73l-9-9L4.27 3zM12 4L9.91 6.09 12 8.18V4z" fill="currentColor"/>'
        "</symbol>"
        "</svg>"
    )
    pill_chk = '<svg class="pill-ico" aria-hidden="true"><use href="#i-chk"/></svg>'
    ext_ico = '<svg class="ext-ico" aria-hidden="true"><use href="#i-ext"/></svg>'
    chev_ico = '<svg class="chev-ico" aria-hidden="true"><use href="#i-chev"/></svg>'

    filter_pills = [
        f'<button type="button" class="pill active" data-src="all" aria-pressed="true">'
        f'{pill_chk}<span class="pill-lbl">全部</span><span class="cnt">{total_articles}</span></button>'
    ]
    section_blocks: list[str] = []
    accent_idx = 0

    for idx, group in enumerate(source_groups):
        src_key = f"s{idx}"
        name = group["name"]
        is_master = name == "主人专栏"
        items = group["items"]

        if is_master:
            acc_l, acc_d = _WEB_MASTER_ACCENT
        else:
            acc_l, acc_d = _WEB_SOURCE_ACCENTS[accent_idx % len(_WEB_SOURCE_ACCENTS)]
            accent_idx += 1
        acc_style = f"--al:{acc_l};--ad:{acc_d}"

        filter_pills.append(
            f'<button type="button" class="pill{" pill-master" if is_master else ""}" '
            f'data-src="{src_key}" style="{acc_style}" aria-pressed="false">'
            f'{pill_chk}<span class="pill-dot" aria-hidden="true"></span>'
            f'<span class="pill-lbl">{html.escape(name)}</span>'
            f'<span class="cnt">{len(items)}</span></button>'
        )

        li_html_parts: list[str] = []
        last_i = len(items) - 1
        for i_art, art in enumerate(items):
            ts_raw = format_article_timestamp(art.get("published_at", "")).strip("[]")
            raw_title = (art["art_title"] or "无标题").strip()
            tag_txt, clean_title = _split_title_tag(raw_title)
            domain = _extract_web_domain(art.get("link", ""))
            safe_link = html.escape(art["link"], quote=True)
            tag_html = f'<span class="inline-tag">{html.escape(tag_txt)}</span>' if tag_txt else ""
            dom_html = (
                f'<span class="meta-sep" aria-hidden="true">·</span>'
                f'<span class="dom">{html.escape(domain)}</span>'
                if domain
                else ""
            )
            seg_cls = "art-item"
            if i_art == 0:
                seg_cls += " seg-first"
            if i_art == last_i:
                seg_cls += " seg-last"
            li_html_parts.append(
                f'<li class="{seg_cls}">'
                f'<div class="art-wrap"><div class="art-card">'
                f'<button type="button" class="art-chk" aria-label="划掉此条">'
                f'<span class="chk-ring"><svg class="chk-mark" aria-hidden="true"><use href="#i-chk"/></svg></span>'
                f"</button>"
                f'<a class="art-row" href="{safe_link}" target="_blank" rel="noopener noreferrer">'
                f'<span class="art-body">'
                f'<span class="art-head">{tag_html}<span class="art-title">{html.escape(clean_title)}</span></span>'
                f'<span class="art-meta"><span class="ts">{html.escape(ts_raw)}</span>{dom_html}</span>'
                f"</span>"
                f'<span class="art-tail">'
                f'<span class="read-tag" title="链接已打开">已看</span>'
                f"{ext_ico}"
                f"</span>"
                f"</a>"
                f"</div></div>"
                f"</li>"
            )

        monogram = html.escape(_source_monogram(name, is_master))
        auto_folded = (not is_master) and len(items) >= WEB_DIGEST_AUTO_FOLD_THRESHOLD
        sec_cls = "feed-sec feed-master" if is_master else "feed-sec"
        if auto_folded:
            sec_cls += " folded"
        fold_expanded = "false" if auto_folded else "true"
        section_blocks.append(
            f'<section class="{sec_cls}" data-src="{src_key}" data-name="{html.escape(name.lower(), quote=True)}" data-label="{html.escape(name, quote=True)}" style="{acc_style}">'
            f'<div class="sec-head">'
            f'<div class="sec-id">'
            f'<span class="sec-mono" aria-hidden="true">{monogram}</span>'
            f'<div class="sec-titles"><h2>{html.escape(name)}</h2><span class="sec-read"></span></div>'
            f"</div>"
            f'<div class="sec-actions">'
            f'<span class="sec-cnt">{len(items)} 篇</span>'
            f'<button type="button" class="sec-clear" title="一键划掉本组全部" aria-label="一键划掉本组全部">全划</button>'
            f'<button type="button" class="sec-fold" aria-expanded="{fold_expanded}" aria-label="折叠或展开此来源">{chev_ico}</button>'
            f"</div>"
            f"</div>"
            f'<ul class="art-list">{"".join(li_html_parts)}</ul>'
            f"</section>"
        )

    if not section_blocks:
        body_main = '<div class="empty-box" role="status">过去 24 小时各订阅源均很安静，暂无新的公开动态。</div>'
        controls_html = ""
        hero_sub = "今日暂无新增公开动态"
        hero_right_html = ""
        footer_html = ""
    else:
        controls_html = (
            '<div class="controls" id="controls">'
            '<div class="search-bar">'
            '<svg class="search-ico" aria-hidden="true"><use href="#i-srch"/></svg>'
            '<input id="q" type="search" aria-label="搜索标题、来源或域名" placeholder="搜索标题、来源或域名..." autocomplete="off">'
            '<span id="match-stat" class="match-stat" aria-live="polite"></span>'
            '<button id="q-clear" type="button" class="clear-btn" aria-label="清除搜索" hidden>'
            '<svg aria-hidden="true"><use href="#i-clr"/></svg></button>'
            '<kbd class="kbd-hint" aria-hidden="true">/</kbd>'
            "</div>"
            f'<nav class="pills" id="pills" aria-label="按订阅源筛选">{"".join(filter_pills)}</nav>'
            "</div>"
        )
        body_main = (
            f'<main id="list">{"".join(section_blocks)}'
            '<div id="all-done-box" class="empty-box done-box" role="status" hidden>'
            '<p class="done-title">今日篇目已全部划清</p>'
            '<p class="done-sub">所有动态仅在本地标记完成，数据库保持完整。可切换上方「已划掉」随时回顾。</p>'
            '<button type="button" class="done-view-btn" id="view-done-btn">查看已划掉清单</button>'
            "</div>"
            '<div id="no-match" class="empty-box" role="status" hidden>当前筛选条件下暂无文章。</div>'
            "</main>"
        )
        hero_sub = f"共收录 {total_articles} 篇精选动态 · 来自 {total_sources} 个订阅源"
        hero_right_html = (
            '<div class="hero-panel">'
            '<div class="read-meter" title="本页划除进度">'
            '<svg class="read-ring" viewBox="0 0 36 36" aria-hidden="true">'
            '<circle class="ring-bg" cx="18" cy="18" r="15.5"/>'
            '<circle class="ring-fg" id="ring-fg" cx="18" cy="18" r="15.5" stroke-dasharray="97.4" stroke-dashoffset="97.4"/>'
            "</svg>"
            '<div class="meter-txt">'
            f'<span class="meter-val" id="read-stat">0 / {total_articles}</span>'
            '<span class="meter-lbl" id="read-pct">已划 0%</span>'
            "</div>"
            "</div>"
            '<div class="seg-switch" role="group" aria-label="视图筛选">'
            '<button type="button" class="seg-btn active" id="mode-all" aria-pressed="true">待看</button>'
            '<button type="button" class="seg-btn" id="unread-toggle" aria-pressed="false">已划掉</button>'
            "</div>"
            "</div>"
        )
        footer_html = (
            '<footer class="colophon">'
            f'<span class="col-note">本期共 {total_articles} 篇 · 点左侧圆圈划除，点标题阅读原文</span>'
            '<button type="button" class="col-reset" id="clear-read">恢复本页全部</button>'
            "</footer>"
        )

    safe_page_title = html.escape(page_title)
    display_title = page_title.replace("NewsFlash ", "", 1) if page_title.startswith("NewsFlash ") else page_title

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow, noarchive">
<title>{safe_page_title}</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script>
(function(){{
  var tg = window.Telegram && window.Telegram.WebApp;
  var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  var THEME_KEY = "nf_theme_v1";
  function getStored(){{
    try {{ var v = localStorage.getItem(THEME_KEY); return (v === "dark" || v === "light") ? v : ""; }} catch (e) {{ return ""; }}
  }}
  function applyMode(mode){{
    document.documentElement.dataset.theme = mode;
    document.documentElement.style.colorScheme = mode;
  }}
  function syncTheme(){{
    var manual = getStored();
    if (manual) {{ applyMode(manual); return; }}
    var dark = (tg && tg.colorScheme) ? tg.colorScheme === "dark" : Boolean(mq && mq.matches);
    applyMode(dark ? "dark" : "light");
  }}
  window.__nfSyncTheme = syncTheme;
  window.__nfToggleTheme = function(){{
    var next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try {{ localStorage.setItem(THEME_KEY, next); }} catch (e) {{}}
    applyMode(next);
    return next;
  }};
  syncTheme();
  if (tg && typeof tg.onEvent === "function") tg.onEvent("themeChanged", syncTheme);
  if (mq && typeof mq.addEventListener === "function") mq.addEventListener("change", syncTheme);
}})();
</script>
<style>
:root {{
  --bg-canvas: #faf8f4;
  --bg-sticky: rgba(250, 248, 244, 0.88);
  --card: #ffffff;
  --card-hover: #fdfbf7;
  --card-read: #f5f1e9;
  --card-border: rgba(38, 30, 22, 0.08);
  --card-border-strong: rgba(38, 30, 22, 0.16);
  --card-shadow: 0 1px 2px rgba(38, 30, 22, 0.035);
  --card-shadow-lg: 0 10px 30px -14px rgba(38, 30, 22, 0.10), 0 1px 3px rgba(38, 30, 22, 0.035);
  --ink: #1f1b17;
  --ink-2: #5c544b;
  --ink-3: #91877c;
  --primary: #c45d3e;
  --on-primary: #ffffff;
  --primary-soft: rgba(196, 93, 62, 0.10);
  --primary-ink: #9e4429;
  --track: #eae4d9;
  --master-bg: linear-gradient(135deg, #ffffff 0%, #faf5ef 100%);
  --hero-glow: radial-gradient(460px 240px at 94% -10%, rgba(196, 93, 62, 0.075), transparent 72%),
               radial-gradient(320px 190px at 78% 115%, rgba(143, 117, 86, 0.065), transparent 70%);
  --ring-track: rgba(38, 30, 22, 0.09);
  --font-serif: Georgia, "Times New Roman", "Songti SC", "Noto Serif SC", "Source Han Serif SC", serif;
  --md-spring-spatial: cubic-bezier(0.22, 1, 0.36, 1);
  --md-spring-shape: cubic-bezier(0.22, 1, 0.36, 1);
  --md-ease-effects: cubic-bezier(0.25, 0.1, 0.25, 1);
}}
:root[data-theme="dark"] {{
  --bg-canvas: #171513;
  --bg-sticky: rgba(23, 21, 19, 0.88);
  --card: #201d1a;
  --card-hover: #27231f;
  --card-read: #1b1815;
  --card-border: rgba(245, 238, 226, 0.078);
  --card-border-strong: rgba(245, 238, 226, 0.16);
  --card-shadow: 0 1px 3px rgba(0, 0, 0, 0.28);
  --card-shadow-lg: 0 14px 34px -14px rgba(0, 0, 0, 0.52), 0 1px 2px rgba(0, 0, 0, 0.26);
  --ink: #f2ece1;
  --ink-2: #b2a799;
  --ink-3: #7d7469;
  --primary: #df8464;
  --on-primary: #1f1410;
  --primary-soft: rgba(223, 132, 100, 0.14);
  --primary-ink: #f0ae94;
  --track: #2b2723;
  --master-bg: linear-gradient(135deg, #221e1b 0%, #27201c 100%);
  --hero-glow: radial-gradient(460px 240px at 94% -10%, rgba(223, 132, 100, 0.10), transparent 72%),
               radial-gradient(320px 180px at 78% 115%, rgba(194, 170, 140, 0.08), transparent 70%);
  --ring-track: rgba(245, 238, 226, 0.11);
}}
.pill, .feed-sec {{
  --acc: var(--al, var(--primary));
}}
:root[data-theme="dark"] .pill,
:root[data-theme="dark"] .feed-sec {{
  --acc: var(--ad, var(--primary));
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0;
  padding: 0;
  background: var(--bg-canvas);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  font-size: 15px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}}
.wrap {{
  max-width: 880px;
  width: 100%;
  margin: 0 auto;
  padding: clamp(16px, 3vw, 28px) clamp(12px, 3vw, 28px) 92px;
}}

/* ---- Masthead Hero ---- */
.hero {{
  position: relative;
  overflow: hidden;
  background: var(--hero-glow), var(--card);
  border: 1px solid var(--card-border);
  border-radius: 26px;
  padding: clamp(20px, 3.2vw, 28px) clamp(20px, 3.2vw, 30px);
  box-shadow: var(--card-shadow-lg);
}}
.hero-top {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}}
.eyebrow {{
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--primary);
}}
.eyebrow-dot {{
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--primary);
}}
.theme-btn {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 11px;
  border-radius: 14px;
  border: 1px solid var(--card-border);
  background: var(--bg-canvas);
  color: var(--ink-2);
  font-family: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 160ms var(--md-ease-effects), color 160ms var(--md-ease-effects), transform 200ms var(--md-spring-spatial);
}}
.theme-btn:hover {{
  color: var(--ink);
  border-color: var(--card-border-strong);
}}
.theme-btn:active {{
  transform: scale(0.94);
}}
.theme-btn svg {{
  width: 14px;
  height: 14px;
}}
.hero-utils {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
}}
.ico-vol-off {{ display: none; }}
.ico-vol-on {{ display: block; }}
.theme-btn.muted .ico-vol-off {{ display: block; }}
.theme-btn.muted .ico-vol-on {{ display: none; }}
.theme-btn.muted {{ opacity: 0.72; }}
.ico-sun {{ display: none; }}
.ico-moon {{ display: block; }}
:root[data-theme="dark"] .ico-sun {{ display: block; }}
:root[data-theme="dark"] .ico-moon {{ display: none; }}

.hero-main {{
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 18px 24px;
}}
.hero-copy {{
  min-width: 220px;
  flex: 1 1 280px;
}}
.hero h1 {{
  margin: 0;
  font-family: var(--font-serif);
  font-size: clamp(25px, 3.6vw, 33px);
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.22;
  color: var(--ink);
}}
.hero-sub {{
  margin: 8px 0 0;
  font-size: 13.5px;
  color: var(--ink-2);
  font-variant-numeric: tabular-nums;
}}
.hero-panel {{
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
}}
.read-meter {{
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 6px 14px 6px 8px;
  border-radius: 18px;
  background: var(--bg-canvas);
  border: 1px solid var(--card-border);
}}
.read-ring {{
  width: 34px;
  height: 34px;
  transform: rotate(-90deg);
}}
.ring-bg {{
  fill: none;
  stroke: var(--ring-track);
  stroke-width: 3.2;
}}
.ring-fg {{
  fill: none;
  stroke: var(--primary);
  stroke-width: 3.2;
  stroke-linecap: round;
  transition: stroke-dashoffset 380ms var(--md-ease-effects);
}}
.meter-txt {{
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}}
.meter-val {{
  font-size: 13px;
  font-weight: 700;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}}
.meter-lbl {{
  font-size: 11px;
  color: var(--ink-3);
  font-variant-numeric: tabular-nums;
}}
.seg-switch {{
  display: inline-flex;
  padding: 3px;
  border-radius: 16px;
  background: var(--track);
  gap: 2px;
}}
.seg-btn {{
  border: none;
  background: transparent;
  color: var(--ink-2);
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 600;
  padding: 6px 13px;
  border-radius: 13px;
  cursor: pointer;
  transition: background 180ms var(--md-ease-effects), color 180ms var(--md-ease-effects), box-shadow 180ms var(--md-ease-effects);
}}
.seg-btn:hover:not(.active) {{
  color: var(--ink);
}}
.seg-btn.active {{
  background: var(--card);
  color: var(--ink);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}}

/* ---- Sticky Controls ---- */
.controls {{
  position: sticky;
  top: 0;
  z-index: 20;
  margin: 14px calc(-1 * clamp(12px, 3vw, 28px)) 0;
  padding: 12px clamp(12px, 3vw, 28px) 12px;
  background: transparent;
  border-bottom: 1px solid transparent;
  transition: background 180ms var(--md-ease-effects), border-color 180ms var(--md-ease-effects), box-shadow 180ms var(--md-ease-effects);
}}
.controls.stuck {{
  background: var(--bg-sticky);
  backdrop-filter: blur(18px) saturate(1.4);
  -webkit-backdrop-filter: blur(18px) saturate(1.4);
  border-bottom-color: var(--card-border);
  box-shadow: 0 6px 20px -12px rgba(15, 23, 42, 0.16);
}}
@media (max-height: 520px) {{
  .controls {{ position: static; }}
}}
.search-bar {{
  display: flex;
  align-items: center;
  background: var(--card);
  border: 1px solid var(--card-border);
  box-shadow: var(--card-shadow);
  border-radius: 18px;
  min-height: 46px;
  padding: 0 12px 0 15px;
  gap: 10px;
  transition: border-color 180ms var(--md-ease-effects), box-shadow 200ms var(--md-ease-effects);
}}
.search-bar:hover {{
  border-color: var(--card-border-strong);
}}
.search-bar:focus-within {{
  border-color: var(--primary);
  box-shadow: 0 0 0 3px var(--primary-soft);
}}
.search-ico {{
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  color: var(--ink-3);
}}
#q {{
  flex: 1 1 auto;
  min-width: 0;
  border: none;
  background: transparent;
  color: var(--ink);
  font-size: 14.5px;
  font-family: inherit;
  outline: none;
  padding: 10px 0;
}}
#q::placeholder {{ color: var(--ink-3); }}
#q::-webkit-search-cancel-button {{ -webkit-appearance: none; }}
.kbd-hint {{
  flex: 0 0 auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-3);
  background: var(--bg-canvas);
  border: 1px solid var(--card-border);
  border-radius: 6px;
  padding: 1px 7px;
  line-height: 1.5;
}}
.search-bar:focus-within .kbd-hint {{ display: none; }}
.match-stat {{
  flex: 0 0 auto;
  font-size: 12px;
  font-weight: 600;
  color: var(--primary-ink);
  background: var(--primary-soft);
  padding: 2px 10px;
  border-radius: 10px;
  font-variant-numeric: tabular-nums;
}}
.match-stat:empty {{ display: none; }}
.clear-btn {{
  flex: 0 0 auto;
  width: 28px;
  height: 28px;
  border-radius: 14px;
  border: none;
  background: transparent;
  color: var(--ink-3);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
  transition: background 150ms var(--md-ease-effects), color 150ms var(--md-ease-effects), transform 200ms var(--md-spring-spatial);
}}
.clear-btn[hidden] {{ display: none; }}
.clear-btn svg {{ width: 15px; height: 15px; }}
.clear-btn:hover {{ background: var(--track); color: var(--ink); }}
.clear-btn:active {{ transform: scale(0.88); }}

.pills {{
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  padding-top: 10px;
}}
.pill {{
  display: inline-flex;
  align-items: center;
  flex: 0 1 auto;
  max-width: 100%;
  border: 1px solid var(--card-border);
  background: var(--card);
  color: var(--ink-2);
  padding: 5px 12px;
  border-radius: 18px;
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.35;
  cursor: pointer;
  user-select: none;
  box-shadow: 0 1px 1px rgba(15, 23, 42, 0.025);
  transition:
    border-radius 260ms var(--md-spring-shape),
    transform 200ms var(--md-spring-spatial),
    background 160ms var(--md-ease-effects),
    color 160ms var(--md-ease-effects),
    border-color 160ms var(--md-ease-effects);
}}
.pill:hover {{
  color: var(--ink);
  border-color: var(--card-border-strong);
  background: var(--card-hover);
}}
.pill:active {{ transform: scale(0.96); }}
.pill:focus-visible {{ outline: 2px solid var(--primary); outline-offset: 2px; }}
.pill-dot {{
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--acc);
  margin-right: 7px;
  flex: 0 0 auto;
  transition: width 200ms var(--md-ease-effects), margin 200ms var(--md-ease-effects), opacity 160ms var(--md-ease-effects);
}}
.pill-ico {{
  width: 0;
  height: 14px;
  opacity: 0;
  transform: scale(0.4);
  margin-right: 0;
  overflow: hidden;
  transition:
    width 220ms var(--md-spring-shape),
    margin-right 220ms var(--md-spring-shape),
    transform 240ms var(--md-spring-spatial),
    opacity 150ms var(--md-ease-effects);
}}
.pill.active {{
  background: var(--acc, var(--primary));
  color: #ffffff;
  border-color: transparent;
  border-radius: 10px;
  font-weight: 650;
  box-shadow: 0 3px 10px -4px color-mix(in srgb, var(--acc, var(--primary)) 55%, transparent);
}}
:root[data-theme="dark"] .pill.active {{
  color: #171513;
}}
.pill.active .pill-dot {{
  width: 0;
  margin-right: 0;
  opacity: 0;
}}
.pill.active .pill-ico {{
  width: 14px;
  margin-right: 5px;
  opacity: 1;
  transform: scale(1);
}}
.pill-lbl {{
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}}
.pill .cnt {{
  font-size: 11.5px;
  opacity: 0.72;
  margin-left: 6px;
  font-variant-numeric: tabular-nums;
}}

/* ---- Feed Chapters ---- */
.feed-sec {{
  margin-top: 28px;
}}
.sec-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 4px 10px;
  cursor: pointer;
  user-select: none;
}}
.sec-id {{
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}}
.sec-mono {{
  width: 28px;
  height: 28px;
  border-radius: 9px;
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 800;
  color: var(--acc);
  background: color-mix(in srgb, var(--acc) 13%, var(--card));
  border: 1px solid color-mix(in srgb, var(--acc) 22%, transparent);
}}
.sec-titles {{
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 2px 9px;
  min-width: 0;
}}
.sec-head h2 {{
  margin: 0;
  font-size: 16.5px;
  font-weight: 750;
  letter-spacing: -0.015em;
  color: var(--ink);
}}
.sec-read {{
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-3);
  font-variant-numeric: tabular-nums;
}}
.sec-read:empty {{ display: none; }}
.sec-actions {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}}
.sec-cnt {{
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  padding: 3px 10px;
  border-radius: 12px;
  background: color-mix(in srgb, var(--acc) 11%, var(--card));
  color: var(--acc);
}}
.sec-clear {{
  border: 1px solid var(--card-border);
  background: transparent;
  color: var(--ink-3);
  font-family: inherit;
  font-size: 11.5px;
  font-weight: 600;
  padding: 3px 9px;
  border-radius: 10px;
  cursor: pointer;
  transition: background 150ms var(--md-ease-effects), color 150ms var(--md-ease-effects), border-color 150ms var(--md-ease-effects), transform 160ms var(--md-spring-spatial);
}}
.sec-clear:hover {{
  background: var(--primary-soft);
  border-color: color-mix(in srgb, var(--primary) 30%, transparent);
  color: var(--primary-ink);
}}
.sec-clear:active {{
  transform: scale(0.94);
}}
.sec-clear[hidden] {{
  display: none;
}}
.sec-fold {{
  width: 28px;
  height: 28px;
  border-radius: 9px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--ink-3);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
  transition: background 150ms var(--md-ease-effects), color 150ms var(--md-ease-effects);
}}
.sec-fold:hover {{
  background: var(--card);
  border-color: var(--card-border);
  color: var(--ink);
}}
.chev-ico {{
  width: 17px;
  height: 17px;
  transition: transform 240ms var(--md-spring-spatial);
}}
.feed-sec.folded .chev-ico {{
  transform: rotate(-90deg);
}}
.feed-sec.folded .art-list {{
  display: none;
}}

/* ---- Two-Line M3E Editorial Article Cards ---- */
.art-list {{
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}}
.art-item {{
  position: relative;
  background: var(--card);
  border: 1px solid var(--card-border);
  border-radius: 8px;
  box-shadow: var(--card-shadow);
  content-visibility: auto;
  contain-intrinsic-size: auto 72px;
  overflow: hidden;
  transition:
    background 160ms var(--md-ease-effects),
    border-color 160ms var(--md-ease-effects),
    opacity 220ms var(--md-ease-effects),
    margin 220ms var(--md-ease-effects);
}}
.art-item.striking,
.art-item.collapsing {{
  content-visibility: visible;
}}
.art-wrap {{
  display: grid;
  grid-template-rows: 1fr;
  transition: grid-template-rows 240ms var(--md-spring-spatial), opacity 200ms var(--md-ease-effects);
}}
.art-item.collapsing .art-wrap {{
  grid-template-rows: 0fr;
  opacity: 0;
}}
.art-item.collapsing {{
  border-color: transparent;
  box-shadow: none;
  margin-top: -3px;
  pointer-events: none;
}}
.art-card {{
  min-height: 0;
  overflow: hidden;
  display: flex;
  align-items: stretch;
}}
.art-chk {{
  flex: 0 0 auto;
  width: 44px;
  border: none;
  background: transparent;
  padding: 0 0 0 12px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--ink-3);
  transition: transform 160ms var(--md-spring-spatial);
}}
.art-chk:active {{
  transform: scale(0.86);
}}
.art-chk:focus-visible {{
  outline: 2px solid var(--primary);
  outline-offset: -4px;
}}
.chk-ring {{
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 1.6px solid var(--card-border-strong);
  background: transparent;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition:
    background 180ms var(--md-ease-effects),
    border-color 180ms var(--md-ease-effects),
    transform 200ms var(--md-spring-spatial);
}}
.art-chk:hover .chk-ring {{
  border-color: var(--acc, var(--primary));
  background: color-mix(in srgb, var(--acc, var(--primary)) 10%, transparent);
}}
.chk-mark {{
  width: 12px;
  height: 12px;
  color: #ffffff;
  opacity: 0;
  transform: scale(0.45);
  transition: opacity 150ms var(--md-ease-effects), transform 200ms var(--md-spring-spatial);
}}
:root[data-theme="dark"] .chk-mark {{
  color: #171513;
}}
.art-item.striking .chk-ring,
.art-item.done .chk-ring {{
  background: var(--acc, var(--primary));
  border-color: var(--acc, var(--primary));
  transform: scale(1.04);
}}
.art-item.striking .chk-mark,
.art-item.done .chk-mark {{
  opacity: 1;
  transform: scale(1);
}}
.art-item::before {{
  content: "";
  position: absolute;
  left: 0;
  top: 10px;
  bottom: 10px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--acc);
  opacity: 0;
  transform: scaleY(0.35);
  transition: opacity 180ms var(--md-ease-effects), transform 220ms var(--md-spring-spatial);
}}
.art-item:hover::before {{
  opacity: 1;
  transform: scaleY(1);
}}
.feed-master .art-item {{
  background: var(--master-bg);
  border-color: color-mix(in srgb, var(--acc) 22%, var(--card-border));
}}
.feed-master .art-item::before {{
  opacity: 0.72;
  transform: scaleY(1);
}}
.art-item.seg-first {{
  border-top-left-radius: 18px;
  border-top-right-radius: 18px;
}}
.art-item.seg-last {{
  border-bottom-left-radius: 18px;
  border-bottom-right-radius: 18px;
}}
.art-item:hover {{
  background: var(--card-hover);
  border-color: var(--card-border-strong);
}}
.art-row {{
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 13px 16px 13px 10px;
  text-decoration: none;
  color: var(--ink);
  border-radius: inherit;
}}
.art-row:focus-visible {{
  outline: 2px solid var(--primary);
  outline-offset: -2px;
}}
.art-body {{
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: transform 200ms var(--md-spring-spatial);
}}
.art-row:hover .art-body {{
  transform: translateX(2px);
}}
.art-head {{
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px;
}}
.inline-tag {{
  display: inline-flex;
  align-items: center;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.3;
  padding: 1.5px 8px;
  border-radius: 7px;
  color: var(--acc);
  background: color-mix(in srgb, var(--acc) 12%, transparent);
  flex: 0 0 auto;
}}
.art-title {{
  position: relative;
  display: inline;
  font-size: 15.25px;
  font-weight: 540;
  line-height: 1.52;
  color: var(--ink);
  word-break: break-word;
  background-image: linear-gradient(currentColor, currentColor);
  background-position: 0 54%;
  background-repeat: no-repeat;
  background-size: 0% 1.5px;
  transition:
    color 160ms var(--md-ease-effects),
    opacity 180ms var(--md-ease-effects),
    background-size 220ms cubic-bezier(0.22, 1, 0.36, 1);
}}
.art-item.striking .art-title,
.art-item.done .art-title {{
  color: var(--ink-3);
  background-size: 100% 1.5px;
}}
.art-row:hover .art-title {{
  color: var(--primary);
}}
.art-meta {{
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 12px;
  color: var(--ink-3);
  line-height: 1.3;
}}
.ts {{
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11.8px;
  font-variant-numeric: tabular-nums;
}}
.meta-sep {{
  opacity: 0.55;
}}
.dom {{
  font-size: 11.8px;
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}}
.art-tail {{
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}}
.ext-ico {{
  width: 16px;
  height: 16px;
  color: var(--ink-3);
  opacity: 0;
  transform: translate(-3px, 3px);
  transition: opacity 160ms var(--md-ease-effects), transform 220ms var(--md-spring-spatial), color 160ms var(--md-ease-effects);
}}
.art-item:hover .ext-ico {{
  opacity: 0.85;
  transform: translate(0, 0);
  color: var(--primary);
}}
.read-tag {{
  display: none;
  align-items: center;
  gap: 3px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--primary-ink);
  background: var(--primary-soft);
  padding: 3px 9px;
  border-radius: 10px;
  cursor: pointer;
  transition: opacity 150ms var(--md-ease-effects);
}}
.read-tag:hover {{ opacity: 0.78; }}
.read-ico {{ width: 12px; height: 12px; }}

.art-item.read {{
  background: var(--card-read);
  box-shadow: none;
}}
.art-item.read:hover {{
  background: var(--card);
}}
.art-item.read .art-title {{
  color: var(--ink-2);
  opacity: 0.66;
}}
.art-item.read .inline-tag,
.art-item.read .art-meta {{
  opacity: 0.62;
}}
.art-item.read .read-tag {{
  display: inline-flex;
}}

.empty-box {{
  margin-top: 24px;
  padding: 34px 20px;
  text-align: center;
  color: var(--ink-2);
  background: var(--card);
  border: 1px solid var(--card-border);
  border-radius: 22px;
  font-size: 14.5px;
  font-weight: 500;
}}

.done-box {{
  padding: 40px 22px;
}}
.done-title {{
  margin: 0;
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 700;
  color: var(--ink);
}}
.done-sub {{
  margin: 8px auto 16px;
  max-width: 420px;
  font-size: 13.5px;
  color: var(--ink-2);
  line-height: 1.6;
}}
.done-view-btn {{
  border: 1px solid var(--card-border-strong);
  background: var(--bg-canvas);
  color: var(--ink);
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  padding: 8px 16px;
  border-radius: 14px;
  cursor: pointer;
  transition: background 150ms var(--md-ease-effects), border-color 150ms var(--md-ease-effects);
}}
.done-view-btn:hover {{
  background: var(--primary-soft);
  border-color: var(--primary);
  color: var(--primary-ink);
}}

/* ---- Fullscreen Celebration Canvas, Milestone Banner & Undo Toast ---- */
#fx-canvas {{
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 60;
}}
.fx-banner {{
  position: fixed;
  top: clamp(24px, 10vh, 84px);
  left: 50%;
  transform: translateX(-50%) translateY(-10px) scale(0.95);
  z-index: 65;
  pointer-events: none;
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 13px 22px;
  border-radius: 20px;
  background: var(--bg-sticky);
  backdrop-filter: blur(18px) saturate(1.4);
  -webkit-backdrop-filter: blur(18px) saturate(1.4);
  border: 1px solid color-mix(in srgb, var(--primary) 32%, var(--card-border));
  box-shadow: 0 18px 46px -14px rgba(38, 30, 22, 0.25);
  opacity: 0;
  transition: opacity 280ms var(--md-ease-effects), transform 340ms var(--md-spring-spatial);
}}
.fx-banner[hidden] {{ display: none; }}
.fx-banner.show {{
  opacity: 1;
  transform: translateX(-50%) translateY(0) scale(1);
}}
.fx-pct {{
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 700;
  color: var(--primary);
  font-variant-numeric: tabular-nums;
}}
.fx-msg {{
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
}}
.undo-toast {{
  position: fixed;
  left: 50%;
  bottom: 24px;
  transform: translateX(-50%) translateY(14px);
  z-index: 50;
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px 10px 18px;
  border-radius: 16px;
  background: var(--ink);
  color: var(--bg-canvas);
  font-size: 13px;
  font-weight: 500;
  box-shadow: 0 12px 32px -8px rgba(0, 0, 0, 0.28);
  opacity: 0;
  transition: opacity 180ms var(--md-ease-effects), transform 220ms var(--md-spring-spatial);
}}
.undo-toast[hidden] {{ display: none; }}
.undo-toast.show {{
  opacity: 1;
  transform: translateX(-50%) translateY(0);
}}
.undo-btn {{
  border: none;
  background: var(--primary);
  color: var(--on-primary);
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 650;
  padding: 5px 12px;
  border-radius: 10px;
  cursor: pointer;
}}
.undo-btn:hover {{
  filter: brightness(1.06);
}}

/* ---- Colophon Footer ---- */
.colophon {{
  margin-top: 38px;
  padding-top: 20px;
  border-top: 1px solid var(--card-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 12.5px;
  color: var(--ink-3);
}}
.col-reset {{
  border: none;
  background: transparent;
  color: var(--ink-3);
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 8px;
  transition: background 150ms var(--md-ease-effects), color 150ms var(--md-ease-effects);
}}
.col-reset:hover {{
  background: var(--card);
  color: var(--ink);
}}
.col-reset.confirm {{
  color: #be3455;
  background: rgba(190, 52, 85, 0.1);
}}

/* ---- Floating Back-to-Top FAB ---- */
#to-top {{
  position: fixed;
  right: clamp(14px, 3vw, 28px);
  bottom: 22px;
  z-index: 30;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 11px 18px;
  border-radius: 16px;
  border: 1px solid var(--card-border);
  background: var(--card);
  color: var(--ink);
  font-family: inherit;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  opacity: 0;
  transform: translateY(14px) scale(0.92);
  pointer-events: none;
  box-shadow: var(--card-shadow-lg);
  transition:
    opacity 180ms var(--md-ease-effects),
    transform 280ms var(--md-spring-spatial),
    border-radius 260ms var(--md-spring-shape),
    background 180ms var(--md-ease-effects),
    color 180ms var(--md-ease-effects);
}}
#to-top.show {{
  opacity: 1;
  transform: translateY(0) scale(1);
  pointer-events: auto;
}}
#to-top:hover {{
  border-radius: 24px;
  background: var(--primary);
  color: var(--on-primary);
  border-color: transparent;
}}
#to-top:active {{ transform: scale(0.94); }}
.fab-ico {{ width: 17px; height: 17px; }}

@media (max-width: 600px) {{
  .hero {{ border-radius: 22px; }}
  .kbd-hint {{ display: none; }}
  .ext-ico {{ display: none; }}
  .art-row {{ padding: 12px 14px; gap: 10px; }}
  .art-title {{ font-size: 14.8px; }}
  .hero-panel {{ width: 100%; justify-content: space-between; }}
}}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{
    transition-duration: 0.01ms !important;
    animation-duration: 0.01ms !important;
  }}
}}
</style>
</head>
<body>
{symbol_sprite}
<div class="wrap">
  <header class="hero">
    <div class="hero-top">
      <div class="eyebrow"><span class="eyebrow-dot" aria-hidden="true"></span><span>Evening Edition</span></div>
      <div class="hero-utils">
        <button type="button" class="theme-btn" id="sound-btn" aria-label="开启或关闭音效">
          <svg class="ico-vol-on" aria-hidden="true"><use href="#i-vol-on"/></svg>
          <svg class="ico-vol-off" aria-hidden="true"><use href="#i-vol-off"/></svg>
          <span id="sound-lbl">音效</span>
        </button>
        <button type="button" class="theme-btn" id="theme-btn" aria-label="切换深色或浅色主题">
          <svg class="ico-sun" aria-hidden="true"><use href="#i-sun"/></svg>
          <svg class="ico-moon" aria-hidden="true"><use href="#i-moon"/></svg>
          <span id="theme-lbl">深色</span>
        </button>
      </div>
    </div>
    <div class="hero-main">
      <div class="hero-copy">
        <h1>{html.escape(display_title)}</h1>
        <p class="hero-sub">{hero_sub}</p>
      </div>
      {hero_right_html}
    </div>
  </header>
  {controls_html}
  {body_main}
  {footer_html}
</div>
<button id="to-top" type="button" aria-label="返回顶部"><svg class="fab-ico" aria-hidden="true"><use href="#i-up"/></svg><span>顶部</span></button>
<canvas id="fx-canvas" aria-hidden="true"></canvas>
<div id="fx-banner" class="fx-banner" role="status" aria-live="polite" hidden><span class="fx-pct" id="fx-pct"></span><span class="fx-msg" id="fx-msg"></span></div>
<div id="undo-toast" class="undo-toast" role="status" hidden><span id="undo-txt"></span><button type="button" id="undo-btn" class="undo-btn">撤销</button></div>
<script>
(function() {{
  var tg = window.Telegram && window.Telegram.WebApp;
  var inTg = Boolean(tg && tg.platform && tg.platform !== "unknown");
  if (tg) {{
    try {{ tg.ready(); tg.expand(); }} catch (e) {{}}
  }}

  var themeBtn = document.getElementById("theme-btn");
  var themeLbl = document.getElementById("theme-lbl");
  function refreshThemeLabel() {{
    if (!themeLbl) return;
    themeLbl.textContent = document.documentElement.dataset.theme === "dark" ? "浅色" : "深色";
  }}
  refreshThemeLabel();
  if (themeBtn) {{
    themeBtn.addEventListener("click", function() {{
      if (typeof window.__nfToggleTheme === "function") window.__nfToggleTheme();
      refreshThemeLabel();
    }});
  }}

  var SOUND_KEY = "nf_sound_v1";
  var soundEnabled = true;
  try {{
    if (localStorage.getItem(SOUND_KEY) === "0") soundEnabled = false;
  }} catch (e) {{}}
  var soundBtn = document.getElementById("sound-btn");
  var soundLbl = document.getElementById("sound-lbl");
  function refreshSoundBtn() {{
    if (soundBtn) {{
      soundBtn.classList.toggle("muted", !soundEnabled);
      soundBtn.setAttribute("aria-pressed", soundEnabled ? "true" : "false");
    }}
    if (soundLbl) soundLbl.textContent = soundEnabled ? "音效" : "静音";
  }}
  refreshSoundBtn();

  var audioCtx = null;
  var streakStep = 0;
  var lastTickAt = 0;
  var PENTATONIC = [0, 2, 4, 7, 9, 12, 14, 16];

  function ensureAudio() {{
    if (!soundEnabled) return null;
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    if (!audioCtx) {{
      try {{ audioCtx = new Ctx(); }} catch (e) {{ return null; }}
    }}
    if (audioCtx.state === "suspended") {{
      try {{ audioCtx.resume(); }} catch (e) {{}}
    }}
    return audioCtx;
  }}

  function playTone(ctx, freq, delay, dur, gainPeak, type) {{
    var now = ctx.currentTime + (delay || 0);
    var osc = ctx.createOscillator();
    var gain = ctx.createGain();
    osc.type = type || "triangle";
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(gainPeak, now + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + dur);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + dur + 0.02);
  }}

  function playNoiseBurst(ctx, delay, dur, gainPeak, hpFreq) {{
    try {{
      var len = Math.max(128, Math.floor(ctx.sampleRate * dur));
      var buf = ctx.createBuffer(1, len, ctx.sampleRate);
      var data = buf.getChannelData(0);
      for (var i = 0; i < len; i++) {{
        data[i] = (Math.random() * 2 - 1) * (1 - i / len);
      }}
      var src = ctx.createBufferSource();
      src.buffer = buf;
      var filter = ctx.createBiquadFilter();
      filter.type = "bandpass";
      filter.frequency.value = hpFreq || 2400;
      filter.Q.value = 1.2;
      var g = ctx.createGain();
      var start = ctx.currentTime + (delay || 0);
      g.gain.setValueAtTime(gainPeak, start);
      g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
      src.connect(filter);
      filter.connect(g);
      g.connect(ctx.destination);
      src.start(start);
    }} catch (e) {{}}
  }}

  function playStrikeSound() {{
    var ctx = ensureAudio();
    if (!ctx) return;
    var nowMs = Date.now();
    if (nowMs - lastTickAt < 1800) streakStep = Math.min(PENTATONIC.length - 1, streakStep + 1);
    else streakStep = 0;
    lastTickAt = nowMs;
    var semi = PENTATONIC[streakStep];
    var base = 523.25 * Math.pow(2, semi / 12);
    playNoiseBurst(ctx, 0, 0.032, 0.045, 2900);
    playTone(ctx, base, 0.01, 0.13, 0.07, "triangle");
    playTone(ctx, base * 1.5, 0.035, 0.11, 0.028, "sine");
  }}

  function playRestoreSound() {{
    var ctx = ensureAudio();
    if (!ctx) return;
    playTone(ctx, 440, 0, 0.09, 0.045, "sine");
    playTone(ctx, 349.23, 0.045, 0.11, 0.04, "sine");
  }}

  function playSweepSound() {{
    var ctx = ensureAudio();
    if (!ctx) return;
    var notes = [523.25, 659.25, 783.99, 1046.5];
    for (var i = 0; i < notes.length; i++) {{
      playTone(ctx, notes[i], i * 0.055, 0.16, 0.055, "triangle");
    }}
  }}

  function playMilestoneSound(pct) {{
    var ctx = ensureAudio();
    if (!ctx) return;
    var chord = pct >= 100
      ? [523.25, 659.25, 783.99, 987.77, 1046.5, 1318.5]
      : (pct >= 60 ? [523.25, 659.25, 783.99, 1046.5] : [523.25, 659.25, 783.99]);
    for (var i = 0; i < chord.length; i++) {{
      playTone(ctx, chord[i], i * 0.075, 0.42, 0.068, "triangle");
    }}
    var pops = pct >= 100 ? 4 : (pct >= 60 ? 3 : 2);
    for (var k = 0; k < pops; k++) {{
      var d = 0.08 + k * 0.28;
      playTone(ctx, 96 - k * 6, d, 0.22, 0.075, "sine");
      playNoiseBurst(ctx, d + 0.03, 0.16, 0.055, 1900 + k * 450);
    }}
  }}

  if (soundBtn) {{
    soundBtn.addEventListener("click", function() {{
      soundEnabled = !soundEnabled;
      try {{ localStorage.setItem(SOUND_KEY, soundEnabled ? "1" : "0"); }} catch (e) {{}}
      refreshSoundBtn();
      if (soundEnabled) playStrikeSound();
    }});
  }}

  var fxCanvas = document.getElementById("fx-canvas");
  var fxBanner = document.getElementById("fx-banner");
  var fxPctEl = document.getElementById("fx-pct");
  var fxMsgEl = document.getElementById("fx-msg");
  var fxBannerTimer = 0;
  var fxParticles = [];
  var fxRaf = 0;
  var fxPalette = ["#c45d3e", "#df8464", "#d9a45b", "#e8c58e", "#5c7e6e", "#8fb5a3", "#5b7a94", "#92b0c9", "#a66a73", "#f2ece1"];
  var reduceMotion = Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  var TIER_INFO = {{
    20: {{ msg: "轻启一页 · 完成两成", bursts: 3, count: 44, hold: 2300 }},
    40: {{ msg: "渐入佳境 · 完成四成", bursts: 5, count: 52, hold: 2500 }},
    60: {{ msg: "过半从容 · 完成六成", bursts: 7, count: 64, hold: 2800 }},
    80: {{ msg: "尾声将至 · 完成八成", bursts: 9, count: 72, hold: 3100 }},
    100: {{ msg: "今日已全部清零", bursts: 14, count: 86, hold: 3800 }}
  }};

  function resizeFxCanvas() {{
    if (!fxCanvas) return;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    fxCanvas.width = Math.floor(window.innerWidth * dpr);
    fxCanvas.height = Math.floor(window.innerHeight * dpr);
  }}

  function spawnFireworkBurst(cx, cy, count) {{
    var baseHue = fxPalette[Math.floor(Math.random() * fxPalette.length)];
    for (var i = 0; i < count; i++) {{
      var angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.28;
      var speed = 2.4 + Math.random() * 6.4;
      var isRibbon = i % 4 === 0;
      fxParticles.push({{
        x: cx,
        y: cy,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 1.2,
        gravity: isRibbon ? 0.055 : 0.11,
        drag: isRibbon ? 0.965 : 0.975,
        size: isRibbon ? 4.4 : (2.1 + Math.random() * 2.2),
        color: i % 3 === 0 ? baseHue : fxPalette[Math.floor(Math.random() * fxPalette.length)],
        alpha: 1,
        decay: isRibbon ? 0.011 : (0.014 + Math.random() * 0.012),
        ribbon: isRibbon,
        rot: Math.random() * Math.PI * 2,
        vrot: (Math.random() - 0.5) * 0.25
      }});
    }}
  }}

  function tickFxLoop() {{
    if (!fxCanvas) return;
    var ctx = fxCanvas.getContext("2d");
    if (!ctx) return;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);

    var nextList = [];
    for (var i = 0; i < fxParticles.length; i++) {{
      var p = fxParticles[i];
      p.vx *= p.drag;
      p.vy = p.vy * p.drag + p.gravity;
      p.x += p.vx;
      p.y += p.vy;
      p.alpha -= p.decay;
      p.rot += p.vrot;
      if (p.alpha <= 0.02) continue;
      ctx.save();
      ctx.globalAlpha = Math.max(0, p.alpha);
      ctx.fillStyle = p.color;
      if (p.ribbon) {{
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillRect(-p.size, -p.size * 0.42, p.size * 2, p.size * 0.84);
      }} else {{
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fill();
      }}
      ctx.restore();
      nextList.push(p);
    }}
    fxParticles = nextList;
    if (fxParticles.length > 0) {{
      fxRaf = window.requestAnimationFrame(tickFxLoop);
    }} else {{
      fxRaf = 0;
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    }}
  }}

  function triggerCelebration(pct) {{
    var tier = TIER_INFO[pct];
    if (!tier) return;
    playMilestoneSound(pct);
    if (fxBanner && fxPctEl && fxMsgEl) {{
      fxPctEl.textContent = pct + "%";
      fxMsgEl.textContent = tier.msg;
      fxBanner.hidden = false;
      window.requestAnimationFrame(function() {{ fxBanner.classList.add("show"); }});
      window.clearTimeout(fxBannerTimer);
      fxBannerTimer = window.setTimeout(function() {{
        fxBanner.classList.remove("show");
        window.setTimeout(function() {{
          if (!fxBanner.classList.contains("show")) fxBanner.hidden = true;
        }}, 300);
      }}, tier.hold);
    }}
    if (reduceMotion || !fxCanvas) return;
    resizeFxCanvas();
    for (var b = 0; b < tier.bursts; b++) {{
      (function(idx) {{
        window.setTimeout(function() {{
          var w = window.innerWidth;
          var h = window.innerHeight;
          var bx = w * (0.16 + Math.random() * 0.68);
          var by = h * (0.16 + Math.random() * 0.44);
          spawnFireworkBurst(bx, by, tier.count);
          if (!fxRaf) fxRaf = window.requestAnimationFrame(tickFxLoop);
        }}, idx * (pct >= 100 ? 250 : 210));
      }})(b);
    }}
  }}

  var READ_KEY = "nf_read_v1";
  var DONE_KEY = "nf_done_v2";
  var MS_KEY = "nf_ms_v1:" + (window.location ? window.location.pathname : "");
  var readSet = new Set();
  var doneSet = new Set();
  var maxMilestone = 0;
  try {{
    var savedRead = JSON.parse(localStorage.getItem(READ_KEY) || "[]");
    if (Array.isArray(savedRead)) savedRead.forEach(function(u) {{ readSet.add(u); }});
    var savedDone = JSON.parse(localStorage.getItem(DONE_KEY) || "[]");
    if (Array.isArray(savedDone)) savedDone.forEach(function(u) {{ doneSet.add(u); }});
    var savedMs = parseInt(localStorage.getItem(MS_KEY) || "0", 10);
    if (!isNaN(savedMs)) maxMilestone = savedMs;
  }} catch (e) {{}}

  function saveUrlSet(key, setObj) {{
    try {{
      var arr = Array.from(setObj);
      if (arr.length > 3000) arr = arr.slice(arr.length - 3000);
      localStorage.setItem(key, JSON.stringify(arr));
    }} catch (e) {{}}
  }}
  function saveMilestone(val) {{
    maxMilestone = val;
    try {{ localStorage.setItem(MS_KEY, String(val)); }} catch (e) {{}}
  }}

  var totalCount = {total_articles};
  var RING_CIRC = 97.4;
  var readStatEl = document.getElementById("read-stat");
  var readPctEl = document.getElementById("read-pct");
  var ringFg = document.getElementById("ring-fg");
  var showDone = false;

  var secRecords = Array.from(document.querySelectorAll(".feed-sec")).map(function(sec) {{
    var srcKey = sec.dataset.src || "";
    var srcName = sec.dataset.name || "";
    var srcLabel = sec.dataset.label || srcName;
    var cntEl = sec.querySelector(".sec-cnt");
    var secReadEl = sec.querySelector(".sec-read");
    var secHead = sec.querySelector(".sec-head");
    var secClearBtn = sec.querySelector(".sec-clear");
    var foldBtn = sec.querySelector(".sec-fold");
    var items = Array.from(sec.querySelectorAll(".art-item")).map(function(li) {{
      var a = li.querySelector(".art-row");
      var chkBtn = li.querySelector(".art-chk");
      var headEl = li.querySelector(".art-head");
      var domEl = li.querySelector(".dom");
      var url = a ? a.href : "";
      var q = (srcName + " " + (headEl ? headEl.textContent : "") + " " + (domEl ? domEl.textContent : "")).toLowerCase();
      var isRead = Boolean(url && readSet.has(url));
      var isDone = Boolean(url && doneSet.has(url));
      if (isRead) li.classList.add("read");
      if (isDone) li.classList.add("done");
      return {{ li: li, a: a, chkBtn: chkBtn, url: url, q: q, isRead: isRead, isDone: isDone, animating: false }};
    }});
    var toggleTarget = secHead || foldBtn;
    if (toggleTarget) {{
      toggleTarget.addEventListener("click", function() {{
        if (window.getSelection && String(window.getSelection()).length) return;
        var folded = sec.classList.toggle("folded");
        if (foldBtn) foldBtn.setAttribute("aria-expanded", folded ? "false" : "true");
      }});
    }}
    return {{ sec: sec, srcKey: srcKey, srcLabel: srcLabel, cntEl: cntEl, secReadEl: secReadEl, secClearBtn: secClearBtn, foldBtn: foldBtn, items: items }};
  }});

  function computeDoneCount() {{
    var count = 0;
    for (var i = 0; i < secRecords.length; i++) {{
      var sr = secRecords[i];
      var secDone = 0;
      for (var j = 0; j < sr.items.length; j++) {{
        if (sr.items[j].isDone) secDone++;
      }}
      count += secDone;
      if (sr.secReadEl) {{
        sr.secReadEl.textContent = secDone > 0 ? ("已划 " + secDone + "/" + sr.items.length) : "";
      }}
    }}
    if (readStatEl) readStatEl.textContent = count + " / " + totalCount;
    var pct = totalCount > 0 ? Math.round((count / totalCount) * 100) : 0;
    if (readPctEl) readPctEl.textContent = "已划 " + pct + "%";
    if (ringFg) {{
      var ratio = totalCount > 0 ? (count / totalCount) : 0;
      ringFg.style.strokeDashoffset = (RING_CIRC * (1 - ratio)).toFixed(2);
    }}
    return {{ count: count, pct: pct }};
  }}

  function checkMilestones(pct) {{
    var tiers = [20, 40, 60, 80, 100];
    var crossed = 0;
    for (var i = 0; i < tiers.length; i++) {{
      if (pct >= tiers[i] && tiers[i] > maxMilestone) crossed = tiers[i];
    }}
    if (crossed > 0) {{
      saveMilestone(crossed);
      triggerCelebration(crossed);
    }}
  }}

  var undoToast = document.getElementById("undo-toast");
  var undoTxt = document.getElementById("undo-txt");
  var undoBtn = document.getElementById("undo-btn");
  var undoTimer = 0;
  var lastUndoBatch = [];

  function showUndo(batch, label) {{
    lastUndoBatch = batch.slice();
    if (!undoToast || !undoTxt) return;
    undoTxt.textContent = label;
    undoToast.hidden = false;
    window.requestAnimationFrame(function() {{ undoToast.classList.add("show"); }});
    window.clearTimeout(undoTimer);
    undoTimer = window.setTimeout(function() {{
      undoToast.classList.remove("show");
      window.setTimeout(function() {{
        if (!undoToast.classList.contains("show")) undoToast.hidden = true;
      }}, 220);
    }}, 4800);
  }}

  function setItemRead(rec, state) {{
    if (rec.isRead === state) return;
    rec.isRead = state;
    rec.li.classList.toggle("read", state);
    if (state) readSet.add(rec.url);
    else readSet.delete(rec.url);
    saveUrlSet(READ_KEY, readSet);
  }}

  function dismissSingle(rec) {{
    if (rec.animating || rec.isDone) return;
    rec.animating = true;
    playStrikeSound();
    rec.li.classList.add("striking");
    var collapseDelay = reduceMotion ? 10 : 180;
    var finishDelay = reduceMotion ? 20 : 410;
    window.setTimeout(function() {{
      if (rec.li.classList.contains("striking")) rec.li.classList.add("collapsing");
    }}, collapseDelay);
    window.setTimeout(function() {{
      rec.animating = false;
      rec.isDone = true;
      rec.li.classList.remove("striking", "collapsing");
      rec.li.classList.add("done");
      doneSet.add(rec.url);
      saveUrlSet(DONE_KEY, doneSet);
      var st = computeDoneCount();
      applyFilter();
      showUndo([rec], "已划掉 1 篇");
      checkMilestones(st.pct);
    }}, finishDelay);
  }}

  function restoreSingle(rec) {{
    if (!rec.isDone) return;
    playRestoreSound();
    rec.isDone = false;
    rec.li.classList.remove("done", "striking", "collapsing");
    doneSet.delete(rec.url);
    saveUrlSet(DONE_KEY, doneSet);
    computeDoneCount();
    applyFilter();
  }}

  if (undoBtn) {{
    undoBtn.addEventListener("click", function() {{
      if (!lastUndoBatch.length) return;
      playRestoreSound();
      for (var i = 0; i < lastUndoBatch.length; i++) {{
        var r = lastUndoBatch[i];
        r.isDone = false;
        r.animating = false;
        r.li.classList.remove("done", "striking", "collapsing");
        doneSet.delete(r.url);
      }}
      lastUndoBatch = [];
      saveUrlSet(DONE_KEY, doneSet);
      computeDoneCount();
      applyFilter();
      if (undoToast) {{
        undoToast.classList.remove("show");
        undoToast.hidden = true;
      }}
    }});
  }}

  var activeSrc = "all";
  var qInput = document.getElementById("q");
  var clearBtn = document.getElementById("q-clear");
  var statEl = document.getElementById("match-stat");
  var allDoneBox = document.getElementById("all-done-box");
  var viewDoneBtn = document.getElementById("view-done-btn");
  var noMatchEl = document.getElementById("no-match");
  var modeAllBtn = document.getElementById("mode-all");
  var unreadToggle = document.getElementById("unread-toggle");

  secRecords.forEach(function(secRec) {{
    if (secRec.secClearBtn) {{
      secRec.secClearBtn.addEventListener("click", function(ev) {{
        ev.preventDefault();
        ev.stopPropagation();
        var kwNow = (qInput ? qInput.value : "").trim().toLowerCase();
        var batch = [];
        for (var j = 0; j < secRec.items.length; j++) {{
          var r = secRec.items[j];
          if (!r.isDone && !r.animating && (!kwNow || r.q.indexOf(kwNow) !== -1)) batch.push(r);
        }}
        if (!batch.length) return;
        playSweepSound();
        for (var k = 0; k < batch.length; k++) {{
          batch[k].isDone = true;
          batch[k].animating = false;
          batch[k].li.classList.remove("striking", "collapsing");
          batch[k].li.classList.add("done");
          doneSet.add(batch[k].url);
        }}
        saveUrlSet(DONE_KEY, doneSet);
        var st = computeDoneCount();
        applyFilter();
        showUndo(batch, "已划掉「" + secRec.srcLabel + "」" + batch.length + " 篇");
        checkMilestones(st.pct);
      }});
    }}
    secRec.items.forEach(function(rec) {{
      if (rec.chkBtn) {{
        rec.chkBtn.addEventListener("click", function(ev) {{
          ev.preventDefault();
          ev.stopPropagation();
          if (showDone) restoreSingle(rec);
          else dismissSingle(rec);
        }});
      }}
      if (!rec.a) return;
      rec.a.addEventListener("click", function(ev) {{
        setItemRead(rec, true);
        if (inTg && typeof tg.openLink === "function") {{
          ev.preventDefault();
          try {{ tg.openLink(rec.url); }} catch (e) {{ window.open(rec.url, "_blank", "noopener"); }}
        }}
      }});
      rec.a.addEventListener("auxclick", function(ev) {{
        if (ev.button === 1) setItemRead(rec, true);
      }});
    }});
  }});

  function syncReadModeBtns() {{
    if (modeAllBtn) {{
      modeAllBtn.classList.toggle("active", !showDone);
      modeAllBtn.setAttribute("aria-pressed", showDone ? "false" : "true");
    }}
    if (unreadToggle) {{
      unreadToggle.classList.toggle("active", showDone);
      unreadToggle.setAttribute("aria-pressed", showDone ? "true" : "false");
    }}
  }}

  function applyFilter() {{
    var kw = (qInput ? qInput.value : "").trim().toLowerCase();
    if (clearBtn) clearBtn.hidden = !kw;
    var visibleTotal = 0;
    var pendingTotal = 0;

    for (var i = 0; i < secRecords.length; i++) {{
      var sr = secRecords[i];
      var srcMatch = (activeSrc === "all" || sr.srcKey === activeSrc);
      var firstVis = null;
      var lastVis = null;
      var secVisible = 0;

      for (var j = 0; j < sr.items.length; j++) {{
        var rec = sr.items[j];
        if (!rec.isDone) pendingTotal++;
        var stateOk = showDone ? rec.isDone : !rec.isDone;
        var ok = srcMatch && stateOk && (!kw || rec.q.indexOf(kw) !== -1);
        rec.li.style.display = ok ? "" : "none";
        rec.li.classList.remove("seg-first", "seg-last");
        if (ok) {{
          if (!firstVis) firstVis = rec.li;
          lastVis = rec.li;
          secVisible++;
        }}
      }}
      if (firstVis) firstVis.classList.add("seg-first");
      if (lastVis) lastVis.classList.add("seg-last");
      sr.sec.style.display = secVisible > 0 ? "" : "none";
      if (sr.cntEl) sr.cntEl.textContent = secVisible + " 篇";
      if (sr.secClearBtn) sr.secClearBtn.hidden = showDone || secVisible === 0;
      if ((kw || (activeSrc !== "all" && srcMatch)) && secVisible > 0 && sr.sec.classList.contains("folded")) {{
        sr.sec.classList.remove("folded");
        if (sr.foldBtn) sr.foldBtn.setAttribute("aria-expanded", "true");
      }}
      visibleTotal += secVisible;
    }}

    if (statEl) statEl.textContent = (kw || activeSrc !== "all" || showDone) ? ("显示 " + visibleTotal + " 篇") : "";
    var isAllDone = !showDone && !kw && activeSrc === "all" && totalCount > 0 && pendingTotal === 0;
    if (allDoneBox) allDoneBox.hidden = !isAllDone;
    if (noMatchEl) noMatchEl.hidden = isAllDone || visibleTotal > 0;
  }}

  if (modeAllBtn) {{
    modeAllBtn.addEventListener("click", function() {{
      if (!showDone) return;
      showDone = false;
      syncReadModeBtns();
      applyFilter();
    }});
  }}
  if (unreadToggle) {{
    unreadToggle.addEventListener("click", function() {{
      if (showDone) return;
      showDone = true;
      syncReadModeBtns();
      applyFilter();
    }});
  }}
  if (viewDoneBtn) {{
    viewDoneBtn.addEventListener("click", function() {{
      showDone = true;
      syncReadModeBtns();
      applyFilter();
    }});
  }}

  computeDoneCount();
  applyFilter();

  var pillsWrap = document.getElementById("pills");
  if (pillsWrap) {{
    pillsWrap.addEventListener("click", function(ev) {{
      var btn = ev.target.closest(".pill");
      if (!btn) return;
      activeSrc = btn.dataset.src || "all";
      pillsWrap.querySelectorAll(".pill").forEach(function(p) {{
        var isAct = (p === btn);
        p.classList.toggle("active", isAct);
        p.setAttribute("aria-pressed", isAct ? "true" : "false");
      }});
      applyFilter();
    }});
  }}
  if (clearBtn && qInput) {{
    clearBtn.addEventListener("click", function() {{
      qInput.value = "";
      applyFilter();
      qInput.focus();
    }});
  }}
  if (qInput) {{
    qInput.addEventListener("input", applyFilter);
    document.addEventListener("keydown", function(ev) {{
      if (ev.key === "/" && document.activeElement !== qInput) {{
        ev.preventDefault();
        qInput.focus();
      }} else if (ev.key === "Escape" && (qInput.value || activeSrc !== "all" || showDone)) {{
        qInput.value = "";
        activeSrc = "all";
        showDone = false;
        syncReadModeBtns();
        if (pillsWrap) {{
          pillsWrap.querySelectorAll(".pill").forEach(function(p) {{
            var isAll = p.dataset.src === "all";
            p.classList.toggle("active", isAll);
            p.setAttribute("aria-pressed", isAll ? "true" : "false");
          }});
        }}
        applyFilter();
        qInput.blur();
      }}
    }});
  }}

  var clearReadBtn = document.getElementById("clear-read");
  if (clearReadBtn) {{
    var clearArmTimer = 0;
    clearReadBtn.addEventListener("click", function() {{
      if (!clearReadBtn.classList.contains("confirm")) {{
        clearReadBtn.classList.add("confirm");
        clearReadBtn.textContent = "再次点击确认恢复";
        clearArmTimer = window.setTimeout(function() {{
          clearReadBtn.classList.remove("confirm");
          clearReadBtn.textContent = "恢复本页全部";
        }}, 3500);
        return;
      }}
      window.clearTimeout(clearArmTimer);
      clearReadBtn.classList.remove("confirm");
      clearReadBtn.textContent = "恢复本页全部";
      playRestoreSound();
      for (var i = 0; i < secRecords.length; i++) {{
        var items = secRecords[i].items;
        for (var j = 0; j < items.length; j++) {{
          items[j].isRead = false;
          items[j].isDone = false;
          items[j].animating = false;
          items[j].li.classList.remove("read", "done", "striking", "collapsing");
          readSet.delete(items[j].url);
          doneSet.delete(items[j].url);
        }}
      }}
      showDone = false;
      syncReadModeBtns();
      saveUrlSet(READ_KEY, readSet);
      saveUrlSet(DONE_KEY, doneSet);
      saveMilestone(0);
      computeDoneCount();
      applyFilter();
    }});
  }}

  var toTop = document.getElementById("to-top");
  var controlsEl = document.getElementById("controls");
  var scrollRaf = 0;

  function onScroll() {{
    var y = window.scrollY;
    if (toTop) toTop.classList.toggle("show", y > 320);
    if (controlsEl) controlsEl.classList.toggle("stuck", y > 130);
  }}

  window.addEventListener("scroll", function() {{
    if (scrollRaf) return;
    scrollRaf = window.requestAnimationFrame(function() {{
      scrollRaf = 0;
      onScroll();
    }});
  }}, {{ passive: true }});

  if (toTop) {{
    toTop.addEventListener("click", function() {{
      window.scrollTo({{ top: 0, behavior: "smooth" }});
    }});
  }}
  onScroll();
}})();
</script>
</body>
</html>
"""


def publish_web_digest_page(
    page_title: str,
    valid_articles: list[dict],
    now: datetime | None = None,
) -> str | None:
    """将单页 HTML 晚报写入自托管静态目录，采用不可枚举随机文件名与无目录浏览保护"""
    if not is_web_digest_enabled():
        return None
    now = now or datetime.now(TIMEZONE)
    try:
        os.makedirs(DIGEST_WEB_DIR, exist_ok=True)
        index_guard = os.path.join(DIGEST_WEB_DIR, "index.html")
        if not os.path.exists(index_guard):
            with open(index_guard, "w", encoding="utf-8") as gf:
                gf.write("<!DOCTYPE html><meta name=\"robots\" content=\"noindex,nofollow\"><title>404</title>")

        token = secrets.token_hex(8)
        filename = f"{now.strftime('%Y%m%d')}_{token}.html"
        target_path = os.path.join(DIGEST_WEB_DIR, filename)
        html_doc = render_web_digest_html(page_title, valid_articles)

        tmp_path = target_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(html_doc)
        os.replace(tmp_path, target_path)
        os.chmod(target_path, 0o644)
        return f"{DIGEST_WEB_BASE_URL}/{filename}"
    except Exception as exc:
        logger.exception("写入自托管静态长报失败，将回退 Telegra.ph: %s", exc)
        return None


def prune_old_web_digests(retention_days: int = ARTICLE_RETENTION_DAYS) -> int:
    """清理超出保留天数的历史静态长报 HTML 文件"""
    if not DIGEST_WEB_DIR or not os.path.isdir(DIGEST_WEB_DIR):
        return 0
    cutoff_ts = time.time() - retention_days * 86400
    removed = 0
    try:
        for name in os.listdir(DIGEST_WEB_DIR):
            if name == "index.html" or not name.endswith(".html"):
                continue
            fpath = os.path.join(DIGEST_WEB_DIR, name)
            try:
                if os.path.isfile(fpath) and os.path.getmtime(fpath) < cutoff_ts:
                    os.remove(fpath)
                    removed += 1
            except OSError:
                continue
    except OSError:
        return 0
    if removed:
        logger.info("已清理 %d 份超过 %d 天的历史静态晚报页面", removed, retention_days)
    return removed


# ==================== Telegra.ph 分卷排版与可靠发布（自动降级兜底） ====================
def format_article_timestamp(published_at: str) -> str:
    """将数据库时间戳格式化为等宽紧凑时间点，例如 [2026.11.25 13:19]"""
    raw = (published_at or "").strip()
    if len(raw) >= 16:
        try:
            dt = datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S")
            return dt.strftime("[%Y.%m.%d %H:%M]")
        except ValueError:
            pass
        try:
            dt = datetime.strptime(raw[:16], "%Y-%m-%d %H:%M")
            return dt.strftime("[%Y.%m.%d %H:%M]")
        except ValueError:
            pass
    return "[时间未知]"


def _build_article_li(art: dict) -> dict:
    title = (art["art_title"] or "无标题").strip()
    ts_badge = format_article_timestamp(art.get("published_at", ""))
    return {
        "tag": "li",
        "children": [
            {"tag": "code", "children": [ts_badge]},
            "  ",
            {"tag": "a", "attrs": {"href": art["link"]}, "children": [title]},
        ],
    }


def _json_bytes(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False).encode("utf-8"))


def _format_section_heading(name: str, start_idx: int, chunk_len: int, total: int) -> str:
    if chunk_len == total:
        return f"{name} · {total} 篇"
    end_idx = start_idx + chunk_len
    if start_idx == 0:
        return f"{name} · 共 {total} 篇（第 1-{end_idx} 篇）"
    return f"{name} · 续（第 {start_idx + 1}-{end_idx} 篇 / 共 {total} 篇）"


def build_telegraph_pages(
    valid_articles: list[dict],
    max_page_bytes: int = MAX_TELEGRAPH_PAGE_BYTES,
) -> list[list[dict]]:
    """
    组装纯净全量 Telegra.ph 分卷节点列表：
    - 逐条动态装箱分页，避免同页内任意截断单源，确保 100% 全量收录且严格控容
    - 无开头采集窗口与导语废话，直入专栏与文章列表
    - 每篇文章前置等宽精确时间戳 <code>[YYYY.MM.DD HH:MM]</code>，去除粗糙符号与内部 ID
    - 主人博客独立置顶且严格去重
    """
    source_groups = _group_articles_for_digest(valid_articles)
    body_budget = max(4096, max_page_bytes - TELEGRAPH_OVERHEAD_RESERVE)

    pages: list[list[dict]] = []
    curr_nodes: list[dict] = []
    curr_size = 0

    def _flush_volume() -> None:
        nonlocal curr_nodes, curr_size
        if not curr_nodes:
            return
        if curr_nodes[-1].get("tag") == "hr":
            curr_nodes.pop()
        pages.append(curr_nodes)
        curr_nodes = []
        curr_size = 0

    for group in source_groups:
        name = group["name"]
        items = group["items"]
        total = len(items)
        offset = 0

        while offset < total:
            shell_overhead = _json_bytes(
                [
                    {"tag": "h3", "children": [_format_section_heading(name, offset, total - offset, total)]},
                    {"tag": "ul", "children": []},
                    {"tag": "hr"},
                ]
            )
            li_nodes: list[dict] = []
            li_bytes = 0
            idx = offset

            while idx < total:
                li = _build_article_li(items[idx])
                item_bytes = _json_bytes(li) + 2
                if curr_size + shell_overhead + li_bytes + item_bytes > body_budget:
                    if not li_nodes and curr_nodes:
                        break
                    if not li_nodes:
                        li_nodes.append(li)
                        li_bytes += item_bytes
                        idx += 1
                    break
                li_nodes.append(li)
                li_bytes += item_bytes
                idx += 1

            if not li_nodes:
                _flush_volume()
                continue

            chunk_len = len(li_nodes)
            heading = _format_section_heading(name, offset, chunk_len, total)
            sec = [
                {"tag": "h3", "children": [heading]},
                {"tag": "ul", "children": li_nodes},
                {"tag": "hr"},
            ]
            curr_nodes.extend(sec)
            curr_size += _json_bytes(sec)
            offset = idx

            if offset < total:
                _flush_volume()

    _flush_volume()
    return pages


async def _create_telegraph_account(client: httpx.AsyncClient) -> str | None:
    try:
        params = {"short_name": "NewsFlash", "author_name": "NewsFlash"}
        if MASTER_BLOG_URL:
            params["author_url"] = MASTER_BLOG_URL
        acc_resp = await client.get("https://api.telegra.ph/createAccount", params=params, timeout=12.0)
        if acc_resp.status_code == 200:
            acc_data = acc_resp.json()
            if acc_data.get("ok"):
                token = acc_data["result"]["access_token"]
                set_setting("telegraph_token", token)
                return token
    except Exception as exc:
        logger.warning("Telegra.ph 创建账号异常: %s", exc)
    return None


async def publish_telegraph_page(
    title: str,
    content_nodes: list[dict],
    client: httpx.AsyncClient | None = None,
) -> str | None:
    token = get_setting("telegraph_token")
    owns_client = client is None
    active_client = client or create_http_client()

    try:
        if not token:
            token = await _create_telegraph_account(active_client)
        if not token:
            return None

        for attempt in range(3):
            payload = {
                "access_token": token,
                "title": title,
                "content": content_nodes,
                "return_content": False,
            }
            body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            try:
                page_resp = await active_client.post(
                    "https://api.telegra.ph/createPage",
                    content=body_bytes,
                    headers={"Content-Type": "application/json"},
                    timeout=15.0,
                )
                if page_resp.status_code == 200:
                    page_data = page_resp.json()
                    if page_data.get("ok"):
                        return page_data["result"]["url"]
                    err_code = str(page_data.get("error", ""))
                    logger.warning("Telegra.ph createPage 失败 (第 %d 次): %s", attempt + 1, err_code)
                    if "ACCESS_TOKEN_INVALID" in err_code:
                        token = await _create_telegraph_account(active_client)
                        if not token:
                            return None
                        continue
                    if "CONTENT_TOO_BIG" in err_code:
                        return None
                else:
                    logger.warning(
                        "Telegra.ph createPage HTTP %d (第 %d 次)",
                        page_resp.status_code,
                        attempt + 1,
                    )
            except Exception as exc:
                logger.warning("Telegra.ph createPage 网络异常 (第 %d 次): %s", attempt + 1, exc)

            if attempt < 2:
                await asyncio.sleep(1.0 * (attempt + 1))
    finally:
        if owns_client:
            await active_client.aclose()

    return None


# ==================== 伴侣文案与杂志双层卡片排版引擎（方案 A） ====================
def format_persona_blog_status(
    persona: dict,
    stats: dict,
    report_type: str = "daily",
    now: datetime | None = None,
) -> str:
    """渲染纯净伴侣开场白（日报活跃时自动去除括号内重复文章名，避免与顶部速览卡片重复）"""
    now = now or datetime.now(TIMEZONE)
    blog_days = stats.get("days", -1)
    week_count = stats.get("week_count", 0)
    month_count = stats.get("month_count", 0)
    year_count = stats.get("year_count", 0)

    if report_type == "weekly":
        if week_count > 0:
            tpl = persona.get(
                "weekly_opening_active",
                "周日晚风轻柔，本周主人完成 {master_week_count} 篇佳作，思维真让人着迷。",
            )
            return tpl.format(master_week_count=week_count)
        return persona.get(
            "weekly_opening_quiet",
            "转眼又是周日夜里，本周主人把精力留给了生活，卸下一周的疲惫吧。",
        )

    if report_type == "monthly":
        if month_count > 0:
            tpl = persona.get(
                "monthly_opening_active",
                "{month} 月末，整整一个月主人留下了 {master_month_count} 篇力作。",
            )
            return tpl.format(month=now.month, master_month_count=month_count)
        tpl = persona.get(
            "monthly_opening_quiet",
            "{month} 月走到尾声，虽然少有动笔，但每一天都是踏实的沉淀。",
        )
        return tpl.format(month=now.month)

    if report_type == "annual":
        if year_count > 0:
            tpl = persona.get(
                "annual_opening_active",
                "岁末长夜，{year} 年主人一共写下了 {master_year_count} 篇心血之作。",
            )
            return tpl.format(year=now.year, master_year_count=year_count)
        tpl = persona.get(
            "annual_opening_quiet",
            "{year} 年马上画上句号，一年的坚持我全看在眼里，生活本身就是最厚重的书。",
        )
        return tpl.format(year=now.year)

    if blog_days == 0:
        tpl = persona.get(
            "daily_opening_active",
            "夜色深了，方才看见主人博客上新落下的字句，字里行间都是凝神思考后的余温。",
        )
        cleaned = tpl.replace("（{blog_status_text}）", "").replace("({blog_status_text})", "")
        if "{blog_status_text}" in cleaned:
            cleaned = cleaned.format(blog_status_text="今日已更新博文")
        return cleaned

    tpl = persona.get(
        "daily_opening_quiet",
        "{blog_status_text}，今夜什么都不必多想，安心享受这份清静就好。",
    )
    status_desc = f"整整 {blog_days} 天未见片语" if blog_days > 0 else "近日博客未见更新"
    return tpl.format(blog_status_text=status_desc)


def build_digest_card_html(
    report_type: str,
    header_date_label: str,
    period_name: str,
    article_count: int,
    opening_text: str,
    closing_text: str,
    has_pages: bool = True,
    is_preview: bool = False,
) -> str:
    """
    22:00 极致纯粹晚报信（仅日期头 + 伴侣晚安私语，阅读入口由底部外链按钮承接）：
    - 无重复日程、无统计卡片，零干扰直达睡前陪伴与一键外链阅读
    """
    preview_badge = " <i>[预览]</i>" if is_preview else ""
    if report_type == "daily":
        header_line = f"<code>{html.escape(header_date_label)}</code>{preview_badge}"
    else:
        header_line = f"<code>{html.escape(header_date_label)}</code> · <i>{html.escape(period_name)}</i>{preview_badge}"

    parts = [header_line, opening_text, closing_text]
    if article_count <= 0:
        parts.append("<i>各订阅源今日均无新动态</i>")
    elif not has_pages:
        parts.append("<i>长报页面生成暂时受阻，稍后可发送 /digest 重试</i>")
    return "\n\n".join(parts)


def build_digest_reply_markup(
    report_type: str,
    period_name: str,
    article_count: int,
    page_urls: list[str],
) -> InlineKeyboardMarkup | None:
    """生成外部浏览器直跳按钮（url=，不再强制在 TG 内置 WebApp 打开）"""
    if not page_urls or article_count <= 0:
        return None
    if len(page_urls) == 1:
        btn_label = (
            f"阅读今晚 · {article_count} 篇"
            if report_type == "daily"
            else f"阅读{period_name} · {article_count} 篇"
        )
        return InlineKeyboardMarkup([[InlineKeyboardButton(btn_label, url=page_urls[0])]])
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for idx, u in enumerate(page_urls, start=1):
        pair.append(InlineKeyboardButton(f"阅读第 {idx} 卷", url=u))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    return InlineKeyboardMarkup(rows)


# ==================== 晚报生成与推送调度引擎 ====================
def resolve_report_type(now: datetime, report_type: str = "auto") -> str:
    if report_type != "auto":
        return report_type
    if now.month == 12 and now.day == 31:
        return "annual"
    if (now + timedelta(days=1)).month != now.month:
        return "monthly"
    if now.weekday() == 6:
        return "weekly"
    return "daily"


async def send_digest_dispatch(
    context: ContextTypes.DEFAULT_TYPE,
    report_type: str = "auto",
    is_preview: bool = False,
) -> None:
    now = datetime.now(TIMEZONE)
    since_24h = now - timedelta(days=1)
    rt = resolve_report_type(now, report_type)

    if rt == "weekly":
        week_num = now.isocalendar()[1]
        w_start = (now - timedelta(days=now.weekday())).strftime("%m.%d")
        w_end = (now + timedelta(days=6 - now.weekday())).strftime("%m.%d")
        title_date = f"{now.year}年第{week_num}周 ({w_start} - {w_end})"
        header_date_label = f"{now.year}年第{week_num}周"
        period_name = "周报"
    elif rt == "monthly":
        title_date = f"{now.year}年{now.month}月"
        header_date_label = title_date
        period_name = "月报"
    elif rt == "annual":
        title_date = f"{now.year}年度全景"
        header_date_label = f"{now.year}年度"
        period_name = "年报"
    else:
        title_date = now.strftime("%Y.%m.%d")
        header_date_label = f"{now.strftime('%m.%d')} {WEEKDAY_EN[now.weekday()]}"
        period_name = "晚报"

    persona = pick_next_persona()
    http_client = get_http_client(context)
    blog_stats = await get_master_blog_stats(client=http_client)

    opening_text = format_persona_blog_status(persona, blog_stats, report_type=rt, now=now)
    closing_tpl = persona.get(f"{rt}_closing", "夜深了，早些歇息吧，主人晚安。")
    try:
        closing_text = closing_tpl.format(year=now.year, month=now.month)
    except Exception:
        closing_text = closing_tpl

    with get_db() as conn:
        raw_articles = conn.execute(
            """
            SELECT a.id, a.feed_id, a.title AS art_title, a.link, a.published_at,
                   f.title AS feed_title, f.url AS feed_url
            FROM articles a
            JOIN feeds f ON a.feed_id = f.id
            WHERE a.published_at >= ?
            ORDER BY a.feed_id ASC, a.published_at DESC
            """,
            (since_24h.strftime("%Y-%m-%d %H:%M:%S"),),
        ).fetchall()
        filters_map = load_filters_map(conn)
        valid_articles = [
            dict(art)
            for art in raw_articles
            if not is_title_blocked_in_map(art["feed_id"], art["art_title"], filters_map)
        ]

        if not is_preview and valid_articles:
            art_ids = [art["id"] for art in valid_articles]
            for i in range(0, len(art_ids), 500):
                batch = art_ids[i : i + 500]
                placeholders = ",".join("?" for _ in batch)
                conn.execute(
                    f"UPDATE articles SET is_in_digest = 1 WHERE id IN ({placeholders})",
                    batch,
                )

    page_title = f"{period_name} · {title_date}"
    page_urls: list[str] = []

    if is_web_digest_enabled():
        hosted_url = publish_web_digest_page(page_title, valid_articles, now=now)
        if hosted_url:
            page_urls = [hosted_url]

    if not page_urls:
        if not valid_articles:
            empty_nodes = [
                {
                    "tag": "p",
                    "children": ["今天关注的各博客源均很安静，没有新的公开动态。难得清闲一晚，请主人安心歇息。"],
                }
            ]
            url = await publish_telegraph_page(page_title, empty_nodes, client=http_client)
            if url:
                page_urls.append(url)
        else:
            pages_nodes = build_telegraph_pages(valid_articles)
            total_parts = len(pages_nodes)
            next_url: str | None = None

            for idx in range(total_parts - 1, -1, -1):
                p_nodes = list(pages_nodes[idx])
                part_num = idx + 1
                if next_url:
                    p_nodes.append({"tag": "hr"})
                    p_nodes.append(
                        {
                            "tag": "p",
                            "children": [
                                {"tag": "b", "children": ["继续阅读 · "]},
                                {
                                    "tag": "a",
                                    "attrs": {"href": next_url},
                                    "children": [f"前往第 {part_num + 1}/{total_parts} 卷"],
                                },
                            ],
                        }
                    )

                p_title = f"{page_title} ({part_num}/{total_parts})" if total_parts > 1 else page_title
                p_url = await publish_telegraph_page(p_title, p_nodes, client=http_client)
                if p_url:
                    page_urls.insert(0, p_url)
                    next_url = p_url
                else:
                    logger.error("Telegra.ph 第 %d/%d 卷发布失败", part_num, total_parts)

    final_card = build_digest_card_html(
        report_type=rt,
        header_date_label=header_date_label,
        period_name=period_name,
        article_count=len(valid_articles),
        opening_text=opening_text,
        closing_text=closing_text,
        has_pages=bool(page_urls),
        is_preview=is_preview,
    )

    reply_markup = build_digest_reply_markup(
        report_type=rt,
        period_name=period_name,
        article_count=len(valid_articles),
        page_urls=page_urls,
    )

    await context.bot.send_message(
        chat_id=ADMIN_USER_ID,
        text=final_card,
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=reply_markup,
    )
    gc.collect()


# ==================== 定时任务与预览指令 ====================
async def job_poll_feeds(context: ContextTypes.DEFAULT_TYPE) -> None:
    await poll_all_feeds(client=get_http_client(context), force_refresh=False)


async def job_evening_digest(context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_digest_dispatch(context, report_type="auto", is_preview=False)
    prune_old_articles(ARTICLE_RETENTION_DAYS)
    prune_old_web_digests(ARTICLE_RETENTION_DAYS)


async def send_morning_digest(
    context: ContextTypes.DEFAULT_TYPE,
    is_preview: bool = False,
) -> None:
    card_html, kb = await build_morning_digest_payload(
        context,
        is_preview=is_preview,
        bypass_contest_cache=not is_preview,
    )
    await context.bot.send_message(
        chat_id=ADMIN_USER_ID,
        text=card_html,
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=kb,
    )


async def job_morning_digest(context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_morning_digest(context, is_preview=False)


async def job_daily_email(context: ContextTypes.DEFAULT_TYPE) -> None:
    """每日固定时间（默认 08:00）汇总近 24 小时日常记录（含凌晨记录）+ 今日日程与节假并发送邮件"""
    if not is_daily_mail_schedule_enabled():
        return
    ok_cfg, cfg_err = is_mail_configured()
    if not ok_cfg:
        logger.info("跳过定时每日邮件：%s", cfg_err)
        return
    now = datetime.now(TIMEZONE)
    mail_window = get_daily_mail_window(now)
    result = await send_daily_email_briefing(
        note_window=mail_window,
        now=now,
        is_manual=False,
        client=get_http_client(context),
    )
    if result["ok"]:
        logger.info(
            "定时每日邮件发送成功 (%s): %s（%s 记录 %d 条，日程 %d 项）",
            result["provider"],
            result["subject"],
            result["note_date"],
            result["note_count"],
            result["target_count"],
        )
    else:
        logger.warning("定时每日邮件发送失败: %s", result["error"])
        try:
            await context.bot.send_message(
                chat_id=ADMIN_USER_ID,
                text=(
                    "<b>每日定时邮件发送失败</b>\n\n"
                    f"原因：<code>{html.escape(result['error'])}</code>\n"
                    "可稍后发送 <code>/mail morning</code> 手动补发。"
                ),
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass


async def job_contest_reminders(context: ContextTypes.DEFAULT_TYPE) -> None:
    """每 10 分钟静默巡检：仅对推荐计分赛在开赛前约 30 分钟发送 1 次温和提醒，绝不刷屏"""
    now = datetime.now(TIMEZONE)
    http_client = get_http_client(context)

    cf_handle = get_cf_handle()
    user_cf_rating = 0
    if cf_handle:
        try:
            cf_sum = await fetch_cf_user_summary(cf_handle, client=http_client, now=now)
            if cf_sum.get("ok"):
                user_cf_rating = cf_sum["rating"]
        except Exception:
            pass

    cf_contests, ac_contests, lc_contests = await asyncio.gather(
        fetch_cf_upcoming_contests(client=http_client, user_rating=user_cf_rating, now=now),
        fetch_atcoder_upcoming_contests(client=http_client, now=now),
        fetch_leetcode_upcoming_contests(client=http_client, now=now),
    )

    min_sec = max(600, (CONTEST_REMINDER_MINUTES - 15) * 60)
    max_sec = (CONTEST_REMINDER_MINUTES + 10) * 60

    candidates = [
        c
        for c in (cf_contests + ac_contests + lc_contests)
        if c.get("recommended") and min_sec <= c["seconds_left"] <= max_sec
    ]
    if not candidates:
        return

    try:
        reminded: list[str] = json.loads(get_setting("reminded_contests", "[]") or "[]")
        if not isinstance(reminded, list):
            reminded = []
    except Exception:
        reminded = []
    reminded_set = set(reminded)

    sent_any = False
    for c in candidates:
        if c["key"] in reminded_set:
            continue
        st_str = c["start_dt"].astimezone(SHANGHAI_TZ).strftime("%m-%d %H:%M")
        msg_html = (
            "<b>即将开赛</b>\n\n"
            "<blockquote>"
            f'<code>{st_str}</code>  <a href="{c["url"]}">{html.escape(c["short_name"])}</a>'
            "</blockquote>\n\n"
            "主人，距离这场比赛开赛只剩约半小时了。现在正好确认一下报名状态、打开模板热热手，祝主人待会发挥顺利。"
        )
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("前往赛场 / 报名", url=c["url"]),
                    InlineKeyboardButton("竞赛面板", callback_data="p:acm"),
                ]
            ]
        )
        try:
            await context.bot.send_message(
                chat_id=ADMIN_USER_ID,
                text=msg_html,
                parse_mode=ParseMode.HTML,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
                reply_markup=kb,
            )
            reminded.append(c["key"])
            reminded_set.add(c["key"])
            sent_any = True
            logger.info("已发送赛前 30 分钟提醒: %s (%s)", c["key"], c["name"])
        except Exception as exc:
            logger.warning("发送赛前提醒失败 (%s): %s", c["key"], exc)

    if sent_any:
        set_setting("reminded_contests", json.dumps(reminded[-60:], ensure_ascii=False))


def _format_target_countdown_phrase(minutes_left: int) -> str:
    """格式化日程距离开始的中文相对时长提示"""
    if 23 * 60 + 40 <= minutes_left <= 24 * 60 + 15:
        return "约 24 小时"
    if minutes_left >= 60:
        h, m = divmod(minutes_left, 60)
        return f"约 {h} 小时" if m == 0 else f"约 {h} 小时 {m} 分钟"
    return f"约 {max(1, minutes_left)} 分钟"


def evaluate_due_target_reminders(
    now: datetime | None = None,
    reminded_keys: set[str] | None = None,
) -> list[dict]:
    """筛选当前达到提前 24h 提醒条件（纯日期按前一天 09:00，不足 24h 补发 1 次）的日程"""
    cur_now = (now or datetime.now(TIMEZONE)).astimezone(TIMEZONE)
    upcoming = get_upcoming_targets(now=cur_now)
    seen_keys = reminded_keys or set()
    due: list[dict] = []

    for t in upcoming:
        try:
            y, m, d = (int(p) for p in t["target_date"].split("-"))
        except Exception:
            continue
        start_hm = t.get("start_time") or _extract_target_start_time(t.get("time_range", ""))
        rem_key = f"{t['id']}:{t['target_date']}:{start_hm or 'ALLDAY'}"
        if rem_key in seen_keys:
            continue

        if start_hm:
            try:
                sh, sm = (int(p) for p in start_hm.split(":"))
                event_dt = datetime(y, m, d, sh, sm, tzinfo=TIMEZONE)
            except Exception:
                continue
            remind_at = event_dt - timedelta(hours=24)
            if remind_at <= cur_now < event_dt:
                mins_left = max(1, int((event_dt - cur_now).total_seconds() // 60))
                dt_lbl = _format_target_datetime_label(
                    t["target_date"],
                    t["days"],
                    t.get("time_range", ""),
                    short=True,
                    today=cur_now.date(),
                )
                due.append(
                    {
                        **t,
                        "reminder_key": rem_key,
                        "dt_label": dt_lbl,
                        "is_timed": True,
                        "countdown_phrase": _format_target_countdown_phrase(mins_left),
                    }
                )
        else:
            prev_day = date(y, m, d) - timedelta(days=1)
            remind_at = datetime(prev_day.year, prev_day.month, prev_day.day, 9, 0, tzinfo=TIMEZONE)
            cutoff_dt = datetime(y, m, d, 0, 0, tzinfo=TIMEZONE)
            if remind_at <= cur_now < cutoff_dt:
                dt_lbl = _format_target_datetime_label(
                    t["target_date"], t["days"], "", short=True, today=cur_now.date()
                )
                due.append(
                    {
                        **t,
                        "reminder_key": rem_key,
                        "dt_label": dt_lbl,
                        "is_timed": False,
                        "countdown_phrase": "明天",
                    }
                )
    return due


async def run_target_reminders_check(
    bot,
    chat_id: int,
    now: datetime | None = None,
) -> list[dict]:
    """执行一轮日程提前 24h 提醒巡检与持久化去重，返回成功发送的条目"""
    try:
        reminded: list[str] = json.loads(get_setting("reminded_targets", "[]") or "[]")
        if not isinstance(reminded, list):
            reminded = []
    except Exception:
        reminded = []
    reminded_set = set(reminded)

    due = evaluate_due_target_reminders(now=now, reminded_keys=reminded_set)
    if not due:
        return []

    kb = InlineKeyboardMarkup([[InlineKeyboardButton("查看日程看板", callback_data="p:targets")]])
    sent_items: list[dict] = []
    for item in due:
        if item["is_timed"]:
            hint_line = (
                f"主人，这项日程距离开始还有{item['countdown_phrase']}，"
                "提前备忘一下，记得提前做好准备。"
            )
        else:
            hint_line = "主人，这项日程就在明天，提前向主人备忘一声，祝明日一切顺心。"

        title_line = _format_target_title_with_remark(
            item["title"], item.get("remark", ""), bold_title=True
        )
        msg_html = (
            "<b>日程提前提醒</b>\n\n"
            "<blockquote>"
            f"{title_line}\n"
            f"<code>{html.escape(item['dt_label'])}</code>"
            "</blockquote>\n\n"
            f"{hint_line}"
        )
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=msg_html,
                parse_mode=ParseMode.HTML,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
                reply_markup=kb,
            )
            reminded.append(item["reminder_key"])
            reminded_set.add(item["reminder_key"])
            sent_items.append(item)
            logger.info("已发送日程 24h 提醒: %s (%s)", item["reminder_key"], item["title"])
        except Exception as exc:
            logger.warning("发送日程提醒失败 (%s): %s", item["reminder_key"], exc)

    if sent_items:
        set_setting("reminded_targets", json.dumps(reminded[-120:], ensure_ascii=False))
    return sent_items


async def job_target_reminders(context: ContextTypes.DEFAULT_TYPE) -> None:
    """每 10 分钟静默巡检：在日程开始前 24 小时自动发送 1 次温和提醒（绝不重复刷屏）"""
    await run_target_reminders_check(context.bot, ADMIN_USER_ID)


async def _run_morning_preview(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    status_msg = await update.effective_message.reply_text("正在为主人汇总今日早报与实时赛程...")
    try:
        await send_morning_digest(context, is_preview=True)
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass


async def cmd_morning(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _clear_pending(context)
    await _run_morning_preview(update, context)


async def cmd_acm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    status_msg = await update.effective_message.reply_text("正在拉取 Codeforces / AtCoder / LeetCode 实时战绩与赛程...")
    text, kb = await build_acm_panel(context, bypass_cache=True)
    await status_msg.edit_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def _execute_bind_cf(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    handle: str,
) -> None:
    msg = await message.reply_text(
        f"正在校验 Codeforces 账号 <code>{html.escape(handle)}</code>...",
        parse_mode=ParseMode.HTML,
    )
    summary = await fetch_cf_user_summary(handle, client=get_http_client(context))
    if not summary.get("ok"):
        await msg.edit_text(
            f"绑定 Codeforces 失败。\n\n原因：<code>{html.escape(summary.get('error') or '未知错误')}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    canon = summary["handle"]
    set_cf_handle(canon)

    rat_str = (
        f"<b>{summary['rating']}</b>（{html.escape(summary['rank_cn'])} · 最高 {summary['max_rating']}）"
        if summary["rating"] > 0
        else "<b>Unrated</b>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("立即预览早报", callback_data="a:morning"),
                InlineKeyboardButton("竞赛面板", callback_data="p:acm"),
            ]
        ]
    )
    await msg.edit_text(
        "<b>Codeforces 账号已绑定</b>\n\n"
        f"<blockquote>• Handle：<code>{html.escape(canon)}</code>\n"
        f"• 当前分数：{rat_str}\n"
        f"• 昨日 AC：<code>{summary['ac_yesterday']}</code> 题 · 连续刷题：<code>{summary['streak_days']}</code> 天\n"
        f"• 近期累计 AC：<code>{summary['total_ac']}</code> 题</blockquote>\n\n"
        f"<i>每日 {MORNING_DIGEST_HOUR:02d}:{MORNING_DIGEST_MINUTE:02d} 早报将自动播报分数与比赛倒计时。</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def _execute_bind_atcoder(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    handle: str,
) -> None:
    msg = await message.reply_text(
        f"正在校验 AtCoder 账号 <code>{html.escape(handle)}</code>...",
        parse_mode=ParseMode.HTML,
    )
    summary = await fetch_atcoder_user_summary(
        handle, client=get_http_client(context), verify_profile=True
    )
    if not summary.get("ok"):
        await msg.edit_text(
            f"绑定 AtCoder 失败。\n\n原因：<code>{html.escape(summary.get('error') or '未知错误')}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    canon = summary["handle"]
    set_atcoder_handle(canon)
    rat_str = (
        f"<b>{summary['rating']}</b>（{html.escape(summary['tier'])} · 最高 {summary['max_rating']} · 计分 {summary['contest_count']} 场）"
        if summary["rating"] > 0
        else "<b>Unrated</b>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("立即预览早报", callback_data="a:morning"),
                InlineKeyboardButton("竞赛面板", callback_data="p:acm"),
            ]
        ]
    )
    await msg.edit_text(
        "<b>AtCoder 账号已绑定</b>\n\n"
        f"<blockquote>• 用户名：<code>{html.escape(canon)}</code>\n"
        f"• 当前分数：{rat_str}</blockquote>\n\n"
        f"<i>每日 {MORNING_DIGEST_HOUR:02d}:{MORNING_DIGEST_MINUTE:02d} 早报与赛前提醒将同步追踪你的 AtCoder 战绩与 ABC 赛程。</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def cmd_cf(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    if not context.args:
        cur = get_cf_handle()
        if not cur:
            await update.effective_message.reply_text(
                "尚未绑定 Codeforces 账号。\n\n"
                "请发送：<code>/cf 你的Handle</code>\n"
                "<i>Handle 就是你个人主页 codeforces.com/profile/ 后面的英文用户名。</i>",
                parse_mode=ParseMode.HTML,
            )
            return
        await _execute_bind_cf(update.effective_message, context, cur)
        return

    arg = context.args[0].strip()
    if arg.lower() in ("off", "unbind", "解绑", "none"):
        set_cf_handle("")
        await update.effective_message.reply_text("已解绑 Codeforces 账号。")
        return
    if not is_valid_oj_handle(arg):
        await update.effective_message.reply_text(
            "Handle 格式有误（仅支持英文、数字、下划线、点或短横线），请核对后重试。"
        )
        return
    await _execute_bind_cf(update.effective_message, context, arg)


async def _execute_bind_leetcode(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    handle: str,
) -> None:
    msg = await message.reply_text(
        f"正在校验 LeetCode 国际站账号 <code>{html.escape(handle)}</code>...",
        parse_mode=ParseMode.HTML,
    )
    summary = await fetch_leetcode_user_summary(handle, client=get_http_client(context))
    if not summary.get("ok"):
        await msg.edit_text(
            f"绑定 LeetCode 失败。\n\n原因：<code>{html.escape(summary.get('error') or '未知错误')}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    canon = summary["handle"]
    set_leetcode_handle(canon)
    if summary["rating"] > 0:
        badge_txt = f" · {html.escape(summary['badge'])}" if summary.get("badge") else ""
        rat_str = f"<b>{summary['rating']}</b>（最高 {summary['max_rating']}{badge_txt} · 参赛 {summary['contest_count']} 场）"
    else:
        rat_str = "<b>Unrated</b>"

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("立即预览早报", callback_data="a:morning"),
                InlineKeyboardButton("竞赛面板", callback_data="p:acm"),
            ]
        ]
    )
    await msg.edit_text(
        "<b>LeetCode 国际站账号已绑定</b>\n\n"
        f"<blockquote>• 用户名：<code>{html.escape(canon)}</code>\n"
        f"• 竞赛分数：{rat_str}\n"
        f"• 已刷题目：<b>{summary['total_ac']}</b> 题（简 {summary['easy']} · 中 {summary['medium']} · 难 {summary['hard']}）\n"
        f"• 连续打卡：<code>{summary['streak_days']}</code> 天</blockquote>\n\n"
        f"<i>每日 {MORNING_DIGEST_HOUR:02d}:{MORNING_DIGEST_MINUTE:02d} 早报与赛前提醒将同步追踪你的 LeetCode 数据与周赛 / 双周赛。</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def cmd_leetcode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    if not context.args:
        cur = get_leetcode_handle()
        if not cur:
            await update.effective_message.reply_text(
                "尚未绑定 LeetCode 国际站账号。\n\n"
                "请发送：<code>/lc 你的用户名</code>\n"
                "<i>即个人主页 leetcode.com/u/ 后面的英文用户名。</i>",
                parse_mode=ParseMode.HTML,
            )
            return
        await _execute_bind_leetcode(update.effective_message, context, cur)
        return

    arg = context.args[0].strip()
    if arg.lower() in ("off", "unbind", "解绑", "none"):
        set_leetcode_handle("")
        await update.effective_message.reply_text("已解绑 LeetCode 账号。")
        return
    if not is_valid_oj_handle(arg):
        await update.effective_message.reply_text(
            "LeetCode 用户名格式有误（仅支持英文、数字、下划线、点或短横线），请核对后重试。"
        )
        return
    await _execute_bind_leetcode(update.effective_message, context, arg)


async def cmd_atcoder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    _clear_pending(context)
    if not context.args:
        cur = get_atcoder_handle()
        if not cur:
            await update.effective_message.reply_text(
                "尚未绑定 AtCoder 账号。\n\n"
                "请发送：<code>/atcoder 你的用户名</code>\n"
                "<i>即你个人主页 atcoder.jp/users/ 后面的用户名。</i>",
                parse_mode=ParseMode.HTML,
            )
            return
        await _execute_bind_atcoder(update.effective_message, context, cur)
        return

    arg = context.args[0].strip()
    if arg.lower() in ("off", "unbind", "解绑", "none"):
        set_atcoder_handle("")
        await update.effective_message.reply_text("已解绑 AtCoder 账号。")
        return
    if not is_valid_oj_handle(arg):
        await update.effective_message.reply_text(
            "AtCoder 用户名格式有误（仅支持英文、数字、下划线或短横线），请核对后重试。"
        )
        return
    await _execute_bind_atcoder(update.effective_message, context, arg)


async def _run_digest_preview(
    update: Update, context: ContextTypes.DEFAULT_TYPE, report_type: str, label: str
) -> None:
    if not await auth_check(update):
        return
    status_msg = await update.effective_message.reply_text(f"正在为主人整理{label}预览...")
    try:
        await send_digest_dispatch(context, report_type=report_type, is_preview=True)
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass


async def cmd_digest(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _clear_pending(context)
    await _run_digest_preview(update, context, "daily", "今日晚报")


async def cmd_weekly(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _clear_pending(context)
    await _run_digest_preview(update, context, "weekly", "周度特刊")


async def cmd_monthly(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _clear_pending(context)
    await _run_digest_preview(update, context, "monthly", "月度特刊")


async def cmd_annual(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _clear_pending(context)
    await _run_digest_preview(update, context, "annual", "年度史册特刊")


# ==================== 全局错误处理与生命周期挂钩 ====================
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    err = context.error
    if isinstance(err, RetryAfter):
        logger.warning("触发 Telegram 限流，等待 %s 秒后重试", err.retry_after)
        return
    if isinstance(err, (NetworkError, TimedOut)):
        logger.warning("Telegram 网络瞬断（将自动重连）：%s", err)
        return
    if isinstance(err, BadRequest):
        logger.error("Telegram 请求被拒：%s", err)
    else:
        logger.exception("未捕获的运行时异常", exc_info=err)

    if isinstance(update, Update) and update.effective_message and update.effective_user:
        if update.effective_user.id == ADMIN_USER_ID:
            try:
                await update.effective_message.reply_text(
                    "刚才处理请求时遇到一点意外波动，已记入日志，请主人稍后重试。"
                )
            except Exception:
                pass


async def post_init(application: Application) -> None:
    application.bot_data["http_client"] = create_http_client()
    application.bot_data["started_at"] = time.monotonic()

    commands = get_bot_commands()
    try:
        await application.bot.set_my_commands(commands, scope=BotCommandScopeDefault())
        await application.bot.set_my_commands(
            commands, scope=BotCommandScopeChat(chat_id=ADMIN_USER_ID)
        )
        await application.bot.set_chat_menu_button(
            chat_id=ADMIN_USER_ID, menu_button=MenuButtonCommands()
        )
        logger.info("Telegram 原生左下角菜单已刷新（共 %d 项指令）", len(commands))
    except Exception as exc:
        logger.warning("注册原生菜单失败: %s", exc)

    # 升级迁移：一次性清理客户端残留的旧版底部常驻「打卡」键盘
    if get_setting("habit_kb_cleared") != "1":
        try:
            await application.bot.send_message(
                chat_id=ADMIN_USER_ID,
                text="系统已升级完成：习惯追踪模块与底部常驻按键已移除，界面恢复极简纯净。",
                reply_markup=ReplyKeyboardRemove(),
            )
            set_setting("habit_kb_cleared", "1")
            logger.info("已完成旧版底部打卡键盘的一次性清理")
        except Exception as exc:
            logger.warning("清理旧版底部键盘通知失败: %s", exc)


async def post_shutdown(application: Application) -> None:
    http_client: httpx.AsyncClient | None = application.bot_data.pop("http_client", None)
    if http_client is not None:
        await http_client.aclose()
        logger.info("共享 HTTP 客户端已优雅关闭")


# ==================== 主程序启动 ====================
def main() -> None:
    setup_logging()
    validate_config()
    init_db()

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_error_handler(error_handler)

    # 基础、运维与周期预览指令
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("poll", cmd_poll))
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("del", cmd_del))
    app.add_handler(CommandHandler("export", cmd_export))

    app.add_handler(CommandHandler("morning", cmd_morning))
    app.add_handler(CommandHandler("acm", cmd_acm))
    app.add_handler(CommandHandler("cf", cmd_cf))
    app.add_handler(CommandHandler("atcoder", cmd_atcoder))
    app.add_handler(CommandHandler("ac", cmd_atcoder))
    app.add_handler(CommandHandler("lc", cmd_leetcode))
    app.add_handler(CommandHandler("leetcode", cmd_leetcode))

    app.add_handler(CommandHandler("digest", cmd_digest))
    app.add_handler(CommandHandler("daily", cmd_digest))
    app.add_handler(CommandHandler("weekly", cmd_weekly))
    app.add_handler(CommandHandler("monthly", cmd_monthly))
    app.add_handler(CommandHandler("annual", cmd_annual))

    # 日程倒数指令
    app.add_handler(CommandHandler("target", cmd_target))
    app.add_handler(CommandHandler("targets", cmd_targets))
    app.add_handler(CommandHandler("alltargets", cmd_alltargets))
    app.add_handler(CommandHandler("deltarget", cmd_deltarget))

    # 日常记录、Google 日历与每日邮件指令
    app.add_handler(CommandHandler("note", cmd_note))
    app.add_handler(CommandHandler("notes", cmd_notes))
    app.add_handler(CommandHandler("delnote", cmd_delnote))
    app.add_handler(CommandHandler("cal", cmd_cal))
    app.add_handler(CommandHandler("calendar", cmd_cal))
    app.add_handler(CommandHandler("mail", cmd_mail))

    # 关键词屏蔽指令
    app.add_handler(CommandHandler("block", cmd_block))
    app.add_handler(CommandHandler("blocklist", cmd_blocklist))
    app.add_handler(CommandHandler("filters", cmd_blocklist))
    app.add_handler(CommandHandler("unblock", cmd_unblock))

    # 按钮回调、OPML 文档导入与控制中心引导输入
    app.add_handler(CallbackQueryHandler(handle_callback_query))
    app.add_handler(MessageHandler(filters.Document.ALL & ~filters.COMMAND, handle_opml_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_pending_text_input))

    job_queue = app.job_queue
    job_queue.run_repeating(
        job_poll_feeds,
        interval=timedelta(minutes=POLL_INTERVAL_MINUTES),
        first=15,
        job_kwargs={"misfire_grace_time": 120, "coalesce": True, "max_instances": 1},
    )
    morning_time = dt_module.time(
        hour=MORNING_DIGEST_HOUR, minute=MORNING_DIGEST_MINUTE, tzinfo=TIMEZONE
    )
    job_queue.run_daily(
        job_morning_digest,
        time=morning_time,
        job_kwargs={"misfire_grace_time": 300, "coalesce": True, "max_instances": 1},
    )
    daily_mail_time = dt_module.time(
        hour=DAILY_MAIL_HOUR, minute=DAILY_MAIL_MINUTE, tzinfo=TIMEZONE
    )
    job_queue.run_daily(
        job_daily_email,
        time=daily_mail_time,
        job_kwargs={"misfire_grace_time": 300, "coalesce": True, "max_instances": 1},
    )
    digest_time = dt_module.time(
        hour=EVENING_DIGEST_HOUR, minute=EVENING_DIGEST_MINUTE, tzinfo=TIMEZONE
    )
    job_queue.run_daily(
        job_evening_digest,
        time=digest_time,
        job_kwargs={"misfire_grace_time": 300, "coalesce": True, "max_instances": 1},
    )
    job_queue.run_repeating(
        job_contest_reminders,
        interval=timedelta(minutes=10),
        first=120,
        job_kwargs={"misfire_grace_time": 120, "coalesce": True, "max_instances": 1},
    )
    job_queue.run_repeating(
        job_target_reminders,
        interval=timedelta(minutes=10),
        first=90,
        job_kwargs={"misfire_grace_time": 120, "coalesce": True, "max_instances": 1},
    )

    logger.info("NewsFlash Telegram Bot 已启动，正在长轮询中...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
