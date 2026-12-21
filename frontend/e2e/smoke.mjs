/**
 * 课径 CoursePath —— 端到端冒烟（Playwright，无头）。
 *
 * 只走一条学生真实会走的路径，把「从数据到界面」这一层也钉住：
 *   首次访问先选专业 → 搜「计算机科学与技术」→ 展开 3 个官方方向 → 选「云计算」
 *   → 断言 data_status=official → 拖错一门课 → 冲突出现
 *   → 批量粘贴成绩单 → 五类清单出现
 *   → 切到规则页，切换两份校级文件 → 问一句 → 命中条号 + 逐字引用
 *
 * 运行前提：后端（:8000）与前端（:5173，dev 或 preview）已启动。
 * CI 里由 .github/workflows/ci.yml 负责起服务；本地先 `uvicorn` 与 `npm run dev`。
 *
 * 用法:
 *   cd frontend && npm run e2e
 *   E2E_BASE_URL=http://localhost:5173 npm run e2e
 *
 * 本地没装 Playwright 自带的 Chromium 时，自动回退到系统 Edge（Windows）。
 */

import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'

import { chromium } from 'playwright'

const BASE = (process.env.E2E_BASE_URL || 'http://localhost:5173').replace(/\/$/, '')
const API_BASE = (process.env.E2E_API_BASE || 'http://127.0.0.1:8000').replace(/\/$/, '')
const EDGE_PATHS = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
]

async function launchBrowser() {
  try {
    return await chromium.launch({ headless: true })
  } catch (error) {
    const fallback = process.env.E2E_BROWSER || EDGE_PATHS.find((path) => existsSync(path))
    if (!fallback) throw error
    return chromium.launch({ headless: true, executablePath: fallback })
  }
}

