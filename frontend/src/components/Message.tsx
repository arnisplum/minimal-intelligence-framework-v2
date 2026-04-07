import { useState } from "react"
import type { ChatMessage, PipelineTrace } from "@/types/api"
import { ActivityLog } from "./ActivityLog"
import { MarkdownContent } from "./MarkdownContent"
import { Button } from "@/components/ui/button"

function sessionGrantPending(trace: PipelineTrace | undefined): boolean {
  return trace?.execution?.metadata?.session_grant_pending === true
}

function StoredReasoning({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mb-1">
      <button
        onClick={(e) => { e.stopPropagation(); setOpen(!open) }}
        className="flex items-center gap-1 text-[11px] text-muted-foreground/50 hover:text-muted-foreground/80 transition-colors cursor-pointer"
      >
        <span className="text-[9px] leading-none">{open ? "▾" : "▸"}</span>
        <span className="font-mono">Reasoning</span>
      </button>
      {open && (
        <div className="mt-0.5 pl-3 text-[11px] text-muted-foreground/50 font-mono leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
          {text}
        </div>
      )}
    </div>
  )
}

interface MessageProps {
  message: ChatMessage
  onSelectTrace?: (trace: PipelineTrace) => void
  onApproveObsidianWrite?: () => void
  obsidianGrantBusy?: boolean
}

export function Message({
  message,
  onSelectTrace,
  onApproveObsidianWrite,
  obsidianGrantBusy,
}: MessageProps) {
  const isUser = message.role === "user"
  const hasTrace = !isUser && !!message.trace
  const showObsidianGrant =
    !isUser && sessionGrantPending(message.trace) && onApproveObsidianWrite
  const hasReasoning = !isUser && !!message.reasoning_content

  return (
    <div className={`flex flex-col gap-1 ${isUser ? "items-end" : "items-start"}`}>
      <span className="text-xs text-muted-foreground px-1">
        {isUser ? "You" : "AP"}
      </span>

      <div
        onClick={hasTrace ? () => onSelectTrace?.(message.trace!) : undefined}
        className={`rounded-lg px-3 py-2 text-base leading-relaxed ${
          isUser
            ? "max-w-[85%] bg-muted text-foreground border border-border/80 whitespace-pre-wrap shadow-sm"
            : "w-full bg-muted/20 text-foreground"
        } ${hasTrace ? "cursor-pointer hover:bg-muted/35 hover:ring-1 hover:ring-primary/25 transition-colors transition-shadow" : ""}`}
      >
        {hasReasoning && <StoredReasoning text={message.reasoning_content!} />}
        {isUser ? message.content : <MarkdownContent content={message.content} />}
      </div>

      {showObsidianGrant && (
        <div className="w-full max-w-md px-1 pt-1">
          <Button
            type="button"
            size="sm"
            disabled={obsidianGrantBusy}
            onClick={() => onApproveObsidianWrite?.()}
          >
            {obsidianGrantBusy ? "Working…" : "Allow Obsidian writes this session"}
          </Button>
          <p className="text-xs text-muted-foreground mt-1.5">
            AP will re-run your last message and write to your vault. Or type{" "}
            <span className="font-medium">Approve</span> in chat.
          </p>
        </div>
      )}

      {!isUser && message.trace && (
        <div className="w-full">
          <ActivityLog trace={message.trace} />
        </div>
      )}
    </div>
  )
}
