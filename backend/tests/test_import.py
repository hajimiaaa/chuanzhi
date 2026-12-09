#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上传培养方案 PDF 的接口测试。

这个接口是唯一接受**外部输入**并写盘的入口，所以边界比别处更该钉死：
小文件、假 PDF、超大文件都必须被挡住，而且错误信息要能让人看懂。

真正解析一份 PDF 的用例放在最后，用仓库里那份真实文件，
并把落盘目录指到 tmp_path —— 不能让它往 data/programs 里写测试垃圾。
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import REPO_ROOT
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_rejects_tiny_file(client):
    r = client.post(
        "/api/programs/import",
        content=b"x" * 10,
        headers={"Content-Type": "application/pdf"},
    )
    assert r.status_code == 400
    assert "太小" in r.json()["detail"]


def test_rejects_non_pdf(client):
    """没有 %PDF 文件头的一律拒绝——不靠扩展名判断。"""
    r = client.post(
        "/api/programs/import",
        content=b"this is not a pdf at all" * 100,
        headers={"Content-Type": "application/pdf"},
    )
    assert r.status_code == 400
    assert "PDF" in r.json()["detail"]


def test_rejects_oversized_by_declared_length(client):
    """声明长度超限时，在读完请求体之前就拒掉。"""
    r = client.post(
        "/api/programs/import",
        content=b"%PDF-1.4" + b"0" * 100,
        headers={
            "Content-Type": "application/pdf",
            "Content-Length": str(40 * 1024 * 1024),
        },
    )
    assert r.status_code == 413


@pytest.mark.skipif(
    not (REPO_ROOT / "docs" / "调研原始材料" / "校方文件" / "06_传媒学院.pdf").is_file(),
    reason="仓库里没有用于解析的真实 PDF",
)
def test_parses_a_real_pdf_without_touching_data_dir(client, tmp_path, monkeypatch):
    """真实 PDF 能解析出专业，且**不往 data/programs 里写**。

    落盘目录指到 tmp_path：测试绝不能污染真实数据目录——
    否则跑一次测试，线上就多出几份「用户上传」的方案。
    """
    import app.pdf_import as pdf_import

    monkeypatch.setattr(pdf_import, "PROGRAMS_DIR", tmp_path)

    pdf = REPO_ROOT / "docs" / "调研原始材料" / "校方文件" / "06_传媒学院.pdf"
    r = client.post(
        "/api/programs/import",
        content=pdf.read_bytes(),
        headers={"Content-Type": "application/pdf"},
    )

    assert r.status_code == 200, r.text
    data = r.json()
    assert data["count"] >= 1
    for item in data["imported"]:
        assert item["data_status"] == "imported"   # 不是 official：没经过人工核对
        assert item["course_count"] > 0
        assert item["total_min_credits"] >= 60     # 解析不全的已被拒绝

    # 文件确实写到了 tmp_path，而不是 data/programs
    assert list(Path(tmp_path).glob("*.json"))
