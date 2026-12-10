#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
课径 CoursePath —— 路径规划。

`plan_completion_order`：对尚未修读的课程做拓扑排序，再按开课学期与学期负荷上限
贪心分配到各学期，生成一份**可行**的补修顺序。

刻意不返回 `list[PlanItem]`：先修成环、或学期内排不下时，纯列表会把排不下的课
静默丢掉，前端看到一份"完整计划"却缺课 —— 又是一次静默假阴性。因此返回
`PlanSuggestion`，用 `unscheduled` 把失败显式暴露出来。

`analyze_credits`：把「已修成绩单 + 目标培养方案」分成四类——
已认定 / 需重修 / 需补修 / 待认定。**这是 MVP「学分折抵核算」里不需要
《学分认定管理办法》的那一半**：课程号能对上的，算得出来；对不上的（原专业课程），
只能标成「待认定」，等学校那份认定办法。

本轮不做最优化（不加"最少学期数"之类的目标函数），留待后续迭代。

用法:
    suggestion = plan_completion_order(program, completed=())
    analysis = analyze_credits(program, completed)

依赖: 仅标准库 + app.models
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from app.models import PlanItem, Program

# 课程名归一化时去掉的字符：空白、全/半角标点、括号本身。
# **不去掉括号里的内容** —— 「高等数学A(一)」和「高等数学A(二)」必须保持可区分。
_NAME_NOISE = re.compile(r"[\s·．.。,，、;；:：!！?？\"'“”‘’()（）\[\]【】_\-—]+")


@dataclass(frozen=True)
class PlanSuggestion:
    items: tuple = ()
    unscheduled: tuple = ()
    notes: tuple = ()

    def to_dict(self) -> dict:
        return {
            "items": [i.to_dict() for i in self.items],
            "unscheduled": list(self.unscheduled),
            "notes": list(self.notes),
        }


# ---------- 学分认定：补修 / 重修清单 ----------


@dataclass(frozen=True, slots=True)
class CreditCase:
    """清单里的一门课。`name` 为空表示这门课不在目标培养方案的课程库里。"""

    course_code: str
    name: str
    credits: float
    category: str = ""
    grade: Any = None
    terms: tuple[int, ...] = ()
    prerequisites: tuple[str, ...] = ()
    # 是否是选修池里的课。选修不必全修，只修够学分即可——
    # 不区分的话，「需补修」会把整个选修池都列进去。
    elective: bool = False

    def to_dict(self) -> dict:
        return {
            "course_code": self.course_code,
            "name": self.name,
            "credits": self.credits,
            "category": self.category,
            "grade": self.grade,
            "terms": list(self.terms),
            "prerequisites": list(self.prerequisites),
            "elective": self.elective,
        }


@dataclass(frozen=True)
class CreditAnalysis:
    """五类清单 + 补修顺序。

    刻意分开返回，而不是合成一个"还需要修 N 门"的数字：
    每一类对学生意味着不同的动作（不用管 / 去教务处确认 / 重修 / 补修 / 去问），
    合并掉任何一类都会变成误导。

    `possible_overlap` 是**置信度中**的一类：课名与学分都对得上、但课号不同。
    我们不判断它"能不能折抵"——那需要学校的认定办法——只把它单独列出来，
    动作是"带成绩单去教务处确认"。
    """

    recognized: tuple[CreditCase, ...] = ()        # 课号相同且已通过（高置信）
    retake: tuple[CreditCase, ...] = ()            # 课号相同但未通过（高置信）
    possible_overlap: tuple[CreditCase, ...] = ()  # 同名同学分、课号不同（中置信，需确认）
    remedial: tuple[CreditCase, ...] = ()          # 目标方案要求、成绩单里对不上（高置信）
    pending: tuple[CreditCase, ...] = ()           # 成绩单里的原专业课程（低置信，不在本方案）
    suggested: PlanSuggestion = PlanSuggestion()
    notes: tuple[str, ...] = ()
    program_credits: float = 0.0
    total_min_credits: float = 0.0
    # 选修课还差多少学分。选修是可选池，不必全修，
    # 所以它不进 remedial，单独给一个数字。
    elective_remaining: float = 0.0
    # 必修部分的学分合计。守恒关系建立在它上面：
    # 前三类 + remedial == required_credits（含选修池就不成立了）。
    required_credits: float = 0.0

    def summary(self) -> dict:
        return {
            "recognized": len(self.recognized),
            "retake": len(self.retake),
            "possible_overlap": len(self.possible_overlap),
            "remedial": len(self.remedial),
            "pending": len(self.pending),
            "recognized_credits": round(sum(c.credits for c in self.recognized), 1),
            "retake_credits": round(sum(c.credits for c in self.retake), 1),
            "possible_overlap_credits": round(sum(c.credits for c in self.possible_overlap), 1),
            "remedial_credits": round(sum(c.credits for c in self.remedial), 1),
            "pending_credits": round(sum(c.credits for c in self.pending), 1),
            "program_credits": round(self.program_credits, 1),
            "total_min_credits": round(self.total_min_credits, 1),
            "elective_remaining_credits": round(self.elective_remaining, 1),
            "required_credits": round(self.required_credits, 1),
        }

    def to_dict(self) -> dict:
        return {
            "summary": self.summary(),
            "recognized": [c.to_dict() for c in self.recognized],
            "retake": [c.to_dict() for c in self.retake],
            "possible_overlap": [c.to_dict() for c in self.possible_overlap],
            "remedial": [c.to_dict() for c in self.remedial],
            "pending": [c.to_dict() for c in self.pending],
            "suggested": self.suggested.to_dict(),
            "notes": list(self.notes),
        }


