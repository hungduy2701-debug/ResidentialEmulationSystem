"""Các hằng số trạng thái và nhãn tiếng Việt dùng chung toàn hệ thống."""
import re


PERIOD_STATUS_DRAFT = "draft"
PERIOD_STATUS_OPEN = "open"
PERIOD_STATUS_REVIEWING = "reviewing"
PERIOD_STATUS_CLOSED = "closed"

PERIOD_STATUS_LABELS = {
    PERIOD_STATUS_DRAFT: "Nháp",
    PERIOD_STATUS_OPEN: "Đang mở nộp hồ sơ",
    PERIOD_STATUS_REVIEWING: "Đang kiểm tra",
    PERIOD_STATUS_CLOSED: "Đã kết thúc",
}

PERIOD_STATUS_BADGES = {
    PERIOD_STATUS_DRAFT: "secondary",
    PERIOD_STATUS_OPEN: "success",
    PERIOD_STATUS_REVIEWING: "warning text-dark",
    PERIOD_STATUS_CLOSED: "dark",
}

FORM_STATUS_DRAFT = "draft"
FORM_STATUS_SUBMITTED = "submitted"
FORM_STATUS_NEEDS_REVISION = "needs_revision"
FORM_STATUS_UNDER_REVIEW = "under_review"
FORM_STATUS_APPROVED = "approved"
FORM_STATUS_REJECTED = "rejected"

AWARD_GRADE_EXCELLENT = "excellent"
AWARD_GRADE_GOOD = "good"
AWARD_GRADE_NOT_ACHIEVED = "not_achieved"

AWARD_GRADE_LABELS = {
    AWARD_GRADE_EXCELLENT: "Xuất sắc",
    AWARD_GRADE_GOOD: "Khá",
    AWARD_GRADE_NOT_ACHIEVED: "Không đạt",
}

FORM_STATUS_LABELS = {
    FORM_STATUS_DRAFT: "Bản nháp",
    FORM_STATUS_SUBMITTED: "Đã nộp",
    FORM_STATUS_NEEDS_REVISION: "Yêu cầu bổ sung",
    FORM_STATUS_UNDER_REVIEW: "Đang kiểm tra",
    FORM_STATUS_APPROVED: "Đã phê duyệt",
    FORM_STATUS_REJECTED: "Không đạt",
}

FORM_STATUS_BADGES = {
    FORM_STATUS_DRAFT: "secondary",
    FORM_STATUS_SUBMITTED: "primary",
    FORM_STATUS_NEEDS_REVISION: "warning text-dark",
    FORM_STATUS_UNDER_REVIEW: "info text-dark",
    FORM_STATUS_APPROVED: "success",
    FORM_STATUS_REJECTED: "danger",
}

# Danh hiệu thi đua tham khảo
AWARD_TITLE_CHOICES = [
    ("", "-- Chưa xếp danh hiệu --"),
    ("Khu dân cư văn hóa tiêu biểu", "Khu dân cư văn hóa tiêu biểu"),
    ("Khu dân cư văn hóa", "Khu dân cư văn hóa"),
    ("Khu dân cư tiên tiến", "Khu dân cư tiên tiến"),
    ("Chưa đạt danh hiệu", "Chưa đạt danh hiệu"),
]

CRITERION_RULE_NONE = "none"
CRITERION_RULE_MIN_PERCENT = "min_percent"
CRITERION_RULE_CRITICAL_VIOLATION = "critical_violation"

CRITERION_RULE_CHOICES = {
    CRITERION_RULE_NONE: "Không có điểm liệt riêng",
    CRITERION_RULE_MIN_PERCENT: "Tỷ lệ thực tế tối thiểu",
    CRITERION_RULE_CRITICAL_VIOLATION: "Vi phạm tuyệt đối",
}

CRITERION_RULES_BY_NUMBER = {
    2: (CRITERION_RULE_MIN_PERCENT, 85),
    4: (CRITERION_RULE_CRITICAL_VIOLATION, None),
    5: (CRITERION_RULE_CRITICAL_VIOLATION, None),
    7: (CRITERION_RULE_CRITICAL_VIOLATION, None),
    9: (CRITERION_RULE_MIN_PERCENT, 100),
    11: (CRITERION_RULE_CRITICAL_VIOLATION, None),
}


CRITERION_NUMBER_BY_TEXT = (
    (1, ("thực hiện dân chủ ở cơ sở",)),
    (2, ("hòa giải thành",)),
    (3, ("sự hài lòng của nhân dân",)),
    (4, ("an ninh, trật tự xã hội",)),
    (5, ("người yếu thế", "bạo lực gia đình", "xâm hại phụ nữ")),
    (6, ("hoạt động tự quản cộng đồng",)),
    (7, ("hộ nghèo mới", "phát triển kinh tế, giảm nghèo")),
    (8, ("môi trường cảnh quan",)),
    (9, ("trẻ em trong độ tuổi", "đến trường")),
    (10, ("gia đình văn hóa",)),
    (11, ("mê tín dị đoan", "nếp sống văn minh")),
    (12, ("chăm lo an sinh xã hội",)),
)


def inferred_criterion_rule(
    code: str,
    criterion_text: str | None = None,
) -> tuple[str, int | None] | None:
    number = criterion_number(code, criterion_text)
    if number is None:
        return None
    return CRITERION_RULES_BY_NUMBER.get(number)


def criterion_number(
    code: str,
    criterion_text: str | None = None,
) -> int | None:
    normalized_text = (criterion_text or "").casefold()
    for number, keywords in CRITERION_NUMBER_BY_TEXT:
        if any(keyword in normalized_text for keyword in keywords):
            return number
    match = re.search(r"(\d+)$", (code or "").strip())
    return int(match.group(1)) if match else None


# Các trạng thái cho phép đại diện khu dân cư chỉnh sửa hồ sơ
EDITABLE_FORM_STATUSES = {FORM_STATUS_DRAFT, FORM_STATUS_NEEDS_REVISION}

HISTORY_ACTION_LABELS = {
    "created": "Tạo hồ sơ",
    "criterion_added": "Bổ sung tiêu chí; cần cập nhật và xét duyệt lại",
    "self_scored": "Cập nhật điểm tự chấm",
    "submitted": "Nộp hồ sơ",
    "reviewed": "Cán bộ cập nhật kết quả kiểm tra",
    "graded": "Hệ thống xếp loại và đề xuất khen thưởng",
    "evidence_uploaded": "Tải minh chứng lên",
    "evidence_deleted": "Xóa minh chứng",
    "needs_revision": "Yêu cầu bổ sung hồ sơ",
    "approved": "Phê duyệt hồ sơ",
    "rejected": "Từ chối hồ sơ",
}
