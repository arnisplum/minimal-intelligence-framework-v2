import { useCallback, useEffect, useMemo, useState } from "react"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { Button } from "@/components/ui/button"
import { getObsidianCalendar, type ObsidianCalendarEvent } from "@/lib/api"

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

function lastDayOfMonth(year: number, month1to12: number): number {
  return new Date(year, month1to12, 0).getDate()
}

function formatISODate(year: number, month1to12: number, day: number): string {
  return `${year}-${String(month1to12).padStart(2, "0")}-${String(day).padStart(2, "0")}`
}

function monthLabel(year: number, month1to12: number): string {
  return new Date(year, month1to12 - 1, 1).toLocaleString("default", {
    month: "long",
    year: "numeric",
  })
}

export function ObsidianCalendarView() {
  const now = new Date()
  const [year, setYear] = useState(now.getFullYear())
  const [month, setMonth] = useState(now.getMonth() + 1)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [byDate, setByDate] = useState<Record<string, ObsidianCalendarEvent[]>>({})
  const [selected, setSelected] = useState<string | null>(null)

  const range = useMemo(() => {
    const start = formatISODate(year, month, 1)
    const end = formatISODate(year, month, lastDayOfMonth(year, month))
    return { start, end }
  }, [year, month])

  const load = useCallback(async () => {
    setErr(null)
    setLoading(true)
    try {
      const r = await getObsidianCalendar(range.start, range.end)
      if (!r.success) {
        setErr(r.error ?? "Calendar failed")
        setByDate({})
        return
      }
      setByDate(r.by_date ?? {})
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Load failed")
      setByDate({})
    } finally {
      setLoading(false)
    }
  }, [range.start, range.end])

  useEffect(() => {
    void load()
  }, [load])

  const grid = useMemo(() => {
    const first = new Date(year, month - 1, 1)
    const pad = (first.getDay() + 6) % 7
    const dim = lastDayOfMonth(year, month)
    const cells: (number | null)[] = []
    for (let i = 0; i < pad; i++) cells.push(null)
    for (let d = 1; d <= dim; d++) cells.push(d)
    while (cells.length % 7 !== 0) cells.push(null)
    while (cells.length < 42) cells.push(null)
    return cells
  }, [year, month])

  function prevMonth() {
    if (month <= 1) {
      setMonth(12)
      setYear((y) => y - 1)
    } else {
      setMonth((m) => m - 1)
    }
  }

  function nextMonth() {
    if (month >= 12) {
      setMonth(1)
      setYear((y) => y + 1)
    } else {
      setMonth((m) => m + 1)
    }
  }

  const selectedEvents = selected ? byDate[selected] ?? [] : []

  return (
    <div className="flex flex-col gap-2 text-xs">
      <div className="flex items-center justify-between gap-1">
        <Button type="button" variant="ghost" size="icon" className="h-7 w-7" onClick={prevMonth}>
          <ChevronLeft className="h-4 w-4" />
        </Button>
        <span className="font-medium text-sm truncate">{monthLabel(year, month)}</span>
        <Button type="button" variant="ghost" size="icon" className="h-7 w-7" onClick={nextMonth}>
          <ChevronRight className="h-4 w-4" />
        </Button>
      </div>

      {err && <p className="text-destructive text-[11px]">{err}</p>}

      <div className="grid grid-cols-7 gap-px bg-border rounded-md overflow-hidden border border-border">
        {WEEKDAYS.map((w) => (
          <div key={w} className="bg-muted/80 text-[10px] text-center py-0.5 text-muted-foreground font-medium">
            {w}
          </div>
        ))}
        {grid.map((d, i) => {
          if (d === null) {
            return <div key={`e-${i}`} className="bg-muted/20 min-h-[2rem]" />
          }
          const key = formatISODate(year, month, d)
          const n = (byDate[key] ?? []).length
          const isSel = selected === key
          const isToday = key === formatISODate(now.getFullYear(), now.getMonth() + 1, now.getDate())
          return (
            <button
              key={key}
              type="button"
              onClick={() => setSelected((s) => (s === key ? null : key))}
              className={`min-h-[2rem] flex flex-col items-center justify-start pt-0.5 text-[11px] transition-colors
                ${isSel ? "bg-primary/20 ring-1 ring-primary/40" : "bg-background hover:bg-muted/50"}
                ${isToday ? "font-semibold text-primary" : "text-foreground"}`}
            >
              <span>{d}</span>
              {n > 0 ? (
                <span className="text-[9px] text-muted-foreground leading-none mt-0.5">
                  {n} task{n !== 1 ? "s" : ""}
                </span>
              ) : null}
            </button>
          )
        })}
      </div>

      <div className="flex justify-end">
        <Button type="button" variant="outline" size="sm" className="h-7 text-xs" disabled={loading} onClick={() => void load()}>
          {loading ? "Loading…" : "Refresh"}
        </Button>
      </div>

      {selected && (
        <div className="border border-border rounded-md p-2 bg-muted/30">
          <p className="font-medium text-foreground mb-1">{selected}</p>
          {selectedEvents.length === 0 ? (
            <p className="text-muted-foreground">No tasks</p>
          ) : (
            <ul className="space-y-1.5">
              {selectedEvents.map((ev, idx) => (
                <li key={`${ev.source}-${idx}`} className="text-muted-foreground">
                  <span className={ev.status === "done" ? "line-through opacity-70" : "text-foreground"}>
                    {ev.time_block ? <span className="text-[10px] mr-1 opacity-80">({ev.time_block})</span> : null}
                    {ev.title || ev.raw}
                  </span>
                  {ev.tags?.length ? <span className="ml-1 opacity-70">{ev.tags.join(" ")}</span> : null}
                  <div className="text-[10px] font-mono opacity-60 truncate">{ev.source}</div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
