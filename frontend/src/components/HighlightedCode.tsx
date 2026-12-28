import { toJsxRuntime } from 'hast-util-to-jsx-runtime'
import bash from 'highlight.js/lib/languages/bash'
import csharp from 'highlight.js/lib/languages/csharp'
import css from 'highlight.js/lib/languages/css'
import diff from 'highlight.js/lib/languages/diff'
import dockerfile from 'highlight.js/lib/languages/dockerfile'
import go from 'highlight.js/lib/languages/go'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import markdown from 'highlight.js/lib/languages/markdown'
import powershell from 'highlight.js/lib/languages/powershell'
import python from 'highlight.js/lib/languages/python'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import yaml from 'highlight.js/lib/languages/yaml'
import { createLowlight } from 'lowlight'
import { useMemo } from 'react'
import { Fragment, jsx, jsxs } from 'react/jsx-runtime'

// Each language adds to the bundle, so only common ones are registered. Their aliases
// (js, ts, py, sh, html…) come with them. Any other language is shown without colours.
const lowlight = createLowlight({
  bash, csharp, css, diff, dockerfile, go, java, javascript, json, markdown, powershell, python, sql, typescript, xml, yaml,
})

/** Loaded on demand by CodeBlock. Colours are the .hljs-* rules in index.css. */
export default function HighlightedCode({ code, language }: { code: string; language: string }) {
  return useMemo(
    () =>
      lowlight.registered(language)
        ? toJsxRuntime(lowlight.highlight(language, code), { Fragment, jsx, jsxs })
        : code,
    [code, language],
  )
}
