#!/usr/bin/env python3
"""AI 日报 命令行入口。

  python3 run.py fetch                 抓取并生成今日 JSON 报告
  python3 run.py fetch --no-llm        不调用模型（含需求跟踪里的判断）
  python3 run.py export [日期] [格式…]  导出 md/html/pdf/json（默认最新一期、全部格式）
  python3 run.py backup                把 data/ 整体备份到 ~/AIDailyBackups/（不含 .env）
  python3 run.py serve [--port 8765]   启动本地网站平台
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from aidaily import backup, config, demand_track, exporters, report, weekly  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="AI 日报")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--no-llm", action="store_true")
    f.add_argument("--export", action="store_true", help="生成后同时导出 md/html/pdf")
    e = sub.add_parser("export")
    e.add_argument("date", nargs="?")
    e.add_argument("formats", nargs="*", default=["json", "md", "html", "pdf"])
    sub.add_parser("track", help="只更新需求的持续跟踪")
    wp = sub.add_parser("weekly", help="生成本周周报（Markdown）；加 --month 生成最近 30 天的月报")
    wp.add_argument("--month", action="store_true", help="生成月报")
    sub.add_parser("backup", help="备份 data/ 目录")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=config.SERVER_PORT)
    args = ap.parse_args()

    if args.cmd == "fetch":
        r = report.build_report(use_llm=not args.no_llm)
        try:
            res = demand_track.run(use_llm=not args.no_llm)
            print(f"需求跟踪：{len(res)} 条（" + "、".join(f"{x['id']}{x.get('trend', '失败')}" for x in res) + "）")
        except Exception as exc:  # noqa: BLE001
            print(f"需求跟踪失败：{exc}")
        try:
            from datetime import datetime
            if datetime.now().weekday() == 6:  # 每周日顺带生成周报
                print("周报：", weekly.export())
            if datetime.now().day == 1:  # 每月 1 号顺带生成上个月的月报
                from datetime import timedelta
                print("月报：", weekly.export(datetime.now() - timedelta(days=1), "month"))
        except Exception as exc:  # noqa: BLE001
            print(f"周报生成失败：{exc}")
        try:
            print("数据备份：", backup.make())
        except Exception as exc:  # noqa: BLE001
            print(f"数据备份失败：{exc}")
        if args.export:
            for fmt in ("md", "html", "pdf"):
                try:
                    print("导出", exporters.export(r, fmt)[0])
                except Exception as exc:  # noqa: BLE001
                    print(f"导出 {fmt} 失败：{exc}")
    elif args.cmd == "backup":
        print(backup.make())
    elif args.cmd == "weekly":
        print("已生成", weekly.export(period="month" if args.month else "week"))
    elif args.cmd == "track":
        for x in demand_track.run(on_step=print):
            print(x)
    elif args.cmd == "export":
        date = args.date or (report.list_reports() or [{}])[0].get("date")
        r = report.load_report(date) if date else None
        if not r:
            sys.exit("没有找到报告，请先运行：python3 run.py fetch")
        for fmt in args.formats:
            print("导出", exporters.export(r, fmt)[0])
    elif args.cmd == "serve":
        from aidaily import server
        server.serve(args.port)


if __name__ == "__main__":
    main()
