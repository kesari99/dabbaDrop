import { cn } from '@/lib/utils'

export type Tone = 'success' | 'warn' | 'danger' | 'neutral'

const TONES: Record<Tone, string> = {
  success: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300',
  warn: 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300',
  danger: 'bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300',
  neutral: 'bg-muted text-muted-foreground',
}

export function StatusBadge({
  tone,
  children,
  className,
}: {
  tone: Tone
  children: React.ReactNode
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap',
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

export function toolStatusTone(status: string): Tone {
  if (['success', 'issued', 'already_issued', 'recorded', 'already_recorded', 'reused', 'handoff', 'resolved', 'completed'].includes(status))
    return 'success'
  if (['unavailable', 'agent_error', 'llm_call_limit'].includes(status)) return 'danger'
  return 'warn' // not_found, rejected, blocked, pending_*, needs_human, waiting_*, ...
}
