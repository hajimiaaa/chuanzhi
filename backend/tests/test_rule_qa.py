#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则问答（带引用的检索）测试。

一半在内存里构造规则、一半拿 data/rules/ 下的真实文件与原文逐字复核：
**回答里的每个条号必须存在，每段引文必须是原文的子串。**

原文复核刻意与生成脚本各写一份空白规范化 —— 生成方与校验方共用逻辑，
同一处错误会在两边同时成立，校验就成了自我确认。
"""

import re
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import store
from app.config import REPO_ROOT
from app.llm import build_rule_qa_prompt, compose_rule_answer
from app.main import app
from app.models import Provision, RuleGap
from app.rule_qa import (
    VERDICT_LABEL,
    answer_rule_question,
    detect_categories,
)

WHITESPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    return WHITESPACE.sub("", text)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def real_rules():
    return store.load_rules()


def test_detect_categories_specific_question_beats_generic_one():
    """「平均 72 能转吗」应落在分数门槛，而不是被泛问句「能转」带进准入情形。"""
    assert detect_categories("通识必修平均 72，能转计算机吗")[0] == "score_threshold"
    assert detect_categories("转计算机要笔试吗")[0] == "assessment_method"
    assert detect_categories("跨校区转专业有什么限制")[0] == "campus_restriction"
    assert detect_categories("最多能转几次")[0] == "quota"


def test_in_memory_answer_cites_clause_and_quote_and_keeps_gap(rule_doc):
    """内存构造：命中条款带条号与逐字引文，同类缺口同时保留。"""
    doc = replace(
        rule_doc,
        provisions=(
            Provision(
                id="p-score",
                category="score_threshold",
                verdict="require",
                clause="第六条（三）",
                quote="通识教育必修课程平均分不低于 70 分",
                factors=("通识教育必修课程",),
            ),
        ),
    )
    result = answer_rule_question([doc], "通识必修平均分 70 能转吗")

    assert result["category"] == "score_threshold"
    assert result["matched"] is True
    assert result["citations"][0]["clause"] == "第六条（三）"
    assert result["citations"][0]["quote"] == "通识教育必修课程平均分不低于 70 分"
    assert result["citations"][0]["verdict_label"] == VERDICT_LABEL["require"]
    # 通知里分数门槛的缺口仍然要报（管理办法有、通知没写）
    assert any(g["category"] == "score_threshold" for g in result["gaps"])
    assert "第六条（三）" in result["answer"]


def test_in_memory_unmatched_question_falls_back_to_gaps(rule_doc):
    gap = RuleGap(
        category="campus_restriction",
        status="not_available",
        detail="未规定校区限制",
        absent_keywords=("校区",),
        where_to_find="学院工作方案",
    )
    doc = replace(rule_doc, provisions=(), gaps=(gap,))
    result = answer_rule_question([doc], "今天天气怎么样")

    assert result["matched"] is False
    assert result["citations"] == []
    assert result["gaps"][0]["category"] == "campus_restriction"
    assert "8 类规则" in result["answer"]


@pytest.mark.parametrize(
    ("question", "expected_category", "expected_clause"),
    [
        ("通识必修平均 72，能转计算机吗", "score_threshold", "第六条（三）"),
        ("转计算机要笔试吗", "assessment_method", "第十三条"),
        ("我挂科了还能转吗", "academic_record", "第六条（三）"),
        ("最多能转几次", "quota", "二、（二）"),
        ("转过去之后学分怎么算", "credit_recognition", "第十六条（四）"),
    ],
)
def test_real_answers_always_cite_existing_clause_and_verbatim_quote(
    real_rules, question, expected_category, expected_clause
):
    """真实数据：每个条号都存在，每段引文都是规则原文（与原始 txt）的子串。"""
    result = answer_rule_question(real_rules, question)
    by_id = {doc.id: doc for doc in real_rules}

    assert result["category"] == expected_category
    assert result["citations"], f"{question} 没有命中任何条款"
    assert any(c["clause"] == expected_clause for c in result["citations"])

    for citation in result["citations"]:
        doc = by_id[citation["doc_id"]]
        provision = doc.by_id(citation["provision_id"])
        assert provision is not None, f"条号 {citation['clause']} 指向不存在的条款"
        assert citation["clause"] == provision.clause
        assert citation["quote"] == provision.quote
        # 拿回校方原文复核：引文必须是原文的子串
        raw = normalize((REPO_ROOT / doc.source.raw_file).read_text(encoding="utf-8"))
        assert normalize(citation["quote"]) in raw, (
            f"{doc.id} 的引文不在原文里：{citation['quote']}"
        )
        assert citation["clause"] in result["answer"]


def test_real_missing_category_answers_with_gaps_not_fabricated_citations(real_rules):
    """问校区限制：校级文件确实没写，必须落缺口，不能拿无关条款凑数。"""
    result = answer_rule_question(real_rules, "跨校区转专业有什么限制")

    assert result["category"] == "campus_restriction"
    assert result["citations"] == []
    gaps = [g for g in result["gaps"] if g["category"] == "campus_restriction"]
    assert {g["doc_id"] for g in gaps} == {"transfer-policy-2025", "transfer-notice-2024"}
    assert "没有规定" in result["answer"]
    assert gaps[0]["where_to_find"] in result["answer"]


def test_real_cross_file_gap_is_reported_when_other_file_has_answer(real_rules):
    """分数门槛：管理办法有条款，年度通知没写 —— 两边都要出现。"""
    result = answer_rule_question(real_rules, "通识必修平均 72，能转计算机吗")
    assert any(
        c["doc_id"] == "transfer-policy-2025" and "70" in c["quote"]
        for c in result["citations"]
    )
    assert any(
        g["doc_id"] == "transfer-notice-2024" and g["category"] == "score_threshold"
        for g in result["gaps"]
    )


def test_llm_prompt_context_is_only_retrieved_material(real_rules):
    result = answer_rule_question(real_rules, "转计算机要笔试吗")
    prompt = build_rule_qa_prompt(result)

    assert result["question"] in prompt
    for citation in result["citations"]:
        assert citation["clause"] in prompt
        assert citation["quote"] in prompt
    for gap in result["gaps"]:
        assert gap["where_to_find"] in prompt


def test_compose_rule_answer_falls_back_on_provider_failure(real_rules):
    class Boom:
        name = "fake"

        def complete(self, prompt, *, system=""):
            raise OSError("network down")

    result = answer_rule_question(real_rules, "能转几次")
    out = compose_rule_answer(result, Boom())
    assert out["llm_text"] == ""
    assert "network down" in out["llm_error"]
    assert result["answer"]  # 确定性模板仍在，页面不会空白


def test_rules_ask_endpoint(client):
    response = client.post(
        "/api/rules/ask",
        json={"question": "通识必修平均 72，能转计算机吗"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "mock"
    assert body["llm_text"] == ""
    assert body["category"] == "score_threshold"
    assert any(c["clause"] == "第六条（三）" for c in body["citations"])
    assert any(g["category"] == "score_threshold" for g in body["gaps"])


def test_rules_ask_endpoint_rejects_bad_input(client):
    assert client.post("/api/rules/ask", json={"question": "   "}).status_code == 422
    assert client.post("/api/rules/ask", json={"question": "问" * 501}).status_code == 422
    assert (
        client.post("/api/rules/ask", json={"question": "能转吗", "extra": 1}).status_code
        == 422
    )