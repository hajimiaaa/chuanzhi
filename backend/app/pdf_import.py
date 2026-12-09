#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用户上传培养方案 PDF → 解析成可用的方案。

为什么需要它：内置只覆盖了 108 个专业里的 51 个。剩下的学生打开产品，
看到「未接入」就只能关掉——**这是产品最大的适用面缺口**。
让用户把自己手里的 PDF 传上来，覆盖面就从 51 变成"任何一份这种格式的文件"。

设计上的三个取舍：

1. **复用 tools/ 里已经验证过的解析逻辑**，不另写一套。
   那套逻辑踩过三个坑（锚点误判、范围吞噬、指针打转），重写等于重新踩一遍。

2. **解析失败就明说，不猜。** 学分不足 60 视为解析不全，直接拒绝并说明原因——
   入库一份错数据，比告诉用户"这份文件我们读不懂"危害大得多。

3. **导入的方案带 `imported` 标记**，与内置方案在界面上区分。
   用户上传的东西和官方采集的东西，可信度不是一回事。

依赖: pdfplumber（仅本模块与导入接口需要，其余功能不依赖）
"""

import re
import sys
from datetime import datetime
from pathlib import Path

from app.config import REPO_ROOT, PROGRAMS_DIR

# tools/ 下的解析逻辑与本项目同源，直接复用（它在 import 时会把自己的目录
# 加进 sys.path，用来 import build_program_from_pdf）
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class ImportError_(Exception):
    """导入失败，message 直接给用户看。"""


def _require_pdfplumber():
    try:
        import pdfplumber  # noqa: F401
        return pdfplumber
    except ImportError as exc:  # pragma: no cover - 取决于环境
        raise ImportError_(
            "服务器未安装 pdfplumber，无法解析 PDF。"
            "请在 backend 下执行 pip install pdfplumber 后重试"
        ) from exc


def parse_pdf(pdf_path: Path, source_name: str) -> list[dict]:
    """解析一份培养方案 PDF，返回可写入的方案字典列表。

    一份学院级 PDF 通常包含多个专业，全部返回，由前端展示给用户挑。
    """
    pdfplumber = _require_pdfplumber()
    from tools.batch_build_programs import extract_courses, find_anchors

    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            anchors = find_anchors(pdf)
            if not anchors:
                raise ImportError_(
                    "没能在这份 PDF 里找到「教学计划表」。"
                    "目前支持的是教务处公示的培养方案格式；"
                    "如果这是别的文件，请换一份再试"
                )

            results = []
            n_pages = len(pdf.pages)
            for idx, (page, name, terms, kind) in enumerate(anchors):
                hard_end = anchors[idx + 1][0] - 1 if idx + 1 < len(anchors) else n_pages - 1
                end, probe, gap = page, page + 1, 0
                while probe <= hard_end and gap < 2:
                    # 与 tools 里同一套收尾规则：连续两页没有课程表就停
                    from tools.batch_build_programs import has_course_table
                    if has_course_table(pdf.pages[probe]):
                        gap = 0
                        end = probe
                    else:
                        gap += 1
                    probe += 1

                courses, _, required = extract_courses(pdf_path, range(page, end + 1))
                if not courses:
                    continue

                pool: dict[str, float] = {}
                for c in courses:
                    pool[c["category"]] = round(pool.get(c["category"], 0) + c["credits"], 1)

                rules = []
                for cat in ("通识", "必修", "专业选修", "实践"):
                    need = required.get(cat)
                    have = pool.get(cat, 0)
                    if need is None and not have:
                        continue
                    if need is not None and need > have:
                        need = have
                    rules.append({
                        "category": cat,
                        "min_credits": round(need if need is not None else have, 1),
                    })
                total_min = round(sum(r["min_credits"] for r in rules), 1)

                # 毕业学分不足 60 = 解析不全。不入库，如实告诉用户。
                if total_min < 60:
                    continue

                results.append({
                    "name": name,
                    "terms": terms,
                    "kind": kind,
                    "courses": courses,
                    "rules": rules,
                    "total_min": total_min,
                })
    except ImportError_:
        raise
    except Exception as exc:
        raise ImportError_(f"解析 PDF 时出错：{type(exc).__name__}: {exc}") from exc

    if not results:
        raise ImportError_(
            "这份 PDF 里没有解析出完整的专业方案（学分不足 60 或没有课程表）。"
            "可能是格式不同，或扫描件没有文字层"
        )
    return results


def save_imported(parsed: dict, source_name: str) -> dict:
    """把解析结果写入 data/programs/，返回给前端的最小摘要。"""
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    suffix = "" if parsed["terms"] == 8 else ("（3+2）" if parsed["terms"] == 4 else "（专科）")
    display = parsed["name"] + suffix

    # 文件名来自 PDF 里的文本，必须彻底清洗：斜杠会把文件写到别的目录，
    # ".." 更是直接的路径穿越。只保留字母数字与汉字。
    slug = re.sub(r"[^\w一-龥]", "", display)
    pid = f"{slug}-导入{stamp}"
    payload = {
        "id": pid,
        "name": display,
        "college": "用户上传",
        "campus": "—",
        "data_status": "imported",
        "note": (
            f"由用户上传的《{source_name}》解析生成。"
            f"学制：{parsed['kind']}（{parsed['terms']} 个学期）。"
            "**未经人工核对**——内置方案是逐份校验过的，上传方案只是机器解析的结果。"
            "培养方案未列先修关系，prerequisites 为空。"
        ),
        "catalog_ref": f"用户上传：{source_name}",
        "total_terms": parsed["terms"],
        "total_min_credits": parsed["total_min"],
        "max_credits_per_term": 30,
        "credit_rules": parsed["rules"],
        "courses": [
            {
                "code": c["code"], "name": c["name"], "credits": c["credits"],
                "category": c["category"], "elective": c["elective"],
                "terms": c["terms"], "prerequisites": [],
            }
            for c in parsed["courses"]
        ],
    }

    PROGRAMS_DIR.mkdir(parents=True, exist_ok=True)
    (PROGRAMS_DIR / f"{display}-导入-{stamp}.json").write_text(
        __import__("json").dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return {
        "id": pid,
        "name": display,
        "college": "用户上传",
        "campus": "—",
        "data_status": "imported",
        "schedule_status": "not_available",
        "total_terms": parsed["terms"],
        "total_min_credits": parsed["total_min"],
        "course_count": len(parsed["courses"]),
    }
