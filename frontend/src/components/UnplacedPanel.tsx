/**
 * 未排入的课程。
 *
 * 起因很具体：用户把一门必修课从板上移除后，**没有任何入口把它加回来**——
 * 板上没有，课程库里也看不到，只能"清空 + 恢复样例"重来。
 *
 * 这个面板把"板子外还有哪些课"摊开给人看，并且分两段：
 *
 *   - **必修**：少一门就是没修完，用红色标出，排在前面；
 *   - **选修池**：本来就不必全修，灰色，排后面。
 *
 * 点一下即按该课的官方开课学期加回板上（没有官方学期就放第 1 学期），
 * 之后照常拖动。不做"选哪个学期"的下拉——加回来是第一位的，调整是第二步。
 */

import { useMemo } from 'react'

import type { Course, PlanItem, Program } from '@/api/types'
import { formatCredits, termLabel } from '@/lib/format'

interface Props {
  program: Program
  items: PlanItem[]
  onAdd: (courseCode: string, term: number) => void
}

export function UnplacedPanel({ program, items, onAdd }: Props) {
  const { compulsory, elective } = useMemo(() => {
    const placed = new Set(items.map((i) => i.course_code))
    const left = program.courses.filter((c) => !placed.has(c.code))
    return {
      compulsory: left.filter((c) => !c.elective),
      elective: left.filter((c) => c.elective),
    }
  }, [program.courses, items])

  const total = compulsory.length + elective.length
  if (total === 0) return null

  const targetTerm = (c: Course) => c.terms[0] ?? 1

  return (
    <details className={`unplaced ${compulsory.length > 0 ? 'unplaced--alert' : ''}`}>
      <summary className="unplaced__summary">
        <span className="unplaced__title">
          未排入 {total} 门
          {compulsory.length > 0 && (
            <span className="unplaced__alert"> · 其中 {compulsory.length} 门必修</span>
          )}
        </span>
        <span className="muted tiny">点击展开 · 点课程可加回板上</span>
      </summary>

      {compulsory.length > 0 && (
        <>
          <div className="unplaced__group unplaced__group--alert">
            必修（{compulsory.length}）—— 不能互相顶替，需全部修完
          </div>
          <ul className="unplaced__list">
            {compulsory.map((c) => (
              <li key={c.code}>
                <span className="tabular unplaced__code">{c.code}</span>
                <span className="unplaced__name">{c.name}</span>
                <span className="muted tabular tiny">{formatCredits(c.credits)} 学分</span>
                <button className="btn tiny" onClick={() => onAdd(c.code, targetTerm(c))}>
                  加到{termLabel(targetTerm(c))}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {elective.length > 0 && (
        <>
          <div className="unplaced__group">
            选修池（{elective.length}）—— 不必全修，按需挑够学分即可
          </div>
          <ul className="unplaced__list">
            {elective.map((c) => (
              <li key={c.code}>
                <span className="tabular unplaced__code">{c.code}</span>
                <span className="unplaced__name">{c.name}</span>
                <span className="muted tabular tiny">{formatCredits(c.credits)} 学分</span>
                <button className="btn tiny" onClick={() => onAdd(c.code, targetTerm(c))}>
                  加到{termLabel(targetTerm(c))}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  )
}
