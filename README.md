<p align="center">
  <img src="assets/banner.jpg" alt="NewsFlash Telegram Bot" width="100%">
</p>

# NewsFlash Telegram Bot

> 纯文本零 Emoji 极简排版 · 33 套晚报伴侣人设 · 06:00 极简早报（CF / AtCoder / LeetCode）· Material 3 Expressive 单页 WebApp 晚报 · 多协议并发 RSS 聚合系统

NewsFlash 是一个面向个人日常阅读与算法竞赛训练的 Telegram 资讯聚合与伴侣机器人。清晨 06:00 准时送达极简双卡片早报（日程倒数、节假与 Codeforces / AtCoder / LeetCode 战绩及精确到秒赛程）；白天全静默并发采集；每晚 22:00 送达 1 张精编晚报卡片，点击按钮即可在 Telegram 内秒开无广告、无 AI 摘要干扰的单页阅读器。

---

## 早晚报卡片示例

### 06:00 早报（晨报刊物正反节奏版 · 框 / 白 / 框，手机端严格单行）

> `11.27 FRI`
>
> **日程**
> `15天`  英语四级 · *12-12*
> `26天`  线性代数期末考试 · *12-23*
> `──────────`
> `35天`  **元旦** · *01-01*
>
> **战绩**
> `CF`  **1245** 绿名 +38
> *昨 3 题 · 连刷 5 天*
> `AC`  **612** 棕名
> `LC`  **1842** Knight +24
> *235 题 · 简82 中120 难33 · 连3天*
>
> **赛程**
> CF Round 1138 (Div.3) · *推荐*
> `16:34:59`  ·  *11-27 22:35*
> AtCoder ABC486 · *推荐*
> `1天 13:59:59`  ·  *11-28 20:00*
> LC 双周赛 #197 · *推荐*
> `1天 16:29:59`  ·  *11-28 22:30*
>
> > *He who loses wealth loses much; he who loses a friend loses more; but he that loses his courage loses all.*
> >
> > — **Miguel de Cervantes**
>
> `[ 刷新倒计时 ]` `[ 完整赛程 ]` / `[ 控制中心 ]`

### 22:00 晚报卡片

> `11.25 WED` · **晚报**
>
> **博客动态**
> 今日更新《深入理解分布式一致性》等 2 篇
>
> **日程倒数**
> `17天`  英语四级 · *12-12*
> `28天`  期末考试 · *12-23*
>
> **下个节假**
> `37天`  **元旦** · *01-01*
>
> **今日特刊**
> 过去 24h 共收录 `128` 篇（`10` 源）· 浏览器打开
>
> ---
>
> 主人今天新写的文章我已经一字不落地看完了，逻辑清晰得让人忍不住想多读两遍。夜色渐深，剩下的时间就安心交给休息吧。
>
> 窗外的风有点凉，早些躺下盖好被子。主人，晚安。
>
> `[ 打开今日特刊 (128 篇) ]` *(点击秒开单页 M3E WebApp 阅读器)*

---

## 核心特性

### 1. 晚报体验与阅读引擎
- **双层杂志卡片**：聊天气泡内采用 `<blockquote>` 顶部速览仪表盘（博客动态 / 日程倒数 / 下个节假 / 今日特刊）与底部伴侣私语，关闭冗余链接预览框，全局严格零 Emoji。
- **Material 3 Expressive 单页 WebApp 阅读器**：配置静态站点目录后自动生成轻量单页 HTML（支持按订阅源筛选、`/` 与 `Esc` 快捷键实时搜索、精确等宽时间戳、已读标记与点击撤回、自动同步 Telegram 与系统深浅色），彻底规避 Telegra.ph 分卷与强制 AI 摘要。
- **Telegra.ph 自动降级**：未配置 `DIGEST_WEB_DIR` 时无缝回退至 Telegra.ph 多卷发布引擎，零额外门槛开箱即用。

### 2. 06:00 极简早报与三平台竞赛追踪（CF + AtCoder + LeetCode）
- **框 / 白 / 框晨刊排版**：零冗余标题头（仅 `MM.DD DAY`），顶部日程与节假引用卡、中段通透留白排布 Codeforces / AtCoder / LeetCode 国际站战绩与精选 3 场精确到秒赛程、底部引用卡呈现 ZenQuotes 每日纯英文格言（按天持久化，DummyJSON 自动兜底），手机端严格单行不折行。
- **原地实时交互**：早报底部内联按钮支持原地 `[ 刷新倒计时 ]` 以及一键切入 `[ 完整赛程 ]` 三平台竞赛面板。
- **赛前 30 分钟温和提醒**：后台静默巡检，仅针对当前分数段推荐的计分赛（CF Div.4/3/2/Edu/Global、AtCoder ABC/ARC 及 LeetCode 周赛/双周赛）在开赛前约 30 分钟单次提醒，去重不刷屏。

