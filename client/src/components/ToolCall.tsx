import { cn } from '@/lib/utils'
import type { RefundResult, ToolTrace } from '@/services/chatApi'
import { StatusBadge, toolStatusTone } from './StatusBadge'

type PaymentRow = {
  payment_id: number
  kind: string
  amount_inr: number
  ref_payment_id: number | null
}

export const AGENT_LABEL: Record<string, string> = {
  front_desk: 'Front desk',
  delivery_specialist: 'Delivery specialist',
  billing_specialist: 'Billing specialist',
  billing_agent: 'Billing agent',
  refund_workflow: 'Refund workflow',
  human_reviewer: 'Human reviewer',
  system: 'System',
}

export const AGENT_COLOR: Record<string, string> = {
  front_desk: 'bg-sky-500/15 text-sky-300 ring-sky-500/30',
  delivery_specialist: 'bg-violet-500/15 text-violet-300 ring-violet-500/30',
  billing_specialist: 'bg-amber-500/15 text-amber-300 ring-amber-500/30',
}

const SPECIALISTS = new Set(['delivery_specialist', 'billing_specialist'])

const inr = (n: unknown) => (typeof n === 'number' ? `₹${n}` : '—')

const time = (iso: unknown) =>
  typeof iso === 'string'
    ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : '—'

export function AgentChip({ agent }: { agent: string }) {
  return (
    <span
      className={cn(
        'rounded-full px-2 py-0.5 text-[11px] font-medium ring-1',
        AGENT_COLOR[agent] ?? 'bg-muted text-muted-foreground ring-border',
      )}
    >
      {AGENT_LABEL[agent] ?? agent}
    </span>
  )
}

