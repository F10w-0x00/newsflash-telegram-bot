<p align="center">
  <img src="assets/banner.jpg" alt="NewsFlash Telegram Bot" width="100%">
</p>

<h1 align="center">NewsFlash</h1>

<p align="center">
  安静、克制的个人 Telegram 资讯与日常助手<br>
  早报日程 · 竞赛追踪 · 日常邮件 · 晚安阅读
</p>

---

## 每天的节奏

NewsFlash 为个人日常阅读、记事与算法竞赛训练设计，全程零 Emoji、无刷屏打扰，把信息收拢到固定的几个时间点：

| 时间 | 推送内容 |
| :--- | :--- |
| **06:00** | **早报** —— 日程倒数、下个节假日、Codeforces / AtCoder / LeetCode 战绩与近期赛程、每日英文格言 |
| **08:00** | **每日邮件** —— 自动汇总过去 24 小时的随手记录（支持 Markdown）、日程倒数、Google 日历未来 24 小时日程与节假，发至个人邮箱 |
| **全天** | **安静运行** —— 后台定时更新订阅源，随时通过 `/note` 记事，仅在推荐计分赛开赛前 30 分钟提醒一次 |
| **22:00** | **晚报** —— 送达一封干净的晚安信，点开按钮即可沉浸阅读当天收录的全部文章 |

---

## 主要功能

**早报与竞赛提醒**
- 每天早上汇总自定义日程倒数（支持完整年份、24 小时制时间段、地点/备注、精确倒计时与提前 24 小时提醒）与内置 1900–2100 历法引擎自动推算的法定、传统农历（除夕、春节、元宵、端午、七夕、中秋、重阳、腊八）、节气（清明、冬至）及常用西方节日（圣诞、平安夜、情人节、母亲节/父亲节/感恩节等）；过期日程永久归档保留，随时可通过 `/alltargets` 查看全部历史与已过时长。
- 绑定 Codeforces、AtCoder、LeetCode 国际站账号后，自动更新分数与刷题情况，按北京时间展示近期赛程，并在适合当前分段的计分赛开赛前 30 分钟提醒一次。

**随手记事、Google 日历与每日邮件**
- 随时发送 `/note 内容` 记录灵感、待办或备忘，支持多行文本与常用 Markdown（标题、待办复选框、列表、引用、代码块、表格、链接与加粗等）。
- 支持通过 `/cal add <iCal秘密地址>` 绑定一个或多个 Google 日历（只读、无需公开、永不过期），自动解析跨时区、全天与重复日程。
- 每天 08:00 自动汇总过去 24 小时内的全部记录、日程倒数与 Google 日历未来 24 小时有效日程，整理成清爽的排版发到邮箱；收件地址可直接通过 `/mail 邮箱地址` 在机器人内绑定。

**晚报与安静阅读**
- 支持订阅常见 RSS / Atom、RSSHub 路由以及 Bangumi 小组与每日放送，支持按关键词屏蔽不想看的内容，并提供 OPML 导入导出备份。
- 内置 33 套伴侣人设轮换撰写晚安问候；周日、月末、年末自动切换为周报、月报、年报。
- 点击晚报按钮即可打开整洁的无广告阅读页（支持按来源筛选、搜索、已读标记与深浅色切换）；未配置自有页面目录时自动使用 Telegra.ph，开箱即用。

**顺手的日常管理**
- 发送 `/menu` 打开控制面板，绝大多数操作都可以直接点按钮完成。
- 订阅源与屏蔽规则始终保持连续编号，删除后自动重排；支持一次粘贴多行批量添加，以及按区间或名称批量移除。

---

## 推送示例

### 早报（06:00）

> `11.27 FRI`
>
> **日程**<br>
> `15天` 英语四级 · 12-12<br>
> `26天` 线性代数期末考试 · 12-23<br>
> ──────────<br>
> `35天` **元旦** · 01-01
>
> **战绩**<br>
> `CF` **1245** 绿名 +38 · 昨 3 题 / 连刷 5 天<br>
> `AC` **612** 棕名<br>
> `LC` **1842** Knight +24 · 235 题（简 82 中 120 难 33）
>
> **赛程**<br>
> `11-27 22:35` CF #1138 (Div.3)<br>
> `11-28 20:00` AtCoder ABC486<br>
> `11-28 22:30` LC 双周赛 #197
>
> > *He who loses wealth loses much; he who loses a friend loses more; but he that loses his courage loses all.*
> >
> > — **Miguel de Cervantes**

### 晚报（22:00）

> `11.25 WED`
>
> 主人今天新写的文章我已经一字不落地看完了，逻辑清晰得让人忍不住想多读两遍。夜色渐深，剩下的时间就安心交给休息吧。
>
> 窗外的风有点凉，早些躺下盖好被子。主人，晚安。
>
> `[ 阅读今晚 · 323 篇 ]`

---

## 快速开始

需要 Python 3.11 或更高版本。

### 1. 下载并安装依赖

