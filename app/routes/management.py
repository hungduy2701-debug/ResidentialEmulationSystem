from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from wtforms import SelectChoice

from app.constants import (
    CRITERION_RULE_NONE,
    FORM_STATUS_DRAFT,
    FORM_STATUS_NEEDS_REVISION,
    PERIOD_STATUS_LABELS,
    criterion_number,
    inferred_criterion_rule,
)
from app.extensions import db
from app.forms.management_forms import (
    CriterionForm,
    EvaluationPeriodForm,
    ResidentialAreaForm,
)
from app.models import (
    Criterion,
    EvaluationDetail,
    EvaluationForm,
    EvaluationHistory,
    EvaluationPeriod,
    Notification,
    ResidentialArea,
)
from app.utils.decorators import ward_officer_required

management_bp = Blueprint("management", __name__, url_prefix="/manage")
PAGE_SIZE = 10


def _page_number() -> int:
    return max(1, request.args.get("page", 1, type=int))


def _area_values(form: ResidentialAreaForm) -> dict:
    return {
        "code": form.code.data.strip().upper(),
        "name": form.name.data.strip(),
        "leader_name": form.leader_name.data.strip() if form.leader_name.data else None,
        "leader_phone": form.leader_phone.data.strip() if form.leader_phone.data else None,
        "household_count": form.household_count.data,
        "address": form.address.data.strip() if form.address.data else None,
        "description": form.description.data.strip() if form.description.data else None,
        "is_active": form.is_active.data,
    }


def _area_code_exists(code: str, area_id: int | None = None) -> bool:
    query = ResidentialArea.query.filter_by(code=code)
    if area_id is not None:
        query = query.filter(ResidentialArea.id != area_id)
    return db.session.query(query.exists()).scalar()


@management_bp.get("/areas")
@ward_officer_required
def residential_areas():
    search = request.args.get("q", "").strip()
    query = ResidentialArea.query
    if search:
        term = f"%{search}%"
        query = query.filter(
            or_(
                ResidentialArea.code.ilike(term),
                ResidentialArea.name.ilike(term),
                ResidentialArea.leader_name.ilike(term),
            )
        )
    areas = query.order_by(ResidentialArea.code).paginate(
        page=_page_number(),
        per_page=PAGE_SIZE,
        error_out=False,
    )
    return render_template("management/areas.html", areas=areas, search=search)


@management_bp.route("/areas/new", methods=["GET", "POST"])
@ward_officer_required
def new_residential_area():
    form = ResidentialAreaForm()
    if form.validate_on_submit():
        values = _area_values(form)
        if _area_code_exists(values["code"]):
            form.code.errors.append("Mã khu dân cư này đã được sử dụng.")
        else:
            area = ResidentialArea(**values)
            db.session.add(area)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                form.code.errors.append("Mã khu dân cư này đã được sử dụng.")
            else:
                flash("Thêm khu dân cư thành công.", "success")
                return redirect(url_for("management.residential_areas"))
    return render_template(
        "management/area_form.html",
        form=form,
        page_heading="Thêm khu dân cư",
    )


@management_bp.route("/areas/<int:area_id>/edit", methods=["GET", "POST"])
@ward_officer_required
def edit_residential_area(area_id: int):
    area = db.get_or_404(ResidentialArea, area_id)
    form = ResidentialAreaForm(obj=area)
    if form.validate_on_submit():
        values = _area_values(form)
        if _area_code_exists(values["code"], area.id):
            form.code.errors.append("Mã khu dân cư này đã được sử dụng.")
        else:
            for key, value in values.items():
                setattr(area, key, value)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                form.code.errors.append("Mã khu dân cư này đã được sử dụng.")
            else:
                flash("Cập nhật khu dân cư thành công.", "success")
                return redirect(url_for("management.residential_areas"))
    return render_template(
        "management/area_form.html",
        form=form,
        page_heading="Cập nhật khu dân cư",
        area=area,
    )


@management_bp.post("/areas/<int:area_id>/delete")
@ward_officer_required
def delete_residential_area(area_id: int):
    area = db.get_or_404(ResidentialArea, area_id)
    if area.users.count() or area.evaluation_forms.count():
        flash(
            "Không thể xóa khu dân cư đang được gán tài khoản hoặc có hồ sơ bình xét.",
            "danger",
        )
    else:
        db.session.delete(area)
        db.session.commit()
        flash("Đã xóa khu dân cư.", "success")
    return redirect(url_for("management.residential_areas"))


