from sqlalchemy import func
from flask import Blueprint, render_template, redirect, url_for
from flask_login import login_required, current_user
from app.extensions import db
from app.models import (
    ResidentialArea,
    EvaluationPeriod,
    Criterion,
    EvaluationForm,
)
from app.constants import (
    FORM_STATUS_DRAFT,
    FORM_STATUS_SUBMITTED,
    FORM_STATUS_NEEDS_REVISION,
    FORM_STATUS_UNDER_REVIEW,
    FORM_STATUS_APPROVED,
    FORM_STATUS_REJECTED,
    FORM_STATUS_LABELS,
    PERIOD_STATUS_OPEN,
)

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return redirect(url_for("auth.login"))


@main_bp.route("/dashboard")
@login_required
def dashboard():
    """Bảng điều khiển thống kê thực tế từ MySQL theo vai trò người dùng."""
    open_periods = (
        EvaluationPeriod.query.filter_by(status=PERIOD_STATUS_OPEN)
        .order_by(EvaluationPeriod.year.desc(), EvaluationPeriod.start_date.desc())
        .all()
    )

    # Phạm vi hồ sơ theo quyền
    form_query = EvaluationForm.query
    if current_user.is_area_representative:
        if current_user.residential_area_id:
            form_query = form_query.filter_by(
                residential_area_id=current_user.residential_area_id
            )
        else:
            form_query = form_query.filter(EvaluationForm.id == -1)

    total_areas = ResidentialArea.query.filter_by(is_active=True).count()
    total_periods = EvaluationPeriod.query.count()
    total_criteria = Criterion.query.filter_by(is_active=True).count()
    total_forms = form_query.count()

    # Đếm hồ sơ theo từng trạng thái bằng truy vấn SQL thật
    status_order = [
        FORM_STATUS_DRAFT,
        FORM_STATUS_SUBMITTED,
        FORM_STATUS_UNDER_REVIEW,
        FORM_STATUS_NEEDS_REVISION,
        FORM_STATUS_APPROVED,
        FORM_STATUS_REJECTED,
    ]
    raw_counts = (
        form_query.with_entities(EvaluationForm.status, func.count(EvaluationForm.id))
        .group_by(EvaluationForm.status)
        .all()
    )
    status_map = {status: count for status, count in raw_counts}

    chart_labels = [FORM_STATUS_LABELS[s] for s in status_order]
    chart_values = [int(status_map.get(s, 0)) for s in status_order]

    recent_forms = (
        form_query.order_by(EvaluationForm.updated_at.desc()).limit(5).all()
    )

    return render_template(
        "main/dashboard.html",
        total_areas=total_areas,
        total_periods=total_periods,
        total_criteria=total_criteria,
        total_forms=total_forms,
        approved_count=status_map.get(FORM_STATUS_APPROVED, 0),
        pending_count=(
            status_map.get(FORM_STATUS_SUBMITTED, 0)
            + status_map.get(FORM_STATUS_UNDER_REVIEW, 0)
        ),
        revision_count=status_map.get(FORM_STATUS_NEEDS_REVISION, 0),
        open_periods=open_periods,
        recent_forms=recent_forms,
        chart_labels=chart_labels,
        chart_values=chart_values,
    )
