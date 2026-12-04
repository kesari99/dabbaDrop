import { ArrowRight, Flag, History, ListChecks, ShieldAlert, Wallet, Workflow, Wrench } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import {
  getCaseRecord,
  takeOwnership,
  type CaseChatResponse,
  type CaseEvent,
  type CaseIssue,
  type CaseStoppingReason,
} from '@/services/chatApi'
import { StatusBadge, toolStatusTone, type Tone } from './StatusBadge'
import { AGENT_LABEL, AgentChip, ToolCall } from './ToolCall'

const ISSUE_LABEL: Record<string, string> = {
  duplicate_charge: 'Duplicate charge',
  late_delivery: 'Late delivery',
  cold_food: 'Cold food',
  other: 'Other request',
}

const STOPPING: Record<CaseStoppingReason, { tone: Tone; hint: string }> = {
  completed: { tone: 'success', hint: 'Every issue has an outcome or a named owner.' },
  needs_more_info: { tone: 'warn', hint: 'The front desk asked the customer for more information.' },
  waiting_human: { tone: 'warn', hint: 'At least one issue is waiting for the human reviewer.' },
  llm_call_limit: { tone: 'danger', hint: 'The agents hit their step budget; open issues went to a person.' },
  agent_error: { tone: 'danger', hint: 'The model failed; open issues went to a person.' },
}

const SPECIALISTS = new Set(['delivery_specialist', 'billing_specialist'])
const inr = (n: number) => `₹${n}`

function Section({ title, icon: Icon, children }: { title: string; icon: typeof Flag; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h4 className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
        <Icon className="size-3.5" />
        {title}
      </h4>
      {children}
    </section>
  )
}

function findingSummary(issue: CaseIssue): string | null {
  const f = issue.finding ?? {}
  if (issue.type === 'late_delivery' && 'minutes_late' in f) {
    const m = Number(f.minutes_late)
    return m <= 0 ? `delivered on time (${-m} min early)` : `${m} min late${f.late_over_30_min ? ' (over 30 min)' : ''}`
  }
  if (issue.type === 'cold_food') {
    return issue.customer_report ? `customer said: "${issue.customer_report}"` : 'no cold-food report recorded'
  }
  if (issue.type === 'duplicate_charge' && 'extra_charge_inr' in f) {
    return `${String(f.charges)} charges, extra ${inr(Number(f.extra_charge_inr))}`
  }
  return null
}

