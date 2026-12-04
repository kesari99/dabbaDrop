import { Bot, User } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ChatMessage } from '@/services/chatApi'
import { CasePanel } from './CasePanel'
import { InvestigationPanel } from './InvestigationPanel'

function Avatar({ kind }: { kind: 'bot' | 'user' }) {
  return (
    <div
      className={cn(
        'flex size-8 shrink-0 items-center justify-center rounded-full',
        kind === 'bot' ? 'bg-primary/15 text-primary ring-1 ring-primary/30' : 'bg-muted text-muted-foreground',
      )}
    >
      {kind === 'bot' ? <Bot className="size-4" /> : <User className="size-4" />}
    </div>
  )
}

export function Message({
  message,
  customerId = null,
  reviewerToken = '',
  onNote = () => {},
}: {
  message: ChatMessage
  customerId?: number | null
  reviewerToken?: string
  onNote?: (note: string) => void
}) {
  if (message.role === 'user') {
    return (
      <div className="flex items-end justify-end gap-2.5">
        <div className="max-w-[80%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground shadow-md">
          {message.content}
        </div>
        <Avatar kind="user" />
      </div>
    )
  }

  return (
    <div className="flex items-start gap-2.5">
      <Avatar kind="bot" />
      <div className="min-w-0 max-w-[92%] flex-1">
        <div
          className={cn(
            'w-fit max-w-full rounded-2xl rounded-tl-md border px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap',
            message.isError ? 'border-destructive/30 bg-destructive/10 text-destructive' : 'bg-card',
          )}
        >
          {message.content}
        </div>
        {message.response && <InvestigationPanel response={message.response} />}
        {message.caseResponse && (
          <CasePanel
            response={message.caseResponse}
            customerId={customerId}
            reviewerToken={reviewerToken}
            onNote={onNote}
          />
        )}
      </div>
    </div>
  )
}
