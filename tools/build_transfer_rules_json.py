#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把《枣庄学院普通全日制学生转专业管理办法》（2025）转换成结构化 JSON。

做法与 build_rules_json.py 一致——**人工分类 + 机器校验**：
散文条文的类别判不出来，只能人工读；但人工读的结果必须能被机器复核。

  · 条款登记表（PROVISIONS / TIMELINE / GAPS）是人工判读的结果，写在本文件里；
  · 脚本负责装配，并在写盘前做**逐字引用回溯**：每条 quote、每个 factors 条目
    都必须能在原文里找到，每个条号都必须能在原文里出现；
  · 缺口（GAPS）自带 absent_keywords 反证：声明「本办法没写校区限制」时，
    同时断言「校区」二字在原文里真的一次都没出现。

与 build_rules_json.py 的关系：校验逻辑刻意不复用，各自独立实现。
理由与本项目「生成方与校验方不共用逻辑」一脉相承——一处改动不应同时松动
两份产物的可追溯性。

这条管道覆盖的是 2025 年校级《管理办法》，它与既有
《关于做好 2024 级普通全日制学生转专业的通知》是**上位规定与年度执行**的关系：
前者给出条件与程序，后者给出当年的时间表与学院方案发布安排。

引文约定: quote / factors 为原文逐字，**仅去掉全部空白字符**。

用法:
    py -3.11 tools/build_transfer_rules_json.py
    py -3.11 tools/build_transfer_rules_json.py --txt <路径> --out <路径>

依赖: 仅标准库
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.models import ModelError, RuleDoc  # noqa: E402

SOURCE = {
    "school": "枣庄学院",
    "title": "枣庄学院普通全日制学生转专业管理办法",
    "issuer": "枣庄学院（由教务处负责解释）",
    "issued_date": "2025",
    "doc_no": "",
    "origin": "校方网页公示的校级管理办法。学校未提供可下载的原件，"
              "本文件由 6 张网页截图逐字转录，封面（含文号与成文日期）未被截取。",
    "raw_file": "docs/调研原始材料/校方文件/枣庄学院普通全日制学生转专业管理办法-2025.txt",
    "generator": "tools/build_transfer_rules_json.py",
}

SCOPE = {
    "grade": "各年级（在校生均适用）",
    "student_types": ["普通全日制本科在校生", "普通全日制专科在校生"],
}

