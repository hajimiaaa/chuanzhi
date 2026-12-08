/**
 * 顶部关键数字。
 *
 * 「距离毕业还差多少」是一个**单一数字对阈值**的问题 —— 按 dataviz 的选型原则，
 * 这类问题的正确形式是 Hero 数字 + meter，**不是图表**。
 * 堆叠柱留给"每学期负荷"那个真正需要比较的问题。
 */

import { formatCredits, round1 } from '@/lib/format'

interface Props {
  totalEarned: number
  totalMin: number
  errorCount: number
  warningCount: number
  placedCourses: number
  totalCourses: number
  /** 未排入的选修课数量：它们是**可选池**，不必全修，界面上要说清楚 */
  unplacedElective?: number
  /** 未排入的**必修**课数量：必修少一门就是真缺，必须显眼 */
  unplacedCompulsory?: number
  /** 未达标的学分类别（总学分够了也可能有类别不够） */
  unmetCategories?: Array<{ category: string; need: number; have: number }>
}

export function StatTiles({
  totalEarned,
  totalMin,
  errorCount,
  warningCount,
  placedCourses,
  totalCourses,
  unplacedElective = 0,
  unplacedCompulsory = 0,
  unmetCategories = [],
}: Props) {
  const earned = round1(totalEarned)
  const gap = round1(Math.max(totalMin - earned, 0))
  const creditsMet = earned >= totalMin
  // 毕业要求不是"总学分够了"，要同时满足三件事：
  //   ① 总学分够；② 每一类都够；③ 必修课**一门不少**。
  //
  // 第 ③ 条必须单独判：培养方案里必修课的学分总和（55.5）本来就高于最低要求（48），
  // 所以拿掉一门必修后"必修"类仍然显示达标——但必修课是不能互相顶替的，
  // 少一门就是没修完。只看类别会得出"已达毕业要求"这种危险结论。
  const met = creditsMet && unmetCategories.length === 0 && unplacedCompulsory === 0
  const ratio = totalMin > 0 ? Math.min(earned / totalMin, 1) : 1

  return (
    <section className="panel stats">
      <div className="stats__hero">
        <div className="stats__figure tabular">
          {formatCredits(earned)}
          <span className="stats__figure-den muted"> / {formatCredits(totalMin)}</span>
        </div>
        <div className="stats__figure-label">
          已修学分 / 最低要求
          {met ? (
            <>
              <span className="stats__ok"> 已达毕业要求</span>
              {earned > totalMin && (
                <span className="stats__over">
                  {' '}
                  · 超出 {formatCredits(round1(earned - totalMin))}
                </span>
              )}
            </>
          ) : !creditsMet ? (
            <span className="muted"> · 还差 {formatCredits(gap)} 学分</span>
          ) : unplacedCompulsory > 0 ? (
            <span className="stats__bad"> · 有 {unplacedCompulsory} 门必修课未排入</span>
          ) : (
            <span className="stats__bad"> · 总学分够，但有类别未达标</span>
          )}
        </div>

        {/* 缺口优先于"超出"提示：少了必修课还说"超出 9.5"是误导 */}
        {!met && (unmetCategories.length > 0 || unplacedCompulsory > 0) && (
          <div className="stats__hint stats__hint--bad">
            {unplacedCompulsory > 0 &&
              `${unplacedCompulsory} 门必修课未排入——必修课不能互相顶替，需全部修完`}
            {unplacedCompulsory > 0 && unmetCategories.length > 0 && '　·　'}
            {unmetCategories.length > 0 &&
              `未达标：${unmetCategories
                .map((u) => `${u.category} 还差 ${formatCredits(round1(u.need - u.have))}`)
                .join('、')}`}
          </div>
        )}

        {met && earned > totalMin && (
          <div className="stats__hint">
            超出部分来自培养方案本身：必修课安排的总学分就高于毕业最低要求，选修按整门计也会有零头
          </div>
        )}
        <div className="stats__rail" aria-hidden="true">
          <div className="stats__fill" style={{ width: `${ratio * 100}%` }} />
        </div>
      </div>

      <div className="stats__tiles">
        <div className="tile">
          <div className="tile__value tabular">
            {placedCourses}
            <span className="muted"> / {totalCourses}</span>
          </div>
          <div className="tile__label">已排课程</div>
          {unplacedElective > 0 && (
            <div className="tile__hint">
              其余 {unplacedElective} 门属选修池，不必全修
            </div>
          )}
        </div>
        <div className="tile">
          <div className={`tile__value tabular ${errorCount > 0 ? 'tile__value--bad' : ''}`}>
            {errorCount}
          </div>
          <div className="tile__label">错误</div>
        </div>
        <div className="tile">
          <div className={`tile__value tabular ${warningCount > 0 ? 'tile__value--warn' : ''}`}>
            {warningCount}
          </div>
          <div className="tile__label">警告</div>
        </div>
      </div>
    </section>
  )
}
