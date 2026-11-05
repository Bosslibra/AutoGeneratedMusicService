import { useCallback, useEffect, useRef, useState } from 'react'
import { api, fmtDur, type Track } from '../api'
import { Alert, Badge, Button, Card, inputCls, usePoll } from '../ui'

type Last = { id: number; action: 'approve' | 'reject' } | null

export default function Review() {
  const { data: queue, reload } = usePoll(() => api<Track[]>('/tracks?status=awaiting_review'), 4000)
  const { data: others, reload: reloadOthers } = usePoll(() => api<Track[]>('/tracks?status=rejected,failed&limit=100'), 6000)
  const { data: working } = usePoll(() => api<Track[]>('/tracks?status=queued,generating,generated,processing'), 4000)
  const [currentId, setCurrentId] = useState<number | null>(null)
  const [last, setLast] = useState<Last>(null)
  const [err, setErr] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const audio = useRef<HTMLAudioElement>(null)

  // keep the same track on screen until it is decided; otherwise show the oldest in the queue
  const current = queue?.find((t) => t.id === currentId) ?? queue?.[0] ?? null
  useEffect(() => { if (current && current.id !== currentId) setCurrentId(current.id) }, [current, currentId])
  useEffect(() => { setTitle(current?.title ?? '') }, [current?.id, current?.title])

  const refresh = () => { reload(); reloadOthers() }
  const decide = useCallback(async (action: 'approve' | 'reject') => {
    if (!current) return
    setErr(null)
    try {
      if (title !== current.title) await api(`/tracks/${current.id}`, { method: 'PATCH', json: { title } })
      await api(`/tracks/${current.id}/${action}`, { method: 'POST' })
      setLast({ id: current.id, action })
      const next = queue?.find((t) => t.id !== current.id)
      setCurrentId(next?.id ?? null)
      refresh()
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current, title, queue])

  const undo = async () => {
    if (!last) return
    try {
      if (last.action === 'approve') await api(`/tracks/${last.id}/reject`, { method: 'POST' })
      await api(`/tracks/${last.id}/restore`, { method: 'POST' })
      setCurrentId(last.id)
      setLast(null)
      refresh()
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    }
  }

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (e.key === 'ArrowRight') decide('approve')
      else if (e.key === 'ArrowLeft') decide('reject')
      else if (e.key === ' ') { e.preventDefault(); const a = audio.current; if (a) a.paused ? a.play() : a.pause() }
    }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [decide])

  const m = current?.qc.master_metrics
  const autoRejected = others?.filter((t) => t.status === 'rejected' && t.auto_rejected) ?? []
  const manual = others?.filter((t) => t.status === 'rejected' && !t.auto_rejected) ?? []
  const failed = others?.filter((t) => t.status === 'failed') ?? []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Revisione</h2>
        <div className="flex items-center gap-3 text-sm text-slate-500">
          {(working?.length ?? 0) > 0 && <Badge tone="amber">{working!.length} in lavorazione</Badge>}
          <span>{queue?.length ?? 0} in coda</span>
          {last && <Button tone="ghost" onClick={undo}>↶ Annulla ultimo</Button>}
        </div>
      </div>
      {err && <Alert tone="red">{err}</Alert>}

      {current ? (
        <Card className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div className="flex-1">
              <div className="mb-1 text-xs uppercase tracking-wide text-slate-400">{current.artist_name}{current.genre && ` · ${current.genre}`}</div>
              <input className={`${inputCls} text-lg font-semibold`} value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Titolo" />
            </div>
            <div className="text-right text-sm text-slate-500">{fmtDur(current.duration_s)}</div>
          </div>
          <audio key={current.id} ref={audio} src={`/api/tracks/${current.id}/audio`} controls autoPlay className="w-full" />
          <p className="text-sm text-slate-600">{current.description}</p>
          <div className="flex flex-wrap gap-2">
            {m && <Badge>{m.lufs.toFixed(1)} LUFS</Badge>}
            {m && <Badge>picco {m.peak_dbfs.toFixed(1)} dBFS</Badge>}
            <Badge tone="green">controlli tecnici ok</Badge>
            {current.similarity != null && current.similarity > 0.8 && <Badge tone="amber">somiglianza {current.similarity.toFixed(2)}</Badge>}
            {current.qc.warnings?.map((w) => <Badge key={w} tone="amber">{w}</Badge>)}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Button tone="danger" className="py-4 text-base" onClick={() => decide('reject')}>← Scarta</Button>
            <Button tone="success" className="py-4 text-base" onClick={() => decide('approve')}>Approva →</Button>
          </div>
          <p className="text-center text-xs text-slate-400">Tasti: ← scarta · → approva · spazio play/pausa</p>
        </Card>
      ) : (
        <Card><p className="text-slate-600">Nessun brano da revisionare. Quando un batch finisce i brani compaiono qui.</p></Card>
      )}

      {failed.length > 0 && (
        <Section title={`Falliti (${failed.length})`}>
          {failed.map((t) => (
            <Row key={t.id} t={t} note={t.error ?? ''}>
              <Button tone="ghost" onClick={async () => { await api(`/tracks/${t.id}/retry`, { method: 'POST' }); refresh() }}>Ritenta</Button>
            </Row>
          ))}
        </Section>
      )}
      {autoRejected.length > 0 && (
        <Section title={`Bocciati dai controlli tecnici (${autoRejected.length})`}>
          {autoRejected.map((t) => (
            <Row key={t.id} t={t} note={t.qc.failures?.join('; ') ?? ''}>
              <Button tone="ghost" onClick={async () => { await api(`/tracks/${t.id}/reprocess`, { method: 'POST' }); refresh() }}>Riprocessa</Button>
            </Row>
          ))}
        </Section>
      )}
      {manual.length > 0 && (
        <Section title={`Scartati a mano (${manual.length})`}>
          {manual.map((t) => (
            <Row key={t.id} t={t} note="">
              <Button tone="ghost" onClick={async () => { await api(`/tracks/${t.id}/restore`, { method: 'POST' }); refresh() }}>Ripristina</Button>
            </Row>
          ))}
        </Section>
      )}
    </div>
  )
}

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <details className="rounded-xl bg-white p-4 ring-1 ring-slate-200">
    <summary className="cursor-pointer text-sm font-medium text-slate-700">{title}</summary>
    <div className="mt-3 divide-y">{children}</div>
  </details>
)

const Row = ({ t, note, children }: { t: Track; note: string; children: React.ReactNode }) => (
  <div className="flex items-center justify-between gap-3 py-2 text-sm">
    <div className="min-w-0">
      <div className="truncate font-medium">{t.title || `Brano #${t.id}`} <span className="font-normal text-slate-400">· {t.artist_name}</span></div>
      {note && <div className="truncate text-xs text-slate-500" title={note}>{note}</div>}
    </div>
    {children}
  </div>
)
