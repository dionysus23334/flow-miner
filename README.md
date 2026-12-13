<div align="center">

<img src="assets/logo.svg" alt="logo" width="120" height="120">

<h1>生产流挖掘平台</h1>

<h3>从 AI 资讯和 GitHub 新项目里，挖出值得做的需求，并验证它能不能赚钱。</h3>

<p>聚合 AI 资讯与 GitHub 趋势，沉淀需求，设计「生产流」，再用真实试运行数据检验成本与付费意愿。<br>纯 Python 标准库后端，原生 JS 前端，DeepSeek 驱动，本地运行。</p>

<p>简体中文 / <a href="README_EN.md">English</a></p>

<p>
  <a href="https://github.com/dionysus23334/flow-miner/stargazers"><img src="https://img.shields.io/github/stars/dionysus23334/flow-miner?style=flat&logo=github" alt="Stars"></a>
  <a href="https://github.com/dionysus23334/flow-miner/commits"><img src="https://img.shields.io/github/last-commit/dionysus23334/flow-miner" alt="Last commit"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/dependencies-0-2ea44f" alt="Zero dependencies">
  <img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek">
</p>

<p>
  <a href="#快速开始">快速开始</a>
  &nbsp;|&nbsp;
  <a href="项目公约.md">项目公约</a>
  &nbsp;|&nbsp;
  <a href="#平台功能">平台功能</a>
  &nbsp;|&nbsp;
  <a href="验证模板/F-004-两周试运行记录模板.md">验证模板</a>
</p>

</div>

---


> 项目目标、版本管理方法、生产流与需求侧规范见 [项目公约.md](项目公约.md)。**改动前先读第一章并先做快照。**

本地运行的 AI 热点日报微工程：每天 08:00 自动抓取 18 个权威信源，生成**结构化 JSON 报告**，可导出 Markdown / HTML / PDF，并提供一个阅读友好的本地网站平台。

- **零依赖**：只用 Python 标准库（3.9+），PDF 由本机 Chrome/Edge 无头打印生成。
- **数据可复核**：每条资讯都保留原文链接、信源、原始发布时间；所有统计与结论都由计数规则生成，不会凭空编造。
- **内部智能体引擎（harness）**：所有 AI 任务统一经过 `aidaily/harness.py`——角色分工、工具调用（读 README / 检索平台数据）、输出校验与修复、审稿、运行记录；`aidaily/llm.py` 是唯一访问 DeepSeek 的传输层。
- **中文化由 DeepSeek 完成**：在项目根目录的 `.env` 里写 `DEEPSEEK_API_KEY=...`（已加入 .gitignore），抓取时会自动生成中文标题、中文摘要和分析综述，每条要点都标注引用的条目 id。不配置密钥则退回英文原文。`python3 run.py fetch --no-llm` 可跳过。

## 快速开始

```bash
cd AIDaily
python3 run.py fetch            # 抓取并生成今日报告 → data/reports/YYYY-MM-DD.json
python3 run.py serve            # 打开 http://127.0.0.1:8765
python3 run.py export           # 导出最新一期 json/md/html/pdf → exports/
python3 run.py export 2026-12-12 pdf md
```

## 每日 08:00 自动运行（macOS launchd）

```bash
PYTHON=/opt/anaconda3/bin/python3 ./scripts/install_schedule.sh            # 每日抓取并导出
PYTHON=/opt/anaconda3/bin/python3 ./scripts/install_schedule.sh --server   # 另装一个开机常驻的网站服务
./scripts/uninstall_schedule.sh
```

日志在 `~/Library/Logs/AIDaily/`。如果 08:00 时电脑在睡眠，launchd 会在唤醒后补跑。
注意：项目放在「桌面」时，macOS 只允许有「文件与文件夹」权限的 Python 读取桌面；系统自带的 `/usr/bin/python3` 默认没有这个权限，所以这里用 anaconda 的 Python。

## 平台功能

七个页签，每个一屏看完，长列表都分页（←/→ 翻页，1–7 切页签，`[` 收起侧边栏）：

- **总览**：封面图、本期概览（一段文字）、DeepSeek 综述与要点
- **事件**：把「报道同一件事」的多篇资讯合并成一个事件，按被多少家信源报道（按信源权重）排热度，可展开时间线
- **画廊**：每页 6 张卡片（有图放图，无图用蓝粉渐变文字卡）
- **技术池**：GitHub 今日/本周趋势 + 近 7 天新建的高增长项目，统一折算成日均新增星数；每个项目有中文说明、许可证（宽松/传染性/未声明）、变现思路与风险（模型推测，已标注）；可按 AI 相关、来源、许可筛选，按增星/总星/变现潜力排序
- **数据**：类别环形图、机构热度、24 小时发布时段、来源构成、信源贡献
- **资讯**：分类筛选 + 全文搜索，每页 8 条，带缩略图
- **信源**：抓取状态与数据说明
- 点阵二十面体加载动画、明暗主题、历史期数、可收起的侧边栏（窄屏为抽屉）、一键刷新、导出 PDF/HTML/Markdown/JSON

GitHub 数据说明：趋势榜解析 github.com/trending 页面，新项目与许可证来自 GitHub 公开 API（无需密钥，每小时 60 次限流，结果会缓存；未取到许可证的项目显示「许可待核实」，下次刷新会补齐）。

## 日常使用

```bash
python3 run.py fetch --export      # 日报 + 需求跟踪 + 导出（每天 8 点的定时任务就是它；周日顺带出周报）
python3 run.py track               # 只更新需求跟踪
python3 run.py weekly              # 生成本周周报到 exports/
python3 run.py serve               # 打开网站 http://127.0.0.1:8765
python3 scripts/selfcheck.py       # 自检（不联网）
python3 scripts/snapshot.py save "说明"   # 改动前的快照，见《项目公约》第一章
```

离线时日报沿用已有数据、AI 与抓取类功能会快速跳过，网站照常可读。

## JSON 结构（schema 1.0）

| 字段 | 说明 |
|---|---|
| `date` / `generated_at` / `window` | 报告日期、生成时间、覆盖时间窗口（默认 24h，条目不足 12 条时扩展到 48h） |
| `summary` | 头条、条目总数、信源健康度、主导类别、最高热度实体、`insights` 核心结论、`top_story_ids` |
| `analysis` | `by_category`、`by_source`、`by_source_type`、`entities`（含 `delta_vs_prev`）、`hourly_distribution`、`llm` |
| `sections` | 按类别分组的条目 id |
| `items[]` | `id`、`title`、`title_zh?`、`url`、`summary`、`summary_zh?`、`source{name,type,feed}`、`published_at`、`category`、`tags`、`entities`、`score`、`engagement?` |
| `sources[]` | 每个信源的抓取状态、抓取数、窗口内数、入选数、耗时、错误信息 |
| `integrity` | 去重数量、时间过滤规则、数据说明 |

## 自定义

信源、分类关键词、实体词表、时间窗口都在 `aidaily/config.py` 里。
