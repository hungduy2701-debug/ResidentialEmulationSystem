from urllib.parse import urlparse, urljoin
from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app.extensions import db
from app.forms.auth_forms import LoginForm, ProfileForm, ChangePasswordForm
from app.models.user import User

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _is_safe_url(target: str | None) -> bool:
    """Chỉ cho phép chuyển hướng về URL nội bộ, tránh lỗ hổng Open Redirect."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        username = form.username.data.strip()
        user = User.query.filter_by(username=username).first()

        if user is None or not user.check_password(form.password.data):
            flash("Tên đăng nhập hoặc mật khẩu không chính xác.", "danger")
            return render_template("auth/login.html", form=form), 401

        if not user.is_active:
            flash("Tài khoản đã bị khóa. Vui lòng liên hệ cán bộ phường.", "danger")
            return render_template("auth/login.html", form=form), 403

        login_user(user, remember=form.remember_me.data)
        flash(f"Xin chào, {user.full_name}!", "success")

        next_page = request.args.get("next")
        if _is_safe_url(next_page):
            return redirect(next_page)
        return redirect(url_for("main.dashboard"))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Bạn đã đăng xuất khỏi hệ thống.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    profile_form = ProfileForm(obj=current_user)
    password_form = ChangePasswordForm()

    if "submit_profile" in request.form and profile_form.validate_on_submit():
        new_email = profile_form.email.data.strip() if profile_form.email.data else None
        if new_email:
            existing = User.query.filter(
                User.email == new_email,
                User.id != current_user.id,
            ).first()
            if existing:
                flash("Email này đã được sử dụng bởi tài khoản khác.", "danger")
                return render_template(
                    "auth/profile.html",
                    profile_form=profile_form,
                    password_form=password_form,
                )

        current_user.full_name = profile_form.full_name.data.strip()
        current_user.email = new_email
        current_user.phone = profile_form.phone.data.strip() if profile_form.phone.data else None
        db.session.commit()
        flash("Cập nhật thông tin cá nhân thành công.", "success")
        return redirect(url_for("auth.profile"))

    if "submit_password" in request.form and password_form.validate_on_submit():
        if not current_user.check_password(password_form.current_password.data):
            flash("Mật khẩu hiện tại không chính xác.", "danger")
        elif password_form.current_password.data == password_form.new_password.data:
            flash("Mật khẩu mới phải khác mật khẩu hiện tại.", "warning")
        else:
            current_user.set_password(password_form.new_password.data)
            db.session.commit()
            flash("Đổi mật khẩu thành công.", "success")
            return redirect(url_for("auth.profile"))

    return render_template(
        "auth/profile.html",
        profile_form=profile_form,
        password_form=password_form,
    )
