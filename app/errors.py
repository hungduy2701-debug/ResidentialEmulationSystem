from flask import Flask, render_template


def register_error_handlers(app: Flask) -> None:
    """Đăng ký các trang lỗi thân thiện cho ứng dụng."""

    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found_error(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def file_too_large_error(error):
        max_mb = app.config.get("MAX_MB", 10)
        return render_template("errors/413.html", max_mb=max_mb), 413

    @app.errorhandler(500)
    def internal_error(error):
        from app.extensions import db

        db.session.rollback()
        return render_template("errors/500.html"), 500
