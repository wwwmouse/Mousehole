import { expect, test } from '@playwright/test'

import { installMockApi } from './mockApi'

test('home renders combined overview with switchable charts', async ({ page }) => {
  await installMockApi(page)
  await page.goto('/')
  await expect(page.locator('.overview-card')).toBeVisible()
  await expect(page.locator('.bar-chart')).toHaveCount(1)
  await expect(page.locator('.bar-chart__bar')).toHaveCount(7)
  await expect(page.locator('.hero__metrics')).toBeVisible()
  await expect(page.locator('.hero__metric')).toHaveCount(4)
  await page.getByRole('tab', { name: 'Token' }).click()
  await expect(page.locator('.bar-chart__bar')).toHaveCount(7)
  // Internal usage-completeness details must not be exposed to users.
  await expect(page.getByText('数据不完整')).toHaveCount(0)
  await page.screenshot({ path: 'test-results/home-stats.png', fullPage: true })
})

test('global tasks page is reachable from navigation', async ({ page }) => {
  await installMockApi(page)
  await page.goto('/')
  await page.getByRole('link', { name: '全部任务' }).first().click()
  await expect(page).toHaveURL(/\/tasks$/)
  await expect(page.getByRole('heading', { name: '全部任务' })).toBeVisible()
  await expect(page.getByRole('button', { name: '新建任务' }).first()).toBeVisible()
  await expect(page.getByLabel('按项目筛选')).toBeVisible()
  await expect(page.getByLabel('按状态筛选')).toBeVisible()
})

test('core closed loop: upload file -> create project -> task -> chat -> artifact', async ({
  page,
}) => {
  await installMockApi(page)

  // 1) Upload a file into the Global Library.
  await page.goto('/library')
  await expect(page.getByRole('heading', { name: '资料库' })).toBeVisible()
  await page.locator('input[type="file"]').setInputFiles({
    name: 'e2e-notes.md',
    mimeType: 'text/markdown',
    buffer: Buffer.from('# E2E Notes\n\nMock content'),
  })
  await expect(
    page.locator('.cell-file__name', { hasText: 'e2e-notes.md' }),
  ).toBeVisible()

  // 2) Create a Project and open it.
  await page.goto('/projects')
  await page.getByRole('button', { name: '新建项目' }).first().click()
  await page.getByPlaceholder('例如：Agent Learning').fill('E2E Project')
  await page.getByRole('button', { name: '创建项目' }).click()
  const projectCard = page.locator('.project-card__name', { hasText: 'E2E Project' })
  await expect(projectCard).toBeVisible()
  await projectCard.click()

  // Project Dossier opens on Timeline tab.
  await expect(page.getByRole('tab', { name: '档案时间线' })).toBeVisible()

  // 3) Create a Task from the project dossier rail.
  await page.getByRole('button', { name: '新建任务' }).first().click()

  // File content is directly accessible from the left Sources pane (no tab switching).
  await page.locator('.file-item__main--button').first().click()
  const previewDialog = page.getByRole('dialog')
  await expect(previewDialog).toContainText('E2E Notes')
  await page.keyboard.press('Escape')

  const composer = page.getByLabel('对话输入框')
  await expect(composer).toBeVisible()
  await composer.fill('请生成一份 E2E 测试成果')
  await composer.press('Enter')

  // Mock SSE returns an artifact and a normal assistant reply.
  await expect(page.getByText('这是 Mock 生成的核心闭环成果。').first()).toBeVisible()
  await expect(page.getByText('思路链')).toBeVisible()
  await expect(page.locator('.artifact-receipt')).toContainText('本轮生成了 1 个成果')

  // 4) Open Artifacts in the right Inspector pane, preview and download.
  await page.getByRole('button', { name: '查看成果' }).click()
  await expect(page.locator('.artifacts-series__title', { hasText: 'E2E 系列' })).toBeVisible()
  await expect(
    page.locator('.artifacts-preview__title', { hasText: 'E2E 成果' }),
  ).toBeVisible()

  // Artifact highlights its source message right beside the inspector.
  await page.getByRole('button', { name: '查看来源消息' }).click()
  await expect(page.locator('.chat-message--highlight')).toContainText(
    '这是 Mock 生成的核心闭环成果。',
  )

  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出成果' }).click()
  await page.getByRole('menuitem', { name: /Markdown/ }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('e2e-artifact.md')

  // 5) Delete the artifact version (mock) and confirm the empty state.
  await page.getByRole('button', { name: '更多操作' }).click()
  await page.getByRole('menuitem', { name: '删除当前版本' }).click()
  const dialog = page.getByRole('dialog', { name: '删除成果版本' })
  await dialog.getByRole('button', { name: '删除' }).click()
  await expect(page.getByText('还没有成果')).toBeVisible()
})
