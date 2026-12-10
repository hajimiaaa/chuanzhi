import { describe, expect, it } from 'vitest'

import { PASS_MARK, SAMPLE_TRANSCRIPT, isPassingGrade, makeCompleted, parseTranscript } from './transcript'

describe('isPassingGrade', () => {
  it('以 60 为界，且包含边界值', () => {
    expect(isPassingGrade(PASS_MARK - 1)).toBe(false)
    expect(isPassingGrade(PASS_MARK)).toBe(true)
    expect(isPassingGrade(PASS_MARK + 1)).toBe(true)
  })

  it('0 分不算通过（不能因为 0 是假值就误判）', () => {
    expect(isPassingGrade(0)).toBe(false)
  })
})

describe('makeCompleted', () => {
  it('课号去空白并转大写', () => {
    expect(makeCompleted({ course_code: '  cs101 ', credits: 5, grade: 90 }).course_code).toBe(
      'CS101',
    )
  })

  it('按分数算出 passed', () => {
    expect(makeCompleted({ course_code: 'CS102', credits: 5, grade: 59 }).passed).toBe(false)
    expect(makeCompleted({ course_code: 'CS102', credits: 5, grade: 60 }).passed).toBe(true)
  })

  it('保留学分与原始分数，供后端复核', () => {
    const item = makeCompleted({ course_code: 'CS105', credits: 4, grade: 76 })
    expect(item.credits).toBe(4)
    expect(item.grade).toBe(76)
  })

  it('保留课程名称 —— 跨专业同名课靠它识别', () => {
    const item = makeCompleted({
      course_code: 'SE102',
      name: ' 高等数学A(二) ',
      credits: 5,
      grade: 84,
    })
    expect(item.name).toBe('高等数学A(二)')
  })

  it('不填名称时是空串，不编造', () => {
    expect(makeCompleted({ course_code: 'X1', credits: 2, grade: 80 }).name).toBe('')
  })
})

describe('SAMPLE_TRANSCRIPT', () => {
  const byCode = new Map(SAMPLE_TRANSCRIPT.map((c) => [c.course_code, c]))

  it('是一份像真的转专业成绩单，而不是四门课', () => {
    expect(SAMPLE_TRANSCRIPT.length).toBeGreaterThanOrEqual(30)
  })

  it('覆盖已认定 / 重修 / 可能可折抵 / 待认定四种情形', () => {
    // 课号相同且通过
    expect(byCode.get('CS101')?.passed).toBe(true)
    // 课号相同但未通过
    expect(byCode.get('CS203')?.passed).toBe(false)
    // 原专业同名课：课号不同，但名称要和培养方案对得上
    expect(byCode.get('SE102')?.name).toBe('高等数学A(二)')
    expect(byCode.get('SE102')?.credits).toBe(5)
    // 原专业独有课程
    expect(byCode.get('SE001')?.name).toBe('软件工程导论')
  })

  it('没有重复课号', () => {
    const codes = SAMPLE_TRANSCRIPT.map((c) => c.course_code)
    expect(new Set(codes).size).toBe(codes.length)
  })
})

// ---------- 批量粘贴解析 ----------

describe('parseTranscript', () => {
  it('按空格分隔解析「课名 学分 成绩」', () => {
    const r = parseTranscript('高等数学A(一)   5   92')
    expect(r.accepted).toHaveLength(1)
    expect(r.accepted[0]).toMatchObject({ credits: 5, grade: 92, passed: true })
    expect(r.accepted[0].name).toBe('高等数学A(一)')
  })

  it('支持逗号、制表符分隔', () => {
    const r = parseTranscript('大学英语,4,88\n线性代数\t3\t75')
    expect(r.accepted).toHaveLength(2)
    expect(r.accepted.map((c) => c.credits)).toEqual([4, 3])
  })

  it('识别课号前缀', () => {
    const r = parseTranscript('CS101  程序设计基础  4  85')
    expect(r.accepted[0].course_code).toBe('CS101')
    expect(r.accepted[0].name).toBe('程序设计基础')
  })

  it('没有课号时用占位号并保留课程名', () => {
    const r = parseTranscript('软件项目管理 2 88')
    expect(r.accepted[0].course_code).toBe('原始-1')
    expect(r.accepted[0].name).toBe('软件项目管理')
  })

  it('自动跳过表头', () => {
    const r = parseTranscript('课程名称 学分 成绩\n高等数学 5 92')
    expect(r.accepted).toHaveLength(1)
    expect(r.rejected).toHaveLength(0)
  })

  it('不及格的课标为未通过', () => {
    const r = parseTranscript('数据结构 4 52')
    expect(r.accepted[0].passed).toBe(false)
  })

  it('解析不了的行带行号返回，不静默丢弃', () => {
    const r = parseTranscript('高等数学 5 92\n这一行没有数字\n英语 4 88')
    expect(r.accepted).toHaveLength(2)
    expect(r.rejected).toHaveLength(1)
    expect(r.rejected[0]).toMatchObject({ line: 2, reason: expect.stringContaining('没找到') })
  })

  it('拒绝等级成绩并说明原因', () => {
    // 「优」不是数字，这一行只有「4」一个数字
    const r = parseTranscript('体育 4 优')
    expect(r.accepted).toHaveLength(0)
    expect(r.rejected).toHaveLength(1)
  })

  it('学分超出合理范围时拒绝', () => {
    const r = parseTranscript('某课 99 88')
    expect(r.accepted).toHaveLength(0)
    expect(r.rejected[0].reason).toContain('学分')
  })

  it('同一课号重复出现只收第一条', () => {
    const r = parseTranscript('CS101 程序设计 4 85\nCS101 程序设计 4 90')
    expect(r.accepted).toHaveLength(1)
    expect(r.rejected[0].reason).toContain('重复')
  })

  it('空行忽略，不计入错误', () => {
    const r = parseTranscript('\n\n高等数学 5 92\n\n')
    expect(r.accepted).toHaveLength(1)
    expect(r.rejected).toHaveLength(0)
  })
})

describe('parseTranscript 的错误提示', () => {
  it('等级成绩要说清是等级制的问题，不能只说"没找到数字"', () => {
    const r = parseTranscript('体育 3 优')
    expect(r.rejected[0].reason).toContain('等级制')
    expect(r.rejected[0].reason).toContain('百分制')
  })

  it('真正缺数字的行仍然提示缺数字', () => {
    const r = parseTranscript('这一行什么都没有')
    expect(r.rejected[0].reason).toContain('没找到')
  })
})
