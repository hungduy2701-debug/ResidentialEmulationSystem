import os
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from mimetypes import guess_type

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import and_, case, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.utils import secure_filename
from wtforms import SelectChoice

from app.constants import (
    AWARD_GRADE_EXCELLENT,
    AWARD_GRADE_GOOD,
    AWARD_GRADE_LABELS,
    AWARD_GRADE_NOT_ACHIEVED,
    CRITERION_RULE_CRITICAL_VIOLATION,
    CRITERION_RULE_MIN_PERCENT,
    CRITERION_RULE_NONE,
    EDITABLE_FORM_STATUSES,
    FORM_STATUS_APPROVED,
    FORM_STATUS_DRAFT,
    FORM_STATUS_LABELS,
    FORM_STATUS_NEEDS_REVISION,
    FORM_STATUS_REJECTED,
    FORM_STATUS_SUBMITTED,
    FORM_STATUS_UNDER_REVIEW,
    HISTORY_ACTION_LABELS,
    PERIOD_STATUS_OPEN,
    criterion_number,
    inferred_criterion_rule,
)
from app.extensions import db
from app.forms.evaluation_forms import (
    EvaluationCreateForm,
    EvaluationEditForm,
    EvaluationReviewForm,
    EvaluationSubmitForm,
    EvidenceUploadForm,
)
from app.models import (
    Criterion,
    EvaluationDetail,
    EvaluationForm,
    EvaluationHistory,
    EvaluationPeriod,
    Evidence,
    ResidentialArea,
)
from app.utils.decorators import (
    area_representative_required,
    can_access_form,
    ward_officer_required,
)

evaluation_bp = Blueprint("evaluation", __name__, url_prefix="/evaluations")
PAGE_SIZE = 10


def _page_number() -> int:
    return max(1, request.args.get("page", 1, type=int))


def _active_periods():
    today = date.today()
    return (
        EvaluationPeriod.query.filter(
            EvaluationPeriod.status == PERIOD_STATUS_OPEN,
            EvaluationPeriod.start_date <= today,
            EvaluationPeriod.end_date >= today,
        )
        .order_by(EvaluationPeriod.year.desc(), EvaluationPeriod.start_date.desc())
        .all()
    )


def _get_form_or_403(form_id: int) -> EvaluationForm:
    evaluation_form = db.get_or_404(EvaluationForm, form_id)
    if not can_access_form(current_user, evaluation_form):
        abort(403)
    return evaluation_form


def _form_details(evaluation_form: EvaluationForm) -> list[EvaluationDetail]:
    return (
        EvaluationDetail.query.join(Criterion)
        .filter(EvaluationDetail.evaluation_form_id == evaluation_form.id)
        .order_by(Criterion.display_order, Criterion.id)
        .all()
    )


def _criterion_rule(criterion: Criterion) -> tuple[str, Decimal | None]:
    criterion_text = " ".join(
        part for part in (criterion.name, criterion.description or "") if part
    )
    number = criterion_number(criterion.code, criterion_text)
    if number == 10:
        return CRITERION_RULE_NONE, None
    code_number = criterion_number(criterion.code)
    if code_number is not None and number != code_number:
        inferred = inferred_criterion_rule(criterion.code, criterion_text)
        if inferred:
            rule_name, inferred_threshold = inferred
            return (
                rule_name,
                Decimal(str(inferred_threshold))
                if inferred_threshold is not None
                else None,
            )
        return CRITERION_RULE_NONE, None
    rule = criterion.evaluation_rule or CRITERION_RULE_NONE
    threshold = criterion.threshold_value
    if rule == CRITERION_RULE_NONE:
        inferred = inferred_criterion_rule(criterion.code, criterion_text)
        if inferred:
            rule_name, inferred_threshold = inferred
            return (
                rule_name,
                Decimal(str(inferred_threshold))
                if inferred_threshold is not None
                else None,
            )
    return rule, Decimal(str(threshold)) if threshold is not None else None


