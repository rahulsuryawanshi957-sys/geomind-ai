const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function authHeaders(): Record<string, string> {
  const token = localStorage.getItem('raahigeo_auth_token')
  return token ? { Authorization: `Bearer ${token}` } : {}
}

// A 401 means the session is gone (expired, or credentials were changed
// elsewhere) -- clear the stale token and reload, which sends the user back
// to the Login screen (App.tsx gates on token presence).
function handleUnauthorized() {
  localStorage.removeItem('raahigeo_auth_token')
  window.location.reload()
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    ...options,
  })
  if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
  if (!res.ok) {
    // Audit-B1 fix (31 Aug 2026): backend errors are always `{"detail":
    // "..."}` JSON (see main.py's exception handler and every router's
    // HTTPException usage) -- this used to throw the raw
    // `API error 429: {"detail":"..."}` text verbatim, which every caller
    // relying on `err.message` (Login.tsx, and every page fixed in Step
    // 18's audit) then showed to the user unparsed. Now extracts the real
    // `detail` message when the body is JSON shaped that way, falling back
    // to the raw text for any response that isn't (e.g. a non-JSON error
    // from something other than this app's own routers).
    const bodyText = await res.text()
    let message = bodyText
    try {
      const parsed = JSON.parse(bodyText)
      if (parsed && typeof parsed.detail === 'string') message = parsed.detail
    } catch { /* not JSON -- use raw text as-is */ }
    const err: any = new Error(message)
    err.status = res.status
    throw err
  }
  return res.json()
}

export type ChatStreamEvent =
  | { type: 'text'; content: string }
  // Audit-B4 fix (31 Aug 2026): unverified_clause_citations comes from
  // app/services/citation_verification.py -- see Chat.tsx for how it's
  // shown.
  | { type: 'done'; conversation_id: string; citations: any[]; found_in_documents: boolean; unverified_clause_citations?: string[] }
  | { type: 'error'; message: string }

// Reads a Server-Sent Events response chunk by chunk and yields each parsed
// event as soon as it arrives -- this is what lets the chat UI show text
// progressively instead of waiting for the whole answer.
async function* streamRequest(path: string, options: RequestInit = {}): AsyncGenerator<ChatStreamEvent> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    ...options,
  })
  if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
  if (!res.ok || !res.body) {
    const body = res.body ? await res.text() : ''
    throw new Error(`API error ${res.status}: ${body}`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const events = buffer.split('\n\n')
    buffer = events.pop() || ''
    for (const raw of events) {
      const line = raw.trim()
      if (!line.startsWith('data: ')) continue
      try {
        yield JSON.parse(line.slice(6)) as ChatStreamEvent
      } catch {
        // Malformed SSE line -- skip rather than crash the whole stream
      }
    }
  }
}

