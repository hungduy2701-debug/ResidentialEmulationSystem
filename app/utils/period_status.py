from datetime import date, timedelta

from app.constants import (
    PERIOD_STATUS_CLOSED,
    PERIOD_STATUS_OPEN,
    PERIOD_STATUS_REVIEWING,
)
from app.extensions import db
from app.models import EvaluationPeriod


def advance_expired_periods(today: date | None = None) -> int:
    today = today or date.today()
    updated = EvaluationPeriod.query.filter(
        EvaluationPeriod.status == PERIOD_STATUS_OPEN,
        EvaluationPeriod.end_date < today,
    ).update(
        {EvaluationPeriod.status: PERIOD_STATUS_REVIEWING},
        synchronize_session=False,
    )
    closed = EvaluationPeriod.query.filter(
        EvaluationPeriod.status == PERIOD_STATUS_REVIEWING,
        EvaluationPeriod.end_date < today - timedelta(days=10),
    ).update(
        {EvaluationPeriod.status: PERIOD_STATUS_CLOSED},
        synchronize_session=False,
    )
    if updated or closed:
        db.session.commit()
    return updated + closed