def _automatic_award_result(
    details: list[EvaluationDetail],
    entries_by_id: dict[int, object],
) -> tuple[str, str | None, str]:
    disqualifying_reasons = []
    scores = []
    group_totals = {}
    total_max = Decimal("0")
    family_culture_score = None
    family_culture_max = None

    for detail in details:
        entry = entries_by_id[detail.id].form
        score = entry.officer_score.data
        maximum = detail.criterion.max_score
        scores.append((detail, score))
        total_max += maximum
        group_name = (detail.criterion.group_name or "").strip()
        group_score, group_max = group_totals.setdefault(
            group_name,
            [Decimal("0"), Decimal("0")],
        )
        group_totals[group_name] = [group_score + score, group_max + maximum]

        criterion_text = " ".join(
            part
            for part in (
                detail.criterion.name,
                detail.criterion.description or "",
            )
            if part
        )
        if criterion_number(detail.criterion.code, criterion_text) == 10:
            family_culture_score = score
            family_culture_max = maximum

        rule, threshold = _criterion_rule(detail.criterion)
        if rule == CRITERION_RULE_MIN_PERCENT and (
            entry.actual_percentage.data is None
            or (
                threshold is not None
                and entry.actual_percentage.data < threshold
            )
        ):
            disqualifying_reasons.append(
                f"{detail.criterion.code}: tỷ lệ thực tế dưới ngưỡng "
                f"{threshold}%."
            )
        elif (
            rule == CRITERION_RULE_CRITICAL_VIOLATION
            and entry.critical_violation.data
        ):
            disqualifying_reasons.append(
                f"{detail.criterion.code}: có vi phạm điểm liệt tuyệt đối."
            )

    if disqualifying_reasons:
        return (
            AWARD_GRADE_NOT_ACHIEVED,
            None,
            "Tự động từ chối do điểm liệt: "
            + " ".join(disqualifying_reasons),
        )

    if family_culture_score is None or family_culture_max is None:
        return (
            AWARD_GRADE_NOT_ACHIEVED,
            None,
            "Không đạt điều kiện: thiếu điểm thẩm định tiêu chí TC10.",
        )

    if total_max <= 0:
        return (
            AWARD_GRADE_NOT_ACHIEVED,
            None,
            "Không thể xếp loại vì tổng điểm tối đa của hồ sơ không hợp lệ.",
        )

    total_score = sum((score for _, score in scores), Decimal("0"))
    normalized_total = total_score * Decimal("100") / total_max
    ratios = [
        (score / detail.criterion.max_score)
        for detail, score in scores
        if detail.criterion.max_score > 0
    ]
    group_ratios = [
        group_score / group_max
        for group_score, group_max in group_totals.values()
        if group_max > 0
    ]
    if any(ratio < Decimal("0.50") for ratio in ratios):
        weak_criteria = [
            detail.criterion.code
            for detail, score in scores
            if score / detail.criterion.max_score < Decimal("0.50")
        ]
        return (
            AWARD_GRADE_NOT_ACHIEVED,
            None,
            "Không đạt: tiêu chí dưới 50% điểm chuẩn: "
            + ", ".join(weak_criteria)
            + ".",
        )

    family_culture_ratio = family_culture_score / family_culture_max
    excellent_conditions = (
        Decimal("90") <= normalized_total <= Decimal("100")
        and all(ratio >= Decimal("0.80") for ratio in group_ratios)
        and family_culture_ratio >= Decimal("0.85")
    )
    if excellent_conditions:
        return (
            AWARD_GRADE_EXCELLENT,
            "Khu dân cư văn hóa tiêu biểu",
            "Đủ điều kiện xét Tổ dân phố văn hóa; đề nghị khen thưởng "
            "Khu dân cư tiêu biểu/Bằng khen/Giấy khen.",
        )

    good_conditions = (
        Decimal("75") <= normalized_total < Decimal("90")
        and all(ratio >= Decimal("0.60") for ratio in ratios)
        and family_culture_ratio >= Decimal("0.75")
    )
    if good_conditions:
        return (
            AWARD_GRADE_GOOD,
            None,
            "Đạt mức Khá; chưa đủ điểm xét danh hiệu văn hóa khu vực đô thị.",
        )

    weak_criteria = [
        detail.criterion.code
        for detail, score in scores
        if score / detail.criterion.max_score < Decimal("0.60")
    ]
    reason = (
        "Không đạt điều kiện xếp loại tự động; tiêu chí chưa đạt mức 60%: "
        + ", ".join(weak_criteria)
        + "."
        if weak_criteria
        else None
    )
    if reason is None and normalized_total >= Decimal("90"):
        reasons = []
        below_threshold_groups = [
            group_name
            for group_name, (group_score, group_max) in group_totals.items()
            if group_max > 0
            and group_score / group_max < Decimal("0.80")
        ]
        if below_threshold_groups:
            reasons.append(
                "nhóm dưới 80% điểm chuẩn: "
                + ", ".join(below_threshold_groups)
            )
        if family_culture_ratio < Decimal("0.85"):
            reasons.append("TC10 dưới 85% điểm chuẩn")
        reason = (
            "Không đạt điều kiện Xuất sắc: " + "; ".join(reasons) + "."
            if reasons
            else "Không đạt điều kiện của mốc Xuất sắc hoặc Khá."
        )
    elif reason is None:
        reason = "Không đạt điều kiện của mốc Xuất sắc hoặc Khá."
    return AWARD_GRADE_NOT_ACHIEVED, None, reason