def normalize_course_name(name: str) -> str:
    """课程名归一化：全角转半角、去空白与标点、小写。

    只做**确定性的字符归一化**，不做任何语义猜测（不去「(一)」这类序号，
    也不做同义词替换）——它的唯一用途是「同一门课在不同专业里写法略有差异」的匹配。
    """
    text = unicodedata.normalize("NFKC", name or "")
    return _NAME_NOISE.sub("", text).lower()


def _case_from_course(course, grade=None) -> CreditCase:
    return CreditCase(
        course_code=course.code,
        name=course.name,
        credits=course.credits,
        category=course.category,
        grade=grade,
        terms=course.terms,
        prerequisites=course.prerequisites,
        elective=getattr(course, "elective", False),
    )


def analyze_credits(program: Program, completed=()) -> CreditAnalysis:
    """把成绩单与目标培养方案对照，分成五类。

    匹配分两遍，顺序不能反：
      1. **课号相同** —— 高置信，直接归入 已认定 / 需重修；
      2. **课名 + 学分都相同、但课号不同** —— 中置信，归入「可能可折抵」。
         这一层解决的是跨专业转学：公共课（高数、英语、体育、思政）在原专业
         往往有另一套课号，只按课号匹配会把它们全部误判成「需补修」。

    **仍然不做的判断**：这些同名课到底能不能折抵。那需要学校的《学分认定管理办法》，
    我们只把它们单独列出来，动作是「带成绩单去教务处确认」，不并进已认定。

    学分守恒：`recognized + retake + possible_overlap + remedial` 的学分之和
    恒等于培养方案总学分（`pending` 是成绩单里不属于本方案的课，单独统计、不参与守恒）。
    """
    by_code = program.by_code()

    # 同一课号在成绩单里出现多次时，任一条通过即视为通过（重修过的学生就是这样）
    best = {}
    duplicates = set()
    for item in completed:
        code = item.course_code
        if code not in best:
            best[code] = item
            continue
        duplicates.add(code)
        if item.passed and not best[code].passed:
            best[code] = item

    # 课名索引：同一个名字出现多次时取第一门（课程顺序稳定，结果确定）
    name_index = {}
    for course in program.courses:
        key = normalize_course_name(course.name)
        if key and key not in name_index:
            name_index[key] = course

    recognized, retake, possible_overlap, pending = [], [], [], []
    matched_codes = set()  # 已被某个成绩单条目录用掉的方案课程

    entries = [(code, best[code]) for code in sorted(best)]

    # 第一遍：课号完全相同
    for code, item in entries:
        course = by_code.get(code)
        if course is None:
            continue
        matched_codes.add(code)
        (recognized if item.passed else retake).append(_case_from_course(course, item.grade))

    # 第二遍：课号对不上，尝试「同名 + 同学分」
    for code, item in entries:
        if code in by_code:
            continue
        twin = name_index.get(normalize_course_name(item.name)) if item.name else None
        same_credits = twin is not None and abs(twin.credits - item.credits) < 1e-6
        if twin is not None and same_credits and twin.code not in matched_codes:
            matched_codes.add(twin.code)
            possible_overlap.append(_case_from_course(twin, item.grade))
            continue
        # 对不上：原专业独有课程，只能待认定
        pending.append(
            CreditCase(
                course_code=code,
                name=item.name,
                credits=item.credits,
                grade=item.grade,
            )
        )

    # 「需补修」只列**必修**课。选修课是可选池：方案里列 79 学分、
    # 要求只有 27 学分，把它们全算进"要补的课"会得出「需补修 157 学分」
    # 这种吓人且错误的数字——学生根本不需要修完池子里每一门。
    missed = [c for code, c in by_code.items() if code not in matched_codes]
    remedial = [
        _case_from_course(course)
        for course in sorted(
            (c for c in missed if not getattr(c, "elective", False)),
            key=lambda c: (c.terms[0] if c.terms else 99, c.code),
        )
    ]

    # 选修还差多少学分：按类别算「要求 - 已认定/可折抵/重修覆盖到的」
    matched_all = recognized + retake + possible_overlap
    elective_remaining = 0.0
    for rule in program.credit_rules:
        has_elective = any(
            getattr(c, "elective", False) and c.category == rule.category
            for c in program.courses
        )
        if not has_elective:
            continue
        # 三类贡献都要减掉，否则会重复计算：
        #   ① 已认定/可折抵/重修覆盖到的（按整个类别算，不只算选修）
        #   ② 已列进「需补修」的必修课——那些已经在另一个清单里告诉用户了
        # 剩下的才是"还需要从选修池里挑多少学分"。
        covered = sum(
            c.credits for c in matched_all if c.category == rule.category
        )
        in_remedial = sum(
            c.credits for c in remedial if c.category == rule.category
        )
        elective_remaining += max(0.0, rule.min_credits - covered - in_remedial)
    elective_remaining = round(elective_remaining, 1)

    notes = []
    if duplicates:
        notes.append(
            f"成绩单里有 {len(duplicates)} 门课程重复出现，已按「任一条通过即视为通过」合并"
        )
    if remedial:
        notes.append(f"{len(remedial)} 门必修课在成绩单里对不上，需要补修")
    if elective_remaining > 0:
        notes.append(
            f"选修课还需自选约 {elective_remaining} 学分——"
            "培养方案里的选修是可选池，从中挑够即可，不必全修"
        )
    if possible_overlap:
        notes.append(
            f"{len(possible_overlap)} 门课程与原专业同名同学分、但课号不同，"
            "记为「可能可折抵」，需带成绩单到教务处认定"
        )
    if retake:
        notes.append(f"{len(retake)} 门课程已修未通过，需要重修")
    if pending:
        notes.append(
            f"{len(pending)} 门已修课程不在本培养方案课程库中，且无同名同学分的对应课，"
            "当前记为「待认定」"
        )

    return CreditAnalysis(
        recognized=tuple(recognized),
        retake=tuple(retake),
        possible_overlap=tuple(possible_overlap),
        remedial=tuple(remedial),
        pending=tuple(pending),
        suggested=plan_completion_order(program, completed=tuple(best.values())),
        notes=tuple(notes),
        program_credits=sum(c.credits for c in program.courses),
        total_min_credits=program.total_min_credits,
        elective_remaining=elective_remaining,
        required_credits=round(sum(c.credits for c in program.courses
                                   if not getattr(c, "elective", False)), 1),
    )


