from datetime import datetime, timezone

from app.extensions import db


class Notification(db.Model):
    """Thông báo cá nhân trong hệ thống."""

    __tablename__ = "notifications"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "evaluation_period_id",
            name="uq_notification_user_period",
        ),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "users.id",
            name="fk_notifications_user_id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )
    evaluation_period_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "evaluation_periods.id",
            name="fk_notifications_period_id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user = db.relationship("User")
    evaluation_period = db.relationship("EvaluationPeriod")

    def __repr__(self) -> str:
        return f"<Notification user={self.user_id} period={self.evaluation_period_id}>"
