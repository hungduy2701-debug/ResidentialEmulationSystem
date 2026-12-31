from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models import Notification
from app.utils.decorators import area_representative_required

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")
PAGE_SIZE = 10


@notifications_bp.get("/")
@area_representative_required
def notification_list():
    notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .paginate(
            page=max(1, request.args.get("page", 1, type=int)),
            per_page=PAGE_SIZE,
            error_out=False,
        )
    )
    return render_template(
        "notifications/list.html",
        notifications=notifications,
    )


@notifications_bp.post("/<int:notification_id>/read")
@area_representative_required
def mark_notification_read(notification_id: int):
    notification = Notification.query.filter_by(
        id=notification_id,
        user_id=current_user.id,
    ).first()
    if notification is None:
        abort(404)
    notification.is_read = True
    db.session.commit()
    return redirect(url_for("notifications.notification_list"))
