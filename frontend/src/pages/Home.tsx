import { api, type Home as HomeData } from '../api'
import { Alert, Badge, Button, Card, Progress, usePoll } from '../ui'

export default function Home({ go }: { go: (page: string) => void }) {
  const { data, error, reload } = usePoll(() => api<HomeData>('/home'), 3000)
  if (error && !data) return <Alert tone="red">{error}</Alert>
  if (!data) return <p className="text-slate-500">Caricamento…</p>
  const s = data.stats
  const def = data.providers.find((p) => p.name === data.default_provider)

  const act = async (id: number, action: string) => {
    await api(`/batches/${id}/${action}`, { method: 'POST' })
    reload()
  }

  return (
    <div className="space-y-6">
      {def?.demo && (
        <Alert>
          <b>Provider DEMO attivo.</b> I brani generati sono toni sintetici di prova, non musica. Imposta <code>AGMS_DEFAULT_PROVIDER=acestep</code> quando il PC con la GPU è pronto.
        </Alert>
      )}
      {def && !def.demo && !def.available && <Alert tone="red">{def.label}: {def.detail}</Alert>}
      {def && !def.demo && def.available && !def.verified && <Alert>{def.label} non è ancora stato verificato su un server reale.</Alert>}

      <section>
        <h2 className="mb-3 text-lg font-semibold">Cosa devo fare adesso</h2>
        {data.actions.length === 0 ? (
          <Card>
            <p className="text-slate-600">Niente in sospeso. Vai su <b>Artisti</b> e premi <b>Genera</b> per avviare un nuovo batch.</p>
          </Card>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {data.actions.map((a, i) => (
              <button
                key={i}
                onClick={() => go(a.page)}
                className="rounded-xl bg-indigo-600 p-5 text-left text-lg font-semibold text-white shadow-sm transition hover:bg-indigo-500"
              >
                {a.label} →
              </button>
            ))}
          </div>
        )}
      </section>

      {data.active_batches.length > 0 && (
        <section>
          <h2 className="mb-3 text-lg font-semibold">Batch in corso</h2>
          <div className="space-y-3">
            {data.active_batches.map((b) => {
              const finished = (b.progress.awaiting_review ?? 0) + (b.progress.rejected ?? 0) + (b.progress.approved ?? 0) + (b.progress.failed ?? 0)
              return (
                <Card key={b.id}>
                  <div className="mb-2 flex items-center justify-between gap-3">
                    <div>
                      <div className="font-medium">{b.name}</div>
                      <div className="text-xs text-slate-500">
                        {finished}/{b.quantity} completati · {b.progress.generating ?? 0} in generazione · {b.progress.processing ?? 0} in elaborazione
                        {(b.progress.failed ?? 0) > 0 && ` · ${b.progress.failed} falliti`}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {b.status === 'paused' && <Badge tone="amber">in pausa</Badge>}
                      {b.status === 'running' ? (
                        <Button tone="ghost" onClick={() => act(b.id, 'pause')}>Pausa</Button>
                      ) : (
                        <Button tone="ghost" onClick={() => act(b.id, 'resume')}>Riprendi</Button>
                      )}
                      <Button tone="ghost" onClick={() => confirm('Annullare il batch? I brani già generati restano.') && act(b.id, 'cancel')}>Annulla</Button>
                    </div>
                  </div>
                  <Progress done={finished} total={b.quantity} />
                </Card>
              )
            })}
          </div>
        </section>
      )}

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          ['Generati', s.generated],
          ['Da revisionare', s.awaiting_review],
          ['Approvati', s.approved],
          ['Scartati', s.rejected],
          ['Release preparate', s.releases_prepared],
          ['Release pubblicate', s.releases_published],
          ['Costo generazione', `€ ${(s.generation_cost ?? 0).toFixed(2)}`],
          ['% approvati', s.approval_rate == null ? '-' : `${Math.round(s.approval_rate * 100)}%`],
        ].map(([label, v]) => (
          <Card key={label as string} className="!p-4">
            <div className="text-2xl font-semibold">{v ?? 0}</div>
            <div className="text-xs text-slate-500">{label}</div>
          </Card>
        ))}
      </section>
      <p className="text-xs text-slate-400">Ricavi e streaming: nessuna integrazione ufficiale disponibile, quindi non vengono mostrate cifre.</p>
    </div>
  )
}
