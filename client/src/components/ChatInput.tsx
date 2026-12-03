import { SendHorizontal } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'

type Props = {
  onSend: (text: string) => void
  disabled?: boolean
}

export function ChatInput({ onSend, disabled }: Props) {
  const [text, setText] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  // The box is disabled while Dabbu is thinking, which drops focus: take it back.
  useEffect(() => {
    if (!disabled) inputRef.current?.focus()
  }, [disabled])

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const trimmed = text.trim()
    if (!trimmed || disabled) return
    onSend(trimmed)
    setText('')
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-center gap-2 rounded-full border bg-card/80 p-1.5 pl-4 shadow-lg shadow-black/20 backdrop-blur focus-within:border-primary/60 focus-within:ring-2 focus-within:ring-primary/20"
    >
      <input
        ref={inputRef}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Ask Dabbu, e.g. Was I charged twice for order #4471?"
        disabled={disabled}
        className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground disabled:opacity-60"
      />
      <Button
        type="submit"
        size="icon"
        className="size-9 shrink-0 rounded-full"
        disabled={disabled || !text.trim()}
        aria-label="Send"
      >
        <SendHorizontal className="size-4" />
      </Button>
    </form>
  )
}
