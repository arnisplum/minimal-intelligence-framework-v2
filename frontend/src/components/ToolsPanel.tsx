import { useCallback, useEffect, useMemo, useState } from "react"
import { ChevronDown, Loader2, RefreshCw } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import { cn } from "@/lib/utils"
import {
  getInfraStatus,
  getProjectToolScope,
  patchProjectToolScope,
  postStartDiscordBridge,
  type InfraStatus,
  type ToolScopeRow,
} from "@/lib/api"

/** First segment of `web.search` → `web`; no dot → `other`. */
function toolFamily(capability: string): string {
  const i = capability.indexOf(".")
  return i > 0 ? capability.slice(0, i) : "other"
}

/** High-signal groups first; unknown families sort A–Z after these. */
const FAMILY_ORDER: string[] = [
  "web",
  "filesystem",
  "code",
  "browser",
  "computer",
  "obsidian",
  "git",
  "system",
  "memory",
  "plan",
  "supervisor",
  "mcp",
]

type FamilyStyle = { border: string; chip: string }

function familyStyle(family: string): FamilyStyle {
  const map: Record<string, FamilyStyle> = {
    web: {
      border: "border-l-violet-500",
      chip:
        "bg-violet-500/15 text-violet-800 dark:text-violet-300",
    },
    filesystem: {
      border: "border-l-blue-500",
      chip: "bg-blue-500/15 text-blue-800 dark:text-blue-300",
    },
    code: {
      border: "border-l-indigo-500",
      chip:
        "bg-indigo-500/15 text-indigo-800 dark:text-indigo-300",
    },
    browser: {
      border: "border-l-teal-500",
      chip: "bg-teal-500/15 text-teal-800 dark:text-teal-300",
    },
    computer: {
      border: "border-l-amber-500",
      chip:
        "bg-amber-500/15 text-amber-900 dark:text-amber-300",
    },
    obsidian: {
      border: "border-l-sky-500",
      chip: "bg-sky-500/15 text-sky-900 dark:text-sky-300",
    },
    git: {
      border: "border-l-orange-500",
      chip:
        "bg-orange-500/15 text-orange-900 dark:text-orange-300",
    },
    system: {
      border: "border-l-slate-500",
      chip:
        "bg-slate-500/15 text-slate-800 dark:text-slate-300",
    },
    memory: {
      border: "border-l-purple-500",
      chip:
        "bg-purple-500/15 text-purple-800 dark:text-purple-300",
    },
    plan: {
      border: "border-l-pink-500",
      chip: "bg-pink-500/15 text-pink-900 dark:text-pink-300",
    },
    supervisor: {
      border: "border-l-rose-500",
      chip: "bg-rose-500/15 text-rose-900 dark:text-rose-300",
    },
    mcp: {
      border: "border-l-cyan-500",
      chip: "bg-cyan-500/15 text-cyan-900 dark:text-cyan-300",
    },
    other: {
      border: "border-l-muted-foreground/50",
      chip: "bg-muted text-muted-foreground",
    },
  }
  return map[family] ?? map.other
}

function orderedFamilyKeys(groups: Map<string, ToolScopeRow[]>): string[] {
  const known = FAMILY_ORDER.filter((f) => groups.has(f))
  const rest = [...groups.keys()]
    .filter((f) => !FAMILY_ORDER.includes(f))
    .sort((a, b) => a.localeCompare(b))
  return [...known, ...rest]
}

function groupToolsByFamily(tools: ToolScopeRow[]): [string, ToolScopeRow[]][] {
  const map = new Map<string, ToolScopeRow[]>()
  for (const row of tools) {
    const f = toolFamily(row.capability)
    const list = map.get(f) ?? []
    list.push(row)
    map.set(f, list)
  }
  for (const list of map.values()) {
    list.sort((a, b) => a.capability.localeCompare(b.capability))
  }
  return orderedFamilyKeys(map).map((k) => [k, map.get(k)!])
}

function statusDot(ok: boolean) {
  return (
    <span
      className={`inline-block size-2 shrink-0 rounded-full ${ok ? "bg-green-500" : "bg-muted-foreground/40"}`}
      title={ok ? "OK" : "Off / unreachable"}
    />
  )
}

