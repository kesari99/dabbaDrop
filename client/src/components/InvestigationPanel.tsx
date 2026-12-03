import { Flag, ListChecks, Quote, ShieldAlert, Wallet, Wrench } from 'lucide-react'
import type { ChatResponse, FindingKind, StoppingReason } from '@/services/chatApi'
import { cn } from '@/lib/utils'
import { StatusBadge, toolStatusTone, type Tone } from './StatusBadge'
import { ToolCall } from './ToolCall'

const FINDING: Record<FindingKind, { label: string; tone: Tone; ring: string }> = {
  duplicate_charge: { label: 'Duplicate charge', tone: 'danger', ring: 'border-red-500/30 bg-red-500/5' },
  no_duplicate: { label: 'No duplicate', tone: 'success', ring: 'border-emerald-500/30 bg-emerald-500/5' },
  inconclusive: { label: 'Inconclusive', tone: 'warn', ring: 'border-amber-500/30 bg-amber-500/5' },
}

const STOPPING: Record<StoppingReason, { tone: Tone; hint: string }> = {
  completed: { tone: 'success', hint: 'Both lookups succeeded and the finding was verified.' },
  needs_more_info: { tone: 'warn', hint: 'Customer ID or order number was missing, so no tool was called.' },
  lookup_failed: { tone: 'warn', hint: 'A lookup returned not found or unavailable, so the amount cannot be verified.' },
  llm_call_limit: { tone: 'danger', hint: 'The agent hit its step budget.' },
  invalid_output: { tone: 'danger', hint: 'The model did not return a valid finding.' },
  verification_failed: { tone: 'danger', hint: "The model's finding contradicted the records the tools returned." },
  agent_error: { tone: 'danger', hint: 'The agent crashed. Check the server log.' },
  refund_issued: { tone: 'success', hint: 'The refund workflow wrote the ledger and returned a transaction reference.' },
  pending_approval: { tone: 'warn', hint: 'Over ₹500 on one ticket. Nothing was written; a person must approve.' },
  pending_review: { tone: 'warn', hint: 'The daily limit would be exceeded. Nothing was written; a person must review.' },
  needs_human: { tone: 'warn', hint: 'This remedy is not automatic. It was logged for a person; nothing was refunded.' },
  refund_declined: { tone: 'warn', hint: 'The workflow refused or found nothing owed. Nothing was refunded.' },
}

function Section({
  title,
  icon: Icon,
  children,
}: {
  title: string
  icon: typeof Flag
  children: React.ReactNode
}) {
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

export function InvestigationPanel({ response }: { response: ChatResponse }) {
  const { finding, trace, stopping_reason } = response
  const kind = FINDING[finding.finding]
  const stop = STOPPING[stopping_reason]
  const unknownAmount = finding.extra_charge_inr === null

  return (
    <div className="mt-3 space-y-5 rounded-xl border bg-card/60 p-4 text-sm shadow-sm backdrop-blur">
      <Section title="Finding" icon={Quote}>
        <div className={cn('flex flex-wrap items-center justify-between gap-4 rounded-lg border p-3', kind.ring)}>
          <div className="space-y-1.5">
            <StatusBadge tone={kind.tone} className="px-2.5 py-1 text-sm">
              {kind.label}
            </StatusBadge>
            <p className="text-xs text-muted-foreground">
              Order{' '}
              <span className="font-mono text-foreground">{finding.order_id ?? '—'}</span>
            </p>
          </div>
          <div className="text-right">
            <p className="text-[11px] tracking-wider text-muted-foreground uppercase">Extra charge</p>
            {unknownAmount ? (
              <p className="text-base text-muted-foreground italic">unknown (not ₹0)</p>
            ) : (
              <p className="font-mono text-2xl font-semibold">₹{finding.extra_charge_inr}</p>
            )}
          </div>
        </div>
      </Section>

      <Section title="Evidence" icon={ListChecks}>
        {finding.evidence_refs.length === 0 ? (
          <p className="text-muted-foreground">No records cited.</p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {finding.evidence_refs.map((ref) => (
              <code key={ref} className="rounded-md border bg-background px-2 py-0.5 text-xs">
                {ref}
              </code>
            ))}
          </div>
        )}
      </Section>

      {(response.refunds?.length ?? 0) > 0 && (
        <Section title="Refund workflow" icon={Wallet}>
          <ul className="space-y-1.5">
            {response.refunds!.map((r, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2 text-xs">
                <StatusBadge tone={toolStatusTone(r.status)}>{r.status}</StatusBadge>
                {r.amount_inr != null && <span className="font-mono">₹{r.amount_inr}</span>}
                {r.refunds?.map((x) => (
                  <code key={x.txn_ref} className="rounded-md border bg-background px-2 py-0.5">
                    {x.rule} {x.txn_ref}
                  </code>
                ))}
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title={`Tool calls (${trace.length})`} icon={Wrench}>
        {trace.length === 0 ? (
          <p className="text-muted-foreground">No tools were called.</p>
        ) : (
          <ol className="space-y-2">
            {trace.map((call, i) => (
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
          <StatusBadge tone={stop.tone}>{stopping_reason}</StatusBadge>
          <span className="text-xs text-muted-foreground">{stop.hint}</span>
        </div>
        {response.error && (
          <p className="rounded-md border border-red-500/30 bg-red-500/10 p-2 font-mono text-xs break-words text-red-700 dark:text-red-300">
            {response.error}
          </p>
        )}
      </Section>

      <details className="text-xs">
        <summary className="cursor-pointer text-muted-foreground select-none hover:text-foreground">
          Raw JSON response
        </summary>
        <pre className="mt-2 max-h-72 overflow-auto rounded-lg border bg-background p-3 font-mono">
          {JSON.stringify(response, null, 2)}
        </pre>
      </details>
    </div>
  )
}
