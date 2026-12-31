from datetime import date

from app.constants import PERIOD_STATUS_OPEN
from app.extensions import db
from app.models import EvaluationPeriod, Notification, ResidentialArea, Role, User


def notify_representatives_of_open_periods(today: date | None = None) -> int:
    today = today or date.today()
    periods = EvaluationPeriod.query.filter(
        EvaluationPeriod.status == PERIOD_STATUS_OPEN,
        EvaluationPeriod.start_date <= today,
        EvaluationPeriod.end_date >= today,
    ).all()
    if not periods:
        return 0

    representatives = (
        User.query.join(Role)
        .join(ResidentialArea)
        .filter(
            Role.code == "area_representative",
            User.is_active.is_(True),
            ResidentialArea.is_active.is_(True),
        )
        .all()
    )
    if not representatives:
        return 0

    existing_pairs = set(
        Notification.query.filter(
            Notification.evaluation_period_id.in_(
                [period.id for period in periods]
            )
        )
        .with_entities(
            Notification.user_id,
            Notification.evaluation_period_id,
        )
        .all()
    )
    notifications = []
    for period in periods:
        message = (
            f"Đợt nhận hồ sơ từ {period.start_date.strftime('%d/%m/%Y')} "
            f"đến {period.end_date.strftime('%d/%m/%Y')}."
        )
        notifications.extend(
            Notification(
                user_id=representative.id,
                evaluation_period_id=period.id,
                title=f"Đợt bình xét mới: {period.name}",
                message=message,
            )
            for representative in representatives
            if (representative.id, period.id) not in existing_pairs
        )

    if notifications:
        db.session.add_all(notifications)
        db.session.commit()
    return len(notifications)
