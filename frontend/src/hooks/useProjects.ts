import { useCallback, useEffect, useState } from "react"
import {
  getProjects,
  getSessions,
  createProject as apiCreateProject,
  deleteProject as apiDeleteProject,
  deleteSession as apiDeleteSession,
  renameSession as apiRenameSession,
  getProjectInfo,
} from "@/lib/api"
import type { SessionInfo } from "@/lib/api"

export const PROTECTED_PROJECT = "AP OS-main"

export function useProjects() {
  const [projects, setProjects] = useState<string[]>([])
  const [activeProject, setActiveProject] = useState(PROTECTED_PROJECT)
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [loading, setLoading] = useState(false)

  const fetchProjects = useCallback(async () => {
    try {
      const res = await getProjects()
      setProjects(res.projects)
    } catch {
      setProjects([])
    }
  }, [])

  const fetchSessions = useCallback(async (project: string) => {
    setLoading(true)
    try {
      const res = await getSessions(project)
      setSessions(res.sessions)
    } catch {
      setSessions([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchProjects()
  }, [fetchProjects])

  useEffect(() => {
    fetchSessions(activeProject)
  }, [activeProject, fetchSessions])

  const selectProject = useCallback((name: string) => {
    setActiveProject(name)
  }, [])

  const createProject = useCallback(
    async (name: string) => {
      await apiCreateProject(name)
      await fetchProjects()
      setActiveProject(name)
    },
    [fetchProjects],
  )

  const deleteProject = useCallback(
    async (name: string) => {
      if (name === PROTECTED_PROJECT) return
      await apiDeleteProject(name)
      await fetchProjects()
      if (activeProject === name) {
        setActiveProject(PROTECTED_PROJECT)
      }
    },
    [activeProject, fetchProjects],
  )

  const deleteSession = useCallback(
    async (sessionId: string) => {
      await apiDeleteSession(activeProject, sessionId)
      await fetchSessions(activeProject)
    },
    [activeProject, fetchSessions],
  )

  const renameSession = useCallback(
    async (sessionId: string, newName: string) => {
      await apiRenameSession(activeProject, sessionId, newName)
      setSessions((prev) =>
        prev.map((s) => (s.id === sessionId ? { ...s, name: newName } : s)),
      )
    },
    [activeProject],
  )

  const fetchProjectInfo = useCallback(async (name: string) => {
    return getProjectInfo(name)
  }, [])

  return {
    projects,
    activeProject,
    selectProject,
    sessions,
    sessionsLoading: loading,
    refreshSessions: () => fetchSessions(activeProject),
    createProject,
    deleteProject,
    deleteSession,
    renameSession,
    fetchProjectInfo,
    refreshProjects: fetchProjects,
  }
}