# 条款登记表。clause 是原文条号，quote 是原文逐字引用——
# 两者都由脚本回原文复核，写错会让脚本直接退出 1。
PROVISIONS = [
    # ---- 适用范围 ----
    {
        "id": "scope-all-fulltime",
        "category": "eligibility",
        "verdict": "info",
        "clause": "第二条",
        "quote": "本办法适用于我校普通高等教育全日制本、专科生",
    },
    # ---- 计划与名额 ----
    {
        "id": "quota-30-percent",
        "category": "quota",
        "verdict": "limit",
        "clause": "第三条",
        "quote": "各专业转入学生的数量原则上不超过该专业同年级同类型招生计划的 30%",
        "ratio": 0.3,
    },
    # ---- 专业与类别限制（第四条）----
    {
        "id": "deny-cross-category",
        "category": "major_restriction",
        "verdict": "deny",
        "clause": "第四条（一）",
        "quote": "普通类、艺术类、体育类不能跨类别转专业",
        "factors": ["普通类", "艺术类", "体育类"],
    },
    {
        "id": "require-gaokao-subjects",
        "category": "major_restriction",
        "verdict": "require",
        "clause": "第四条（二）",
        "quote": "学生高考选考科目需符合转入专业高考选考科目要求",
    },
    {
        "id": "allow-art-sport-same-exam",
        "category": "major_restriction",
        "verdict": "allow",
        "clause": "第四条（三）",
        "quote": "艺术类、体育类可在高考专业考试相同的专业间互转",
    },
    {
        "id": "require-foreign-lang-75",
        "category": "score_threshold",
        "verdict": "require",
        "clause": "第四条（四）",
        "quote": "转入外语类专业者，高考外语成绩应不低于百分制的 75 分",
        "factors": ["百分制的 75 分"],
    },
    # ---- 不得申请的七种情形（第五条）----
    {
        "id": "deny-special-admission",
        "category": "eligibility",
        "verdict": "deny",
        "clause": "第五条（一）",
        "quote": "招生时上级主管部门已明确规定不能转专业的或以特殊类型录取的",
        "factors": ["专升本类", "三二连读类", "对口贯通分段培养类", "中外合作办学类", "春季高考类"],
    },
    {
        "id": "deny-suspended",
        "category": "eligibility",
        "verdict": "deny",
        "clause": "第五条（二）",
        "quote": "正在休学、保留学籍的",
    },
    {
        "id": "deny-being-expelled",
        "category": "eligibility",
        "verdict": "deny",
        "clause": "第五条（三）",
        "quote": "应予退学处理的",
    },
    {
        "id": "deny-under-discipline",
        "category": "eligibility",
        "verdict": "deny",
        "clause": "第五条（四）",
        "quote": "在受纪律处分期间的，申请转专业时处分未被解除的",
    },
    {
        "id": "deny-second-transfer",
        "category": "quota",
        "verdict": "deny",
        "clause": "第五条（五）",
        "quote": "在校期间已有一次转专业记录的",
        "max_count": 1,
    },
    {
        "id": "deny-transferred-in",
        "category": "eligibility",
        "verdict": "deny",
        "clause": "第五条（六）",
        "quote": "从外校转入我校的学生",
    },
    # ---- 基本条件（第六条）----
    {
        "id": "require-one-semester",
        "category": "eligibility",
        "verdict": "require",
        "clause": "第六条（一）",
        "quote": "入学满一学期在籍在校普通全日制本、专科学生，注册手续齐备",
    },
    {
        "id": "require-no-discipline-record",
        "category": "eligibility",
        "verdict": "require",
        "clause": "第六条（二）",
        "quote": "在校期间未受过任何纪律处分",
    },
    # ★ 第六条（三）同时说了两件事，刻意拆成两条：
    #   「全部合格」是挂科要求（academic_record），「平均分不低于 70」是分数门槛。
    #   合并成一条会把学生最常问的那个问题（70 分到底卡不卡）埋进一条挂科条款里。
    #   社区原话「通识课分数真的要卡到 70 分吗」，答案就是后一条。
    {
        "id": "require-all-general-ed-passed",
        "category": "academic_record",
        "verdict": "require",
        "clause": "第六条（三）",
        "quote": "通识教育必修课程考核全部合格",
        "factors": ["通识教育必修课程"],
    },
    {
        "id": "require-general-ed-average-70",
        "category": "score_threshold",
        "verdict": "require",
        "clause": "第六条（三）",
        "quote": "且平均分不低于 70 分",
        "factors": ["通识教育必修课程"],
    },
    {
        "id": "require-one-of-six-grounds",
        "category": "eligibility",
        "verdict": "conditional",
        "clause": "第七条",
        "quote": "学生申请转专业除具备第六条规定的必须条件外还须具备下列条件之一",
        "factors": [
            "学生热爱拟转入专业且有一定专长",
            "经学校认定确有学习困难的",
            "不适宜原专业学习，但尚能在本校其他专业学习的",
            "入（复）学时学校已停办其原专业的",
            "休学创业或退役后复学",
            "学校认为需要调整专业的",
        ],
    },
    # ---- 程序中的硬约束 ----
    {
        "id": "limit-one-major",
        "category": "quota",
        "verdict": "limit",
        "clause": "第十一条",
        "quote": "每名学生只能申请一个专业",
        "max_count": 1,
    },
    {
        "id": "require-college-assessment-when-oversubscribed",
        "category": "assessment_method",
        "verdict": "conditional",
        "clause": "第十三条",
        "quote": "如转入专业学生人数超过该专业可接收学生计划数时，学生需参加转入专业所在学院组织的转专业考核",
        "defers_to": "各二级学院既定的考核办法（每年 1 月中旬在本学院网站公布）",
    },
    # ---- 转入后的学分认定（第十六条）----
    {
        "id": "credit-recognition-by-review",
        "category": "credit_recognition",
        "verdict": "conditional",
        "clause": "第十六条（四）",
        "quote": "原已合格课程符合转入专业人才培养方案课程要求的，经转入学院申请、教务处审核后计入该生学籍档案",
        "factors": [
            "不符合要求的，可作为选修课记录成绩与学分",
            "尚未修读、但转入专业已经开设完毕的课程，由学生本人申请重修",
        ],
        "defers_to": "转入学院初审 + 教务处审核",
    },
    {
        "id": "require-finish-new-program",
        "category": "credit_recognition",
        "verdict": "require",
        "clause": "第十六条（七）",
        "quote": "学生转专业后必须按照转入专业人才培养方案要求修完规定的课程和学分才能毕业",
    },
]

