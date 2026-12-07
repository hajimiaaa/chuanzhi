#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路径规划测试。"""

from app.planner import plan_completion_order
from conftest import completed, course, make_program
from app.models import CreditRule


def test_plans_everything_for_sample_program():
    from app.store import load_program

    program = load_program("computer-science-2024-sample")
    suggestion = plan_completion_order(program)
    assert suggestion.unscheduled == ()
    assert len(suggestion.items) == len(program.courses)


def test_respects_prerequisite_order():
    p = make_program(
        [
            course("A", credits=1, terms=[1]),
            course("B", credits=1, terms=[2], prereqs=["A"]),
            course("C", credits=1, terms=[3], prereqs=["B"]),
        ],
        [CreditRule("必修", 3)],
        total_min=3.0,
    )
    items = {i.course_code: i.term for i in plan_completion_order(p).items}
    assert items["A"] < items["B"] < items["C"]


def test_places_course_in_an_offered_term():
    p = make_program(
        [course("A", credits=1, terms=[3, 5])],
        [CreditRule("必修", 1)],
        total_min=1.0,
    )
    items = {i.course_code: i.term for i in plan_completion_order(p).items}
    assert items["A"] in (3, 5)


def test_cycle_nodes_are_reported_as_unscheduled():
    p = make_program(
        [
            course("A", credits=1, prereqs=["B"]),
            course("B", credits=1, prereqs=["A"]),
        ],
        [CreditRule("必修", 2)],
        total_min=2.0,
    )
    suggestion = plan_completion_order(p)
    assert suggestion.unscheduled == ("A", "B")
    assert any("循环先修" in n for n in suggestion.notes)


def test_unreachable_prerequisite_is_visible_not_silently_dropped():
    p = make_program(
        [
            course("A", credits=1, prereqs=["GHOST"]),
            course("B", credits=1),
        ],
        [CreditRule("必修", 2)],
        total_min=2.0,
    )
    suggestion = plan_completion_order(p)
    assert "A" in suggestion.unscheduled
    assert any("GHOST" in n for n in suggestion.notes)
    # B 仍应正常排出 —— 一门课排不下不能拖垮整份规划
    assert [i.course_code for i in suggestion.items] == ["B"]


def test_already_passed_courses_are_skipped():
    p = make_program(
        [
            course("A", credits=1, terms=[1]),
            course("B", credits=1, terms=[2], prereqs=["A"]),
        ],
        [CreditRule("必修", 2)],
        total_min=2.0,
    )
    suggestion = plan_completion_order(p, completed=(completed("A"),))
    assert [i.course_code for i in suggestion.items] == ["B"]


def test_credit_cap_is_respected():
    # 不限制开课学期（terms 为空 = 任意学期），三门课应被上限摊到三个学期
    p = make_program(
        [
            course("A", credits=4),
            course("B", credits=4),
            course("C", credits=4),
        ],
        [CreditRule("必修", 12)],
        total_min=12.0,
        max_per_term=8.0,
    )
    suggestion = plan_completion_order(p)
    assert suggestion.unscheduled == ()
    per_term = {}
    for item in suggestion.items:
        per_term[item.term] = per_term.get(item.term, 0) + 4
    # 贪心最早可行：第 1 学期塞满 8 学分后，第三门顺延到第 2 学期
    assert all(load <= 8 for load in per_term.values())
    assert len(per_term) == 2


def test_cap_overflow_still_places_course_and_warns():
    """三门课都只在第 1 学期开、上限 8 学分：仍然全部排入，但显式提示超限。

    早先的版本会把第三门标成「无法排课」——那是错的。培养方案本身在某一学期
    安排的课量就常常超过校级上限（实测有专业第 6 学期排了 54 学分），
    真实语义是「学生选课时自己取舍」，不是「这门课不存在」。
    把存在的课说成排不下，比超限本身更容易误导。
    """
    p = make_program(
        [
            course("A", credits=4, terms=[1]),
            course("B", credits=4, terms=[1]),
            course("C", credits=4, terms=[1]),
        ],
        [CreditRule("必修", 12)],
        total_min=12.0,
        max_per_term=8.0,
    )
    suggestion = plan_completion_order(p)
    assert len(suggestion.items) == 3
    assert suggestion.unscheduled == ()
    assert any("超过每学期" in n for n in suggestion.notes)


def test_course_beyond_study_length_is_unscheduled():
    p = make_program(
        [
            course("A", credits=1, terms=[1]),
            course("B", credits=1, terms=[2], prereqs=["A"]),
            course("C", credits=1, terms=[3], prereqs=["B"]),
            course("D", credits=1, terms=[4], prereqs=["C"]),
        ],
        [CreditRule("必修", 4)],
        total_min=4.0,
        total_terms=3,
    )
    suggestion = plan_completion_order(p)
    assert "D" in suggestion.unscheduled


def test_output_is_deterministic():
    from app.store import load_program

    program = load_program("computer-science-2024-sample")
    first = plan_completion_order(program)
    second = plan_completion_order(program)
    assert first == second


# ---------- 选修课是可选池，不是每门都修 ----------

def test_electives_are_capped_at_the_required_credits():
    """「专业选修至少选 9 学分」而池里有 5 门 × 3 学分时，只应排出 3 门。

    真实培养方案就是这样：表里列 27 学分的选修课，要求却是 9 学分。
    把整池排进四年会得出一个没人需要、也没人能做到的规划。
    """
    p = make_program(
        [course("M1", credits=3, terms=[1])]
        + [course(f"E{i}", credits=3, category="专业选修", terms=[i], elective=True)
           for i in range(1, 6)],
        [CreditRule("必修", 3), CreditRule("专业选修", 9)],
        total_min=12.0,
    )
    codes = {i.course_code for i in plan_completion_order(p).items}
    assert "M1" in codes
    assert len([c for c in codes if c.startswith("E")]) == 3


def test_electives_are_skipped_when_compulsory_already_covers_the_requirement():
    p = make_program(
        [course("M1", credits=9, terms=[1])]
        + [course("E1", credits=3, category="必修", terms=[2], elective=True)],
        [CreditRule("必修", 9)],
        total_min=9.0,
    )
    codes = {i.course_code for i in plan_completion_order(p).items}
    assert codes == {"M1"}


def test_electives_prefer_earlier_terms():
    """挑课时学期靠前的先选——否则会出现「第 8 学期才开的课被排到第 1 学期」。"""
    p = make_program(
        [course(f"E{i}", credits=3, category="专业选修", terms=[t], elective=True)
         for i, t in ((1, 6), (2, 2), (3, 4))],
        [CreditRule("专业选修", 3)],
        total_min=3.0,
    )
    codes = {i.course_code for i in plan_completion_order(p).items}
    assert codes == {"E2"}   # 第 2 学期那门


def test_course_without_elective_flag_is_compulsory():
    """缺省（老 JSON / 样例数据）一律按必修处理，行为与改动前一致。"""
    p = make_program(
        [course("A", credits=2, terms=[1]), course("B", credits=2, terms=[2])],
        [CreditRule("必修", 4)],
        total_min=4.0,
    )
    codes = {i.course_code for i in plan_completion_order(p).items}
    assert codes == {"A", "B"}
