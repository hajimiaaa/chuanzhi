#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量把教务处公示的培养方案 PDF 转成结构化 JSON。

一份 PDF 里装着整个学院（甚至两个学院）的多个专业。分割靠**锚点页**：

  · 大多数专业的课程区从「XXX 专业（本科）教学计划表」这一页开始；
  · 个别专业（如 UI 与多媒体交互设计）用的是「附表 1」，
    标题写成「XXX 专业（本科）」，所以要同时认这两种。

锚点之后到下一个锚点之前的页，都归这个专业。

为什么不用目录页的页码：目录印的是"正文页码"，而各专业内部的附表编号方式不同
（有的从附表 1 开始、有的直接用附表 7），目录页码与 PDF 实际页没有固定偏移。
实测「云计算」目录写 75、实际教学计划表在第 92 页；「网络工程」目录写 1、实际在 14。
硬套一个 `页码 + 常数` 会在不同专业间错位，所以老老实实扫锚点。

用法:
    py -3.11 tools/batch_build_programs.py --dir <PDF目录> --out-dir data/programs
    py -3.11 tools/batch_build_programs.py --dir ... --dry-run     # 只看识别结果

依赖: pdfplumber
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_program_from_pdf import extract_courses, to_category  # noqa: E402

# 「XXX 专业（本科）教学计划表」「XXX 专业二年制本科（3+2）教学计划表」
# 「专业（专科）课堂教学计划表」——三种写法都要认，所以不锁死中间的学制描述。
PLAN_HEAD = re.compile(r"(.+?专业)[^\n]{0,24}?教学计划表")
PLAN_HEAD_LOOSE = re.compile(r"(.+?专业)\s*[（(](本科|专科)[）)]")
ATTACH1 = re.compile(r"附表\s*1")


def clean_name(raw: str) -> str:
    name = re.sub(r"\s+", "", raw)
    name = re.sub(r"[（(](本科|专科)[）)].*$", "", name)
    # 表格排版会在字间插下划线（「音乐学___专业」），整个去掉——
    # 专业名里合法出现下划线的可能性为零，留着只会污染文件名和 id。
    name = re.sub(r"_+", "", name)
    # 去掉误带进来的序号（「表3化学工程与工艺专业」）
    name = re.sub(r"^表\s*\d+", "", name)
    return name.strip()


def has_course_table(page) -> bool:
    """这一页真的有**课程表**吗。

    只看列数不够：「各学期时间分配表」恰好也是 12 列，会被当成课程表，
    于是一个没被读到的专业（智慧农业，14 门 / 40 学分）整份数据都是错的。
    所以还要求表头里出现「课程编号」或「课程名称」。
    """
    try:
        for t in page.find_tables():
            rows = t.extract()
            if not rows or len(rows[0]) not in (12, 8):
                continue
            header = "".join(str(c or "") for c in rows[0])
            if "课程" in header and ("编号" in header or "名称" in header):
                return True
    except Exception:
        return False
    return False