TIMELINE = [
    {
        "id": "annual-once",
        "label": "转专业工作每学年集中办理一次",
        "deadline": "每学年第一学年春季学期初",
        "clause": "第九条",
        "quote": "转专业工作每学年集中办理一次，一般在第一学年春季学期初进行",
    },
    {
        "id": "publish-college-plan",
        "label": "各二级学院在网站公布本学院转专业工作方案",
        "deadline": "每年 1 月中旬",
        "clause": "第十条",
        "quote": "于每年 1 月中旬在各二级学院网站向学生公布相关信息",
    },
    {
        "id": "jiaowuchu-review",
        "label": "教务处汇总并复审拟同意名单",
        "deadline": "每年春季学期第二周",
        "clause": "第十四条",
        "quote": "每年春季学期第二周，教务处汇总转入学院报送的拟同意转专业学生名单",
    },
    {
        "id": "public-notice",
        "label": "同意转专业学生名单公示",
        "deadline": "公示期不少于 3 个工作日",
        "clause": "第十五条",
        "quote": "公示期不少于 3 个工作日",
    },
]

# 缺口：本办法**仍没写**的两类。每一处都带反证词——
# 声明"没写校区限制"，就必须能证明"校区"二字在原文里一次都没出现。
#
# 注意：上一份数据（2024 级校级通知）里的五处缺口，经本办法关闭三处
# （分数门槛 / 专业限制 / 学分认定），见 NOTE。
GAPS = [
    {
        "category": "assessment_method",
        "status": "partial",
        "detail": "本办法规定了考核机制（超额时由转入学院组织考核、按既定考核办法进行），"
                  "但没有写明考核的具体形式——是笔试、面试还是两者兼有，以及成绩如何构成。",
        "evidence_clause": "第十三条",
        "absent_keywords": ["笔试", "面试"],
        "where_to_find": "各二级学院转专业工作方案（每年 1 月中旬在本学院网站公布），尚未采集",
    },
    {
        "category": "campus_restriction",
        "status": "not_available",
        "detail": "本办法全文未按校区区分转专业条件，也未提及跨校区就读的额外限制。"
                  "这不等于不受限——只是这份校级文件没有规定，不能据此推断。",
        "evidence_clause": "第二条",
        "absent_keywords": ["校区"],
        "where_to_find": "各二级学院转专业工作方案与教务处当年通知，均尚未采集到明确表述",
    },
]

