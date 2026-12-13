"""F-004（小商家竞品价格变动日报）的成本测算。可重复运行：报价变了，改下面的常量再跑一遍。

价格来源（均为官方页面，抓取日期 2026-12-13，币种为页面上的 "$"，按美元处理）：
  - DeepSeek：https://api-docs.deepseek.com/quick_start/pricing
      deepseek-flash 缓存未命中 输入 $0.15 / 输出 $0.6（每百万 tokens，非高峰价；高峰价为 2 倍）
      deepseek-v4-pro 缓存未命中 输入 $0.66 / 输出 $1.98（非高峰价；高峰价为 2 倍）
      高峰时段：周一至周五 UTC 01:00–04:00、06:00–10:00。本测算一律按高峰价（保守）。
  - ScrapingBee：https://www.scrapingbee.com/pricing
      Hobby $19/月 75,000 积分；Freelance $49 250,000；Startup $99 1,000,000；Business $249 3,000,000
      带 JS 渲染的请求 5 积分；带高级代理 10 或 25 积分（页面没说明哪种情况是 10、哪种是 25，按 25 保守估算）
      积分当月有效、不结转
  - Hetzner（自建服务器）：https://www.hetzner.com/cloud/regular-performance/
      CPX22 2 vCPU / 4 GB / 80 GB，赫尔辛基 €16.99/月（不含增值税）；页面上各型号的「创建」按钮当时显示暂不可购，需自行确认
  - DataImpulse（代理）：https://dataimpulse.com/
      住宅代理 $1/GB（买满 1TB 为 $0.8/GB），数据中心代理 $0.5/GB；按量付费、无月费、流量不过期
下面标「假设」的数字没有来源，是可以被实测推翻的参数，已在输出里单独列出。
"""
USD_CNY = 7.2                      # 假设：汇率，未查证
PAGES_PER_SHOP_DAY = 15            # 来自生产流：5 个竞品 × 3 个商品页
DAYS = 30
RETRY = 1.2                        # 假设：失败重试放大 20%（生产流写了「失败重试 2 次」）
CLEAN_TOKENS = 3000                # 假设：程序先剥掉脚本样式、只留正文后，单页喂给模型的输入 tokens（原始 HTML 可达数万，不能直接喂）
EXTRACT_OUT = 200                  # 假设：单页抽取输出 tokens
BRIEF_IN, BRIEF_OUT = 2000, 800    # 假设：撰写简报的输入与输出 tokens / 天
QA_IN, QA_OUT = 4000, 600          # 假设：验收员核对的输入与输出 tokens / 天
FLASH = (0.15 * 2, 0.6 * 2)        # 高峰价 $/百万 tokens（输入, 输出）
PRO = (0.66 * 2, 1.98 * 2)
PLANS = [(19, 75_000), (49, 250_000), (99, 1_000_000), (249, 3_000_000)]
EUR_CNY = 7.9                      # 假设：欧元折人民币，未查证
SERVER_EUR = 16.99                 # Hetzner CPX22
SHOPS_PER_SERVER = 50              # 假设：单台 2 核 4 GB 机器每天抓取窗口内能处理的店数（每页约 20 秒、2 路并发、4 小时窗口，含重试，余量按一半留）
PAGE_MB = {"拦截图片字体": 1.5, "不拦截": 5.0}   # 假设：单页传输量
PROXY_USD_GB = {"无代理": 0.0, "数据中心代理": 0.5, "住宅代理": 1.0}
OPS_HOURS_FIXED = 4                # 假设：自建抓取的固定运维小时/月（浏览器升级、反爬对抗、告警处理），不随店数增长
BUILD_HOURS = 40                   # 假设：一次性搭建小时数（不计入月成本，单列回本期）
HUMAN_RATE = 40                    # 元/小时：沿用生产流自己的假设
HUMAN_HOURS = {"乐观": 0.5, "基准": 2, "悲观": 4}   # 假设：每家店每月的维护与抽检小时数（页面改版、误报复核）


def llm_month_usd():
    pages = PAGES_PER_SHOP_DAY * DAYS * RETRY
    extract = pages * (CLEAN_TOKENS * FLASH[0] + EXTRACT_OUT * FLASH[1]) / 1e6
    brief = DAYS * (BRIEF_IN * FLASH[0] + BRIEF_OUT * FLASH[1]) / 1e6
    qa = DAYS * (QA_IN * PRO[0] + QA_OUT * PRO[1]) / 1e6
    return extract, brief, qa