### 3. 伴侣陪伴与周期特刊
- **33 套无标签二次元伴侣人设**：基于 12 项经典母题精编，覆盖晚报全周期（日/周/月/年）独立文案，唯一称谓「主人」，持久化袋式抽签避免连续重复。
- **四级周期自动晋级**：日报 / 周报（周日）/ 月报（月末）/ 年报（12 月 31 日）拥有独立文案与统计维度，按 **年报 > 月报 > 周报 > 日报** 自动吸收晋级，每晚只推最高层级 1 封。
- **博主置顶特权**：个人博客自动识别并置顶列表第 1 位与特刊专栏首位（严格去重），配合按停更天数变化的陪伴开场白。
- **日程倒数与节假分区**：支持 `YYYY-MM-DD` 完整日期，过期日程自动清理；个人日程与内置 2025-2030 法定节假分区呈现。

### 4. 多协议采集与容灾
- **高速并发轮询**：共享连接池并发抓取，支持 `ETag` / `Last-Modified`（304 免解析）、单飞防重入锁、源健康度追踪与超期文章/静态页自动清理。
- **Bangumi 官方 API 原生直连**：支持 `bgm://groups`（或 `https://bgm.tv/group/discover`）追踪全站全部小组、`bgm://group/<slug>` 单小组及 `bgm://calendar` 每日放送，按发帖时间精准收录并自动附带 `[小组名]` 前缀。
- **RSSHub 多节点自动容灾**：支持 `rsshub://路由` 或直接粘贴 `https://rsshub.app/...`，内置多镜像轮询、单节点节流与 429/403 自动冷却切换。

### 5. 控制中心与智能批量管理
- **原地切换式控制中心（`/menu`）**：单张卡片内直接查看实时概览、切换各管理子面板、跨页多选移除订阅、引导式添加源/日程/屏蔽词与绑定三平台竞赛账号，以及 23 项分组清晰的 Telegram 原生左下角菜单。
- **连续编号与统一批量寻址**：内部数据库主键与用户展示序号彻底解耦，订阅与屏蔽规则始终严格连续编号（`1..N`），删除后自动重排永不跳号；支持多行、空格、区间（如 `10-12`）与名称模糊匹配批量操作。

---

## 快速开始

### 1. 安装依赖

推荐 Python 3.11+：

```bash
git clone https://github.com/F10w-0x00/newsflash-telegram-bot.git
cd newsflash-telegram-bot

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

程序内置零依赖 `.env` 加载器，复制模板并按需填写：

```bash
cp .env.example .env
chmod 600 .env
```

| 变量 | 必填 | 默认值 | 说明 |
| :--- | :---: | :--- | :--- |
| `BOT_TOKEN` | 是 | - | Telegram `@BotFather` 分配的机器人令牌 |
| `ADMIN_USER_ID` | 是 | - | 机器人唯一管理员的数字 User ID |
| `MASTER_BLOG_URL` | 否 | 空 | 个人博客主页地址（用于置顶识别） |
| `MASTER_BLOG_RSS` | 否 | 空 | 个人博客 RSS/Atom 地址（用于写作活跃度统计） |
| `TIMEZONE` | 否 | `Asia/Shanghai` | 晚报推送与时间戳使用的时区 |
| `POLL_INTERVAL_MINUTES` | 否 | `30` | 后台静默轮询间隔（分钟，最小 5） |
| `MORNING_DIGEST_HOUR` / `MINUTE` | 否 | `6` / `0` | 每日早报与 ACM 简报自动推送时间 |
| `EVENING_DIGEST_HOUR` / `MINUTE` | 否 | `22` / `0` | 每日晚报自动推送时间 |
| `CONTEST_REMINDER_MINUTES` | 否 | `30` | 推荐计分赛开赛前温和提醒提前分钟数 |
| `CODEFORCES_HANDLE` / `ATCODER_HANDLE` / `LEETCODE_HANDLE` | 否 | 空 | 可选默认竞赛用户名（亦可在 Telegram 内用 `/cf`、`/atcoder`、`/lc` 实时绑定） |
| `ARTICLE_RETENTION_DAYS` | 否 | `35` | 历史文章与静态晚报保留天数（最小 7） |
| `DIGEST_WEB_DIR` / `BASE_URL` | 否 | 空 | 自托管单页 WebApp 静态目录与 HTTPS 访问前缀；留空自动回退 Telegra.ph |
| `RSSHUB_INSTANCES` / `ACCESS_KEY` | 否 | 内置多节点 | 逗号分隔的 RSSHub 实例列表（推荐将自建节点置首）与可选访问密钥 |

### 3. 启动与守护

```bash
# Linux / FreeBSD 后台守护（兼容 crontab 巡检）
chmod +x start.sh
./start.sh           # 启动
./start.sh status    # 查看状态
./start.sh restart   # 重启
./start.sh stop      # 停止

