import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import { exportProjectArchive, projectExportUrl } from '@/api/endpoints'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
  vi.useRealTimers()
})

describe('projectExportUrl', () => {
  it('formats the project export endpoint URL under /api/v1', () => {
    expect(projectExportUrl('proj-123')).toBe('/api/v1/projects/proj-123/export')
    expect(projectExportUrl('a/b c')).toBe('/api/v1/projects/a%2Fb%20c/export')
  })
})

describe('exportProjectArchive', () => {
  it('extracts UTF-8 filename from Content-Disposition and returns the archive Blob', async () => {
    const zipBytes = new Uint8Array([0x50, 0x4b, 0x03, 0x04])
    const expectedBlob = new Blob([zipBytes], { type: 'application/zip' })
    const headers = new Headers({
      'Content-Disposition':
        "attachment; filename=\"project-export.zip\"; filename*=UTF-8''%E7%A0%94%E6%8A%A5%E9%A1%B9%E7%9B%AE-2026.zip",
    })

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers,
      blob: () => Promise.resolve(expectedBlob),
    } as unknown as Response)
    globalThis.fetch = fetchMock

    const result = await exportProjectArchive('proj-42')

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/projects/proj-42/export',
      expect.objectContaining({ method: 'GET', signal: expect.any(AbortSignal) }),
    )
    expect(result.filename).toBe('研报项目-2026.zip')
    expect(result.blob).toBe(expectedBlob)
  })

  it('falls back to project-export.zip when Content-Disposition header is missing', async () => {
    const expectedBlob = new Blob(['zip'], { type: 'application/zip' })
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers(),
      blob: () => Promise.resolve(expectedBlob),
    } as unknown as Response)

    const result = await exportProjectArchive('proj-fallback')

    expect(result.filename).toBe('project-export.zip')
    expect(result.blob).toBe(expectedBlob)
  })

  it('maps 404 JSON error envelope responses to ApiError', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      headers: new Headers({ 'Content-Type': 'application/json' }),
      text: () =>
        Promise.resolve(
          JSON.stringify({
            error: {
              code: 'project_not_found',
              message: '项目不存在',
              details: { project_id: 'missing-id' },
            },
          }),
        ),
    } as unknown as Response)

    const err = await exportProjectArchive('missing-id').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({
      name: 'ApiError',
      code: 'project_not_found',
      status: 404,
      message: '项目不存在',
      details: { project_id: 'missing-id' },
    })
  })

  it('enforces the 180s default timeout via AbortController', async () => {
    vi.useFakeTimers()
    const setTimeoutSpy = vi.spyOn(globalThis, 'setTimeout')
    globalThis.fetch = vi.fn().mockImplementation((_url, init?: RequestInit) => {
      const signal = init?.signal
      return new Promise<Response>((_resolve, reject) => {
        signal?.addEventListener('abort', () => {
          reject(new DOMException('The operation was aborted.', 'AbortError'))
        })
      })
    })

    const pending = exportProjectArchive('proj-slow')
    const caught = pending.catch((err) => err)

    expect(setTimeoutSpy).toHaveBeenCalledWith(expect.any(Function), 180_000)
    await vi.advanceTimersByTimeAsync(180_000)

    const err = await caught
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).code).toBe('timeout')
    expect((err as ApiError).status).toBe(0)
  })
})
