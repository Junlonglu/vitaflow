import MarkdownIt from "markdown-it"
import DOMPurify from "dompurify"

const md = new MarkdownIt({ breaks: true, linkify: true })

const RENDER_CACHE_MAX = 200
const renderCache = new Map<string, string>()

export function renderMarkdown(text = "") {
  if (!text) return ""
  const cached = renderCache.get(text)
  if (cached !== undefined) {
    // LRU: move to tail
    renderCache.delete(text)
    renderCache.set(text, cached)
    return cached
  }
  const rendered = DOMPurify.sanitize(md.render(localizeAiText(text)))
  renderCache.set(text, rendered)
  if (renderCache.size > RENDER_CACHE_MAX) {
    const oldest = renderCache.keys().next().value
    if (oldest !== undefined) renderCache.delete(oldest)
  }
  return rendered
}

const INTERNAL_FIELD_LABELS: Record<string, string> = {
  optimized_resume_data: "优化后的简历内容",
  resume_data: "简历内容",
  field_config: "基本信息展示配置",
  highest_degree: "最高学历",
  start_date: "开始时间",
  end_date: "结束时间",
  tech_stack: "技术栈",
  research_area: "研究领域",
  description: "描述",
  highlights: "亮点",
  highlight: "亮点",
  keywords: "关键词",
  basics: "基本信息",
  summary: "个人简介",
  skills: "专业技能",
  projects: "项目经历",
}

const SORTED_FIELD_ENTRIES = Object.entries(INTERNAL_FIELD_LABELS)
  .sort((a, b) => b[0].length - a[0].length)
  .map(([field, label]) => [
    new RegExp(`(^|[^A-Za-z0-9_])${field}(?=$|[^A-Za-z0-9_])`, "gi"),
    `$1${label}`,
  ] as const)

// 围栏代码块与 URL 里的路径/标识符不得被替换成中文（如 https://github.com/a/projects）。
const PROTECTED_SEGMENT_RE = /```[\s\S]*?```|~~~[\s\S]*?~~~|https?:\/\/[^\s<>()]+/gi

export function localizeAiText(text = "") {
  if (!text) return ""
  const placeholders: string[] = []
  let result = text.replace(PROTECTED_SEGMENT_RE, (match) => {
    const idx = placeholders.push(match) - 1
    return `\uE000VF_KEEP_${idx}\uE001`
  })
  for (const [pattern, replacement] of SORTED_FIELD_ENTRIES) {
    result = result.replace(pattern, replacement)
  }
  if (placeholders.length) {
    result = result.replace(/\uE000VF_KEEP_(\d+)\uE001/g, (_, idx) => placeholders[Number(idx)] ?? "")
  }
  return result
}
