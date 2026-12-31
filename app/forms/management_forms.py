from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    IntegerField,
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
    ValidationError,
)

from app.constants import (
    CRITERION_RULE_CHOICES,
    CRITERION_RULE_MIN_PERCENT,
    CRITERION_RULE_NONE,
    PERIOD_STATUS_DRAFT,
    PERIOD_STATUS_LABELS,
)


class ResidentialAreaForm(FlaskForm):
    code = StringField(
        "Mã khu dân cư",
        validators=[DataRequired(), Length(max=30)],
    )
    name = StringField(
        "Tên khu dân cư",
        validators=[DataRequired(), Length(max=150)],
    )
    leader_name = StringField("Người đại diện", validators=[Optional(), Length(max=120)])
    leader_phone = StringField(
        "Số điện thoại",
        validators=[Optional(), Length(max=20)],
    )
    household_count = IntegerField(
        "Số hộ dân",
        validators=[InputRequired(), NumberRange(min=0)],
    )
    address = StringField("Địa chỉ", validators=[Optional(), Length(max=255)])
    description = TextAreaField("Ghi chú", validators=[Optional()])
    is_active = BooleanField("Đang hoạt động", default=True)
    submit = SubmitField("Lưu khu dân cư")


class EvaluationPeriodForm(FlaskForm):
    name = StringField("Tên đợt bình xét", validators=[DataRequired(), Length(max=150)])
    year = IntegerField(
        "Năm bình xét",
        validators=[InputRequired(), NumberRange(min=2000, max=2100)],
    )
    start_date = DateField("Ngày bắt đầu", validators=[InputRequired()])
    end_date = DateField("Ngày kết thúc", validators=[InputRequired()])
    status = SelectField(
        "Trạng thái",
        coerce=str,
        validators=[DataRequired()],
        default=PERIOD_STATUS_DRAFT,
    )
    description = TextAreaField("Mô tả", validators=[Optional()])
    submit = SubmitField("Lưu đợt bình xét")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status.choices = [
            SelectChoice(value=value, label=label)
            for value, label in PERIOD_STATUS_LABELS.items()
        ]

    def validate_end_date(self, field):
        if self.start_date.data and field.data and field.data < self.start_date.data:
            raise ValidationError("Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.")


class CriterionForm(FlaskForm):
    evaluation_period_id = SelectField(
        "Đợt bình xét",
        coerce=int,
        validators=[InputRequired()],
    )
    code = StringField("Mã tiêu chí", validators=[DataRequired(), Length(max=30)])
    group_name = StringField("Nhóm tiêu chí", validators=[DataRequired(), Length(max=150)])
    name = StringField("Tên tiêu chí", validators=[DataRequired(), Length(max=255)])
    description = TextAreaField("Mô tả", validators=[Optional()])
    max_score = DecimalField(
        "Điểm tối đa",
        places=2,
        validators=[
            InputRequired(),
            NumberRange(min=Decimal("0.01"), max=Decimal("9999.99")),
        ],
    )
    display_order = IntegerField(
        "Thứ tự hiển thị",
        validators=[InputRequired(), NumberRange(min=1)],
        default=1,
    )
    evaluation_rule = SelectField(
        "Quy tắc điểm liệt",
        coerce=str,
        validators=[DataRequired()],
        default=CRITERION_RULE_NONE,
    )
    threshold_value = DecimalField(
        "Tỷ lệ tối thiểu (%)",
        places=2,
        validators=[
            Optional(),
            NumberRange(min=Decimal("0.01"), max=Decimal("100")),
        ],
    )
    require_evidence = BooleanField("Bắt buộc có minh chứng")
    is_active = BooleanField("Đang áp dụng", default=True)
    submit = SubmitField("Lưu tiêu chí")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.evaluation_rule.choices = [
            SelectChoice(value=value, label=label)
            for value, label in CRITERION_RULE_CHOICES.items()
        ]

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators=extra_validators)
        if (
            self.evaluation_rule.data == CRITERION_RULE_MIN_PERCENT
            and self.threshold_value.data is None
        ):
            self.threshold_value.errors.append(
                "Nhập tỷ lệ tối thiểu cho quy tắc này."
            )
            valid = False
        return valid
