/**
 * 主线闭环：选专业 → 拖拽排课 → 实时校验 → 学分进度 → AI 解读。
 *
 * 初始态是「后端算出的可行解」而不是空规划 —— 见 useValidation 的注释。
 * 演示叙事因此是：打开就是干净的 → 拖错一门 → 立刻冒红 → 拖回去 → 红消失。
 */

import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { describeError } from '@/api/client'
import { getMajors, getPrograms } from '@/api/endpoints'
import type { Conflict, MajorsDoc, PlanIn, ProgramSummary } from '@/api/types'
import { AppShell, type AppView } from '@/components/AppShell'
import { BackendBanner } from '@/components/BackendBanner'
import { ConflictPanel, type FocusState } from '@/components/ConflictPanel'
import { CoveragePanel } from '@/components/CoveragePanel'
import { CreditGapView } from '@/components/CreditGapView'
import { CreditMeters } from '@/components/CreditMeters'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { ExplainPanel } from '@/components/ExplainPanel'
import { MajorPicker } from '@/components/MajorPicker'
import { RulesView } from '@/components/RulesView'
import { StatTiles } from '@/components/StatTiles'
import { TermBoard } from '@/components/TermBoard'
import { useHealth } from '@/hooks/useHealth'
import { useProgram } from '@/hooks/useProgram'
import { useValidation } from '@/hooks/useValidation'
import { computeCredits, courseIndex, unplacedCourses } from '@/lib/derive'
import { loadPlan } from '@/lib/planStorage'
import { PlanProvider, usePlan } from '@/state/PlanContext'
import { sortItems } from '@/state/planReducer'

/*
 * ECharts 单独懒加载：按需引入后仍是 179 kB(gzip)，而图表在侧栏偏下位置，
 * 没必要让它阻塞首屏。它本来就被 manualChunks 切成了独立 chunk，
 * 这里只是让它从"首屏就下载"变成"进入视口附近才下载"。
 */
/** 记住上次选的专业：否则每次打开都回到按 id 排第一的那个，用户会以为自己的选择丢了 */
const PROGRAM_KEY = 'kepath.programId'

const TermChart = lazy(() =>
  import('@/components/TermChart').then((module) => ({ default: module.TermChart })),
)

