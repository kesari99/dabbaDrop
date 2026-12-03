"""Demo-only operations: reload the starter data and flip the failure switch.

Remove these (and their routes) before anything goes public.
"""

from sqlalchemy.orm import Session

from app.core.faults import faults
from app.database.seed import reset_and_seed, row_counts


def reset_data(db: Session, variant: str) -> dict:
    """Wipe customers/orders/payments/refunds and reload the assignment's starter records."""
    reset_and_seed(db, variant)
    faults.clear()
    return {
        "variant": variant,
        "rows": row_counts(db),
        "payment_lookup_unavailable": faults.payment_lookup_unavailable,
    }


def get_faults() -> dict:
    return {"payment_lookup_unavailable": faults.payment_lookup_unavailable}


def set_faults(payment_lookup_unavailable: bool) -> dict:
    faults.payment_lookup_unavailable = payment_lookup_unavailable
    return get_faults()
