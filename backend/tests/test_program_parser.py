#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""培养方案 PDF 解析里「纯函数」那部分的测试。

解析 PDF 本身要 pdfplumber，这里只测不依赖第三方库的辅助函数——
它们是数据正确性的第一道关卡：学期解析错了，排课板就会把课排到错误的学期。
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = REPO_ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from build_program_from_pdf import parse_terms, to_category  # noqa: E402


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("1", [1]),
        ("1-4", [1, 2, 3, 4]),
        ("1-8", [1, 2, 3, 4, 5, 6, 7, 8]),
        # 官方文件里确实有这些写法：专业实习写 "7/8"、教师教育选修写 "7、8"
        ("7/8", [7, 8]),
        ("7、8", [7, 8]),
        ("7,8", [7, 8]),
        ("3/4/5", [3, 4, 5]),
        ("2、4、6", [2, 4, 6]),
        ("三", [3]),
        ("第1-5学期机动开设", [1, 2, 3, 4, 5]),
        ("1-5学期机动", [1, 2, 3, 4, 5]),
    ],
)
def test_parse_terms_handles_official_spellings(raw, expected):
    assert parse_terms(raw) == expected


def test_parse_terms_rejects_week_ranges_and_blank():
    """「1-24」出现在学期列里其实是周次，「机动」没有学期信息——都不能当学期。"""
    assert parse_terms("1-24") == []
    assert parse_terms("机动") == []
    assert parse_terms("") == []


def test_to_category_maps_official_platform_names():
    assert to_category("通识教育必修课") == "通识"
    assert to_category("专业方向选修课") == "专业选修"
    assert to_category("集中实践必修课") == "实践"
    assert to_category("学科基础课") == "必修"