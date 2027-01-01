import { afterEach, describe, expect, it, vi } from 'vitest'

import { streamTaskChat } from '@/api/chat'
import { ApiError, request } from '@/api/client'
import { rewriteArtifactSelection, uploadFile } from '@/api/endpoints'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
  vi.useRealTimers()
})

describe('api/client request()', () => {
  it('enforces timeout across both fetch() and response.text() body reading', async () => {
    vi.useFakeTimers()
    globalThis.fetch = vi.fn().mockImplementation((_url, init?: RequestInit) => {
      const signal = init?.signal
      return Promise.resolve({
        ok: true,
        status: 200,
        text: () =>
          new Promise<string>((_resolve, reject) => {
            signal?.addEventListener('abort', () => {
              reject(new DOMException('The operation was aborted.', 'AbortError'))
            })
          }),
      } as unknown as Response)
    })

    const pending = request('/slow-body', { timeoutMs: 100 })
    const caught = pending.catch((err) => err)
    await vi.advanceTimersByTimeAsync(150)

    const err = await caught
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).code).toBe('timeout')
    expect((err as ApiError).status).toBe(0)
  })

  it('rejects non-JSON 200 responses (e.g. Nginx SPA HTML fallback) with invalid_json ApiError', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: () => Promise.resolve('<!doctype html><html><body>SPA</body></html>'),
    } as unknown as Response)

    await expect(request('/projects')).rejects.toMatchObject({
      name: 'ApiError',
      code: 'invalid_json',
      status: 200,
    })
  })

  it('returns undefined cleanly on 204 No Content and empty 200 responses', async () => {
    globalThis.fetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      status: 204,
      text: () => Promise.resolve(''),
    } as unknown as Response)

    await expect(request<void>('/tasks/1', { method: 'DELETE' })).resolves.toBeUndefined()

    globalThis.fetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      status: 200,
      text: () => Promise.resolve(''),
    } as unknown as Response)

    await expect(request<void>('/empty')).resolves.toBeUndefined()
  })

  it('uses extended timeouts for upload and rewrite endpoints', async () => {
    vi.useFakeTimers()
    const setTimeoutSpy = vi.spyOn(globalThis, 'setTimeout')
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: () => Promise.resolve(JSON.stringify({ id: 'f1' })),
    } as unknown as Response)

    const file = new File(['hello'], 'doc.md', { type: 'text/markdown' })
    await uploadFile(file)
    expect(setTimeoutSpy).toHaveBeenCalledWith(expect.any(Function), 180_000)

    await rewriteArtifactSelection('art-1', {
      selected_text: 'old',
      instruction: 'improve',
    })
    expect(setTimeoutSpy).toHaveBeenCalledWith(expect.any(Function), 120_000)
  })
})

describe('api/chat streamTaskChat()', () => {
  it('flushes multi-byte UTF-8 chunks, parses CRLF frames, and releases reader lock', async () => {
    const encoder = new TextEncoder()
    const payloadBytes = encoder.encode('event: delta\r\ndata: {"text":"你好世界"}\r\n\r\n')
    // Split right in the middle of a multi-byte UTF-8 character (`好`).
    const splitAt = payloadBytes.indexOf(0xe5) + 1
    const chunk1 = payloadBytes.slice(0, splitAt)
    const chunk2 = payloadBytes.slice(splitAt)

    let locked = true
    const releaseLock = vi.fn(() => {
      locked = false
    })
    const cancel = vi.fn().mockResolvedValue(undefined)
    let readIdx = 0
    const chunks = [chunk1, chunk2]

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      body: {
        getReader: () => ({
          read: async () => {
            if (readIdx < chunks.length) {
              return { value: chunks[readIdx++], done: false }
            }
            return { value: undefined, done: true }
          },
          releaseLock,
          cancel,
        }),
      },
    } as unknown as Response)

    const deltas: string[] = []
    await streamTaskChat(
      'task-1',
      { content: 'hi' },
      { onDelta: (t) => deltas.push(t) },
    )

    expect(deltas).toEqual(['你好世界'])
    expect(releaseLock).toHaveBeenCalledTimes(1)
    expect(locked).toBe(false)
  })

  it('resets idle timeout on keepalive bytes and aborts when stream truly stalls', async () => {
    vi.useFakeTimers()
    const encoder = new TextEncoder()
    const cancel = vi.fn().mockResolvedValue(undefined)
    const releaseLock = vi.fn()

    const callbacks: {
      resolveNextRead: ((res: { value?: Uint8Array; done: boolean }) => void) | null
      rejectNextRead: ((err: unknown) => void) | null
    } = {
      resolveNextRead: null,
      rejectNextRead: null,
    }

    globalThis.fetch = vi.fn().mockImplementation((_url, init?: RequestInit) => {
      const signal = init?.signal
      signal?.addEventListener('abort', () => {
        callbacks.rejectNextRead?.(new DOMException('aborted', 'AbortError'))
      })
      return Promise.resolve({
        ok: true,
        status: 200,
        body: {
          getReader: () => ({
            read: () =>
              new Promise<{ value?: Uint8Array; done: boolean }>((resolve, reject) => {
                callbacks.resolveNextRead = resolve
                callbacks.rejectNextRead = reject
              }),
            releaseLock,
            cancel,
          }),
        },
      } as unknown as Response)
    })

    const promise = streamTaskChat(
      'task-1',
      { content: 'wait' },
      {},
      undefined,
      { connectTimeoutMs: 1000, idleTimeoutMs: 500 },
    )
    const caught = promise.catch((err) => err)

    // Advance 300ms, then receive a keepalive comment -> resets 500ms idle timer.
    await vi.advanceTimersByTimeAsync(300)
    callbacks.resolveNextRead?.({ value: encoder.encode(': keepalive\n\n'), done: false })
    await Promise.resolve()

    // Another 300ms (total 600ms > 500ms, but only 300ms since last byte) -> still alive.
    await vi.advanceTimersByTimeAsync(300)
    expect(cancel).not.toHaveBeenCalled()

    // Another 250ms (550ms since last byte) -> idle timeout triggers!
    await vi.advanceTimersByTimeAsync(250)
    const err = await caught
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).code).toBe('stream_timeout')
    expect(cancel).toHaveBeenCalled()
    expect(releaseLock).toHaveBeenCalledTimes(1)
  })
})
