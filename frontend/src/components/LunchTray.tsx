/**
 * 未排入的课程（以及后端 `unscheduled` 里排不下的课）。
 *
 * 这里就是"课程库"：从板子上移除的课会落回这里，再从这儿拖回任意学期。
 *
 * 分成两段，因为两者的**约束完全不同**：
 *   · 必修 —— 少一门就是没修完，红色标出，且不能互相顶替；
 *   · 选修池 —— 不必全修，修够学分要求即可。
 * 混在一起列会让人以为"差了 22 门都要补"。
 *
 * 放在排课板**上方**而不是下方：8 个学期把板子拉得很长，
 * 托盘压在底部要滚很久才看得见——用户移除一门课之后找不到它，正是这里要解决的问题。
 */

import { useDraggable } from '@dnd-kit/core'

import type { Course } from '@/api/types'
import { formatCredits } from '@/lib/format'

function TrayChip({ course }: { course: Course }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: course.code,
    data: { fromTerm: null },
  })

  return (
    <div
      ref={setNodeRef}
      className={`chip chip--draggable ${isDragging ? 'chip--dragging' : ''}`}
      title={`${course.name} · ${formatCredits(course.credits)} 学分`}
      {...attributes}
      {...listeners}
    >
      <span className="tabular">{course.code}</span>
      <span className="chip__name">{course.name}</span>
      <span className="muted tabular">{formatCredits(course.credits)}</span>
    </div>
  )
}

interface Props {
  /** 培养方案里所有尚未排入的课程 */
  unplaced: Course[]
  /** 后端明确说排不下的课程代码（planner 的 unscheduled） */
  unscheduled: string[]
}

export function LunchTray({ unplaced, unscheduled }: Props) {
  if (unplaced.length === 0 && unscheduled.length === 0) return null

  const compulsory = unplaced.filter((c) => !c.elective)
  const elective = unplaced.filter((c) => c.elective)

  return (
    <section className={`tray ${compulsory.length > 0 ? 'tray--alert' : ''}`}>
      <header className="tray__head">
        <span className="panel__title">
          未排入 · {unplaced.length}
          {compulsory.length > 0 && (
            <span className="tray__alert"> · 其中 {compulsory.length} 门必修</span>
          )}
        </span>
        <span className="muted tiny">拖到任意学期即可加入</span>
      </header>

      {unscheduled.length > 0 && (
        <div className="tray__note">
          <span className="badge">排不下</span>
          <span className="small secondary">
            {unscheduled.join('、')} —— 后端规划器无法在学制内为这些课找到位置
          </span>
        </div>
      )}

      {compulsory.length > 0 && (
        <>
          <div className="tray__group tray__group--alert">
            必修（{compulsory.length}）—— 不能互相顶替，需全部修完
          </div>
          <div className="tray__body">
            {compulsory.map((course) => (
              <TrayChip key={course.code} course={course} />
            ))}
          </div>
        </>
      )}

      {elective.length > 0 && (
        <>
          <div className="tray__group">
            选修池（{elective.length}）—— 不必全修，修够学分要求即可
          </div>
          <div className="tray__body">
            {elective.map((course) => (
              <TrayChip key={course.code} course={course} />
            ))}
          </div>
        </>
      )}

      {unplaced.length === 0 && <span className="muted small">全部课程都已排入</span>}
    </section>
  )
}