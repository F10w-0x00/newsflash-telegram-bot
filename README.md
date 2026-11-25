# NewsFlash Telegram Bot

> **高质感二次元伴侣晚报 · Telegra.ph 多卷即时预览 · 智能时序晋级 · 个人专属 RSS 聚合系统**

NewsFlash 是一个专为个人打造的高品质 Telegram 资讯聚合与伴侣陪伴机器人。将 **33 套细腻沉浸的二次元伴侣拟人台词**、**Telegra.ph 多卷自动分卷即时预览** 与 **智能时序晋级周期特刊体系** 融为一体，带来温暖、纯净、极简的晚间阅读体验。

---

## 核心特性

- **33 套无标签二次元伴侣人设（袋式无重复轮换）**：基于御姐、黑长直、幼驯染、大小姐、女仆、萝莉、金发、傲娇、机娘、文学少女、强占有欲、腹黑等 12 项经典母题衍生。唯一称谓为「主人」，持久化袋式抽签避免连续重复。
- **四大周期独立体系与时序自动晋级**：
  - 日报（Daily）、周报（Weekly · 周日晚）、月报（Monthly · 月末晚）、年报（Annual · 12 月 31 日跨年夜）拥有完全独立的专属台词、标题模板与总结维度；
  - 采用**时序自动晋级吸收制**（年报 > 月报 > 周报 > 日报），每晚仅精准推送 1 张最高层级的精编卡片，绝不刷屏。
- **全局严格零 Emoji 极简排版**：所有卡片、按钮、日志与文案均为 100% 纯文本，凭克制的排版节奏传递高级感。
- **双层杂志晚报卡片与双引擎长报阅读（自托管 WebApp + Telegra.ph 自动降级）**：
  - 聊天气泡内采用 `<blockquote>` 顶部速览仪表盘（博客动态 / 时间刻度 / 今日特刊）+ 底部伴侣私语，关闭冗余底部链接预览框；
  - 配置 `DIGEST_WEB_DIR` 与 `DIGEST_WEB_BASE_URL` 后，自动生成单页极简静态长报并通过 Telegram 原生 WebApp 弹窗秒开（零分卷、零 Cocoon AI 摘要、支持按源筛选、页内瞬时搜索、精确等宽时间戳与已读变灰）；未配置时自动无缝回退至 Telegra.ph 多卷引擎。
- **日程倒数与节假分区看板**：
  - 支持完整年份 `YYYY-MM-DD` 目标倒数，到期日程自动清理；
  - 个人日程与内置法定节假（2025-2030 精确表）独立分区、天数前置，一眼辨识轻重缓急。
- **博主专属 ID = 1 特权**：
  - 个人独立博客享有订阅置顶、Telegra.ph 专栏置顶（严格去重），以及按更新天数呈现的阶梯式陪伴开场白。
- **高效并发轮询、多协议扩展与全交互控制中心**：
  - 共享连接池并发抓取，支持 `ETag` / `Last-Modified` 条件请求（304 免解析），自动追踪订阅源健康状态并定期清理超期缓存；
  - 原生直连 Bangumi 官方开放 API（支持 `bgm://groups` / `https://bgm.tv/group/discover` 追踪全站全部小组、`bgm://group/<slug>` 单小组及 `bgm://calendar` 每日放送），并内置 `rsshub://` 多节点自动故障转移（通过 `RSSHUB_INSTANCES` 与 `RSSHUB_ACCESS_KEY` 配置）；
  - `/menu` 提供原地切换式实时控制中心面板，涵盖特刊预览、立即抓取、订阅增删与 OPML 拖拽导入/导出、日程增删、按源选点添加与一键解除屏蔽词，并配有分组清晰的 Telegram 原生左下角全功能菜单。

---

## 快速开始

### 1. 克隆仓库与安装依赖

```bash
git clone https://github.com/F10w-0x00/newsflash-telegram-bot.git
cd newsflash-telegram-bot

# 创建并激活 Python 虚拟环境 (推荐 Python 3.11+)
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置环境变量

复制模板文件并填写实际凭据（程序内置零依赖 `.env` 加载器，源码与生产环境完全同源）：

```bash
cp .env.example .env
chmod 600 .env
```

编辑 `.env` 文件：
```ini
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRstuVWXyz
ADMIN_USER_ID=1234567890
MASTER_BLOG_URL=https://example.com/
MASTER_BLOG_RSS=https://example.com/rss.xml
TIMEZONE=Asia/Shanghai
```

### 3. 启动与管理

#### Linux / FreeBSD 后台守护管理：
```bash
chmod +x start.sh
./start.sh           # 启动（兼容 crontab 守护巡检）
./start.sh status    # 查看运行状态
./start.sh restart   # 重启服务
./start.sh stop      # 停止服务
```

#### 直接前台运行：
```bash
python3 rss_bot.py
```

---

## 指令一览

| 指令 | 说明 |
| :--- | :--- |
| `/menu` | 打开实时控制中心面板（原地切换管理全部功能） |
| `/digest` | 手动生成今日晚报预览（同 `/daily`） |
| `/weekly` | 预览周度特刊（每周日晚 22:00 自动推送） |
| `/monthly` | 预览月度特刊（每月末晚 22:00 自动推送） |
| `/annual` | 预览年度史册特刊（每年 12 月 31 日晚自动推送） |
| `/poll` | 立即并发抓取全部订阅源最新动态 |
| `/status` | 查看持续在线时长、源健康度、待发文章数与下次晚报倒计时 |
| `/list` | 查看已订阅博客列表与异常源提示（自动连续编号 `1..N`，个人博客置顶第 1 位） |
| `/add <URL...>` | 单个或一次粘贴多行批量添加订阅（支持 RSS/Atom、`rsshub://`、`bgm://groups` 及 `.opml` 拖入） |
| `/del <序号/区间/名称...>` | 单个或批量移除订阅（如 `/del 3 5`、`/del 10-12`、`/del 源名`，删后自动连续重排） |
| `/export` | 导出标准 OPML 订阅备份文件 |
| `/targets` | 查看进行中的日程倒数看板（过期自动清理） |
| `/target <日期> <事项>` | 添加或更新重要日程目标 |
| `/deltarget <事项或序号...>` | 单个或批量移除日程（亦可在面板中点选删除） |
| `/blocklist` | 查看当前生效的关键词屏蔽列表（自动连续编号 `#1..#N`） |
| `/block <源序号/名称/*> <词...>` | 按序号、名称或全局 `*` 添加屏蔽词并追溯清理历史缓存 |
| `/unblock <规则序号/区间...>` | 批量解除屏蔽（亦支持 `/unblock <源> <词>`） |
| `/help` | 查看完整指令与交互指南 |

---

## 目录结构

```text
newsflash-telegram-bot/
├── rss_bot.py           # 核心机器人服务、并发采集与调度引擎
├── personas.json        # 33 套精编二次元伴侣人设库
├── start.sh             # POSIX 后台进程与守护管理脚本
├── requirements.txt     # Python 依赖清单
├── .env.example         # 环境变量配置模板
├── .gitignore           # Git 忽略配置
├── LICENSE              # MIT 开源协议
└── README.md            # 项目说明与部署指南
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 协议开源。
