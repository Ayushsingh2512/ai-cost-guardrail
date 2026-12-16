"""Recover expired reservations in bounded, tenant-locked transactions."""

import json
from datetime import timedelta

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.database import SessionLocal
from app.services.models import Tenant, UsageRecord
from app.services.usage import usage_service


def sweep(db: Session, age: timedelta, batch_size: int) -> dict[str, int]:
    expired = (UsageRecord.status == "reserved") & (
        func.coalesce(UsageRecord.dispatched_at, UsageRecord.created_at)
        < func.timezone("UTC", func.now()) - age
    )
    outcomes = {"released": 0, "estimated": 0}
    for _ in range(batch_size):
        tenant_id = db.scalar(
            select(Tenant.id)
            .where(exists().where(UsageRecord.tenant_id == Tenant.id, expired))
            .order_by(Tenant.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if tenant_id is None:
            db.rollback()
            break
        # Read again after locking. A request may have committed since selection.
        usage = db.scalar(
            select(UsageRecord)
            .where(UsageRecord.tenant_id == tenant_id, expired)
            .order_by(UsageRecord.created_at, UsageRecord.id)
            .limit(1)
        )
        if usage is None:
            db.rollback()
            continue
        if usage.reconciliation_reason == "undispatched":
            usage_service.settle_failure(db, usage, reason="expired_undispatched")
            outcome = "released"
        else:
            reason = usage.reconciliation_reason or "expired_uncertain"
            usage_service.settle_success(
                db, usage, usage.reserved_cost, 0, 0, 0, 0, reason=reason
            )
            outcome = "estimated"
        db.commit()
        outcomes[outcome] += 1
    return outcomes


def run_once() -> dict[str, int]:
    with SessionLocal() as db:
        return sweep(
            db,
            timedelta(seconds=settings.reservation_timeout_seconds),
            settings.reservation_sweep_batch_size,
        )


if __name__ == "__main__":
    print(json.dumps(run_once()))