```bash
git clone https://github.com/F10w-0x00/newsflash-telegram-bot.git
cd newsflash-telegram-bot

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. 填写配置

复制配置模板并填入必填项：

```bash
cp .env.example .env
chmod 600 .env
```

最少只需填写以下两项即可启动：

| 配置项 | 说明 |
| :--- | :--- |
| `BOT_TOKEN` | 在 Telegram `@BotFather` 创建机器人后获取的 Token |
| `ADMIN_USER_ID` | 你自己的 Telegram 数字 ID（仅允许管理员使用） |

<details>
<summary>展开查看全部可选配置（邮件、推送时间、阅读页、个人博客等）</summary>

<br>

| 配置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `TIMEZONE` | `Asia/Shanghai` | 推送与时间显示使用的时区 |
| `MORNING_DIGEST_HOUR` / `MINUTE` | `6` / `0` | 每日早报发送时间 |
| `DAILY_MAIL_HOUR` / `MINUTE` | `8` / `0` | 每日邮件发送时间（设为 `DAILY_MAIL_ENABLED=false` 可关闭定时） |
| `EVENING_DIGEST_HOUR` / `MINUTE` | `22` / `0` | 每日晚报发送时间 |
| `POLL_INTERVAL_MINUTES` | `30` | 订阅源更新间隔（分钟，最小 5） |
| `CONTEST_REMINDER_MINUTES` | `30` | 计分赛开赛前提前提醒的分钟数 |
| `MAIL_PROVIDER` | `auto` | 发信方式（`auto` / `smtp` / `resend`） |
| `SMTP_HOST` / `PORT` / `USER` / `PASS` | 空 / `465` | SMTP 发信服务器与账号密码（支持 465 与 587 端口） |
| `RESEND_API_KEY` | 空 | 使用 Resend 发信时填写的 API Key |
| `MAIL_FROM` / `MAIL_TO` | 空 | 发件人与默认收件邮箱（收件邮箱也可直接在机器人内绑定） |
| `CODEFORCES_HANDLE` / `ATCODER_HANDLE` / `LEETCODE_HANDLE` | 空 | 竞赛账号（也可直接在机器人内用指令绑定） |
| `MASTER_BLOG_URL` / `MASTER_BLOG_RSS` | 空 | 个人博客地址与订阅地址（识别后在列表中置顶） |
| `DIGEST_WEB_DIR` / `DIGEST_WEB_BASE_URL` | 空 | 自托管阅读页的保存目录与访问地址（留空则使用 Telegra.ph） |
| `ARTICLE_RETENTION_DAYS` | `35` | 历史文章与阅读页保留天数（最小 7） |
| `RSSHUB_INSTANCES` / `RSSHUB_ACCESS_KEY` | 内置节点 | 自定义 RSSHub 地址列表（逗号分隔）与可选访问密钥 |

</details>

### 3. 启动运行

```bash
# 后台运行（Linux / FreeBSD）
chmod +x start.sh
./start.sh          # 启动
./start.sh status   # 查看状态
./start.sh restart  # 重启
./start.sh stop     # 停止

# 或前台直接运行
python3 rss_bot.py
```

---

## 常用指令

日常使用推荐直接发送 `/menu`，通过按钮完成全部操作；也可以直接输入指令：

### 概览、早晚报与竞赛

| 指令 | 作用 |
| :--- | :--- |
| `/menu` | 打开控制中心 |
| `/morning` | 立即预览今日早报 |
| `/digest` | 立即预览今日晚报（也可用 `/weekly` `/monthly` `/annual` 查看周期特刊） |
| `/acm` | 查看三平台竞赛战绩与近期赛程 |
| `/cf` `/atcoder` `/lc` | 绑定、查看或解绑对应平台账号（后加用户名绑定，加 `off` 解绑） |
| `/poll` / `/status` | 立即更新全部订阅 / 查看运行状态 |

### 随手记事与每日邮件

| 指令 | 作用 |
| :--- | :--- |
| `/note <内容>` | 记录一条日常信息（支持多行与 Markdown；直接发 `/note` 进入下一条输入模式） |
| `/notes [yesterday\|日期]` | 查看今日、昨日或指定日期的记录 |
| `/delnote [yesterday] <序号/区间/all>` | 删除指定记录或清空当日记录 |
| `/cal [add\|del]` | 绑定或管理 Google 日历（私有 `.ics` 链接）并预览未来 24 小时日程 |
| `/mail <邮箱地址\|off>` | 绑定或解绑收件邮箱 |
| `/mail [morning\|today\|yesterday\|status]` | 立即发信（`morning` 对应早 8 点 24 小时窗口）或查看邮箱状态 |

### 订阅、日程与屏蔽

| 指令 | 作用 |
| :--- | :--- |
| `/list` | 查看全部订阅源 |
| `/add <链接...>` | 添加订阅（可一次粘贴多行，支持 RSS、`rsshub://`、`bgm://`） |
| `/del <序号/区间/名称...>` | 移除订阅（如 `/del 3 5`、`/del 10-12`、`/del V2EX`） |
| `/export` / 直接发 `.opml` 文件 | 导出或批量导入订阅备份 |
| `/targets` / `/alltargets` / `/target <日期> [时间段] <事项> [备注]` / `/deltarget` | 查看进行中日程、一键查看全部历史日程（含已过时长）、批量添加或删除日程（如 `/target 2026-12-23 15:05-16:40 线性代数 教学2B305`，支持 `\|` 复杂备注与提前 24h 自动提醒） |
| `/blocklist` / `/block` / `/unblock` | 查看、添加或解除标题关键词屏蔽（如 `/block V2EX 招聘`、`/block * 推广`） |

---

## 文件说明

```text
newsflash-telegram-bot/
├── assets/banner.jpg    # 顶部头图
├── rss_bot.py           # 主程序
├── personas.json        # 33 套晚报伴侣人设
├── start.sh             # 后台启动与管理脚本
├── requirements.txt     # 依赖清单
├── .env.example         # 配置模板
└── LICENSE              # MIT 协议
```

---

## 开源协议

基于 [MIT License](LICENSE) 开源。
