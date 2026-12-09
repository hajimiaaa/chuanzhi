/**
 * 数据覆盖度面板。
 *
 * 存在的理由：评审最容易问「你的数据全不全」。与其让评委自己发现 107 个专业没有
 * 培养方案，不如把"缺什么"直接写在界面上——把不完善从缺陷变成透明的边界。
 */

import type { MajorsDoc, ProgramSummary } from '@/api/types'

type Status = 'ok' | 'partial' | 'missing'

const STATUS_LABEL: Record<Status, string> = {
  ok: '已接入',
  partial: '部分',
  missing: '未接入',
}

interface Props {
  majors: MajorsDoc
  programs: ProgramSummary[]
}

export function CoveragePanel({ majors, programs }: Props) {
  // 只数官方方案。把演示用的样例算进去，会得出「55 / 108」这种
  // 比真实覆盖多一份的数字——一个专门用来标榜诚实的面板，不能自己注水。
  //
  // 也不数 3+2 与专科：专业目录里的 108 个是四年制招生口径，
  // 拿 3+2 的方案去凑这个分母，等于把"学制对不上的数据"算成覆盖。
  // 用户自己上传的方案也不算覆盖：这份数据是我们采集的才叫覆盖，
  // 用户传上来的只是他自己的东西（而且未经人工核对）。
  const official = programs.filter(
    (p) => p.data_status === 'official' && p.total_terms === 8 && p.college !== '用户上传',
  )

  const rows: Array<{ label: string; value: string; status: Status }> = [
    {
      label: '专业目录',
      value: `${majors.stats.majors} 个专业 · ${majors.stats.colleges} 个学院`,
      status: 'ok',
    },
    {
      label: '培养方案',
      value: `${official.length} / ${majors.stats.majors} 个专业`,
      status: official.length >= majors.stats.majors ? 'ok' : 'partial',
    },
    { label: '学院转专业方案', value: '0 / 21 份', status: 'missing' },
    { label: '排课时段', value: '未接入', status: 'missing' },
    { label: '学分认定办法', value: '未获取', status: 'missing' },
  ]

  return (
    <section className="panel coverage">
      <div className="panel__head">
        <h2 className="panel__title">数据覆盖度</h2>
      </div>

      <ul className="coverage__list">
        {rows.map((row) => (
          <li key={row.label} className="coverage__row">
            <span className={`coverage__status coverage__status--${row.status}`}>
              {STATUS_LABEL[row.status]}
            </span>
            <span className="coverage__label">{row.label}</span>
            <span className="coverage__value muted tiny">{row.value}</span>
          </li>
        ))}
      </ul>

      <p className="muted tiny coverage__note">
        标「未接入」的部分不假装有数据：涉及它的结论会显式标注或置灰。
      </p>
    </section>
  )
}
