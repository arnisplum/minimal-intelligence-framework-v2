import { useCallback, useEffect, useRef, useState } from "react"
import {
  getRequestStatus,
  getSessionHistory,
  postObsidianGrantSession,
  streamProcess,
  uploadSessionAttachments,
} from "@/lib/api"
import type { AgentStepEvent, ChatMessage, PipelineTrace, StreamStageEvent } from "@/types/api"

const LLM_STORAGE_KEY = "ap_llm_provider"

function uid(): string {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 7)
}

function isSessionGrantPending(trace: PipelineTrace | undefined): boolean {
  if (!trace?.execution?.metadata) return false
  return trace.execution.metadata.session_grant_pending === true
}

interface UseChatOptions {
  sessionId: string
  project?: string
  agentMode?: boolean
}

async function pollForTrace(
  traceId: string,
  maxAttempts = 6,
): Promise<PipelineTrace | undefined> {
  let delay = 500
  for (let i = 0; i < maxAttempts; i++) {
    await new Promise((r) => setTimeout(r, delay))
    try {
      const res = await getRequestStatus(traceId)
      if (res.status === "completed" && res.trace) {
        return res.trace as PipelineTrace
      }
    } catch {
      /* keep trying */
    }
    delay = Math.min(delay * 2, 4000)
  }
  return undefined
}

type LlmProviderId = "" | "qwen" | "qwen36"

