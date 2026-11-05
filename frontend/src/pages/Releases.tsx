import { useRef, useState } from 'react'
import { api, fmtDur, type Release } from '../api'
import { Alert, Badge, Button, Card, Field, Progress, inputCls, usePoll } from '../ui'

export default function Releases() {
  const { data, error, reload } = usePoll(() => api<Release[]>('/releases'), 5000)
  if (error && !data) return <Alert tone="red">{error}</Alert>
  if (!data) return <p className="text-slate-500">Caricamento…</p>
  const open = data.filter((r) => r.status === 'draft' || r.status === 'exported')
  const done = data.filter((r) => r.status === 'published')
  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Album e release</h2>
      {data.length === 0 && <Card><p className="text-slate-600">Le release vengono create da sole appena approvi dei brani.</p></Card>}
      {open.map((r) => <ReleaseCard key={r.id} r={r} reload={reload} />)}
      {done.length > 0 && (
        <details className="rounded-xl bg-white p-4 ring-1 ring-slate-200">
          <summary className="cursor-pointer text-sm font-medium">Pubblicate ({done.length})</summary>
          <div className="mt-3 divide-y text-sm">
            {done.map((r) => (
              <div key={r.id} className="flex justify-between py-2">
                <span>{r.title} <span className="text-slate-400">· {r.artist_name}</span></span>
                <span className="text-slate-500">{r.distributor} {r.published_at}</span>
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  )
}

function ReleaseCard({ r, reload }: { r: Release; reload: () => void }) {
  const [msg, setMsg] = useState<{ tone: 'red' | 'green'; text: string } | null>(null)
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(false)
  const [bust, setBust] = useState(0)
  const [pub, setPub] = useState({ distributor: '', published_at: '', distributor_cost: 0 })
  const fileInput = useRef<HTMLInputElement>(null)
  const draft = r.status === 'draft'

  const run = async (fn: () => Promise<unknown>) => {
    setMsg(null)
    try { await fn(); reload() } catch (e) { setMsg({ tone: 'red', text: e instanceof Error ? e.message : String(e) }) }
  }
  const patch = (body: object) => run(() => api(`/releases/${r.id}`, { method: 'PATCH', json: body }))
  const upload = async (file: File) => {
    setMsg(null)
    try {
      const fd = new FormData(); fd.append('file', file)
      const res = await api<{ artwork: { cropped: boolean; width: number; height: number; original_width: number; original_height: number } }>(
        `/releases/${r.id}/artwork`, { method: 'POST', body: fd })
      setBust(Date.now())
      if (res.artwork.cropped)
        setMsg({ tone: 'green', text: `Immagine ${res.artwork.original_width}×${res.artwork.original_height} ritagliata al centro in quadrato (${res.artwork.width}×${res.artwork.height}).` })
      reload()
    } catch (e) {
      setMsg({ tone: 'red', text: e instanceof Error ? e.message : String(e) })
    }
  }
  const move = (i: number, d: number) => {
    const ids = r.tracks.map((t) => t.id); const j = i + d
    if (j < 0 || j >= ids.length) return
    ;[ids[i], ids[j]] = [ids[j], ids[i]]
    run(() => api(`/releases/${r.id}/order`, { method: 'PUT', json: { track_ids: ids } }))
  }
  const doExport = () => run(async () => {
    setBusy(true)
    try { await api(`/releases/${r.id}/export`, { method: 'POST' }); window.location.href = `/api/releases/${r.id}/download` } finally { setBusy(false) }
  })
  const [ytBusy, setYtBusy] = useState(false)
  const doYoutube = async () => {
    setMsg(null)
    setYtBusy(true)
    try {
      const res = await fetch(`/api/releases/${r.id}/youtube`, { method: 'POST' })
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Errore ${res.status}`)
      const a = document.createElement('a')
      a.href = URL.createObjectURL(await res.blob())
      a.download = `${r.title} - YouTube.zip`
      a.click()
      URL.revokeObjectURL(a.href)
    } catch (e) {
      setMsg({ tone: 'red', text: e instanceof Error ? e.message : String(e) })
    } finally {
      setYtBusy(false)
    }
  }
  const v = r.validation

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={draft ? 'amber' : 'green'}>{draft ? 'bozza' : 'esportata'}</Badge>
        <Badge tone="indigo">{v.type}</Badge>
        <span className="text-sm text-slate-500">{r.artist_name}</span>
      </div>
      {draft && (
        <div className="flex items-center gap-3 text-xs text-slate-500">
          <div className="w-40"><Progress done={r.tracks.length} total={r.target} /></div>
          {r.tracks.length}/{r.target} brani (puoi esportare anche prima)
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-[220px_1fr]">
        <div>
          <div
            onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f && draft) upload(f) }}
            onClick={() => draft && fileInput.current?.click()}
            className={`flex aspect-square cursor-pointer items-center justify-center overflow-hidden rounded-lg border-2 border-dashed text-center text-sm text-slate-500 ${drag ? 'border-indigo-500 bg-indigo-50' : 'border-slate-300'}`}
          >
            {r.has_artwork ? <img src={`/api/releases/${r.id}/artwork?v=${bust}`} className="h-full w-full object-cover" alt="artwork" /> : <span className="p-3">Trascina qui l'artwork<br />(JPG/PNG, anche non quadrato: lo ritaglio io. Min 1000 px)</span>}
          </div>
          <input ref={fileInput} type="file" accept="image/jpeg,image/png" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        </div>

        <div className="space-y-3">
          <Field label="Titolo"><input className={inputCls} defaultValue={r.title} disabled={!draft} onBlur={(e) => e.target.value !== r.title && patch({ title: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Data di uscita"><input type="date" className={inputCls} defaultValue={r.release_date ?? ''} disabled={!draft} onBlur={(e) => patch({ release_date: e.target.value || null })} /></Field>
            <Field label="Genere"><input className={inputCls} defaultValue={r.genre} disabled={!draft} onBlur={(e) => e.target.value !== r.genre && patch({ genre: e.target.value })} /></Field>
          </div>
          <Field label="Descrizione"><textarea className={inputCls} rows={2} defaultValue={r.description} disabled={!draft} onBlur={(e) => e.target.value !== r.description && patch({ description: e.target.value })} /></Field>
        </div>
      </div>

      <ol className="divide-y rounded-lg border border-slate-200 text-sm">
        {r.tracks.map((t, i) => (
          <li key={t.id} className="flex items-center gap-2 px-3 py-2">
            <span className="w-5 text-slate-400">{t.position}</span>
            <span className="flex-1 truncate">{t.title}</span>
            <span className="text-slate-400">{fmtDur(t.duration_s)}</span>
            {draft && (<>
              <button className="px-1 text-slate-500 hover:text-slate-900" onClick={() => move(i, -1)} aria-label="Su">▲</button>
              <button className="px-1 text-slate-500 hover:text-slate-900" onClick={() => move(i, 1)} aria-label="Giù">▼</button>
              <button className="px-1 text-rose-500 hover:text-rose-700" title="Rimuovi (scarta il brano)" onClick={() => run(() => api(`/tracks/${t.id}/reject`, { method: 'POST' }))}>✕</button>
            </>)}
          </li>
        ))}
      </ol>
      {draft && r.tracks.length > 1 && <button className="text-xs text-indigo-600 hover:underline" onClick={() => run(() => api(`/releases/${r.id}/suggest-order`, { method: 'POST' }))}>Suggerisci ordine</button>}

      {draft && (
        <>
          {v.errors.map((e) => <Alert key={e} tone="red">{e}</Alert>)}
          {v.warnings.map((e) => <Alert key={e}>{e}</Alert>)}
          <Field label="Dichiarazione uso AI (inclusa nel pacchetto)"><textarea className={inputCls} rows={2} defaultValue={r.ai_disclosure} onBlur={(e) => e.target.value !== r.ai_disclosure && patch({ ai_disclosure: e.target.value })} /></Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Button className="py-3" disabled={!v.ok || busy} onClick={doExport}>Esporta pacchetto distributore</Button>
            <Button tone="ghost" className="py-3" disabled={!v.ok || ytBusy} onClick={doYoutube}>
              {ytBusy ? 'Creo i video…' : 'Video YouTube (ZIP)'}
            </Button>
          </div>
        </>
      )}

      {r.status === 'exported' && (
        <div className="space-y-3 rounded-lg bg-slate-50 p-3">
          <div className="flex flex-wrap gap-4">
            <a className="text-sm font-medium text-indigo-600 hover:underline" href={`/api/releases/${r.id}/download`}>⬇ Scarica di nuovo il pacchetto</a>
            <button className="text-sm font-medium text-indigo-600 hover:underline disabled:opacity-40" disabled={ytBusy} onClick={doYoutube}>
              {ytBusy ? 'Creo i video…' : '▶ Video YouTube (ZIP)'}
            </button>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <Field label="Distributore"><input className={inputCls} value={pub.distributor} onChange={(e) => setPub({ ...pub, distributor: e.target.value })} /></Field>
            <Field label="Data"><input type="date" className={inputCls} value={pub.published_at} onChange={(e) => setPub({ ...pub, published_at: e.target.value })} /></Field>
            <Field label="Costo (€)"><input type="number" min={0} step="0.01" className={inputCls} value={pub.distributor_cost} onChange={(e) => setPub({ ...pub, distributor_cost: +e.target.value })} /></Field>
          </div>
          <Button tone="ghost" onClick={() => run(() => api(`/releases/${r.id}/published`, { method: 'POST', json: { ...pub, published_at: pub.published_at || null } }))}>Segna come pubblicata</Button>
        </div>
      )}
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
    </Card>
  )
}
