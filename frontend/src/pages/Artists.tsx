import { useEffect, useState } from 'react'
import { api, fmtDur, type Artist, type Estimate, type Preset } from '../api'
import { Alert, Badge, Button, Card, Field, Modal, inputCls, usePoll } from '../ui'

const PROFILES = ['default', 'lofi', 'ambient', 'sleep']

export default function Artists({ go }: { go: (page: string) => void }) {
  const { data, error, reload } = usePoll(() => api<Artist[]>('/artists'), 5000)
  const [editing, setEditing] = useState<Artist | 'new' | null>(null)
  const [generating, setGenerating] = useState<Artist | null>(null)

  if (error && !data) return <Alert tone="red">{error}</Alert>
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Artisti</h2>
        <Button onClick={() => setEditing('new')}>+ Nuovo artista</Button>
      </div>
      {data?.length === 0 && (
        <Card>
          <p className="text-slate-600">Crea il primo artista: bastano nome e genere, il resto ha già valori sensati.</p>
        </Card>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {data?.map((a) => (
          <Card key={a.id}>
            <div className="mb-2 flex items-start justify-between gap-2">
              <div>
                <div className="text-lg font-semibold">{a.name}</div>
                <div className="text-sm text-slate-500">{a.genres.join(', ') || a.description || '—'}</div>
              </div>
              <button className="text-sm text-indigo-600 hover:underline" onClick={() => setEditing(a)}>Modifica</button>
            </div>
            <div className="mb-4 flex flex-wrap gap-2">
              <Badge tone="indigo">{a.counts.awaiting_review ?? 0} da revisionare</Badge>
              <Badge tone="green">{a.counts.approved ?? 0} approvati</Badge>
              <Badge>{a.weekly_used}/{a.weekly_cap} questa settimana</Badge>
            </div>
            <Button className="w-full" onClick={() => setGenerating(a)}>
              Genera {(a.presets.find((p) => p.is_default) ?? a.presets[0])?.quantity ?? 10} brani
            </Button>
          </Card>
        ))}
      </div>
      {editing && <ArtistEditor artist={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
      {generating && <GenerateDialog artist={generating} onClose={() => setGenerating(null)} onStarted={() => { setGenerating(null); go('home') }} />}
    </div>
  )
}

function GenerateDialog({ artist, onClose, onStarted }: { artist: Artist; onClose: () => void; onStarted: () => void }) {
  const def = artist.presets.find((p) => p.is_default) ?? artist.presets[0]
  const [presetId, setPresetId] = useState(def?.id)
  const [qty, setQty] = useState(def?.quantity ?? 10)
  const [est, setEst] = useState<Estimate | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api<Estimate>(`/artists/${artist.id}/estimate?quantity=${qty}&preset_id=${presetId}`).then(setEst).catch((e) => setErr(e.message))
  }, [artist.id, qty, presetId])

  const start = async () => {
    setBusy(true)
    try {
      await api(`/artists/${artist.id}/generate`, { method: 'POST', json: { preset_id: presetId, quantity: qty } })
      onStarted()
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
      setBusy(false)
    }
  }
  const blocked = !est?.provider.available || (est?.weekly_remaining ?? 0) < qty

  return (
    <Modal title={`Genera per ${artist.name}`} onClose={onClose}>
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Preset">
            <select className={inputCls} value={presetId} onChange={(e) => { const p = artist.presets.find((x) => x.id === +e.target.value); setPresetId(+e.target.value); if (p) setQty(p.quantity) }}>
              {artist.presets.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Field>
          <Field label="Quantità">
            <input type="number" min={1} max={100} className={inputCls} value={qty} onChange={(e) => setQty(Math.max(1, +e.target.value))} />
          </Field>
        </div>
        {est && (
          <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">
            <div>Costo stimato: <b>€ 0,00</b> (generazione locale)</div>
            <div>
              Tempo stimato:{' '}
              <b>{est.total_seconds ? `~${Math.max(1, Math.round(est.total_seconds / 60))} min (${fmtDur(est.seconds_per_track)} a brano)` : 'disponibile dopo il primo brano generato'}</b>
            </div>
            <div>Limite settimanale: restano {est.weekly_remaining} di {est.weekly_cap}</div>
            <div>Provider: {est.provider.label ?? est.provider.name}</div>
          </div>
        )}
        {est && !est.provider.available && <Alert tone="red">{est.provider.detail}</Alert>}
        {est?.provider.demo && <Alert>Provider DEMO: verranno creati toni sintetici di prova.</Alert>}
        {est && est.weekly_remaining < qty && <Alert tone="red">Supereresti il limite settimanale. Riduci la quantità o alza il limite nell'artista.</Alert>}
        {err && <Alert tone="red">{err}</Alert>}
        <Button className="w-full" disabled={busy || blocked} onClick={start}>Avvia</Button>
      </div>
    </Modal>
  )
}

const emptyPreset = (): Omit<Preset, 'id' | 'artist_id'> => ({
  name: 'Nuovo preset', is_default: false, provider: '', genre: '', subgenre: '', mood: '', tempo: null, duration_s: 120,
  instrumentation: '', energy: 3, complexity: 3, negative_prompt: '', quantity: 10,
})

function ArtistEditor({ artist, onClose, onSaved }: { artist: Artist | null; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({
    name: artist?.name ?? '', description: artist?.description ?? '', genres: (artist?.genres ?? []).join(', '),
    identity: artist?.identity ?? '', prompt_template: artist?.prompt_template ?? '{genre}, {mood}, {instrumentation}, {tempo}, instrumental, no vocals',
    processing_profile: artist?.processing_profile ?? 'default', release_target: artist?.release_target ?? 5,
    weekly_cap: artist?.weekly_cap ?? 20, ai_disclosure: artist?.ai_disclosure ?? '', release_strategy: artist?.release_strategy ?? '',
  })
  const [presets, setPresets] = useState<Preset[]>(artist?.presets ?? [])
  const [err, setErr] = useState<string | null>(null)
  const set = (k: string, v: string | number) => setF((o) => ({ ...o, [k]: v }))

  const save = async () => {
    try {
      const body = { ...f, genres: f.genres.split(',').map((g) => g.trim()).filter(Boolean) }
      if (artist) await api(`/artists/${artist.id}`, { method: 'PATCH', json: body })
      else await api('/artists', { method: 'POST', json: body })
      onSaved()
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    }
  }

  return (
    <Modal title={artist ? `Modifica ${artist.name}` : 'Nuovo artista'} onClose={onClose}>
      <div className="space-y-3">
        <Field label="Nome"><input className={inputCls} value={f.name} onChange={(e) => set('name', e.target.value)} /></Field>
        <Field label="Generi (separati da virgola)"><input className={inputCls} value={f.genres} onChange={(e) => set('genres', e.target.value)} placeholder="lo-fi hip hop, study" /></Field>
        <Field label="Identità musicale (usata per titoli e descrizioni)"><textarea className={inputCls} rows={2} value={f.identity} onChange={(e) => set('identity', e.target.value)} /></Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Profilo audio">
            <select className={inputCls} value={f.processing_profile} onChange={(e) => set('processing_profile', e.target.value)}>
              {PROFILES.map((p) => <option key={p}>{p}</option>)}
            </select>
          </Field>
          <Field label="Brani per release"><input type="number" className={inputCls} value={f.release_target} onChange={(e) => set('release_target', +e.target.value)} /></Field>
          <Field label="Limite settimanale"><input type="number" className={inputCls} value={f.weekly_cap} onChange={(e) => set('weekly_cap', +e.target.value)} /></Field>
        </div>
        <details className="text-sm">
          <summary className="cursor-pointer text-slate-600">Opzioni avanzate</summary>
          <div className="mt-3 space-y-3">
            <Field label="Descrizione"><textarea className={inputCls} rows={2} value={f.description} onChange={(e) => set('description', e.target.value)} /></Field>
            <Field label="Template del prompt ({genre} {mood} {instrumentation} {tempo} {energy} {complexity})"><input className={inputCls} value={f.prompt_template} onChange={(e) => set('prompt_template', e.target.value)} /></Field>
            <Field label="Strategia di rilascio"><textarea className={inputCls} rows={2} value={f.release_strategy} onChange={(e) => set('release_strategy', e.target.value)} /></Field>
            <Field label="Dichiarazione uso AI (inclusa nell'export)"><textarea className={inputCls} rows={2} value={f.ai_disclosure} onChange={(e) => set('ai_disclosure', e.target.value)} /></Field>
          </div>
        </details>
        {err && <Alert tone="red">{err}</Alert>}
        <Button onClick={save}>Salva artista</Button>

        {artist && (
          <div className="border-t pt-4">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="font-semibold">Preset di produzione</h3>
              <Button tone="ghost" onClick={async () => {
                const p = await api<Preset>(`/artists/${artist.id}/presets`, { method: 'POST', json: emptyPreset() })
                setPresets((x) => [...x, p])
              }}>+ Preset</Button>
            </div>
            <div className="space-y-3">
              {presets.map((p) => (
                <PresetRow key={p.id} preset={p} onChange={(np) => setPresets((xs) => xs.map((x) => (x.id === np.id ? np : np.is_default ? { ...x, is_default: false } : x)))}
                  onDelete={() => setPresets((xs) => xs.filter((x) => x.id !== p.id))} />
              ))}
            </div>
          </div>
        )}
      </div>
    </Modal>
  )
}

function PresetRow({ preset, onChange, onDelete }: { preset: Preset; onChange: (p: Preset) => void; onDelete: () => void }) {
  const [p, setP] = useState(preset)
  const [msg, setMsg] = useState('')
  const set = (k: keyof Preset, v: string | number | boolean | null) => setP((o) => ({ ...o, [k]: v }))
  const save = async () => {
    try {
      const { id: _i, artist_id: _a, ...body } = p
      onChange(await api<Preset>(`/presets/${p.id}`, { method: 'PUT', json: body }))
      setMsg('Salvato')
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e))
    }
  }
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        <Field label="Nome"><input className={inputCls} value={p.name} onChange={(e) => set('name', e.target.value)} /></Field>
        <Field label="Genere"><input className={inputCls} value={p.genre} onChange={(e) => set('genre', e.target.value)} /></Field>
        <Field label="Sottogenere"><input className={inputCls} value={p.subgenre} onChange={(e) => set('subgenre', e.target.value)} /></Field>
        <Field label="Mood"><input className={inputCls} value={p.mood} onChange={(e) => set('mood', e.target.value)} /></Field>
        <Field label="Strumenti"><input className={inputCls} value={p.instrumentation} onChange={(e) => set('instrumentation', e.target.value)} /></Field>
        <Field label="Tempo (bpm)"><input type="number" className={inputCls} value={p.tempo ?? ''} onChange={(e) => set('tempo', e.target.value ? +e.target.value : null)} /></Field>
        <Field label="Durata (s)"><input type="number" className={inputCls} value={p.duration_s} onChange={(e) => set('duration_s', +e.target.value)} /></Field>
        <Field label="Energia 1-5"><input type="number" min={1} max={5} className={inputCls} value={p.energy} onChange={(e) => set('energy', +e.target.value)} /></Field>
        <Field label="Complessità 1-5"><input type="number" min={1} max={5} className={inputCls} value={p.complexity} onChange={(e) => set('complexity', +e.target.value)} /></Field>
        <Field label="Quantità di default"><input type="number" className={inputCls} value={p.quantity} onChange={(e) => set('quantity', +e.target.value)} /></Field>
        <Field label="Provider"><select className={inputCls} value={p.provider} onChange={(e) => set('provider', e.target.value)}><option value="">predefinito</option><option value="acestep">ACE-Step</option><option value="demo">DEMO</option></select></Field>
      </div>
      <div className="mt-2 flex items-center gap-3 text-sm">
        <label className="flex items-center gap-1"><input type="checkbox" checked={p.is_default} onChange={(e) => set('is_default', e.target.checked)} /> predefinito</label>
        <Button tone="ghost" onClick={save}>Salva preset</Button>
        <button className="text-rose-600 hover:underline" onClick={async () => { try { await api(`/presets/${p.id}`, { method: 'DELETE' }); onDelete() } catch (e) { setMsg(e instanceof Error ? e.message : String(e)) } }}>Elimina</button>
        <span className="text-slate-500">{msg}</span>
      </div>
    </div>
  )
}