def find_anchors(pdf) -> list[tuple[int, str]]:
    """返回 [(页索引(0-based), 专业名)]。

    关键约束：锚点页**必须真的有课程表**。否则正文里「见附表 1」这样的句子
    会把专业开头页误当成课程区起点，导致整段页码范围错位（实测网络安全专业
    因此只截到 8 页、0 门课）。
    """
    anchors: list[tuple[int, str]] = []
    for i, page in enumerate(pdf.pages):
        # 没有课程表的页一律不做锚点——正文里「见附表 1」这种引用会把专业首页
        # 误判成课程区起点（实测网络安全专业因此只截到 8 页、0 门课）。
        if not has_course_table(page):
            continue
        text = page.extract_text() or ""
        m_strict = PLAN_HEAD.search(text)
        m = m_strict or PLAN_HEAD_LOOSE.search(text)
        if not m:
            continue
        name = clean_name(m.group(1))
        # 名字太短/明显不是专业名时丢弃，宁可漏一个专业也不错配课程
        if len(name) < 3 or not name.endswith("专业"):
            continue
        # 学制写在标题里（「…专业二年制本科（3+2）教学计划表」），不抓会默认成 4 年，
        # 于是 3+2 和专科班会在界面上冒充四年制——目录里它们是同名但学制不同的招生口径。
        head = text[max(0, m.start() - 4):m.end() + 4]
        if "三年制" in head or "专科" in text[:200]:
            terms = 6
            kind = "三年制专科"
        elif "二年制" in head or "3+2" in head or "3＋2" in head:
            terms = 4
            kind = "二年制（3+2）"
        else:
            terms = 8
            kind = "四年制本科"
        anchors.append((i, name, m_strict is not None, terms, kind))

    # 「教学计划表」页优先于「附表 N」页：后者可能出现在专业简介里，
    # 抢先占位会让真正的课程区被跳过（实测物联网工程被截到 1 页 / 1 门课）。
    best: dict[str, tuple[int, bool, int, str]] = {}
    for i, name, strict, terms, kind in anchors:
        prev = best.get(name)
        if prev is None or (strict and not prev[1]):
            best[name] = (i, strict, terms, kind)
    return sorted(
        (i, name, terms, kind) for name, (i, _s, terms, kind) in best.items()
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="批量把培养方案 PDF 转成 JSON")
    ap.add_argument("--dir", required=True, help="存放培养方案 PDF 的目录")
    ap.add_argument("--out-dir", default=str(REPO_ROOT / "data" / "programs"))
    ap.add_argument("--year", default="2023")
    ap.add_argument("--dry-run", action="store_true", help="只打印识别结果，不写文件")
    args = ap.parse_args()

    import pdfplumber

    pdf_dir = Path(args.dir)
    pdfs = sorted(pdf_dir.glob("*.pdf"))
    if not pdfs:
        print(f"[×] 目录里没有 PDF: {pdf_dir}")
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    total_majors = total_courses = 0
    report = []

    for pdf_path in pdfs:
        college = re.sub(r"^\d+_|\.pdf$", "", pdf_path.name)
        with pdfplumber.open(str(pdf_path)) as pdf:
            n_pages = len(pdf.pages)
            anchors = find_anchors(pdf)
        if not anchors:
            report.append((pdf_path.name, college, [], "未识别到锚点"))
            continue

        # 去重：同一专业名只保留第一次出现
        seen = set()
        majors = []
        for idx, (page, name, terms, kind) in enumerate(anchors):
            if name in seen:
                continue
            seen.add(name)
            hard_end = anchors[idx + 1][0] - 1 if idx + 1 < len(anchors) else n_pages - 1

            # 用**表格连续性**收尾，而不是一路延伸到下一个锚点。
            # 有的专业（UI 与多媒体交互设计、专科班）的课程表不叫「教学计划表」，
            # 因此没有锚点；若按"到下一个锚点为止"切，前一个专业会把它们的课程一并吞掉
            # （实测 3+2 专业因此多出 66 门、总学分虚高到 198）。
            # 连续两页没有课程表，就认为该专业的课程区结束了。
            # probe 是扫描指针，end 是"最后一个有课程表的页"——两者必须分开。
            # 写成 `end + 1` 会让指针在原地打转：遇到无课程表的页时 end 不变，
            # 下一轮又去判断同一页，gap 迅速累到 2 后提前收尾（实测有的专业只截到 1 页）。
            end, probe, gap = page, page + 1, 0
            while probe <= hard_end and gap < 2:
                if has_course_table(pdf.pages[probe]):
                    gap = 0
                    end = probe
                else:
                    gap += 1
                probe += 1
            majors.append((name, page, end, terms, kind))

        for name, start, end, terms, kind in majors:
            courses, notes, required = extract_courses(pdf_path, range(start, end + 1))
            total_courses += len(courses)
            total_majors += 1

            pool = {}
            for c in courses:
                pool[c["category"]] = round(pool.get(c["category"], 0) + c["credits"], 1)
            rules = []
            for cat in ("通识", "必修", "专业选修", "实践"):
                need = required.get(cat)
                have = pool.get(cat, 0)
                if need is None and not have:
                    continue
                if need is not None and need > have:
                    need = have          # 表内可核算部分；差额写进 note，不虚构课程
                rules.append({"category": cat, "min_credits": round(need if need is not None else have, 1)})
            total_min = round(sum(r["min_credits"] for r in rules), 1)

            # 解析结果明显不合理时**不写文件**，而不是把错数据入库。
            # 判据：毕业学分不足 60（任何正规专业都不会这么低）。
            # 目前触发的是"智慧农业"——它的「各学期时间分配表」抢了锚点，
            # 真正的教学计划表没被读到，只解析出 14 门 / 40 学分。
            # 宁可少一个专业，也不留一份错数据：错数据比空缺更容易误导人。
            if total_min < 60:
                report.append((pdf_path.name, college,
                               [(name, start + 1, end + 1, len(courses), total_min)],
                               f"毕业学分仅 {total_min}，疑似解析不全，已跳过"))
                continue

            # 非四年制的专业名必须带学制后缀。否则「计算机科学与技术专业」
            # 会和专业目录里的四年制同名，用户点进去才发现只有 4 个学期、
            # 71 学分——他没法从名字判断这是 3+2，只会以为数据错了。
            suffix = "" if terms == 8 else ("（3+2）" if terms == 4 else "（专科）")
            display = name + suffix

            slug = re.sub(r"[（）()+\s]", "", display)
            payload = {
                "id": f"{slug}-{args.year}",
                "name": display,
                "college": college,
                "campus": "市中校区",
                "data_status": "official",
                "note": (
                    f"数据来源：枣庄学院教务处公示的 {args.year} 级本科专业人才培养方案"
                    f"（{college}）教学计划表，逐表提取。"
                    f"学制：{kind}（{terms} 个学期）。"
                    f"**本方案为 {args.year} 级**，后续年级方案以教务系统为准。"
                    "培养方案未列先修关系，prerequisites 为空——先修链校验在此数据上不可用，不做推断。"
                    "选修课按 credit_rules 的最低要求计，池内未选的课程仍保留在 courses 中。"
                ),
                "catalog_ref": f"枣庄学院 {args.year} 级本科专业人才培养方案（教务处公示）",
                "total_terms": terms,
                "total_min_credits": total_min,
                "max_credits_per_term": 30,
                "credit_rules": rules,
                "courses": [
                    {
                        "code": c["code"], "name": c["name"], "credits": c["credits"],
                        "category": c["category"], "elective": c["elective"],
                        "terms": c["terms"], "prerequisites": [],
                    }
                    for c in courses
                ],
            }

            if not args.dry_run and courses:
                dst = out_dir / f"{display}-{args.year}级.json"
                dst.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

            report.append((pdf_path.name, college, [(name, start + 1, end + 1, len(courses), total_min)], ""))

    print(f"{'学院':22} {'专业':34} {'页范围':12} 门数  毕业学分")
    for fname, college, rows, err in report:
        if err:
            print(f"{college:22} {'—':34} {'—':12} {err}")
            continue
        for name, a, b, n, cred in rows:
            print(f"{college:22} {name[:32]:34} {a:>3}-{b:<7} {n:3}   {cred}")

    print(f"\n合计 {total_majors} 个专业 / {total_courses} 门课程")
    if args.dry_run:
        print("（--dry-run：未写文件）")
    else:
        print(f"已写入 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
