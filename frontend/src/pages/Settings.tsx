import { api } from '../api'
import { Alert, Badge, Card, usePoll } from '../ui'

interface SettingsData {
  providers: { name: string; label: string; demo: boolean; verified: boolean; available: boolean; detail: string; notes: string }[]
  default_provider: string
  data_dir: string
  worker: { enabled: boolean; concurrency: number; max_attempts: number }
  thresholds: Record<string, number>
  profiles: Record<string, { target_lufs: number; fade_in_s: number; fade_out_s: number }>
  artwork_min_px: number
}

export default function Settings() {
  const { data, error } = usePoll(() => api<SettingsData>('/settings'), 10000)
  if (error && !data) return <Alert tone="red">{error}</Alert>
  if (!data) return <p className="text-slate-500">Caricamento…</p>
  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Impostazioni</h2>
      <Alert tone="green">Le impostazioni si cambiano nel file <code>.env</code> (prefisso <code>AGMS_</code>) e riavviando con <code>docker compose up -d</code>. Qui sono mostrate in sola lettura.</Alert>

      <Card>
        <h3 className="mb-3 font-semibold">Provider di generazione</h3>
        <div className="divide-y text-sm">
          {data.providers.map((p) => (
            <div key={p.name} className="space-y-1 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <b>{p.label}</b>
                {p.name === data.default_provider && <Badge tone="indigo">predefinito</Badge>}
                <Badge tone={p.available ? 'green' : 'red'}>{p.available ? 'disponibile' : 'non raggiungibile'}</Badge>
                {p.demo && <Badge tone="amber">solo prova</Badge>}
                {!p.demo && !p.verified && <Badge tone="amber">non ancora verificato</Badge>}
              </div>
              <div className="text-slate-500">{p.detail}</div>
              <div className="text-slate-500">{p.notes}</div>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h3 className="mb-3 font-semibold">Soglie di qualità (QC)</h3>
        <div className="grid grid-cols-1 gap-x-8 gap-y-1 text-sm sm:grid-cols-2">
          {Object.entries(data.thresholds).map(([k, v]) => (
            <div key={k} className="flex justify-between"><span className="text-slate-500">{k.replace('qc_', '')}</span><span className="font-mono">{v}</span></div>
          ))}
        </div>
      </Card>

      <Card>
        <h3 className="mb-3 font-semibold">Profili audio</h3>
        <div className="text-sm">
          {Object.entries(data.profiles).map(([k, p]) => (
            <div key={k} className="flex justify-between py-1"><b>{k}</b><span className="text-slate-500">{p.target_lufs} LUFS · fade {p.fade_in_s}s / {p.fade_out_s}s</span></div>
          ))}
        </div>
      </Card>

      <Card className="text-sm text-slate-600">
        <h3 className="mb-2 font-semibold text-slate-900">Dati e backup</h3>
        <p>Database e audio stanno nella cartella <code>{data.data_dir}</code> (fuori dal container). Per il backup basta copiare quella cartella a servizio fermo. Vedi <code>DEPLOYMENT.md</code>.</p>
        <p className="mt-2">Worker: {data.worker.enabled ? 'attivo' : 'disattivato'}, concorrenza {data.worker.concurrency}, tentativi per brano {data.worker.max_attempts}.</p>
      </Card>
    </div>
  )
}
