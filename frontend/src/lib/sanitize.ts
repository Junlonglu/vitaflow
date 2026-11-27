import DOMPurify from "dompurify"

const UNSAFE_CSS_RE = /url\s*\(|expression\s*\(|@import/i

const RICH_HTML_TAGS = [
  "p", "br", "div", "span", "font", "strong", "b", "em", "i", "u", "s", "strike", "del",
  "h1", "h2", "h3", "h4", "blockquote", "ul", "ol", "li", "a", "hr",
]

let hookInstalled = false
function ensureHooks() {
  if (hookInstalled || typeof window === "undefined") return
  hookInstalled = true
  DOMPurify.addHook("uponSanitizeAttribute", (_node, data) => {
    if (data.attrName === "style" && UNSAFE_CSS_RE.test(data.attrValue || "")) {
      data.keepAttr = false
    }
  })
  DOMPurify.addHook("afterSanitizeAttributes", (node) => {
    if (node.tagName === "A") {
      node.setAttribute("rel", "noopener noreferrer")
    }
  })
}

export interface SanitizeHtmlOptions {
  allowImages?: boolean
}

/**
 * 所有经 `v-html` 或富文本编辑器渲染的 HTML 的统一清洗出口。
 *
 * 后端已经用 bleach 清过一遍，但前端必须独立兜底：历史数据、接口变更、
 * 管理员富文本或非本服务写入的数据都不能绕过 DOMPurify。
 */
export function sanitizeRichHtml(content?: string | null, options: SanitizeHtmlOptions = {}): string {
  ensureHooks()
  const allowImages = options.allowImages !== false
  const allowedTags = allowImages ? [...RICH_HTML_TAGS, "img"] : RICH_HTML_TAGS
  const cleanInput = (content || "")
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/&lt;!--[\s\S]*?--&gt;/g, "")
    .replace(/&amp;nbsp;/g, "&nbsp;")
  return DOMPurify.sanitize(cleanInput, {
    ALLOWED_TAGS: allowedTags,
    ALLOWED_ATTR: [
      "href", "title", "target", "rel", "style", "align",
      "color", "size",
      ...(allowImages ? ["src", "alt", "width", "height", "data-size"] : []),
    ],
    ALLOWED_URI_REGEXP: /^(?:(?:https?|mailto):|\/(?!\/))/i,
  })
}

export function sanitizeFeedbackHtml(content?: string | null): string {
  return sanitizeRichHtml(content, { allowImages: true })
}
