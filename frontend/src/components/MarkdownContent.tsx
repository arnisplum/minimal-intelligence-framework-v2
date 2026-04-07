import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { CodePreview } from "./CodePreview"
import type { Components } from "react-markdown"

interface MarkdownContentProps {
  content: string
}

const components: Components = {
  code({ className, children, ...props }) {
    const match = /language-(\w+)/.exec(className ?? "")
    const codeString = String(children).replace(/\n$/, "")

    if (match) {
      return <CodePreview code={codeString} language={match[1]} />
    }

    return (
      <code
        className="bg-muted/70 rounded px-1 py-0.5 text-[0.8125rem] font-mono"
        {...props}
      >
        {children}
      </code>
    )
  },
  p({ children }) {
    return <p className="mb-2 last:mb-0">{children}</p>
  },
  ul({ children }) {
    return <ul className="mb-2 ml-4 list-disc space-y-0.5">{children}</ul>
  },
  ol({ children }) {
    return <ol className="mb-2 ml-4 list-decimal space-y-0.5">{children}</ol>
  },
  li({ children }) {
    return <li className="text-sm">{children}</li>
  },
  h1({ children }) {
    return <h1 className="text-base font-semibold mb-1.5 mt-3">{children}</h1>
  },
  h2({ children }) {
    return <h2 className="text-sm font-semibold mb-1 mt-2.5">{children}</h2>
  },
  h3({ children }) {
    return <h3 className="text-sm font-medium mb-1 mt-2">{children}</h3>
  },
  blockquote({ children }) {
    return (
      <blockquote className="border-l-2 border-muted-foreground/30 pl-3 my-2 text-muted-foreground">
        {children}
      </blockquote>
    )
  },
  a({ children, href }) {
    return (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="text-primary underline underline-offset-2"
      >
        {children}
      </a>
    )
  },
  hr() {
    return <hr className="my-3 border-border" />
  },
  table({ children }) {
    return (
      <div className="overflow-x-auto my-2">
        <table className="text-xs w-full">{children}</table>
      </div>
    )
  },
  th({ children }) {
    return <th className="text-left font-medium px-2 py-1 border-b">{children}</th>
  },
  td({ children }) {
    return <td className="px-2 py-1 border-b border-border/50">{children}</td>
  },
}

export function MarkdownContent({ content }: MarkdownContentProps) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {content}
    </ReactMarkdown>
  )
}
