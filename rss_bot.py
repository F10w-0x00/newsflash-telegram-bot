#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
NewsFlash Telegram Bot
-----------------------
- 33 套二次元伴侣人设无重复袋式轮换（纯净台词，绝无设定标签与自我标称）
- 全局 100% 纯文本极简排版，严格零 Emoji，唯一称谓「主人」
- 主人个人博客专享 ID = 1（列表置顶、专栏置顶、全周期写作活跃度陪伴）
- 日程倒数看板：支持完整年份 YYYY-MM-DD，到期自动清理，与节假分区清晰展示
- 智能时序晋级周期特刊：日报 / 周报 / 月报 / 年报，每晚 22:00 仅推最高层级 1 张精编卡片
- Telegra.ph 全量收录与多卷防爆分卷引擎：零精选截断、零重复、等宽精确时间戳、卡片内直达阅读（关闭底部冗赘预览框）
- 并发 RSS/Atom 静默轮询（支持 ETag / Last-Modified 条件请求、源健康度监控、自动清理过期缓存）
- 动态 + 追溯双重严格关键词屏蔽、OPML 拖拽并发导入导出、一键导出复刻 Skill 归档包
- 原生零依赖 .env 环境变量加载，代码库与生产环境完全同源、零硬编码凭据
"""

import asyncio
import datetime as dt_module
import html
import io
import json
import logging
import os
import random
import secrets
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from zoneinfo import ZoneInfo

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
    WebAppInfo,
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
EVENING_DIGEST_HOUR = int(os.getenv("EVENING_DIGEST_HOUR", "22") or "22")
EVENING_DIGEST_MINUTE = int(os.getenv("EVENING_DIGEST_MINUTE", "0") or "0")
ARTICLE_RETENTION_DAYS = max(7, int(os.getenv("ARTICLE_RETENTION_DAYS", "35") or "35"))
DIGEST_WEB_DIR = os.getenv("DIGEST_WEB_DIR", "").strip()
DIGEST_WEB_BASE_URL = os.getenv("DIGEST_WEB_BASE_URL", "").strip().rstrip("/")
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

MAX_TELEGRAPH_PAGE_BYTES = 36000
TELEGRAPH_OVERHEAD_RESERVE = 1800
POLL_CONCURRENCY = 5

logger = logging.getLogger("newsflash")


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
    "title_daily": "NewsFlash 晚间精编 · {title_date}",
    "daily_opening_active": "夜色深了，方才看见主人博客上新落下的字句（{blog_status_text}），字里行间都是凝神思考后的余温。忙了这一整天，肩膀一定酸了吧，先靠过来歇一歇。",
    "daily_opening_quiet": "{blog_status_text}，难得有这样不必被文字催促的夜晚。我替主人把桌上的台灯调暗了些，今夜什么都不必多想，安心享受这份清静就好。",
    "daily_countdown_remark": "日历上的日子我替主人悄悄记着呢，离 {holiday_name} 还有 {holiday_days} 天，主人挂心的「{custom_name}」也只剩 {custom_days} 天了。步子慢一点也没关系，天塌下来也有我替主人挡着。",
    "daily_transition": "来，趁着热茶刚泡好，我把近期要紧的日程念给主人听：",
    "daily_closing": "被角已经替主人掖好了，手机就放到够不着的地方吧。主人，晚安，今夜只管做个松快的好梦。",
    "title_weekly": "NewsFlash 周度特刊 · {title_date}",
    "weekly_opening_active": "周日的晚风吹在窗纱上真舒服呀。这一周主人足足写下了 {master_week_count} 篇长文，那份专注的模样真让人着迷。今晚就让我好好犒劳主人，把这一周的收获慢慢盘点一番。",
    "weekly_opening_quiet": "转眼又是周日夜里了。这一礼拜主人没有勉强自己动笔，而是把精力留给了眼前的生活，这才是最聪明的选择。来，喝口温水，把这一周攒下的疲乏都卸在我这儿吧。",
    "weekly_countdown_remark": "这一周过得稳稳当当。往下周看去，离 {holiday_name} 还有 {holiday_days} 天，离「{custom_name}」也只有 {custom_days} 天了。不管下周事情多不多，主人的节奏永远是最重要的，今晚先把心放宽。",
    "weekly_transition": "翻开这一周的备忘录，下周的几个关键节点我都替主人理顺了：",
    "weekly_closing": "周日的夜晚最适合把思绪彻底放空。闭上眼睛吧，主人晚安，明天醒来又是精力充沛的一周。",
    "title_monthly": "NewsFlash 月度特刊 · {title_date}",
    "monthly_opening_active": "{month} 月的最后一页日历快要翻过去了。整整一个月里，主人留下了 {master_month_count} 篇沉甸甸的文章。看着主人在时光里留下的脚印，我心里真是既心疼又骄傲。",
    "monthly_opening_quiet": "{month} 月在不知不觉中走到了尾声。这个月主人虽然少有动笔，但每一次呼吸、每一场好眠，都是实实在在的沉淀。日子是过给自己的，主人能舒心比什么都强。",
    "monthly_countdown_remark": "一个月的忙碌总算告一段落。往新月份看，距 {holiday_name} 还有 {holiday_days} 天，那件重要的「{custom_name}」也还剩 {custom_days} 天。路是一步步走的，下个月我也一样寸步不离地陪着主人。",
    "monthly_transition": "把这个月的记事册摊开，走过的路和下个月的安排都在这里了：",
    "monthly_closing": "跟过去这三十天的奔波好好道个别吧。深呼吸，把肩头沉重的东西都放下。主人晚安，愿新月份的第一缕阳光温柔地唤醒你。",
    "title_annual": "NewsFlash 年度史册 · {title_date}",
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

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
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


# ==================== 工具函数：博客判定、关键词屏蔽、消息分片 ====================
def is_master_feed(feed_id: int, feed_url: str) -> bool:
    if feed_id == 1:
        return True
    if MASTER_BLOG_URL and feed_url:
        norm_master = MASTER_BLOG_URL.rstrip("/").lower()
        if norm_master and norm_master in feed_url.lower():
            return True
    return False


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
) -> None:
    """按段落安全分片发送 HTML 长消息，避免触发 Telegram 4096 字符上限"""
    current: list[str] = []
    current_len = 0
    sep_len = len(separator)

    for block in blocks:
        add_len = len(block) + (sep_len if current else 0)
        if current and current_len + add_len > max_len:
            await message.reply_text(
                separator.join(current),
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=disable_web_page_preview,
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
            disable_web_page_preview=disable_web_page_preview,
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


async def fetch_feed(
    url: str,
    client: httpx.AsyncClient | None = None,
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

    owns_client = client is None
    active_client = client or create_http_client()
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
    """并发轮询所有订阅源，支持条件请求缓存与源健康状态记录"""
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
        conn.commit()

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
    return {
        "total_feeds": len(feeds),
        "updated_feeds": updated_feeds,
        "not_modified_feeds": not_modified_feeds,
        "failed_feeds": failed_feeds,
        "new_articles": new_articles,
        "elapsed_sec": elapsed,
    }


# ==================== 主人博客状态侦测 ====================
async def get_master_blog_stats(client: httpx.AsyncClient | None = None) -> dict:
    """支持 RSS 与 Atom，统一按配置时区核算主人博客写作活跃度（网络异常时降级至本地库）"""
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

    parsed_items: list[tuple[datetime, str]] = []
    res = await fetch_feed(MASTER_BLOG_RSS, client=client, timeout=8.0)
    if res.status == "ok" and res.feed is not None:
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
                rows = conn.execute(
                    "SELECT title, published_at FROM articles WHERE feed_id = 1 ORDER BY published_at DESC"
                ).fetchall()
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

    return stats


# ==================== 内置中国法定节假日表与倒数/历程系统 ====================
CN_HOLIDAYS_BY_YEAR: dict[int, list[tuple[str, str]]] = {
    2025: [
        ("元旦", "2025-01-01"),
        ("春节", "2025-01-29"),
        ("清明节", "2025-04-04"),
        ("劳动节", "2025-05-01"),
        ("端午节", "2025-05-31"),
        ("国庆节", "2025-10-01"),
        ("中秋节", "2025-10-06"),
    ],
    2026: [
        ("元旦", "2026-01-01"),
        ("春节", "2026-02-17"),
        ("清明节", "2026-04-05"),
        ("劳动节", "2026-05-01"),
        ("端午节", "2026-06-19"),
        ("中秋节", "2026-09-25"),
        ("国庆节", "2026-10-01"),
    ],
    2027: [
        ("元旦", "2027-01-01"),
        ("春节", "2027-02-06"),
        ("清明节", "2027-04-05"),
        ("劳动节", "2027-05-01"),
        ("端午节", "2027-06-09"),
        ("中秋节", "2027-09-15"),
        ("国庆节", "2027-10-01"),
    ],
    2028: [
        ("元旦", "2028-01-01"),
        ("春节", "2028-01-26"),
        ("清明节", "2028-04-04"),
        ("劳动节", "2028-05-01"),
        ("端午节", "2028-05-28"),
        ("国庆节", "2028-10-01"),
        ("中秋节", "2028-10-03"),
    ],
    2029: [
        ("元旦", "2029-01-01"),
        ("春节", "2029-02-13"),
        ("清明节", "2029-04-04"),
        ("劳动节", "2029-05-01"),
        ("端午节", "2029-06-16"),
        ("中秋节", "2029-09-22"),
        ("国庆节", "2029-10-01"),
    ],
    2030: [
        ("元旦", "2030-01-01"),
        ("春节", "2030-02-03"),
        ("清明节", "2030-04-05"),
        ("劳动节", "2030-05-01"),
        ("端午节", "2030-06-05"),
        ("中秋节", "2030-09-12"),
        ("国庆节", "2030-10-01"),
    ],
}


def get_next_holiday(today: date | None = None) -> tuple[str, int, str]:
    """零网络延迟的精确中国法定节假日计算，返回 (节日名, 剩余天数, YYYY-MM-DD)"""
    now = today or datetime.now(TIMEZONE).date()
    candidates: list[tuple[date, str]] = []

    for yr in (now.year, now.year + 1):
        entries = CN_HOLIDAYS_BY_YEAR.get(yr)
        if entries:
            for name, d_str in entries:
                candidates.append((datetime.strptime(d_str, "%Y-%m-%d").date(), name))
        else:
            for name, md in (("元旦", "01-01"), ("清明节", "04-05"), ("劳动节", "05-01"), ("国庆节", "10-01")):
                candidates.append((datetime.strptime(f"{yr}-{md}", "%Y-%m-%d").date(), name))

    candidates.sort(key=lambda item: item[0])
    for h_date, name in candidates:
        if h_date >= now:
            return name, (h_date - now).days, h_date.strftime("%Y-%m-%d")

    next_new_year = date(now.year + 1, 1, 1)
    return "元旦", (next_new_year - now).days, next_new_year.strftime("%Y-%m-%d")


def prune_expired_targets(today: date | None = None) -> int:
    """自动删除已过期（早于今日）的历史日程"""
    today_str = (today or datetime.now(TIMEZONE).date()).strftime("%Y-%m-%d")
    with get_db() as conn:
        res = conn.execute("DELETE FROM countdown_targets WHERE target_date < ?", (today_str,))
        deleted = res.rowcount or 0
    if deleted > 0:
        logger.info("已自动清理 %d 条已过期的日程记录", deleted)
    return deleted


def get_upcoming_targets(today: date | None = None) -> list[dict]:
    """清理过期日程并返回按临近程度排序的未来日程列表"""
    now = today or datetime.now(TIMEZONE).date()
    prune_expired_targets(now)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, title, target_date FROM countdown_targets ORDER BY target_date ASC, id ASC"
        ).fetchall()

    upcoming: list[dict] = []
    for r in rows:
        try:
            t_date = datetime.strptime(r["target_date"], "%Y-%m-%d").date()
        except ValueError:
            continue
        diff = (t_date - now).days
        if diff >= 0:
            upcoming.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "target_date": r["target_date"],
                    "days": diff,
                }
            )
    return upcoming


def parse_target_date(date_str: str, today: date | None = None) -> tuple[str | None, str | None]:
    now = today or datetime.now(TIMEZONE).date()
    s = (
        date_str.replace("年", "-")
        .replace("月", "-")
        .replace("日", "")
        .replace(".", "-")
        .replace("/", "-")
        .strip()
    )
    parts = [p for p in s.split("-") if p]
    try:
        if len(parts) == 3:
            y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        elif len(parts) == 2:
            m, d = int(parts[0]), int(parts[1])
            target_this_year = date(now.year, m, d)
            y = now.year + 1 if target_this_year < now else now.year
        else:
            return None, "日期格式不支持，请使用如 2026-11-14 或 11-14"
        target_date = date(y, m, d)
        return target_date.strftime("%Y-%m-%d"), None
    except ValueError as exc:
        return None, f"日期解析失败：{exc}"


# ==================== 鉴权校验 ====================
async def auth_check(update: Update) -> bool:
    user = update.effective_user
    if not user or user.id != ADMIN_USER_ID:
        if update.effective_message:
            await update.effective_message.reply_text("未授权访问。")
        return False
    return True


# ==================== 菜单与指令文案 ====================
HELP_TEXT = (
    "<b>NewsFlash 指令与功能指南</b>\n\n"
    "<b>一、 晚报与周期特刊</b>\n"
    "• <code>/digest</code>（或 <code>/daily</code>）- 手动预览今日晚报\n"
    "• <code>/weekly</code> - 预览周度特刊（每周日晚 22:00 自动推送）\n"
    "• <code>/monthly</code> - 预览月度特刊（每月末晚 22:00 自动推送）\n"
    "• <code>/annual</code> - 预览年度史册（每年 12 月 31 日晚自动推送）\n\n"
    "<b>二、 采集与系统运维</b>\n"
    "• <code>/poll</code> - 立即并发抓取全部订阅源最新动态\n"
    "• <code>/status</code> - 查看运行状态、源健康度与下次推送倒计时\n\n"
    "<b>三、 日程倒数看板</b>\n"
    "• <code>/target &lt;日期&gt; &lt;事项&gt;</code> - 新增或更新日程目标（过期后自动清理）\n"
    "  <i>例：<code>/target 2026-12-20 研究生初试</code></i>\n"
    "• <code>/targets</code> - 查看当前日程倒数列表\n"
    "• <code>/deltarget &lt;编号&gt;</code> - 手动移除指定日程\n\n"
    "<b>四、 订阅管理</b>\n"
    "• <code>/add &lt;URL&gt;</code> - 添加 RSS/Atom 订阅源\n"
    "• <code>/list</code> - 查看订阅列表与健康状态（主人博客置顶第 1 位）\n"
    "• <code>/del &lt;编号&gt;</code> - 取消指定订阅\n"
    "• <b>直接发送 .opml 文件</b> - 并发探测连通性并批量导入\n"
    "• <code>/export</code> - 导出标准 .opml 订阅文件\n"
    "• <code>/export_skill</code> - 一键导出含订阅、33 人设与屏蔽规则的复刻 Skill 压缩包\n\n"
    "<b>五、 关键词屏蔽</b>\n"
    "• <code>/block &lt;源编号&gt; &lt;关键词...&gt;</code> - 添加标题屏蔽词并追溯清理历史缓存\n"
    "• <code>/blocklist</code> - 查看当前屏蔽规则列表\n"
    "• <code>/unblock &lt;规则ID&gt;</code> 或 <code>/unblock &lt;源编号&gt; &lt;关键词&gt;</code> - 解除屏蔽\n\n"
    "<i>全天后台静默轮询采集；每晚 22:00 准时为主人送达精编晚报。</i>"
)


def build_menu_keyboard() -> InlineKeyboardMarkup:
    """纯文字对称双列控制面板，严格零 Emoji"""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("预览日报", callback_data="menu_digest"),
                InlineKeyboardButton("立即抓取", callback_data="menu_poll"),
            ],
            [
                InlineKeyboardButton("预览周报", callback_data="menu_weekly"),
                InlineKeyboardButton("预览月报", callback_data="menu_monthly"),
            ],
            [
                InlineKeyboardButton("预览年报", callback_data="menu_annual"),
                InlineKeyboardButton("系统状态", callback_data="menu_status"),
            ],
            [
                InlineKeyboardButton("订阅列表", callback_data="menu_list"),
                InlineKeyboardButton("日程看板", callback_data="menu_targets"),
            ],
            [
                InlineKeyboardButton("屏蔽过滤", callback_data="menu_blocklist"),
                InlineKeyboardButton("导出 OPML", callback_data="menu_export"),
            ],
            [
                InlineKeyboardButton("导出 Skill", callback_data="menu_export_skill"),
                InlineKeyboardButton("指令指南", callback_data="menu_help"),
            ],
        ]
    )


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    greeting = get_time_greeting()
    await update.effective_message.reply_text(
        f"{greeting}，NewsFlash 已就绪。",
        reply_markup=ReplyKeyboardRemove(),
    )
    welcome = (
        "<b>NewsFlash 控制中心</b>\n\n"
        f"后台每 {POLL_INTERVAL_MINUTES} 分钟静默采集一次订阅动态，"
        f"每晚 {EVENING_DIGEST_HOUR:02d}:{EVENING_DIGEST_MINUTE:02d} 准时为主人送达精编晚报。\n\n"
        "请从下方选择快捷操作，或点击左下角 <code>Menu</code> 浏览全部指令："
    )
    await update.effective_message.reply_text(
        welcome, parse_mode=ParseMode.HTML, reply_markup=build_menu_keyboard()
    )


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    await update.effective_message.reply_text(
        "<b>NewsFlash 控制中心</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=build_menu_keyboard(),
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    await update.effective_message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    now = datetime.now(TIMEZONE)
    since_24h_str = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        feed_count = conn.execute("SELECT COUNT(*) FROM feeds").fetchone()[0]
        unhealthy = conn.execute(
            "SELECT id, title, consecutive_failures, last_error "
            "FROM feeds WHERE consecutive_failures >= 2 ORDER BY id ASC"
        ).fetchall()
        art_total = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        art_24h = conn.execute(
            "SELECT COUNT(*) FROM articles WHERE published_at >= ?", (since_24h_str,)
        ).fetchone()[0]
        filter_count = conn.execute("SELECT COUNT(*) FROM feed_filters").fetchone()[0]
        last_poll_at = get_setting("last_poll_at", "尚未记录", conn)

    upcoming = get_upcoming_targets(now.date())

    started_at = context.application.bot_data.get("started_at")
    uptime_str = format_duration_cn(time.monotonic() - started_at) if started_at else "未知"

    next_digest = now.replace(
        hour=EVENING_DIGEST_HOUR, minute=EVENING_DIGEST_MINUTE, second=0, microsecond=0
    )
    if next_digest <= now:
        next_digest += timedelta(days=1)
    next_digest_delta = format_duration_cn((next_digest - now).total_seconds())

    lines = [
        "<b>NewsFlash 系统运转简报</b>",
        "",
        f"• 持续在线：{uptime_str}",
        f"• 订阅源数：<b>{feed_count}</b> 个（健康 {feed_count - len(unhealthy)} / 异常 {len(unhealthy)}）",
        f"• 过去 24h 待发池：<b>{art_24h}</b> 篇（库内累计 {art_total} 篇）",
        f"• 进行中日程：{len(upcoming)} 项",
        f"• 关键词屏蔽规则：{filter_count} 条",
        f"• 最近轮询：{html.escape(last_poll_at or '尚未记录')}",
        f"• 下次晚报：{next_digest.strftime('%m-%d %H:%M')}（距今 {next_digest_delta}）",
    ]

    if unhealthy:
        lines.append("")
        lines.append("<b>近期连续拉取异常的订阅源：</b>")
        for row in unhealthy:
            lines.append(
                f"• [{row['id']}] {html.escape(row['title'])} "
                f"（连续失败 {row['consecutive_failures']} 次：{html.escape(row['last_error'] or '未知异常')}）"
            )

    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def cmd_poll(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    status_msg = await update.effective_message.reply_text("正在为主人并发刷新全部订阅源...")
    summary = await poll_all_feeds(client=get_http_client(context), force_refresh=False)

    lines = [
        "<b>订阅源即时抓取完成</b>",
        f"• 扫描订阅源：{summary['total_feeds']} 个（更新 {summary['updated_feeds']} / 无变更 {summary['not_modified_feeds']} / 异常 {len(summary['failed_feeds'])}）",
        f"• 新收录文章：<b>{summary['new_articles']}</b> 篇",
        f"• 总耗时：{summary['elapsed_sec']:.2f} 秒",
    ]
    if summary["failed_feeds"]:
        lines.append("")
        lines.append("<b>拉取异常列表：</b>")
        for fid, title, err in summary["failed_feeds"][:8]:
            lines.append(f"• [{fid}] {html.escape(title)}：<code>{html.escape(err)}</code>")

    await status_msg.edit_text("\n".join(lines), parse_mode=ParseMode.HTML)


# ==================== 订阅管理指令 ====================
async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    if not context.args:
        await update.effective_message.reply_text(
            "格式错误，请使用：<code>/add https://example.com/feed.xml</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    url = context.args[0].strip()
    if not url.startswith(("http://", "https://")):
        await update.effective_message.reply_text(
            "链接格式无效，请输入以 <code>http://</code> 或 <code>https://</code> 开头的订阅地址。",
            parse_mode=ParseMode.HTML,
        )
        return

    msg = await update.effective_message.reply_text("正在探测订阅源连通性...")
    res = await fetch_feed(url, client=get_http_client(context))
    if res.status != "ok" or res.feed is None:
        await msg.edit_text(
            f"无法添加该订阅源。\n\n原因：<code>{html.escape(res.error or '未知错误')}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    title = (getattr(res.feed.feed, "title", None) or url).strip()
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
                (title, url, res.etag, res.last_modified, now_str),
            )
            feed_id = cur.lastrowid
            filters_map = load_filters_map(conn)
            inserted_count = _save_feed_entries(
                conn, feed_id, res.feed.entries, now, since_24h, filters_map
            )
            conn.commit()

        await msg.edit_text(
            f"已为主人添加订阅源：\n\n"
            f"<b>[{feed_id}]</b> {html.escape(title)}\n"
            f"<code>{html.escape(url)}</code>\n\n"
            f"<i>已同步收录过去 24 小时内的 {inserted_count} 篇最新文章，将在今晚 {EVENING_DIGEST_HOUR:02d}:{EVENING_DIGEST_MINUTE:02d} 晚报中呈现。</i>",
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except sqlite3.IntegrityError:
        await msg.edit_text("该订阅源已在列表中，无需重复添加。")


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    with get_db() as conn:
        feeds = conn.execute(
            "SELECT id, title, url, consecutive_failures, last_error FROM feeds ORDER BY id ASC"
        ).fetchall()

    if not feeds:
        await update.effective_message.reply_text(
            "当前暂无任何订阅，请发送 <code>/add &lt;URL&gt;</code> 或直接发送 <code>.opml</code> 文件导入。",
            parse_mode=ParseMode.HTML,
        )
        return

    blocks = [f"<b>已订阅博客列表（共 {len(feeds)} 源）：</b>"]
    for f in feeds:
        badges = []
        if is_master_feed(f["id"], f["url"]):
            badges.append("主人博客")
        if (f["consecutive_failures"] or 0) >= 2:
            badges.append(f"连续异常 {f['consecutive_failures']} 次")
        badge_str = f" <i>({' · '.join(badges)})</i>" if badges else ""
        entry_text = (
            f"<b>[{f['id']}]</b> {html.escape(f['title'])}{badge_str}\n"
            f"<code>{html.escape(f['url'])}</code>"
        )
        if (f["consecutive_failures"] or 0) >= 2 and f["last_error"]:
            entry_text += f"\n<i>最近错误：{html.escape(f['last_error'])}</i>"
        blocks.append(entry_text)

    await send_html_chunked(update.effective_message, blocks)


async def cmd_del(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    if not context.args:
        await update.effective_message.reply_text(
            "格式错误，请使用：<code>/del &lt;编号&gt;</code>（编号可通过 /list 查看）",
            parse_mode=ParseMode.HTML,
        )
        return
    raw_id = context.args[0].strip()
    if not raw_id.isdigit():
        await update.effective_message.reply_text("订阅编号必须为纯数字，请发送 <code>/list</code> 核对。", parse_mode=ParseMode.HTML)
        return
    feed_id = int(raw_id)

    with get_db() as conn:
        row = conn.execute("SELECT id, title FROM feeds WHERE id = ?", (feed_id,)).fetchone()
        if not row:
            await update.effective_message.reply_text(
                f"未找到编号为 <code>{feed_id}</code> 的订阅源，请发送 <code>/list</code> 核对。",
                parse_mode=ParseMode.HTML,
            )
            return
        conn.execute("DELETE FROM feed_filters WHERE feed_id = ?", (feed_id,))
        conn.execute("DELETE FROM articles WHERE feed_id = ?", (feed_id,))
        conn.execute("DELETE FROM feeds WHERE id = ?", (feed_id,))
        conn.commit()

    await update.effective_message.reply_text(
        f"已移除订阅源 <b>[{feed_id}] {html.escape(row['title'])}</b> 及其关联屏蔽规则。",
        parse_mode=ParseMode.HTML,
    )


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
async def cmd_target(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    if not context.args or len(context.args) < 2:
        await update.effective_message.reply_text(
            "格式错误，请使用：<code>/target &lt;日期&gt; &lt;事项名称&gt;</code>\n"
            "<i>示例：<code>/target 2026-12-20 期末考试</code></i>",
            parse_mode=ParseMode.HTML,
        )
        return

    date_str = context.args[0].strip()
    title = " ".join(context.args[1:]).strip()
    if not title:
        await update.effective_message.reply_text("事项名称不能为空，请补充后重试。")
        return

    target_date, err = parse_target_date(date_str)
    if err or not target_date:
        await update.effective_message.reply_text(html.escape(err or "日期格式无效"), parse_mode=ParseMode.HTML)
        return

    now = datetime.now(TIMEZONE).date()
    t_date = datetime.strptime(target_date, "%Y-%m-%d").date()
    diff_days = (t_date - now).days
    if diff_days < 0:
        await update.effective_message.reply_text(
            f"日期 <code>{target_date}</code> 已经过去，日程倒数仅支持今天及以后的日期。",
            parse_mode=ParseMode.HTML,
        )
        return

    with get_db() as conn:
        cur = conn.cursor()
        existing = cur.execute(
            "SELECT id FROM countdown_targets WHERE title = ?",
            (title,),
        ).fetchone()
        if existing:
            new_id = existing["id"]
            cur.execute(
                "UPDATE countdown_targets SET target_date = ?, remark = '' WHERE id = ?",
                (target_date, new_id),
            )
            conn.commit()
            action_desc = "已为主人更新日程倒数"
        else:
            cur.execute(
                "INSERT INTO countdown_targets (title, target_date, remark) VALUES (?, ?, '')",
                (title, target_date),
            )
            conn.commit()
            new_id = cur.lastrowid
            action_desc = "已为主人记入日程倒数"

    desc = "<b>就在今天</b>" if diff_days == 0 else f"<b>{diff_days}</b> 天后"
    await update.effective_message.reply_text(
        f"{action_desc}：\n<b>[{new_id}] {html.escape(title)}</b> · {desc}（<code>{target_date}</code>）",
        parse_mode=ParseMode.HTML,
    )


async def cmd_targets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    upcoming = get_upcoming_targets()
    if not upcoming:
        await update.effective_message.reply_text(
            "当前暂无进行中的日程。\n"
            "发送 <code>/target &lt;日期&gt; &lt;事项名称&gt;</code> 即可添加。",
            parse_mode=ParseMode.HTML,
        )
        return

    lines = ["<b>日程倒数看板</b>", ""]
    for t in upcoming:
        day_label = "<b>就在今天</b>" if t["days"] == 0 else f"<code>{t['days']}</code> 天后"
        lines.append(
            f"• <b>[{t['id']}]</b> {day_label} · {html.escape(t['title'])}（<code>{t['target_date']}</code>）"
        )

    lines.append("\n<i>移除指令：<code>/deltarget &lt;编号&gt;</code>（过期日程会自动清理）</i>")
    await send_html_chunked(update.effective_message, lines, separator="\n")


async def cmd_deltarget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    if not context.args:
        await update.effective_message.reply_text(
            "格式错误，请使用：<code>/deltarget &lt;编号&gt;</code>（编号可通过 /targets 查看）",
            parse_mode=ParseMode.HTML,
        )
        return
    raw_id = context.args[0].strip()
    if not raw_id.isdigit():
        await update.effective_message.reply_text("记录编号必须为纯数字，请发送 <code>/targets</code> 核对。", parse_mode=ParseMode.HTML)
        return
    t_id = int(raw_id)

    with get_db() as conn:
        row = conn.execute("SELECT title, target_date FROM countdown_targets WHERE id = ?", (t_id,)).fetchone()
        if not row:
            await update.effective_message.reply_text(
                f"未找到编号为 <code>{t_id}</code> 的记录，请发送 <code>/targets</code> 核对。",
                parse_mode=ParseMode.HTML,
            )
            return
        conn.execute("DELETE FROM countdown_targets WHERE id = ?", (t_id,))
        conn.commit()

    await update.effective_message.reply_text(
        f"已从看板中移除 <b>[{t_id}] {html.escape(row['title'])}</b>（<code>{row['target_date']}</code>）。",
        parse_mode=ParseMode.HTML,
    )


# ==================== 动态导出 1:1 复刻 Skill 压缩包 ====================
async def cmd_export_skill(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    status_msg = await update.effective_message.reply_text("正在为主人打包最新 Skill 复刻归档...")

    with get_db() as conn:
        feeds = conn.execute("SELECT id, title, url FROM feeds ORDER BY id ASC").fetchall()
        filters_rows = conn.execute(
            """
            SELECT ff.id, ff.feed_id, f.title AS feed_title, ff.keyword
            FROM feed_filters ff
            JOIN feeds f ON ff.feed_id = f.id
            ORDER BY ff.feed_id ASC, ff.id ASC
            """
        ).fetchall()

    opml_str = build_opml_xml(feeds, doc_title="NewsFlash Subscriptions Baseline")
    filters_data = [
        {
            "feed_id": r["feed_id"],
            "feed_title": r["feed_title"],
            "keyword": r["keyword"],
        }
        for r in filters_rows
    ]
    filters_json_str = json.dumps(filters_data, ensure_ascii=False, indent=2)

    grouped_filters: dict[str, list[str]] = {}
    for r in filters_rows:
        grouped_filters.setdefault(r["feed_title"], []).append(r["keyword"])
    filter_lines = [
        f"- Target Feed: `{f_title}`\n  Blocked Keywords: `{', '.join(kws)}`"
        for f_title, kws in grouped_filters.items()
    ]
    filters_md_block = "\n".join(filter_lines) if filter_lines else "- 当前未设置任何屏蔽词"

    skill_md = f"""---
