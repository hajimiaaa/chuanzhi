/**
 * 规则问答（认知入口）：带引用的检索。
 *
 * 三条不可越过的线：
 *  1. **只展示后端返回的条款/缺口**：引文由后端从规则 JSON 取，前端不改写、不补全；
 *  2. **没命中就说没命中**：落 `gaps` 告诉学生"校级文件没写，去哪里查"，
 *     而不是让模型自由发挥；
 *  3. **mock 也可以完整用**：无 API Key 时后端给确定性模板答案；
 *     有 Key 时 `llm_text` 只是把同一批材料写成通顺的话，引文仍以 citations 为准。
 */

import { useRef, useState } from 'react'

import { describeError } from '@/api/client'
import { askRules } from '@/api/endpoints'
import type { RuleAskResponse } from '@/api/types'

const EXAMPLES = [
  '通识必修平均 72，能转计算机吗',
  '转计算机要笔试吗',
  '跨校区转专业有额外限制吗',
  '最多能转几次',
]

interface Props {
  /** 当前 data/rules 下的文件数，用来在标题里说明检索范围 */
  docCount: number
}

export function RuleAskPanel({ docCount }: Props) {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState<RuleAskResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const requestId = useRef(0)

  const run = async (text: string) => {
    const trimmed = text.trim()
    if (!trimmed) return
    const id = ++requestId.current
    setLoading(true)
    setError('')
    try {
      const response = await askRules(trimmed)
      if (id !== requestId.current) return
      setResult(response)
    } catch (cause) {
      if (id !== requestId.current) return
      setError(describeError(cause))
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }

  return (
    <section className="panel rule-ask">
      <header className="panel__head">
        <h2 className="panel__title">问一句</h2>
        <span className="muted tiny">
          检索 {docCount} 份校级文件的全部条款 · 命中给条号与逐字引用，查不到就落到缺口
        </span>
      </header>

      <form
        className="rule-ask__form"
        onSubmit={(event) => {
          event.preventDefault()
          void run(question)
        }}
      >
        <input
          className="rule-ask__input"
          type="text"
          value={question}
          maxLength={500}
          placeholder="例如：通识必修平均 72，能转计算机吗"
          aria-label="输入转专业问题"
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button className="btn btn--primary tiny" type="submit" disabled={loading || !question.trim()}>
          {loading ? '检索中…' : '查规则'}
        </button>
      </form>

      <div className="rule-ask__examples">
        {EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            className="chip"
            onClick={() => {
              setQuestion(example)
              void run(example)
            }}
          >
            {example}
          </button>
        ))}
      </div>

      {error && <div className="rule-ask__error small">{error}</div>}

      {result && (
        <div className="rule-ask__result" aria-live="polite">
          <div className="rule-ask__meta muted tiny">
            归类：{result.category_label}
            {result.provider !== 'mock' && ` · ${result.provider}`}
            {result.provider === 'mock' && ' · 确定性检索（未调用大模型）'}
            {!result.matched && ' · 未匹配到规则类别'}
          </div>

          {result.llm_error && (
            <div className="rule-ask__error tiny">
              {result.llm_error}
            </div>
          )}

          <div className="rule-ask__answer small">
            {result.llm_text ? result.llm_text : result.answer}
          </div>

          {result.citations.length > 0 && (
            <div className="rule-ask__block">
              <div className="rule-ask__block-title">引用条款（{result.citations.length}）</div>
              {result.citations.map((citation) => (
                <article key={`${citation.doc_id}-${citation.provision_id}`} className="rule-ask__cite">
                  <div className="rule-ask__cite-head tiny">
                    <span className="badge badge--mono">{citation.verdict_label}</span>
                    <span className="muted">
                      《{citation.doc_title}》{citation.clause}
                    </span>
                  </div>
                  <blockquote className="rule-ask__quote">{citation.quote}</blockquote>
                  {citation.defers_to && (
                    <div className="muted tiny">指向：{citation.defers_to}</div>
                  )}
                </article>
              ))}
            </div>
          )}

          {result.gaps.length > 0 && (
            <div className="rule-ask__block">
              <div className="rule-ask__block-title">校级文件未规定（{result.gaps.length}）</div>
              {result.gaps.map((gap) => (
                <div key={`${gap.doc_id}-${gap.category}`} className="rule-ask__gap">
                  <div className="small">
                    <strong>{gap.category_label}</strong> · 《{gap.doc_title}》
                  </div>
                  <div className="muted tiny">{gap.detail}</div>
                  <div className="muted tiny">去哪里查：{gap.where_to_find}</div>
                </div>
              ))}
            </div>
          )}

          {result.confirmation.length > 0 && (
            <div className="rule-ask__block">
              <div className="rule-ask__block-title">还需要确认</div>
              <ul className="rule-ask__confirm">
                {result.confirmation.map((item) => (
                  <li key={item} className="small">{item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  )
}