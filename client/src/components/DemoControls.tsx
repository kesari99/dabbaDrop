import { RotateCcw, ZapOff } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  getPaymentOutage,
  resetData,
  setPaymentOutage,
  type ResetVariant,
} from '@/services/chatApi'

// Demo-only: reloads the assignment's starter records and flips the payment-outage switch.
export function DemoControls({ onChange }: { onChange: (note: string) => void }) {
  const [outage, setOutage] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    getPaymentOutage()
      .then((r) => setOutage(r.payment_lookup_unavailable))
      .catch(() => {})
  }, [])

  async function reset(variant: ResetVariant, label: string) {
    setBusy(true)
    try {
      await resetData(variant)
      setOutage(false) // a reset also switches the outage off
      onChange(`Data reset: ${label}.`)
    } catch (e) {
      onChange(`Reset failed: ${(e as Error).message}`)
    } finally {
      setBusy(false)
    }
  }

  async function toggleOutage() {
    setBusy(true)
    try {
      const r = await setPaymentOutage(!outage)
      setOutage(r.payment_lookup_unavailable)
      onChange(`Payment lookup ${r.payment_lookup_unavailable ? 'set to FAIL' : 'working again'}.`)
    } catch (e) {
      onChange(`Could not change the switch: ${(e as Error).message}`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <span className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
        Demo data
      </span>
      <Button size="sm" variant="outline" className="h-7 rounded-full" disabled={busy} onClick={() => reset('seeded', 'two charges on #4471')}>
        <RotateCcw className="size-3" /> 2 charges
      </Button>
      <Button size="sm" variant="outline" className="h-7 rounded-full" disabled={busy} onClick={() => reset('single_charge', 'one charge on #4471')}>
        <RotateCcw className="size-3" /> 1 charge
      </Button>
      <Button size="sm" variant="outline" className="h-7 rounded-full" disabled={busy} onClick={() => reset('daily_limit', 'Harry already has 3 refunds today')}>
        <RotateCcw className="size-3" /> daily limit
      </Button>
      <Button
        size="sm"
        variant={outage ? 'destructive' : 'outline'}
        className="h-7 rounded-full"
        disabled={busy}
        onClick={toggleOutage}
      >
        <ZapOff className="size-3" /> Payment lookup: {outage ? 'FAILING' : 'ok'}
      </Button>
    </div>
  )
}