name: tg-rss-digest-bot
description: Build, deploy, and maintain an automated Telegram RSS evening digest bot with daytime silence, Master-companion tone, 33 no-repeat personas, countdown and milestone board, Telegra.ph multi-volume Instant View, ETag concurrent polling, retroactive title keyword filtering, and Master blog ID=1 top priority.
---

# Telegram RSS Digest Bot Builder

A comprehensive engineering guide for an AI Agent to build, deploy, and configure a personalized Telegram RSS Subscription & Evening Digest Bot 1:1 from scratch.

## 1. System Architecture & Prerequisites
- **OS**: FreeBSD 14+ / Linux / Docker
- **Runtime**: Python 3.11+
- **Database**: SQLite3 (WAL mode)
- **Configuration**: `.env` file loaded natively without hardcoded secrets
- **Dependencies**: `python-telegram-bot[job-queue]>=20.8`, `httpx>=0.27.0`, `feedparser>=6.0.11`, `tzdata>=2024.1`

## 2. Core Business Rules & Constraints
1. **Master's Blog Dedicated ID = 1 & Absolute Top Priority**:
   - Master's blog MUST be registered as `id = 1` in `feeds`, displayed once at the top of Telegra.ph under Master Column without duplication.
2. **Strict Daytime Silence & Concurrent Conditional Polling**:
   - Background concurrent polling every {POLL_INTERVAL_MINUTES} minutes with ETag/Last-Modified support and feed health monitoring; zero daytime popups.