# 或直接前台运行
python3 rss_bot.py
```

---

## 指令一览

推荐日常直接打开 `/menu` 通过按钮原地完成全部操作；全部功能亦支持指令直达：

### 核心、早晚报与竞赛台
| 指令 | 说明 |
| :--- | :--- |
| `/menu` | 打开实时控制中心面板（原地切换管理全部模块） |
| `/morning` | 手动预览今日 06:00 极简早报（支持原地刷新精确到秒倒计时） |
| `/acm` | 打开三平台竞赛面板（查看 CF / AtCoder / LeetCode 战绩、前 6 场赛程与绑定入口） |
| `/cf [Handle\|off]` | 绑定、查看或解绑 Codeforces 账号 |
| `/atcoder [Handle\|off]` | 绑定、查看或解绑 AtCoder 账号（别名 `/ac`） |
| `/lc [用户名\|off]` | 绑定、查看或解绑 LeetCode 国际站账号（别名 `/leetcode`） |
| `/digest` | 手动预览今日晚报（同 `/daily`，预览不标记已发） |
| `/weekly` / `/monthly` / `/annual` | 预览周报 / 月报 / 年报特刊 |
| `/poll` | 立即并发抓取全部订阅源 |
| `/status` | 查看在线时长、长报引擎、源健康度、ACM 绑定与下次早晚报倒计时 |
| `/help` | 查看完整指令与交互指南 |

### 订阅管理（自动连续编号 `1..N`）
| 指令 | 说明 |
| :--- | :--- |
| `/list` | 查看订阅列表与健康状态（主人博客置顶第 1 位） |
| `/add <URL...>` | 单个或一次粘贴多行批量添加（支持 RSS/Atom、`rsshub://`、`bgm://`） |
| `/del <序号/区间/名称...>` | 单个或批量移除（如 `/del 3 5`、`/del 10-12`、`/del V2EX`） |
| `/export` | 导出标准 `.opml` 订阅备份 |
| 直接发送 `.opml` 文件 | 自动并发探测连通性并批量导入 |

### 日程与屏蔽过滤
| 指令 | 说明 |
| :--- | :--- |
| `/targets` | 查看进行中的日程倒数与下个法定节假（过期自动清理） |
| `/target <日期> <事项>` | 新增或更新日程（支持 `2026-12-20` 或 `12-20`） |
| `/deltarget <事项或序号...>` | 单个或批量移除日程 |
| `/blocklist` | 查看当前关键词屏蔽列表（自动连续编号 `#1..#N`） |
| `/block <源序号/名称/*> <词...>` | 按源序号、名称、多源逗号或全局 `*` 添加屏蔽词并追溯清理缓存 |
| `/unblock <规则序号/区间...>` | 批量解除屏蔽规则（亦支持 `/unblock <源> <词>`） |

### 常用快捷示例

```text
# 批量添加（支持多行直接粘贴）
/add bgm://groups
/add bgm://calendar
/add rsshub://github/trending/daily/python

# 区间或名称批量移除订阅（删后自动连续重排，模糊多命中自动二次确认）
/del 10-12
/del 3 5 8
/del V2EX

# 按名称或全局添加标题屏蔽词
/block V2EX 招聘 相亲
/block Bangumi [垃圾桶]
/block * 推广 抽奖
```

---

## 目录结构

```text
newsflash-telegram-bot/
├── assets/
│   └── banner.jpg       # README 顶部视觉头图
├── rss_bot.py           # 主程序：并发采集、多协议适配、M3E WebApp 与交互控制中心
├── personas.json        # 33 套精编二次元伴侣人设库
├── start.sh             # POSIX 后台进程与守护管理脚本
├── requirements.txt     # Python 依赖清单
├── .env.example         # 环境变量配置模板
├── .gitignore           # Git 忽略配置
├── LICENSE              # MIT 开源协议
└── README.md            # 项目说明与使用文档
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 协议开源。