def _detail_entries_by_criterion(form: EvaluationEditForm) -> dict[int, object]:
    entries = {}
    for entry in form.details.entries:
        try:
            criterion_id = int(entry.form.criterion_id.data)
        except (TypeError, ValueError):
            continue
        if criterion_id in entries:
            return {}
        entries[criterion_id] = entry
    return entries


def _review_entries_by_detail(form: EvaluationReviewForm) -> dict[int, object]:
    entries = {}
    for entry in form.details.entries:
        try:
            detail_id = int(entry.form.detail_id.data)
        except (TypeError, ValueError):
            continue
        if detail_id in entries:
            return {}
        entries[detail_id] = entry
    return entries


def _record_history(
    evaluation_form: EvaluationForm,
    actor_id: int,
    action: str,
    from_status: str | None,
    note: str | None = None,
) -> None:
    db.session.add(
        EvaluationHistory(
            evaluation_form=evaluation_form,
            actor_id=actor_id,
            action=action,
            from_status=from_status,
            to_status=evaluation_form.status,
            note=note,
        )
    )


@evaluation_bp.get("/")
@login_required
def forms_list():
    search = request.args.get("q", "").strip()
    query = EvaluationForm.query.join(ResidentialArea).join(EvaluationPeriod)
    if current_user.is_area_representative:
        if current_user.residential_area_id is None:
            query = query.filter(EvaluationForm.id == -1)
        else:
            query = query.filter(
                EvaluationForm.residential_area_id == current_user.residential_area_id
            )
    if search:
        term = f"%{search}%"
        query = query.filter(
            or_(
                EvaluationForm.form_code.ilike(term),
                ResidentialArea.name.ilike(term),
                EvaluationPeriod.name.ilike(term),
            )
        )
    evaluations = query.order_by(EvaluationForm.updated_at.desc()).paginate(
        page=_page_number(),
        per_page=PAGE_SIZE,
        error_out=False,
    )
    return render_template(
        "evaluation/forms_list.html",
        evaluations=evaluations,
        search=search,
    )


@evaluation_bp.route("/new", methods=["GET", "POST"])
@area_representative_required
def new_form():
    area = db.session.get(ResidentialArea, current_user.residential_area_id)
    if area is None or not area.is_active:
        flash("Tài khoản chưa được gán khu dân cư đang hoạt động.", "danger")
        return redirect(url_for("evaluation.forms_list"))

    periods = _active_periods()
    form = EvaluationCreateForm()
    form.evaluation_period_id.choices = [
        SelectChoice(
            value=str(period.id),
            label=f"{period.year} — {period.name}",
        )
        for period in periods
    ]
    if not periods:
        flash("Hiện không có đợt bình xét đang mở trong thời gian nhận hồ sơ.", "warning")
        return redirect(url_for("evaluation.forms_list"))

    if form.validate_on_submit():
        period = next(
            (
                item
                for item in periods
                if item.id == form.evaluation_period_id.data
            ),
            None,
        )
        if period is None:
            abort(400, description="Đợt bình xét được chọn không còn khả dụng.")

        criteria = (
            Criterion.query.filter_by(
                evaluation_period_id=period.id,
                is_active=True,
            )
            .order_by(Criterion.display_order, Criterion.id)
            .all()
        )
        if not criteria:
            flash("Đợt bình xét chưa có tiêu chí đang áp dụng.", "warning")
            return redirect(url_for("evaluation.forms_list"))

        existing = EvaluationForm.query.filter_by(
            residential_area_id=area.id,
            evaluation_period_id=period.id,
        ).first()
        if existing:
            flash("Khu dân cư đã có hồ sơ cho đợt này.", "warning")
            return redirect(url_for("evaluation.form_detail", form_id=existing.id))

        evaluation_form = EvaluationForm(
            form_code=f"HS{period.year}-{area.id:04d}-{uuid.uuid4().hex[:8].upper()}",
            residential_area_id=area.id,
            evaluation_period_id=period.id,
            created_by_id=current_user.id,
            status=FORM_STATUS_DRAFT,
            proposed_title=form.proposed_title.data.strip()
            if form.proposed_title.data
            else None,
            summary=form.summary.data.strip() if form.summary.data else None,
        )
        for criterion in criteria:
            evaluation_form.details.append(
                EvaluationDetail(
                    criterion_id=criterion.id,
                    self_score=0,
                )
            )
        db.session.add(evaluation_form)
        _record_history(
            evaluation_form,
            current_user.id,
            "created",
            None,
        )
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Hồ sơ cho đợt bình xét này đã được tạo.", "warning")
            return redirect(url_for("evaluation.forms_list"))
        flash("Tạo hồ sơ bình xét thành công.", "success")
        return redirect(
            url_for("evaluation.form_detail", form_id=evaluation_form.id)
        )

    return render_template("evaluation/new_form.html", form=form)


