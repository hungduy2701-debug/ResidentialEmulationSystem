import os
from datetime import timezone, timedelta
from flask import Flask
from config import config_by_name
from app.extensions import db, migrate, login_manager, csrf
from app.errors import register_error_handlers

VN_TZ = timezone(timedelta(hours=7))


def create_app(
    config_name: str | None = None,
    test_config: dict[str, object] | None = None,
) -> Flask:
    """App Factory khởi tạo ứng dụng Flask."""
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "default")

    app = Flask(__name__)
    app.config.from_object(config_by_name.get(config_name, config_by_name["default"]))
    if test_config is not None:
        app.config.update(test_config)

    # Đảm bảo thư mục upload tồn tại
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Khởi tạo extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Import models để Flask-Migrate nhận diện đầy đủ các bảng
    from app import models  # noqa: F401
    from app.models import Notification
    from app.utils.notifications import notify_representatives_of_open_periods
    from app.utils.period_status import advance_expired_periods

    @app.before_request
    def update_periods_and_create_notifications():
        advance_expired_periods()
        notify_representatives_of_open_periods()

    @app.context_processor
    def inject_unread_notification_count():
        from flask_login import current_user

        if current_user.is_authenticated and current_user.is_area_representative:
            unread_notification_count = Notification.query.filter_by(
                user_id=current_user.id,
                is_read=False,
            ).count()
        else:
            unread_notification_count = 0
        return {"unread_notification_count": unread_notification_count}

    # Bộ lọc hiển thị ngày giờ Việt Nam
    @app.template_filter("vn_datetime")
    def vn_datetime_filter(dt):
        if dt is None:
            return "—"
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(VN_TZ).strftime("%d/%m/%Y %H:%M")

    @app.template_filter("vn_date")
    def vn_date_filter(d):
        if d is None:
            return "—"
        return d.strftime("%d/%m/%Y")

    # Đăng ký trang lỗi
    register_error_handlers(app)

    # Đăng ký Blueprints
    from app.routes.auth import auth_bp
    from app.routes.main import main_bp
    from app.routes.management import management_bp
    from app.routes.evaluation import evaluation_bp
    from app.routes.notifications import notifications_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(management_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(notifications_bp)

    return app
