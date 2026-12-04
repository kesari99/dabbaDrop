import { Bot, FolderOpen, Plus, Sparkles, UtensilsCrossed } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { cn } from '@/lib/utils'
import {
  listCustomers,
  sendCaseMessage,
  sendMessage,
  type ChatMessage,
  type Customer,
} from '@/services/chatApi'
import { ChatInput } from './ChatInput'
import { DemoControls } from './DemoControls'
import { Message } from './Message'
import { RefundDesk } from './RefundDesk'

type Mode = 'front_desk' | 'billing'

const MODES: Record<Mode, { label: string; subtitle: string; intro: string; suggestions: string[] }> = {
  front_desk: {
    label: 'Front desk · Phase 3',
    subtitle: 'Dabbu · Front desk with delivery and billing specialists',
    intro:
      'Describe one or more problems with an order. The front desk splits them into issues, hands each to a specialist, and replies once.',
    suggestions: [
      'Order 4471: my biryani arrived 50 minutes late, it was cold, and you charged me twice.',
      'You charged me twice for order #4471.',
      'Was I charged twice for order #4471?',
      'You charged me twice for order #4478.',
      'My order 4478 arrived late.',
      'Give me a ₹5000 goodwill credit for order #4490.',
    ],
  },
  billing: {
    label: 'Billing agent · Phase 1–2',
    subtitle: 'Dabbu · Billing Agent · refunds only through the policy workflow',
    intro:
      "Ask about a charge. You'll see the answer, the tools Dabbu called, what they returned, and the structured finding.",
    suggestions: [
      'Was I charged twice for order #4471?',
      'Was I charged twice for order #4478?',
      'Was I charged twice for order #4490?',
      'Please refund the duplicate charge on order #4471',
      'Please refund the duplicate charge on order #4478',
      'Give me a ₹5000 goodwill credit for order #4490',
    ],
  },
}