@evaluation_bp.get("/<int:form_id>")
@login_required
def form_detail(form_id: int):
    evaluation_form = _get_form_or_403(form_id)
    details = _form_details(evaluation_form)
    can_edit = (
        current_user.is_area_representative
        and evaluation_form.status in EDITABLE_FORM_STATUSES
    )
    detail_rules = {
        detail.id: _criterion_rule(detail.criterion)
        for detail in details
    }
    return render_template(
        "evaluation/form_detail.html",
        evaluation_form=evaluation_form,
        details=details,
        detail_rules=detail_rules,
        award_grade_labels=AWARD_GRADE_LABELS,
        can_edit=can_edit,
        histories=evaluation_form.histories.all(),
        history_action_labels=HISTORY_ACTION_LABELS,
    )


@evaluation_bp.post("/<int:form_id>/submit")
@area_representative_required
def submit_form(form_id: int):
    evaluation_form = _get_form_or_403(form_id)
    if evaluation_form.status not in EDITABLE_FORM_STATUSES:
        flash("Hồ sơ hiện không ở trạng thái cho phép nộp.", "warning")
        return redirect(url_for("evaluation.form_detail", form_id=form_id))
    if not EvaluationSubmitForm().validate_on_submit():
        abort(400, description="Biểu mẫu nộp hồ sơ không hợp lệ.")

    today = date.today()
    period = evaluation_form.evaluation_period
    if (
        period.status != PERIOD_STATUS_OPEN
        or period.start_date > today
        or period.end_date < today
    ):
        flash("Đợt bình xét không còn trong thời hạn nhận hồ sơ.", "warning")
        return redirect(url_for("evaluation.form_detail", form_id=form_id))

    details = _form_details(evaluation_form)
    missing_evidence = [
        detail.criterion.name
        for detail in details
        if detail.criterion.require_evidence and detail.evidences.count() == 0
    ]
    if missing_evidence:
        flash(
            "Cần tải minh chứng cho tiêu chí: " + ", ".join(missing_evidence),
            "danger",
        )
        return redirect(url_for("evaluation.edit_form", form_id=form_id))

    from_status = evaluation_form.status
    evaluation_form.status = FORM_STATUS_SUBMITTED
    evaluation_form.submitted_at = datetime.now(timezone.utc)
    evaluation_form.reviewed_by_id = None
    evaluation_form.reviewed_at = None
    evaluation_form.officer_note = None
    evaluation_form.award_title = None
    evaluation_form.award_grade = None
    evaluation_form.grading_note = None
    for detail in details:
        detail.officer_score = None
        detail.officer_note = None
    evaluation_form.recalculate_scores()
    _record_history(
        evaluation_form,
        current_user.id,
        "submitted",
        from_status,
    )
    db.session.commit()
    flash("Đã nộp hồ sơ cho cán bộ phường kiểm tra.", "success")
    return redirect(url_for("evaluation.form_detail", form_id=form_id))


@evaluation_bp.route("/<int:form_id>/edit", methods=["GET", "POST"])
@area_representative_required
def edit_form(form_id: int):
    evaluation_form = _get_form_or_403(form_id)
    if evaluation_form.status not in EDITABLE_FORM_STATUSES:
        flash("Hồ sơ hiện không ở trạng thái cho phép chỉnh sửa.", "warning")
        return redirect(url_for("evaluation.form_detail", form_id=form_id))

    details = _form_details(evaluation_form)
    form = EvaluationEditForm()
    if request.method == "GET":
        form.proposed_title.data = evaluation_form.proposed_title or ""
        form.summary.data = evaluation_form.summary or ""
        for detail in details:
            form.details.append_entry(
                {
                    "criterion_id": str(detail.criterion_id),
                    "self_score": detail.self_score,
                    "self_note": detail.self_note or "",
                }
            )
    elif form.validate_on_submit():
        entries_by_id = _detail_entries_by_criterion(form)
        expected_ids = {detail.criterion_id for detail in details}
        if (
            len(form.details.entries) != len(details)
            or set(entries_by_id) != expected_ids
        ):
            flash("Danh sách tiêu chí gửi lên không hợp lệ; chưa lưu thay đổi.", "danger")
            return redirect(url_for("evaluation.edit_form", form_id=form_id))

        score_errors = False
        for detail in details:
            entry = entries_by_id[detail.criterion_id]
            if entry.form.self_score.data > detail.criterion.max_score:
                entry.form.self_score.errors.append(
                    f"Điểm không được vượt quá {detail.criterion.max_score}."
                )
                score_errors = True

        if not score_errors:
            evaluation_form.proposed_title = (
                form.proposed_title.data.strip() if form.proposed_title.data else None
            )
            evaluation_form.summary = (
                form.summary.data.strip() if form.summary.data else None
            )
            for detail in details:
                entry = entries_by_id[detail.criterion_id]
                detail.self_score = entry.form.self_score.data
                detail.self_note = (
                    entry.form.self_note.data.strip()
                    if entry.form.self_note.data
                    else None
                )
            evaluation_form.recalculate_scores()
            _record_history(
                evaluation_form,
                current_user.id,
                "self_scored",
                evaluation_form.status,
            )
            db.session.commit()
            flash("Đã lưu điểm tự chấm và thông tin hồ sơ.", "success")
            return redirect(url_for("evaluation.form_detail", form_id=form_id))

    entries_by_id = _detail_entries_by_criterion(form)
    if request.method == "POST" and set(entries_by_id) != {
        detail.criterion_id for detail in details
    }:
        flash("Danh sách tiêu chí gửi lên không hợp lệ; chưa lưu thay đổi.", "danger")
        return redirect(url_for("evaluation.edit_form", form_id=form_id))

    detail_rows = [
        (detail, entries_by_id.get(detail.criterion_id)) for detail in details
    ]
    upload_forms = {
        detail.id: EvidenceUploadForm() for detail in details
    }
    return render_template(
        "evaluation/form_edit.html",
        evaluation_form=evaluation_form,
        detail_rows=detail_rows,
        form=form,
        upload_forms=upload_forms,
    )


