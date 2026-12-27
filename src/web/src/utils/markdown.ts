import DOMPurify from 'dompurify'
import { marked } from 'marked'

let linkHookInstalled = false

function installLinkHook(): void {
  if (linkHookInstalled) {
    return
  }

  DOMPurify.addHook('afterSanitizeAttributes', (node) => {
    if (node.tagName !== 'A' || !node.hasAttribute('href')) {
      return
    }
    node.setAttribute('target', '_blank')
    node.setAttribute('rel', 'noopener noreferrer')
  })
  linkHookInstalled = true
}

export function renderMarkdown(markdown: string): string {
  installLinkHook()
  const renderedHtml = marked.parse(markdown, {
    async: false,
    gfm: true,
    breaks: true,
  })

  return DOMPurify.sanitize(renderedHtml, {
    USE_PROFILES: { html: true },
    FORBID_TAGS: [
      'style',
      'script',
      'iframe',
      'object',
      'embed',
      'form',
      'input',
      'button',
      'textarea',
      'select',
      'link',
      'meta',
      'base',
    ],
    FORBID_ATTR: ['style'],
  })
}