function KeyValues({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="font-mono">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

function PaymentsTable({ payments }: { payments: PaymentRow[] }) {
  if (payments.length === 0) {
    return <p className="text-muted-foreground">Lookup worked: no payment records for this order.</p>
  }
  return (
    <table className="w-full text-left text-xs">
      <thead className="text-muted-foreground">
        <tr>
          <th className="py-1 pr-3 font-medium">Payment</th>
          <th className="py-1 pr-3 font-medium">Kind</th>
          <th className="py-1 pr-3 font-medium">Amount</th>
          <th className="py-1 font-medium">Reverses</th>
        </tr>
      </thead>
      <tbody className="font-mono">
        {payments.map((p) => (
          <tr key={p.payment_id} className="border-t">
            <td className="py-1 pr-3">payment:{p.payment_id}</td>
            <td className="py-1 pr-3">{p.kind}</td>
            <td className="py-1 pr-3">{inr(p.amount_inr)}</td>
            <td className="py-1">{p.ref_payment_id ?? '—'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function RefundView({ call }: { call: ToolTrace }) {
  const r = call.result as RefundResult & { message?: string; rules?: string[] }
  const refunds = r.refunds ?? []
  return (
    <div className="space-y-1.5 text-xs">
      <p>{r.customer_reply ?? r.message}</p>
      {r.rules && r.rules.length > 0 && (
        <p className="text-muted-foreground">rules on the ticket: {r.rules.join(' + ')}</p>
      )}
      {refunds.length > 0 && (
        <ul className="font-mono">
          {refunds.map((x) => (
            <li key={x.txn_ref}>
              {x.rule} · {inr(x.amount_inr)} · {x.txn_ref}
            </li>
          ))}
        </ul>
      )}
      {r.request_id != null && <p className="text-muted-foreground">refund request #{r.request_id}</p>}
    </div>
  )
}

function ResultView({ call }: { call: ToolTrace }) {
  const { result, tool_name: tool } = call

  if (tool === 'submit_refund_request' || tool === 'submit_case_refund') return <RefundView call={call} />

  if (SPECIALISTS.has(tool)) {
    // A handoff: the specialist's summary, or why the front desk's handoff was refused.
    return (
      <p className={cn('text-xs', call.status === 'handoff' ? '' : 'text-muted-foreground')}>
        {String(result.result ?? result.message ?? 'No summary returned.').replace(/\*\*|__|`/g, '')}
      </p>
    )
  }

  if (tool === 'record_food_quality_report' && ['already_recorded', 'reused'].includes(call.status)) {
    const from = result.reused_from ? ` (from ${String(result.reused_from)})` : ''
    return (
      <p className="text-xs">
        Report already on record{from}
        {result.report ? `: "${String(result.report)}"` : ''} · recommends {String(result.recommendation)}
      </p>
    )
  }

  if (!['success', 'recorded'].includes(call.status)) {
    return <p className="text-muted-foreground">{String(result.message ?? 'No details returned.')}</p>
  }

  switch (tool) {
    case 'get_payment_details':
      return <PaymentsTable payments={(result.payments as PaymentRow[]) ?? []} />

    case 'record_issues': {
      const issues = (result.issues as { issue_id: string; type: string; owner: string }[]) ?? []
      return (
        <ul className="space-y-0.5 text-xs">
          <li className="text-muted-foreground">case #{String(result.case_id)} · order:{String(result.order_id)}</li>
          {issues.map((i) => (
            <li key={i.issue_id} className="font-mono">
              {i.issue_id} · {i.type} → {AGENT_LABEL[i.owner] ?? i.owner}
            </li>
          ))}
        </ul>
      )
    }

    case 'get_delivery_record':
      return (
        <KeyValues
          rows={[
            ['Order', `order:${String(result.order_id)}`],
            ['Promised', time(result.promised_at)],
            ['Delivered', time(result.delivered_at)],
            ['Minutes late', String(result.minutes_late)],
            ['Over 30 min', result.late_over_30_min ? 'yes (R2)' : 'no'],
          ]}
        />
      )

    case 'record_food_quality_report':
      return <p className="text-xs">Report recorded on {String(result.issue_id)} · recommends {String(result.recommendation)}</p>

    case 'get_billing_record': {
      const prior = (result.prior_refunds as { rule: string; amount_inr: number; txn_ref: string }[]) ?? []
      return (
        <div className="space-y-2">
          <PaymentsTable payments={(result.payments as PaymentRow[]) ?? []} />
          <KeyValues
            rows={[
              ['Order total', inr(result.order_total_inr)],
              ['Extra charge', inr(result.extra_charge_inr)],
              ['Prior refunds', prior.length ? prior.map((p) => `${p.rule} ${inr(p.amount_inr)}`).join(', ') : 'none'],
            ]}
          />
        </div>
      )
    }

    case 'get_order_details':
      return (
        <KeyValues
          rows={[
            ['Order', `order:${String(result.order_id)}`],
            ['Total', inr(result.total_inr)],
            ['Promised', time(result.promised_at)],
            ['Delivered', time(result.delivered_at)],
            ['Note', result.note ? String(result.note) : '—'],
          ]}
        />
      )

    default:
      return (
        <pre className="overflow-x-auto font-mono text-xs text-muted-foreground">
          {JSON.stringify(result, null, 2)}
        </pre>
      )
  }
}

export function ToolCall({ call, step }: { call: ToolTrace; step: number }) {
  const args = Object.entries(call.args)
    .map(([k, v]) => `${k}=${typeof v === 'object' ? JSON.stringify(v) : String(v)}`)
    .join(', ')
  const tone = toolStatusTone(call.status)

  return (
    <li
      className={cn(
        'rounded-lg border border-l-4 bg-background/80 p-3',
        tone === 'success' ? 'border-l-emerald-500' : tone === 'danger' ? 'border-l-red-500' : 'border-l-amber-500',
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex size-5 items-center justify-center rounded-full bg-muted text-xs font-medium text-muted-foreground">
          {step}
        </span>
        {call.agent && <AgentChip agent={call.agent} />}
        <code className="text-xs font-semibold">
          {SPECIALISTS.has(call.tool_name) ? `→ ${AGENT_LABEL[call.tool_name]}` : call.tool_name}
        </code>
        <StatusBadge tone={tone}>{call.status}</StatusBadge>
      </div>
      <p className="mt-1 font-mono text-xs break-words text-muted-foreground">({args})</p>
      <div className="mt-2 text-sm">
        <ResultView call={call} />
      </div>
    </li>
  )
}