@evaluation_bp.route("/<int:form_id>/review", methods=["GET", "POST"])
@ward_officer_required
def review_form(form_id: int):
    evaluation_form = db.get_or_404(EvaluationForm, form_id)
    if evaluation_form.status not in {
        FORM_STATUS_SUBMITTED,
        FORM_STATUS_UNDER_REVIEW,
    }:
        flash("Chỉ hồ sơ đã nộp hoặc đang kiểm tra mới được xử lý.", "warning")
        return redirect(url_for("evaluation.form_detail", form_id=form_id))

    details = _form_details(evaluation_form)
    form = EvaluationReviewForm()
    if request.method == "GET":
        form.officer_note.data = evaluation_form.officer_note or ""
        for detail in details:
            form.details.append_entry(
                {
                    "detail_id": str(detail.id),
                    "officer_score": detail.officer_score,
                    "officer_note": detail.officer_note or "",
                    "actual_percentage": detail.actual_percentage,
                    "critical_violation": detail.critical_violation,
                }
            )
    else:
        valid = form.validate_on_submit()
        entries_by_id = _review_entries_by_detail(form)
        expected_ids = {detail.id for detail in details}
        if (
            len(form.details.entries) != len(details)
            or set(entries_by_id) != expected_ids
        ):
            flash("Danh sách tiêu chí gửi lên không hợp lệ; chưa lưu thay đổi.", "danger")
            return redirect(url_for("evaluation.review_form", form_id=form_id))

        if valid:
            action_fields = (
                "save_review",
                "request_revision",
                "complete_review",
                "reject",
            )
            selected_actions = [
                action for action in action_fields if getattr(form, action).data
            ]
            if len(selected_actions) != 1:
                flash("Chọn duy nhất một thao tác xử lý hồ sơ.", "danger")
                return redirect(url_for("evaluation.review_form", form_id=form_id))
            action = selected_actions[0]

            for detail in details:
                entry = entries_by_id[detail.id].form
                score = entry.officer_score.data
                rule, threshold = _criterion_rule(detail.criterion)
                below_threshold = (
                    rule == CRITERION_RULE_MIN_PERCENT
                    and entry.actual_percentage.data is not None
                    and threshold is not None
                    and entry.actual_percentage.data < threshold
                )
                if rule == CRITERION_RULE_MIN_PERCENT:
                    if (
                        entry.actual_percentage.data is None
                        and action in {"save_review", "complete_review"}
                    ):
                        entry.actual_percentage.errors.append(
                            "Nhập tỷ lệ thực tế để hệ thống kiểm tra ngưỡng."
                        )
                    elif below_threshold:
                        entry.officer_score.data = Decimal("0.00")
                        score = Decimal("0.00")

                if score is not None and score > detail.criterion.max_score:
                    entry.officer_score.errors.append(
                        f"Điểm không được vượt quá {detail.criterion.max_score}."
                    )

            if action == "complete_review":
                for detail in details:
                    score_field = entries_by_id[detail.id].form.officer_score
                    if score_field.data is None:
                        score_field.errors.append(
                            "Cần nhập điểm cán bộ cho tiêu chí trước khi hoàn tất kiểm tra."
                        )
                if not details:
                    form.details.errors.append(
                        "Không thể hoàn tất kiểm tra hồ sơ chưa có tiêu chí."
                    )

            if action in {"request_revision", "reject"} and not (
                form.officer_note.data and form.officer_note.data.strip()
            ):
                form.officer_note.errors.append(
                    "Nhập lý do khi yêu cầu bổ sung hoặc từ chối hồ sơ."
                )

            has_errors = any(
                entry.form.officer_score.errors
                or entry.form.actual_percentage.errors
                or entry.form.critical_violation.errors
                for entry in form.details.entries
            ) or bool(form.officer_note.errors or form.details.errors)

            if not has_errors:
                from_status = evaluation_form.status
                for detail in details:
                    entry = entries_by_id[detail.id].form
                    detail.officer_score = entry.officer_score.data
                    detail.officer_note = (
                        entry.officer_note.data.strip()
                        if entry.officer_note.data
                        else None
                    )
                    rule, _ = _criterion_rule(detail.criterion)
                    detail.actual_percentage = (
                        entry.actual_percentage.data
                        if rule == CRITERION_RULE_MIN_PERCENT
                        else None
                    )
                    detail.critical_violation = (
                        bool(entry.critical_violation.data)
                        if rule == CRITERION_RULE_CRITICAL_VIOLATION
                        else False
                    )

                note = (
                    form.officer_note.data.strip()
                    if form.officer_note.data
                    else None
                )
                evaluation_form.officer_note = note
                evaluation_form.reviewed_by_id = current_user.id
                evaluation_form.reviewed_at = datetime.now(timezone.utc)
                evaluation_form.recalculate_scores()
                if action == "complete_review":
                    grade, award_title, grading_note = _automatic_award_result(
                        details,
                        entries_by_id,
                    )
                    evaluation_form.award_grade = grade
                    evaluation_form.award_title = award_title
                    evaluation_form.grading_note = grading_note
                    evaluation_form.status = (
                        FORM_STATUS_REJECTED
                        if grade == AWARD_GRADE_NOT_ACHIEVED
                        else FORM_STATUS_APPROVED
                    )
                    history_action = (
                        "rejected"
                        if evaluation_form.status == FORM_STATUS_REJECTED
                        else "graded"
                    )
                    history_note = grading_note
                else:
                    evaluation_form.award_title = None
                    evaluation_form.award_grade = None
                    evaluation_form.grading_note = None
                    action_to_status = {
                        "save_review": FORM_STATUS_UNDER_REVIEW,
                        "request_revision": FORM_STATUS_NEEDS_REVISION,
                        "reject": FORM_STATUS_REJECTED,
                    }
                    evaluation_form.status = action_to_status[action]
                    if action == "reject":
                        evaluation_form.award_grade = AWARD_GRADE_NOT_ACHIEVED
                        evaluation_form.grading_note = note
                    history_action = {
                        "save_review": "reviewed",
                        "request_revision": "needs_revision",
                        "reject": "rejected",
                    }[action]
                    history_note = note
                _record_history(
                    evaluation_form,
                    current_user.id,
                    history_action,
                    from_status,
                    history_note,
                )
                db.session.commit()
                messages = {
                    "save_review": "Đã lưu kết quả kiểm tra; hồ sơ đang được xử lý.",
                    "request_revision": "Đã chuyển hồ sơ về trạng thái cần bổ sung.",
                    "complete_review": (
                        "Hồ sơ đã được xếp loại "
                        f"{AWARD_GRADE_LABELS.get(evaluation_form.award_grade, 'được cập nhật')}."
                    ),
                    "reject": "Đã từ chối hồ sơ.",
                }
                flash(messages[action], "success")
                return redirect(
                    url_for("evaluation.form_detail", form_id=form_id)
                )

    entries_by_id = _review_entries_by_detail(form)
    detail_rows = [
        (detail, entries_by_id.get(detail.id)) for detail in details
    ]
    detail_rules = {
        detail.id: _criterion_rule(detail.criterion)
        for detail in details
    }
    return render_template(
        "evaluation/review_form.html",
        evaluation_form=evaluation_form,
        detail_rows=detail_rows,
        detail_rules=detail_rules,
        form=form,
    )


