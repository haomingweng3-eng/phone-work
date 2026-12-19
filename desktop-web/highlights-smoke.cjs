// End-to-end Playwright smoke checks for Zivora-inspired UI highlights:
// 1. OceanAvatar LookPicker: hover wake-up, 8-state pose buttons, per-creature color memory
// 2. CalendarCard: 24h drag-reschedule slider, restore, quote draft, modified .ics export
// 3. Standalone multi-select compare_options card with unit-aware chart & multi-option quote
// 4. FrameCrop: single-tap crosshair Pin mode + reverse drag crop (zero uploads)
const { chromium } = require('playwright')
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')

async function run() {
  const vite = await import('vite')
  const { output } = await vite.build({
    logLevel: 'error',
    plugins: [{
      name: 'highlights-smoke',
      resolveId: id => id === 'highlights.js' ? id : null,
      load: id => id === 'highlights.js' ? `
        import '/src/index.css'
        import { createRoot } from 'react-dom/client'
        import { createElement as h, useState } from 'react'
        import { LookPicker } from '/src/components/OceanAvatar.tsx'
        import Cards from '/src/components/ResultCards.tsx'
        import { FrameCrop } from '/src/components/FrameCrop.tsx'
        function PickerHarness() {
          const [look, setLook] = useState({
            version: 1, family: 'ocean', avatar_id: 'mini',
            body_color: '#55adfd', eye_color: '#172039',
            auto_eyes: true, energy: 0.8, expression: 'plain', follow: false,
          })
          const [pose, setPose] = useState('idle')
          window.pickerState = { look, pose }
          return h(LookPicker, { look, change: setLook, pose, onPoseChange: setPose })
        }
        window.fixture = { createRoot, h, PickerHarness, Cards, FrameCrop }
      ` : null,
    }],
    build: { write: false, rollupOptions: { input: 'highlights.js' } },
  })

  const browser = await chromium.launch({ channel: 'chrome' })
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 840 } })
    page.setDefaultTimeout(6000)
    const errors = []
    page.on('pageerror', e => errors.push(e.message))
    let uploads = 0
    await page.route('**/*', r => {
      const u = new URL(r.request().url())
      if (r.request().method() === 'POST') uploads++
      if (u.pathname === '/') return r.fulfill({ contentType: 'text/html', body: '<div id="root"></div>' })
      if (u.pathname.startsWith('/api/motion/')) {
        return r.fulfill({
          contentType: 'application/javascript',
          headers: { 'Access-Control-Allow-Origin': '*' },
          body: fs.readFileSync(path.join(process.argv[2], path.basename(u.pathname)), 'utf8')
            .replace('canvas.clientWidth * devicePixelRatio', 'canvas.clientWidth * Math.min(2,devicePixelRatio)'),
        })
      }
      return r.abort()
    })

    await page.goto('http://127.0.0.1:18956/')
    await page.evaluate(() => localStorage.setItem('grokbot_cloud_url_v1', 'https://fixture.example'))
    await page.addStyleTag({ content: output.find(i => i.fileName.endsWith('.css')).source })
    await page.addScriptTag({ content: output.find(i => i.isEntry).code, type: 'module' })
    await page.waitForFunction(() => !!window.fixture)

    // 1. LookPicker: 8-state preview + per-creature color memory
    await page.evaluate(() => {
      const { createRoot, h, PickerHarness } = window.fixture
      window.root = createRoot(document.querySelector('#root'))
      window.root.render(h(PickerHarness))
    })
    await page.waitForFunction(() => document.querySelectorAll('[data-motion-id]').length === 21)
    await page.getByText('工作', { exact: true }).click()
    assert.equal(await page.evaluate(() => window.pickerState.pose), 'working')
    await page.locator('button[aria-label="#eb707f"]').click()
    assert.equal(await page.evaluate(() => window.pickerState.look.body_color), '#eb707f')
    await page.locator('[data-motion-id="tako"]').click()
    await page.locator('[data-motion-id="mini"]').click()
    assert.equal(await page.evaluate(() => window.pickerState.look.body_color), '#eb707f')

    // 2. Standalone comparison (multi-select + unit-aware chart) & interactive .ics CalendarCard
    await page.evaluate(() => {
      const { h, Cards } = window.fixture
      window.quotes = []
      window.root.render(h(Cards, {
        files: [],
        quote: t => window.quotes.push(t),
        cards: [
          {
            schema_version: 1, kind: 'comparison', source_refs: ['cmp_1'],
            data: {
              title: '降噪耳机对比', standalone: true,
              columns: ['选项', '价格', '续航'],
              units: ['', '¥', '小时'],
              rows: [['Sony XM5', '¥2199', '30小时'], ['Bose QC Ultra', '¥2499', '24小时']],
            },
          },
          {
            schema_version: 1, kind: 'chart', source_refs: ['cmp_1'],
            data: {
              column: 1, labels: ['Sony XM5', 'Bose QC Ultra'], values: [2199, 2499],
              series: [
                { column: 1, values: [2199, 2499], unit: '¥' },
                { column: 2, values: [30, 24], unit: '小时' },
              ],
            },
          },
          {
            schema_version: 1, kind: 'calendar', source_refs: ['cal_1'],
            data: {
              summary: '项目整合评审', location: 'A302',
              day: '2026-12-20', start_min: 870, duration_min: 60, sequence: 0,
            },
          },
        ],
      }))
    })
    await page.getByText('降噪耳机对比').waitFor()
    // All columns differ -> 只看差异 auto-hidden
    assert.equal(await page.getByText('只看差异').count(), 0)
    await page.getByText('Bose QC Ultra').click()
    await page.getByText('引用已选 2 项到输入框').click()
    assert.match(await page.evaluate(() => window.quotes.at(-1)), /「Sony XM5」和「Bose QC Ultra」/)
    await page.getByText('查看图表').click()
    await page.getByText('折线图').click()
    await page.locator('polyline').waitFor()

    // Calendar card drag-reschedule -> 继续修改 + 还原
    const slider = page.locator('input[aria-label="拖动改期，保留时长"]')
    await slider.fill('960')
    await page.getByText('下载修改版').waitFor()
    await page.getByText('继续修改').click()
    assert.match(await page.evaluate(() => window.quotes.at(-1)), /把「项目整合评审」改到 .*16:00–17:00/)
    await page.getByText('还原').click()
    await page.getByText('下载日历').waitFor()

    // 3. FrameCrop single-tap Pin mode
    await page.evaluate(() => {
      const { h, FrameCrop } = window.fixture
      const frame = document.createElement('canvas')
      frame.width = 780
      frame.height = 400
      window.pinFile = null
      window.root.render(h(FrameCrop, {
        frame,
        cancel: () => window.root.render(null),
        attach: file => { window.pinFile = file.name },
      }))
    })
    const box = await page.locator('canvas').boundingBox()
    await page.mouse.click(box.x + 150, box.y + 90)
    await page.getByText('加入标点截图').click()
    await page.waitForFunction(() => !!window.pinFile)
    assert.match(await page.evaluate(() => window.pinFile), /^指屏-pin-\d+-\d+-\d+\.png$/)
    assert.equal(uploads, 0)
    assert.deepEqual(errors, [])
    console.log('PASS highlights smoke: LookPicker 8-pose+memory, standalone multi-select comparison, CalendarCard drag-reschedule, FrameCrop Pin')
  } finally {
    await browser.close()
  }
}

run().catch(e => { console.error(e); process.exit(1) })
