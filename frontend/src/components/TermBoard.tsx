/**
 * 四年排课板：8 个学期泳道 + 拖拽上下文。
 *
 * 用 @dnd-kit 而不是原生 HTML5 DnD，主要为了三件事：
 *  1. `<DragOverlay>` 能渲染真实卡片，拖动中不掉样式
 *  2. `isOver` 直接给出目标泳道，不需要用 enter/leave 计数器 hack —— 原生写法在这里会闪烁
 *  3. 触屏与键盘可达性开箱即得
 *
 * ⚠️ `activationConstraint: { distance: 6 }` 必须设：不设的话点一下卡片就被判成拖拽，
 *    onClick 永不触发，症状是"点击课程没反应"，很难查。
 */

import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  TouchSensor,
  pointerWithin,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
} from '@dnd-kit/core'
import { useMemo, useState } from 'react'

import type { Conflict, Course, PlanItem, Program } from '@/api/types'
import { courseIndex } from '@/lib/derive'
import { previewDrop, type Preview } from '@/lib/localRules'
import { CourseCardBody } from './CourseCard'
import { LunchTray } from './LunchTray'
import { TermLane } from './TermLane'

interface Props {
  program: Program
  items: PlanItem[]
  conflicts: Conflict[]
  focusCodes: Set<string>
  /** 成绩单里已通过的课号 */
  passedCodes: Set<string>
  /** 尚未排入的课程 —— 与板子共用同一个拖拽上下文，才能从这里拖回学期 */
  unplaced: Course[]
  unscheduled: string[]
  onMove: (courseCode: string, toTerm: number) => void
  onRemove: (courseCode: string) => void
  onFocusCourse: (courseCode: string) => void
}

export function TermBoard({
  program,
  items,
  conflicts,
  focusCodes,
  passedCodes,
  unplaced,
  unscheduled,
  onMove,
  onRemove,
  onFocusCourse,
}: Props) {
  const [activeCode, setActiveCode] = useState<string | null>(null)
  const [overTerm, setOverTerm] = useState<number | null>(null)

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 180, tolerance: 8 } }),
    useSensor(KeyboardSensor),
  )

  const index = useMemo(() => courseIndex(program), [program])

  const { byTerm, conflictCountByCode, worstSeverityByCode, overloadTerms } = useMemo(() => {
    const terms = new Map<number, Course[]>()
    for (let t = 1; t <= program.total_terms; t += 1) terms.set(t, [])
    for (const item of items) {
      const course = index.get(item.course_code)
      if (course && terms.has(item.term)) terms.get(item.term)!.push(course)
    }

    const counts = new Map<string, number>()
    const severity = new Map<string, string | null>()
    const rank: Record<string, number> = { error: 0, warning: 1, info: 2 }
    // 哪些学期真的"需要提示超载"。注意 conflicts 是**上层过滤过的**：
    // 系统生成的默认规划里超载已被滤掉（方案自己就这么排，不是用户的错），
    // 所以这里不能自己判断 credits > limit，要看有没有对应的冲突。
    const overload = new Set<number>()
    for (const conflict of conflicts) {
      // 学期级问题（某学期学分超上限）不属于任何一门课：它的 course_codes
      // 是**整个学期**的课程列表。若照常累加，拖一门课进来就会让该学期
      // 每张卡片都亮红标——用户没法从中认出到底是哪一步出了问题。
      // 这类冲突留给右侧面板展示，不落到单张卡上。
      if (conflict.kind === 'term_overload') {
        if (conflict.term > 0) overload.add(conflict.term)
        continue
      }
      for (const code of conflict.course_codes) {
        counts.set(code, (counts.get(code) ?? 0) + 1)
        const current = severity.get(code) ?? null
        if (current === null || (rank[conflict.severity] ?? 9) < (rank[current] ?? 9)) {
          severity.set(code, conflict.severity)
        }
      }
    }
    return {
      byTerm: terms,
      conflictCountByCode: counts,
      worstSeverityByCode: severity,
      overloadTerms: overload,
    }
  }, [program.total_terms, items, index, conflicts])

  const creditsByTerm = useMemo(() => {
    const map = new Map<number, number>()
    for (const item of items) {
      const course = index.get(item.course_code)
      if (course) map.set(item.term, (map.get(item.term) ?? 0) + course.credits)
    }
    return map
  }, [items, index])

  const activeCourse = activeCode ? index.get(activeCode) : undefined

  /** 拖拽中：对**目标学期**做本地预判，只用于高亮与原因气泡 */
  const previewByTerm = useMemo(() => {
    const map = new Map<number, Preview>()
    if (!activeCourse || overTerm === null) return map
    const current = items.find((i) => i.course_code === activeCourse.code)
    if (current && current.term === overTerm) return map
    map.set(overTerm, previewDrop(program, items, activeCourse, overTerm))
    return map
  }, [activeCourse, overTerm, items, program])

  function handleDragStart(event: DragStartEvent) {
    setActiveCode(String(event.active.id))
  }

  function handleDragOver(event: DragOverEvent) {
    const term = event.over?.data.current?.term
    setOverTerm(typeof term === 'number' ? term : null)
  }

  function handleDragEnd(event: DragEndEvent) {
    const term = event.over?.data.current?.term
    setActiveCode(null)
    setOverTerm(null)
    // ⚠️ 即使本地预判是 blocked 也照常提交 —— 服务端才是权威，
    //    而且演示脚本本身就是要制造冲突
    if (typeof term === 'number') {
      onMove(String(event.active.id), term)
    }
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={pointerWithin}
      onDragStart={handleDragStart}
      onDragOver={handleDragOver}
      onDragEnd={handleDragEnd}
      onDragCancel={() => {
        setActiveCode(null)
        setOverTerm(null)
      }}
    >
      {/* 托盘在板子之前：移除的课要能立刻看见，不用滚过 8 个学期去找 */}
      <LunchTray unplaced={unplaced} unscheduled={unscheduled} />

      <div className="board">
        {Array.from({ length: program.total_terms }, (_, i) => i + 1).map((term) => (
          <TermLane
            key={term}
            term={term}
            courses={byTerm.get(term) ?? []}
            credits={creditsByTerm.get(term) ?? 0}
            limit={program.max_credits_per_term}
            overLimitActive={overloadTerms.has(term)}
            conflictCountByCode={conflictCountByCode}
            worstSeverityByCode={worstSeverityByCode}
            focusCodes={focusCodes}
            passedCodes={passedCodes}
            preview={previewByTerm.get(term) ?? null}
            onRemoveCourse={onRemove}
            onFocusCourse={onFocusCourse}
          />
        ))}
      </div>

      <DragOverlay dropAnimation={null}>
        {activeCourse ? (
          <div style={{ width: 196 }}>
            <CourseCardBody
              course={activeCourse}
              conflictCount={conflictCountByCode.get(activeCourse.code) ?? 0}
              worstSeverity={worstSeverityByCode.get(activeCourse.code) ?? null}
              dragging
            />
          </div>
        ) : null}
      </DragOverlay>
    </DndContext>
  )
}
