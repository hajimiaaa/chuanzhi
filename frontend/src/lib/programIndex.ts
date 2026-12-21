/**
 * 专业目录 ↔ 培养方案的匹配（纯函数，可单测）。
 *
 * 这里修过一个真实的 bug：早期 exact 是 `Map<string, ProgramSummary>` 先到先得，
 * 而 2024 样例 `computer-science-2024-sample` 恰好也叫「信息科学与工程学院|计算机科学与技术」，
 * 抢走了这个 key，把 2023 级官方三个方向（云计算 / 虚拟现实 / UI 与多媒体交互设计）
 * 全遮住了 —— 51 份四年制官方方案里 10 份从界面上点不到。
 *
 * 现在的规则：
 *  1. **同键全部保留**（一个专业多个方向 = 数组），样例**不参与**目录匹配，单独放演示区；
 *  2. 只把 `official` 且四年制（8 学期）的方案挂到目录上；3+2 与专科不是四年制本科；
 *  3. 两级索引：`学院|专业名` 优先，跨学院按专业名兜底（2023→2024 院系调整过）；
 *  4. 目录里没列、但已经接入的官方方案（动画、金融数学… 目录只列了春季/专升本口径）
 *     放进 `unlisted`，仍在界面上可点到 —— 不能因为目录口径对不上就假装没接入。
 */

import type { MajorsDoc, ProgramSummary } from '@/api/types'

const DIRECTION_RE = /[（(].*?[)）]/g

/** 「计算机科学与技术（云计算）专业」→「计算机科学与技术」 */
export function normalizeMajorName(name: string): string {
  return name.replace(/专业$/, '').replace(DIRECTION_RE, '').trim()
}

export interface ProgramIndex {
  /** 「学院|专业名(去方向)」→ 同名官方方案（多方向时为多个） */
  exact: Map<string, ProgramSummary[]>
  /** 只按专业名 → 官方方案（跨学院兜底） */
  base: Map<string, ProgramSummary[]>
  /** 演示样例：不参与目录匹配，单独展示 */
  demos: ProgramSummary[]
}

export interface CatalogRow {
  key: string
  college: string
  campus: string
  major: string
  level: string
  /** 该目录项能点到的官方方案（可能 0 个，也可能多个方向） */
  programs: ProgramSummary[]
}

export function buildProgramIndex(programs: ProgramSummary[]): ProgramIndex {
  const exact = new Map<string, ProgramSummary[]>()
  const base = new Map<string, ProgramSummary[]>()
  const demos: ProgramSummary[] = []

  for (const summary of programs) {
    if (summary.data_status === 'imported') continue
    // 3+2 与专科不是四年制本科，不能挂到目录里的同名专业上
    if (summary.total_terms !== 8) continue
    if (summary.data_status === 'sample') {
      demos.push(summary)
      continue
    }
    if (summary.data_status !== 'official') continue

    const bare = normalizeMajorName(summary.name)
    const key = `${summary.college}|${bare}`
    const sameKey = exact.get(key) ?? []
    sameKey.push(summary)
    exact.set(key, sameKey)

    const sameName = base.get(bare) ?? []
    sameName.push(summary)
    base.set(bare, sameName)
  }

  return { exact, base, demos }
}

/**
 * 目录里一个专业能点到哪些方案。
 *
 * tags 非空 = （春季）/（专升本）等特殊招生口径，不匹配 —— 它们本来就不在
 * 「可转专业」范围内（见《通知》的不得转专业条款）。
 */
export function matchPrograms(
  index: ProgramIndex,
  college: string,
  majorName: string,
  tags?: string[],
): ProgramSummary[] {
  if (tags && tags.length > 0) return []

  const bare = normalizeMajorName(majorName)
  const hit = index.exact.get(`${college}|${majorName}`) ?? index.exact.get(`${college}|${bare}`)
  if (hit && hit.length > 0) return hit

  // 跨学院按专业名兜底：2023 级方案挂在旧学院，2024 目录已调整院系
  return index.base.get(majorName) ?? index.base.get(bare) ?? []
}

/** 目录的 108 行，每行带上它对应的官方方案 */
export function buildCatalogRows(doc: MajorsDoc, index: ProgramIndex): CatalogRow[] {
  const rows: CatalogRow[] = []
  for (const college of doc.colleges) {
    for (const major of college.majors) {
      rows.push({
        key: `${college.name}|${major.name}`,
        college: college.name,
        campus: college.campus,
        major: major.name,
        level: major.level,
        programs: matchPrograms(index, college.name, major.name, major.tags),
      })
    }
  }
  return rows
}

/** 已接入、且四年制，但 2024 目录没有常规口径能对上的方案 */
export function findUnlisted(doc: MajorsDoc, index: ProgramIndex): ProgramSummary[] {
  const matched = new Set<string>()
  for (const row of buildCatalogRows(doc, index)) {
    for (const program of row.programs) matched.add(program.id)
  }
  const out: ProgramSummary[] = []
  for (const list of index.exact.values()) {
    for (const program of list) {
      if (!matched.has(program.id)) out.push(program)
    }
  }
  return out
}