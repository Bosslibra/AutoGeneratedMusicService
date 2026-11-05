export class ApiError extends Error {}

export async function api<T = unknown>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init ?? {}
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      ...rest,
      headers: json !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    })
  } catch {
    throw new ApiError('Server non raggiungibile. Controlla che start.bat (o Docker) sia ancora in esecuzione, poi ricarica la pagina.')
  }
  if (!res.ok) {
    let msg = `Errore ${res.status}`
    try {
      const body = await res.json()
      msg = typeof body.detail === 'string' ? body.detail : body.detail?.[0]?.msg ?? msg
    } catch {
      /* keep default */
    }
    throw new ApiError(msg)
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

export interface Provider {
  name: string
  label: string
  demo: boolean
  verified: boolean
  available: boolean
  detail: string
  notes: string
}
export interface Preset {
  id: number
  artist_id: number
  name: string
  is_default: boolean
  provider: string
  genre: string
  subgenre: string
  mood: string
  tempo: number | null
  duration_s: number
  instrumentation: string
  energy: number
  complexity: number
  negative_prompt: string
  quantity: number
}
export interface Artist {
  id: number
  name: string
  description: string
  genres: string[]
  identity: string
  prompt_template: string
  processing_profile: string
  release_strategy: string
  release_target: number
  weekly_cap: number
  ai_disclosure: string
  presets: Preset[]
  weekly_used: number
  counts: Record<string, number>
}
export interface Batch {
  id: number
  artist_name: string
  name: string
  quantity: number
  status: string
  progress: Record<string, number>
}
export interface Track {
  id: number
  artist_name: string
  status: string
  title: string
  description: string
  genre: string
  duration_s: number | null
  qc: {
    passed?: boolean
    failures?: string[]
    warnings?: string[]
    metrics?: { lufs: number; peak_dbfs: number }
    master_metrics?: { lufs: number; peak_dbfs: number }
  }
  auto_rejected: boolean
  similarity: number | null
  error: string | null
  attempts: number
  provider: string
}
export interface ReleaseTrack {
  id: number
  position: number
  title: string
  duration_s: number | null
}
export interface Release {
  id: number
  artist_name: string
  title: string
  description: string
  genre: string
  status: string
  release_date: string | null
  ai_disclosure: string
  has_artwork: boolean
  distributor: string
  distributor_cost: number
  published_at: string | null
  target: number
  tracks: ReleaseTrack[]
  validation: { ok: boolean; errors: string[]; warnings: string[]; type: string }
}
export interface Estimate {
  quantity: number
  provider: Provider
  seconds_per_track: number | null
  total_seconds: number | null
  weekly_remaining: number
  weekly_cap: number
}
export interface Home {
  stats: Record<string, number | null>
  actions: { kind: string; label: string; page: string; release_id?: number }[]
  active_batches: Batch[]
  providers: Provider[]
  default_provider: string
}

export const fmtDur = (s: number | null | undefined) => (s ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}` : '-')