def _topological_order(active: dict, available: set):
    """Kahn 拓扑排序。返回 (有序代码列表, 环内代码列表)。不递归，环不会导致爆栈。"""
    indegree = {}
    dependents = {}
    for code, course in active.items():
        pending = [p for p in course.prerequisites if p not in available and p in active]
        indegree[code] = len(pending)
        for p in pending:
            dependents.setdefault(p, []).append(code)

    queue = sorted(code for code, deg in indegree.items() if deg == 0)
    order = []
    while queue:
        code = queue.pop(0)
        order.append(code)
        newly = []
        for dep in dependents.get(code, []):
            indegree[dep] -= 1
            if indegree[dep] == 0:
                newly.append(dep)
        if newly:
            queue = sorted(queue + newly)

    stuck = sorted(set(active) - set(order))
    return order, stuck


def _pick_electives(program: Program, by_code, active, done, blocked) -> list[str]:
    """按各课程类别的最低学分要求，从选修池里挑够数量的课。

    挑课顺序用「最早开课学期 + 课号」：学期靠前的先选，让候选课落在能上的学期，
    避免出现「只剩第 8 学期才开的课，却被排到第 1 学期」这类假冲突。
    返回被选中的课号；没被选中的仍留在课程库，前端会列在「未排入」里。
    """
    required = {r.category: r.min_credits for r in program.credit_rules}
    picked: list[str] = []

    for category, need in sorted(required.items()):
        have = sum(c.credits for c in active.values() if c.category == category)
        if have >= need:
            continue
        pool = sorted(
            (
                c for c in by_code.values()
                if c.elective
                and c.category == category
                and c.code not in done
                and c.code not in blocked
                and c.code not in active
            ),
            key=lambda c: (c.terms[0] if c.terms else 99, c.code),
        )
        for course in pool:
            if have >= need:
                break
            picked.append(course.code)
            have += course.credits

    return picked


