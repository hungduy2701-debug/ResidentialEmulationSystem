from functools import wraps
from flask import abort
from flask_login import current_user, login_required


def roles_required(*role_codes: str):
    """Kiểm tra người dùng đã đăng nhập và có một trong các vai trò được phép."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped_view(*args, **kwargs):
            user_role = current_user.role.code if current_user.role else None
            if user_role not in role_codes:
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped_view

    return decorator


def ward_officer_required(view_func):
    """Chỉ cho phép Cán bộ phường truy cập."""
    return roles_required("ward_officer")(view_func)


def area_representative_required(view_func):
    """Chỉ cho phép Đại diện khu dân cư truy cập."""
    return roles_required("area_representative")(view_func)


def can_access_form(user, form) -> bool:
    """Kiểm tra quyền xem hồ sơ: Cán bộ phường xem tất cả, đại diện chỉ xem khu của mình."""
    if not user or not user.is_authenticated:
        return False
    if user.is_ward_officer:
        return True
    if user.is_area_representative:
        return (
            user.residential_area_id is not None
            and form.residential_area_id == user.residential_area_id
        )
    return False