export function ToolsPanel({ projectName }: { projectName: string }) {
  const [tools, setTools] = useState<ToolScopeRow[]>([])
  const [disabledSet, setDisabledSet] = useState<Set<string>>(new Set())
  const [infra, setInfra] = useState<InfraStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [infraLoading, setInfraLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [patchBusy, setPatchBusy] = useState<string | null>(null)
  const [discordStartBusy, setDiscordStartBusy] = useState(false)
  const [discordStartHint, setDiscordStartHint] = useState<string | null>(null)

  const loadScope = useCallback(async () => {
    if (!projectName) return
    setErr(null)
    setLoading(true)
    try {
      const r = await getProjectToolScope(projectName)
      setTools(r.tools)
      setDisabledSet(new Set(r.disabled_capabilities))
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load tool scope")
      setTools([])
    } finally {
      setLoading(false)
    }
  }, [projectName])

  const loadInfra = useCallback(async () => {
    setInfraLoading(true)
    try {
      const r = await getInfraStatus()
      setInfra(r)
    } catch {
      setInfra(null)
    } finally {
      setInfraLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadScope()
  }, [loadScope])

  useEffect(() => {
    void loadInfra()
  }, [loadInfra])

  const toggleCapability = async (cap: string, nextProjectOn: boolean) => {
    setPatchBusy(cap)
    setErr(null)
    const next = new Set(disabledSet)
    if (nextProjectOn) {
      next.delete(cap)
    } else {
      next.add(cap)
    }
    try {
      const r = await patchProjectToolScope(projectName, [...next])
      setDisabledSet(new Set(r.disabled_capabilities))
      setTools((prev) =>
        prev.map((row) =>
          row.capability === cap
            ? { ...row, project_disabled: !nextProjectOn }
            : row,
        ),
      )
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save")
    } finally {
      setPatchBusy(null)
    }
  }

  const groupedTools = useMemo(() => groupToolsByFamily(tools), [tools])

  const startDiscordFromUi = useCallback(async () => {
    setDiscordStartBusy(true)
    setDiscordStartHint(null)
    try {
      const r = await postStartDiscordBridge()
      if (r.success) {
        setDiscordStartHint(r.message ?? "Started.")
        await loadInfra()
      } else {
        setDiscordStartHint(r.message ?? r.error ?? "Could not start bridge.")
      }
    } catch (e) {
      setDiscordStartHint(
        e instanceof Error ? e.message : "Request failed.",
      )
    } finally {
      setDiscordStartBusy(false)
    }
  }, [loadInfra])

  if (!projectName) {
    return (
      <div className="p-3 text-xs text-muted-foreground">Select a project.</div>
    )
  }

  return (
    <div className="flex flex-col h-full min-h-0 text-xs">
      <div className="shrink-0 border-b px-2 py-1.5 space-y-2">
        <Collapsible defaultOpen>
          <div className="flex w-full items-center justify-between gap-1 py-0.5">
            <CollapsibleTrigger className="flex flex-1 items-center gap-1 text-left font-medium text-foreground hover:opacity-90">
              <ChevronDown className="h-3 w-3 shrink-0 opacity-70" />
              <span>Dependencies</span>
            </CollapsibleTrigger>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-6 w-6 shrink-0"
              disabled={infraLoading}
              onClick={() => void loadInfra()}
              title="Refresh status"
            >
              <RefreshCw
                className={`h-3 w-3 ${infraLoading ? "animate-spin" : ""}`}
              />
            </Button>
          </div>
          <CollapsibleContent className="pt-1 pb-2 space-y-1.5 data-[ending-style]:animate-out">
            {!infra && !infraLoading && (
              <p className="text-muted-foreground">Status unavailable.</p>
            )}
            {infra && (
              <>
                <div className="flex items-center gap-1.5">
                  {statusDot(true)}
                  <span>AP API</span>
                </div>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="text-muted-foreground shrink-0">MCP</span>
                  {infra.mcp_connected.length === 0 ? (
                    <span className="text-muted-foreground">none connected</span>
                  ) : (
                    infra.mcp_connected.map((n) => (
                      <span
                        key={n}
                        className="inline-flex items-center gap-1 rounded bg-green-500/15 px-1.5 py-0.5 text-[10px] text-green-800 dark:text-green-300"
                      >
                        {statusDot(true)}
                        {n}
                      </span>
                    ))
                  )}
                </div>
                {infra.local_llm.length > 0 && (
                  <div className="space-y-0.5">
                    <span className="text-muted-foreground">Local LLM</span>
                    {infra.local_llm.map((row) => (
                      <div
                        key={row.base}
                        className="flex items-start gap-1.5 pl-1"
                      >
                        {statusDot(row.ok)}
                        <span className="break-all opacity-90">{row.base}</span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    {statusDot(infra.discord_bridge.running)}
                    <span>Discord bridge</span>
                    {!infra.discord_bridge.running &&
                      infra.discord_bridge.start_available === true && (
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          className="h-6 px-2 text-[10px]"
                          disabled={discordStartBusy}
                          onClick={() => void startDiscordFromUi()}
                        >
                          {discordStartBusy ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            "Start"
                          )}
                        </Button>
                      )}
                  </div>
                  {!infra.discord_bridge.running &&
                    infra.discord_bridge.start_available !== true && (
                      <p className="text-[10px] text-muted-foreground leading-snug pl-3.5">
                        To enable <strong>Start</strong> here: set{" "}
                        <code className="rounded bg-muted px-0.5">
                          AP_ALLOW_PROCESS_CONTROL=1
                        </code>{" "}
                        in backend <code className="rounded bg-muted px-0.5">.env</code>{" "}
                        and restart the AP server. Or run{" "}
                        <code className="rounded bg-muted px-0.5">python bot.py</code>{" "}
                        in{" "}
                        <code className="rounded bg-muted px-0.5">discord-bridge/</code>
                        .
                      </p>
                    )}
                  {discordStartHint ? (
                    <p className="text-[10px] text-muted-foreground pl-3.5 whitespace-pre-wrap">
                      {discordStartHint}
                    </p>
                  ) : null}
                </div>
              </>
            )}
          </CollapsibleContent>
        </Collapsible>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto px-2 py-2">
        <div className="mb-2">
          <div className="font-medium text-foreground">Capabilities</div>
          <p className="text-[10px] text-muted-foreground mt-0.5 leading-snug">
            Grouped by family (e.g. filesystem.*). Hover a name for the full
            description.
          </p>
        </div>
        {loading && (
          <div className="flex items-center gap-2 text-muted-foreground py-4">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading…
          </div>
        )}
        {err && (
          <p className="text-destructive mb-2 whitespace-pre-wrap">{err}</p>
        )}
        {!loading && tools.length === 0 && !err && (
          <p className="text-muted-foreground">No tools registered.</p>
        )}
        <div className="space-y-2">
          {groupedTools.map(([family, rows]) => {
            const st = familyStyle(family)
            const offCount = rows.filter(
              (r) => r.ui_locked || r.project_disabled,
            ).length
            return (
              <Collapsible key={family} defaultOpen>
                <div
                  className={cn(
                    "rounded-md border border-border/60 border-l-4 bg-card/30 overflow-hidden",
                    st.border,
                  )}
                >
                  <CollapsibleTrigger className="flex w-full items-center gap-2 px-2 py-1.5 text-left hover:bg-muted/40 transition-colors">
                    <ChevronDown className="h-3.5 w-3.5 shrink-0 opacity-60" />
                    <span
                      className={cn(
                        "rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide",
                        st.chip,
                      )}
                    >
                      {family}
                    </span>
                    <span className="text-muted-foreground tabular-nums">
                      {rows.length}
                      {offCount > 0 ? (
                        <span className="text-amber-700/90 dark:text-amber-400/90">
                          {" "}
                          · {offCount} off
                        </span>
                      ) : null}
                    </span>
                  </CollapsibleTrigger>
                  <CollapsibleContent className="border-t border-border/40 px-1.5 py-1.5 space-y-1">
                    <ul className="space-y-1">
                      {rows.map((row) => {
                        const locked = row.ui_locked
                        const projectOn = !row.project_disabled
                        const busy = patchBusy === row.capability
                        const tip = [
                          row.description,
                          locked ? "Off globally (registry or policy)." : "",
                        ]
                          .filter(Boolean)
                          .join(" ")
                        return (
                          <li
                            key={row.capability}
                            className={cn(
                              "rounded border border-border/50 px-1.5 py-1",
                              locked ? "opacity-60" : "",
                            )}
                          >
                            <label
                              className="flex items-center gap-2 cursor-pointer"
                              title={tip || undefined}
                            >
                              <input
                                type="checkbox"
                                className="rounded border-input shrink-0"
                                checked={
                                  locked
                                    ? row.registry_enabled &&
                                      row.policy_enabled
                                    : projectOn
                                }
                                disabled={locked || busy}
                                onChange={(ev) => {
                                  if (locked) return
                                  void toggleCapability(
                                    row.capability,
                                    ev.target.checked,
                                  )
                                }}
                              />
                              <span className="min-w-0 flex-1 leading-tight">
                                <span className="font-mono text-[11px] text-foreground break-all block">
                                  {row.capability}
                                </span>
                                {locked ? (
                                  <span className="text-[10px] text-amber-700 dark:text-amber-400 block mt-0.5">
                                    Off globally
                                  </span>
                                ) : row.description ? (
                                  <span className="text-[10px] text-muted-foreground line-clamp-2 mt-0.5">
                                    {row.description}
                                  </span>
                                ) : null}
                              </span>
                              {busy ? (
                                <Loader2 className="h-3 w-3 animate-spin shrink-0" />
                              ) : null}
                            </label>
                          </li>
                        )
                      })}
                    </ul>
                  </CollapsibleContent>
                </div>
              </Collapsible>
            )
          })}
        </div>
      </div>
    </div>
  )
}
