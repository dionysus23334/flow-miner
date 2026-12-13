"""全局配置：信源、分类规则、实体词表、路径。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "reports"
EXPORT_DIR = ROOT / "exports"
WEB_DIR = ROOT / "web"
LOG_DIR = ROOT / "logs"

TIMEZONE = "Asia/Shanghai"
UTC_OFFSET_HOURS = 8
WINDOW_HOURS = 24          # 报告覆盖的时间窗口
MIN_ITEMS = 12             # 窗口内条目过少时自动扩展到 FALLBACK_WINDOW_HOURS
FALLBACK_WINDOW_HOURS = 48
PER_SOURCE_CAP = 12        # 单一信源最多入选条目
RESEARCH_CAP = 8           # 论文类信源最多入选条目
USER_AGENT = "Mozilla/5.0 (Macintosh) AIDaily/1.0 (+local)"
SERVER_PORT = 8765
# 模型单价（元 / 百万 tokens）。填上后，生产流库和报告里就能算出真实的单次成本；留 None 则只显示 token 用量。
LLM_PRICE = {"input": None, "output": None}

# type: official 官方 / media 媒体 / research 研究 / community 社区
# filter: True 表示综合性信源，需命中 AI 关键词才入选
SOURCES = [
    {"name": "OpenAI", "url": "https://openai.com/news/rss.xml", "type": "official"},
    {"name": "Anthropic", "url": "https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_news.xml", "type": "official", "home": "https://www.anthropic.com/news"},
    {"name": "Google DeepMind", "url": "https://deepmind.google/blog/rss.xml", "type": "official"},
    {"name": "Google AI Blog", "url": "https://blog.google/technology/ai/rss/", "type": "official"},
    {"name": "Microsoft Research", "url": "https://www.microsoft.com/en-us/research/feed/", "type": "official", "filter": True},
    {"name": "NVIDIA Blog", "url": "https://blogs.nvidia.com/feed/", "type": "official", "filter": True},
    {"name": "AWS ML Blog", "url": "https://aws.amazon.com/blogs/machine-learning/feed/", "type": "official"},
    {"name": "Hugging Face", "url": "https://huggingface.co/blog/feed.xml", "type": "official"},
    {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/", "type": "media"},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "type": "media"},
    {"name": "MIT Tech Review", "url": "https://www.technologyreview.com/topic/artificial-intelligence/feed", "type": "media"},
    {"name": "Ars Technica AI", "url": "https://arstechnica.com/ai/feed/", "type": "media"},
    {"name": "Wired AI", "url": "https://www.wired.com/feed/tag/ai/latest/rss", "type": "media"},
    {"name": "MarkTechPost", "url": "https://www.marktechpost.com/feed/", "type": "media"},
    {"name": "量子位", "url": "https://www.qbitai.com/feed", "type": "media", "lang": "zh"},
    {"name": "Hacker News", "url": "https://hnrss.org/newest?q=AI+OR+LLM+OR+GPT+OR+Claude&points=50", "type": "community", "filter": True},
    {"name": "Simon Willison", "url": "https://simonwillison.net/atom/everything/", "type": "community", "filter": True},
    {"name": "arXiv cs.AI", "url": "https://rss.arxiv.org/rss/cs.AI", "type": "research"},
    # 面向「人们在做什么、缺什么」的信源：新品发布与开发者社区
    {"name": "Product Hunt", "url": "https://www.producthunt.com/feed", "type": "community", "filter": True},
    {"name": "Lobsters", "url": "https://lobste.rs/rss", "type": "community", "filter": True},
    {"name": "少数派", "url": "https://sspai.com/feed", "type": "media", "lang": "zh", "filter": True},
]

SOURCE_WEIGHT = {"official": 3.0, "media": 2.0, "community": 1.6, "research": 1.2}

# 分类：按顺序匹配，命中关键词最多者胜出
CATEGORIES = [
    ("model", "模型与发布", ["gpt", "claude", "gemini", "llama", "qwen", "deepseek", "mistral", "grok", "model", "release", "launch", "introduc", "benchmark", "reasoning", "multimodal", "模型", "发布", "大模型"]),
    ("product", "产品与应用", ["app", "feature", "agent", "assistant", "chatgpt", "copilot", "users", "rollout", "available", "integration", "workflow", "产品", "应用", "智能体", "上线"]),
    ("research", "研究前沿", ["paper", "arxiv", "research", "study", "dataset", "training", "method", "framework", "we propose", "算法", "论文", "研究"]),
    ("business", "融资与商业", ["raise", "funding", "valuation", "billion", "million", "acquire", "acquisition", "ipo", "revenue", "deal", "partnership", "investor", "startup", "融资", "估值", "收购", "营收", "投资"]),
    ("policy", "政策与安全", ["regulat", "law", "policy", "safety", "lawsuit", "court", "copyright", "ban", "government", "senate", "eu ", "ai act", "privacy", "security", "risk", "监管", "政策", "安全", "诉讼"]),
    ("compute", "算力与硬件", ["gpu", "chip", "nvidia", "tpu", "data center", "datacenter", "compute", "semiconductor", "hardware", "inference cost", "blackwell", "芯片", "算力", "数据中心"]),
    ("opensource", "开源与工具", ["open source", "open-source", "open weights", "github", "hugging face", "library", "sdk", "api", "tool", "开源", "工具"]),
]

AI_KEYWORDS = ["ai", "a.i.", "artificial intelligence", "machine learning", "llm", "gpt", "claude", "gemini",
               "openai", "anthropic", "deepmind", "neural", "agent", "chatbot", "generative", "transformer",
               "人工智能", "大模型", "智能体", "AI", "机器学习", "算力"]

ENTITIES = {
    "OpenAI": ["openai", "chatgpt", "gpt-", "sora"],
    "Anthropic": ["anthropic", "claude"],
    "Google": ["google", "gemini", "deepmind", "alphabet"],
    "Meta": ["meta ", "meta's", "llama", "facebook"],
    "Microsoft": ["microsoft", "copilot", "azure"],
    "NVIDIA": ["nvidia", "英伟达"],
    "Apple": ["apple", "siri", "苹果"],
    "Amazon": ["amazon", "aws", "alexa", "亚马逊"],
    "xAI": ["xai", "grok"],
    "Mistral": ["mistral"],
    "DeepSeek": ["deepseek", "深度求索"],
    "阿里巴巴": ["alibaba", "qwen", "阿里", "通义"],
    "字节跳动": ["bytedance", "doubao", "字节", "豆包"],
    "百度": ["baidu", "ernie", "百度", "文心"],
    "腾讯": ["tencent", "hunyuan", "腾讯", "混元"],
    "月之暗面": ["moonshot", "kimi", "月之暗面"],
    "智谱": ["zhipu", "glm", "智谱"],
    "Hugging Face": ["hugging face", "huggingface"],
    "Tesla": ["tesla", "特斯拉"],
    "AMD": [" amd ", "amd's"],
    "Perplexity": ["perplexity"],
}
