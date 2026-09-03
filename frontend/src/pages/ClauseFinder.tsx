import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { FileSearch } from 'lucide-react'
import { api } from '../api/client'

interface CodeDoc {
  id: string; filename: string; code_designation?: string | null; status: string
}

export default function ClauseFinder() {
  const [codeName, setCodeName] = useState('IS 2911')
  const [topic, setTopic] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<any>(null)

  // Step 8 (23 Aug 2026): a picker over the actual indexed IS/IRC documents,
  // so search can be scoped to ONE specific code instead of relying on
  // free-text code_name + category-wide search. "All IS/IRC codes" (empty
  // selection) keeps the original behavior.
  const [codeDocs, setCodeDocs] = useState<CodeDoc[]>([])
  const [documentId, setDocumentId] = useState('')

  useEffect(() => {
    Promise.all([api.listDocuments('IS Codes'), api.listDocuments('IRC Codes')])
      .then(([is, irc]) => setCodeDocs([...is, ...irc].filter((d) => d.status === 'indexed')))
      .catch(() => {})
  }, [])

  async function find(e: React.FormEvent) {
    e.preventDefault()
    if (!topic.trim()) return
    setLoading(true)
    setResult(null)
    // Step 18 (30 Aug 2026) hardening: this had try/finally with no catch --
    // a failed request silently left `result` as null, indistinguishable
    // from a genuine "clause not found." Now shown as an explicit error.
    try {
      setResult(await api.findClause(codeName, topic, documentId || undefined))
    } catch (e: any) {
      setResult({ found: false, message: e?.message || "Couldn't reach the server. Please try again." })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="p-6 md:p-8 max-w-2xl">
      <h1 className="font-display text-xl font-semibold text-slate-50 mb-1 flex items-center gap-2">
        <FileSearch size={20} className="text-violet-400" /> Clause Finder
      </h1>
      <p className="text-sm text-slate-400 mb-6">Never invents a clause number — only returns what's actually in your uploaded code.</p>

      <form onSubmit={find} className="glass p-5 space-y-3 mb-6">
        <div>
          <label className="text-xs text-slate-400 mb-1 block">Search within</label>
          <select className="gm-input w-full" value={documentId} onChange={(e) => setDocumentId(e.target.value)}>
            <option value="">All IS/IRC codes</option>
            {codeDocs.map((d) => (
              <option key={d.id} value={d.id}>{d.code_designation || d.filename}</option>
            ))}
          </select>
          {codeDocs.length === 0 && (
            <p className="text-[11px] text-slate-500 mt-1">No IS/IRC codes indexed yet — upload one under IS Codes or IRC Codes to enable this.</p>
          )}
        </div>
        <div>
          <label className="text-xs text-slate-400 mb-1 block">Code name</label>
          <input className="gm-input w-full" value={codeName} onChange={(e) => setCodeName(e.target.value)} placeholder="e.g. IS 2911" />
        </div>
        <div>
          <label className="text-xs text-slate-400 mb-1 block">Topic</label>
          <input className="gm-input w-full" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. negative skin friction" />
        </div>
        <button className="gm-btn-primary" disabled={loading}>{loading ? 'Searching...' : 'Find clause'}</button>
      </form>

      {result && (
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="glass p-5">
          {!result.found ? (
            <p className="text-sm text-rose-400">{result.message}</p>
          ) : (
            <>
              <div className="gm-prose whitespace-pre-wrap">{result.explanation}</div>
              {/* Audit-B4 fix (31 Aug 2026): result.unverified_clause_citations
                  comes from app/services/citation_verification.py -- clause
                  numbers the answer above cites that couldn't be traced back
                  to the actual retrieved text. Shown as a distinct warning
                  rather than silently trusting the page's own "never invents
                  a clause number" claim (previously just a prompt instruction,
                  not something the UI could ever have actually confirmed). */}
              {result.unverified_clause_citations?.length > 0 && (
                <div className="mt-3 px-3 py-2 rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-200 text-[12px]">
                  Couldn't confirm clause {result.unverified_clause_citations.join(', ')} against the retrieved text above -- double-check this against the source document before relying on it.
                </div>
              )}
              <div className="mt-3 border-t border-white/[0.06] pt-3 space-y-1">
                {result.sources.map((s: any, i: number) => (
                  <div key={i} className="text-xs text-slate-500">{s.code_designation || s.filename} {s.page_number ? `· page ${s.page_number}` : ''} {s.clause_number ? `· clause ${s.clause_number}` : ''}</div>
                ))}
              </div>
            </>
          )}
        </motion.div>
      )}
    </div>
  )
}
