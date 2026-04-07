import { useEffect, useRef, useState } from "react"
import { Message } from "./Message"
import { ChatInput } from "./ChatInput"
import { ActivityLog } from "./ActivityLog"
import { MarkdownContent } from "./MarkdownContent"
import type { AgentStepEvent, ChatMessage, PipelineTrace, StreamStageEvent } from "@/types/api"

function ReasoningBlock({ text, isStreaming }: { text: string; isStreaming?: boolean }) {
  const [open, setOpen] = useState(true)
  if (!text) return null
  return (
    <div className="w-full mb-1">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 text-[11px] text-muted-foreground/70 hover:text-muted-foreground transition-colors cursor-pointer"
      >
        <span className="text-[9px] leading-none">{open ? "▾" : "▸"}</span>
        <span className="font-mono">
          {isStreaming ? "Thinking…" : "Reasoning"}
        </span>
        {isStreaming && (
          <span className="inline-block w-1 h-1 rounded-full bg-muted-foreground/40 animate-pulse" />
        )}
      </button>
      {open && (
        <div className="mt-0.5 pl-3 text-[11px] text-muted-foreground/60 font-mono leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
          {text}
        </div>
      )}
    </div>
  )
}

interface ChatProps {
  messages: ChatMessage[]
  loading: boolean
  grantRetryBusy?: boolean
  onSend: (message: string, files: File[]) => void
  onCancel: () => void
  onApproveObsidianWrite?: () => void
  stages: StreamStageEvent[]
  agentSteps: AgentStepEvent[]
  streamingText: string
  reasoningText?: string
  onSelectTrace?: (trace: PipelineTrace) => void
}

export function Chat({
  messages,
  loading,
  grantRetryBusy = false,
  onSend,
  onCancel,
  onApproveObsidianWrite,
  stages,
  agentSteps,
  streamingText,
  reasoningText = "",
  onSelectTrace,
}: ChatProps) {
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = scrollRef.current
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  }, [messages.length, loading, stages.length, streamingText, reasoningText])

  return (
    <div className="flex flex-col h-full overflow-hidden">
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-4"
      >
        <div className="max-w-3xl mx-auto py-4 space-y-4">
          {messages.length === 0 && !loading && (
            <div className="text-center text-muted-foreground text-sm pt-20">
              Send a message to start a conversation with AP.
            </div>
          )}

          {messages.map((msg) => (
            <Message
              key={msg.id}
              message={msg}
              onSelectTrace={onSelectTrace}
              onApproveObsidianWrite={onApproveObsidianWrite}
              obsidianGrantBusy={grantRetryBusy || loading}
            />
          ))}

          {loading && (
            <div className="flex flex-col gap-1 items-start">
              <span className="text-xs text-muted-foreground px-1">AP</span>

              {reasoningText && (
                <div className="w-full rounded-lg px-3 py-1.5">
                  <ReasoningBlock text={reasoningText} isStreaming={!streamingText} />
                </div>
              )}

              {streamingText ? (
                <div className="w-full rounded-lg px-3 py-2 text-base leading-relaxed bg-muted/60 text-foreground">
                  <MarkdownContent content={streamingText} />
                  <span className="inline-block w-[2px] h-[1.1em] bg-foreground/70 align-text-bottom animate-pulse ml-0.5" />
                </div>
              ) : stages.length === 0 && !reasoningText ? (
                <div className="bg-muted/60 rounded-lg px-3 py-2 text-sm text-muted-foreground">
                  <span className="inline-flex gap-1">
                    <span className="animate-pulse">·</span>
                    <span className="animate-pulse [animation-delay:150ms]">·</span>
                    <span className="animate-pulse [animation-delay:300ms]">·</span>
                  </span>
                </div>
              ) : null}

              <div className="w-full">
                <ActivityLog stages={stages} agentSteps={agentSteps} isStreaming />
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="border-t shrink-0 max-w-3xl mx-auto w-full">
        <ChatInput
          onSend={onSend}
          onCancel={onCancel}
          loading={loading || grantRetryBusy}
        />
      </div>
    </div>
  )
}
