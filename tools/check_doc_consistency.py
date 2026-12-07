#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查「当前状态类」文档里的数字是否互相一致，并与代码的真实值对得上。

为什么需要它：本项目已经两次在定稿里留过过期数字——
技术文档写「67 passed」而实际 82；改 161 时漏掉了一处 159。
这类错误机器一眼能查，人眼每次都要重扫一遍，且总会在截止日前漏掉。

检查三类：
  1. 「N 项单测」/「N passed」——所有文档必须同一个数；
  2. 「N 个接口」——必须等于 main.py 里的路由数；
  3. 「M 份培养方案」/「M 个专业」——必须等于 data/ 里的实际文件数。

**不检查** docs/开发日志.md 与 docs/prompts/：那里是历史记录，
「159 → 161」这种演进过程本来就该留着。

依赖: 仅标准库
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# 只查"当前状态"类文档；历史记录不查
DOCS = [
    REPO_ROOT / "README.md",
    REPO_ROOT / "CLAUDE.md",
    REPO_ROOT / "docs" / "技术文档.md",
    REPO_ROOT / "docs" / "作品介绍.md",
    REPO_ROOT / "docs" / "备赛手册.md",
]

PATTERNS = {
    "单测数": re.compile(r"(?:(\d+)\s*项单测|(\d+)\s*passed)"),
    "接口数": re.compile(r"(\d+)\s*个接口"),
    "培养方案份数": re.compile(r"(\d+)\s*份培养方案"),
}

# 前端单测数是另一个量，不能和后端混着比（「…（82 项单测）」曾被误判成后端不一致）
NOT_BACKEND = ("前端", "frontend", "vitest", "npm test")

# 描述历史数字的行要跳过：本项目会在文档里写「曾写 67 passed」「遗留的 9 个接口」，
# 那是在记录修复过程，不是声称当前状态。不跳过就会自指——
# 检查脚本抓到的是"关于它自己抓到了什么"的说明文字。
HISTORY_MARKERS = ("曾", "遗留", "修正前", "修复前", "之前", "历史", "旧值", "当时")


def collect(text: str) -> dict[str, list[int]]:
    found: dict[str, list[int]] = {}
    for label, pattern in PATTERNS.items():
        values = []
        for m in pattern.finditer(text):
            # 数字前后要看**整行**：既可能是「frontend/src/ …（82 项单测）」，
            # 也可能是「曾写 67 passed」这类历史叙述。
            start = text.rfind("\n", 0, m.start()) + 1
            end = text.find("\n", m.end())
            line = text[start:end if end != -1 else len(text)].lower()
            if label == "单测数" and any(k in line for k in NOT_BACKEND):
                continue
            if any(k in line for k in HISTORY_MARKERS):
                continue
            values.extend(int(g) for g in m.groups() if g)
        if values:
            found[label] = values
    return found


def main() -> int:
    problems: list[str] = []
    seen: dict[str, dict[int, list[str]]] = {}

    for doc in DOCS:
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        for label, values in collect(text).items():
            for v in values:
                seen.setdefault(label, {}).setdefault(v, []).append(doc.name)

    # 1. 同一指标在文档间必须唯一
    for label, by_value in seen.items():
        if len(by_value) > 1:
            detail = "；".join(
                f"{v}（{', '.join(sorted(set(files)))}）" for v, files in sorted(by_value.items())
            )
            problems.append(f"「{label}」在文档间不一致：{detail}")

    # 2. 接口数必须等于 main.py 的路由数
    main_py = REPO_ROOT / "backend" / "app" / "main.py"
    if main_py.is_file():
        routes = len(re.findall(r"^@app\.(?:get|post|put|delete|patch)\(",
                                main_py.read_text(encoding="utf-8"), re.M))
        claimed = seen.get("接口数", {})
        if routes and claimed and set(claimed) != {routes}:
            problems.append(
                f"「接口数」文档写 {sorted(claimed)}，但 main.py 里实际有 {routes} 个路由")

    # 3. 培养方案份数必须等于磁盘上的官方方案数
    prog_dir = REPO_ROOT / "data" / "programs"
    if prog_dir.is_dir():
        import json
        official = 0
        for f in prog_dir.glob("*.json"):
            try:
                if json.loads(f.read_text(encoding="utf-8")).get("data_status") == "official":
                    official += 1
            except Exception:
                problems.append(f"{f.name} 不是合法 JSON")
        claimed = seen.get("培养方案份数", {})
        if claimed and official and set(claimed) != {official}:
            problems.append(
                f"「培养方案份数」文档写 {sorted(claimed)}，但 data/programs 里有 {official} 份 official")

    print(f"[..] 已检查 {sum(1 for d in DOCS if d.is_file())} 份文档")
    for label, by_value in sorted(seen.items()):
        print(f"     {label}: {sorted(by_value)}")

    if problems:
        print(f"[×] 发现 {len(problems)} 处不一致：")
        for p in problems:
            print(f"      - {p}")
        return 1

    print("[√] 文档数字一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
