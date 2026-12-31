from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Length, Email, Optional, EqualTo


class LoginForm(FlaskForm):
    """Biểu mẫu đăng nhập có bảo vệ CSRF."""

    username = StringField(
        "Tên đăng nhập",
        validators=[
            DataRequired(message="Vui lòng nhập tên đăng nhập."),
            Length(min=3, max=80, message="Tên đăng nhập từ 3 đến 80 ký tự."),
        ],
    )
    password = PasswordField(
        "Mật khẩu",
        validators=[
            DataRequired(message="Vui lòng nhập mật khẩu."),
        ],
    )
    remember_me = BooleanField("Ghi nhớ đăng nhập")
    submit = SubmitField("Đăng nhập")


class ProfileForm(FlaskForm):
    """Biểu mẫu cập nhật thông tin cá nhân."""

    full_name = StringField(
        "Họ và tên",
        validators=[
            DataRequired(message="Vui lòng nhập họ và tên."),
            Length(min=2, max=120, message="Họ và tên từ 2 đến 120 ký tự."),
        ],
    )
    email = StringField(
        "Email",
        validators=[
            Optional(),
            Email(message="Địa chỉ email không hợp lệ."),
            Length(max=120),
        ],
    )
    phone = StringField(
        "Số điện thoại",
        validators=[
            Optional(),
            Length(max=20, message="Số điện thoại tối đa 20 ký tự."),
        ],
    )
    submit_profile = SubmitField("Lưu thay đổi")


class ChangePasswordForm(FlaskForm):
    """Biểu mẫu đổi mật khẩu."""

    current_password = PasswordField(
        "Mật khẩu hiện tại",
        validators=[DataRequired(message="Vui lòng nhập mật khẩu hiện tại.")],
    )
    new_password = PasswordField(
        "Mật khẩu mới",
        validators=[
            DataRequired(message="Vui lòng nhập mật khẩu mới."),
            Length(min=6, max=128, message="Mật khẩu mới tối thiểu 6 ký tự."),
        ],
    )
    confirm_password = PasswordField(
        "Xác nhận mật khẩu mới",
        validators=[
            DataRequired(message="Vui lòng nhập lại mật khẩu mới."),
            EqualTo("new_password", message="Mật khẩu xác nhận không khớp."),
        ],
    )
    submit_password = SubmitField("Đổi mật khẩu")
