/// <reference types="node" />
/**
 * 专业目录 ↔ 培养方案匹配的单测。
 *
 * 其中「每份官方四年制方案都能被点到」直接读仓库里的真实数据，是一条**防回归**用例：
 * 2024 样例曾经抢走「信息科学与工程学院|计算机科学与技术」的 key，
 * 导致 3 个官方计科方向在界面上不可达，而当时没有任何测试覆盖这一层。
 */

import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import type { MajorsDoc, Program, ProgramSummary } from '@/api/types'
import {
  buildCatalogRows,
  buildProgramIndex,
  findUnlisted,
  matchPrograms,
  normalizeMajorName,
} from '@/lib/programIndex'

const DATA_DIR = fileURLToPath(new URL('../../../data', import.meta.url))

function readJson<T>(path: string): T {
  return JSON.parse(readFileSync(path, 'utf-8')) as T
}

const rawPrograms: Program[] = readdirSync(join(DATA_DIR, 'programs'))
  .filter((name: string) => name.endsWith('.json'))
  .sort()
  .map((name: string) => readJson<Program>(join(DATA_DIR, 'programs', name)))

const summaries: ProgramSummary[] = rawPrograms.map((p) => ({
  id: p.id,
  name: p.name,
  college: p.college,
  campus: p.campus,
  data_status: p.data_status,
  schedule_status: p.schedule_status,
  total_terms: p.total_terms,
  total_min_credits: p.total_min_credits,
  course_count: p.courses.length,
}))

const doc = readJson<MajorsDoc>(join(DATA_DIR, 'majors-枣庄学院-2024级.json'))

describe('normalizeMajorName', () => {
  it('去掉「专业」后缀与方向括号', () => {
    expect(normalizeMajorName('计算机科学与技术（云计算）专业')).toBe('计算机科学与技术')
    expect(normalizeMajorName('地理信息科学（数字城市与智慧旅游方向）专业')).toBe(
      '地理信息科学',
    )
    expect(normalizeMajorName('动画专业')).toBe('动画')
    expect(normalizeMajorName('计算机科学与技术')).toBe('计算机科学与技术')
  })
})

describe('buildProgramIndex', () => {
  const index = buildProgramIndex(summaries)

  it('只有官方四年制方案参与目录匹配，样例单独放演示区', () => {
    const official4y = summaries.filter(
      (s) => s.data_status === 'official' && s.total_terms === 8,
    )
    const indexed = [...index.exact.values()].flat()
    expect(indexed).toHaveLength(official4y.length)
    expect(indexed.every((s) => s.data_status === 'official')).toBe(true)
    expect(index.demos.map((s) => s.id)).toContain('computer-science-2024-sample')
  })

  it('3+2 与专科不参与匹配（不是四年制本科）', () => {
    const indexed = [...index.exact.values()].flat()
    expect(indexed.some((s) => s.total_terms !== 8)).toBe(false)
    expect(indexed.some((s) => s.id.includes('32-2023'))).toBe(false)
  })

  it('同名的三个官方计科方向全部保留，样例没有抢走 key', () => {
    const list = index.exact.get('信息科学与工程学院|计算机科学与技术') ?? []
    expect(list).toHaveLength(3)
    expect(list.every((s) => s.data_status === 'official')).toBe(true)
    expect(list.map((s) => s.name).sort()).toEqual(
      [
        '计算机科学与技术（UI与多媒体交互设计）专业',
        '计算机科学与技术（云计算）专业',
        '计算机科学与技术（虚拟现实）专业',
      ].sort(),
    )
  })
})

describe('matchPrograms', () => {
  const index = buildProgramIndex(summaries)

  it('目录里的「计算机科学与技术」能点到三个官方方向', () => {
    const hits = matchPrograms(index, '信息科学与工程学院', '计算机科学与技术')
    expect(hits).toHaveLength(3)
    expect(hits.every((s) => s.data_status === 'official')).toBe(true)
  })

  it('特殊招生口径（春季 / 专升本 / 专科）不匹配', () => {
    expect(matchPrograms(index, '信息科学与工程学院', '计算机科学与技术', ['春季'])).toEqual(
      [],
    )
  })

  it('院系调整过时按专业名跨学院兜底', () => {
    // 2023 方案里人工智能挂在信息科学与工程学院，2024 目录已划到人工智能学院
    const hits = matchPrograms(index, '人工智能学院', '人工智能')
    expect(hits.length).toBeGreaterThan(0)
    expect(hits[0].name).toContain('人工智能')
  })
})

describe('可点到性（真实数据防回归）', () => {
  const index = buildProgramIndex(summaries)
  const rows = buildCatalogRows(doc, index)
  const unlisted = findUnlisted(doc, index)

  it('目录 108 个专业一行不少', () => {
    expect(rows).toHaveLength(doc.stats.majors)
    expect(rows).toHaveLength(108)
  })

  it('每份官方四年制方案都能从界面上点到（目录行 ∪ 目录未单列）', () => {
    const reachableIds = new Set<string>()
    for (const row of rows) for (const p of row.programs) reachableIds.add(p.id)
    for (const p of unlisted) reachableIds.add(p.id)

    const official4y = summaries.filter(
      (s) => s.data_status === 'official' && s.total_terms === 8,
    )
    expect(official4y).toHaveLength(51)
    const missing = official4y.filter((s) => !reachableIds.has(s.id)).map((s) => s.name)
    expect(missing).toEqual([])
  })

  it('样例只出现在演示区，不会出现在任何目录行里', () => {
    const inRows = rows.some((row) =>
      row.programs.some((p) => p.id === 'computer-science-2024-sample'),
    )
    expect(inRows).toBe(false)
    expect(index.demos.some((p) => p.id === 'computer-science-2024-sample')).toBe(true)
  })

  it('目录对不上的 6 份官方方案进入「目录未单列」，仍然可点到', () => {
    expect(unlisted.map((p) => p.id).sort()).toEqual(
      [
        '动画专业-2023',
        '地理信息科学数字城市与智慧旅游方向专业-2023',
        '学前教育专业-2023',
        '应用化学专业-2023',
        '视觉传达设计专业-2023',
        '金融数学专业-2023',
      ].sort(),
    )
  })

  it('财务管理（智能财务方向）按专业名挂到目录里的「财务管理」上', () => {
    const row = rows.find(
      (r) => r.college === '经济与管理学院' && r.major === '财务管理',
    )
    expect(row?.programs.map((p) => p.id)).toContain(
      '财务管理智能财务方向专业-2023',
    )
  })
})