@management_bp.get("/periods")
@ward_officer_required
def evaluation_periods():
    search = request.args.get("q", "").strip()
    query = EvaluationPeriod.query
    if search:
        term = f"%{search}%"
        query = query.filter(
            or_(
                EvaluationPeriod.name.ilike(term),
                EvaluationPeriod.year.cast(db.String).ilike(term),
            )
        )
    periods = query.order_by(
        EvaluationPeriod.year.desc(),
        EvaluationPeriod.start_date.desc(),
    ).paginate(page=_page_number(), per_page=PAGE_SIZE, error_out=False)
    return render_template(
        "management/periods.html",
        periods=periods,
        search=search,
        period_status_labels=PERIOD_STATUS_LABELS,
    )


@management_bp.route("/periods/new", methods=["GET", "POST"])
@ward_officer_required
def new_evaluation_period():
    form = EvaluationPeriodForm()
    if form.validate_on_submit():
        period = EvaluationPeriod(
            name=form.name.data.strip(),
            year=form.year.data,
            start_date=form.start_date.data,
            end_date=form.end_date.data,
            status=form.status.data,
            description=form.description.data.strip() if form.description.data else None,
            created_by_id=current_user.id,
        )
        db.session.add(period)
        db.session.commit()
        flash("Tạo đợt bình xét thành công.", "success")
        return redirect(url_for("management.evaluation_periods"))
    return render_template(
        "management/period_form.html",
        form=form,
        page_heading="Tạo đợt bình xét",
    )


@management_bp.route("/periods/<int:period_id>/edit", methods=["GET", "POST"])
@ward_officer_required
def edit_evaluation_period(period_id: int):
    period = db.get_or_404(EvaluationPeriod, period_id)
    form = EvaluationPeriodForm(obj=period)
    if form.validate_on_submit():
        period.name = form.name.data.strip()
        period.year = form.year.data
        period.start_date = form.start_date.data
        period.end_date = form.end_date.data
        period.status = form.status.data
        period.description = form.description.data.strip() if form.description.data else None
        db.session.commit()
        flash("Cập nhật đợt bình xét thành công.", "success")
        return redirect(url_for("management.evaluation_periods"))
    return render_template(
        "management/period_form.html",
        form=form,
        page_heading="Cập nhật đợt bình xét",
        period=period,
    )


@management_bp.post("/periods/<int:period_id>/delete")
@ward_officer_required
def delete_evaluation_period(period_id: int):
    period = db.get_or_404(EvaluationPeriod, period_id)
    if period.evaluation_forms.count():
        flash("Không thể xóa đợt bình xét đã có hồ sơ.", "danger")
    else:
        Notification.query.filter_by(evaluation_period_id=period.id).delete(
            synchronize_session=False
        )
        db.session.delete(period)
        db.session.commit()
        flash("Đã xóa đợt bình xét và các tiêu chí trực thuộc.", "success")
    return redirect(url_for("management.evaluation_periods"))


def _criterion_form(periods, obj=None) -> CriterionForm:
    form = CriterionForm(obj=obj)
    form.evaluation_period_id.choices = [
        SelectChoice(
            value=str(period.id),
            label=f"{period.year} — {period.name}",
        )
        for period in periods
    ]
    return form


@management_bp.get("/criteria")
@ward_officer_required
def criteria():
    periods = EvaluationPeriod.query.order_by(
        EvaluationPeriod.year.desc(),
        EvaluationPeriod.start_date.desc(),
    ).all()
    selected_period_id = request.args.get("period_id", type=int)
    search = request.args.get("q", "").strip()
    query = Criterion.query.join(EvaluationPeriod)
    if selected_period_id:
        query = query.filter(Criterion.evaluation_period_id == selected_period_id)
    if search:
        term = f"%{search}%"
        query = query.filter(
            or_(
                Criterion.code.ilike(term),
                Criterion.group_name.ilike(term),
                Criterion.name.ilike(term),
            )
        )
    criterion_page = query.order_by(
        EvaluationPeriod.year.desc(),
        Criterion.display_order,
        Criterion.id,
    ).paginate(page=_page_number(), per_page=PAGE_SIZE, error_out=False)
    return render_template(
        "management/criteria.html",
        criteria=criterion_page,
        periods=periods,
        selected_period_id=selected_period_id,
        search=search,
    )


