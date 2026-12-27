<script setup lang="ts">
import { computed } from 'vue'
import { renderMarkdown } from '@/utils/markdown'

const props = defineProps<{
  content: string
}>()

const renderedHtml = computed(() => renderMarkdown(props.content))
</script>

<template>
  <div
    class="chat-markdown"
    data-testid="chat-markdown"
    v-html="renderedHtml"
  ></div>
</template>

<style scoped>
.chat-markdown {
  min-width: 0;
  max-width: 100%;
  overflow-wrap: anywhere;
  word-break: break-word;
  white-space: normal;
  font-size: 0.95rem;
  line-height: 1.65;
  color: inherit;
}

.chat-markdown :deep(:first-child) {
  margin-top: 0;
}

.chat-markdown :deep(:last-child) {
  margin-bottom: 0;
}

.chat-markdown :deep(p) {
  margin: 0.6em 0;
}

.chat-markdown :deep(h1),
.chat-markdown :deep(h2),
.chat-markdown :deep(h3),
.chat-markdown :deep(h4),
.chat-markdown :deep(h5),
.chat-markdown :deep(h6) {
  margin: 0.9em 0 0.45em;
  font-weight: 700;
  line-height: 1.35;
}

.chat-markdown :deep(h1) {
  font-size: 1.3em;
}

.chat-markdown :deep(h2) {
  font-size: 1.18em;
}

.chat-markdown :deep(h3) {
  font-size: 1.06em;
}

.chat-markdown :deep(h4),
.chat-markdown :deep(h5),
.chat-markdown :deep(h6) {
  font-size: 1em;
}

.chat-markdown :deep(ul),
.chat-markdown :deep(ol) {
  margin: 0.6em 0;
  padding-left: 1.5em;
}

.chat-markdown :deep(li) {
  margin: 0.22em 0;
}

.chat-markdown :deep(li > p) {
  margin: 0.25em 0;
}

.chat-markdown :deep(a) {
  color: var(--color-primary);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.chat-markdown :deep(a:hover) {
  color: var(--color-primary-hover);
}

.chat-markdown :deep(strong) {
  font-weight: 700;
}

.chat-markdown :deep(code) {
  padding: 0.12em 0.38em;
  border-radius: 5px;
  background: var(--color-primary-soft);
  color: #1e3a8a;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.88em;
}

.chat-markdown :deep(pre) {
  max-width: 100%;
  margin: 0.7em 0;
  padding: 12px 14px;
  overflow-x: auto;
  border-radius: var(--radius-sm);
  background: #0f172a;
  color: #e2e8f0;
}

.chat-markdown :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
  font-size: 0.86em;
  white-space: pre;
  word-break: normal;
  overflow-wrap: normal;
}

.chat-markdown :deep(blockquote) {
  margin: 0.7em 0;
  padding: 0.35em 0.85em;
  border-left: 3px solid var(--color-primary);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
}

.chat-markdown :deep(table) {
  display: block;
  max-width: 100%;
  overflow-x: auto;
  margin: 0.7em 0;
  border-collapse: collapse;
  font-size: 0.88rem;
}

.chat-markdown :deep(th),
.chat-markdown :deep(td) {
  padding: 6px 10px;
  border: 1px solid var(--color-border);
  text-align: left;
  vertical-align: top;
}

.chat-markdown :deep(th) {
  background: var(--color-surface-subtle);
  font-weight: 600;
}

.chat-markdown :deep(img) {
  max-width: 100%;
  height: auto;
  border-radius: var(--radius-sm);
}

.chat-markdown :deep(hr) {
  margin: 0.9em 0;
  border: 0;
  border-top: 1px solid var(--color-border);
}
</style>
