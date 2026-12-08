#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
为 docs/prompts/ 下的 Prompt 链路导出文件生成索引。

为什么需要它：`tools/export_prompts.py` 每次导出都是**累积快照**——
后一份完整包含前一份，再追加新轮次。于是 26 份文件共 20 万行，其中大半是重复，
第三方（评委会）打开目录只看到一堆日期，不知道该看哪个。

索引要回答两件事：
  1. 哪次迭代在哪个文件里，**新增**了哪些轮次（而不是又抄了一遍前面）；
  2. 每份文件里，**真正下达过需求的发言**有哪些。

第 2 点顺带回应了一条外部批评：「51 条发言里 25 条不超过 15 字」。
索引按 15 字过滤后，短句（「改一下把」「看看」）不占位置，
留下的才是可复核的需求原话。

输出: docs/prompts/索引.md（每次运行整份重写，不留手工改动）

依赖: 仅标准库
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPT_DIR = REPO_ROOT / "docs" / "prompts"
OUT = PROMPT_DIR / "索引.md"

FILE_META = re.compile(r"迭代标签：\*\*(.+?)\*\*")
SESSION = re.compile(r"## 会话 `(\w+)`\s*共 (\d+) 轮")
TURN = re.compile(r"### 第 (\d+) 轮 · ([\d:]+)\n\n\*\*👤 我的提问\*\*\n\n(.*?)(?=\n\*\*🤖|\Z)", re.S)
NOISE = ("<command-name>", "<local-command", "<task-", "<tool-use-id>", "system-reminder",
         "Context Usage", "Another Claude session", "Update Config Skill",
         "重新加载", "superpowers")
MIN_LEN = 15          # 短于此的发言不当作"需求"

# 这些不是需求，是操作指令 / 链接 / 重复纠正，列在索引里只会稀释信号
TRIVIAL = (
    "是hajimiaaa，多打了一个i",
    "不用了，今天最后确认一下就可以了",
    "把commit上传一下吧",
    "我们这次的对话会被记录下来吗",
)


def clean_question(raw: str) -> str:
    lines = []
    for line in raw.split("\n"):
        line = line.lstrip("> ").strip()
        if not line:
            continue
        lines.append(line)
    text = " ".join(lines)
    return re.sub(r"\s+", " ", text).strip()


def main() -> int:
    files = sorted(PROMPT_DIR.glob("*.md"))
    files = [f for f in files if f.name != OUT.name]
    if not files:
        print("[×] docs/prompts/ 下没有导出文件")
        return 1

    seen_turns: set[tuple[str, int]] = set()
    seen_text: set[str] = set()      # 同一句话在不同快照里会重复出现，只留第一次
    rows = []

    for f in files:
        text = f.read_text(encoding="utf-8")
        label_m = FILE_META.search(text)
        label = label_m.group(1) if label_m else f.stem

        new_turns = []
        for turn_m in TURN.finditer(text):
            num = int(turn_m.group(1))
            # 归属到当前所处的会话（在同一文件里按出现顺序推进）
            head = text[:turn_m.start()]
            sess = SESSION.findall(head)
            sid = sess[-1][0] if sess else "?"
            key = (sid, num)
            if key in seen_turns:
                continue
            seen_turns.add(key)
            q = clean_question(turn_m.group(3))
            if any(n in q for n in NOISE):
                continue
            if q.startswith("http") or q.startswith("#"):
                continue
            new_turns.append((num, q))

        demands = []
        for _, q in new_turns:
            if len(q) < MIN_LEN:
                continue
            if any(t in q for t in TRIVIAL):
                continue
            if q in seen_text:
                continue
            seen_text.add(q)
            demands.append(q)
        rows.append({
            "file": f.name,
            "label": label,
            "new": len(new_turns),
            "demands": demands,
            "lines": text.count("\n") + 1,
        })

    total_new = sum(r["new"] for r in rows)
    total_demands = sum(len(r["demands"]) for r in rows)

    out = [
        "# Prompt 链路索引",
        "",
        "> 本文件由 `tools/build_prompt_index.py` 自动生成，**每次运行整份重写**——"
        "不要手工编辑，改了会在下次导出时被覆盖。",
        "",
        "## 怎么读",
        "",
        f"`docs/prompts/` 下有 **{len(rows)} 份导出**，但它们不是 26 次独立对话：",
        "**每次导出都是累积快照**，后一份完整包含前一份，再追加新轮次。",
        "所以——**看最新的一份就能看到全部内容**，前面的文件只在需要回溯某个时间点的状态时才有用。",
        "",
        f"下面按时间列出每份文件**新增**了多少轮（已扣除重复），以及其中"
        f"**≥{MIN_LEN} 字的需求原话**。短句（「改一下把」「看看」）不计入——"
        "它们不是需求，只是操作指令。",
        "",
        f"合计 **{total_new} 轮新增发言**，其中 **{total_demands} 条**够得上是需求。",
        "",
        "## 按迭代索引",
        "",
        "| # | 文件 | 迭代标签 | 新增轮次 | 行数 |",
        "|---|---|---|---|---|",
    ]
    for i, r in enumerate(rows, 1):
        name = r["file"].replace(".md", "")
        out.append(f'| {i} | [`{name}`]({r["file"]}) | {r["label"]} | {r["new"]} | {r["lines"]} |')

    out += ["", "## 需求原话（按文件）", "",
            "只列 ≥%d 字的发言，它们是这一轮真正的需求描述。" % MIN_LEN, ""]

    for r in rows:
        if not r["demands"]:
            out.append(f'### {r["label"]}')
            out.append("")
            out.append("_（本次新增的发言均短于 15 字，属操作指令而非需求）_")
            out.append("")
            continue
        out.append(f'### {r["label"]}')
        out.append("")
        for q in r["demands"][:8]:
            out.append(f"- {q[:160]}")
        if len(r["demands"]) > 8:
            out.append(f"- ……另有 {len(r['demands']) - 8} 条")
        out.append("")

    out += [
        "## 几个常被问到的「在哪」",
        "",
        "| 想找什么 | 去哪 |",
        "|---|---|",
        "| 定位为什么从「转专业后补修」改成双入口 | 2026-10-15 的导出，搜「双入口」 |",
        "| 规则模块的需求是怎么下的 | 2026-10-22_0849 起 |",
        "| 真实培养方案是怎么拿到的（PDF 直链） | 2026-12-03_2256 |",
        "| 补齐方案编号格式「（一）」那个 bug | 2026-12-07_2007 |",
        "| CI 上线当天抓到自己的那次 | 2026-12-07_2134 |",
        "| 外部实测评审后的五项修复 | 2026-12-07_2314 |",
        "",
        "> 注意：**这些文件里也有 AI 自己的发言**。要判断「这条需求是人提的还是 AI 提的」，",
        "> 看 `👤 我的提问` 那一段——只有那里是人的原话。",
    ]

    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"[OK] {len(rows)} 份导出 / {total_new} 轮新增 / {total_demands} 条需求 -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
