/**
 * 专业选择。数据来自官方《专业目录一览表》（108 个专业 / 21 个学院）。
 *
 * 只有已经接入培养方案的专业可选 —— 其余明确标注「培养方案未接入」，
 * 而不是隐藏。让"我们覆盖了什么、没覆盖什么"一眼可见。
 *
 * 匹配逻辑抽到了 `lib/programIndex.ts`（纯函数，有单测）：
 * 同名多方向全部保留、样例不抢目录 key、目录未列的官方方案单独成段。
 */

import { useMemo, useRef, useState } from 'react'

import { describeError } from '@/api/client'
import { importProgram } from '@/api/endpoints'
import type { MajorsDoc, ProgramSummary } from '@/api/types'
import {
  buildCatalogRows,
  buildProgramIndex,
  findUnlisted,
  normalizeMajorName,
} from '@/lib/programIndex'

interface Props {
  doc: MajorsDoc
  programs: ProgramSummary[]
  currentId: string | null
  onPick: (programId: string) => void
  /** 上传解析成功后回调：App 需要刷新方案列表并切到新方案 */
  onImported: (summary: ProgramSummary) => void
  /** 首次进入的选专业页：列出目录全部 108 个专业（未接入的置灰），列表拉高 */
  showAll?: boolean
}

export function MajorPicker({
  doc,
  programs,
  currentId,
  onPick,
  onImported,
  showAll = false,
}: Props) {
  const [query, setQuery] = useState('')
  const [expanded, setExpanded] = useState<string | null>(null)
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

  const index = useMemo(() => buildProgramIndex(programs), [programs])
  const rows = useMemo(() => buildCatalogRows(doc, index), [doc, index])
  const unlisted = useMemo(() => findUnlisted(doc, index), [doc, index])

  const needle = query.trim().toLowerCase()
  const hit = (text: string) => !needle || text.toLowerCase().includes(needle)

  const visibleRows = rows.filter((row) => hit(`${row.college}${row.major}`))
  const readyRows = visibleRows.filter((row) => row.programs.length > 0)
  const uncoveredRows = showAll ? visibleRows.filter((row) => row.programs.length === 0) : []
  const visibleUnlisted = unlisted.filter((p) => hit(`${p.college}${p.name}`))
  const visibleDemos = index.demos.filter((p) => hit(`${p.college}${p.name}`))

  // 用户上传的方案：college 是「用户上传」，与专业目录不对应，单独成段
  const imported = programs.filter((p) => p.college === '用户上传')

  const programMeta = (summary: ProgramSummary) =>
    `${summary.total_min_credits} 学分 · ${summary.course_count} 门`

  return (
    <div className={`picker ${showAll ? 'picker--landing' : ''}`} id="major-picker">
      <div className="picker__head">
        <span className="panel__title">专业（{doc.stats.majors}）</span>
        <span className="badge badge--mono">{doc.source.school}</span>
      </div>

      <input
        id="major-picker-search"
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
        {readyRows.length === 0 && !showAll && visibleRows.length > 0 && (
          <div className="muted small" style={{ padding: '8px 4px' }}>
            没有已接入培养方案的专业
          </div>
        )}

        {readyRows.map((row) => {
          const [first, ...rest] = row.programs
          // 同名多方向：点目录项展开，每个方向都能单独点进去
          if (rest.length > 0) {
            const open = expanded === row.key
            const active = row.programs.some((p) => p.id === currentId)
            return (
              <div key={row.key} className="picker__group">
                <button
                  role="option"
                  aria-selected={active}
                  aria-expanded={open}
                  className={`picker__item ${active ? 'picker__item--active' : ''}`}
                  onClick={() => setExpanded(open ? null : row.key)}
                >
                  <span className="picker__item-name">
                    {row.major}
                    <span className="picker__caret">{open ? '▾' : '▸'}</span>
                  </span>
                  <span className="picker__item-meta muted tiny">
                    {row.college} · {row.campus}
                  </span>
                  <span className="picker__item-tail">
                    <span className="badge">{row.programs.length} 个方向</span>
                  </span>
                </button>
                {open && (
                  <div className="picker__children">
                    {row.programs.map((summary) => (
                      <button
                        key={summary.id}
                        role="option"
                        aria-selected={summary.id === currentId}
                        className={`picker__item picker__item--child ${
                          summary.id === currentId ? 'picker__item--active' : ''
                        }`}
                        onClick={() => onPick(summary.id)}
                      >
                        <span className="picker__item-name">
                          {summary.name.replace(/专业$/, '')}
                        </span>
                        <span className="picker__item-meta muted tiny">
                          {normalizeMajorName(summary.name) === row.major
                            ? `${summary.college} · 官方培养方案`
                            : `${summary.college}`}
                        </span>
                        <span className="picker__item-tail">
                          <span className="tabular tiny muted">{programMeta(summary)}</span>
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )
          }

          const summary = first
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
                {summary.name !== row.major && summary.name !== `${row.major}专业`
                  ? ` · ${summary.name.replace(/专业$/, '')}`
                  : ''}
              </span>
              <span className="picker__item-tail">
                <span className="tabular tiny muted">{programMeta(summary)}</span>
              </span>
            </button>
          )
        })}

        {uncoveredRows.length > 0 && (
          <>
            <div className="picker__section muted tiny">
              培养方案未接入（{uncoveredRows.length}）
            </div>
            {uncoveredRows.map((row) => (
              <div
                key={row.key}
                role="option"
                aria-selected={false}
                aria-disabled="true"
                className="picker__item picker__item--off"
              >
                <span className="picker__item-name">{row.major}</span>
                <span className="picker__item-meta muted tiny">
                  {row.college} · {row.campus}
                </span>
                <span className="picker__item-tail">
                  <span className="badge">未接入</span>
                </span>
              </div>
            ))}
          </>
        )}

        {query && !showAll && visibleRows.length > readyRows.length && (
          <div className="picker__more muted tiny">
            另有 {visibleRows.length - readyRows.length} 个专业匹配，但培养方案尚未接入
          </div>
        )}
      </div>

      {/* 目录没列、但官方方案确实在：动画 / 金融数学等。
          2024 目录对它们只列了春季、专升本、专科等特殊口径，不能因此就假装没接入。 */}
      {visibleUnlisted.length > 0 && (
        <div className="picker__unlisted">
          <div className="picker__section muted tiny">
            已接入 · 目录未单列（{visibleUnlisted.length}）
          </div>
          {visibleUnlisted.map((summary) => (
            <button
              key={summary.id}
              role="option"
              aria-selected={summary.id === currentId}
              className={`picker__item ${summary.id === currentId ? 'picker__item--active' : ''}`}
              onClick={() => onPick(summary.id)}
            >
              <span className="picker__item-name">{summary.name.replace(/专业$/, '')}</span>
              <span className="picker__item-meta muted tiny">{summary.college}</span>
              <span className="picker__item-tail">
                <span className="tabular tiny muted">{programMeta(summary)}</span>
              </span>
            </button>
          ))}
        </div>
      )}

      {visibleDemos.length > 0 && (
        <div className="picker__demos">
          <div className="picker__section muted tiny">演示样例（非官方）</div>
          {visibleDemos.map((summary) => (
            <button
              key={summary.id}
              role="option"
              aria-selected={summary.id === currentId}
              className={`picker__item ${summary.id === currentId ? 'picker__item--active' : ''}`}
              onClick={() => onPick(summary.id)}
            >
              <span className="picker__item-name">{summary.name}</span>
              <span className="picker__item-meta muted tiny">
                {summary.college} · 演示用，不是官方方案
              </span>
              <span className="picker__item-tail">
                <span className="badge badge--sample">样例</span>
                <span className="tabular tiny muted">{programMeta(summary)}</span>
              </span>
            </button>
          ))}
        </div>
      )}

      <p className="muted tiny" style={{ marginTop: 8 }}>
        专业目录来源：{doc.source.raw_file}（{doc.source.generator}）
      </p>
    </div>
  )
}