import { expect, test } from '@playwright/test'

/**
 * Fullstack smoke E2E against a REAL FastAPI backend + isolated SQLite DB +
 * local Fake OpenAI stub + vite preview reverse proxy.
 * Run via: `python scripts/run_fullstack_e2e.py` (sets FULLSTACK_E2E=1).
 */
test.skip(!process.env.FULLSTACK_E2E, '仅在 FULLSTACK_E2E=1 时运行真实后端全栈联调测试')

test('fullstack golden loop: real upload -> index -> project/task -> SSE tool -> reload -> docx -> search', async ({
  page,
  request,
}) => {
  // 1) Real FormData upload to Global Library & trigger knowledge indexing.
  await page.goto('/library')
  await expect(page.getByRole('heading', { name: '资料库' })).toBeVisible()
  const uniqueContent =
    '# 全栈联调手册\n\nmousehole 报销审批时限为 5 个工作日，超过时限需主管补充说明。\n'
  await page.locator('input[type="file"]').setInputFiles({
    name: 'fullstack-guide.md',
    mimeType: 'text/markdown',
    buffer: Buffer.from(uniqueContent, 'utf-8'),
  })
  await expect(
    page.locator('.cell-file__name', { hasText: 'fullstack-guide.md' }),
  ).toBeVisible()

  // Trigger real indexing via API so the fullstack content search step hits real chunks & vectors.
  const filesResp = await request.get('/api/v1/files?search=fullstack-guide.md')
  expect(filesResp.ok()).toBe(true)
  const files = (await filesResp.json()) as Array<{ id: string; filename: string }>
  const uploadedFile = files.find((item) => item.filename === 'fullstack-guide.md')
  expect(uploadedFile).toBeTruthy()

  const startIdxResp = await request.post(`/api/v1/files/${uploadedFile!.id}/index`)
  expect(startIdxResp.ok()).toBe(true)
  await expect
    .poll(
      async () => {
        const res = await request.get(`/api/v1/files/${uploadedFile!.id}/index`)
        if (!res.ok()) return 'error'
        const job = (await res.json()) as { status?: string } | null
        return job?.status ?? 'none'
      },
      { timeout: 25_000, intervals: [500, 800, 1000] },
    )
    .toBe('completed')

  // 2) Create Project & Task and bind the uploaded file.
  await page.goto('/projects')
  await page.getByRole('button', { name: '新建项目' }).first().click()
  await page.getByPlaceholder('例如：Agent Learning').fill('Fullstack Project')
  await page.getByRole('button', { name: '创建项目' }).click()
  const projectCard = page.locator('.project-card__name', { hasText: 'Fullstack Project' })
  await expect(projectCard).toBeVisible()
  await projectCard.click()

  await page.getByRole('button', { name: '新建任务' }).first().click()
  await expect(page).toHaveURL(/\/tasks\//)
  const taskId = page.url().split('/tasks/')[1]?.split('?')[0]
  expect(taskId).toBeTruthy()

  const bindResp = await request.post(`/api/v1/tasks/${taskId}/files`, {
    data: { file_id: uploadedFile!.id, action: 'include' },
  })
  expect(bindResp.ok()).toBe(true)
  await page.reload()
  await expect(page.locator('.file-item__main--button', { hasText: 'fullstack-guide.md' })).toBeVisible()

  // 3) Send message in work mode -> real backend SSE stream -> save_artifact tool -> [S1] citation.
  const composer = page.getByLabel('对话输入框')
  await expect(composer).toBeVisible()
  await composer.fill('请根据上传资料整理一份包含公式和待办的联调成果')
  await composer.press('Enter')

  await expect(page.getByText('已根据上传资料生成可溯源成果').first()).toBeVisible({ timeout: 25_000 })
  await expect(page.locator('.artifact-receipt')).toContainText('本轮生成了 1 个成果')
  await expect(page.locator('button.md-cite', { hasText: '[S1]' }).first()).toBeVisible()

  // 4) Reload browser page and verify real DB persistence (messages, artifacts, KaTeX).
  await page.reload()
  await expect(page.getByText('已根据上传资料生成可溯源成果').first()).toBeVisible()
  await expect(page.locator('.artifacts-series__title', { hasText: '全栈联调系列' })).toBeVisible()
  await expect(page.locator('.artifacts-preview__title', { hasText: '全栈联调成果' })).toBeVisible()
  await expect(page.locator('.artifacts-preview__body .katex').first()).toBeVisible()

  // 5) Real DOCX export endpoint returns 200, valid MIME, and PK zip magic bytes.
  const seriesResp = await request.get(`/api/v1/tasks/${taskId}/artifact-series`)
  expect(seriesResp.ok()).toBe(true)
  const seriesList = (await seriesResp.json()) as Array<{ current_artifact_id: string }>
  const artifactId = seriesList[0]?.current_artifact_id
  expect(artifactId).toBeTruthy()

  const docxResp = await request.get(`/api/v1/artifacts/${artifactId}/export?format=docx`)
  expect(docxResp.status()).toBe(200)
  expect(docxResp.headers()['content-type']).toContain(
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  )
  const docxBytes = await docxResp.body()
  expect(docxBytes.slice(0, 2).toString('ascii')).toBe('PK')

  // 6) Global Library content search hits the real indexed chunk.
  await page.goto('/library')
  await page.getByRole('button', { name: '搜全文内容' }).click()
  const searchInput = page.getByLabel('搜索资料库')
  await searchInput.fill('报销审批时限')
  await searchInput.press('Enter')
  await expect(page.locator('.search-hit__name', { hasText: 'fullstack-guide.md' }).first()).toBeVisible()
  await expect(page.locator('.search-hit__snippet').first()).toContainText('5 个工作日')
})
