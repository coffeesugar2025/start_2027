/**
 * 极简 Markdown 渲染解析器：只处理对话里最常见的块级/行内语法。
 * 不引入第三方库，输出结构化 token，交给 Vue 模板渲染（不拼 HTML，避免 XSS）。
 */

export interface InlineToken {
  type: 'text' | 'bold' | 'code'
  text: string
}

export type MdBlock =
  | { type: 'p'; inlines: InlineToken[] }
  | { type: 'h'; level: 1 | 2 | 3 | 4; inlines: InlineToken[] }
  | { type: 'ul'; items: InlineToken[][] }
  | { type: 'ol'; items: InlineToken[][] }
  | { type: 'quote'; inlines: InlineToken[] }
  | { type: 'code'; lang: string; text: string }
  | { type: 'hr' }

const INLINE_PATTERN = /(\*\*[^*]+\*\*|`[^`]+`)/g

export function parseInline(text: string): InlineToken[] {
  const tokens: InlineToken[] = []
  let lastIndex = 0
  for (const match of text.matchAll(INLINE_PATTERN)) {
    const raw = match[0]
    const index = match.index ?? 0
    if (index > lastIndex) {
      tokens.push({ type: 'text', text: text.slice(lastIndex, index) })
    }
    if (raw.startsWith('**') && raw.endsWith('**') && raw.length > 4) {
      tokens.push({ type: 'bold', text: raw.slice(2, -2) })
    } else if (raw.startsWith('`') && raw.endsWith('`') && raw.length > 2) {
      tokens.push({ type: 'code', text: raw.slice(1, -1) })
    } else {
      tokens.push({ type: 'text', text: raw })
    }
    lastIndex = index + raw.length
  }
  if (lastIndex < text.length) {
    tokens.push({ type: 'text', text: text.slice(lastIndex) })
  }
  return tokens.length > 0 ? tokens : [{ type: 'text', text }]
}

function isOrdered(line: string): boolean {
  return /^\s*\d+[.)]\s+/.test(line)
}

function isUnordered(line: string): boolean {
  return /^\s*[-*+]\s+/.test(line)
}

function stripItem(line: string): string {
  return line.replace(/^\s*(?:[-*+]|\d+[.)])\s+/, '')
}

function pushParagraph(blocks: MdBlock[], buffer: string[]): void {
  while (buffer.length > 0 && buffer[buffer.length - 1]?.trim() === '') buffer.pop()
  while (buffer.length > 0 && buffer[0]?.trim() === '') buffer.shift()
  if (buffer.length === 0) return
  blocks.push({ type: 'p', inlines: parseInline(buffer.join('\n')) })
  buffer.length = 0
}

function parseTextSegment(segment: string, blocks: MdBlock[]): void {
  const lines = segment.split('\n')
  let paragraph: string[] = []
  let list: { ordered: boolean; items: string[] } | null = null

  const flushList = () => {
    if (!list) return
    const items = list.items.map((item) => parseInline(item))
    blocks.push(list.ordered ? { type: 'ol', items } : { type: 'ul', items })
    list = null
  }

  for (const line of lines) {
    const trimmed = line.trim()
    if (trimmed === '') {
      flushList()
      pushParagraph(blocks, paragraph)
      continue
    }

    const heading = /^(#{1,6})\s+(.*)$/.exec(trimmed)
    if (heading) {
      flushList()
      pushParagraph(blocks, paragraph)
      const level = Math.min(4, Math.max(1, heading[1]?.length ?? 1)) as 1 | 2 | 3 | 4
      blocks.push({ type: 'h', level, inlines: parseInline(heading[2] ?? '') })
      continue
    }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      flushList()
      pushParagraph(blocks, paragraph)
      blocks.push({ type: 'hr' })
      continue
    }

    if (isUnordered(trimmed) || isOrdered(trimmed)) {
      pushParagraph(blocks, paragraph)
      const ordered = isOrdered(trimmed)
      if (!list || list.ordered !== ordered) {
        flushList()
        list = { ordered, items: [] }
      }
      list.items.push(stripItem(trimmed))
      continue
    }

    if (trimmed.startsWith('>')) {
      flushList()
      pushParagraph(blocks, paragraph)
      blocks.push({ type: 'quote', inlines: parseInline(trimmed.replace(/^>\s?/, '')) })
      continue
    }

    flushList()
    paragraph.push(line)
  }

  flushList()
  pushParagraph(blocks, paragraph)
}

export function parseMarkdown(source: string): MdBlock[] {
  const normalized = source.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
  const blocks: MdBlock[] = []
  const chunks = normalized.split('```')

  chunks.forEach((chunk, index) => {
    if (index % 2 === 1) {
      const lines = chunk.split('\n')
      const lang = (lines[0] ?? '').trim()
      const body = lang.length > 0 ? lines.slice(1).join('\n') : chunk
      blocks.push({ type: 'code', lang, text: body.replace(/\n$/, '') })
      return
    }
    parseTextSegment(chunk, blocks)
  })

  return blocks
}