export const api = {
  boreholes: (id: string) => request<{ data: unknown }>(`/api/learning/boreholes/${id}`),
  saveBoreholes: (id: string, body: unknown) =>
    request<{ data: unknown }>(`/api/learning/boreholes/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  learningProject: (id: string) => request<{ data: unknown }>(`/api/learning/project/${id}`),
  saveLearningProject: (id: string, body: unknown) =>
    request<{ data: unknown }>(`/api/learning/project/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  learningProgress: () => request<{ completed: string[] }>('/api/learning/progress'),
  setLearningProgress: (lessonId: string, completed: boolean) =>
    request<{ completed: string[] }>(`/api/learning/progress/${lessonId}`, { method: 'PUT', body: JSON.stringify({ completed }) }),

  chat: (payload: {
    conversation_id?: string | null
    question: string
    engineering_mode: boolean
    category_filter?: string | null
  }) => request<any>('/api/chat', { method: 'POST', body: JSON.stringify(payload) }),

  chatStream: (payload: {
    conversation_id?: string | null
    question: string
    engineering_mode: boolean
    category_filter?: string | null
  }) => streamRequest('/api/chat', { method: 'POST', body: JSON.stringify(payload) }),

  listDocuments: (category?: string) =>
    request<any[]>(`/api/documents${category ? `?category=${encodeURIComponent(category)}` : ''}`),

  categories: () => request<string[]>('/api/documents/categories'),

  uploadDocument: async (file: File, category: string, codeDesignation?: string) => {
    const form = new FormData()
    form.append('file', file)
    form.append('category', category)
    if (codeDesignation) form.append('code_designation', codeDesignation)
    const res = await fetch(`${BASE_URL}/api/documents/upload`, { method: 'POST', body: form, headers: authHeaders() })
    if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
    if (!res.ok) throw new Error(await res.text())
    return res.json()
  },

  updateDocument: async (id: string, codeDesignation: string) => {
    const form = new FormData()
    form.append('code_designation', codeDesignation)
    const res = await fetch(`${BASE_URL}/api/documents/${id}`, { method: 'PATCH', body: form, headers: authHeaders() })
    if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
    if (!res.ok) throw new Error(await res.text())
    return res.json()
  },

  deleteDocument: (id: string) => request(`/api/documents/${id}`, { method: 'DELETE' }),
  reindexDocument: (id: string) => request(`/api/documents/${id}/reindex`, { method: 'POST' }),
  cleanupOrphanedChunks: () => request<{ status: string; orphaned_documents_purged: number }>('/api/documents/cleanup-orphans', { method: 'POST' }),

  search: (query: string, category_filter?: string) =>
    request<any>('/api/search', { method: 'POST', body: JSON.stringify({ query, category_filter }) }),

  findClause: (code_name: string, topic: string, document_id?: string) =>
    request<any>('/api/clause-finder', { method: 'POST', body: JSON.stringify({ code_name, topic, document_id }) }),

  availableCalculators: () => request<any>('/api/calculators/available'),

  // Step 5 (Calculation Method Selection, Aug 2026) -- the bearing-capacity
  // methods Batch Analysis actually supports, read from the backend instead
  // of hard-coded on the frontend (see routers/calculators.py's
  // /batch-methods docstring for why the list is currently just one entry).
  batchMethods: () => request<{ methods: { key: string; label: string }[]; default: string }>('/api/calculators/batch-methods'),

  // 19 Aug 2026 (second reference workbook -- PROJECT_STATUS.md entry #99) --
  // settlement-calculation methods Batch Analysis supports (V1/V2), sibling
  // to batchMethods above.
  batchSettlementMethods: () => request<{ methods: { key: string; label: string }[]; default: string }>('/api/calculators/batch-settlement-methods'),

  runCalculator: (calculator_type: string, inputs: Record<string, any>, configuration_id?: string | null) =>
    request<any>('/api/calculators/run', { method: 'POST', body: JSON.stringify({ calculator_type, inputs, configuration_id }) }),

  runBatch: (payload: {
    borehole_id: string
    widths_m: number[]; depths_m: number[]; length_m?: number | null
    shape?: string; fos?: number; allowable_settlement_mm?: number
    consolidation_type?: string; rigidity_factor?: number
    overrides?: Record<string, number | string>
    replacement?: Record<string, number | string | boolean> | null
    method?: string | null
    configuration_id?: string | null
    settlement_method?: string | null
  }) => request<any>('/api/calculators/batch', { method: 'POST', body: JSON.stringify(payload) }),

  runBatchCases: (payload: {
    borehole_id: string
    cases: { case_id: string; width_m: number; depth_m: number; length_m?: number | null; overrides?: Record<string, number | string>; replacement?: Record<string, number | string | boolean> | null; method?: string | null; configuration_id?: string | null; settlement_method?: string | null }[]
    shape?: string; fos?: number; allowable_settlement_mm?: number
    consolidation_type?: string; rigidity_factor?: number
    overrides?: Record<string, number | string>
    method?: string | null
    configuration_id?: string | null
    settlement_method?: string | null
    // Step 13 (23 Aug 2026) -- batch-wide global Footing Length, same
    // meaning as runBatch's own length_m below. Missing from this type
    // was the exact reason the "Exact B×D Pair Length bug" fix's global-L
    // half never actually reached the backend: BatchAnalysis.tsx was
    // already passing it, but TypeScript's excess-property check on an
    // object literal rejected it at build time since this type didn't
    // list it -- caught by Render's real `tsc -b` build, not by this
    // sandbox's own --noResolve/--skipLibCheck syntax-only check, which
    // doesn't type-check across files the way a real project build does.
    length_m?: number | null
  }) => request<any>('/api/calculators/batch-cases', { method: 'POST', body: JSON.stringify(payload) }),

  // Step 6 (Formula Configuration & Versioning, Aug 2026) -- saved, named,
  // versioned parameter configurations (fos/allowable_settlement_mm/
  // rigidity_factor/consolidation_type overrides). See
  // routers/calculators.py's configuration endpoints' docstrings.
  listConfigurations: (method?: string) =>
    request<any[]>(`/api/calculators/configurations${method ? `?method=${encodeURIComponent(method)}` : ''}`),
  createConfiguration: (payload: {
    method: string; config_name: string; parameters: Record<string, number | string>
    project_name?: string | null; base_configuration_id?: string | null
  }) => request<any>('/api/calculators/configurations', { method: 'POST', body: JSON.stringify(payload) }),
  archiveConfiguration: (configuration_id: string) =>
    request<any>(`/api/calculators/configurations/${encodeURIComponent(configuration_id)}/archive`, { method: 'POST' }),

  runLiquefaction: (payload: {
    borehole_id: string
    earthquake_magnitude_mw: number
    earthquake_zone?: string | null
    pga_g?: number | null
    overrides?: Record<string, any>
  }) => request<any>('/api/calculators/liquefaction', { method: 'POST', body: JSON.stringify(payload) }),

  runPileCapacity: (payload: {
    borehole_id: string
    diameter_m: number; pile_length_m: number; cutoff_depth_m?: number
    code?: string; water_table_depth_m?: number | null; scour_depth_m?: number | null
    liquefaction_depth_m?: number | null; critical_depth_factor?: number | null
    fos_compression?: number; fos_uplift?: number
    overrides?: Record<string, any>
  }) => request<any>('/api/calculators/pile', { method: 'POST', body: JSON.stringify(payload) }),

  parsePileCommand: (text: string, borehole_id?: string | null) =>
    request<any>('/api/calculators/pile/parse-command', { method: 'POST', body: JSON.stringify({ text, borehole_id }) }),

  runPileGroup: (payload: {
    borehole_id: string
    diameter_m: number; pile_length_m: number; cutoff_depth_m?: number; code?: string
    num_rows: number; num_cols: number; spacing_m: number
    cap_load_t: number; moment_x_t_m?: number; moment_y_t_m?: number
    pile_behaviour?: string
    water_table_depth_m?: number | null; scour_depth_m?: number | null
    liquefaction_depth_m?: number | null; critical_depth_factor?: number | null
    fos_compression?: number; fos_uplift?: number
    overrides?: Record<string, any>
    run_settlement?: boolean; settlement_influence_multiplier?: number
  }) => request<any>('/api/calculators/pile-group', { method: 'POST', body: JSON.stringify(payload) }),

  runLateralCapacity: (payload: {
    borehole_id: string
    width_m: number; embedded_length_m: number; free_length_above_ground_m?: number
    pile_material_modulus_t_m2?: number; allowable_deflection_pct_dia?: number
    overrides?: Record<string, any>
  }) => request<any>('/api/calculators/lateral', { method: 'POST', body: JSON.stringify(payload) }),

  runRetainingWall: (payload: Record<string, any>) =>
    request<any>('/api/calculators/retaining-wall', { method: 'POST', body: JSON.stringify(payload) }),

  runRockSbc: (payload: Record<string, any>) =>
    request<any>('/api/calculators/rock-sbc', { method: 'POST', body: JSON.stringify(payload) }),

  runRockSocketPile: (payload: Record<string, any>) =>
    request<any>('/api/calculators/rock-socket-pile', { method: 'POST', body: JSON.stringify(payload) }),

  runGroundImprovement: (payload: Record<string, any>) =>
    request<any>('/api/calculators/ground-improvement', { method: 'POST', body: JSON.stringify(payload) }),

  reportSectionTypes: () => request<string[]>('/api/reports/section-types'),

  generateReportSection: (section_type: string, project_inputs: Record<string, any>, reference_query?: string) =>
    request<any>('/api/reports/generate', {
      method: 'POST',
      body: JSON.stringify({ section_type, project_inputs, reference_query }),
    }),

  autoGenerateBatchReport: async (borehole_id: string, batch_result: Record<string, any>): Promise<Blob> => {
    const res = await fetch(`${BASE_URL}/api/reports/auto-generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ borehole_id, batch_result }),
    })
    if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
    if (!res.ok) throw new Error(`Report generation failed (${res.status}): ${await res.text()}`)
    return res.blob()
  },

  calculationHistory: (calculator_type?: string, limit?: number) =>
    request<any[]>(`/api/calculators/history${calculator_type ? `?calculator_type=${encodeURIComponent(calculator_type)}${limit ? `&limit=${limit}` : ''}` : (limit ? `?limit=${limit}` : '')}`),

  deleteCalculation: (log_id: string) =>
    request<any>(`/api/calculators/history/${log_id}`, { method: 'DELETE' }),

  deleteCalculationsBulk: (log_ids: string[]) =>
    request<any>('/api/calculators/history/delete-bulk', { method: 'POST', body: JSON.stringify({ log_ids }) }),

  deleteAllCalculations: (calculator_type?: string) =>
    request<any>(`/api/calculators/history?confirm=true${calculator_type ? `&calculator_type=${encodeURIComponent(calculator_type)}` : ''}`, { method: 'DELETE' }),

  generateCombinedReport: async (payload: {
    title?: string; project_name?: string; site_location?: string
    log_ids: string[]; write_ai_summary?: boolean
  }): Promise<Blob> => {
    const res = await fetch(`${BASE_URL}/api/reports/combined-generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(payload),
    })
    if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
    if (!res.ok) throw new Error(`Combined report generation failed (${res.status}): ${await res.text()}`)
    return res.blob()
  },

  // Automated Geotechnical Report Generator -- Step 14 (26 Aug 2026). Preview
  // is read-only (GET, no recalculation); export renders that same
  // structure to a file -- see app/services/report_generator.py.
  getStructuredProjectReport: (projectId: string) =>
    request<any>(`/api/reports/project/${projectId}/structured`),

  exportProjectReport: async (
    projectId: string,
    payload: { format?: 'docx' | 'pdf'; extra_calc_log_ids?: string[]; include_ai_conclusion?: boolean }
  ): Promise<Blob> => {
    const res = await fetch(`${BASE_URL}/api/reports/project/${projectId}/export`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(payload),
    })
    if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
    if (!res.ok) throw new Error(`Report export failed (${res.status}): ${await res.text()}`)
    return res.blob()
  },

  listConversations: (q?: string) =>
    request<any[]>(`/api/history/conversations${q ? `?q=${encodeURIComponent(q)}` : ''}`),

  getConversation: (id: string) => request<any>(`/api/history/conversations/${id}`),
  deleteConversation: (id: string) => request(`/api/history/conversations/${id}`, { method: 'DELETE' }),

  downloadLabDataTemplate: async () => {
    const res = await fetch(`${BASE_URL}/api/lab-data/template`, { headers: authHeaders() })
    if (res.status === 401) { handleUnauthorized(); throw new Error('Not authenticated.') }
    if (!res.ok) throw new Error(await res.text())
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a'); a.href = url; a.download = 'raahigeo_lab_data_template.xlsx'; a.click()
  },

  uploadLabData: (file: File, opts?: { onProgress?: (pct: number) => void; force?: boolean }) =>
    new Promise<any>((resolve, reject) => {
      const attempt = (retriesLeft: number) => {
        const xhr = new XMLHttpRequest()
        xhr.open('POST', `${BASE_URL}/api/lab-data/upload`)
        const token = localStorage.getItem('raahigeo_auth_token')
        if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
        // Generous timeout -- Render free tier can take 30-50s to wake from a
        // cold start (see PROJECT_STATUS.md) on top of actual upload+parse time.
        xhr.timeout = 120000
        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable) opts?.onProgress?.(Math.round((e.loaded / e.total) * 100))
        }
        xhr.onload = () => {
          if (xhr.status === 401) { handleUnauthorized(); reject(new Error('Not authenticated.')); return }
          if (xhr.status >= 200 && xhr.status < 300) {
            try { resolve(JSON.parse(xhr.responseText)) } catch { reject(new Error('Server returned an unreadable response.')) }
            return
          }
          // 400/409/413/422/500 etc. are application-level responses (validation,
          // duplicate file, file too large...) -- meaningful already, never retried.
          let message = xhr.responseText || `Upload failed (${xhr.status}).`
          try { message = JSON.parse(xhr.responseText).detail || message } catch { /* not JSON, use raw text */ }
          const err: any = new Error(message)
          err.status = xhr.status
          reject(err)
        }
        const retryOrFail = (fallbackMessage: string) => {
          if (retriesLeft > 0) { setTimeout(() => attempt(retriesLeft - 1), 1500) }
          else reject(new Error(fallbackMessage))
        }
        // Network-level failures (connection dropped, DNS, CORS preflight
        // failure...) and timeouts are transient -- worth one automatic retry
        // before bothering the user.
        xhr.onerror = () => retryOrFail('Network error — could not reach the server. Check your connection and try again.')
        xhr.ontimeout = () => retryOrFail('Upload timed out. The server may be waking up from idle (Render free tier) — try again in a moment.')
        const form = new FormData()
        form.append('file', file)
        if (opts?.force) form.append('force', 'true')
        xhr.send(form)
      }
      attempt(1)
    }),

  listBoreholes: (opts?: { unassigned?: boolean }) =>
    request<any[]>(`/api/lab-data${opts?.unassigned ? '?unassigned=true' : ''}`),
  getBorehole: (id: string) => request<any>(`/api/lab-data/${id}`),
  // Step 6 (23 Aug 2026) -- read-only derived interpretation, separate
  // endpoint from getBorehole above so the existing response shape there
  // is completely untouched.
  getBoreholeInterpretation: (id: string) => request<any>(`/api/lab-data/${id}/interpretation`),
  updateBorehole: (id: string, payload: Record<string, any>) =>
    request<any>(`/api/lab-data/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteBorehole: (id: string) => request(`/api/lab-data/${id}`, { method: 'DELETE' }),
  addSoilLayer: (boreholeId: string, payload: Record<string, any>) =>
    request<any>(`/api/lab-data/${boreholeId}/layers`, { method: 'POST', body: JSON.stringify(payload) }),
  updateSoilLayer: (boreholeId: string, layerId: string, payload: Record<string, any>) =>
    request<any>(`/api/lab-data/${boreholeId}/layers/${layerId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteSoilLayer: (boreholeId: string, layerId: string) =>
    request<any>(`/api/lab-data/${boreholeId}/layers/${layerId}`, { method: 'DELETE' }),

  // Projects module (Step 4, 22 Aug 2026)
  listProjects: () => request<any[]>('/api/projects'),
  getProject: (id: string) => request<any>(`/api/projects/${id}`),
  // Step 7 (23 Aug 2026) -- read-only aggregation, separate endpoint from
  // getProject above so that response is untouched.
  getInvestigationDashboard: (id: string) => request<any>(`/api/projects/${id}/investigation-dashboard`),
  createProject: (payload: { name: string; client?: string; location?: string; project_code?: string; description?: string }) =>
    request<any>('/api/projects', { method: 'POST', body: JSON.stringify(payload) }),
  updateProject: (id: string, payload: Partial<{ name: string; client: string; location: string; project_code: string; description: string }>) =>
    request<any>(`/api/projects/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteProject: (id: string) => request<any>(`/api/projects/${id}`, { method: 'DELETE' }),
  linkBoreholeToProject: (projectId: string, boreholeId: string) =>
    request<any>(`/api/projects/${projectId}/boreholes/${boreholeId}`, { method: 'POST' }),
  unlinkBoreholeFromProject: (projectId: string, boreholeId: string) =>
    request<any>(`/api/projects/${projectId}/boreholes/${boreholeId}`, { method: 'DELETE' }),

  login: (username: string, password: string) =>
    request<{ token: string }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),

  logout: () => request<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),

  logoutAllDevices: () => request<{ ok: boolean; token: string }>('/api/auth/logout-all', { method: 'POST' }),

  me: () => request<{ username: string }>('/api/auth/me'),

  changeCredentials: (payload: { current_password: string; owner_pin: string; new_username: string; new_password: string }) =>
    request<{ ok: boolean; token: string }>('/api/auth/change-credentials', { method: 'POST', body: JSON.stringify(payload) }),
}
