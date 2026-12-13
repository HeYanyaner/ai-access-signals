"""命令行入口。

  python cli.py init                         # 建库，导入 300 个网站与 AI 爬虫名单
  python cli.py collect [--limit N] [--category 新闻] [--no-wayback] [--no-live]
  python cli.py analyze                      # 从原始文件重新解析 + 规则分类（离线、可复现）
  python cli.py classify [--limit N]         # 用 Claude 解读不规范写法并分类
  python cli.py probe [--limit N]            # 实际访问测试：以不同爬虫身份请求首页，看服务器是否真的拦截
  python cli.py report                       # 打印统计与三个核心问题
  python cli.py verify                       # 校验原始文件哈希
  python cli.py delete --domain example.com  # 删除某网站的全部采集数据
"""
from __future__ import annotations

import argparse
import logging
import sys

import pandas as pd

from ai_signals import analysis, llm, pipeline, storage

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def main(argv=None):
    ap = argparse.ArgumentParser(description="中文网站 AI 爬虫信号测量")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    for name in ("collect", "analyze", "classify", "probe"):
        p = sub.add_parser(name)
        p.add_argument("--limit", type=int)
        p.add_argument("--category")
        p.add_argument("--domain", action="append", help="只处理指定域名，可重复")
        p.add_argument("--include-reserve", action="store_true", help="同时处理 39 个备选网站")
        p.add_argument("--skip-done", action="store_true", help="跳过已有数据的网站（断点续跑）")
        if name == "collect":
            p.add_argument("--no-wayback", action="store_true")
            p.add_argument("--no-live", action="store_true")
            p.add_argument("--ignore-robots-for-pages", action="store_true",
                           help="即使 robots 整站禁止也抓首页/用户协议（默认遵守）")
    sub.add_parser("report")
    sub.add_parser("verify")
    pd_ = sub.add_parser("delete")
    pd_.add_argument("--domain", action="append", required=True)
    pd_.add_argument("-y", "--yes", action="store_true", help="不再确认")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    with storage.connect() as con:
        if args.cmd == "init":
            pipeline.init_db(con)
            print("sites:", con.execute("SELECT COUNT(*) FROM sites WHERE core=1").fetchone()[0], "core,",
                  con.execute("SELECT COUNT(*) FROM sites").fetchone()[0], "total; crawlers:",
                  con.execute("SELECT COUNT(*) FROM crawlers").fetchone()[0])
            return
        if args.cmd == "report":
            report(con)
            return
        if args.cmd == "delete":
            for d in args.domain:
                if not args.yes and input(f"删除 {d} 的全部采集数据？[y/N] ").strip().lower() != "y":
                    continue
                print(d, storage.delete_site(con, d))
            return
        if args.cmd == "verify":
            bad = storage.verify_hashes(con)
            n = con.execute("SELECT COUNT(*) FROM raw_files WHERE path!=''").fetchone()[0]
            print(f"检查 {n} 个原始文件，问题 {len(bad)} 个")
            for b in bad[:50]:
                print(b)
            return

        if args.domain:
            domains = args.domain
        else:
            if not con.execute("SELECT 1 FROM sites LIMIT 1").fetchone():
                pipeline.init_db(con)
            domains = [r["domain"] for r in pipeline.load_sites(con, not args.include_reserve, args.category, None)]
        if args.skip_done:
            table = {"collect": "SELECT DISTINCT domain FROM raw_files",
                     "analyze": "SELECT DISTINCT domain FROM robots_analysis",
                     "classify": "SELECT DISTINCT domain FROM classifications WHERE method='claude'",
                     "probe": "SELECT domain FROM probe_summary"}[args.cmd]
            done = {r[0] for r in con.execute(table)}
            domains = [d for d in domains if d not in done]
        if args.limit:
            domains = domains[: args.limit]

        if args.cmd == "classify" and not llm.available():
            sys.exit("未检测到 Claude 凭证。请先运行 `ant auth login`，或设置 ANTHROPIC_API_KEY。")

        for i, d in enumerate(domains, 1):
            print(f"[{i}/{len(domains)}] {args.cmd} {d}", flush=True)
            if args.cmd == "collect":
                pipeline.collect_site(con, d, live=not args.no_live, wayback=not args.no_wayback,
                                      respect_robots=not args.ignore_robots_for_pages)
                pipeline.analyze_site(con, d)
            elif args.cmd == "probe":
                r = pipeline.probe_site(con, d)
                print("   ", r and {k: r[k] for k in ("conclusion", "ai_refused", "controls_refused", "undeclared")})
            elif args.cmd == "analyze":
                r = pipeline.analyze_site(con, d)
                print("   ", {k: v["category"] for k, v in r.items()})
            elif args.cmd == "classify":
                try:
                    r = pipeline.claude_classify_site(con, d)
                    print("   ", {k: v["category"] for k, v in r.items()})
                except llm.ClaudeUnavailable as e:
                    sys.exit(str(e))
                except RuntimeError as e:
                    print("    失败:", e)
            con.commit()


def report(con):
    df = analysis.final_labels(con)
    print("\n== 数据覆盖 ==\n", analysis.coverage(con))
    print("\n== 各时间点五类信号占比（%）==\n", analysis.category_share(df))
    print("\n== 当前各行业占比（%）==\n", analysis.industry_share(df))
    q1 = analysis.q1_when_ai_rules_rose(con)
    print("\n== Q1 针对 AI 爬虫的规则何时开始增加（有 robots 的网站中 %）==\n", q1["by_period"])
    print("\n首次点名 AI 爬虫的年份分布：\n", q1["first_year"])
    print("\n被点名禁止最多的 AI 爬虫：\n", q1["top_bots"].head(15) if len(q1["top_bots"]) else "无")
    print("\n== Q2 哪些行业最积极（点名禁止 AI 爬虫的网站 %）==\n", analysis.q2_most_active_industries(con))
    q3 = analysis.q3_new_signals(con)
    print(f"\n== Q3 新型信号（当前，n={q3.attrs.get('n')}）==\n", q3)
    pc, pm = analysis.probe_stats(con)
    if not pc.empty:
        print("\n== 实际访问测试：整体结论 ==\n", pc)
        print("\n== 实际访问测试：robots 声明 vs 服务器实际（AI 爬虫，次数）==\n", pm)
    ag = analysis.agreement(con)
    if not ag.empty:
        print("\n== 规则基线 vs Claude 一致性 ==\n", ag)


if __name__ == "__main__":
    main()
