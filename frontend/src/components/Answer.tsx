import { lazy, memo, Suspense, useId } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import CopyButton from './CopyButton'

const PlainCode = ({ code }: { code: string; language: string }) => code

// If the chunk cannot be loaded (offline, or replaced by a new deployment), show the code without colours.
const HighlightedCode = lazy(() => import('./HighlightedCode').catch(() => ({ default: PlainCode })))

/** Memoised: while an answer streams in, only the block that is still growing is highlighted again. */
const CodeBlock = memo(function CodeBlock({ code, language }: { code: string; language: string }) {
  return (
    <div className="overflow-hidden rounded-md bg-black/45">
      <div className="flex items-center justify-between gap-2 border-b border-white/10 py-0.5 pr-1 pl-3 text-xs text-muted">
        <span className="min-w-0 truncate">{language || 'text'}</span>
        <CopyButton text={code} label="Copy code" />
      </div>
      <pre>
        <code>
          <Suspense fallback={code}>
            <HighlightedCode code={code} language={language} />
          </Suspense>
        </code>
      </pre>
    </div>
  )
})

// Module level: new component types on every render would remount the blocks and reset the copy buttons.
const components: Components = {
  pre({ node, children }) {
    // Markdown code blocks are always <pre><code class="language-x">text</code></pre>.
    const code = node?.children[0]
    if (code?.type !== 'element') return <pre>{children}</pre>
    const text = code.children[0]
    const className = code.properties.className
    const language = Array.isArray(className) ? String(className[0]).replace(/^language-/, '') : ''
    return <CodeBlock code={text?.type === 'text' ? text.value.replace(/\n$/, '') : ''} language={language} />
  },
  table({ children }) {
    return (
      <div className="overflow-x-auto">
        <table>{children}</table>
      </div>
    )
  },
  a({ node: _node, ...props }) {
    // Footnotes link inside the answer; everything else leaves the app.
    return props.href?.startsWith('#') ? <a {...props} /> : <a {...props} target="_blank" rel="noopener noreferrer" />
  },
}
const remarkPlugins = [remarkGfm]

/**
 * One answer as Markdown, for use in a `.markdown` container. Raw HTML stays disabled (no rehype-raw):
 * an answer can quote documents and web pages, so it is untrusted.
 */
export default memo(function Answer({ content, streaming = false }: { content: string; streaming?: boolean }) {
  const id = useId()
  return (
    <>
      {/* The prefix keeps footnote ids unique when several answers have footnotes. */}
      <Markdown remarkPlugins={remarkPlugins} remarkRehypeOptions={{ clobberPrefix: `${id}-` }} components={components}>
        {content}
      </Markdown>
      {!streaming && (
        <div className="-mx-1.5 -mb-1">
          <CopyButton text={content} label="Copy answer" />
        </div>
      )}
    </>
  )
})
