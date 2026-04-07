import { useCallback, useEffect, useState } from "react"
import { RefreshCw } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  getObsidianToday,
  getObsidianList,
  getObsidianInbox,
} from "@/lib/api"
import { ObsidianCalendarView } from "@/components/ObsidianCalendarView"

type VaultTab = "today" | "calendar" | "list" | "inbox"

export function ObsidianVaultPanel() {
  const [tab, setTab] = useState<VaultTab>("today")
  const [today, setToday] = useState<Awaited<ReturnType<typeof getObsidianToday>> | null>(null)
  const [listName, setListName] = useState("Costco")
  const [listData, setListData] = useState<Awaited<ReturnType<typeof getObsidianList>> | null>(null)
  const [inbox, setInbox] = useState<Awaited<ReturnType<typeof getObsidianInbox>> | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const loadToday = useCallback(async () => {
    setErr(null)
    try {
      const r = await getObsidianToday()
      setToday(r)
      if (!r.success && r.error) setErr(r.error)
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load today")
    }
  }, [])

  const loadInbox = useCallback(async () => {
    setErr(null)
    try {
      const r = await getObsidianInbox(30)
      setInbox(r)
      if (!r.success && r.error) setErr(r.error)
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load inbox")
    }
  }, [])

  const loadList = useCallback(async () => {
    const name = listName.trim() || "Shopping"
    setErr(null)
    try {
      const r = await getObsidianList(name)
      setListData(r)
      if (!r.success && r.error) setErr(r.error)
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load list")
    }
  }, [listName])

  const refreshAll = useCallback(async () => {
    setLoading(true)
    await Promise.all([loadToday(), loadInbox(), loadList()])
    setLoading(false)
  }, [loadToday, loadInbox, loadList])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setErr(null)
      try {
        const [t, i, lName] = await Promise.all([
          getObsidianToday(),
          getObsidianInbox(30),
          getObsidianList(listName.trim() || "Costco"),
        ])
        if (cancelled) return
        setToday(t)
        setInbox(i)
        setListData(lName)
      } catch (e) {
        if (!cancelled) setErr(e instanceof Error ? e.message : "Load failed")
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const tasks = today?.success && Array.isArray(today.result) ? today.result : []

  return (
    <div className="flex flex-col h-full text-xs overflow-hidden">
      <div className="flex items-center gap-1 px-2 py-1 border-b shrink-0">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-7 w-7"
          disabled={loading}
          onClick={() => void refreshAll()}
          title="Refresh"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
        </Button>
        <span className="text-muted-foreground truncate">Vault read-only</span>
      </div>

      {err && (
        <div className="px-2 py-1 text-destructive border-b shrink-0">{err}</div>
      )}

      <div className="flex gap-0.5 px-2 py-1 border-b shrink-0 flex-wrap">
        {(
          [
            ["today", "Today"],
            ["calendar", "Calendar"],
            ["list", "List"],
            ["inbox", "Inbox"],
          ] as const
        ).map(([id, label]) => (
          <Button
            key={id}
            type="button"
            variant={tab === id ? "secondary" : "ghost"}
            size="sm"
            className="h-7 text-xs px-2"
            onClick={() => setTab(id)}
          >
            {label}
          </Button>
        ))}
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto p-2 space-y-4">
        {tab === "today" && (
        <section>
          <h3 className="font-medium text-foreground mb-1">Today</h3>
          {tasks.length === 0 ? (
            <p className="text-muted-foreground">No tasks or vault unreachable.</p>
          ) : (
            <ul className="space-y-1 list-disc pl-4">
              {tasks.map((t, i) => (
                <li key={`${t.file}-${i}`} className="text-muted-foreground">
                  <span className="text-foreground">{t.description || t.raw}</span>
                  {t.tags?.length ? (
                    <span className="ml-1 opacity-80">{t.tags.join(" ")}</span>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </section>
        )}

        {tab === "calendar" && (
        <section>
          <h3 className="font-medium text-foreground mb-1">Calendar</h3>
          <ObsidianCalendarView />
        </section>
        )}

        {tab === "list" && (
        <section>
          <h3 className="font-medium text-foreground mb-1">List</h3>
          <div className="flex gap-1 mb-1">
            <Input
              value={listName}
              onChange={(e) => setListName(e.target.value)}
              className="h-7 text-xs"
              placeholder="List name"
            />
            <Button type="button" size="sm" className="h-7 shrink-0" onClick={() => void loadList()}>
              Load
            </Button>
          </div>
          {listData?.success && listData.result ? (
            <div className="space-y-1 text-muted-foreground">
              {(listData.result.unchecked?.length ?? 0) > 0 && (
                <div>
                  <span className="text-foreground/80">Open:</span>
                  <ul className="list-disc pl-4 mt-0.5">
                    {listData.result.unchecked!.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              {(listData.result.checked?.length ?? 0) > 0 && (
                <div>
                  <span className="text-foreground/80">Done:</span>
                  <ul className="list-disc pl-4 mt-0.5 line-through opacity-70">
                    {listData.result.checked!.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              {(listData.result.unchecked?.length ?? 0) === 0 &&
                (listData.result.checked?.length ?? 0) === 0 && (
                  <p className="italic">{listData.message ?? "Empty list"}</p>
                )}
            </div>
          ) : (
            <p className="text-muted-foreground">Load a list by name.</p>
          )}
        </section>
        )}

        {tab === "inbox" && (
        <section>
          <h3 className="font-medium text-foreground mb-1">Inbox</h3>
          {inbox?.success && inbox.files?.length ? (
            <ul className="space-y-0.5 font-mono text-[10px] break-all">
              {inbox.files.map((f) => (
                <li key={f.name}>{f.name}</li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">No inbox files.</p>
          )}
        </section>
        )}
      </div>
    </div>
  )
}
