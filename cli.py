"""s3scope CLI — scan / status.

Usage:
    python cli.py scan <site-url> [--db data/governance.sqlite3] [--verbose]
    python cli.py status [--db data/governance.sqlite3]

scan   runs the two-phase permission-scope scan and writes the SQLite baseline.
status prints a read-only summary of the last scan and the stored scopes.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# Windows GBK consoles cannot print some Unicode; keep output ASCII-safe
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(errors="replace")

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scan.scanner import run_scan  # noqa: E402
from store.schema import connect, init_schema, schema_status  # noqa: E402

DEFAULT_DB = BASE_DIR / "data" / "governance.sqlite3"


def cmd_scan(args: argparse.Namespace) -> int:
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
    )
    stats = run_scan(args.site_url, args.db)

    print()
    print("=" * 60)
    print(f"站点        {stats['site_title']}")
    obj = stats["objects"]
    print(f"对象        {obj['total']} 个 "
          f"(站点 {obj['site']} / 库 {obj['library']} / 文件夹 {obj['folder']} / 文件 {obj['file']})")
    uniq = stats["unique_scopes"]
    print(f"独立作用域  {uniq['total']} 个 "
          f"(站点 {uniq['site']} / 库 {uniq['library']} / 文件夹 {uniq['folder']} / 文件 {uniq['file']})"
          f"  ← 例外权限")
    rate = stats['inheritance_rate']
    rate_text = f"{rate:.2f}".rstrip("0").rstrip(".") if rate < 100 else "99.99+"
    print(f"继承率      {rate_text}%"
          f"  ({stats['inherited_objects']} 个对象未读取权限)")
    perm_requests = stats.get("permission_requests", stats["permission_reads"])
    print(f"权限读取    {stats['permission_reads']} 项 "
          f"（{perm_requests} 次请求，仅独立作用域）")
    print(f"API 请求    {stats['requests']['total']} 次")
    stage = stats["stage_seconds"]
    print(f"阶段耗时    枚举 {stage['file_enumeration']}s / "
          f"权限 {stage['permissions']}s / "
          f"id映射 {stage['id_map']}s / "
          f"组 {stage['groups']}s / 其他 {stage['other']}s")
    grants = stats["grants"]
    print(f"授权        角色授权 {grants['role_assignment_rows']} 行 / "
          f"共享链接 {grants['sharing_link_rows']} 条 / "
          f"站点组 {grants['site_groups']} 组 {grants['group_members']} 成员")
    print(f"数据库      {stats['db_path']}")
    print(f"运行        {stats['run_id']}  状态 {stats['status']}  "
          f"耗时 {stats['duration_seconds']}s  错误 {stats['errors']}")
    print("=" * 60)
    return 0 if stats["status"] == "success" else 2


def cmd_status(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}（先运行 scan）")
        return 1
    conn = connect(db_path)
    init_schema(conn)
    try:
        status = schema_status(conn)
        last_run = conn.execute(
            "SELECT run_id, scan_mode, status, started_at, completed_at, stats_json, errors_json "
            "FROM scan_runs ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        print(f"数据库      {db_path}  (schema v{status['schema_version']})")
        if last_run:
            stats = json.loads(last_run["stats_json"] or "{}")
            print(f"最近运行    {last_run['run_id']}  {last_run['status']}  "
                  f"{last_run['started_at']} -> {last_run['completed_at']}")
            if stats:
                print(f"对象/作用域 {stats.get('objects', {}).get('total', '?')} / "
                      f"{stats.get('unique_scopes', {}).get('total', '?')}  "
                      f"(继承率 {stats.get('inheritance_rate', '?')}%)")
                print(f"API 请求    {stats.get('requests', {}).get('total', '?')} 次 "
                      f"(权限读取 {stats.get('permission_reads', '?')} 次)")
            errors = json.loads(last_run["errors_json"] or "[]")
            for error in errors[:5]:
                print(f"  [错误] {error.get('stage')}: {error.get('target')} — {error.get('error')}")
        print(f"存储        作用域 {status['tables']['permission_scopes']} / "
              f"对象 {status['tables']['objects']} / "
              f"角色授权 {status['tables']['role_assignments']} / "
              f"共享链接 {status['tables']['sharing_links']} / "
              f"主体 {status['tables']['principals']} / "
              f"站点组 {status['tables']['site_groups']}")
        top_scopes = conn.execute(
            "SELECT scope_id, scope_type, root_path, inheriting_count FROM permission_scopes "
            "ORDER BY inheriting_count DESC LIMIT 10"
        ).fetchall()
        if top_scopes:
            print("最大作用域 (inheriting_count):")
            for row in top_scopes:
                print(f"  {row['scope_type']:<8}{row['inheriting_count']:>6}  {row['root_path']}")
        return 0
    finally:
        conn.close()


def cmd_dump(args: argparse.Namespace) -> int:
    """Print the database as compact, paste-able text."""
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}（先运行 scan）")
        return 1
    conn = connect(db_path)
    init_schema(conn)
    try:
        run = conn.execute(
            "SELECT run_id, status, started_at, completed_at, stats_json FROM scan_runs "
            "ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        if not run:
            print("(no runs)")
            return 0
        stats = json.loads(run["stats_json"] or "{}")
        summary_keys = ("objects", "unique_scopes", "inheritance_rate",
                        "permission_reads", "requests", "grants")
        summary = json.dumps({k: stats.get(k) for k in summary_keys},
                             ensure_ascii=False)
        print(f"RUN {run['run_id']} {run['status']} {run['started_at']} -> {run['completed_at']}")
        print(f"STATS {summary}")

        scopes = conn.execute(
            "SELECT scope_id, scope_type, root_path, inheriting_count, status "
            "FROM permission_scopes ORDER BY scope_type, inheriting_count DESC"
        ).fetchall()
        print(f"\nSCOPES ({len(scopes)})")
        for s in scopes[: args.limit]:
            print(f"  [{s['scope_type']:<7}] {s['root_path']}  "
                  f"inheriting={s['inheriting_count']}  {s['scope_id']}")

        grants = conn.execute(
            "SELECT ra.roles, ps.scope_type, ps.root_path, p.principal_type, "
            "p.email, p.display_name, p.login_name, p.principal_key "
            "FROM role_assignments ra "
            "JOIN permission_scopes ps ON ps.scope_id = ra.scope_id "
            "LEFT JOIN principals p ON p.principal_key = ra.principal_key "
            "ORDER BY ps.scope_type, ps.root_path, p.email"
        ).fetchall()
        print(f"\nGRANTS ({len(grants)})")
        for g in grants[: args.limit]:
            who = (g["email"] or g["display_name"] or g["login_name"]
                   or g["principal_key"] or "?")
            print(f"  [{g['scope_type']:<7}] {g['root_path']}  "
                  f"{who} ({g['principal_type']})  {g['roles']}")

        links = conn.execute(
            "SELECT sl.link_type, sl.link_scope, sl.recipient_count, sl.owner_email, "
            "sl.web_url, sl.expiration, ps.scope_type, ps.root_path "
            "FROM sharing_links sl "
            "JOIN permission_scopes ps ON ps.scope_id = sl.scope_id "
            "ORDER BY ps.root_path"
        ).fetchall()
        print(f"\nLINKS ({len(links)})")
        for l in links[: args.limit]:
            web = str(l["web_url"] or "")[:60]
            print(f"  [{l['scope_type']:<7}] {l['root_path']}  "
                  f"{l['link_type']}/{l['link_scope']}  recipients={l['recipient_count']}  "
                  f"owner={l['owner_email']}  {web}")

        groups = conn.execute(
            "SELECT group_id, group_name FROM site_groups ORDER BY group_id"
        ).fetchall()
        print(f"\nGROUPS ({len(groups)})")
        for grp in groups:
            members = conn.execute(
                "SELECT member_email, member_name, member_login FROM site_group_members "
                "WHERE group_id = ? ORDER BY member_email",
                (grp["group_id"],),
            ).fetchall()
            shown = ", ".join(
                m["member_email"] or m["member_name"] or m["member_login"] or "?"
                for m in members[: args.limit]
            )
            suffix = f" ... (+{len(members) - args.limit})" if len(members) > args.limit else ""
            print(f"  {grp['group_name']} ({grp['group_id']}): {shown}{suffix}")
        return 0
    finally:
        conn.close()


def cmd_query(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}（先运行 scan）")
        return 1
    conn = connect(db_path)
    init_schema(conn)
    try:
        from query.offboarding import query_grants, remediation_hints, via_group_summary

        report = query_grants(conn, args.email)
        hints = remediation_hints(report)
        via = via_group_summary(report)

        print("=" * 64)
        print(f"查询        {report['email']}")
        print(f"直接授权    {len(report['direct_grants'])} 处")
        for g in report["direct_grants"]:
            print(f"  [{g['scope_type']:<7}] {g['root_path']}  {g['roles']}")

        print(f"站点组成员  {len(report['site_group_memberships'])} 个")
        for m in report["site_group_memberships"]:
            flag = " [系统组]" if m["is_system"] else (" [默认组]" if m["is_default_group"] else "")
            print(f"  {m['group_name']} ({m['group_id']}){flag}")

        print(f"共享链接    {len(report['sharing_links'])} 处")
        for l in report["sharing_links"]:
            role_bits = []
            if l["is_recipient"]:
                role_bits.append("收件人" + ("(多人)" if l["multi_recipient"] else "(唯一)"))
            if l["is_owner"]:
                role_bits.append("创建者")
            print(f"  [{l['scope_type']:<7}] {l['root_path']}  "
                  f"{l['link_type']}/{l['link_scope']}  {'/'.join(role_bits)}")

        if report["m365_group_memberships"]:
            print(f"M365 组     {len(report['m365_group_memberships'])} 个（建议人工处理）")
            for m in report["m365_group_memberships"]:
                print(f"  {m['group_name'] or m['group_key']}")

        print(f"通过组访问  {len(report['via_group_access'])} 个作用域（来自 {len(via)} 个组）")
        for row in via[:10]:
            print(f"  {row['group']} -> {row['roles']} 于 {row['scope_count']} 个作用域"
                  f"（覆盖 {row['inheriting_objects']} 个对象）")

        print(f"\n清除建议（M3 预览，共 {len(hints)} 项）")
        for i, h in enumerate(hints, 1):
            target = h.get("scope_path") or h.get("group") or h.get("link") or ""
            note = f"  {h.get('note') or h.get('roles') or ''}" if (h.get("note") or h.get("roles")) else ""
            print(f"  {i:>2}. {h['action']:<32} {target}{note}")
        print("=" * 64)

        if args.json:
            payload = {**report, "remediation_hints": hints,
                       "via_group_summary": via}
            Path(args.json).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"JSON 已写入 {args.json}")
        return 0
    finally:
        conn.close()


def cmd_plan(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}（先运行 scan）")
        return 1
    conn = connect(db_path)
    init_schema(conn)
    try:
        from remediate.plan import build_plan

        plan = build_plan(conn, args.email)
    finally:
        conn.close()

    print("=" * 64)
    print(f"清除方案    {plan['target_email']}  ({plan['operation_id']})")
    print(f"数据源      扫描 {plan['source_run_id']}")
    print(f"操作        {plan['summary']['total']} 项，其中可自动执行 "
          f"{plan['summary']['executable']} 项（需写权限），"
          f"带手动链接 {plan['summary']['with_ui_links']} 项")
    for i, op in enumerate(plan["operations"], 1):
        target = (op.get("path") or op.get("group") or op.get("link")
                  or op.get("principal_email") or "")
        method = op.get("method", "-")
        extra = op.get("note") or op.get("roles") or ""
        print(f"  {i:>3}. {op['op']:<34} [{method:<6}] {target} {extra}")
        links = op.get("ui_links") or {}
        if links.get("permission_page"):
            print(f"        手动入口: {links['permission_page']}")
        elif links.get("group_page"):
            print(f"        手动入口: {links['group_page']}")
        elif links.get("item_url"):
            print(f"        手动入口: {links['item_url']}")
    print("=" * 64)
    print("提示: 无写权限时，按『手动入口』链接在浏览器执行；完成后运行 verify 验证零残留")

    # ---- action guide: the one-glance section ---------------------------
    actionable = [op for op in plan["operations"]
                  if op["op"] not in ("skip_system_group", "skip_m365_group_manual",
                                       "review_link_owner")]
    if actionable:
        print()
        print("#" * 64)
        print(f"[行动指南] 目标: {plan['target_email']}")
        print("#" * 64)
        print("按顺序打开下面的链接，每页内找到该成员的授权并移除:")
        print()
        for i, op in enumerate(actionable, 1):
            links = op.get("ui_links") or {}
            best = (links.get("permission_page_filtered")
                    or links.get("permission_page")
                    or links.get("group_page") or links.get("item_url"))
            filtered = "已按人员过滤" if links.get("permission_page_filtered") else "页面内搜索邮箱"
            note = op.get("note") or ""
            print(f"  [{i}] {op.get('path') or op.get('group')}")
            print(f"      操作: 移除其 {op.get('roles') or '成员身份'}"
                  + (f" ({note})" if note else ""))
            print(f"      → {best}   ({filtered})")
            print()
        print("全部完成后执行:")
        print(f"  python cli.py verify {plan['target_email']} {plan.get('site_url', '')}")
        print("  python cli.py snapshot diff --email " + plan["target_email"])
        print("#" * 64)

    out = Path(args.out) if args.out else Path("plans") / f"{plan['operation_id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"方案已写入 {out}")
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    plan_path = Path(args.plan_file)
    if not db_path.exists() or not plan_path.exists():
        print(f"缺少文件: {db_path} / {plan_path}")
        return 1
    plan = json.loads(plan_path.read_text(encoding="utf-8"))

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")
    conn = connect(db_path)
    init_schema(conn)
    try:
        from remediate.apply import execute_plan

        if not args.apply:
            print("=" * 64)
            print(f"预览（dry-run）  {plan['target_email']}  "
                  f"({plan['operation_id']}) — 不会执行任何写操作")
        else:
            print("=" * 64)
            print(f"正式执行        {plan['target_email']}  "
                  f"({plan['operation_id']})")
        summary = execute_plan(plan, conn, args.site_url,
                               apply_changes=args.apply)
        print("=" * 64)
        print(f"执行 {summary['executed']} 项: 成功 {summary['ok']} / "
              f"失败 {summary['failed']} / 跳过 {summary['skipped']}")
        for failure in summary["failed_details"]:
            print(f"  [失败] {failure['op']} {failure['target']}: {failure['error']}")
        if summary["failed"] == 0 and summary["ok"] > 0:
            print("下一步: python cli.py verify <email> 验证零残留")
        return 0 if summary["failed"] == 0 else 2
    finally:
        conn.close()


def cmd_verify(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}（先运行 scan）")
        return 1
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")
    conn = connect(db_path)
    init_schema(conn)
    try:
        site_url = args.site_url
        if not site_url:
            last_run = conn.execute(
                "SELECT site_url FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
            site_url = (last_run["site_url"] if last_run else "") or ""
        if not site_url:
            print("无法确定站点 URL（数据库无扫描记录，请显式传入）")
            return 1
        from remediate.verify import verify_user

        result = verify_user(site_url, str(db_path), args.email)
    finally:
        conn.close()
    print("=" * 64)
    print(f"验证        {result['email']}")
    print(f"清除前      {result['before']}")
    print(f"清除后      {result['after']}")
    print(f"复扫        {result['scan']['run_id']} ({result['scan']['status']}, "
          f"{result['scan']['requests']} 请求)")
    if result["residual"]:
        print("结论        仍有残留：")
        for item in result["after_details"]["direct_grants"]:
            print(f"  [直接授权] {item}")
        for item in result["after_details"]["group_memberships"]:
            print(f"  [组成员]   {item}")
        for item in result["after_details"]["links"]:
            print(f"  [链接]     {item}")
        print("=" * 64)
        return 2
    print("结论        零残留（直接授权 / 组成员 / 链接收件人全部清零）")
    print("=" * 64)
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    """create / list / diff — all logic lives in query.snapshot."""
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}（先运行 scan）")
        return 1
    conn = connect(db_path)
    init_schema(conn)
    try:
        from query.snapshot import create_snapshot, diff_snapshots, list_snapshots

        if args.action == "create":
            result = create_snapshot(conn, trigger=args.trigger)
            print(f"快照 #{result['snapshot_id']} 已创建  "
                  f"{result['created_at']}  数据源扫描 {result['source_run_id']}  "
                  f"{result['row_count']} 行 (触发: {result['trigger']})")
            return 0

        if args.action == "list":
            snapshots = list_snapshots(conn)
            if not snapshots:
                print("（尚无快照）")
                return 0
            for s in snapshots:
                print(f"#{s['snapshot_id']:<4}{s['created_at']}  "
                      f"扫描 {s['source_run_id']}  {s['row_count']} 行  触发: {s['trigger']}")
            return 0

        # diff
        result = diff_snapshots(conn, args.a, args.b, email=args.email)
        print(f"对比      #{result['a']['snapshot_id']} ({result['a']['created_at']}) "
              f"→ #{result['b']['snapshot_id']} ({result['b']['created_at']})")
        if result["email_filter"]:
            print(f"筛选      {result['email_filter']}")
        print(f"摘要      移除 {result['summary']['removed']} / "
              f"新增 {result['summary']['added']} / 变化 {result['summary']['changed']}")
        for r in result["removed"]:
            who = r["principal_email"] or r["principal_key"]
            print(f"  [移除] {r['grant_kind']:<16}{r['object_path']}  {who}  {r['roles'] or ''}")
        for r in result["added"]:
            who = r["principal_email"] or r["principal_key"]
            print(f"  [新增] {r['grant_kind']:<16}{r['object_path']}  {who}  {r['roles'] or ''}")
        for c in result["changed"]:
            b, a = c["before"], c["after"]
            print(f"  [变化] {b['grant_kind']:<16}{b['object_path']}  "
                  f"{b['principal_key']}  {b['roles']} → {a['roles']}")
        return 0
    except ValueError as error:
        print(str(error))
        return 1
    finally:
        conn.close()


def cmd_prune(args: argparse.Namespace) -> int:
    """Maintenance: prune snapshots and stale rows (history stays in snapshots)."""
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}")
        return 1
    conn = connect(db_path)
    init_schema(conn)
    try:
        from store.maintenance import prune_snapshots, prune_stale

        result = prune_snapshots(conn, keep=args.keep_snapshots)
        print(f"快照清理    移除 {result['removed_snapshots']} 个，"
              f"保留 {result['remaining_snapshots']} 个（保留最近 {args.keep_snapshots} 个）")
        if not args.snapshots_only:
            stale = prune_stale(conn)
            print(f"陈旧行清理  删除 {stale['total']} 行"
                  f"（非最新扫描的对象/授权/链接/组，历史已在快照中）")
            for table, count in stale["removed"].items():
                if count:
                    print(f"  {table:<24}{count}")
        return 0
    except ValueError as error:
        print(str(error))
        return 1
    finally:
        conn.close()


def cmd_zone(args: argparse.Namespace) -> int:
    """v20.0 — whitelist zones: add/list/allow/import/check/findings/report."""
    db_path = Path(args.db)
    conn = connect(db_path)
    init_schema(conn)
    action = args.action
    try:
        from compliance.engine import (check_all_zones, check_zone,
                                       compliance_report, list_findings)
        from compliance.zones import (add_allow_entry, create_zone,
                                      import_current_state, list_allowlist,
                                      list_zones)

        if action == "add":
            site_row = conn.execute(
                "SELECT site_id, site_url FROM scan_runs WHERE scan_mode = 'scope_full' "
                "ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()
            if site_row is None:
                print("数据库中无扫描记录，请先 scan")
                return 1
            zone = create_zone(conn, site_row["site_id"], args.name, args.path,
                               link_policy=args.link_policy,
                               max_role=args.max_role,
                               description=args.desc)
            print(f"已创建白名单区域 #{zone['zone_id']}  {zone['name']}")
            print(f"  站点      {site_row['site_url']}")
            print(f"  目录      {zone['folder_path']}")
            print(f"  链接政策  {zone['link_policy']}   权限上限  {zone['max_role']}")
            print(f"  下一步    导入当前权限作初始名单: "
                  f"python cli.py zone import --zone {zone['zone_id']}")
            return 0

        if action == "list":
            zones = list_zones(conn)
            if not zones:
                print("暂无白名单区域。创建: python cli.py zone add --name X --path /sites/.../folder")
                return 0
            for z in zones:
                state = "启用" if z["enabled"] else "停用"
                print(f"#{z['zone_id']:<3}{z['name']:<24}{state}  "
                      f"路径 {z['folder_path']}")
                print(f"     政策 {z['link_policy']} / 上限 {z['max_role']} / "
                      f"名单 {z['allowlist_count']} 项  "
                      f"开放违规 {z['open_findings']}（高危 {z['open_severe']}）  "
                      f"最近核查 {z['last_checked_at'] or '从未'}")
            return 0

        if action == "allow":
            entry = add_allow_entry(conn, args.zone, args.email, "user",
                                    email=args.email,
                                    max_role=args.role,
                                    note=args.note or "CLI 手工添加")
            print(f"已加入白名单 #{entry['entry_id']}: {entry['principal_key']} "
                  f"（上限 {entry['max_role'] or '区域默认'}）")
            return 0

        if action == "allow-list":
            for e in list_allowlist(conn, args.zone):
                print(f"#{e['entry_id']:<4}{e['principal_type']:<10}"
                      f"{e['principal_key']:<40}上限 {e['max_role'] or '默认'}  "
                      f"{e['note'] or ''}")
            return 0

        if action == "import":
            result = import_current_state(conn, args.zone)
            print(f"已导入当前权限为初始白名单：新增 {result['added']} 项，"
                  f"跳过 {result['skipped']} 项（系统主体/重复），"
                  f"覆盖作用域 {result['scopes']} 个")
            return 0

        if action == "check":
            mode = "live" if args.live else "baseline"
            if args.zone:
                report = check_zone(conn, args.zone, mode=mode)
                reports = [report]
            else:
                reports = check_all_zones(conn, mode=mode)
            for r in reports:
                if "error" in r:
                    print(f"#{r['zone_id']:<3}核查失败：{r['error']}")
                    continue
                print(f"#{r['zone_id']:<3}{r['zone_name']}  "
                      f"[{r['check_mode']}] 作用域 {r['scopes_checked']} / "
                      f"对象 {r['objects_in_zone']}  "
                      f"违规 {r['findings_count']}  {r['by_severity']}")
                for note in r.get("live_notes") or []:
                    print(f"     注意：{note}")
                for f in r.get("findings") or []:
                    who = f["principal_email"] or f["principal_key"] or \
                          f["link_id"] or ""
                    print(f"     [{f['severity']:<8}] {f['finding_type']:<18}"
                          f"{who:<40}{f['roles'] or ''}  @{f['object_path']}")
            return 0

        if action == "findings":
            findings = list_findings(
                conn, zone_id=args.zone,
                status=None if args.all else "open")
            if not findings:
                print("无违规记录")
                return 0
            for f in findings:
                who = f["principal_email"] or f["principal_name"] or \
                      f["principal_key"] or f["link_id"] or "-"
                print(f"#{f['finding_id']:<4}[{f['severity']:<8}]"
                      f"{f['finding_type']:<18}{f['status']:<13}"
                      f"{who:<42}区域:{f['zone_name']}  @{f['object_path']}")
            return 0

        if action == "report":
            report = compliance_report(conn)
            if args.json:
                Path(args.json).write_text(
                    json.dumps(report, ensure_ascii=False, indent=2),
                    encoding="utf-8")
                print(f"报告已写入 {args.json}")
            summary = report["summary"]
            print(f"区域 {summary['zones_enabled']} 个（启用）  "
                  f"开放违规 {summary['open_findings']}  "
                  f"{summary['by_severity']}")
            return 0

        print(f"未知 action: {action}")
        return 1
    except ValueError as error:
        print(str(error))
        return 1
    finally:
        conn.close()


def cmd_db(args: argparse.Namespace) -> int:
    """v21.0 — read-friendly database views: list / export."""
    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在: {db_path}")
        return 1
    conn = connect(db_path)
    init_schema(conn)
    try:
        from store.schema import VIEWS

        if args.action == "views":
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            print(f"Schema v{version} ｜ 视图已固化到数据库，"
                  f"可用 DB Browser for SQLite 直接浏览\n")
            descriptions = {
                "v_latest_runs": "各站点最新全量扫描（内部基础视图）",
                "v_members": "成员清单（每站点每人：所在组、直接授权数）",
                "v_granted_folders": "单独授权的文件/文件夹（授权人数/链接数/覆盖数/白名单区域）",
                "v_grant_details": "授权明细（路径 × 主体 × 角色）",
                "v_groups": "站点组清单（含成员数）",
            }
            for name in VIEWS:
                count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                print(f"{name:<20}{count:>8} 行    {descriptions.get(name, '')}")
            return 0

        if args.action == "export":
            view = args.view
            if view not in VIEWS:
                print(f"未知视图: {view}（可选: {', '.join(VIEWS)}）")
                return 1
            import csv
            rows = conn.execute(f"SELECT * FROM {view}")
            columns = [d[0] for d in rows.description]
            out = Path(args.csv) if args.csv else BASE_DIR / "data" / f"{view}.csv"
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(columns)
                writer.writerows(rows.fetchall())
            print(f"已导出 {view} -> {out}（{out.stat().st_size} 字节，"
                  f"UTF-8 BOM，Excel 可直接打开）")
            return 0

        print(f"未知 action: {args.action}")
        return 1
    finally:
        conn.close()


def cmd_undo(args: argparse.Namespace) -> int:
    """v22.3 — 撤销一次已执行的清理操作（默认 dry-run，--apply 才写入）"""
    from remediate.apply import execute_plan
    from remediate.undo import build_undo_plan, undoable_operations

    if not args.list and not args.operation_id:
        print("需要 operation_id（或 --list 查看最近操作）")
        return 1
    if args.list:
        db_path = Path(args.db)
        if not db_path.exists():
            print(f"数据库不存在: {db_path}")
            return 1
        conn = connect(db_path); init_schema(conn)
        try:
            for o in undoable_operations(conn, limit=20):
                mark = "可撤销" if o["undoable"] else "不可撤销"
                print(f"{o['operation_id']:<44}{o['acted_at']:<21}{mark:<6}"
                      f"{o['actions']} 项动作  类型 {o['action_types']}")
            return 0
        finally:
            conn.close()

    db_path = Path(args.db)
    conn = connect(db_path); init_schema(conn)
    try:
        plan = build_undo_plan(conn, args.operation_id)
        print(f"撤销方案 {plan['operation_id']}（针对 {args.operation_id}）")
        for i, op in enumerate(plan["operations"], 1):
            print(f"  {i:>3}. [{op.get('method','—'):<7}] {op['op']:<28} {op.get('path') or op.get('group') or ''}")
        for m in plan["skipped"]:
            print(f"  [人工] {m['action_type']}: {m['reason']}")
        if not plan["operations"]:
            print("没有可自动撤销的项——全部需人工处理")
            return 1
        site_row = conn.execute(
            "SELECT site_url FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
        ).fetchone()
        site_url = (site_row["site_url"] if site_row else "") or ""
        if not site_url:
            print("无法确定站点 URL")
            return 1
        summary = execute_plan(plan, conn, site_url, apply_changes=args.apply)
        if not args.apply:
            print("以上为预览（未写任何数据）。加 --apply 才真正执行撤销。")
        else:
            print(f"撤销完成：成功 {summary['ok']} / 失败 {summary['failed']}（已入审计）")
        return 0
    except ValueError as error:
        print(str(error))
        return 1
    finally:
        conn.close()


def cmd_notify(args: argparse.Namespace) -> int:
    """推送高危（critical / high）open 违规至 Teams Webhook 或 SMTP 邮件。"""
    from core.notify import notify_high_risk

    db_path = Path(args.db)
    if args.test:
        res = notify_high_risk(None, site_url=args.site_url, test_mode=True)
    else:
        if not db_path.exists():
            print(f"数据库不存在: {db_path}")
            return 1
        conn = connect(db_path)
        init_schema(conn)
        try:
            site_url = args.site_url
            if not site_url:
                row = conn.execute(
                    "SELECT site_url FROM scan_runs WHERE scan_mode = 'scope_full' "
                    "ORDER BY started_at DESC, rowid DESC LIMIT 1"
                ).fetchone()
                site_url = (row["site_url"] if row else "") or None
            res = notify_high_risk(
                conn,
                site_url=site_url,
                zone_id=args.zone,
                only_new=bool(args.only_new),
            )
        finally:
            conn.close()

    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res.get("sent"):
        return 0
    if res.get("reason") in ("no_high_risk_findings", "no_channels_configured"):
        return 0
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="s3scope", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    scan_parser = sub.add_parser("scan", help="两阶段作用域扫描 -> SQLite 底账")
    scan_parser.add_argument("site_url", help="https://<tenant>.sharepoint.com/sites/<site>")
    scan_parser.add_argument("--db", default=str(DEFAULT_DB))
    scan_parser.add_argument("--verbose", action="store_true")
    scan_parser.set_defaults(func=cmd_scan)

    status_parser = sub.add_parser("status", help="数据库只读概况")
    status_parser.add_argument("--db", default=str(DEFAULT_DB))
    status_parser.set_defaults(func=cmd_status)

    dump_parser = sub.add_parser(
        "dump", help="数据库内容转文本（可直接粘贴分享/推送）")
    dump_parser.add_argument("--db", default=str(DEFAULT_DB))
    dump_parser.add_argument("--limit", type=int, default=100,
                             help="每节最多输出行数（默认 100）")
    dump_parser.set_defaults(func=cmd_dump)

    query_parser = sub.add_parser("query", help="邮箱 -> 完整授权清单（离线）")
    query_parser.add_argument("email")
    query_parser.add_argument("--db", default=str(DEFAULT_DB))
    query_parser.add_argument("--json", default=None, help="可选：同时写入 JSON 文件")
    query_parser.set_defaults(func=cmd_query)

    plan_parser = sub.add_parser("plan", help="邮箱 -> 清除方案（dry-run 源，离线）")
    plan_parser.add_argument("email")
    plan_parser.add_argument("--db", default=str(DEFAULT_DB))
    plan_parser.add_argument("--out", default=None, help="方案 JSON 输出路径")
    plan_parser.set_defaults(func=cmd_plan)

    apply_parser = sub.add_parser("apply", help="执行清除方案（默认 dry-run，--apply 才写入）")
    apply_parser.add_argument("plan_file", help="plan 生成的 JSON 文件")
    apply_parser.add_argument("site_url", help="https://<tenant>.sharepoint.com/sites/<site>")
    apply_parser.add_argument("--db", default=str(DEFAULT_DB))
    apply_parser.add_argument("--apply", action="store_true",
                              help="真正执行写操作（默认仅预览）")
    apply_parser.set_defaults(func=cmd_apply)

    verify_parser = sub.add_parser("verify", help="清除后复扫 + 零残留验证")
    verify_parser.add_argument("email")
    verify_parser.add_argument("site_url")
    verify_parser.add_argument("--db", default=str(DEFAULT_DB))
    verify_parser.set_defaults(func=cmd_verify)

    snapshot_parser = sub.add_parser("snapshot", help="权限状态快照：create / list / diff")
    snapshot_parser.add_argument("action", choices=["create", "list", "diff"])
    snapshot_parser.add_argument("--db", default=str(DEFAULT_DB))
    snapshot_parser.add_argument("--trigger", default="manual",
                                 help="create 时的触发说明（如 '清理 xuguifang 前'）")
    snapshot_parser.add_argument("--a", type=int, default=None, help="diff 基准快照 ID")
    snapshot_parser.add_argument("--b", type=int, default=None, help="diff 目标快照 ID")
    snapshot_parser.add_argument("--email", default=None, help="diff 时按邮箱筛选")
    snapshot_parser.set_defaults(func=cmd_snapshot)

    prune_parser = sub.add_parser("prune", help="维护：清理旧快照与已删除对象的残留行")
    prune_parser.add_argument("--db", default=str(DEFAULT_DB))
    prune_parser.add_argument("--keep-snapshots", type=int, default=10,
                              help="保留最近 N 个快照（默认 10）")
    prune_parser.add_argument("--snapshots-only", action="store_true",
                              help="只清理快照，不动陈旧行")
    prune_parser.set_defaults(func=cmd_prune)

    zone_parser = sub.add_parser(
        "zone", help="v20.0 白名单合规：add/list/allow/allow-list/import/check/findings/report")
    zone_parser.add_argument("action",
                             choices=["add", "list", "allow", "allow-list",
                                      "import", "check", "findings", "report"])
    zone_parser.add_argument("--db", default=str(DEFAULT_DB))
    zone_parser.add_argument("--name", default=None, help="add：区域名称")
    zone_parser.add_argument("--path", default=None,
                             help="add：受保护目录（服务端相对路径，如 /sites/TS/Docs/Confidential）")
    zone_parser.add_argument("--desc", default=None, help="add：描述")
    zone_parser.add_argument("--link-policy", default="people",
                             choices=["none", "people", "any"],
                             help="add：链接政策（默认 people）")
    zone_parser.add_argument("--max-role", default="write",
                             choices=["read", "write", "owner"],
                             help="add/allow：权限上限（默认 write）")
    zone_parser.add_argument("--zone", type=int, default=None,
                             help="allow/allow-list/import/check/findings：区域 ID")
    zone_parser.add_argument("--email", default=None,
                             help="allow：加入白名单的邮箱")
    zone_parser.add_argument("--role", default=None, choices=["read", "write", "owner"],
                             help="allow：该主体的权限上限（缺省用区域默认）")
    zone_parser.add_argument("--note", default=None, help="allow：备注")
    zone_parser.add_argument("--live", action="store_true",
                             help="check：实时定向核查（调用 Graph，秒级）")
    zone_parser.add_argument("--all", action="store_true",
                             help="findings：包含全部状态（默认只看 open）")
    zone_parser.add_argument("--json", default=None, help="report：同时写出 JSON 文件")
    zone_parser.set_defaults(func=cmd_zone)

    undo_parser = sub.add_parser(
        "undo", help="v22.3 撤销一次已执行的清理操作（默认 dry-run，--apply 才写入）")
    undo_parser.add_argument("operation_id", nargs="?", default=None,
                             help="要撤销的 operation_id（配合 --list 可省略）")
    undo_parser.add_argument("--list", action="store_true", help="列出最近可撤销的操作")
    undo_parser.add_argument("--db", default=str(DEFAULT_DB))
    undo_parser.add_argument("--apply", action="store_true",
                             help="真正执行撤销（默认仅预览）")
    undo_parser.set_defaults(func=cmd_undo)

    db_parser = sub.add_parser(
        "db", help="v21.0 清晰数据库：views（视图清单）/ export（视图导出 CSV）")
    db_parser.add_argument("action", choices=["views", "export"])
    db_parser.add_argument("--db", default=str(DEFAULT_DB))
    db_parser.add_argument("--view", default="v_members",
                           help="export：要导出的视图名（默认 v_members）")
    db_parser.add_argument("--csv", default=None,
                           help="export：输出 CSV 路径（默认 data/<视图名>.csv）")
    db_parser.set_defaults(func=cmd_db)

    notify_parser = sub.add_parser(
        "notify", help="推送高危合规违规告警（Teams Webhook / SMTP 邮件）")
    notify_parser.add_argument("--db", default=str(DEFAULT_DB))
    notify_parser.add_argument("--zone", type=int, default=None, help="仅筛选指定保护区 ID")
    notify_parser.add_argument("--site-url", default=None, help="消息中附带的站点 URL")
    notify_parser.add_argument("--only-new", action="store_true",
                               help="仅推送首次发现（times_seen = 1）的违规")
    notify_parser.add_argument("--test", action="store_true", help="发送连通性测试消息")
    notify_parser.set_defaults(func=cmd_notify)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
