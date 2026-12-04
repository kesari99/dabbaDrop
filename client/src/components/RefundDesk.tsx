import { Check, ChevronDown, Wallet, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  decideRequest,
  listLedger,
  listRefundRequests,
  type LedgerEntry,
  type RefundRequestRow,
} from '@/services/chatApi'
import { StatusBadge, toolStatusTone } from './StatusBadge'

// Demo-only view of the ledger and the human approval step.
export function RefundDesk({
  refreshKey,
  onChange,
  token,
  onTokenChange,
}: {
  refreshKey: number
  onChange: (note: string) => void
  token: string // reviewer token, kept in memory only (shared with case ownership)
  onTokenChange: (token: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [ledger, setLedger] = useState<LedgerEntry[]>([])
  const [requests, setRequests] = useState<RefundRequestRow[]>([])
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    Promise.all([listLedger(), listRefundRequests()])
      .then(([l, r]) => {
        setLedger(l)
        setRequests(r)
      })
      .catch(() => {})
  }, [])

  useEffect(load, [load, refreshKey])

  async function decide(id: number, decision: 'approve' | 'reject', total: number) {
    setBusy(true)
    try {
      const res = await decideRequest(id, decision, total, token)
      onChange(`Request #${id} ${decision === 'approve' ? 'approved' : 'rejected'}: ${res.customer_reply}`)
    } catch (e) {
      onChange(`Decision failed: ${(e as Error).message}`)
    } finally {
      setBusy(false)
      load()
    }
  }

  const waiting = requests.filter((r) => r.status === 'pending_approval').length

  return (
    <div className="text-xs">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase hover:text-foreground"
      >
        <Wallet className="size-3.5" />
        Refund desk
        <span className="rounded-full bg-muted px-2 py-0.5 font-medium normal-case tracking-normal">
          {ledger.length} refund {ledger.length === 1 ? 'entry' : 'entries'}
          {waiting > 0 && ` · ${waiting} awaiting approval`}
        </span>
        <ChevronDown className={`size-3.5 transition ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div className="mt-2 grid max-h-56 gap-3 overflow-y-auto rounded-lg border bg-card/60 p-3 sm:grid-cols-2">
          <section className="space-y-1.5">
            <h4 className="font-semibold">Refund requests</h4>
            <input
              type="password"
              value={token}
              onChange={(e) => onTokenChange(e.target.value)}
              placeholder="Reviewer token (approve, reject, take ownership)"
              autoComplete="off"
              className="h-7 w-full rounded-md border bg-background px-2 text-xs outline-none focus:border-primary/60"
            />
            {requests.length === 0 && <p className="text-muted-foreground">None yet.</p>}
            {requests.map((r) => (
              <div key={r.request_id} className="space-y-1 rounded-md border p-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono">#{r.request_id}</span>
                  <span className="font-mono">order {r.order_id}</span>
                  <span className="font-mono">₹{r.total_inr}</span>
                  <StatusBadge tone={r.status === 'executed' ? 'success' : toolStatusTone(r.status)}>
                    {r.status}
                  </StatusBadge>
                </div>
                {r.status === 'pending_approval' && (
                  <div className="flex gap-2">
                    <Button size="sm" className="h-7" disabled={busy} onClick={() => decide(r.request_id, 'approve', r.total_inr)}>
                      <Check className="size-3" /> Approve
                    </Button>
                    <Button size="sm" variant="outline" className="h-7" disabled={busy} onClick={() => decide(r.request_id, 'reject', r.total_inr)}>
                      <X className="size-3" /> Reject
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </section>
          <section className="space-y-1.5">
            <h4 className="font-semibold">Ledger (money that moved)</h4>
            {ledger.length === 0 && <p className="text-muted-foreground">No refund entries.</p>}
            {ledger.map((e) => (
              <div key={e.refund_id} className="rounded-md border p-2 font-mono">
                order {e.order_id} · {e.rule} · ₹{e.amount_inr}
                <br />
                <span className="text-muted-foreground">{e.txn_ref}</span>
              </div>
            ))}
          </section>
        </div>
      )}
    </div>
  )
}