@management_bp.route("/criteria/new", methods=["GET", "POST"])
@ward_officer_required
def new_criterion():
    periods = EvaluationPeriod.query.order_by(
        EvaluationPeriod.year.desc(),
        EvaluationPeriod.start_date.desc(),
    ).all()
    if not periods:
        flash("Hãy tạo đợt bình xét trước khi thêm tiêu chí.", "warning")
        return redirect(url_for("management.new_evaluation_period"))

    form = _criterion_form(periods)
    selected_period_id = request.args.get("period_id", type=int)
    if request.method == "GET":
        period_ids = {period.id for period in periods}
        default_period_id = (
            selected_period_id
            if selected_period_id in period_ids
            else periods[0].id
        )
        form.evaluation_period_id.data = default_period_id
        last_order = (
            db.session.query(func.max(Criterion.display_order))
            .filter(Criterion.evaluation_period_id == default_period_id)
            .scalar()
            or 0
        )
        form.display_order.data = last_order + 1

    if form.validate_on_submit():
        criterion_text = " ".join(
            part
            for part in (form.name.data or "", form.description.data or "")
            if part
        )
        rule_number = criterion_number(form.code.data, criterion_text)
        duplicate = Criterion.query.filter_by(
            evaluation_period_id=form.evaluation_period_id.data,
            code=form.code.data.strip(),
        ).first()
        if duplicate:
            form.code.errors.append("Mã tiêu chí đã tồn tại trong đợt bình xét này.")
        else:
            criterion = Criterion(
                evaluation_period_id=form.evaluation_period_id.data,
                code=form.code.data.strip(),
                group_name=form.group_name.data.strip(),
                name=form.name.data.strip(),
                description=(
                    form.description.data.strip() if form.description.data else None
                ),
                max_score=form.max_score.data,
                display_order=form.display_order.data,
                evaluation_rule=form.evaluation_rule.data,
                threshold_value=(
                    form.threshold_value.data
                    if (
                        form.evaluation_rule.data != CRITERION_RULE_NONE
                        and rule_number != 10
                    )
                    else None
                ),
                require_evidence=form.require_evidence.data,
                is_active=form.is_active.data,
            )
            if rule_number == 10:
                criterion.evaluation_rule = CRITERION_RULE_NONE
            elif criterion.evaluation_rule == CRITERION_RULE_NONE:
                inferred_rule = inferred_criterion_rule(
                    criterion.code,
                    criterion_text,
                )
                if inferred_rule:
                    criterion.evaluation_rule, inferred_threshold = inferred_rule
                    criterion.threshold_value = inferred_threshold
            db.session.add(criterion)
            try:
                db.session.flush()
                if criterion.is_active:
                    evaluation_forms = EvaluationForm.query.filter_by(
                        evaluation_period_id=criterion.evaluation_period_id
                    ).all()
                    for evaluation_form in evaluation_forms:
                        if evaluation_form.details.filter_by(
                            criterion_id=criterion.id
                        ).first():
                            continue

                        evaluation_form.details.append(
                            EvaluationDetail(
                                criterion_id=criterion.id,
                                self_score=0,
                            )
                        )
                        from_status = evaluation_form.status
                        note = (
                            f"Đã bổ sung tiêu chí {criterion.code} - {criterion.name}; "
                            "đề nghị khu dân cư cập nhật hồ sơ và cán bộ xét duyệt lại."
                        )
                        needs_rereview = evaluation_form.status not in {
                            FORM_STATUS_DRAFT,
                            FORM_STATUS_NEEDS_REVISION,
                        }
                        if needs_rereview:
                            evaluation_form.status = FORM_STATUS_NEEDS_REVISION
                            evaluation_form.award_title = None
                            evaluation_form.award_grade = None
                            evaluation_form.grading_note = None
                            evaluation_form.reviewed_by_id = None
                            evaluation_form.reviewed_at = None
                            evaluation_form.officer_note = note
                        evaluation_form.recalculate_scores()
                        if needs_rereview:
                            evaluation_form.total_final_score = None
                        db.session.add(
                            EvaluationHistory(
                                evaluation_form=evaluation_form,
                                actor_id=current_user.id,
                                action="criterion_added",
                                from_status=from_status,
                                to_status=evaluation_form.status,
                                note=note,
                            )
                        )
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                form.code.errors.append(
                    "Mã tiêu chí đã tồn tại trong đợt bình xét này."
                )
            else:
                flash("Thêm tiêu chí thành công.", "success")
                return redirect(
                    url_for(
                        "management.criteria",
                        period_id=criterion.evaluation_period_id,
                    )
                )
    return render_template(
        "management/criterion_form.html",
        form=form,
        page_heading="Thêm tiêu chí",
    )


