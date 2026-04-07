import { useCallback, useState } from "react"
import { TooltipProvider } from "@/components/ui/tooltip"
import { Layout } from "@/components/Layout"
import { Chat } from "@/components/Chat"
import { Sidebar } from "@/components/Sidebar"
import { RightPanel } from "@/components/RightPanel"
import { DeleteProjectDialog } from "@/components/DeleteProjectDialog"
import { DeleteSessionDialog } from "@/components/DeleteSessionDialog"
import { useChat } from "@/hooks/useChat"
import { useProjects } from "@/hooks/useProjects"
import type { PipelineTrace } from "@/types/api"

function uid(): string {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 7)
}

export default function App() {
  const [sessionId, setSessionId] = useState(() => uid())
  const [agentMode, setAgentMode] = useState(false)
  const [darkMode, setDarkMode] = useState(() =>
    window.matchMedia("(prefers-color-scheme: dark)").matches,
  )
  const [pipelineOpen, setPipelineOpen] = useState(false)
  const [selectedTrace, setSelectedTrace] = useState<PipelineTrace | null>(null)

  const [pendingDelete, setPendingDelete] = useState<{
    name: string
    sessionCount: number
  } | null>(null)

  const [pendingSessionDelete, setPendingSessionDelete] = useState<{
    id: string
    name: string
  } | null>(null)

  const {
    projects,
    activeProject,
    selectProject,
    sessions,
    refreshSessions,
    createProject,
    deleteProject,
    deleteSession,
    renameSession,
    fetchProjectInfo,
  } = useProjects()

  const {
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
  } = useChat({
    sessionId,
    project: activeProject,
    agentMode,
  })

  const handleNewSession = useCallback(() => {
    const newId = uid()
    setSessionId(newId)
    clear()
    setSelectedTrace(null)
    refreshSessions()
  }, [clear, refreshSessions])

  const handleSelectSession = useCallback(
    (sid: string) => {
      if (sid === sessionId) return
      setSessionId(sid)
      setSelectedTrace(null)
      loadHistory(sid)
    },
    [sessionId, loadHistory],
  )

  const handleRequestDeleteSession = useCallback(
    (sid: string) => {
      const session = sessions.find((s) => s.id === sid)
      const displayName = session?.name || sid.slice(0, 20)
      setPendingSessionDelete({ id: sid, name: displayName })
    },
    [sessions],
  )

  const handleConfirmDeleteSession = useCallback(async () => {
    if (!pendingSessionDelete) return
    const sid = pendingSessionDelete.id
    await deleteSession(sid)
    setPendingSessionDelete(null)
    if (sid === sessionId) {
      const newId = uid()
      setSessionId(newId)
      clear()
      setSelectedTrace(null)
    }
  }, [pendingSessionDelete, deleteSession, sessionId, clear])

  const handleRenameSession = useCallback(
    async (sid: string, newName: string) => {
      await renameSession(sid, newName)
    },
    [renameSession],
  )

  const handleRequestDeleteProject = useCallback(
    async (name: string) => {
      try {
        const info = await fetchProjectInfo(name)
        setPendingDelete({ name, sessionCount: info.session_count })
      } catch {
        setPendingDelete({ name, sessionCount: 0 })
      }
    },
    [fetchProjectInfo],
  )

  const handleConfirmDeleteProject = useCallback(async () => {
    if (!pendingDelete) return
    await deleteProject(pendingDelete.name)
    setPendingDelete(null)
    const newId = uid()
    setSessionId(newId)
    clear()
    setSelectedTrace(null)
  }, [pendingDelete, deleteProject, clear])

  const handleSelectTrace = useCallback(
    (trace: PipelineTrace) => {
      setSelectedTrace(trace)
      if (!pipelineOpen) setPipelineOpen(true)
    },
    [pipelineOpen],
  )

  return (
    <TooltipProvider>
      <Layout
        agentMode={agentMode}
        onAgentModeChange={setAgentMode}
        llmProvider={llmProvider}
        onLlmProviderChange={setLlmProvider}
        darkMode={darkMode}
        onDarkModeChange={setDarkMode}
        rightPanelOpen={pipelineOpen}
        onToggleRightPanel={() => setPipelineOpen((v) => !v)}
        sidebar={
          <Sidebar
            projects={projects}
            activeProject={activeProject}
            onSelectProject={selectProject}
            sessions={sessions}
            activeSession={sessionId}
            onSelectSession={handleSelectSession}
            onNewSession={handleNewSession}
            onDeleteSession={handleRequestDeleteSession}
            onRenameSession={handleRenameSession}
            onCreateProject={createProject}
            onDeleteProject={handleRequestDeleteProject}
          />
        }
        rightPanel={
          <RightPanel
            selectedTrace={selectedTrace}
            onClose={() => setPipelineOpen(false)}
            projectName={activeProject}
          />
        }
      >
        <Chat
          messages={messages}
          loading={loading}
          grantRetryBusy={grantRetryBusy}
          onSend={send}
          onCancel={cancel}
          onApproveObsidianWrite={approveObsidianSessionAndRetry}
          stages={stages}
          agentSteps={agentSteps}
          streamingText={streamingText}
          reasoningText={reasoningText}
          onSelectTrace={handleSelectTrace}
        />
      </Layout>

      <DeleteProjectDialog
        projectName={pendingDelete?.name ?? null}
        sessionCount={pendingDelete?.sessionCount ?? 0}
        onConfirm={handleConfirmDeleteProject}
        onCancel={() => setPendingDelete(null)}
      />

      <DeleteSessionDialog
        sessionName={pendingSessionDelete?.name ?? null}
        onConfirm={handleConfirmDeleteSession}
        onCancel={() => setPendingSessionDelete(null)}
      />
    </TooltipProvider>
  )
}