export default function App() {
  const health = useHealth()
  const [programs, setPrograms] = useState<ProgramSummary[]>([])
  const [majors, setMajors] = useState<MajorsDoc | null>(null)
  const [currentId, setCurrentId] = useState<string | null>(null)
  const [loadError, setLoadError] = useState('')
  // 首次进入（本地没有记录过专业）不默认替用户选「产品设计」，而是先让用户选专业；
  // 这个开关允许还没选专业时先看「转专业规则」（认知入口不依赖培养方案）。
  const [landingRules, setLandingRules] = useState(false)

  useEffect(() => {
    if (health.status !== 'ok') return
    const controller = new AbortController()

    Promise.all([
      getPrograms({ signal: controller.signal }),
      getMajors({ signal: controller.signal }),
    ])
      .then(([list, doc]) => {
        if (controller.signal.aborted) return
        setPrograms(list.items)
        setMajors(doc)
        setLoadError('')
        // 优先用上次选的专业；没有记录时**不默认**替用户选第一个专业，
        // 而是停在选专业页（评审实测：默认给「产品设计」会让人以为网站没有自己的专业）
        const saved = localStorage.getItem(PROGRAM_KEY)
        const restored = saved && list.items.some((item) => item.id === saved) ? saved : null
        setCurrentId((current) => current ?? restored ?? null)
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return
        setLoadError(describeError(cause))
      })

    return () => controller.abort()
  }, [health.status])

  useEffect(() => {
    if (currentId) localStorage.setItem(PROGRAM_KEY, currentId)
  }, [currentId])

  /** 上传解析成功后重新拉一次方案列表 —— 新方案已经落盘，重取即可看到 */
  const refreshPrograms = useCallback(() => {
    getPrograms()
      .then((list) => setPrograms(list.items))
      .catch(() => {
        /* 刷新失败不打断用户：他手上的方案还能用 */
      })
  }, [])

  return (
    <div className="shell">
      <ErrorBoundary>
        {health.status === 'down' && <BackendBanner error={health.error} onRetry={health.retry} />}
        {health.status === 'checking' && (
          <div className="shell__bar">
            <h1 className="shell__title">课径 CoursePath</h1>
            <span className="muted small">正在连接后端…</span>
          </div>
        )}
        {health.status === 'ok' && !majors && (
          <>
            <div className="shell__bar">
              <h1 className="shell__title">课径 CoursePath</h1>
              <span className="muted small">{loadError ? '加载失败' : '正在加载培养方案…'}</span>
            </div>
            {loadError && (
              <div className="panel" style={{ margin: 24 }}>
                <p className="secondary small">{loadError}</p>
              </div>
            )}
          </>
        )}
        {health.status === 'ok' && majors && !currentId && (
          <>
            <header className="shell__bar">
              <h1 className="shell__title">课径 CoursePath</h1>
              <span className="muted small">
                {landingRules ? '转专业之前，先查清规则' : '先选你的专业'}
              </span>
              <span className="shell__spacer" />
              <button className="btn tiny" onClick={() => setLandingRules((open) => !open)}>
                {landingRules ? '← 返回选择专业' : '不选专业，先查转专业规则 →'}
              </button>
              <span className="badge badge--mono">
                {!health.data || health.data.llm.mode === 'mock'
                  ? 'LLM: mock'
                  : `LLM: ${health.data.llm.provider}`}
              </span>
            </header>
            {landingRules ? (
              <RulesView />
            ) : (
              <main className="landing">
                <div className="landing__intro">
                  <h2 className="landing__title">你是哪个专业的？</h2>
                  <p className="secondary small">
                    培养方案、学分进度、补修核算都按你选的专业来算。
                    已接入教务处公示的 2023 级培养方案；找不到自己的专业可以上传 PDF，
                    或者先看转专业规则。
                  </p>
                  <p className="muted tiny">
                    选过一次之后会记住，下次打开直接进入。
                  </p>
                </div>
                <div className="landing__picker">
                  <MajorPicker
                    doc={majors}
                    programs={programs}
                    currentId={null}
                    showAll
                    onPick={setCurrentId}
                    onImported={(summary) => {
                      refreshPrograms()
                      setCurrentId(summary.id)
                    }}
                  />
                </div>
              </main>
            )}
          </>
        )}
        {health.status === 'ok' && currentId && majors && (
          <PlanProvider key={currentId} programId={currentId}>
            <Workbench
              currentId={currentId}
              programs={programs}
              majors={majors}
              onPick={setCurrentId}
              onRefreshPrograms={refreshPrograms}
              health={health.data}
            />
          </PlanProvider>
        )}
      </ErrorBoundary>
    </div>
  )
}

interface WorkbenchProps {
  currentId: string
  programs: ProgramSummary[]
  majors: MajorsDoc
  onPick: (programId: string) => void
  onRefreshPrograms: () => void
  health: ReturnType<typeof useHealth>['data']
}