@management_bp.route("/criteria/<int:criterion_id>/edit", methods=["GET", "POST"])
@ward_officer_required
def edit_criterion(criterion_id: int):
    criterion = db.get_or_404(Criterion, criterion_id)
    periods = EvaluationPeriod.query.order_by(
        EvaluationPeriod.year.desc(),
        EvaluationPeriod.start_date.desc(),
    ).all()
    form = _criterion_form(periods, obj=criterion)
    criterion_text = " ".join(
        part
        for part in (criterion.name, criterion.description or "")
        if part
    )
    current_rule_number = criterion_number(criterion.code, criterion_text)
    if request.method == "GET" and current_rule_number == 10:
        form.evaluation_rule.data = CRITERION_RULE_NONE
        form.threshold_value.data = None
    elif request.method == "GET" and criterion.evaluation_rule == CRITERION_RULE_NONE:
        inferred_rule = inferred_criterion_rule(criterion.code, criterion_text)
        if inferred_rule:
            form.evaluation_rule.data, form.threshold_value.data = inferred_rule
    if form.validate_on_submit():
        has_evaluation_details = criterion.evaluation_details.count() > 0
        if (
            has_evaluation_details
            and form.evaluation_period_id.data != criterion.evaluation_period_id
        ):
            form.evaluation_period_id.errors.append(
                "Không thể chuyển tiêu chí đã có dữ liệu chấm điểm sang đợt khác."
            )
        else:
            submitted_text = " ".join(
                part
                for part in (
                    form.name.data or "",
                    form.description.data or "",
                )
                if part
            )
            submitted_rule_number = criterion_number(
                form.code.data,
                submitted_text,
            )
            duplicate = Criterion.query.filter(
                Criterion.evaluation_period_id == form.evaluation_period_id.data,
                Criterion.code == form.code.data.strip(),
                Criterion.id != criterion.id,
            ).first()
            if duplicate:
                form.code.errors.append(
                    "Mã tiêu chí đã tồn tại trong đợt bình xét này."
                )
            else:
                score_exceeds_new_max = (
                    has_evaluation_details
                    and criterion.evaluation_details.filter(
                        or_(
                            EvaluationDetail.self_score > form.max_score.data,
                            EvaluationDetail.officer_score > form.max_score.data,
                        )
                    ).first()
                    is not None
                )
                if score_exceeds_new_max:
                    form.max_score.errors.append(
                        "Điểm tối đa không được thấp hơn điểm đã chấm."
                    )
                else:
                    criterion.evaluation_period_id = form.evaluation_period_id.data
                    criterion.code = form.code.data.strip()
                    criterion.group_name = form.group_name.data.strip()
                    criterion.name = form.name.data.strip()
                    criterion.description = (
                        form.description.data.strip() if form.description.data else None
                    )
                    criterion.max_score = form.max_score.data
                    criterion.display_order = form.display_order.data
                    criterion.evaluation_rule = (
                        CRITERION_RULE_NONE
                        if submitted_rule_number == 10
                        else form.evaluation_rule.data
                    )
                    criterion.threshold_value = (
                        form.threshold_value.data
                        if (
                            criterion.evaluation_rule != CRITERION_RULE_NONE
                            and submitted_rule_number != 10
                        )
                        else None
                    )
                    criterion.require_evidence = form.require_evidence.data
                    criterion.is_active = form.is_active.data
                    try:
                        db.session.commit()
                    except IntegrityError:
                        db.session.rollback()
                        form.code.errors.append(
                            "Mã tiêu chí đã tồn tại trong đợt bình xét này."
                        )
                    else:
                        flash("Cập nhật tiêu chí thành công.", "success")
                        return redirect(
                            url_for(
                                "management.criteria",
                                period_id=criterion.evaluation_period_id,
                            )
                        )
    return render_template(
        "management/criterion_form.html",
        form=form,
        page_heading="Cập nhật tiêu chí",
        criterion=criterion,
    )


@management_bp.post("/criteria/<int:criterion_id>/delete")
@ward_officer_required
def delete_criterion(criterion_id: int):
    criterion = db.get_or_404(Criterion, criterion_id)
    period_id = criterion.evaluation_period_id
    if criterion.evaluation_details.count():
        flash("Không thể xóa tiêu chí đã được dùng trong hồ sơ.", "danger")
    else:
        db.session.delete(criterion)
        db.session.commit()
        flash("Đã xóa tiêu chí.", "success")
    return redirect(url_for("management.criteria", period_id=period_id))