async function waitForHttp(url, timeoutMs = 30_000) {
  const started = Date.now()
  let lastError = null
  while (Date.now() - started < timeoutMs) {
    try {
      const response = await fetch(url)
      if (response.ok) return
      lastError = new Error(`HTTP ${response.status}`)
    } catch (error) {
      lastError = error
    }
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  throw new Error(`等待 ${url} 超时：${lastError}`)
}

async function drag(page, sourceSelector, targetSelector) {
  const source = page.locator(sourceSelector)
  const target = page.locator(targetSelector)
  await source.scrollIntoViewIfNeeded()
  const from = await source.boundingBox()
  const to = await target.boundingBox()
  assert.ok(from && to, `找不到拖拽元素：${sourceSelector} → ${targetSelector}`)
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
  await page.mouse.down()
  // dnd-kit 需要先超过激活距离，再移到目标
  await page.mouse.move(from.x + from.width / 2 + 10, from.y + from.height / 2 + 10, { steps: 5 })
  await page.mouse.move(to.x + to.width / 2, to.y + Math.min(40, to.height / 2), { steps: 20 })
  await page.waitForTimeout(150)
  await page.mouse.up()
}

const steps = []
async function step(name, fn) {
  const started = Date.now()
  await fn()
  steps.push(`${name} (${Date.now() - started}ms)`)
  console.log(`[OK] ${name}`)
}

async function main() {
  await waitForHttp(`${API_BASE}/api/health`)
  await waitForHttp(`${BASE}/`)

  const browser = await launchBrowser()
  const context = await browser.newContext({ viewport: { width: 1600, height: 1100 } })
  const page = await context.newPage()
  const pageErrors = []
  page.on('pageerror', (error) => pageErrors.push(String(error)))
  page.on('console', (message) => {
    if (message.type() === 'error') pageErrors.push(message.text())
  })

  try {
    await step('首次访问先选专业（108 个目录，未接入置灰）', async () => {
      await page.goto(`${BASE}/`, { waitUntil: 'networkidle' })
      await page.waitForSelector('#major-picker')
      assert.match(await page.locator('.landing__title').innerText(), /你是哪个专业的/)
      const off = await page.locator('.picker__item--off').count()
      assert.ok(off > 0, '选专业页应列出未接入的目录项（置灰）')
      assert.match(await page.locator('.picker__head').innerText(), /专业（108）/)
    })

    await step('搜索计算机：展开 3 个官方方向，样例不抢目录 key', async () => {
      await page.fill('#major-picker-search', '计算机科学与技术')
      const group = page.locator('.picker__group > .picker__item').first()
      await group.waitFor()
      assert.match(await group.innerText(), /3 个方向/)
      await group.click()
      const children = page.locator('.picker__children .picker__item')
      assert.equal(await children.count(), 3)
      const childText = (await children.allInnerTexts()).join('\n')
      assert.match(childText, /云计算/)
      assert.match(childText, /虚拟现实/)
      assert.match(childText, /UI与多媒体交互设计/)
      // 样例只出现在「演示样例」区
      const demoText = await page.locator('.picker__demos').innerText()
      assert.match(demoText, /样例/)
      assert.ok(!childText.includes('119 学分'), '样例不应出现在官方方向里')
    })

    await step('选中官方「云计算」→ data_status=official', async () => {
      await page.locator('.picker__children .picker__item', { hasText: '云计算' }).click()
      await page.waitForSelector('[data-course="A111001"]')
      const header = await page.locator('.shell__bar').first().innerText()
      assert.match(header, /计算机科学与技术（云计算）专业/)
      assert.ok(!header.includes('样例数据'), '选中的应是官方方案，不是样例')
      const api = await page.request.get(
        `${API_BASE}/api/programs/${encodeURIComponent('计算机科学与技术云计算专业-2023')}`,
      )
      assert.equal(api.status(), 200)
      const program = await api.json()
      assert.equal(program.data_status, 'official')
      assert.equal(program.total_terms, 8)
    })

    await step('把大学语文拖到第 2 学期 → 冲突出现', async () => {
      await drag(page, '[data-term="1"] [data-course="A111001"]', '[data-term="2"] .lane__body')
      await page.waitForTimeout(800)
      assert.equal(await page.locator('[data-term="2"] [data-course="A111001"]').count(), 1)
      const body = await page.locator('body').innerText()
      assert.match(body, /只在第 1 学期开课/)
    })

    await step('补修核算：批量粘贴成绩单 → 五类清单', async () => {
      await page.locator('.navtabs button', { hasText: '补修核算' }).click()
      await page.getByRole('button', { name: '批量粘贴成绩单' }).click()
      await page.locator('.transcript__textarea').fill(
        'D121001\t高等数学A1\t6\t92\nA111001\t大学语文\t1\t85\n',
      )
      await page.getByRole('button', { name: '解析并导入' }).click()
      await page.waitForSelector('.gapview__tiles')
      assert.match(await page.locator('.transcript__paste-actions').innerText(), /识别 2 门/)
      const tiles = await page.locator('.gapview__tiles').innerText()
      for (const label of ['需补修', '需重修', '可能可折抵', '待认定', '已认定']) {
        assert.ok(tiles.includes(label), `五类清单缺少「${label}」`)
      }
      assert.match(await page.locator('.gapview__note').first().innerText(), /必修部分共/)
    })

    await step('转专业规则：切换两份文件 + 带引用问答', async () => {
      await page.locator('.navtabs button', { hasText: '转专业规则' }).click()
      await page.waitForSelector('.rules__docs')
      // 两份校级文件都可切换
      await page.locator('.rules__docs button', { hasText: '校级通知' }).click()
      await page.waitForFunction(
        () => document.querySelector('.rules__title')?.textContent?.includes('2024级'),
      )
      await page.locator('.rules__docs button', { hasText: '校级办法' }).click()
      await page.waitForFunction(
        () => document.querySelector('.rules__title')?.textContent?.includes('管理办法'),
      )

      await page.waitForSelector('.rule-ask')
      await page.fill('.rule-ask__input', '通识必修平均 72，能转计算机吗')
      await page.getByRole('button', { name: '查规则' }).click()
      await page.waitForSelector('.rule-ask__result')
      const answer = await page.locator('.rule-ask__result').innerText()
      assert.match(answer, /分数门槛/)
      assert.match(answer, /第六条（三）/)
      assert.match(answer, /平均分不低于 70 分/)
      assert.match(answer, /校级文件未规定/)
    })

    await step('全程无页面错误', async () => {
      assert.deepEqual(pageErrors, [])
    })
  } catch (error) {
    await page.screenshot({ path: 'e2e-failure.png', fullPage: true }).catch(() => {})
    throw error
  } finally {
    await browser.close()
  }

  console.log(`\n[√] E2E 冒烟通过：${steps.length} 步`)
}

main().catch((error) => {
  console.error('\n[×] E2E 失败：', error)
  process.exit(1)
})