function Workbench({ currentId, programs, majors, onPick, onRefreshPrograms, health }: WorkbenchProps) {
  const { history, dispatch, canUndo, canRedo, isDirty } = usePlan()
  const { program, samplePlan, status, error } = useProgram(currentId)
  const validation = useValidation(program, history.current)

  // 「用户是否在本会话里动过板子」——和 isDirty 不是一回事。
  //
  // isDirty 比的是「当前规划 vs 基线」，两种情况都会为真：
  //   ① 用户确实拖了课；
  //   ② 本地存档来自旧版本（规划器改过、基线变了），内容天然对不上。
  // ② 会让用户什么都没做就看到超载警告——正是要避免的。
  // 所以单独记一个"本会话动过"，只由真实操作置位。
  const [touched, setTouched] = useState(false)
  const [focus, setFocus] = useState<FocusState | null>(null)
  const [courseFilter, setCourseFilter] = useState<string | null>(null)
  const [explainOpen, setExplainOpen] = useState(false)
  // 视图状态放在 Workbench 内、PlanProvider 之下：切到认知入口再切回来，
  // 排课编辑状态与撤销栈都还在。放到 App 层会卸载 Provider，拖了半天的课全丢。
  const [view, setView] = useState<AppView>('plan')
  const seededRef = useRef<string | null>(null)

  // 用后端算出的可行解做初始态与基线 —— 空规划会让开局一次冒出 5 条学分缺口
  useEffect(() => {
    if (!program || !samplePlan || seededRef.current === program.id) return
    seededRef.current = program.id
    dispatch({
      type: 'REPLACE_PLAN',
      plan: { programId: program.id, items: samplePlan.items, completed: [] },
      origin: 'sample',
      asBaseline: true,
    })

    // 本地存档：放在基线之后恢复，所以「恢复样例规划」仍然回到后端算出的可行解，
    // 而不是回到上次退出时的状态。
    const saved = loadPlan(program.id)
    if (saved && (saved.items.length > 0 || saved.completed.length > 0)) {
      dispatch({ type: 'REPLACE_PLAN', plan: saved, origin: 'manual' })
    }
  }, [program, samplePlan, dispatch])

  const conflicts = validation.result?.conflicts ?? []
  const summary = validation.result?.summary ?? null

  const credits = useMemo(
    () => (program ? computeCredits(program, history.current.items) : null),
    [program, history.current.items],
  )

  const unplaced = useMemo(
    () => (program ? unplacedCourses(program, history.current.items) : []),
    [program, history.current.items],
  )

  const focusCodes = useMemo(() => new Set(focus?.courseCodes ?? []), [focus])

  // 成绩单里已通过的课：在板上标灰，避免"培养方案全量"被读成"你还要再修一遍"
  const passedCodes = useMemo(
    () =>
      new Set(
        history.current.completed.filter((item) => item.passed).map((item) => item.course_code),
      ),
    [history.current.completed],
  )

  // 基线（后端算出的样例规划）里每学期的学分量。
  // 用来判断某一条「学期超载」是不是本来就超——培养方案自己就会在某学期排 35 学分，
  // 用户拖动一门课之后不该把那两条旧警告一并弹出来。
  const baselineTermLoad = useMemo(() => {
    const map = new Map<number, number>()
    if (!program) return map
    const creditsByCode = new Map(program.courses.map((c) => [c.code, c.credits]))
    for (const item of history.baseline.items) {
      map.set(item.term, (map.get(item.term) ?? 0) + (creditsByCode.get(item.course_code) ?? 0))
    }
    return map
  }, [program, history.baseline.items])

  // 成绩单已通过的课仍在培养方案的全量布局里，后端会为它们报
  // 「已修读通过，无需再排入规划」。这不是用户的操作错误，而是两套数据叠加的
  // 正常结果——界面上过滤掉这层噪声（否则载入成绩单后会一次冒出 17 条警告）。
  const visibleConflicts = useMemo(() => {
    const list = conflicts.filter(
      (item) =>
        !(item.kind === 'duplicate_course' && passedCodes.has(item.course_codes[0] ?? '')),
    )
    // 系统生成的默认规划里，培养方案本身在某一学期安排的课量就可能超过校级上限
    // （实测有专业第 1 学期排 35 学分）。用户什么都没做，却看到「警告」，
    // 只会怀疑自己哪里搞错了。
    if (!touched) return list.filter((item) => item.kind !== 'term_overload')

    // 用户动过之后，也不是所有超载都要提示：
    // 只有**比基线更满**的学期才算他造成的——拖走一门课不该让
    // 原本就超的两个学期重新亮起警告。
    return list.filter((item) => {
      if (item.kind !== 'term_overload') return true
      const base = baselineTermLoad.get(item.term) ?? 0
      return (item.actual ?? 0) > base + 1e-9
    })
  }, [conflicts, passedCodes, touched, baselineTermLoad])

  const visibleSummary = useMemo(() => {
    if (!summary) return null
    const hidden = conflicts.length - visibleConflicts.length
    return {
      ...summary,
      warning: Math.max(summary.warning - hidden, 0),
      total: Math.max(summary.total - hidden, 0),
    }
  }, [summary, conflicts.length, visibleConflicts.length])

  const explainBody = useMemo<PlanIn>(
    () => ({
      program_id: currentId,
      items: sortItems(history.current.items),
      completed: history.current.completed,
      // 与冲突面板保持同一口径：用户没改动过时，学期超载不算问题
      suppress_overload: !isDirty,
    }),
    [currentId, history.current.items, history.current.completed, isDirty],
  )

  const handleMove = useCallback(
    (courseCode: string, toTerm: number) => {
      setTouched(true)
      dispatch({ type: 'MOVE_COURSE', courseCode, toTerm })
    },
    [dispatch],
  )
  const handleRemove = useCallback(
    (courseCode: string) => {
      setTouched(true)
      dispatch({ type: 'REMOVE_COURSE', courseCode })
    },
    [dispatch],
  )
  /** 顶栏的专业名可点：滚到页面底部的专业选择器并聚焦搜索框 */
  const goToPicker = useCallback(() => {
    document.getElementById('major-picker')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    window.setTimeout(() => {
      document.getElementById('major-picker-search')?.focus()
    }, 350)
  }, [])

  const scrollToTerm = useCallback((term: number) => {
    document
      .querySelector(`[data-term="${term}"]`)
      ?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' })
  }, [])

  const handleFocusConflict = useCallback(
    (conflict: Conflict) => {
      setFocus({ term: conflict.term, courseCodes: conflict.course_codes, nonce: Date.now() })
      document
        .querySelector(`[data-course="${conflict.course_codes[0] ?? ''}"]`)
        ?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' })
      if (conflict.term > 0) scrollToTerm(conflict.term)
    },
    [scrollToTerm],
  )

  const handleFocusCourse = useCallback(
    (courseCode: string) => {
      const related = visibleConflicts.filter((c) => c.course_codes.includes(courseCode))
      setCourseFilter(related.length > 0 ? courseCode : null)
      const first = related[0]
      if (first) setFocus({ term: first.term, courseCodes: [courseCode], nonce: Date.now() })
    },
    [visibleConflicts],
  )

  // 认知入口不依赖培养方案是否加载成功 —— 它是"转专业之前"用的。
  // 所以这个分支放在 program 的空态判断之前。
  if (view === 'rules') {
    return (
      <>
        <AppShell
          view="rules"
          onViewChange={setView}
          program={null}
          health={health}
          canUndo={canUndo}
          canRedo={canRedo}
          isDirty={isDirty}
          onUndo={() => dispatch({ type: 'UNDO' })}
          onRedo={() => dispatch({ type: 'REDO' })}
          onReset={() => dispatch({ type: 'RESET_TO_SAMPLE' })}
          onClear={() => dispatch({ type: 'CLEAR' })}
          onExplain={() => setExplainOpen(true)}
        />
        <RulesView />
      </>
    )
  }

  // 补修核算也属于「转专业之后」，但它不依赖排课板，只依赖培养方案。
  if (view === 'credit') {
    return (
      <>
        <AppShell
          view="credit"
          onViewChange={setView}
          program={program}
          health={health}
          canUndo={canUndo}
          canRedo={canRedo}
          isDirty={isDirty}
          onUndo={() => dispatch({ type: 'UNDO' })}
          onRedo={() => dispatch({ type: 'REDO' })}
          onReset={() => dispatch({ type: 'RESET_TO_SAMPLE' })}
          onClear={() => dispatch({ type: 'CLEAR' })}
          onExplain={() => setExplainOpen(true)}
        />
        <CreditGapView program={program} />
      </>
    )
  }

  if (status === 'error') {
    return (
      <>
        <div className="shell__bar">
          <h1 className="shell__title">课径 CoursePath</h1>
          <span className="muted small">培养方案加载失败</span>
        </div>
        <div className="panel" style={{ margin: 24 }}>
          <p className="secondary small">{error}</p>
          <button className="btn" onClick={() => onPick(currentId)}>
            重试
          </button>
        </div>
      </>
    )
  }

  if (!program || !credits) {
    return (
      <>
        <div className="shell__bar">
          <h1 className="shell__title">课径 CoursePath</h1>
          <span className="muted small">正在加载培养方案…</span>
        </div>
      </>
    )
  }

  const placed = credits.byCategory
  const index = courseIndex(program)

  return (
    <>
      <AppShell
        view="plan"
        onViewChange={setView}
        program={program}
        health={health}
        canUndo={canUndo}
        canRedo={canRedo}
        isDirty={isDirty}
        onUndo={() => dispatch({ type: 'UNDO' })}
        onRedo={() => dispatch({ type: 'REDO' })}
        onReset={() => dispatch({ type: 'RESET_TO_SAMPLE' })}
        onClear={() => dispatch({ type: 'CLEAR' })}
        onExplain={() => setExplainOpen(true)}
        onSwitchProgram={goToPicker}
      />

      <div className="shell__body">
        <main className="shell__main">
          <StatTiles
            totalEarned={credits.total}
            totalMin={program.total_min_credits}
            errorCount={visibleSummary?.error ?? 0}
            warningCount={visibleSummary?.warning ?? 0}
            placedCourses={history.current.items.length}
            totalCourses={program.courses.length}
            unplacedElective={
              program.courses.filter(
                (c) => c.elective && !history.current.items.some((i) => i.course_code === c.code),
              ).length
            }
            unplacedCompulsory={
              program.courses.filter(
                (c) => !c.elective && !history.current.items.some((i) => i.course_code === c.code),
              ).length
            }
            unmetCategories={program.credit_rules
              .map((r) => ({
                category: r.category,
                need: r.min_credits,
                have: credits.byCategory[r.category] ?? 0,
              }))
              .filter((x) => x.have < x.need)}
          />


          <div className="panel">
            <div className="panel__head">
              <h2 className="panel__title">四年排课板</h2>
              <span className="muted tiny">
                拖动课程卡片改学期 · 每学期上限 {program.max_credits_per_term} 学分
                {passedCodes.size > 0 && ' · 虚线灰卡 = 成绩单已通过'}
              </span>
            </div>
            <TermBoard
              program={program}
              items={history.current.items}
              conflicts={visibleConflicts}
              focusCodes={focusCodes}
              passedCodes={passedCodes}
              unplaced={unplaced}
              unscheduled={samplePlan?.unscheduled ?? []}
              onMove={handleMove}
              onRemove={handleRemove}
              onFocusCourse={handleFocusCourse}
            />
          </div>
        </main>

        <aside className="shell__aside">
          <ConflictPanel
            program={program}
            conflicts={visibleConflicts}

            loading={validation.loading}
            stale={validation.stale}
            error={validation.error}
            isEmptyPlan={history.current.items.length === 0}
            focus={focus}
            courseFilter={courseFilter}
            onFocusConflict={handleFocusConflict}
            onClearCourseFilter={() => setCourseFilter(null)}
            onRun={validation.run}
            onExplain={() => setExplainOpen(true)}
          />

          {explainOpen && (
            <ExplainPanel
              body={explainBody}
              providerHint={health?.llm.provider ?? 'mock'}
              onClose={() => setExplainOpen(false)}
            />
          )}

          <section className="panel">
            <div className="panel__head">
              <h2 className="panel__title">学分进度</h2>
            </div>
            <CreditMeters rules={program.credit_rules} earnedByCategory={placed} />
          </section>

          <section className="panel">
            <div className="panel__head">
              <h2 className="panel__title">每学期负荷</h2>
              <span className="muted tiny">点击柱子可定位到该学期</span>
            </div>
            <Suspense fallback={<div className="chart__canvas muted small">图表加载中…</div>}>
              <TermChart
                program={program}
                byTermCategory={credits.byTermCategory}
                byTerm={credits.byTerm}
                rules={program.credit_rules}
                onSelectTerm={scrollToTerm}
              />
            </Suspense>
          </section>

          <CoveragePanel majors={majors} programs={programs} />

          <MajorPicker
            doc={majors}
            programs={programs}
            currentId={currentId}
            onPick={onPick}
            onImported={(summary) => {
              onRefreshPrograms()
              onPick(summary.id)
            }}
          />

          <details className="panel">
            <summary className="panel__title" style={{ cursor: 'pointer' }}>
              关于这份数据
            </summary>
            <p className="small secondary" style={{ marginBottom: 0 }}>
              {program.note}
            </p>
            <p className="muted tiny" style={{ marginBottom: 0, marginTop: 6 }}>
              共 {index.size} 门课 · 学分门槛 {program.total_min_credits} ·{' '}
              {program.total_terms} 个学期
            </p>
          </details>
        </aside>
      </div>
    </>
  )
}
