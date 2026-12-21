#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
课径 CoursePath —— 转专业规则问答（带引用的检索，纯函数）。

设计约束：
  1. **只引用原文**：回答里的每一条都必须来自规则 JSON 里的 `provisions`，
     带条号与逐字引文；检索不到就落到 `gaps`（校级文件没写、去哪里查），
     绝不凭常识补一句。
  2. **零依赖、确定性**：只用标准库；同样的问句必得同样的结果，
     因此无 API Key 也能完整运行、单测能逐字段断言。
  3. **检索而不是生成**：复用已有的 8 类（RULE_CATEGORIES）做问题归类，
     再用词面重合度在类别内挑条款。可选的 LLM 只负责把命中结果写成通顺的话，
     唯一上下文就是这里返回的 citations + gaps（见 llm.py 的 answer_rule_question）。

用法:
    result = answer_rule_question(load_rules(), "通识必修平均 72，能转计算机吗")

依赖: 仅标准库 + app.models
"""

import re

from app.models import RULE_CATEGORIES, RuleDoc

CATEGORY_LABEL = {
    "eligibility": "准入情形",
    "academic_record": "挂科要求",
    "score_threshold": "分数门槛",
    "assessment_method": "考核方式",
    "major_restriction": "专业限制",
    "campus_restriction": "校区限制",
    "quota": "次数与志愿",
    "credit_recognition": "学分认定",
}

VERDICT_LABEL = {
    "deny": "禁止",
    "require": "要求",
    "allow": "允许",
    "limit": "上限",
    "conditional": "条件触发",
    "info": "说明",
}

# 词面无命中时的兜底排序：先给"要满足什么"，再给"什么情况触发"
VERDICT_PRIORITY = {
    "require": 0,
    "conditional": 1,
    "limit": 2,
    "deny": 3,
    "allow": 4,
    "info": 9,
}

# 问题 → 8 类之一。词越具体权重越高；泛问句（"能转"）权重低，
# 避免"通识平均 72 能转吗"被归进准入情形而不是分数门槛。
CATEGORY_KEYWORDS = {
    "eligibility": (
        ("休学", 3), ("处分", 3), ("在籍", 3), ("停办", 3), ("退役", 3),
        ("创业", 3), ("学习困难", 3), ("外校", 3), ("入学", 2), ("资格", 2),
        ("批准", 2), ("什么条件", 2), ("能转吗", 2), ("能不能转", 2),
        ("可以转吗", 2), ("能转", 1), ("条件", 1),
    ),
    "academic_record": (
        ("挂科", 4), ("不及格", 4), ("补考", 3), ("重修", 3),
        ("全部合格", 3), ("课程考核", 3), ("合格", 2), ("已修", 2),
        ("修读", 2), ("成绩单", 2),
    ),
    "score_threshold": (
        ("平均分", 4), ("分数线", 4), ("绩点", 4), ("多少分", 4),
        ("70", 4), ("七十", 4), ("75", 3), ("外语", 3), ("英语", 3),
        ("单科", 3), ("分数", 3), ("成绩要求", 3), ("平均", 3), ("门槛", 3),
    ),
    "assessment_method": (
        ("笔试", 4), ("面试", 4), ("怎么考", 4), ("什么形式", 3),
        ("考核方案", 3), ("择优", 3), ("成绩构成", 3), ("考核", 3),
        ("考试", 3), ("形式", 2),
    ),
    "major_restriction": (
        ("跨类别", 4), ("跨类", 4), ("艺术", 3), ("体育", 3), ("普通类", 3),
        ("普通专业", 2), ("选考", 3), ("高考科目", 3), ("不能转", 3),
        ("专升本", 3), ("春季高考", 3), ("中外合作", 3), ("五年制", 3),
        ("对口", 2), ("类别", 2),
    ),
    "campus_restriction": (
        ("跨校区", 5), ("校区", 4), ("市中校区", 3), ("薛城", 3),
    ),
    "quota": (
        ("名额", 4), ("30%", 4), ("百分之三十", 4), ("最多能转", 4),
        ("转几次", 4), ("几个专业", 4), ("几个志愿", 4), ("比例", 3),
        ("几次", 3), ("志愿", 3), ("只能申请", 3), ("招生计划", 3),
        ("次数", 2), ("一次", 1),
    ),
    "credit_recognition": (
        ("学分认定", 5), ("折抵", 5), ("补修", 4), ("认定", 3),
        ("转换", 3), ("计入", 3), ("原专业课程", 3), ("学分", 3),
        ("已修课程", 2),
    ),
}

# 学生口语 → 原文用词。只做检索扩展，不改写回答。
SYNONYMS = {
    "挂科": ("全部合格", "不合格"),
    "不及格": ("全部合格", "不合格"),
    "绩点": ("平均分",),
    "分数线": ("平均分",),
    "英语": ("外语",),
    "四级": ("外语",),
    "笔试": ("考核",),
    "面试": ("考核",),
    "考试": ("考核",),
    "折抵": ("认定",),
    "补修": ("重修", "认定"),
    "几次": ("一次", "1个转专业志愿"),
    "名额": ("招生计划", "30%"),
    "比例": ("30%",),
}

# 过于泛的词面 token，命中所有条款等于没命中
STOP_TERMS = {
    "什么", "怎么", "可以", "能不", "不能", "是否", "要求", "规定",
    "学校", "专业", "转专", "业转", "转专业", "怎么算", "有什", "么要",
    "求吗", "的话", "我的", "我想", "一下", "吗", "呢",
    # 泛问句 token：「能转」会命中「不能转专业」而误引禁止条款
    "能转", "能转专", "还可", "可以转", "不能转",
}

_WORD_RE = re.compile(r"[一-鿿A-Za-z0-9]+")


def _normalize(question: str) -> str:
    return question.strip().lower()


def detect_categories(question: str) -> list[str]:
    """按关键词权重把问题归到一个或多个类别；权重相同按 RULE_CATEGORIES 顺序。"""
    text = _normalize(question)
    scored = []
    for order, category in enumerate(RULE_CATEGORIES):
        score = sum(weight for keyword, weight in CATEGORY_KEYWORDS[category] if keyword in text)
        if score > 0:
            scored.append((-score, order, category))
    scored.sort()
    return [category for _, _, category in scored]


def _question_terms(question: str) -> set[str]:
    text = _normalize(question)
    terms: set[str] = set()
    for run in _WORD_RE.findall(text):
        if 2 <= len(run) <= 8:
            terms.add(run)
        for size in (2, 3):
            for i in range(len(run) - size + 1):
                terms.add(run[i:i + size])
    for key, expansions in SYNONYMS.items():
        if key in text:
            terms.update(expansions)
    return {term for term in terms if term and term not in STOP_TERMS}


def _provision_haystack(provision) -> str:
    parts = [
        provision.quote,
        provision.clause,
        " ".join(provision.factors),
        " ".join(provision.restricted_from),
        " ".join(provision.restricted_to),
        provision.defers_to,
    ]
    return " ".join(parts).lower()


def _score_provision(provision, terms: set[str]) -> int:
    haystack = _provision_haystack(provision)
    # 长词更有区分度：匹配 3 字词比匹配 2 字语气词可靠
    return sum(len(term) for term in terms if term in haystack)


def _citation(doc: RuleDoc, provision) -> dict:
    return {
        "doc_id": doc.id,
        "doc_title": doc.title,
        "doc_type": doc.doc_type,
        "provision_id": provision.id,
        "category": provision.category,
        "category_label": CATEGORY_LABEL.get(provision.category, provision.category),
        "clause": provision.clause,
        "quote": provision.quote,
        "verdict": provision.verdict,
        "verdict_label": VERDICT_LABEL.get(provision.verdict, provision.verdict),
        "defers_to": provision.defers_to,
    }


def _gap(doc: RuleDoc, gap) -> dict:
    return {
        "doc_id": doc.id,
        "doc_title": doc.title,
        "category": gap.category,
        "category_label": CATEGORY_LABEL.get(gap.category, gap.category),
        "status": gap.status,
        "detail": gap.detail,
        "evidence_clause": gap.evidence_clause,
        "where_to_find": gap.where_to_find,
        "absent_keywords": list(gap.absent_keywords),
    }


def _confirmation(citations: list[dict], gaps: list[dict]) -> list[str]:
    out: list[str] = []
    for citation in citations:
        if citation["defers_to"]:
            out.append(f"{citation['clause']} 指向：{citation['defers_to']}")
    for gap in gaps:
        if gap["where_to_find"]:
            out.append(gap["where_to_find"])
    seen: set[str] = set()
    unique = []
    for item in out:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _answer_text(
    label: str,
    citations: list[dict],
    gaps: list[dict],
    confirmation: list[str],
    known_category: bool = True,
) -> str:
    lines: list[str] = []
    if not known_category and not citations:
        if gaps:
            lines.append("没有在 8 类规则里匹配到这个问题。下面是校级文件里明确「查不到」的几类，以及该去哪里查：")
            for gap in gaps:
                lines.append(f"- {gap['category_label']}（《{gap['doc_title']}》）：{gap['detail']}")
            if confirmation:
                lines.append("- 去哪里查：" + "；".join(confirmation))
            return "\n".join(lines)
        return "没有在 8 类规则里匹配到这个问题，请换一种问法，或直接查看条款列表。"
    if citations:
        lines.append(f"关于「{label}」，校级文件里有 {len(citations)} 条规定可以直接引用：")
        for citation in citations:
            lines.append(
                f"- 《{citation['doc_title']}》{citation['clause']}"
                f"（{citation['verdict_label']}）：{citation['quote']}"
            )
        for gap in gaps:
            lines.append(f"- 仍未规定（《{gap['doc_title']}》）：{gap['detail']}")
        if confirmation:
            lines.append("- 还需要确认：" + "；".join(confirmation))
        return "\n".join(lines)

    if gaps:
        lines.append(f"校级文件没有规定「{label}」：")
        for gap in gaps:
            lines.append(f"- 《{gap['doc_title']}》：{gap['detail']}")
        if confirmation:
            lines.append("- 去哪里查：" + "；".join(confirmation))
        return "\n".join(lines)

    return (
        f"识别到类别「{label}」，但没有匹配到具体条款，也没有对应的缺口记录。"
        "请换一种问法，或直接查看条款列表。"
    )


def answer_rule_question(rules: list[RuleDoc], question: str) -> dict:
    """检索 + 模板作答。返回结构化结果，前端据 citations / gaps 渲染。"""
    text = question.strip()
    categories = detect_categories(text)
    terms = _question_terms(text)

    candidates: list[tuple[int, int, int, RuleDoc, object]] = []
    gaps: list[dict] = []

    if categories:
        for doc_order, doc in enumerate(rules):
            for provision in doc.provisions:
                if provision.category not in categories:
                    continue
                score = _score_provision(provision, terms)
                if score > 0:
                    candidates.append((score, doc_order, 0, doc, provision))
            for gap in doc.gaps:
                if gap.category in categories:
                    gaps.append(_gap(doc, gap))
    else:
        # 没识别到类别：直接在全量条款里做词面检索，命中后再把类别带出来
        for doc_order, doc in enumerate(rules):
            for provision in doc.provisions:
                score = _score_provision(provision, terms)
                if score > 0:
                    candidates.append((score, doc_order, 0, doc, provision))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    citations = [_citation(doc, provision) for _, _, _, doc, provision in candidates]

    # 类别识别到了但没有任何词面命中（例如泛问「我能转专业吗」）：
    # 退一步给出该类别下可操作（非说明性）的条款，仍然只引用原文。
    # 但如果这一类本来就有缺口（如「校区限制」），就该如实落到缺口，不能拿别的条款凑数。
    if not citations and categories and not gaps:
        for doc in rules:
            picked = sorted(
                (p for p in doc.provisions if p.category in categories and p.verdict != "info"),
                key=lambda p: VERDICT_PRIORITY.get(p.verdict, 9),
            )
            for provision in picked[:3]:
                citations.append(_citation(doc, provision))

    # 全量检索命中时，把命中条款所属类别的缺口也带出来
    if citations and not categories:
        hit_categories = {c["category"] for c in citations}
        for doc in rules:
            for gap in doc.gaps:
                if gap.category in hit_categories:
                    gaps.append(_gap(doc, gap))

    citations = citations[:4]

    if not citations and not gaps:
        for doc in rules:
            for gap in doc.gaps:
                gaps.append(_gap(doc, gap))

    if categories:
        label = CATEGORY_LABEL.get(categories[0], categories[0])
    elif citations:
        label = citations[0]["category_label"]
    else:
        label = "未匹配类别"

    confirmation = _confirmation(citations, gaps)
    answer = _answer_text(label, citations, gaps, confirmation, known_category=bool(categories))

    return {
        "question": text,
        "matched": bool(categories or citations),
        "category": categories[0] if categories else None,
        "categories": categories,
        "category_label": label,
        "answer": answer,
        "citations": citations,
        "gaps": gaps,
        "confirmation": confirmation,
        "provider": "mock",
        "llm_text": "",
        "llm_error": "",
    }