def plan_completion_order(program: Program, completed=(), max_credits_per_term=None) -> PlanSuggestion:
    by_code = program.by_code()
    done = {c.course_code for c in completed if c.passed}
    cap = max_credits_per_term if max_credits_per_term is not None else program.max_credits_per_term
    cap = round(cap or 0, 1)

    notes = []
    unscheduled = []
    blocked = {}

    for code, course in sorted(by_code.items()):
        if code in done:
            continue
        for prereq in course.prerequisites:
            if prereq not in done and prereq not in by_code:
                blocked[code] = f"先修课「{prereq}」不在课程库中且未修读"
                break

    # 必修课全部排；选修课是可选池，只补到学分要求为止。
    # 官方方案里「专业选修至少选 9 学分」而表里列了 27 学分——把整池排进四年
    # 会得出一个学生根本不可能（也不需要）修完的规划。
    active = {
        c: by_code[c]
        for c in sorted(by_code)
        if c not in done and c not in blocked and not by_code[c].elective
    }
    chosen_elective = _pick_electives(program, by_code, active, done, blocked)
    for code in chosen_elective:
        active[code] = by_code[code]
    if chosen_elective:
        notes.append(
            f"选修课按学分要求挑了 {len(chosen_elective)} 门排入；"
            f"其余选修课仍在课程库里，可自行拖入"
        )

    for code, reason in sorted(blocked.items()):
        unscheduled.append(code)
        notes.append(f"课程「{code}」无法排课：{reason}")

    order, stuck = _topological_order(active, done)
    for code in stuck:
        unscheduled.append(code)
        notes.append(f"课程「{code}」位于循环先修链中，无法确定修读顺序")

    assigned = {}
    term_credits = {}
    over_cap_noted: set[int] = set()

    for code in order:
        course = by_code[code]

        prereq_terms = []
        unplaced_prereq = False
        for prereq in course.prerequisites:
            if prereq in done:
                continue
            if prereq in assigned:
                prereq_terms.append(assigned[prereq])
            else:
                unplaced_prereq = True
        if unplaced_prereq:
            unscheduled.append(code)
            notes.append(f"课程「{code}」无法排课：其先修课未能排入任何学期")
            continue

        earliest = max(prereq_terms) + 1 if prereq_terms else 1
        allowed = course.terms or tuple(range(1, program.total_terms + 1))

        placed = None
        blocked_by_cap = False
        for term in allowed:
            if term < earliest or term > program.total_terms:
                continue
            if cap > 0 and round(term_credits.get(term, 0.0) + course.credits, 1) > cap:
                blocked_by_cap = True
                continue
            placed = term
            break

        # 培养方案本身在某个学期安排的课量就可能超过校级上限（实测有专业第 6 学期
        # 排了 54 学分）。那不是"这门课不存在"——是学生选课时要自己取舍。
        # 所以撞上限时仍然排进去，只如实提示；把课标成"排不进"才是真的误导。
        if placed is None and blocked_by_cap and cap > 0:
            candidates = [t for t in allowed if earliest <= t <= program.total_terms]
            if candidates:
                placed = min(candidates, key=lambda t: term_credits.get(t, 0.0))
                if placed not in over_cap_noted:
                    over_cap_noted.add(placed)
                    notes.append(
                        f"第 {placed} 学期按培养方案排入 "
                        f"{round(term_credits.get(placed, 0.0) + course.credits, 1)} 学分，"
                        f"超过每学期 {cap} 学分上限——选课时需自行取舍，课程本身有效"
                    )

        if placed is None:
            unscheduled.append(code)
            if earliest > program.total_terms:
                notes.append(
                    f"课程「{code}」无法排课：先修课最早在第 {earliest - 1} 学期完成，"
                    f"之后修读本课会超出 {program.total_terms} 个学期的学制"
                )
            elif blocked_by_cap:
                notes.append(f"课程「{code}」无法排课：受每学期 {cap} 学分上限限制排不下")
            else:
                offered = "、".join(str(t) for t in course.terms) if course.terms else "任意"
                notes.append(
                    f"课程「{code}」无法排课：其开课学期（{offered}）晚于先修课可完成的时间"
                )
            continue

        assigned[code] = placed
        term_credits[placed] = round(term_credits.get(placed, 0.0) + course.credits, 1)

    items = tuple(
        sorted(
            (PlanItem(course_code=code, term=term) for code, term in assigned.items()),
            key=lambda i: (i.term, i.course_code),
        )
    )

    if not notes:
        notes.append(
            f"已排出 {len(items)} 门课，分布在 {len(term_credits)} 个学期；"
            f"每学期学分不超过 {cap if cap > 0 else '未设上限'}"
        )

    return PlanSuggestion(
        items=items,
        unscheduled=tuple(sorted(set(unscheduled))),
        notes=tuple(notes),
    )
