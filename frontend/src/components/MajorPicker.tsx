/**
 * 专业选择。数据来自官方《专业目录一览表》（108 个专业 / 21 个学院）。
 *
 * 只有已经接入培养方案的专业可选 —— 其余明确标注「培养方案未接入」，
 * 而不是隐藏。让"我们覆盖了什么、没覆盖什么"一眼可见。
 */

import { useMemo, useRef, useState } from 'react'

import { describeError } from '@/api/client'
import { importProgram } from '@/api/endpoints'
import type { MajorsDoc, ProgramSummary } from '@/api/types'

interface Props {
  doc: MajorsDoc
  programs: ProgramSummary[]
  currentId: string | null
  onPick: (programId: string) => void
  /** 上传解析成功后回调：App 需要刷新方案列表并切到新方案 */
  onImported: (summary: ProgramSummary) => void
}

export function MajorPicker({ doc, programs, currentId, onPick, onImported }: Props) {
  const [query, setQuery] = useState('')
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  const handleFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    setUploadError('')
    try {
      const result = await importProgram(file)
      if (result.imported.length > 0) {
        onImported(result.imported[0])
        if (result.count > 1) {
          setUploadError(
            `这份 PDF 里有 ${result.count} 个专业，已切换到「${result.imported[0].name}」，` +
              `其余 ${result.count - 1} 个也已加入列表`,
          )
        }
      }
    } catch (cause) {
      setUploadError(describeError(cause))
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const byMajorName = useMemo(() => {
    const map = new Map<string, ProgramSummary>()
    for (const summary of programs) {
      // 3+2 与专科不是四年制本科，**不能**挂到专业目录里的同名专业上。
      // 目录里「计算机科学与技术」招的是四年制；如果拿 3+2 的方案去匹配，
      // 用户点进去会看到"4 个学期、71 学分"，只会以为数据错了。
      // 宁可显示「未接入」，也不给一份学制对不上的方案。
      if (summary.total_terms !== 8) continue
      // 培养方案名带「专业」后缀（「产品设计专业」），专业目录里是「产品设计」。
      // 不去掉后缀，真实方案一个都匹配不上——数据接进来了，用户却选不到。
      const key = `${summary.college}|${summary.name.replace(/专业$/, '')}`
      map.set(key, summary)
    }
    return map
  }, [programs])

  /**
   * 兜底匹配：只认「去掉括号后同名，且**本身不是特殊学制**」的专业。
   *
   * 不能无条件按裸名匹配 —— 目录里 `计算机科学与技术` / `（春季）` / `(专升本)` 是
   * 三个不同的招生口径，把它们都标成"已接入培养方案"是错的（而且它们本来就
   * 不在"可转专业"的范围内，见《通知》的不得转专业条款）。
   */
  const matchProgram = (college: string, majorName: string, tags?: string[]) => {
    const exact = byMajorName.get(`${college}|${majorName}`)
    if (exact) return exact
    if (tags && tags.length > 0) return undefined
    const bare = majorName.replace(/[（(].*?[)）]/g, '')
    if (bare === majorName) return undefined
    return byMajorName.get(`${college}|${bare}`)
  }

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const out: { key: string; college: string; campus: string; major: string; level: string; program?: ProgramSummary }[] = []
    for (const college of doc.colleges) {
      for (const major of college.majors) {
        if (needle) {
          const haystack = `${college.name}${major.name}`.toLowerCase()
          if (!haystack.includes(needle)) continue
        }
        out.push({
          key: `${college.name}|${major.name}`,
          college: college.name,
          campus: college.campus,
          major: major.name,
          level: major.level,
          program: matchProgram(college.name, major.name, major.tags),
        })
      }
    }
    return out
    // matchProgram 依赖 programs，后者已进依赖数组
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc, query, byMajorName])

  const ready = rows.filter((r) => r.program)
  // 用户上传的方案：college 是「用户上传」，与专业目录不对应，单独成段
  const imported = programs.filter((p) => p.college === '用户上传')

  return (
    <div className="picker">
      <div className="picker__head">
        <span className="panel__title">专业（{doc.stats.majors}）</span>
        <span className="badge badge--mono">{doc.source.school}</span>
      </div>

      <input
        className="picker__search"
        type="search"
        placeholder="搜索专业或学院…"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        aria-label="搜索专业"
      />

      {/* 找不到自己的专业时，这里是唯一出路：把手里那份 PDF 传上来。
          内置只覆盖 108 个专业里的 51 个，剩下的学生只能靠这个口子。 */}
      <div className="picker__import">
        <button
          className="btn tiny"
          disabled={uploading}
          onClick={() => fileRef.current?.click()}
        >
          {uploading ? '正在解析…' : '上传我的培养方案 PDF'}
        </button>
        <span className="muted tiny">找不到自己的专业？把学校的培养方案传上来</span>
        <input
          ref={fileRef}
          type="file"
          accept="application/pdf,.pdf"
          hidden
          onChange={handleFile}
        />
      </div>
      {uploadError && <div className="picker__import-error tiny">{uploadError}</div>}

      {/* 上传的方案 college 是「用户上传」，匹配不上专业目录，
          必须单独列出来——否则用户传完就再也找不到它了 */}
      {imported.length > 0 && (
        <div className="picker__imported">
          <div className="picker__section muted tiny">我上传的方案</div>
          {imported.map((summary) => (
            <button
              key={summary.id}
              className={`picker__item ${summary.id === currentId ? 'picker__item--active' : ''}`}
              onClick={() => onPick(summary.id)}
            >
              <span className="picker__item-name">{summary.name}</span>
              <span className="picker__item-meta muted tiny">
                {summary.total_terms} 个学期 · 未人工核对
              </span>
              <span className="picker__item-tail">
                <span className="tabular tiny muted">{summary.course_count} 门</span>
              </span>
            </button>
          ))}
        </div>
      )}

      <div className="picker__list" role="listbox" aria-label="专业列表">
        {ready.length === 0 && rows.length > 0 && (
          <div className="muted small" style={{ padding: '8px 4px' }}>
            没有已接入培养方案的专业
          </div>
        )}
        {ready.map((row) => {
          const summary = row.program!
          const active = summary.id === currentId
          return (
            <button
              key={row.key}
              role="option"
              aria-selected={active}
              className={`picker__item ${active ? 'picker__item--active' : ''}`}
              onClick={() => onPick(summary.id)}
            >
              <span className="picker__item-name">{row.major}</span>
              <span className="picker__item-meta muted tiny">
                {row.college} · {row.campus}
              </span>
              <span className="picker__item-tail">
                {summary.data_status === 'sample' && <span className="badge badge--sample">样例</span>}
                <span className="tabular tiny muted">{summary.course_count} 门</span>
              </span>
            </button>
          )
        })}

        {query && rows.length > ready.length && (
          <div className="picker__more muted tiny">
            另有 {rows.length - ready.length} 个专业匹配，但培养方案尚未接入
          </div>
        )}
      </div>

      <p className="muted tiny" style={{ marginTop: 8 }}>
        专业目录来源：{doc.source.raw_file}（{doc.source.generator}）
      </p>
    </div>
  )
}
