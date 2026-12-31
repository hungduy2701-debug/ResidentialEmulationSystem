from datetime import datetime, timezone
from decimal import Decimal
from app.extensions import db
from app.constants import PERIOD_STATUS_DRAFT, PERIOD_STATUS_LABELS, PERIOD_STATUS_BADGES


class ResidentialArea(db.Model):
    """Bảng khu dân cư (residential_areas)."""

    __tablename__ = "residential_areas"
    __table_args__ = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(30), unique=True, nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    leader_name = db.Column(db.String(120), nullable=True)
    leader_phone = db.Column(db.String(20), nullable=True)
    household_count = db.Column(db.Integer, nullable=False, default=0)
    address = db.Column(db.String(255), nullable=True)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Quan hệ
    users = db.relationship("User", back_populates="residential_area", lazy="dynamic")
    evaluation_forms = db.relationship(
        "EvaluationForm",
        back_populates="residential_area",
        lazy="dynamic",
    )

    def __repr__(self) -> str:
        return f"<ResidentialArea {self.code} - {self.name}>"


class EvaluationPeriod(db.Model):
    """Bảng đợt bình xét thi đua (evaluation_periods)."""

    __tablename__ = "evaluation_periods"
    __table_args__ = (
        db.CheckConstraint("end_date >= start_date", name="ck_period_dates"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    year = db.Column(db.Integer, nullable=False, index=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(
        db.String(30),
        nullable=False,
        default=PERIOD_STATUS_DRAFT,
        index=True,
    )
    description = db.Column(db.Text, nullable=True)

    created_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", name="fk_periods_created_by_id"),
        nullable=True,
    )
    created_by = db.relationship("User", foreign_keys=[created_by_id])

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Quan hệ
    criteria = db.relationship(
        "Criterion",
        back_populates="evaluation_period",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    evaluation_forms = db.relationship(
        "EvaluationForm",
        back_populates="evaluation_period",
        lazy="dynamic",
    )

    @property
    def status_label(self) -> str:
        return PERIOD_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_badge(self) -> str:
        return PERIOD_STATUS_BADGES.get(self.status, "secondary")

    @property
    def total_max_score(self) -> Decimal:
        total = Decimal("0.00")
        for item in self.criteria.filter_by(is_active=True).all():
            total += item.max_score or Decimal("0.00")
        return total

    def __repr__(self) -> str:
        return f"<EvaluationPeriod {self.year} - {self.name}>"


class Criterion(db.Model):
    """Bảng tiêu chí đánh giá (criteria)."""

    __tablename__ = "criteria"
    __table_args__ = (
        db.UniqueConstraint(
            "evaluation_period_id",
            "code",
            name="uq_criteria_period_code",
        ),
        db.CheckConstraint("max_score > 0", name="ck_criteria_max_score_positive"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    evaluation_period_id = db.Column(
        db.Integer,
        db.ForeignKey("evaluation_periods.id", name="fk_criteria_period_id"),
        nullable=False,
        index=True,
    )
    code = db.Column(db.String(30), nullable=False)
    group_name = db.Column(db.String(150), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=True)
    max_score = db.Column(db.Numeric(6, 2), nullable=False)
    display_order = db.Column(db.Integer, nullable=False, default=1)
    evaluation_rule = db.Column(
        db.String(30),
        nullable=False,
        default="none",
        server_default="none",
    )
    threshold_value = db.Column(db.Numeric(5, 2), nullable=True)
    require_evidence = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evaluation_period = db.relationship("EvaluationPeriod", back_populates="criteria")
    evaluation_details = db.relationship(
        "EvaluationDetail",
        back_populates="criterion",
        lazy="dynamic",
    )

    def __repr__(self) -> str:
        return f"<Criterion {self.code}: {self.name}>"
