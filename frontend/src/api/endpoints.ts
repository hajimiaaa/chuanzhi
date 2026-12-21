/**
 * 后端 JSON 接口的薄封装。路径与响应类型一一对应 backend/app/main.py。
 *
 * 流式接口（/api/llm/explain/stream）在 api/stream.ts 里单独处理，不走这里。
 */

import { getJson, postJson, request, type RequestOptions } from './client'
import type {
  AuditSheetResponse,
  ImportResult,
  CreditGapIn,
  CreditGapResponse,
  ExplainResponse,
  HealthResponse,
  MajorsDoc,
  PlanIn,
  Program,
  ProgramListResponse,
  RuleAskResponse,
  RuleCategory,
  RuleDoc,
  RuleListResponse,
  SamplePlanResponse,
  SuggestIn,
  SuggestResponse,
  ValidateResponse,
} from './types'

export const getHealth = (options?: RequestOptions) =>
  getJson<HealthResponse>('/api/health', options)

/** 原样透传，含 source 溯源块（学校 / 原始文件 / 生成脚本） */
export const getMajors = (options?: RequestOptions) => getJson<MajorsDoc>('/api/majors', options)

export const getPrograms = (options?: RequestOptions) =>
  getJson<ProgramListResponse>('/api/programs', options)

export const getProgram = (programId: string, options?: RequestOptions) =>
  getJson<Program>(`/api/programs/${encodeURIComponent(programId)}`, options)

export const getSamplePlan = (programId: string, options?: RequestOptions) =>
  getJson<SamplePlanResponse>(
    `/api/programs/${encodeURIComponent(programId)}/sample-plan`,
    options,
  )

export const validatePlan = (body: PlanIn, options?: RequestOptions) =>
  postJson<ValidateResponse>('/api/plan/validate', body, options)

export const suggestOrder = (body: SuggestIn, options?: RequestOptions) =>
  postJson<SuggestResponse>('/api/plan/suggest-order', body, options)

export const explainPlan = (body: PlanIn, options?: RequestOptions) =>
  postJson<ExplainResponse>('/api/llm/explain', body, options)

/** 补修/重修清单。不做跨专业折抵——`pending` 里的课只能标「待认定」。 */
export const creditGap = (body: CreditGapIn, options?: RequestOptions) =>
  postJson<CreditGapResponse>('/api/plan/credit-gap', body, options)

/** 可打印核对单：五类清单 + 自检 + 签字栏。样例数据下 `printable` 为 false。 */
export const auditSheet = (body: CreditGapIn, options?: RequestOptions) =>
  postJson<AuditSheetResponse>('/api/plan/audit-sheet', body, options)

export const getRules = (options?: RequestOptions) =>
  getJson<RuleListResponse>('/api/rules', options)

/**
 * 传 category 时由**后端**过滤，响应里的 `filter.matched` 回显命中条数。
 * 非法 category 后端返回 422（不是静默忽略），所以这里不做本地校验。
 */
export const getRule = (
  ruleId: string,
  category?: RuleCategory | null,
  options?: RequestOptions,
) => {
  const query = category ? `?category=${encodeURIComponent(category)}` : ''
  return getJson<RuleDoc>(`/api/rules/${encodeURIComponent(ruleId)}${query}`, options)
}

/**
 * 规则问答：后端检索全部规则文件并返回「条号 + 逐字引用」或缺口。
 * 无 Key 时是确定性模板；有 Key 时 `llm_text` 是基于命中材料的整理，引文仍以 citations 为准。
 */
export const askRules = (question: string, options?: RequestOptions) =>
  postJson<RuleAskResponse>('/api/rules/ask', { question }, options)

/**
 * 上传培养方案 PDF。用 raw body（application/pdf）而不是 multipart，
 * 后端少一个 python-multipart 依赖。
 *
 * 解析可能耗时（一份学院 PDF 有几 MB、上百页），所以超时放到 60 秒——
 * 默认的 8 秒会在一半就断掉，还会被误报成"连不上后端"。
 */
export const importProgram = async (file: File, options?: RequestOptions): Promise<ImportResult> =>
  request<ImportResult>(
    '/api/programs/import',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/pdf' },
      body: await file.arrayBuffer(),
    },
    { timeoutMs: 60_000, ...options },
  )
