"""Demo-only fault switches, so a reviewer can trigger a failure on demand.

Flip them with POST /api/dev/faults. They reset when the server restarts.
"""


class _Faults:
    # When True, get_payment_details behaves as if the payment data were unavailable.
    payment_lookup_unavailable: bool = False

    def clear(self) -> None:
        self.payment_lookup_unavailable = False


faults = _Faults()