NOTE = (
    "本办法为校级管理规定，与《关于做好 2024 级普通全日制学生转专业的通知》"
    "构成上位规定与年度执行的关系：前者给条件与程序，后者给当年时间表。"
    "相较该通知，本办法补齐了三类原先缺失的规则——"
    "通识教育必修课平均分不低于 70 分（第六条第三项）、"
    "普通类/艺术类/体育类不得跨类别且外语类另设 75 分线（第四条）、"
    "以及转入后的学分认定原则（第十六条第四项）。"
    "仍未规定的只剩两类：考核的具体形式、校区限制，均如实记为 gaps。"
    "数据来源为网页截图逐字转录，学校未提供可下载的原件。"
)


# 条号写法在本文件里是「第六条」「（三）」，与既有通知的「一、（一）」不同，
# 因此校验用的正则也另起一套。
CLAUSE_TOKEN = re.compile(r"第[一二三四五六七八九十]+条|（[一二三四五六七八九十]+）")
WHITESPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """去掉全部空白字符。原件自截图转录，正文里混有断行造成的空格。"""
    return WHITESPACE.sub("", text)


def check_against_source(flat: str) -> list[str]:
    """把条款登记表拿回原文对一遍。返回问题列表，空表示全通过。"""
    problems = []

    for clause in PROVISIONS + TIMELINE:
        cid = clause["id"]
        if normalize(clause["quote"]) not in flat:
            problems.append(f"{cid} 的 quote 在原文里找不到: {clause['quote']}")
        for factor in clause.get("factors", []):
            if normalize(factor) not in flat:
                problems.append(f"{cid} 的 factors 条目「{factor}」在原文里找不到")
        for token in CLAUSE_TOKEN.findall(clause.get("clause", "")):
            if token not in flat:
                problems.append(f"{cid} 的条号「{token}」在原文里找不到")

    for gap in GAPS:
        label = gap["category"]
        for token in CLAUSE_TOKEN.findall(gap.get("evidence_clause", "")):
            if token not in flat:
                problems.append(f"缺口 {label} 的 evidence_clause 条号「{token}」在原文里找不到")
        for word in gap.get("absent_keywords", []):
            if normalize(word) in flat:
                problems.append(
                    f"缺口 {label} 声明「{word}」在原文中不存在，但它出现了——缺口不成立"
                )

    return problems


def build(txt_path: Path) -> tuple[dict, list[str]]:
    flat = normalize(txt_path.read_text(encoding="utf-8"))
    problems = check_against_source(flat)
    if problems:
        return {}, problems

    payload = {
        "id": "transfer-policy-2025",
        "doc_type": "school_policy",
        "data_status": "official",
        "title": SOURCE["title"],
        "source": SOURCE,
        "applies_to": SCOPE,
        "provisions": PROVISIONS,
        "timeline": TIMELINE,
        "gaps": GAPS,
        "note": NOTE,
    }

    try:
        doc = RuleDoc.from_dict(payload)
    except ModelError as exc:
        return {}, [f"条款登记表不符合规则模型: {exc}"]

    return doc.to_dict(), []


def main() -> int:
    parser = argparse.ArgumentParser(description="把转专业管理办法转换成结构化 JSON")
    parser.add_argument("--txt", default=str(
        REPO_ROOT / "docs" / "调研原始材料" / "校方文件" / "枣庄学院普通全日制学生转专业管理办法-2025.txt"))
    parser.add_argument("--out", default=str(
        REPO_ROOT / "data" / "rules" / "转专业管理办法-枣庄学院-2025.json"))
    args = parser.parse_args()

    txt_path = Path(args.txt)
    if not txt_path.is_file():
        print(f"[×] 原始文件不存在: {txt_path}")
        return 1

    data, problems = build(txt_path)
    if problems:
        print(f"[×] 引用回溯未通过（{len(problems)} 处）——引用与原文对不上，拒绝生成:")
        for problem in problems:
            print(f"      - {problem}")
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"[OK] {len(data['provisions'])} 条条款 / {len(data['timeline'])} 个时间节点"
        f" / {len(data['gaps'])} 处缺口 -> {out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
