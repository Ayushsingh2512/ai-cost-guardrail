"""Transactional alert outbox and single-batch delivery."""

import time

from app.core.config import settings
from app.hosted import mailer, query, rows
from app.services.database import SessionLocal


def queue(db, tenant):
    query(
        db,
        """INSERT INTO alerts(tenant_id,period,threshold)
    SELECT c.tenant_id,c.period,level FROM controls c JOIN tenants t ON t.id=c.tenant_id
    CROSS JOIN LATERAL unnest(c.thresholds) level WHERE c.tenant_id=:tenant
    AND (SELECT coalesce(sum(actual_cost),0) FROM usage_records WHERE tenant_id=:tenant AND status='completed' AND created_at>=c.period)*100 >= t.monthly_budget*level ON CONFLICT DO NOTHING""",
        tenant=tenant,
    )


def deliver():
    with SessionLocal() as db:
        alerts = rows(
            db,
            """SELECT a.*,u.email FROM alerts a JOIN memberships m USING(tenant_id)
        JOIN accounts u ON u.id=m.account_id WHERE NOT sent AND m.role='owner'
        ORDER BY period LIMIT 1 FOR UPDATE OF a SKIP LOCKED""",
        )
        for row in alerts:
            mailer().send(
                row["email"],
                "Budget threshold reached",
                f"Organisation {row['tenant_id']} reached {row['threshold']}% of its monthly budget for {row['period']}.",
            )
            query(
                db,
                "UPDATE alerts SET sent=true WHERE tenant_id=:tenant_id AND period=:period AND threshold=:threshold",
                **row,
            )
            db.commit()


if __name__ == "__main__":
    from app.email_codes import cleanup
    from app.reservation_sweep import run_once

    settings.check()
    while True:
        if settings.reservation_sweep_enabled:
            run_once()
        with SessionLocal() as db:
            cleanup(db)
        deliver()
        time.sleep(30)