export function useChat({ sessionId, project = "AP OS-main", agentMode = false }: UseChatOptions) {
  const [llmProvider, setLlmProviderState] = useState<LlmProviderId>(() => {
    try {
      const raw = sessionStorage.getItem(LLM_STORAGE_KEY)
      if (raw === "qwen" || raw === "qwen36") return raw
      return ""
    } catch {
      return ""
    }
  })

  const setLlmProvider = useCallback((v: LlmProviderId) => {
    setLlmProviderState(v)
    try {
      if (v === "qwen" || v === "qwen36") sessionStorage.setItem(LLM_STORAGE_KEY, v)
      else sessionStorage.removeItem(LLM_STORAGE_KEY)
    } catch {
      /* ignore */
    }
  }, [])

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loading, setLoading] = useState(false)
  const [stages, setStages] = useState<StreamStageEvent[]>([])
  const [agentSteps, setAgentSteps] = useState<AgentStepEvent[]>([])
  const [streamingText, setStreamingText] = useState("")
  const [reasoningText, setReasoningText] = useState("")
  const [grantRetryBusy, setGrantRetryBusy] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  /** User text to re-run after Obsidian session grant (no duplicate user bubble). */
  const pendingObsidianResendRef = useRef<string | null>(null)
  const messagesRef = useRef<ChatMessage[]>([])

  useEffect(() => {
    messagesRef.current = messages
  }, [messages])

  const loadHistory = useCallback(
    async (sid: string) => {
      try {
        const res = await getSessionHistory(project, sid)
        const loaded: ChatMessage[] = []
        for (const e of res.entries) {
          if (e.user_input) {
            loaded.push({
              id: uid(),
              role: "user",
              content: e.user_input,
              timestamp: e.timestamp || "",
            })
          }
          if (e.ai_output) {
            loaded.push({
              id: uid(),
              role: "assistant",
              content: e.ai_output,
              timestamp: e.timestamp || "",
            })
          }
        }
        setMessages(loaded)
      } catch {
        setMessages([])
      }
    },
    [project],
  )

  // Poll history when viewing the configured Discord mirror session (testing / watch-only).
  useEffect(() => {
    const mirrorSid = import.meta.env.VITE_MIRROR_SESSION_ID?.trim()
    if (!mirrorSid) return

    const mirrorProject =
      import.meta.env.VITE_MIRROR_PROJECT?.trim() || "Arnis Personal"
    const rawPoll = import.meta.env.VITE_MIRROR_POLL_MS
    const pollMs = rawPoll ? Math.max(500, Number(rawPoll)) : 3000
    if (Number.isNaN(pollMs)) return

    if (project !== mirrorProject || sessionId !== mirrorSid) return
    if (loading || grantRetryBusy) return

    const tick = () => {
      if (document.visibilityState === "hidden") return
      void loadHistory(sessionId)
    }

    void loadHistory(sessionId)
    const id = window.setInterval(tick, pollMs)
    return () => window.clearInterval(id)
  }, [sessionId, project, loading, grantRetryBusy, loadHistory])

  const runPipeline = useCallback(
    async (userInput: string, appendUserMessage: boolean, files: File[] = []) => {
      const trimmed = userInput.trim()
      const hasFiles = files.length > 0
      if (!trimmed && !hasFiles) return

      let metadata: Record<string, unknown> | undefined
      if (hasFiles) {
        try {
          const up = await uploadSessionAttachments(project, sessionId, files)
          metadata = {
            attachment_ids: up.attachment_ids,
            attachments: up.attachments,
          }
          if (typeof window !== "undefined") {
            window.dispatchEvent(new CustomEvent("ap-attachments-changed"))
          }
        } catch (e) {
          const err = e instanceof Error ? e.message : "Upload failed"
          setMessages((prev) => [
            ...prev,
            {
              id: uid(),
              role: "assistant",
              content: `Could not upload attachments: ${err}`,
              timestamp: new Date().toISOString(),
            },
          ])
          return
        }
      }

      const pipelineText = trimmed || (hasFiles ? "See attached files." : "")
      const userContent = [
        trimmed,
        hasFiles
          ? `${files.length} attachment(s): ${files.map((f) => f.name).join(", ")}`
          : "",
      ]
        .filter((s) => s.trim().length > 0)
        .join("\n\n")

      if (appendUserMessage) {
        const userMsg: ChatMessage = {
          id: uid(),
          role: "user",
          content: userContent,
          timestamp: new Date().toISOString(),
        }
        pendingObsidianResendRef.current = null
        setMessages((prev) => {
          const next = [...prev]
          while (
            next.length > 0 &&
            next[next.length - 1].role === "assistant" &&
            isSessionGrantPending(next[next.length - 1].trace)
          ) {
            next.pop()
          }
          return [...next, userMsg]
        })
      }

      setLoading(true)
      setStages([])
      setAgentSteps([])
      setStreamingText("")
      setReasoningText("")

      const controller = new AbortController()
      abortRef.current = controller

      let finalTrace: PipelineTrace | undefined
      let outputText = ""
      let reasoningOutput = ""
      let traceId = ""

      try {
        await streamProcess(
          pipelineText,
          sessionId,
          project,
          agentMode,
          controller.signal,
          (event) => {
            if (event.event === "init") {
              traceId = (event.data as { trace_id: string }).trace_id
            } else if (event.event === "stage") {
              const stageData = event.data as StreamStageEvent
              setStages((prev) => [...prev, stageData])
            } else if (event.event === "token") {
              const { text } = event.data as { text: string }
              outputText += text
              setStreamingText((prev) => prev + text)
            } else if (event.event === "reasoning") {
              const { text } = event.data as { text: string }
              reasoningOutput += text
              setReasoningText((prev) => prev + text)
            } else if (event.event === "output") {
              const { text } = event.data as { text: string }
              outputText = text
              setStreamingText(text)
            } else if (event.event === "done") {
              finalTrace = event.data as PipelineTrace
            } else if (event.event === "agent_step") {
              setAgentSteps((prev) => [...prev, event.data as AgentStepEvent])
            } else if (event.event === "heartbeat") {
              // keepalive
            } else if (event.event === "error") {
              const { message } = event.data as { message: string }
              outputText = `Error: ${message}`
              setStreamingText(outputText)
            }
          },
          llmProvider || undefined,
          metadata,
        )
      } catch (err) {
        if (controller.signal.aborted) {
          outputText = outputText || "(Cancelled)"
        } else if (traceId) {
          finalTrace = await pollForTrace(traceId)
          if (finalTrace) {
            outputText = finalTrace.execution.output
            setStreamingText(outputText)
          } else {
            outputText = outputText || "Connection lost. Could not recover result."
          }
        } else {
          outputText = err instanceof Error ? `Error: ${err.message}` : "Something went wrong."
        }
      }

      const grantPending = isSessionGrantPending(finalTrace)
      if (grantPending) {
        pendingObsidianResendRef.current = pipelineText
      } else {
        pendingObsidianResendRef.current = null
      }

      const assistantMsg: ChatMessage = {
        id: uid(),
        role: "assistant",
        content: finalTrace?.execution.output ?? outputText,
        timestamp: new Date().toISOString(),
        trace: finalTrace,
        reasoning_content: reasoningOutput || undefined,
      }
      setMessages((prev) => [...prev, assistantMsg])
      setLoading(false)
      setStages([])
      setAgentSteps([])
      setStreamingText("")
      setReasoningText("")
      abortRef.current = null
    },
    [sessionId, project, agentMode, llmProvider],
  )

  const approveObsidianSessionAndRetry = useCallback(async () => {
    const text = pendingObsidianResendRef.current
    if (!text || loading || grantRetryBusy) return

    setGrantRetryBusy(true)
    try {
      await postObsidianGrantSession(sessionId)
      pendingObsidianResendRef.current = null
      setMessages((prev) => {
        if (prev.length === 0) return prev
        const last = prev[prev.length - 1]
        if (last.role !== "assistant" || !isSessionGrantPending(last.trace)) return prev
        return prev.slice(0, -1)
      })
      await runPipeline(text, false)
    } catch (e) {
      const err = e instanceof Error ? e.message : "Grant failed"
      setMessages((prev) => [
        ...prev,
        {
          id: uid(),
          role: "assistant",
          content: `Could not enable Obsidian writes: ${err}`,
          timestamp: new Date().toISOString(),
        },
      ])
    } finally {
      setGrantRetryBusy(false)
    }
  }, [sessionId, loading, grantRetryBusy, runPipeline])

  const send = useCallback(
    async (input: string, files: File[] = []) => {
      const trimmed = input.trim()
      const hasFiles = files.length > 0
      if ((!trimmed && !hasFiles) || loading || grantRetryBusy) return

      const approveRe =
        /^(yes|yep|approve|approved|ok|okay|i approve|confirm)\.?$/i
      if (approveRe.test(trimmed)) {
        const pending = pendingObsidianResendRef.current
        const last = messagesRef.current.at(-1)
        if (
          pending &&
          last?.role === "assistant" &&
          isSessionGrantPending(last.trace)
        ) {
          await approveObsidianSessionAndRetry()
          return
        }
      }

      await runPipeline(trimmed, true, files)
    },
    [loading, grantRetryBusy, runPipeline, approveObsidianSessionAndRetry],
  )

  const cancel = useCallback(() => {
    abortRef.current?.abort()
  }, [])

  const clear = useCallback(() => {
    setMessages([])
    setStages([])
    setAgentSteps([])
    setStreamingText("")
    setReasoningText("")
    pendingObsidianResendRef.current = null
  }, [])

  return {
    messages,
    loading,
    grantRetryBusy,
    send,
    approveObsidianSessionAndRetry,
    cancel,
    clear,
    loadHistory,
    stages,
    agentSteps,
    streamingText,
    reasoningText,
    llmProvider,
    setLlmProvider,
  }
}
