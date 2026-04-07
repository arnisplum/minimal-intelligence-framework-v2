import { useState } from "react"
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter"
import { oneDark, oneLight } from "react-syntax-highlighter/dist/esm/styles/prism"
import { MarkdownContent } from "./MarkdownContent"
import { Button } from "@/components/ui/button"
import { Check, Copy, ChevronDown, ChevronUp, FileText, Code2 } from "lucide-react"

const MD_LANGUAGES = new Set(["markdown", "md", "mdx"])

interface CodePreviewProps {
  code: string
  language?: string
  filename?: string
}

const COLLAPSE_THRESHOLD = 15
const PREVIEW_LINES = 8

export function CodePreview({ code, language, filename }: CodePreviewProps) {
  const [copied, setCopied] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [rawView, setRawView] = useState(false)

  const isMarkdown = MD_LANGUAGES.has(language ?? "")

  const lines = code.split("\n")
  const isLong = lines.length > COLLAPSE_THRESHOLD
  const showCode = isLong && !expanded
    ? lines.slice(0, PREVIEW_LINES).join("\n")
    : code

  const isDark = document.documentElement.classList.contains("dark")
  const remaining = lines.length - PREVIEW_LINES

  async function copyToClipboard() {
    await navigator.clipboard.writeText(code)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const showRenderedMarkdown = isMarkdown && !rawView

  return (
    <div className="rounded-md overflow-hidden my-2 bg-muted/50">
      <div className="flex items-center justify-between px-3 py-1.5 text-xs text-muted-foreground">
        <span className="font-mono truncate">
          {filename ?? language ?? "code"}
        </span>
        <div className="flex items-center gap-0.5">
          {isMarkdown && (
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setRawView(!rawView)}
              className="h-6 w-6 shrink-0"
              title={rawView ? "Rendered view" : "Raw source"}
            >
              {rawView
                ? <FileText className="h-3 w-3" />
                : <Code2 className="h-3 w-3" />
              }
            </Button>
          )}
          <Button
            variant="ghost"
            size="icon"
            onClick={copyToClipboard}
            className="h-6 w-6 shrink-0"
          >
            {copied
              ? <Check className="h-3 w-3 text-green-500" />
              : <Copy className="h-3 w-3" />
            }
          </Button>
        </div>
      </div>

      {showRenderedMarkdown ? (
        <div className="px-3 pb-2 text-sm leading-relaxed">
          <MarkdownContent content={isLong && !expanded ? showCode + "\n\n…" : code} />
        </div>
      ) : (
        <SyntaxHighlighter
          language={language ?? "text"}
          style={isDark ? oneDark : oneLight}
          customStyle={{
            margin: 0,
            padding: "0.75rem 1rem",
            fontSize: "0.8125rem",
            lineHeight: "1.5",
            background: "transparent",
          }}
          wrapLongLines
        >
          {showCode}
        </SyntaxHighlighter>
      )}

      {isLong && (
        <button
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1 px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors w-full"
        >
          {expanded ? (
            <>
              <ChevronUp className="h-3 w-3" />
              Show less
            </>
          ) : (
            <>
              <ChevronDown className="h-3 w-3" />
              {remaining} more lines
            </>
          )}
        </button>
      )}
    </div>
  )
}