@evaluation_bp.get("/statistics")
@ward_officer_required
def statistics():
    periods = EvaluationPeriod.query.order_by(
        EvaluationPeriod.year.desc(),
        EvaluationPeriod.start_date.desc(),
    ).all()
    selected_period_id = request.args.get("period_id", type=int)
    selected_period = (
        db.session.get(EvaluationPeriod, selected_period_id)
        if selected_period_id
        else None
    )
    if selected_period_id and selected_period is None:
        selected_period_id = None

    status_order = [
        FORM_STATUS_DRAFT,
        FORM_STATUS_SUBMITTED,
        FORM_STATUS_UNDER_REVIEW,
        FORM_STATUS_NEEDS_REVISION,
        FORM_STATUS_APPROVED,
        FORM_STATUS_REJECTED,
    ]
    status_query = db.session.query(
        EvaluationForm.status,
        func.count(EvaluationForm.id),
    )
    if selected_period_id:
        status_query = status_query.filter(
            EvaluationForm.evaluation_period_id == selected_period_id
        )
    status_counts = dict(status_query.group_by(EvaluationForm.status).all())

    join_conditions = [EvaluationForm.residential_area_id == ResidentialArea.id]
    if selected_period_id:
        join_conditions.append(
            EvaluationForm.evaluation_period_id == selected_period_id
        )
    approved_final_score = case(
        (
            EvaluationForm.status == FORM_STATUS_APPROVED,
            EvaluationForm.total_final_score,
        ),
        else_=None,
    )
    area_rows = (
        db.session.query(
            ResidentialArea.code.label("area_code"),
            ResidentialArea.name.label("area_name"),
            func.count(EvaluationForm.id).label("total_forms"),
            *[
                func.coalesce(
                    func.sum(
                        case(
                            (EvaluationForm.status == status, 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label(f"{status}_count")
                for status in status_order
            ],
            func.avg(EvaluationForm.total_self_score).label("average_self_score"),
            func.avg(approved_final_score).label("average_final_score"),
        )
        .select_from(ResidentialArea)
        .outerjoin(EvaluationForm, and_(*join_conditions))
        .group_by(ResidentialArea.id, ResidentialArea.code, ResidentialArea.name)
        .order_by(ResidentialArea.code)
        .all()
    )

    average_query = db.session.query(
        func.avg(EvaluationForm.total_self_score),
        func.avg(approved_final_score),
    )
    if selected_period_id:
        average_query = average_query.filter(
            EvaluationForm.evaluation_period_id == selected_period_id
        )
    average_self_score, average_final_score = average_query.one()

    total_forms = sum(status_counts.values())
    return render_template(
        "evaluation/statistics.html",
        periods=periods,
        selected_period_id=selected_period_id,
        selected_period=selected_period,
        status_labels=FORM_STATUS_LABELS,
        status_order=status_order,
        status_counts=status_counts,
        chart_labels=[FORM_STATUS_LABELS[status] for status in status_order],
        chart_values=[status_counts.get(status, 0) for status in status_order],
        total_forms=total_forms,
        average_self_score=average_self_score,
        average_final_score=average_final_score,
        area_rows=area_rows,
    )


@evaluation_bp.post("/<int:form_id>/details/<int:detail_id>/evidence")
@area_representative_required
def upload_evidence(form_id: int, detail_id: int):
    evaluation_form = _get_form_or_403(form_id)
    if evaluation_form.status not in EDITABLE_FORM_STATUSES:
        flash("Hồ sơ hiện không cho phép tải lên minh chứng.", "warning")
        return redirect(url_for("evaluation.form_detail", form_id=form_id))

    detail = EvaluationDetail.query.filter_by(
        id=detail_id,
        evaluation_form_id=evaluation_form.id,
    ).first_or_404()
    form = EvidenceUploadForm()
    if not form.validate_on_submit():
        flash("Vui lòng chọn tệp minh chứng hợp lệ.", "danger")
        return redirect(url_for("evaluation.edit_form", form_id=form_id))

    original_filename = secure_filename(form.file.data.filename or "")
    if "." not in original_filename:
        flash("Tệp phải có phần mở rộng được hỗ trợ.", "danger")
        return redirect(url_for("evaluation.edit_form", form_id=form_id))
    extension = original_filename.rsplit(".", 1)[1].lower()
    allowed_extensions = current_app.config["ALLOWED_EXTENSIONS"]
    if extension not in allowed_extensions:
        flash("Định dạng tệp này không được hỗ trợ.", "danger")
        return redirect(url_for("evaluation.edit_form", form_id=form_id))

    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]
    file_data = form.file.data.stream.read(max_bytes + 1)
    if not file_data:
        flash("Tệp minh chứng không được để trống.", "danger")
        return redirect(url_for("evaluation.edit_form", form_id=form_id))
    if len(file_data) > max_bytes:
        flash(
            f"Tệp vượt quá giới hạn {current_app.config['MAX_MB']} MB.",
            "danger",
        )
        return redirect(url_for("evaluation.edit_form", form_id=form_id))

    stored_filename = f"{uuid.uuid4().hex}.{extension}"
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    file_path = os.path.join(upload_folder, stored_filename)
    try:
        os.makedirs(upload_folder, exist_ok=True)
        with open(file_path, "xb") as saved_file:
            saved_file.write(file_data)
    except OSError:
        current_app.logger.exception("Không lưu được tệp minh chứng.")
        flash("Không lưu được tệp minh chứng trên máy chủ.", "danger")
        return redirect(url_for("evaluation.edit_form", form_id=form_id))

    evidence = Evidence(
        evaluation_detail_id=detail.id,
        original_filename=original_filename,
        stored_filename=stored_filename,
        file_path=stored_filename,
        mime_type=form.file.data.mimetype,
        file_size=len(file_data),
        description=form.description.data.strip()
        if form.description.data
        else None,
        uploaded_by_id=current_user.id,
    )
    db.session.add(evidence)
    _record_history(
        evaluation_form,
        current_user.id,
        "evidence_uploaded",
        evaluation_form.status,
        original_filename,
    )
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        try:
            os.remove(file_path)
        except FileNotFoundError:
            pass
        except OSError:
            current_app.logger.exception("Không thể dọn tệp sau lỗi lưu minh chứng.")
        flash("Không lưu được thông tin minh chứng vào cơ sở dữ liệu.", "danger")
        return redirect(url_for("evaluation.edit_form", form_id=form_id))

    flash("Tải minh chứng lên thành công.", "success")
    return redirect(url_for("evaluation.edit_form", form_id=form_id))


@evaluation_bp.post("/<int:form_id>/evidence/<int:evidence_id>/delete")
@area_representative_required
def delete_evidence(form_id: int, evidence_id: int):
    evaluation_form = _get_form_or_403(form_id)
    if evaluation_form.status not in EDITABLE_FORM_STATUSES:
        flash("Hồ sơ hiện không cho phép xóa minh chứng.", "warning")
        return redirect(url_for("evaluation.form_detail", form_id=form_id))

    evidence = Evidence.query.join(EvaluationDetail).filter(
        Evidence.id == evidence_id,
        EvaluationDetail.evaluation_form_id == evaluation_form.id,
    ).first_or_404()
    file_path = os.path.join(
        current_app.config["UPLOAD_FOLDER"],
        evidence.stored_filename,
    )
    original_filename = evidence.original_filename
    db.session.delete(evidence)
    _record_history(
        evaluation_form,
        current_user.id,
        "evidence_deleted",
        evaluation_form.status,
        original_filename,
    )
    db.session.commit()

    try:
        os.remove(file_path)
    except FileNotFoundError:
        flash("Đã xóa thông tin minh chứng; tệp trên máy chủ không còn tồn tại.", "warning")
    except OSError:
        current_app.logger.exception("Không xóa được tệp minh chứng.")
        flash("Đã xóa thông tin nhưng không xóa được tệp trên máy chủ.", "danger")
    else:
        flash("Đã xóa minh chứng.", "success")
    return redirect(url_for("evaluation.edit_form", form_id=form_id))


@evaluation_bp.get("/<int:form_id>/evidence/<int:evidence_id>/download")
@login_required
def download_evidence(form_id: int, evidence_id: int):
    evaluation_form = _get_form_or_403(form_id)
    evidence = Evidence.query.join(EvaluationDetail).filter(
        Evidence.id == evidence_id,
        EvaluationDetail.evaluation_form_id == evaluation_form.id,
    ).first_or_404()
    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        evidence.stored_filename,
        as_attachment=True,
        download_name=evidence.original_filename,
    )


@evaluation_bp.get("/<int:form_id>/evidence/<int:evidence_id>/view")
@login_required
def view_evidence(form_id: int, evidence_id: int):
    evaluation_form = _get_form_or_403(form_id)
    evidence = Evidence.query.join(EvaluationDetail).filter(
        Evidence.id == evidence_id,
        EvaluationDetail.evaluation_form_id == evaluation_form.id,
    ).first_or_404()
    extension = os.path.splitext(evidence.stored_filename)[1].lower()
    if extension == ".pdf":
        preview_type = "pdf"
    elif extension in {".jpg", ".jpeg", ".png"}:
        preview_type = "image"
    else:
        preview_type = None
    return render_template(
        "evaluation/evidence_viewer.html",
        evaluation_form=evaluation_form,
        evidence=evidence,
        preview_type=preview_type,
    )


@evaluation_bp.get(
    "/<int:form_id>/evidence/<int:evidence_id>/preview-file"
)
@login_required
def preview_evidence_file(form_id: int, evidence_id: int):
    evaluation_form = _get_form_or_403(form_id)
    evidence = Evidence.query.join(EvaluationDetail).filter(
        Evidence.id == evidence_id,
        EvaluationDetail.evaluation_form_id == evaluation_form.id,
    ).first_or_404()
    extension = os.path.splitext(evidence.stored_filename)[1].lower()
    if extension not in {".pdf", ".jpg", ".jpeg", ".png"}:
        abort(415)
    mimetype = guess_type(evidence.original_filename)[0]
    response = send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        evidence.stored_filename,
        as_attachment=False,
        download_name=evidence.original_filename,
        mimetype=mimetype,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