function IssueCard({
  issue,
  caseId,
  reviewerToken,
  onOwned,
  onNote,
}: {
  issue: CaseIssue
  caseId: number
  reviewerToken: string
  onOwned: (issue: CaseIssue) => void
  onNote: (note: string) => void
}) {
  const [busy, setBusy] = useState(false)
  const summary = findingSummary(issue)
  const canTake = issue.status === 'needs_human' && !issue.owner

  async function take() {
    setBusy(true)
    try {
      const updated = await takeOwnership(caseId, issue.issue_id, reviewerToken)
      const mine = updated.issues.find((i) => i.issue_id === issue.issue_id)
      if (mine) onOwned(mine)
      onNote(`Reviewer took ownership of ${issue.issue_id} on case #${caseId}.`)
    } catch (e) {
      onNote(`Take ownership failed: ${(e as Error).message}`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className="space-y-1.5 rounded-lg border bg-background/80 p-3 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono font-semibold">{issue.issue_id}</span>
        <span className="font-medium">{ISSUE_LABEL[issue.type] ?? issue.type}</span>
        <StatusBadge tone={toolStatusTone(issue.status)}>{issue.status}</StatusBadge>
        {issue.assigned_to && <AgentChip agent={issue.assigned_to} />}
        {issue.recommendation && issue.recommendation !== 'none' && (
          <StatusBadge tone="neutral">recommends {issue.recommendation}</StatusBadge>
        )}
        {issue.owner && <StatusBadge tone="neutral">owner: {issue.owner}</StatusBadge>}
      </div>
      {issue.customer_text && <p className="text-muted-foreground">“{issue.customer_text}”</p>}
      {summary && <p>{summary}</p>}
      {issue.evidence_refs.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {issue.evidence_refs.map((ref) => (
            <code key={ref} className="rounded border bg-card px-1.5 py-0.5">
              {ref}
            </code>
          ))}
        </div>
      )}
      {issue.outcome && <p className="text-muted-foreground">Outcome: {issue.outcome}</p>}
      {canTake && (
        <Button size="sm" variant="outline" className="h-7" disabled={busy || !reviewerToken} onClick={take}
          title={reviewerToken ? '' : 'Enter the reviewer token in the Refund desk first'}>
          Take ownership (reviewer)
        </Button>
      )}
    </li>
  )
}

function Timeline({ events }: { events: CaseEvent[] }) {
  return (
    <ol className="space-y-1 text-xs">
      {events.map((e) => {
        const p = e.payload as Record<string, unknown>
        const issues = Array.isArray(p.issues) ? (p.issues as { issue_id: string }[]).map((i) => i.issue_id).join(', ') : ''
        const detail =
          e.event_type === 'handoff'
            ? `→ ${AGENT_LABEL[String(p.next_owner)] ?? p.next_owner}: ${issues} (${String(p.action_status)})`
            : e.event_type === 'handoff_returned'
              ? `returned ${issues} to the front desk`
              : e.event_type === 'refund_result'
                ? `${String(p.status)}${Array.isArray(p.refunds) ? ' · ' + (p.refunds as { txn_ref: string }[]).map((r) => r.txn_ref).join(', ') : ''}`
                : e.event_type === 'customer_message'
                  ? `“${String(p.text)}”`
                  : e.event_type === 'customer_reply'
                    ? 'reply sent'
                    : ''
        return (
          <li key={e.event_id} className="flex flex-wrap items-center gap-2">
            <span className="w-10 shrink-0 font-mono text-muted-foreground">#{e.event_id}</span>
            <AgentChip agent={e.agent} />
            <code>{e.event_type}</code>
            <span className="text-muted-foreground">{detail}</span>
          </li>
        )
      })}
    </ol>
  )
}

export function CasePanel({
  response,
  customerId,
  reviewerToken,
  onNote,
}: {
  response: CaseChatResponse
  customerId: number | null
  reviewerToken: string
  onNote: (note: string) => void
}) {
  const [issues, setIssues] = useState<CaseIssue[]>(response.case?.issues ?? [])
  const [events, setEvents] = useState<CaseEvent[] | null>(null)
  const [loadingHistory, setLoadingHistory] = useState(false)
  const stop = STOPPING[response.stopping_reason]
  const kase = response.case
  const handoffs = response.trace.filter((t) => SPECIALISTS.has(t.tool_name))
  const pending = response.refund_requests.filter((r) => r.status.startsWith('pending') && r.total_inr > 0)
  const total = response.refunds.reduce((sum, r) => sum + r.amount_inr, 0)

  async function loadHistory() {
    if (!kase || customerId == null) return
    setLoadingHistory(true)
    try {
      setEvents((await getCaseRecord(kase.case_id, customerId)).events)
    } catch (e) {
      onNote(`Could not load the case history: ${(e as Error).message}`)
    } finally {
      setLoadingHistory(false)
    }
  }

  return (
    <div className="mt-3 space-y-5 rounded-xl border bg-card/60 p-4 text-sm shadow-sm backdrop-blur">
      {kase && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">Case #{kase.case_id}</span>
          {kase.order_id != null && <code className="rounded border bg-background px-1.5 py-0.5 text-xs">order:{kase.order_id}</code>}
          <StatusBadge tone={toolStatusTone(kase.status)}>{kase.status}</StatusBadge>
        </div>
      )}

      {issues.length > 0 && kase && (
        <Section title={`Issues (${issues.length})`} icon={ListChecks}>
          <ul className="space-y-2">
            {issues.map((issue) => (
              <IssueCard
                key={issue.issue_id}
                issue={issue}
                caseId={kase.case_id}
                reviewerToken={reviewerToken}
                onNote={onNote}
                onOwned={(updated) => setIssues((prev) => prev.map((i) => (i.issue_id === updated.issue_id ? updated : i)))}
              />
            ))}
          </ul>
        </Section>
      )}

      {handoffs.length > 0 && (
        <Section title={`Handoffs (${handoffs.length})`} icon={Workflow}>
          <ul className="space-y-1.5 text-xs">
            {handoffs.map((h, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2">
                <AgentChip agent="front_desk" />
                <ArrowRight className="size-3.5 text-muted-foreground" />
                <AgentChip agent={h.tool_name} />
                <code>{((h.args.issue_ids as string[]) ?? []).join(', ')}</code>
                <StatusBadge tone={toolStatusTone(h.status)}>{h.status}</StatusBadge>
                {h.status !== 'handoff' && <span className="text-muted-foreground">{String(h.result.message ?? '')}</span>}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {(response.refunds.length > 0 || pending.length > 0) && (
        <Section title="Refunds" icon={Wallet}>
          <ul className="space-y-1 font-mono text-xs">
            {response.refunds.map((r) => (
              <li key={r.refund_id}>
                {r.rule} · {inr(r.amount_inr)} · {r.txn_ref}
              </li>
            ))}
            {response.refunds.length > 1 && <li className="text-muted-foreground">total {inr(total)}</li>}
            {pending.map((r) => (
              <li key={r.request_id} className="text-amber-300">
                request #{r.request_id} · {inr(r.total_inr)} · {r.status}
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title={`Tool calls (${response.trace.length})`} icon={Wrench}>
        {response.trace.length === 0 ? (
          <p className="text-muted-foreground">No tools were called.</p>
        ) : (
          <ol className="space-y-2">
            {response.trace.map((call, i) => (
              <ToolCall key={i} call={call} step={i + 1} />
            ))}
          </ol>
        )}
      </Section>

      {response.policy_override_attempt && (
        <p className="flex items-center gap-2 rounded-md border border-amber-500/30 bg-amber-500/10 p-2 text-xs text-amber-700 dark:text-amber-300">
          <ShieldAlert className="size-4 shrink-0" />
          This message tried to change policy. It was ignored: the workflow decides every amount and limit.
        </p>
      )}

      <Section title="Stopping reason" icon={Flag}>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={stop.tone}>{response.stopping_reason}</StatusBadge>
          <span className="text-xs text-muted-foreground">{stop.hint}</span>
        </div>
        {response.error && (
          <p className="rounded-md border border-red-500/30 bg-red-500/10 p-2 font-mono text-xs break-words text-red-700 dark:text-red-300">
            {response.error}
          </p>
        )}
      </Section>

      {kase && (
        <Section title="Case history" icon={History}>
          {events ? (
            <Timeline events={events} />
          ) : (
            <Button size="sm" variant="outline" className="h-7" disabled={loadingHistory} onClick={loadHistory}>
              {loadingHistory ? 'Loading…' : 'Show case history'}
            </Button>
          )}
        </Section>
      )}

      <details className="text-xs">
        <summary className={cn('cursor-pointer text-muted-foreground select-none hover:text-foreground')}>
          Raw JSON response
        </summary>
        <pre className="mt-2 max-h-72 overflow-auto rounded-lg border bg-background p-3 font-mono">
          {JSON.stringify(response, null, 2)}
        </pre>
      </details>
    </div>
  )
}