3. **Master Personalization & 33 Companion Personas**:
   - MUST address user exclusively as "主人" (Master).
   - 33 distinct companion personas rotate via persistent shuffled bag (no back-to-back repeats) across daily, weekly, monthly, and annual digests.
4. **Countdown & Milestone Board**:
   - Supports full `YYYY-MM-DD` dates; passed items automatically remain under Milestones ("距今已过 X 天").
5. **Telegra.ph Multi-Volume Instant View**:
   - 100% full article inclusion with automatic volume chunking (36KB safe budget) and reverse-linked next-volume anchors; native Instant View card preserved.
6. **Strict Zero-Emoji UI & Typography**:
   - 100% pure plain text across all buttons, messages, logs, and commits.

## 3. Subscriptions Baseline
```xml
{opml_str}
```

## 4. Active Keyword Filters
{filters_md_block}
"""

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        zip_file.writestr("SKILL.md", skill_md.encode("utf-8"))
        zip_file.writestr("subscriptions.opml", opml_str.encode("utf-8"))
        zip_file.writestr("feed_filters.json", filters_json_str.encode("utf-8"))
        zip_file.writestr(
            "personas.json",
            json.dumps(load_personas(), ensure_ascii=False, indent=2).encode("utf-8"),
        )

    zip_buffer.seek(0)
    filename = f"tg_rss_bot_skill_{datetime.now(TIMEZONE).strftime('%Y%m%d_%H%M%S')}.zip"

    try:
        await status_msg.delete()
    except Exception:
        pass

    await update.effective_message.reply_document(
        document=zip_buffer,
        filename=filename,
        caption=(
            "已为主人完成 1:1 复刻归档打包，内含：\n"
            "• <code>SKILL.md</code>（核心架构与约束规范）\n"
            "• <code>subscriptions.opml</code>（当前全部订阅基准）\n"
            "• <code>feed_filters.json</code>（当前生效的屏蔽词规则）\n"
            "• <code>personas.json</code>（33 套精编伴侣人设库）"
        ),
        parse_mode=ParseMode.HTML,
    )


# ==================== 关键词过滤指令 ====================
async def cmd_block(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    if not context.args or len(context.args) < 2:
        await update.effective_message.reply_text(
            "格式错误，请使用：<code>/block &lt;源编号&gt; &lt;关键词1&gt; [关键词2...]</code>\n"
            "<i>（编号可通过 /list 查看，多个关键词以空格分隔）</i>",
            parse_mode=ParseMode.HTML,
        )
        return
    raw_feed_id = context.args[0].strip()
    if not raw_feed_id.isdigit():
        await update.effective_message.reply_text("源编号必须为纯数字，请发送 <code>/list</code> 核对。", parse_mode=ParseMode.HTML)
        return
    feed_id = int(raw_feed_id)
    keywords = [kw.strip() for kw in context.args[1:] if kw.strip()]
    if not keywords:
        await update.effective_message.reply_text("请至少输入一个有效的屏蔽关键词。")
        return

    with get_db() as conn:
        feed = conn.execute("SELECT id, title FROM feeds WHERE id = ?", (feed_id,)).fetchone()
        if not feed:
            await update.effective_message.reply_text(
                f"未找到编号为 <code>{feed_id}</code> 的订阅源，请发送 <code>/list</code> 核对。",
                parse_mode=ParseMode.HTML,
            )
            return

        existing_lower = {
            row["keyword"].strip().lower()
            for row in conn.execute(
                "SELECT keyword FROM feed_filters WHERE feed_id = ?", (feed["id"],)
            ).fetchall()
        }

        added, existed = [], []
        for kw in keywords:
            if kw.lower() in existing_lower:
                existed.append(kw)
                continue
            try:
                conn.execute(
                    "INSERT INTO feed_filters (feed_id, keyword) VALUES (?, ?)", (feed["id"], kw)
                )
                added.append(kw)
                existing_lower.add(kw.lower())
            except sqlite3.IntegrityError:
                existed.append(kw)

        purged_count = 0
        for kw in added:
            escaped_kw = escape_sql_like(kw.lower())
            res = conn.execute(
                "DELETE FROM articles WHERE feed_id = ? AND lower(title) LIKE ? ESCAPE '\\'",
                (feed["id"], f"%{escaped_kw}%"),
            )
            purged_count += res.rowcount or 0
        conn.commit()

    reply_parts = [f"针对「<b>{html.escape(feed['title'])}</b>」的屏蔽规则已更新："]
    if added:
        reply_parts.append(f"• 新增屏蔽词：<code>{html.escape(', '.join(added))}</code>")
    if existed:
        reply_parts.append(f"• 已存在跳过：<code>{html.escape(', '.join(existed))}</code>")
    if purged_count > 0:
        reply_parts.append(f"<i>（已追溯清理库中 {purged_count} 篇含屏蔽词的历史文章）</i>")
    await update.effective_message.reply_text("\n".join(reply_parts), parse_mode=ParseMode.HTML)


async def cmd_blocklist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    with get_db() as conn:
        feeds = conn.execute("SELECT id, title FROM feeds ORDER BY id ASC").fetchall()
        rows = conn.execute(
            "SELECT id, feed_id, keyword FROM feed_filters ORDER BY feed_id ASC, id ASC"
        ).fetchall()

    if not rows:
        await update.effective_message.reply_text(
            "当前未对任何订阅源设置屏蔽词。\n使用 <code>/block &lt;源编号&gt; &lt;关键词&gt;</code> 即可添加。",
            parse_mode=ParseMode.HTML,
        )
        return

    feed_map = {f["id"]: f["title"] for f in feeds}
    grouped: dict[int, list[tuple[int, str]]] = {}
    for r in rows:
        grouped.setdefault(r["feed_id"], []).append((r["id"], r["keyword"]))

    blocks = ["<b>标题关键词屏蔽列表：</b>"]
    for fid in sorted(grouped.keys()):
        f_title = feed_map.get(fid, f"未知源 (ID {fid})")
        kw_items = [f"<code>{html.escape(kw)}</code> (ID:{rid})" for rid, kw in grouped[fid]]
        blocks.append(f"<b>[{fid}] {html.escape(f_title)}</b>\n  " + "，".join(kw_items))
    blocks.append(
        "<i>删除规则：<code>/unblock &lt;规则ID&gt;</code> 或 <code>/unblock &lt;源编号&gt; &lt;关键词&gt;</code></i>"
    )
    await send_html_chunked(update.effective_message, blocks)


async def cmd_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
    if not context.args:
        await update.effective_message.reply_text(
            "格式错误，请使用：\n"
            "• <code>/unblock &lt;规则ID&gt;</code>\n"
            "• <code>/unblock &lt;源编号&gt; &lt;关键词&gt;</code>\n"
            "<i>（规则 ID 可通过 <code>/blocklist</code> 查看）</i>",
            parse_mode=ParseMode.HTML,
        )
        return

    with get_db() as conn:
        if len(context.args) == 1 and context.args[0].isdigit():
            rule_id = int(context.args[0])
            row = conn.execute(
                """
                SELECT ff.keyword, f.title
                FROM feed_filters ff
                JOIN feeds f ON ff.feed_id = f.id
                WHERE ff.id = ?
                """,
                (rule_id,),
            ).fetchone()
            if not row:
                await update.effective_message.reply_text(
                    f"未找到 ID 为 <code>{rule_id}</code> 的屏蔽规则。",
                    parse_mode=ParseMode.HTML,
                )
                return
            conn.execute("DELETE FROM feed_filters WHERE id = ?", (rule_id,))
            conn.commit()
            await update.effective_message.reply_text(
                f"已解除「<b>{html.escape(row['title'])}</b>」的屏蔽词：<code>{html.escape(row['keyword'])}</code>。",
                parse_mode=ParseMode.HTML,
            )
        elif len(context.args) >= 2 and context.args[0].isdigit():
            feed_id = int(context.args[0])
            kw = " ".join(context.args[1:]).strip()
            res = conn.execute(
                "DELETE FROM feed_filters WHERE feed_id = ? AND lower(keyword) = lower(?)",
                (feed_id, kw),
            )
            conn.commit()
            if res.rowcount > 0:
                await update.effective_message.reply_text(
                    f"已移除该源的屏蔽词 <code>{html.escape(kw)}</code>。",
                    parse_mode=ParseMode.HTML,
                )
            else:
                await update.effective_message.reply_text(
                    "未找到匹配的屏蔽词，请主人核对源编号与关键词。",
                    parse_mode=ParseMode.HTML,
                )
        else:
            await update.effective_message.reply_text("参数格式有误，请输入规则 ID 或「源编号 关键词」。")


# ==================== OPML 文件并发导入 ====================
async def handle_opml_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await auth_check(update):
        return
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
            xml_url = (
                outline.get("xmlUrl") or outline.get("xmlurl") or outline.get("url") or ""
            ).strip()
            if xml_url.startswith(("http://", "https://")) and xml_url not in seen_urls:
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

        await status_msg.edit_text("\n".join(report), parse_mode=ParseMode.HTML)
    except Exception as exc:
        logger.exception("处理 OPML 文件异常")
        await status_msg.edit_text(
            f"处理 OPML 文件时发生异常：<code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )


# ==================== 控制中心回调分发 ====================
MENU_CALLBACK_DISPATCH = {
    "menu_digest": lambda u, c: cmd_digest(u, c),
    "menu_poll": lambda u, c: cmd_poll(u, c),
    "menu_weekly": lambda u, c: cmd_weekly(u, c),
    "menu_monthly": lambda u, c: cmd_monthly(u, c),
    "menu_annual": lambda u, c: cmd_annual(u, c),
    "menu_status": lambda u, c: cmd_status(u, c),
    "menu_list": lambda u, c: cmd_list(u, c),
    "menu_targets": lambda u, c: cmd_targets(u, c),
    "menu_blocklist": lambda u, c: cmd_blocklist(u, c),
    "menu_export": lambda u, c: cmd_export(u, c),
    "menu_export_skill": lambda u, c: cmd_export_skill(u, c),
    "menu_help": lambda u, c: cmd_help(u, c),
}


async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    if not await auth_check(update):
        await query.answer("未授权访问。", show_alert=True)
        return
    await query.answer()

    handler = MENU_CALLBACK_DISPATCH.get(query.data or "")
    if handler:
        await handler(update, context)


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
    for _, data in sorted(grouped.items(), key=lambda kv: kv[0]):
        source_groups.append(data)
    return source_groups


def render_web_digest_html(
    page_title: str,
    valid_articles: list[dict],
) -> str:
    """生成严格遵循 Material 3 Expressive (M3E) 规范的单页 WebApp 阅读器（严格零 Emoji）"""
    source_groups = _group_articles_for_digest(valid_articles)
    total_articles = len(valid_articles)
    total_sources = len(source_groups)

    check_svg = (
        '<svg class="pill-ico" viewBox="0 0 18 18" aria-hidden="true">'
        '<path d="M6.9 13.4 2.8 9.3l1.1-1.1 3 3 7.2-7.2 1.1 1.1z" fill="currentColor"/>'
        "</svg>"
    )
    search_svg = (
        '<svg class="search-ico" viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z" fill="currentColor"/>'
        "</svg>"
    )
    clear_svg = (
        '<svg viewBox="0 0 20 20" aria-hidden="true">'
        '<path d="M15.3 5.7 14.3 4.7 10 9 5.7 4.7 4.7 5.7 9 10l-4.3 4.3 1 1L10 11l4.3 4.3 1-1L11 10z" fill="currentColor"/>'
        "</svg>"
    )
    up_svg = (
        '<svg class="fab-ico" viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M12 5.4 5.6 11.8l1.4 1.4 4-4V19h2V9.2l4 4 1.4-1.4z" fill="currentColor"/>'
        "</svg>"
    )
    read_check_svg = (
        '<svg class="read-ico" viewBox="0 0 16 16" aria-hidden="true">'
        '<path d="M6.2 11.8 2.6 8.2l1-1 2.6 2.6 6.2-6.2 1 1z" fill="currentColor"/>'
        "</svg>"
    )
    # 无缝周期正弦波路径（波长 λ=28px，重复 42 周期=1176px，确保宽屏满载平移零接缝）
    wave_d = "M 0 6 " + "q 7 -4.6 14 0 t 14 0 " * 42
    hero_wave_svg = (
        '<svg class="wave-svg" viewBox="0 0 1176 12" preserveAspectRatio="none" aria-hidden="true">'
        f'<path class="wave-path" d="{wave_d}"/>'
        "</svg>"
    )
    scroll_wave_svg = (
        '<svg class="scroll-wave-svg" viewBox="0 0 1176 8" preserveAspectRatio="none" aria-hidden="true">'
        f'<path class="scroll-wave-path" d="M 0 4 {"q 7 -2.8 14 0 t 14 0 " * 42}"/>'
        "</svg>"
    )

    filter_pills = [
        f'<button type="button" class="pill active" data-src="all" aria-pressed="true">'
        f'{check_svg}<span class="pill-lbl">全部</span><span class="cnt">{total_articles}</span></button>'
    ]
    section_blocks: list[str] = []

    for idx, group in enumerate(source_groups):
        src_key = f"s{idx}"
        name = group["name"]
        is_master = name == "主人专栏"
        items = group["items"]

        filter_pills.append(
            f'<button type="button" class="pill{" pill-master" if is_master else ""}" data-src="{src_key}" aria-pressed="false">'
            f'{check_svg}<span class="pill-lbl">{html.escape(name)}</span><span class="cnt">{len(items)}</span></button>'
        )

        li_html_parts: list[str] = []
        last_i = len(items) - 1
        for i_art, art in enumerate(items):
            ts = format_article_timestamp(art.get("published_at", ""))
            title = (art["art_title"] or "无标题").strip()
            safe_title = html.escape(title)
            safe_link = html.escape(art["link"], quote=True)
            search_haystack = html.escape(f"{name} {title}".lower(), quote=True)
            seg_cls = "art-item"
            if i_art == 0:
                seg_cls += " seg-first"
            if i_art == last_i:
                seg_cls += " seg-last"
            li_html_parts.append(
                f'<li class="{seg_cls}" data-q="{search_haystack}">'
                f'<a class="art-row" href="{safe_link}" target="_blank" rel="noopener noreferrer">'
                f'<span class="ts">{html.escape(ts)}</span>'
                f'<span class="art-title">{safe_title}</span>'
                f'<span class="read-tag" aria-hidden="true">{read_check_svg}已读</span>'
                f"</a></li>"
            )

        sec_cls = "feed-sec feed-master" if is_master else "feed-sec"
        section_blocks.append(
            f'<section class="{sec_cls}" data-src="{src_key}">'
            f'<div class="sec-head"><h2>{html.escape(name)}</h2><span class="sec-cnt">{len(items)} 篇</span></div>'
            f'<ul class="art-list">{"".join(li_html_parts)}</ul>'
            f"</section>"
        )

    if not section_blocks:
        body_main = '<div class="empty-box" role="status">过去 24 小时各订阅源均很安静，暂无新的公开动态。</div>'
        controls_html = ""
        hero_stats = '<span class="stat-chip">暂无新增动态</span>'
        hero_progress_html = ""
    else:
        controls_html = (
            '<div class="controls">'
            '<div class="search-bar">'
            f"{search_svg}"
            '<input id="q" type="search" aria-label="筛选标题或来源" placeholder="筛选标题或来源..." autocomplete="off">'
            '<span id="match-stat" class="match-stat" aria-live="polite"></span>'
            f'<button id="q-clear" type="button" class="clear-btn" aria-label="清除搜索" hidden>{clear_svg}</button>'
            "</div>"
            f'<nav class="pills" id="pills" aria-label="按订阅源筛选">{"".join(filter_pills)}</nav>'
            '<div class="scroll-progress" aria-hidden="true">'
            f'<div class="scroll-wave-fill" id="scroll-fill">{scroll_wave_svg}</div>'
            '<div class="scroll-track"></div>'
            "</div>"
            "</div>"
        )
        body_main = (
            f'<main id="list">{"".join(section_blocks)}'
            '<div id="no-match" class="empty-box" role="status" hidden>没有匹配当前筛选条件的文章。</div>'
            "</main>"
        )
        hero_stats = (
            f'<span class="stat-chip stat-primary">{total_articles} 篇文章</span>'
            f'<span class="stat-chip">{total_sources} 个来源</span>'
            '<button type="button" class="stat-toggle" id="unread-toggle" aria-pressed="false">仅看未读</button>'
        )
        hero_progress_html = (
            '<div class="read-progress" aria-label="今日阅读进度">'
            '<div class="read-meta">'
            '<span class="read-label">阅读进度</span>'
            f'<span class="read-ratio" id="read-stat">已读 0 / {total_articles} · 0%</span>'
            "</div>"
            '<div class="wavy-bar" id="read-wavy">'
            f'<div class="wave-fill" id="read-fill" style="width:0%">{hero_wave_svg}</div>'
            '<div class="wave-track"><span class="wave-stop"></span></div>'
            "</div>"
            "</div>"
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
<style>
:root {{
  /* Material 3 Expressive Tonal Tokens (Light baseline + Telegram Dynamic Color) */
  --seed-bg: var(--tg-theme-bg-color, #f6f8fc);
  --seed-accent: var(--tg-theme-button-color, #1b5ec7);
  --md-surface: var(--seed-bg);
  --md-surface-low: color-mix(in srgb, var(--seed-bg) 94%, var(--seed-accent) 6%);
  --md-surface-container: color-mix(in srgb, var(--seed-bg) 90%, var(--seed-accent) 10%);
  --md-surface-high: color-mix(in srgb, var(--seed-bg) 84%, var(--seed-accent) 16%);
  --md-surface-highest: color-mix(in srgb, var(--seed-bg) 78%, var(--seed-accent) 22%);
  --md-on-surface: var(--tg-theme-text-color, #191c20);
  --md-on-surface-variant: var(--tg-theme-hint-color, #44474e);
  --md-primary: var(--seed-accent);
  --md-on-primary: var(--tg-theme-button-text-color, #ffffff);
  --md-primary-container: color-mix(in srgb, var(--seed-accent) 18%, var(--seed-bg));
  --md-on-primary-container: color-mix(in srgb, var(--seed-accent) 78%, var(--md-on-surface));
  --md-secondary-container: color-mix(in srgb, var(--seed-accent) 12%, var(--seed-bg));
  --md-on-secondary-container: var(--md-on-surface);
  --md-tertiary-container: color-mix(in srgb, #8e4a8c 16%, var(--seed-bg));
  --md-on-tertiary-container: color-mix(in srgb, #743473 68%, var(--md-on-surface));
  --md-outline-variant: color-mix(in srgb, var(--md-on-surface) 14%, transparent);
  --md-link: var(--tg-theme-link-color, var(--md-primary));
  /* Official M3E Motion Roles: gentle spatial spring + smooth shape morph + zero-overshoot effects */
  --md-spring-spatial: cubic-bezier(0.34, 1.24, 0.64, 1);
  --md-spring-shape: cubic-bezier(0.22, 1.08, 0.36, 1);
  --md-ease-effects: cubic-bezier(0.2, 0, 0, 1);
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --seed-bg: var(--tg-theme-bg-color, #111318);
    --seed-accent: var(--tg-theme-button-color, #a4c9fe);
    --md-surface: var(--seed-bg);
    --md-surface-low: color-mix(in srgb, var(--seed-bg) 92%, #ffffff 8%);
    --md-surface-container: color-mix(in srgb, var(--seed-bg) 88%, #ffffff 12%);
    --md-surface-high: color-mix(in srgb, var(--seed-bg) 82%, #ffffff 18%);
    --md-surface-highest: color-mix(in srgb, var(--seed-bg) 75%, #ffffff 25%);
    --md-on-surface: var(--tg-theme-text-color, #e3e7ee);
    --md-on-surface-variant: var(--tg-theme-hint-color, #9ba5b4);
    --md-primary: var(--seed-accent);
    --md-on-primary: var(--tg-theme-button-text-color, #082342);
    --md-primary-container: color-mix(in srgb, var(--seed-accent) 26%, var(--seed-bg));
    --md-on-primary-container: color-mix(in srgb, var(--seed-accent) 35%, #ffffff 65%);
    --md-secondary-container: color-mix(in srgb, var(--seed-accent) 16%, var(--md-surface-container));
    --md-on-secondary-container: var(--md-on-surface);
    --md-tertiary-container: color-mix(in srgb, #d8b9f2 20%, var(--seed-bg));
    --md-on-tertiary-container: #ebd7ff;
    --md-outline-variant: color-mix(in srgb, #ffffff 13%, transparent);
    --md-link: var(--tg-theme-link-color, #9ecaff);
  }}
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0;
  padding: 0;
  background: var(--md-surface);
  color: var(--md-on-surface);
  font-family: "Roboto Flex", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  font-size: 15px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}}
.wrap {{
  max-width: 920px;
  width: 100%;
  margin: 0 auto;
  padding: clamp(14px, 2.5vw, 24px) clamp(12px, 3vw, 28px) 84px;
}}

/* M3E Expressive Hero Header Card */
.hero {{
  background: var(--md-surface-low);
  border-radius: 28px;
  padding: clamp(18px, 3vw, 24px) clamp(18px, 3vw, 26px);
  display: flex;
  flex-direction: column;
  gap: 10px;
}}
.eyebrow {{
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--md-primary);
}}
.hero h1 {{
  margin: 0;
  font-size: clamp(22px, 3.2vw, 30px);
  font-weight: 800;
  letter-spacing: -0.025em;
  line-height: 1.18;
  color: var(--md-on-surface);
}}
.hero-stats {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
}}
.stat-chip {{
  display: inline-flex;
  align-items: center;
  padding: 4px 12px;
  border-radius: 16px;
  background: var(--md-surface-high);
  color: var(--md-on-surface-variant);
  font-size: 12.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}}
.stat-primary {{
  background: var(--md-primary-container);
  color: var(--md-on-primary-container);
}}
.stat-toggle {{
  display: inline-flex;
  align-items: center;
  padding: 4px 12px;
  border-radius: 16px;
  border: 1px solid var(--md-outline-variant);
  background: transparent;
  color: var(--md-on-surface-variant);
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition:
    border-radius 260ms var(--md-spring-shape),
    transform 220ms var(--md-spring-spatial),
    background 180ms var(--md-ease-effects),
    color 180ms var(--md-ease-effects),
    border-color 180ms var(--md-ease-effects);
}}
.stat-toggle:hover {{
  background: var(--md-surface-high);
}}
.stat-toggle:active {{
  transform: scale(0.95);
}}
.stat-toggle.active {{
  border-radius: 9px;
  border-color: transparent;
  background: var(--md-primary);
  color: var(--md-on-primary);
}}

/* M3E Linear Wavy Progress Indicator (Reading Completion) */
@keyframes md-wave-flow {{
  from {{ transform: translateX(0); }}
  to {{ transform: translateX(-28px); }}
}}
.read-progress {{
  margin-top: 4px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}}
.read-meta {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
}}
.read-label {{
  font-weight: 600;
  color: var(--md-on-surface-variant);
}}
.read-ratio {{
  font-weight: 700;
  color: var(--md-primary);
  font-variant-numeric: tabular-nums;
}}
.wavy-bar {{
  display: flex;
  align-items: center;
  height: 12px;
  gap: 0;
}}
.wavy-bar.has-progress {{
  gap: 6px;
}}
.wave-fill {{
  height: 12px;
  min-width: 0;
  overflow: hidden;
  flex: 0 0 auto;
  transition: width 460ms var(--md-spring-spatial);
}}
.wave-svg {{
  display: block;
  width: 1176px;
  height: 12px;
  animation: md-wave-flow 1.35s linear infinite;
  will-change: transform;
}}
.wave-path {{
  fill: none;
  stroke: var(--md-primary);
  stroke-width: 3.2;
  stroke-linecap: round;
}}
.wavy-bar.complete {{
  gap: 0;
}}
.wavy-bar.complete .wave-svg {{
  animation-play-state: paused;
}}
.wave-track {{
  position: relative;
  flex: 1 1 auto;
  min-width: 0;
  height: 4px;
  border-radius: 4px;
  background: var(--md-surface-highest);
  overflow: hidden;
}}
.wavy-bar.complete .wave-track {{
  display: none;
}}
.wave-stop {{
  position: absolute;
  right: 0;
  top: 0;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--md-primary);
}}

/* M3E Sticky Controls: Docked Pill Search Bar + Smooth Shape-Morphing Chips + Wavy Scroll Edge */
.controls {{
  position: sticky;
  top: 0;
  z-index: 20;
  background: color-mix(in srgb, var(--md-surface) 92%, transparent);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  padding: 14px 0 0;
}}
@media (max-height: 520px) {{
  .controls {{
    position: static;
  }}
}}
.search-bar {{
  position: relative;
  display: flex;
  align-items: center;
  background: var(--md-surface-high);
  border-radius: 24px;
  min-height: 46px;
  padding: 0 12px 0 16px;
  gap: 10px;
  transition: background 180ms var(--md-ease-effects), box-shadow 200ms var(--md-ease-effects);
}}
.search-bar:hover {{
  background: var(--md-surface-highest);
}}
.search-bar:focus-within {{
  background: var(--md-surface-highest);
  box-shadow: inset 0 0 0 2px var(--md-primary);
}}
.search-ico {{
  width: 19px;
  height: 19px;
  flex: 0 0 auto;
  color: var(--md-on-surface-variant);
}}
#q {{
  flex: 1 1 auto;
  min-width: 0;
  border: none;
  background: transparent;
  color: var(--md-on-surface);
  font-size: 14.5px;
  font-family: inherit;
  outline: none;
  padding: 10px 0;
}}
#q::placeholder {{
  color: var(--md-on-surface-variant);
}}
#q::-webkit-search-cancel-button {{
  -webkit-appearance: none;
}}
.match-stat {{
  flex: 0 0 auto;
  font-size: 12px;
  font-weight: 600;
  color: var(--md-on-primary-container);
  background: var(--md-primary-container);
  padding: 2px 10px;
  border-radius: 12px;
  font-variant-numeric: tabular-nums;
}}
.match-stat:empty {{
  display: none;
}}
.clear-btn {{
  flex: 0 0 auto;
  width: 28px;
  height: 28px;
  border-radius: 14px;
  border: none;
  background: transparent;
  color: var(--md-on-surface-variant);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
  transition: background 150ms var(--md-ease-effects), transform 220ms var(--md-spring-spatial);
}}
.clear-btn[hidden] {{
  display: none;
}}
.clear-btn svg {{
  width: 16px;
  height: 16px;
}}
.clear-btn:hover {{
  background: var(--md-outline-variant);
}}
.clear-btn:active {{
  transform: scale(0.88);
}}

/* M3E Shape-Morphing Filter Chips (Real 18px <-> 10px interpolation, zero 9999px snap!) */
.pills {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px 0 10px;
}}
.pill {{
  display: inline-flex;
  align-items: center;
  gap: 0;
  flex: 0 1 auto;
  max-width: 100%;
  border: 1px solid var(--md-outline-variant);
  background: var(--md-surface-low);
  color: var(--md-on-surface);
  padding: 6px 14px;
  border-radius: 18px;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.3;
  cursor: pointer;
  user-select: none;
  transition:
    border-radius 280ms var(--md-spring-shape),
    transform 220ms var(--md-spring-spatial),
    background 180ms var(--md-ease-effects),
    color 180ms var(--md-ease-effects),
    border-color 180ms var(--md-ease-effects);
}}
.pill:hover {{
  background: var(--md-surface-high);
}}
.pill:active {{
  transform: scale(0.96);
}}
.pill:focus-visible {{
  outline: 2px solid var(--md-primary);
  outline-offset: 2px;
}}
.pill-ico {{
  width: 0;
  height: 15px;
  opacity: 0;
  transform: scale(0.4);
  margin-right: 0;
  overflow: hidden;
  transition:
    width 240ms var(--md-spring-shape),
    margin-right 240ms var(--md-spring-shape),
    transform 260ms var(--md-spring-spatial),
    opacity 160ms var(--md-ease-effects);
}}
.pill.active {{
  background: var(--md-primary);
  color: var(--md-on-primary);
  border-color: transparent;
  border-radius: 10px;
  font-weight: 700;
}}
.pill.active .pill-ico {{
  width: 15px;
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
  font-size: 12px;
  opacity: 0.78;
  margin-left: 5px;
  font-variant-numeric: tabular-nums;
}}

/* Sleek Wavy Scroll Progress Bar along sticky controls bottom edge */
.scroll-progress {{
  display: flex;
  align-items: center;
  height: 8px;
  gap: 0;
}}
.scroll-progress.scrolling {{
  gap: 4px;
}}
.scroll-wave-fill {{
  height: 8px;
  width: 0%;
  overflow: hidden;
  flex: 0 0 auto;
}}
.scroll-wave-svg {{
  display: block;
  width: 1176px;
  height: 8px;
  animation: md-wave-flow 1.6s linear infinite;
  will-change: transform;
}}
.scroll-wave-path {{
  fill: none;
  stroke: var(--md-primary);
  stroke-width: 2.2;
  stroke-linecap: round;
  opacity: 0.85;
}}
.scroll-track {{
  flex: 1 1 auto;
  height: 2px;
  border-radius: 2px;
  background: var(--md-outline-variant);
}}

/* M3E Section Headers + Segmented Rounded List Cards */
.feed-sec {{
  margin-top: 22px;
}}
.sec-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 6px 10px;
}}
.sec-head h2 {{
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--md-on-surface);
}}
.feed-master .sec-head h2 {{
  color: var(--md-on-tertiary-container);
}}
.sec-cnt {{
  flex: 0 0 auto;
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  padding: 3px 11px;
  border-radius: 14px;
  background: var(--md-secondary-container);
  color: var(--md-on-secondary-container);
}}
.feed-master .sec-cnt {{
  background: var(--md-tertiary-container);
  color: var(--md-on-tertiary-container);
}}

/* Signature M3E Segmented List Container (Stable geometry on hover, clean tactile press) */
.art-list {{
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}}
.art-item {{
  background: var(--md-surface-container);
  border-radius: 6px;
  transition:
    background 160ms var(--md-ease-effects),
    transform 220ms var(--md-spring-spatial);
}}
.feed-master .art-item {{
  background: color-mix(in srgb, var(--md-tertiary-container) 42%, var(--md-surface-container));
}}
.art-item.seg-first {{
  border-top-left-radius: 20px;
  border-top-right-radius: 20px;
}}
.art-item.seg-last {{
  border-bottom-left-radius: 20px;
  border-bottom-right-radius: 20px;
}}
.art-item:hover {{
  background: var(--md-surface-high);
}}
.art-item:active {{
  transform: scale(0.992);
}}
.art-row {{
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  text-decoration: none;
  color: var(--md-on-surface);
  border-radius: inherit;
}}
.art-row:focus-visible {{
  outline: 2px solid var(--md-primary);
  outline-offset: -2px;
}}
.art-row:visited .art-title {{
  color: var(--md-on-surface-variant);
}}
.ts {{
  flex: 0 0 auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--md-on-secondary-container);
  background: var(--md-surface-highest);
  padding: 3px 8px;
  border-radius: 8px;
  transition: opacity 180ms var(--md-ease-effects);
}}
.art-title {{
  flex: 1 1 auto;
  font-size: 15px;
  font-weight: 500;
  line-height: 1.48;
  color: var(--md-on-surface);
  word-break: break-word;
  transition: color 160ms var(--md-ease-effects), opacity 180ms var(--md-ease-effects);
}}
.art-item:hover .art-title {{
  color: var(--md-link);
}}
.read-tag {{
  flex: 0 0 auto;
  display: none;
  align-items: center;
  gap: 3px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--md-on-primary-container);
  background: var(--md-primary-container);
  padding: 2px 9px;
  border-radius: 12px;
}}
.read-ico {{
  width: 13px;
  height: 13px;
}}
.art-item.read {{
  background: var(--md-surface-low);
}}
.art-item.read:hover {{
  background: var(--md-surface-container);
}}
.art-item.read .art-title {{
  color: var(--md-on-surface-variant);
  opacity: 0.68;
}}
.art-item.read .ts {{
  opacity: 0.56;
}}
.art-item.read .read-tag {{
  display: inline-flex;
}}

.empty-box {{
  margin-top: 24px;
  padding: 28px 20px;
  text-align: center;
  color: var(--md-on-surface-variant);
  background: var(--md-surface-container);
  border-radius: 24px;
  font-size: 14.5px;
  font-weight: 500;
}}

/* M3E Expressive Extended FAB (Real 16px <-> 24px radius interpolation) */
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
  border: none;
  background: var(--md-primary-container);
  color: var(--md-on-primary-container);
  font-family: inherit;
  font-size: 13.5px;
  font-weight: 700;
  cursor: pointer;
  opacity: 0;
  transform: translateY(14px) scale(0.9);
  pointer-events: none;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.24);
  transition:
    opacity 180ms var(--md-ease-effects),
    transform 300ms var(--md-spring-spatial),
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
  background: var(--md-primary);
  color: var(--md-on-primary);
}}
#to-top:active {{
  transform: scale(0.94);
}}
.fab-ico {{
  width: 18px;
  height: 18px;
}}

@media (max-width: 560px) {{
  .hero {{
    border-radius: 22px;
  }}
  .art-row {{
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 8px;
    padding: 11px 14px;
  }}
  .art-title {{
    flex-basis: 100%;
    order: 2;
  }}
  .ts {{
    order: 1;
  }}
  .read-tag {{
    order: 1;
    margin-left: auto;
  }}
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
<div class="wrap">
  <header class="hero">
    <div class="eyebrow">NewsFlash</div>
    <h1>{html.escape(display_title)}</h1>
    <div class="hero-stats">{hero_stats}</div>
    {hero_progress_html}
  </header>
  {controls_html}
  {body_main}
</div>
<button id="to-top" type="button" aria-label="返回顶部">{up_svg}<span>顶部</span></button>
<script>
(function() {{
  var tg = window.Telegram && window.Telegram.WebApp;
  var inTg = Boolean(tg && tg.platform && tg.platform !== "unknown");
  if (tg) {{
    try {{ tg.ready(); tg.expand(); }} catch (e) {{}}
  }}

  var READ_KEY = "nf_read_v1";
  var readSet = new Set();
  try {{
    var saved = JSON.parse(localStorage.getItem(READ_KEY) || "[]");
    if (Array.isArray(saved)) saved.forEach(function(u) {{ readSet.add(u); }});
  }} catch (e) {{}}

  var readStatEl = document.getElementById("read-stat");
  var readFillEl = document.getElementById("read-fill");
  var readWavyEl = document.getElementById("read-wavy");
  var allItems = Array.from(document.querySelectorAll(".art-item"));
  var totalCount = allItems.length;
  var unreadOnly = false;

  function updateReadProgress() {{
    var count = 0;
    allItems.forEach(function(li) {{
      if (li.classList.contains("read")) count++;
    }});
    var rawPct = totalCount > 0 ? (count / totalCount) * 100 : 0;
    var pctLabel = count === 0 ? "0%" : (rawPct < 1 ? "<1%" : Math.round(rawPct) + "%");
    var visualPct = count === 0 ? 0 : (count >= totalCount ? 100 : Math.max(4, rawPct));
    if (readStatEl) readStatEl.textContent = "已读 " + count + " / " + totalCount + " · " + pctLabel;
    if (readFillEl) readFillEl.style.width = visualPct.toFixed(1) + "%";
    if (readWavyEl) {{
      readWavyEl.classList.toggle("has-progress", count > 0 && count < totalCount);
      readWavyEl.classList.toggle("complete", totalCount > 0 && count >= totalCount);
    }}
  }}

  function markRead(url, itemEl) {{
    if (itemEl) itemEl.classList.add("read");
    readSet.add(url);
    updateReadProgress();
    if (unreadOnly) applyFilter();
    try {{
      var arr = Array.from(readSet);
      if (arr.length > 2000) arr = arr.slice(arr.length - 2000);
      localStorage.setItem(READ_KEY, JSON.stringify(arr));
    }} catch (e) {{}}
  }}

  allItems.forEach(function(li) {{
    var a = li.querySelector(".art-row");
    if (!a) return;
    if (readSet.has(a.href)) li.classList.add("read");
    a.addEventListener("click", function(ev) {{
      markRead(a.href, li);
      if (inTg && typeof tg.openLink === "function") {{
        ev.preventDefault();
        try {{ tg.openLink(a.href); }} catch (e) {{ window.open(a.href, "_blank", "noopener"); }}
      }}
    }});
    a.addEventListener("auxclick", function(ev) {{
      if (ev.button === 1) markRead(a.href, li);
    }});
  }});

  var activeSrc = "all";
  var qInput = document.getElementById("q");
  var clearBtn = document.getElementById("q-clear");
  var statEl = document.getElementById("match-stat");
  var noMatchEl = document.getElementById("no-match");
  var unreadToggle = document.getElementById("unread-toggle");
  var sections = Array.from(document.querySelectorAll(".feed-sec"));

  function applyFilter() {{
    var kw = (qInput ? qInput.value : "").trim().toLowerCase();
    if (clearBtn) clearBtn.hidden = !kw;
    var visibleTotal = 0;

    sections.forEach(function(sec) {{
      var srcMatch = (activeSrc === "all" || sec.dataset.src === activeSrc);
      var visibleItems = [];
      sec.querySelectorAll(".art-item").forEach(function(li) {{
        var unreadOk = !unreadOnly || !li.classList.contains("read");
        var ok = srcMatch && unreadOk && (!kw || (li.dataset.q || "").indexOf(kw) !== -1);
        li.style.display = ok ? "" : "none";
        li.classList.remove("seg-first", "seg-last");
        if (ok) visibleItems.push(li);
      }});
      if (visibleItems.length > 0) {{
        visibleItems[0].classList.add("seg-first");
        visibleItems[visibleItems.length - 1].classList.add("seg-last");
      }}
      sec.style.display = visibleItems.length > 0 ? "" : "none";
      var cntEl = sec.querySelector(".sec-cnt");
      if (cntEl) cntEl.textContent = visibleItems.length + " 篇";
      visibleTotal += visibleItems.length;
    }});

    if (statEl) statEl.textContent = (kw || activeSrc !== "all" || unreadOnly) ? ("显示 " + visibleTotal + " 篇") : "";
    if (noMatchEl) noMatchEl.hidden = visibleTotal > 0;
    updateScrollProgress();
  }}

  updateReadProgress();

  if (unreadToggle) {{
    unreadToggle.addEventListener("click", function() {{
      unreadOnly = !unreadOnly;
      unreadToggle.classList.toggle("active", unreadOnly);
      unreadToggle.setAttribute("aria-pressed", unreadOnly ? "true" : "false");
      applyFilter();
    }});
  }}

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
      }} else if (ev.key === "Escape" && (qInput.value || activeSrc !== "all" || unreadOnly)) {{
        qInput.value = "";
        activeSrc = "all";
        unreadOnly = false;
        if (unreadToggle) {{
          unreadToggle.classList.remove("active");
          unreadToggle.setAttribute("aria-pressed", "false");
        }}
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

  var toTop = document.getElementById("to-top");
  var scrollFill = document.getElementById("scroll-fill");
  var scrollBar = scrollFill ? scrollFill.parentElement : null;
  var scrollRaf = 0;

  function updateScrollProgress() {{
    var docH = document.documentElement.scrollHeight - window.innerHeight;
    var pct = docH > 8 ? Math.min(100, Math.max(0, (window.scrollY / docH) * 100)) : 0;
    if (scrollFill) scrollFill.style.width = pct.toFixed(1) + "%";
    if (scrollBar) scrollBar.classList.toggle("scrolling", pct > 0.5 && pct < 99.5);
    if (toTop) toTop.classList.toggle("show", window.scrollY > 320);
  }}

  window.addEventListener("scroll", function() {{
    if (scrollRaf) return;
    scrollRaf = window.requestAnimationFrame(function() {{
      scrollRaf = 0;
      updateScrollProgress();
    }});
  }}, {{ passive: true }});

  if (toTop) {{
    toTop.addEventListener("click", function() {{
      window.scrollTo({{ top: 0, behavior: "smooth" }});
    }});
  }}
  updateScrollProgress();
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
    for _, data in sorted(grouped.items(), key=lambda kv: kv[0]):
        source_groups.append(data)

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


def _format_dashboard_blog_line(
    blog_stats: dict, report_type: str, master_today_count: int = 0
) -> str:
    blog_days = blog_stats.get("days", -1)
    latest_title = html.escape(blog_stats.get("latest_title") or "")

    if report_type == "weekly":
        cnt = blog_stats.get("week_count", 0)
        if cnt > 0:
            tail = f" · 最新《{latest_title}》" if latest_title else ""
            return f"本周发文 <code>{cnt}</code> 篇{tail}"
        return "本周暂未发布新文章"

    if report_type == "monthly":
        cnt = blog_stats.get("month_count", 0)
        if cnt > 0:
            tail = f" · 最新《{latest_title}》" if latest_title else ""
            return f"本月发文 <code>{cnt}</code> 篇{tail}"
        return "本月暂未发布新文章"

    if report_type == "annual":
        cnt = blog_stats.get("year_count", 0)
        if cnt > 0:
            return f"全年累计发文 <code>{cnt}</code> 篇"
        return "本年暂未发布新文章"

    if blog_days == 0:
        if latest_title:
            extra = f"等 <code>{master_today_count}</code> 篇" if master_today_count > 1 else ""
            return f"今日更新《{latest_title}》{extra}"
        return "今日已有新文章发布"
    if blog_days > 0:
        return f"距上次更新已过 <code>{blog_days}</code> 天"
    return "近日暂未检测到新文章"


def build_digest_card_html(
    report_type: str,
    header_date_label: str,
    period_name: str,
    blog_stats: dict,
    master_today_count: int,
    holiday_info: tuple[str, int, str],
    upcoming_targets: list[dict],
    article_count: int,
    feed_count: int,
    page_urls: list[str],
    opening_text: str,
    closing_text: str,
    is_preview: bool = False,
) -> str:
    """
    方案 A · 杂志双层卡片排版：
    1. 顶部标题栏 + <blockquote> 速览仪表盘（博客动态 / 日程倒数 / 下个节假 / 今日特刊）
       个人日程与法定节假清晰分离，天数前置便于一眼扫清轻重缓急
    2. 底部伴侣私语（纯净开场 + 晚安收尾）
    """
    preview_badge = "  <i>[预览]</i>" if is_preview else ""
    header_line = f"<b>NewsFlash · {html.escape(header_date_label)} {html.escape(period_name)}</b>{preview_badge}"

    sections: list[str] = []

    if MASTER_BLOG_RSS or blog_stats.get("days", -1) >= 0:
        blog_line = _format_dashboard_blog_line(blog_stats, report_type, master_today_count)
        sections.append(f"<b>博客动态</b>\n{blog_line}")

    if upcoming_targets:
        sched_lines = ["<b>日程倒数</b>"]
        for t in upcoming_targets:
            day_tag = "<b>就在今天</b>" if t["days"] == 0 else f"<code>{t['days']}</code> 天后"
            sched_lines.append(
                f"• {day_tag} · {html.escape(t['title'])}（<code>{t['target_date']}</code>）"
            )
        sections.append("\n".join(sched_lines))

    h_name, h_days, h_date = holiday_info
    h_tag = "<b>就在今天</b>" if h_days == 0 else f"<code>{h_days}</code> 天后"
    sections.append(f"<b>下个节假</b>\n{html.escape(h_name)} · {h_tag}（<code>{h_date}</code>）")

    if article_count > 0:
        digest_summary = f"过去 24h 共收录 <code>{article_count}</code> 篇（<code>{feed_count}</code> 源）"
        if len(page_urls) == 1:
            link_label = "浏览器打开" if is_web_digest_enabled() and page_urls[0].startswith(DIGEST_WEB_BASE_URL) else "阅读全文"
            digest_summary += f' · <a href="{page_urls[0]}">{link_label}</a>'
        elif len(page_urls) > 1:
            part_links = " · ".join(
                f'<a href="{u}">第 {i + 1} 卷</a>' for i, u in enumerate(page_urls)
            )
            digest_summary += f" · {part_links}"
        else:
            digest_summary += "\n<i>长报页面生成暂时受阻，稍后可发送 /digest 重试</i>"
    else:
        digest_summary = "过去 24h 各订阅源均无新动态"
    sections.append(f"<b>今日特刊</b>\n{digest_summary}")

    dashboard_block = "<blockquote>" + "\n\n".join(sections) + "</blockquote>"
    return "\n\n".join([header_line, dashboard_block, opening_text, closing_text])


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
        header_date_label = now.strftime("%Y-%m-%d")
        period_name = "晚报"

    persona = pick_next_persona()
    http_client = get_http_client(context)
    blog_stats = await get_master_blog_stats(client=http_client)
    holiday_info = get_next_holiday(now.date())
    upcoming_targets = get_upcoming_targets(now.date())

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
            placeholders = ",".join("?" for _ in art_ids)
            conn.execute(f"UPDATE articles SET is_in_digest = 1 WHERE id IN ({placeholders})", art_ids)
            conn.commit()

    master_today_count = sum(
        1 for art in valid_articles if is_master_feed(art["feed_id"], art["feed_url"])
    )
    active_feed_count = len({art["feed_id"] for art in valid_articles})

    page_title = f"NewsFlash {period_name} · {title_date}"
    page_urls: list[str] = []
    web_app_url: str | None = None

    if is_web_digest_enabled():
        hosted_url = publish_web_digest_page(page_title, valid_articles, now=now)
        if hosted_url:
            page_urls = [hosted_url]
            web_app_url = hosted_url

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
        blog_stats=blog_stats,
        master_today_count=master_today_count,
        holiday_info=holiday_info,
        upcoming_targets=upcoming_targets,
        article_count=len(valid_articles),
        feed_count=active_feed_count,
        page_urls=page_urls,
        opening_text=opening_text,
        closing_text=closing_text,
        is_preview=is_preview,
    )

    reply_markup = None
    if web_app_url and valid_articles:
        reply_markup = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"阅读{period_name}（共 {len(valid_articles)} 篇）",
                        web_app=WebAppInfo(url=web_app_url),
                    )
                ]
            ]
        )

    await context.bot.send_message(
        chat_id=ADMIN_USER_ID,
        text=final_card,
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=reply_markup,
    )


# ==================== 定时任务与预览指令 ====================
async def job_poll_feeds(context: ContextTypes.DEFAULT_TYPE) -> None:
    await poll_all_feeds(client=get_http_client(context), force_refresh=False)


async def job_evening_digest(context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_digest_dispatch(context, report_type="auto", is_preview=False)
    prune_old_articles(ARTICLE_RETENTION_DAYS)
    prune_old_web_digests(ARTICLE_RETENTION_DAYS)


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
    await _run_digest_preview(update, context, "daily", "今日晚报")


async def cmd_weekly(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _run_digest_preview(update, context, "weekly", "周度特刊")


async def cmd_monthly(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _run_digest_preview(update, context, "monthly", "月度特刊")


async def cmd_annual(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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

    commands = [
        BotCommand("menu", "控制中心面板"),
        BotCommand("digest", "今日晚报预览"),
        BotCommand("weekly", "周度特刊预览"),
        BotCommand("monthly", "月度特刊预览"),
        BotCommand("annual", "年度史册预览"),
        BotCommand("poll", "立即抓取全部订阅"),
        BotCommand("status", "系统运行与源健康状态"),
        BotCommand("targets", "日程倒数看板"),
        BotCommand("target", "添加日程: /target 日期 事项"),
        BotCommand("list", "已订阅博客列表"),
        BotCommand("blocklist", "关键词屏蔽列表"),
        BotCommand("export", "导出 OPML 订阅文件"),
        BotCommand("export_skill", "导出 1:1 复刻 Skill 包"),
        BotCommand("help", "完整指令指南"),
    ]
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
    app.add_handler(CommandHandler("export_skill", cmd_export_skill))

    app.add_handler(CommandHandler("digest", cmd_digest))
    app.add_handler(CommandHandler("daily", cmd_digest))
    app.add_handler(CommandHandler("weekly", cmd_weekly))
    app.add_handler(CommandHandler("monthly", cmd_monthly))
    app.add_handler(CommandHandler("annual", cmd_annual))

    # 倒数日与历程指令
    app.add_handler(CommandHandler("target", cmd_target))
    app.add_handler(CommandHandler("targets", cmd_targets))
    app.add_handler(CommandHandler("deltarget", cmd_deltarget))

    # 关键词屏蔽指令
    app.add_handler(CommandHandler("block", cmd_block))
    app.add_handler(CommandHandler("blocklist", cmd_blocklist))
    app.add_handler(CommandHandler("filters", cmd_blocklist))
    app.add_handler(CommandHandler("unblock", cmd_unblock))

    # 按钮回调与 OPML 文档导入
    app.add_handler(CallbackQueryHandler(handle_callback_query))
    app.add_handler(MessageHandler(filters.Document.ALL & ~filters.COMMAND, handle_opml_document))

    job_queue = app.job_queue
    job_queue.run_repeating(
        job_poll_feeds,
        interval=timedelta(minutes=POLL_INTERVAL_MINUTES),
        first=15,
        job_kwargs={"misfire_grace_time": 120, "coalesce": True, "max_instances": 1},
    )
    digest_time = dt_module.time(
        hour=EVENING_DIGEST_HOUR, minute=EVENING_DIGEST_MINUTE, tzinfo=TIMEZONE
    )
    job_queue.run_daily(
        job_evening_digest,
        time=digest_time,
        job_kwargs={"misfire_grace_time": 300, "coalesce": True, "max_instances": 1},
    )

    logger.info("NewsFlash Telegram Bot 已启动，正在长轮询中...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
