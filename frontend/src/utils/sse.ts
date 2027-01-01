/**
 * Minimal SSE (text/event-stream) framing helpers for the Chat stream client.
 * Pure functions only: no network, no DOM, no Vue.
 *
 * The wire format produced by the backend is one block per event:
 *
 *   event: delta\n
 *   data: {"text":"…"}\n
 *   \n
 *
 * Blocks are separated by a blank line (`\n\n`). Data lines are JSON-joined
 * into a single payload. Malformed JSON (or a block without data) is skipped
 * instead of throwing: a broken frame must never crash the stream reader.
 */

export interface SseEvent {
  /** Event name from the `event:` field; defaults to `message`. */
  event: string
  /** Parsed JSON payload from the `data:` line(s). */
  data: Record<string, unknown>
}

export interface SseParserOptions {
  /**
   * Drop blocks that start with a comment (`: keepalive`).
   */
  skipComments?: boolean
}

export interface SseParser {
  /** Feed a decoded chunk; returns every complete event it contains. */
  feed(chunk: string): SseEvent[]
  /** Flush the trailing buffer (a final event without a blank line). */
  flush(): SseEvent[]
}

export function parseSseBlock(
  raw: string,
  options: SseParserOptions = {},
): SseEvent | null {
  const normalized = raw.replace(/\r\n?/g, '\n')
  if (!normalized.trim()) return null
  if (options.skipComments && normalized.startsWith(':')) return null
  const lines = normalized.split('\n')
  let event = 'message'
  const dataLines: string[] = []
  for (const line of lines) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
  }
  if (dataLines.length === 0) return null
  try {
    return { event, data: JSON.parse(dataLines.join('\n')) as Record<string, unknown> }
  } catch {
    return null
  }
}

export function createSseParser(options: SseParserOptions = {}): SseParser {
  let buffer = ''

  function parse(raw: string): SseEvent | null {
    return parseSseBlock(raw, options)
  }

  function drainComplete(events: SseEvent[]): void {
    let index = buffer.indexOf('\n\n')
    while (index >= 0) {
      const raw = buffer.slice(0, index)
      buffer = buffer.slice(index + 2)
      const parsed = parse(raw)
      if (parsed) events.push(parsed)
      index = buffer.indexOf('\n\n')
    }
  }

  return {
    feed(chunk: string): SseEvent[] {
      if (!chunk) return []
      // Normalize CRLF and standalone CR to LF while preserving a trailing CR
      // in case a `\r\n` sequence is split across two chunks.
      buffer = (buffer + chunk).replace(/\r\n/g, '\n').replace(/\r(?!$)/g, '\n')
      const events: SseEvent[] = []
      drainComplete(events)
      return events
    },
    flush(): SseEvent[] {
      if (!buffer) return []
      buffer = buffer.replace(/\r/g, '\n')
      const events: SseEvent[] = []
      drainComplete(events)
      const raw = buffer
      buffer = ''
      const parsed = parse(raw)
      if (parsed) events.push(parsed)
      return events
    },
  }
}
