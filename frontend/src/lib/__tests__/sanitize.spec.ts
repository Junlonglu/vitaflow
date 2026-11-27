import { describe, expect, it } from "vitest"
import { sanitizeRichHtml } from "../sanitize"

describe("sanitizeRichHtml", () => {
  it("strips script tags, event handlers, and javascript URLs", () => {
    const html = sanitizeRichHtml(
      '<p>hello</p><script>alert(1)</script><img src="x" onerror="alert(2)"><a href="javascript:alert(3)">click</a>',
    )
    expect(html).toContain("<p>hello</p>")
    expect(html).not.toContain("<script")
    expect(html).not.toContain("onerror")
    expect(html).not.toContain("javascript:")
    expect(html).toContain('rel="noopener noreferrer"')
  })

  it("strips CSS url() and expression() in inline styles", () => {
    const html = sanitizeRichHtml(
      '<p style="background: url(http://169.254.169.254/latest/meta-data/); color: red;">hi</p>',
    )
    expect(html).toContain("hi")
    expect(html).not.toContain("url(")
    expect(html).not.toContain("169.254.169.254")
  })

  it("strips svg and img tags when allowImages is false", () => {
    const html = sanitizeRichHtml(
      '<svg><a xlink:href="javascript:alert(1)">x</a></svg><img src="https://example.com/a.png" /><p>ok</p>',
      { allowImages: false },
    )
    expect(html).toContain("<p>ok</p>")
    expect(html).not.toContain("<svg")
    expect(html).not.toContain("<img")
  })
})
