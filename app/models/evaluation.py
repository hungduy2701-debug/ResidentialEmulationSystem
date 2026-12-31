from datetime import datetime, timezone
from decimal import Decimal
from app.extensions import db
from app.constants import (
    FORM_STATUS_DRAFT,
    FORM_STATUS_LABELS,
    FORM_STATUS_BADGES,
    EDITABLE_FORM_STATUSES,
)


class EvaluationForm(db.Model):
    """Bảng hồ sơ bình xét (evaluation_forms)."""

    __tablename__ = "evaluation_forms"
    __table_args__ = (
        db.UniqueConstraint(
            "residential_area_id",
            "evaluation_period_id",
            name="uq_form_area_period",
        ),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    form_code = db.Column(db.String(40), unique=True, nullable=False, index=True)

    residential_area_id = db.Column(
        db.Integer,
        db.ForeignKey("residential_areas.id", name="fk_forms_area_id"),
        nullable=False,
        index=True,
    )
    evaluation_period_id = db.Column(
        db.Integer,
        db.ForeignKey("evaluation_periods.id", name="fk_forms_period_id"),
        nullable=False,
        index=True,
    )
    created_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", name="fk_forms_created_by_id"),
        nullable=False,
    )
    reviewed_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", name="fk_forms_reviewed_by_id"),
        nullable=True,
    )

    status = db.Column(
        db.String(30),
        nullable=False,
        default=FORM_STATUS_DRAFT,
        index=True,
    )
    total_self_score = db.Column(db.Numeric(6, 2), nullable=False, default=Decimal("0.00"))
    total_final_score = db.Column(db.Numeric(6, 2), nullable=True)
    proposed_title = db.Column(db.String(150), nullable=True)
    award_title = db.Column(db.String(150), nullable=True)
    award_grade = db.Column(db.String(30), nullable=True)
    grading_note = db.Column(db.Text, nullable=True)
    summary = db.Column(db.Text, nullable=True)
    officer_note = db.Column(db.Text, nullable=True)

    submitted_at = db.Column(db.DateTime, nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)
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
    residential_area = db.relationship("ResidentialArea", back_populates="evaluation_forms")
    evaluation_period = db.relationship("EvaluationPeriod", back_populates="evaluation_forms")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    reviewed_by = db.relationship("User", foreign_keys=[reviewed_by_id])

    details = db.relationship(
        "EvaluationDetail",
        back_populates="evaluation_form",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    histories = db.relationship(
        "EvaluationHistory",
        back_populates="evaluation_form",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="EvaluationHistory.created_at.desc()",
    )

    @property
    def status_label(self) -> str:
        return FORM_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_badge(self) -> str:
        return FORM_STATUS_BADGES.get(self.status, "secondary")

    @property
    def is_editable_by_rep(self) -> bool:
        return self.status in EDITABLE_FORM_STATUSES

    def recalculate_scores(self) -> None:
        """Tính lại tổng điểm tự chấm và tổng điểm cán bộ chấm từ chi tiết tiêu chí."""
        self_sum = Decimal("0.00")
        final_sum = Decimal("0.00")
        has_officer_score = False

        for detail in self.details.all():
            if detail.self_score is not None:
                self_sum += detail.self_score
            if detail.officer_score is not None:
                final_sum += detail.officer_score
                has_officer_score = True
            elif detail.self_score is not None:
                final_sum += detail.self_score

        self.total_self_score = self_sum
        self.total_final_score = final_sum if has_officer_score else None

    def __repr__(self) -> str:
        return f"<EvaluationForm {self.form_code}>"


class EvaluationDetail(db.Model):
    """Bảng chi tiết chấm điểm theo từng tiêu chí (evaluation_details)."""

    __tablename__ = "evaluation_details"
    __table_args__ = (
        db.UniqueConstraint(
            "evaluation_form_id",
            "criterion_id",
            name="uq_detail_form_criterion",
        ),
        db.CheckConstraint("self_score >= 0", name="ck_detail_self_score_non_neg"),
        db.CheckConstraint(
            "officer_score IS NULL OR officer_score >= 0",
            name="ck_detail_officer_score_non_neg",
        ),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    evaluation_form_id = db.Column(
        db.Integer,
        db.ForeignKey("evaluation_forms.id", name="fk_details_form_id"),
        nullable=False,
        index=True,
    )
    criterion_id = db.Column(
        db.Integer,
        db.ForeignKey("criteria.id", name="fk_details_criterion_id"),
        nullable=False,
        index=True,
    )

    self_score = db.Column(db.Numeric(6, 2), nullable=False, default=Decimal("0.00"))
    self_note = db.Column(db.Text, nullable=True)

    officer_score = db.Column(db.Numeric(6, 2), nullable=True)
    officer_note = db.Column(db.Text, nullable=True)
    actual_percentage = db.Column(db.Numeric(5, 2), nullable=True)
    critical_violation = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false(),
    )

    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evaluation_form = db.relationship("EvaluationForm", back_populates="details")
    criterion = db.relationship("Criterion", back_populates="evaluation_details")
    evidences = db.relationship(
        "Evidence",
        back_populates="evaluation_detail",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<EvaluationDetail form={self.evaluation_form_id} criterion={self.criterion_id}>"


class Evidence(db.Model):
    """Bảng tệp minh chứng đính kèm (evidences)."""

    __tablename__ = "evidences"
    __table_args__ = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}

    id = db.Column(db.Integer, primary_key=True)
    evaluation_detail_id = db.Column(
        db.Integer,
        db.ForeignKey("evaluation_details.id", name="fk_evidences_detail_id"),
        nullable=False,
        index=True,
    )
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), unique=True, nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    mime_type = db.Column(db.String(100), nullable=True)
    file_size = db.Column(db.Integer, nullable=False)
    description = db.Column(db.String(255), nullable=True)

    uploaded_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", name="fk_evidences_uploaded_by_id"),
        nullable=False,
    )
    uploaded_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evaluation_detail = db.relationship("EvaluationDetail", back_populates="evidences")
    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])

    @property
    def file_size_kb(self) -> float:
        return round((self.file_size or 0) / 1024, 1)

    def __repr__(self) -> str:
        return f"<Evidence {self.original_filename}>"


class EvaluationHistory(db.Model):
    """Bảng lịch sử xử lý hồ sơ bình xét (evaluation_histories)."""

    __tablename__ = "evaluation_histories"
    __table_args__ = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}

    id = db.Column(db.Integer, primary_key=True)
    evaluation_form_id = db.Column(
        db.Integer,
        db.ForeignKey("evaluation_forms.id", name="fk_histories_form_id"),
        nullable=False,
        index=True,
    )
    actor_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", name="fk_histories_actor_id"),
        nullable=False,
    )
    action = db.Column(db.String(100), nullable=False)
    from_status = db.Column(db.String(30), nullable=True)
    to_status = db.Column(db.String(30), nullable=True)
    note = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evaluation_form = db.relationship("EvaluationForm", back_populates="histories")
    actor = db.relationship("User", foreign_keys=[actor_id])

    def __repr__(self) -> str:
        return f"<EvaluationHistory {self.action} on form={self.evaluation_form_id}>"