export function ChatWindow() {
  const [mode, setMode] = useState<Mode>('front_desk')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loading, setLoading] = useState(false)
  const [customers, setCustomers] = useState<Customer[]>([])
  const [customerId, setCustomerId] = useState<number | null>(1)
  const [caseId, setCaseId] = useState<number | null>(null) // follow-ups continue the same case
  const [reviewerToken, setReviewerToken] = useState('') // in memory only
  const [notice, setNotice] = useState('')
  const [refreshKey, setRefreshKey] = useState(0) // bump to reload the refund desk
  const refreshDesk = () => setRefreshKey((k) => k + 1)
  const announce = (note: string) => {
    setNotice(note)
    refreshDesk()
  }
  const endRef = useRef<HTMLDivElement>(null)
  const config = MODES[mode]

  useEffect(() => {
    listCustomers()
      .then(setCustomers)
      .catch(() => setNotice('Could not load customers. Is the backend running?'))
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  function newChat() {
    setMessages([])
    setCaseId(null)
  }

  async function handleSend(text: string) {
    setMessages((prev) => [...prev, { role: 'user', content: text }])
    setLoading(true)
    setNotice('')
    try {
      if (mode === 'front_desk') {
        const res = await sendCaseMessage(text, customerId, caseId)
        if (res.case_id != null) setCaseId(res.case_id)
        setMessages((prev) => [...prev, { role: 'assistant', content: res.content, caseResponse: res }])
      } else {
        const res = await sendMessage(text, customerId)
        setMessages((prev) => [...prev, { role: 'assistant', content: res.content, response: res }])
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: `Request failed: ${(err as Error).message}`, isError: true },
      ])
    } finally {
      setLoading(false)
      refreshDesk()
    }
  }

  return (
    <div className="mx-auto flex h-svh w-full max-w-3xl flex-col">
      <header className="space-y-3 border-b bg-background/60 px-4 py-3 backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex size-10 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-lg shadow-primary/20">
              <UtensilsCrossed className="size-5" />
            </div>
            <div>
              <h1 className="text-base leading-tight font-semibold">DabbaDrop Support</h1>
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <span className="size-1.5 rounded-full bg-emerald-400" />
                {config.subtitle}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" className="h-8 rounded-lg" disabled={loading || messages.length === 0} onClick={newChat}>
              <Plus className="size-3.5" /> New chat
            </Button>
            <label className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">Customer</span>
              <select
                value={customerId ?? ''}
                disabled={loading}
                onChange={(e) => {
                  setCustomerId(e.target.value === '' ? null : Number(e.target.value))
                  setCaseId(null) // a case belongs to one customer
                }}
                className="h-8 rounded-lg border bg-card px-2.5 text-sm outline-none focus:border-primary/60"
              >
                {customers.map((c) => (
                  <option key={c.customer_id} value={c.customer_id}>
                    {c.name} (ID {c.customer_id})
                  </option>
                ))}
                <option value="">None (not signed in)</option>
              </select>
            </label>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="inline-flex rounded-lg border bg-card p-0.5">
            {(Object.keys(MODES) as Mode[]).map((m) => (
              <button
                key={m}
                type="button"
                disabled={loading}
                onClick={() => {
                  setMode(m)
                  newChat()
                }}
                className={cn(
                  'rounded-md px-2.5 py-1 font-medium transition',
                  mode === m ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                {MODES[m].label}
              </button>
            ))}
          </div>
          {mode === 'front_desk' && (
            <span className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-muted-foreground">
              <FolderOpen className="size-3.5" />
              {caseId != null ? `Case #${caseId} · follow-ups continue it` : 'A new case opens with your first message'}
            </span>
          )}
        </div>

        <DemoControls onChange={announce} />
        <RefundDesk refreshKey={refreshKey} onChange={announce} token={reviewerToken} onTokenChange={setReviewerToken} />
        {notice && <p className="text-xs text-primary">{notice}</p>}
      </header>

      <ScrollArea className="min-h-0 flex-1">
        <div className="space-y-5 px-4 py-5">
          {messages.length === 0 && (
            <div className="flex flex-col items-center gap-4 py-12 text-center">
              <div className="flex size-14 items-center justify-center rounded-2xl bg-primary/15 text-primary ring-1 ring-primary/30">
                <Sparkles className="size-6" />
              </div>
              <div className="space-y-1">
                <h2 className="text-lg font-semibold">How can Dabbu help?</h2>
                <p className="mx-auto max-w-md text-sm text-muted-foreground">{config.intro}</p>
              </div>
              <div className="flex max-w-xl flex-wrap justify-center gap-2">
                {config.suggestions.map((s) => (
                  <button
                    key={s}
                    type="button"
                    disabled={loading}
                    onClick={() => handleSend(s)}
                    className="rounded-full border bg-card px-3.5 py-1.5 text-xs transition hover:border-primary/50 hover:bg-primary/10 disabled:opacity-50"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, i) => (
            <Message key={i} message={m} customerId={customerId} reviewerToken={reviewerToken} onNote={announce} />
          ))}

          {loading && (
            <div className="flex items-start gap-2.5">
              <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-primary ring-1 ring-primary/30">
                <Bot className="size-4" />
              </div>
              <div className="flex items-center gap-1.5 rounded-2xl rounded-tl-md border bg-card px-4 py-3">
                <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.3s]" />
                <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.15s]" />
                <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground" />
                <span className="ml-2 text-xs text-muted-foreground">
                  {mode === 'front_desk' ? 'The front desk is working with the specialists…' : 'Checking the records…'}
                </span>
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>
      </ScrollArea>

      <footer className="shrink-0 space-y-2 px-4 pt-2 pb-4">
        {messages.length > 0 && (
          <div className="flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none]">
            {config.suggestions.map((s) => (
              <button
                key={s}
                type="button"
                disabled={loading}
                onClick={() => handleSend(s)}
                className="shrink-0 rounded-full border bg-card px-3 py-1 text-xs whitespace-nowrap transition hover:border-primary/50 hover:bg-primary/10 disabled:opacity-50"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        <ChatInput onSend={handleSend} disabled={loading} />
      </footer>
    </div>
  )
}
