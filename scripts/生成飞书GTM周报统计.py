#!/usr/bin/env python3
"""从标准化 JSON 生成 GTM 周报统计底稿。

输入（stdin 或 --input）：JSON 数组，或 {"cases": [...]}。
每条记录建议包含：序号、问题标题、问题描述、登记日期、当前状态、优先级、
可验收日期、闭环日期、进展跟踪、客户/来源。
输出只包含确定性统计与候选清单，不负责创建飞书文档或画板。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


CLOSED_WORDS = ("已闭环", "已关闭", "已完成", "已解决", "关单")
ACCEPTED_WORDS = ("可验收", "待验收", "试点发布", "进入验证", "闭环验证")
HIGH_PRIORITY = "🔴较大影响"


def parse_date(value: Any, year: int) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # 飞书表格日期序列值，1899-12-30 为兼容基准。
        try:
            return date(1899, 12, 30) + timedelta(days=int(value))
        except (OverflowError, ValueError):
            return None
    text = str(value).strip()
    if not text or text.lower() in {"na", "n/a", "none", "null", "待定", "-"}:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    match = re.fullmatch(r"(\d{1,2})\s*(?:月|[./-])\s*(\d{1,2})(?:日)?", text)
    if match:
        try:
            return date(year, int(match.group(1)), int(match.group(2)))
        except ValueError:
            return None
    return None


def in_period(value: date | None, start: date, end: date) -> bool:
    return value is not None and start <= value <= end


def is_closed_status(status: str) -> bool:
    return any(word in status for word in CLOSED_WORDS)


def normalize_text(value: Any) -> str:
    text = re.sub(r"https?://\S+", "", str(value or "").lower())
    return re.sub(r"[\W_]+", "", text, flags=re.UNICODE)


def weekly_progress(text: Any, start: date, end: date) -> str:
    source = str(text or "").strip()
    if not source:
        return ""
    marker = re.compile(
        r"(?:【|\[)?(?:(?P<year>20\d{2})[年./-])?(?P<month>\d{1,2})[月./-](?P<day>\d{1,2})(?:日)?(?:】|\])?\s*[:：]?"
    )
    matches = list(marker.finditer(source))
    selected: list[str] = []
    for index, match in enumerate(matches):
        y = int(match.group("year") or start.year)
        try:
            current = date(y, int(match.group("month")), int(match.group("day")))
        except ValueError:
            continue
        if not in_period(current, start, end):
            continue
        finish = matches[index + 1].start() if index + 1 < len(matches) else len(source)
        fragment = source[match.start():finish].strip(" \n;；")
        if fragment:
            selected.append(fragment)
    return "；".join(selected)


def get(case: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in case:
            return case[name]
    return None


def calculate_health(case: dict[str, Any], today: date, year: int) -> str:
    description = str(get(case, "问题描述", "问题") or "").strip()
    status = str(get(case, "当前状态", "状态") or "").strip()
    priority = str(get(case, "优先级", "影响范围") or "").strip()
    accepted = parse_date(get(case, "可验收日期", "可验收时间"), year)
    closed = parse_date(get(case, "闭环日期", "闭环时间"), year)
    if closed or is_closed_status(status):
        return "🟣 已闭环"
    if not description or (priority == HIGH_PRIORITY and not accepted and not closed):
        return "⚪ 信息不完整"
    if accepted and today > accepted + timedelta(days=7):
        return "🔴 超时预警"
    if accepted and accepted - timedelta(days=7) <= today <= accepted + timedelta(days=7):
        return "🟡 临近到期"
    return "✅ 正常推进"


def analyze_case(case: dict[str, Any], start: date, end: date, today: date) -> dict[str, Any]:
    year = start.year
    status = str(get(case, "当前状态", "状态") or "").strip()
    priority = str(get(case, "优先级", "影响范围") or "").strip()
    title = str(get(case, "问题标题", "标题") or "").strip()
    description = str(get(case, "问题描述", "问题") or "").strip()
    registered = parse_date(get(case, "登记日期", "登记时间"), year)
    accepted = parse_date(get(case, "可验收日期", "可验收时间"), year)
    closed = parse_date(get(case, "闭环日期", "闭环时间"), year)
    progress = weekly_progress(get(case, "进展跟踪", "最新进展", "进展"), start, end)
    closed_state = is_closed_status(status)

    registered_in_period = in_period(registered, start, end)
    accepted_in_period = in_period(accepted, start, end) or (
        accepted is None and bool(progress) and any(word in progress for word in ACCEPTED_WORDS)
    )
    closed_in_period = in_period(closed, start, end) or (
        closed is None and bool(progress) and any(word in progress for word in CLOSED_WORDS)
    )

    anomalies: list[str] = []
    if closed_state and not closed:
        anomalies.append("已闭环但缺少闭环时间")
    if closed and not closed_state:
        anomalies.append("有闭环时间但状态不是闭环态")
    if registered and accepted and accepted < registered:
        anomalies.append("可验收时间早于登记时间")
    if registered and closed and closed < registered:
        anomalies.append("闭环时间早于登记时间")
    if accepted and closed and closed < accepted:
        anomalies.append("闭环时间早于可验收时间")
    if accepted and not (closed or closed_state) and today > accepted + timedelta(days=7):
        anomalies.append(f"超过可验收时间{(today - accepted).days}天仍未闭环")
    if priority == HIGH_PRIORITY and not accepted and not closed:
        anomalies.append("高优先级问题缺少可验收和闭环时间")
    if not description:
        anomalies.append("问题描述为空")
    if title and len(title) > 20:
        anomalies.append("问题标题超过20字")

    roadmap = None
    if priority == HIGH_PRIORITY and not (closed_state and not closed):
        if closed:
            roadmap = {"date": closed.isoformat(), "color": "#D9D9D9", "kind": "closed"}
        elif accepted:
            roadmap = {
                "date": accepted.isoformat(),
                "color": "#B7E1CD" if accepted <= today else "#CFE2F3",
                "kind": "accepted_due" if accepted <= today else "accepted_future",
            }

    return {
        **case,
        "问题标题": title,
        "健康度": calculate_health(case, today, year),
        "周期内进展": progress,
        "新增登记": registered_in_period,
        "新增可验收": accepted_in_period,
        "新增闭环": closed_in_period,
        "异常": anomalies,
        "路标": roadmap,
    }


def duplicate_groups(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    for i, left in enumerate(cases):
        for right in cases[i + 1:]:
            lt = normalize_text(left.get("问题标题"))
            rt = normalize_text(right.get("问题标题"))
            ld = normalize_text(get(left, "问题描述", "问题"))
            rd = normalize_text(get(right, "问题描述", "问题"))
            same_customer = normalize_text(get(left, "客户/来源", "客户", "来源")) == normalize_text(
                get(right, "客户/来源", "客户", "来源")
            )
            title_score = SequenceMatcher(None, lt, rt).ratio() if lt and rt else 0.0
            desc_score = SequenceMatcher(None, ld, rd).ratio() if ld and rd else 0.0
            reason = None
            if lt and lt == rt:
                reason = "标准化标题相同"
            elif same_customer and title_score >= 0.82:
                reason = f"同一来源且标题相似度{title_score:.0%}"
            elif desc_score >= 0.88:
                reason = f"问题描述相似度{desc_score:.0%}"
            if reason:
                pairs.append({
                    "序号A": get(left, "序号", "编号", "ID"),
                    "标题A": left.get("问题标题", ""),
                    "序号B": get(right, "序号", "编号", "ID"),
                    "标题B": right.get("问题标题", ""),
                    "依据": reason,
                })
    return pairs


def build_report(raw_cases: list[dict[str, Any]], start: date, end: date, today: date) -> dict[str, Any]:
    cases = [analyze_case(case, start, end, today) for case in raw_cases if isinstance(case, dict)]
    categories = {
        "新增登记": [case for case in cases if case["新增登记"]],
        "新增可验收": [case for case in cases if case["新增可验收"]],
        "新增闭环": [case for case in cases if case["新增闭环"]],
        "本周期有进展": [case for case in cases if case["周期内进展"]],
    }
    health = defaultdict(int)
    for case in cases:
        health[case["健康度"]] += 1
    roadmap = [case for case in cases if case["路标"]]
    roadmap.sort(key=lambda c: (c["路标"]["date"], str(get(c, "序号", "编号", "ID") or "")))
    anomalies = [
        {"序号": get(case, "序号", "编号", "ID"), "问题标题": case.get("问题标题", ""), "异常": case["异常"]}
        for case in cases if case["异常"]
    ]
    return {
        "周期": {"开始": start.isoformat(), "结束": end.isoformat(), "今天": today.isoformat()},
        "统计": {
            "整体Case": len(cases),
            **{name: len(items) for name, items in categories.items()},
            "健康度": dict(health),
            "异常问题": len(anomalies),
        },
        "清单": categories,
        "路标": roadmap,
        "异常": anomalies,
        "疑似重复": duplicate_groups(cases),
        "全部问题": cases,
    }


def default_period(today: date) -> tuple[date, date]:
    return today - timedelta(days=today.weekday()), today


def main() -> int:
    parser = argparse.ArgumentParser(description="生成飞书 GTM 周报确定性统计 JSON")
    parser.add_argument("--input", help="输入 JSON 文件；省略时读取 stdin")
    parser.add_argument("--output", help="输出 JSON 文件；省略时写 stdout")
    parser.add_argument("--period-start", help="周期开始 YYYY-MM-DD")
    parser.add_argument("--period-end", help="周期结束 YYYY-MM-DD")
    parser.add_argument("--today", help="用于健康度和路标颜色判断，默认系统当天")
    args = parser.parse_args()

    today = date.fromisoformat(args.today) if args.today else datetime.now(ZoneInfo("Asia/Shanghai")).date()
    if args.period_start or args.period_end:
        if not (args.period_start and args.period_end):
            parser.error("--period-start 和 --period-end 必须同时提供")
        start, end = date.fromisoformat(args.period_start), date.fromisoformat(args.period_end)
    else:
        start, end = default_period(today)
    if start > end:
        parser.error("周期开始日期不能晚于结束日期")

    text = Path(args.input).read_text(encoding="utf-8") if args.input else sys.stdin.read()
    payload = json.loads(text)
    raw_cases = payload.get("cases", []) if isinstance(payload, dict) else payload
    if not isinstance(raw_cases, list):
        raise SystemExit("输入必须是 JSON 数组或包含 cases 数组的对象")

    output = json.dumps(build_report(raw_cases, start, end, today), ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(output + "\n", encoding="utf-8")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
