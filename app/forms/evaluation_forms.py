from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DecimalField,
    FieldList,
    FileField,
    Form,
    FormField,
    HiddenField,
    SelectChoice,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
)

from app.constants import AWARD_TITLE_CHOICES

AWARD_TITLE_SELECT_CHOICES = [
    SelectChoice(value=value, label=label)
    for value, label in AWARD_TITLE_CHOICES
]


class EvaluationCreateForm(FlaskForm):
    evaluation_period_id = SelectField(
        "Đợt bình xét",
        coerce=int,
        validators=[InputRequired()],
    )
    proposed_title = SelectField(
        "Danh hiệu đề xuất",
        choices=AWARD_TITLE_SELECT_CHOICES,
        coerce=str,
        validators=[Optional()],
    )
    summary = TextAreaField("Tóm tắt thành tích", validators=[Optional()])
    submit = SubmitField("Tạo hồ sơ")


class EvaluationDetailInputForm(Form):
    criterion_id = HiddenField(validators=[DataRequired()])
    self_score = DecimalField(
        "Điểm tự chấm",
        places=2,
        validators=[
            InputRequired(),
            NumberRange(min=Decimal("0")),
        ],
    )
    self_note = TextAreaField("Giải trình", validators=[Optional()])


class EvaluationEditForm(FlaskForm):
    proposed_title = SelectField(
        "Danh hiệu đề xuất",
        choices=AWARD_TITLE_SELECT_CHOICES,
        coerce=str,
        validators=[Optional()],
    )
    summary = TextAreaField("Tóm tắt thành tích", validators=[Optional()])
    details = FieldList(FormField(EvaluationDetailInputForm), min_entries=0)
    submit = SubmitField("Lưu hồ sơ")


class EvaluationSubmitForm(FlaskForm):
    submit = SubmitField("Nộp hồ sơ")


class OfficerDetailInputForm(Form):
    detail_id = HiddenField(validators=[DataRequired()])
    officer_score = DecimalField(
        "Điểm cán bộ chấm",
        places=2,
        validators=[Optional(), NumberRange(min=Decimal("0"))],
    )
    officer_note = TextAreaField("Nhận xét", validators=[Optional()])
    actual_percentage = DecimalField(
        "Tỷ lệ thực tế (%)",
        places=2,
        validators=[
            Optional(),
            NumberRange(min=Decimal("0"), max=Decimal("100")),
        ],
    )
    critical_violation = BooleanField("Có vi phạm điểm liệt tuyệt đối")


class EvaluationReviewForm(FlaskForm):
    officer_note = TextAreaField(
        "Nhận xét của cán bộ",
        validators=[Optional(), Length(max=5000)],
    )
    details = FieldList(FormField(OfficerDetailInputForm), min_entries=0)
    save_review = SubmitField("Lưu kết quả kiểm tra")
    request_revision = SubmitField("Yêu cầu bổ sung")
    complete_review = SubmitField("Đã kiểm tra hồ sơ")
    reject = SubmitField("Từ chối")


class EvidenceUploadForm(FlaskForm):
    file = FileField("Tệp minh chứng", validators=[DataRequired()])
    description = StringField(
        "Mô tả minh chứng",
        validators=[Optional(), Length(max=255)],
    )