def fetch_month_usd(shops, credits_per_page):
    need = shops * PAGES_PER_SHOP_DAY * DAYS * RETRY * credits_per_page
    for price, credits in PLANS:
        if need <= credits:
            return price, need
    n = -(-need // 3_000_000)
    return 249 * n, need


def per_shop(shops, credits_per_page):
    e, b, q = llm_month_usd()
    plan, need = fetch_month_usd(shops, credits_per_page)
    return {"llm": (e + b + q) * USD_CNY, "fetch": plan / shops * USD_CNY, "plan": plan, "credits": need, "parts": (e, b, q)}


if __name__ == "__main__":
    e, b, q = llm_month_usd()
    print(f"模型（高峰价、含重试）：抽取 ${e:.2f} + 简报 ${b:.2f} + 验收 ${q:.2f} = ${e + b + q:.2f}/家/月 ≈ ¥{(e + b + q) * USD_CNY:.1f}")
    for name, cr in (("带 JS 渲染（5 积分/页）", 5), ("高级代理（25 积分/页）", 25)):
        print(f"\n抓取走 ScrapingBee，{name}：")
        print(f"{'店数':>5} {'套餐':>7} {'所需积分':>10} {'抓取/家/月':>11} {'机器合计/家/月':>14} {'/天':>7}")
        for n in (1, 5, 10, 30, 60):
            r = per_shop(n, cr)
            tot = r["llm"] + r["fetch"]
            print(f"{n:>5} {'$%d' % r['plan']:>7} {r['credits']:>10,.0f} {'¥%.1f' % r['fetch']:>11} {'¥%.1f' % tot:>14} {'¥%.2f' % (tot / DAYS):>7}")
    print("\n加上人工维护（¥%d/小时）后，每家每月的总成本与「保本价」（10 家、JS 渲染档）：" % HUMAN_RATE)
    r = per_shop(10, 5)
    machine = r["llm"] + r["fetch"]
    for k, h in HUMAN_HOURS.items():
        tot = machine + h * HUMAN_RATE
        print(f"  {k}（{h} 小时/家/月）：¥{tot:.0f}/月；毛利 50% 的报价 ≈ ¥{tot / 0.5:.0f}")


def selfhost(shops, proxy, mb, ops_hours=OPS_HOURS_FIXED):
    """自建抓取：服务器 + 代理流量 + 固定运维工时，摊到每家店每月。"""
    servers = -(-shops // SHOPS_PER_SERVER)
    server = servers * SERVER_EUR * EUR_CNY
    gb = PAGES_PER_SHOP_DAY * DAYS * RETRY * mb / 1024
    proxy_cost = gb * PROXY_USD_GB[proxy] * USD_CNY
    ops = ops_hours * HUMAN_RATE
    return (server + ops) / shops + proxy_cost, {"server": server / shops, "ops": ops / shops, "proxy": proxy_cost, "gb": gb}


def compare():
    e, b, q = llm_month_usd()
    llm = (e + b + q) * USD_CNY
    print("\n\n=== 自建 Playwright vs 外采 ScrapingBee：只比抓取这一项，每家店每月（元），不含模型 ¥%.1f 与门店侧人工 ===" % llm)
    print("外采列 = 官方套餐摊到每家店；自建列 = 服务器 + 代理流量 + 固定运维工时（%d 小时 × ¥%d）摊到每家店" % (OPS_HOURS_FIXED, HUMAN_RATE))
    print(f"{'店数':>5} | {'外采 JS渲染':>10} {'外采 高级代理':>12} | {'自建 无代理':>10} {'自建 数据中心':>12} {'自建 住宅':>9} {'自建 住宅(5MB)':>14}")
    for n in (1, 5, 10, 20, 30, 60, 100):
        ext5 = fetch_month_usd(n, 5)[0] / n * USD_CNY
        ext25 = fetch_month_usd(n, 25)[0] / n * USD_CNY
        c = [selfhost(n, "无代理", 1.5)[0], selfhost(n, "数据中心代理", 1.5)[0], selfhost(n, "住宅代理", 1.5)[0], selfhost(n, "住宅代理", 5.0)[0]]
        print(f"{n:>5} | {ext5:>10.1f} {ext25:>12.1f} | {c[0]:>10.1f} {c[1]:>12.1f} {c[2]:>9.1f} {c[3]:>14.1f}")
    print("\n交叉点（自建比外采便宜的最小店数，按自建=住宅代理 1.5MB）：")
    for name, cr in (("外采 JS 渲染 5 积分/页", 5), ("外采 高级代理 25 积分/页", 25)):
        for oh in (OPS_HOURS_FIXED, 0):
            hit = next((n for n in range(1, 301) if selfhost(n, "住宅代理", 1.5, oh)[0] < fetch_month_usd(n, cr)[0] / n * USD_CNY), None)
            print(f"  对 {name}，固定运维 {oh} 小时/月：" + (f"{hit} 家起自建更便宜" if hit else "300 家以内都是外采更便宜"))
    build = BUILD_HOURS * HUMAN_RATE
    ext_gain = fetch_month_usd(30, 25)[0] * USD_CNY - (selfhost(30, "住宅代理", 1.5)[0] * 30)
    print(f"\n一次性搭建 {BUILD_HOURS} 小时 ≈ ¥{build}。30 家、目标站需高级代理时，自建每月比外采省 ¥{ext_gain:.0f}" + (f"，约 {build / ext_gain:.1f} 个月回本。" if ext_gain > 0 else "（自建并不省钱，不存在回本）。"))


if __name__ == "__main__":
    compare()
