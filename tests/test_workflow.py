import io
import os
import re
import secrets
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", secrets.token_hex(32))

from app import create_app
from app.extensions import db
from app.models import (
    Criterion,
    EvaluationDetail,
    EvaluationForm,
    EvaluationHistory,
    EvaluationPeriod,
    Evidence,
    Notification,
    ResidentialArea,
    Role,
    User,
)
from seed import seed_representative_users


class EvaluationWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upload_directory = tempfile.TemporaryDirectory()
        cls.app = create_app(
            test_config={
                "TESTING": True,
                "DEBUG": False,
                "SECRET_KEY": secrets.token_hex(32),
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "UPLOAD_FOLDER": cls.upload_directory.name,
                "WTF_CSRF_ENABLED": True,
            }
        )
        with cls.app.app_context():
            db.create_all()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.drop_all()
        cls.upload_directory.cleanup()

    def setUp(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.create_all()

            officer_role = Role(code="ward_officer", name="Cán bộ phường")
            representative_role = Role(
                code="area_representative",
                name="Đại diện khu dân cư",
            )
            area_one = ResidentialArea(
                code="TEST01",
                name="Khu kiểm thử 1",
                household_count=10,
            )
            area_two = ResidentialArea(
                code="TEST02",
                name="Khu kiểm thử 2",
                household_count=8,
            )
            db.session.add_all(
                [officer_role, representative_role, area_one, area_two]
            )
            db.session.flush()

            self.officer = User(
                username="test-officer",
                full_name="Cán bộ kiểm thử",
                role_id=officer_role.id,
            )
            self.officer.set_password("test-password")
            self.representative = User(
                username="test-representative",
                full_name="Đại diện kiểm thử",
                role_id=representative_role.id,
                residential_area_id=area_one.id,
            )
            self.representative.set_password("test-password")
            self.other_representative = User(
                username="other-representative",
                full_name="Đại diện khu khác",
                role_id=representative_role.id,
                residential_area_id=area_two.id,
            )
            self.other_representative.set_password("test-password")
            db.session.add_all(
                [self.officer, self.representative, self.other_representative]
            )
            db.session.flush()

            today = date.today()
            self.period = EvaluationPeriod(
                name="Đợt kiểm thử",
                year=today.year,
                start_date=today,
                end_date=today,
                status="open",
                created_by_id=self.officer.id,
            )
            db.session.add(self.period)
            db.session.flush()
            self.criterion = Criterion(
                evaluation_period_id=self.period.id,
                code="TC01",
                group_name="Nề nếp",
                name="Thực hiện quy ước khu dân cư",
                max_score=Decimal("10.00"),
                display_order=1,
            )
            db.session.add(self.criterion)
            db.session.commit()

            self.area_id = area_one.id
            self.other_area_id = area_two.id
            self.officer_id = self.officer.id
            self.representative_id = self.representative.id
            self.other_representative_id = self.other_representative.id
            self.period_id = self.period.id
            self.criterion_id = self.criterion.id

        for filename in os.listdir(self.upload_directory.name):
            file_path = os.path.join(self.upload_directory.name, filename)
            if os.path.isfile(file_path):
                os.remove(file_path)

    def _csrf_token(self, client):
        response = client.get("/auth/login")
        self.assertEqual(response.status_code, 200)
        match = re.search(
            rb'name="csrf_token"[^>]*value="([^"]+)"',
            response.data,
        )
        self.assertIsNotNone(match, "login form should include its CSRF token")
        return match.group(1).decode()

    def _login(self, client, username, token):
        return client.post(
            "/auth/login",
            data={
                "username": username,
                "password": "test-password",
                "csrf_token": token,
            },
            follow_redirects=True,
        )

    def _create_form(self, client, token, period_id=None):
        period_id = period_id or self.period_id
        response = client.post(
            "/evaluations/new",
            data={
                "evaluation_period_id": str(period_id),
                "proposed_title": "Khu dân cư văn hóa",
                "summary": "Thành tích kiểm thử",
                "csrf_token": token,
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            evaluation = EvaluationForm.query.filter_by(
                residential_area_id=self.area_id,
                evaluation_period_id=period_id,
            ).one()
            return evaluation.id

    def test_representative_proposed_award_uses_officer_award_choices(self):
        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-representative", token).status_code,
                200,
            )
            page = client.get("/evaluations/new")
            self.assertEqual(page.status_code, 200)
            page_html = page.get_data(as_text=True)
            self.assertIn('name="proposed_title"', page_html)
            self.assertIn("<select", page_html)
            self.assertIn("Khu dân cư văn hóa tiêu biểu", page_html)
            self.assertIn("Khu dân cư tiên tiến", page_html)

            invalid_choice = client.post(
                "/evaluations/new",
                data={
                    "evaluation_period_id": str(self.period_id),
                    "proposed_title": "Danh hiệu không có trong danh sách",
                    "summary": "Thành tích kiểm thử",
                    "csrf_token": token,
                },
            )
            self.assertEqual(invalid_choice.status_code, 200)
            self.assertIn(
                "Not a valid choice",
                invalid_choice.get_data(as_text=True),
            )
            with self.app.app_context():
                self.assertEqual(
                    EvaluationForm.query.filter_by(
                        residential_area_id=self.area_id,
                        evaluation_period_id=self.period_id,
                    ).count(),
                    0,
                )

    def test_seed_creates_representative_account_for_each_area(self):
        with self.app.app_context():
            role = Role.query.filter_by(code="area_representative").one()
            areas = {
                code: ResidentialArea(
                    code=code,
                    name=f"Khu dân cư {code}",
                    household_count=10,
                )
                for code in ("KDC01", "KDC02", "KDC03")
            }
            db.session.add_all(areas.values())
            db.session.flush()
            roles = {"area_representative": role}
            expected_area_codes = {
                "daidienkdc1": "KDC01",
                "daidienkdc2": "KDC02",
                "daidienkdc3": "KDC03",
            }

            with (
                patch.dict(
                    os.environ,
                    {
                        "SEED_REP_PASSWORD": "",
                        "SEED_REP_KDC02_PASSWORD": "",
                        "SEED_REP_KDC03_PASSWORD": "",
                    },
                ),
                patch("seed.getpass.getpass", return_value="test-password"),
                redirect_stdout(io.StringIO()),
            ):
                seed_representative_users(roles, areas)
                db.session.commit()
                original_hash = User.query.filter_by(
                    username="daidienkdc2"
                ).one().password_hash

                seed_representative_users(roles, areas)

            for username, area_code in expected_area_codes.items():
                user = User.query.filter_by(username=username).one()
                self.assertEqual(user.residential_area.code, area_code)
                self.assertTrue(user.is_area_representative)
                self.assertTrue(user.check_password("test-password"))
            self.assertEqual(
                User.query.filter(User.username.in_(expected_area_codes)).count(),
                3,
            )
            self.assertEqual(
                User.query.filter_by(username="daidienkdc2").one().password_hash,
                original_hash,
            )

    def test_representative_submits_and_officer_approves_with_history(self):
        with self.app.test_client() as representative_client:
            token = self._csrf_token(representative_client)
            self.assertEqual(
                self._login(
                    representative_client,
                    "test-representative",
                    token,
                ).status_code,
                200,
            )
            form_id = self._create_form(representative_client, token)
            with self.app.app_context():
                detail = EvaluationDetail.query.filter_by(
                    evaluation_form_id=form_id
                ).one()
                detail_id = detail.id
                criterion_id = detail.criterion_id

            saved = representative_client.post(
                f"/evaluations/{form_id}/edit",
                data={
                    "proposed_title": "Khu dân cư văn hóa",
                    "summary": "Đã tự chấm",
                    "details-0-criterion_id": str(criterion_id),
                    "details-0-self_score": "8.00",
                    "details-0-self_note": "Đạt yêu cầu",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(saved.status_code, 200)
            submitted = representative_client.post(
                f"/evaluations/{form_id}/submit",
                data={"csrf_token": token},
                follow_redirects=True,
            )
            self.assertEqual(submitted.status_code, 200)

        with self.app.test_client() as officer_client:
            token = self._csrf_token(officer_client)
            self.assertEqual(
                self._login(officer_client, "test-officer", token).status_code,
                200,
            )
            review_data = {
                "details-0-detail_id": str(detail_id),
                "details-0-officer_score": "7.00",
                "details-0-officer_note": "Kiểm tra ban đầu",
                "officer_note": "Đang kiểm tra.",
                "save_review": "Lưu kết quả kiểm tra",
                "csrf_token": token,
            }
            review = officer_client.post(
                f"/evaluations/{form_id}/review",
                data=review_data,
                follow_redirects=True,
            )
            self.assertEqual(review.status_code, 200)
            with self.app.app_context():
                self.assertEqual(
                    db.session.get(EvaluationForm, form_id).status,
                    "under_review",
                )

            revision_data = {
                key: value
                for key, value in review_data.items()
                if key != "save_review"
            }
            revision_data.update(
                {
                    "officer_note": "Vui lòng bổ sung nội dung.",
                    "request_revision": "Yêu cầu bổ sung",
                }
            )
            revision = officer_client.post(
                f"/evaluations/{form_id}/review",
                data=revision_data,
                follow_redirects=True,
            )
            self.assertEqual(revision.status_code, 200)
            with self.app.app_context():
                self.assertEqual(
                    db.session.get(EvaluationForm, form_id).status,
                    "needs_revision",
                )

        with self.app.test_client() as representative_client:
            token = self._csrf_token(representative_client)
            self.assertEqual(
                self._login(
                    representative_client,
                    "test-representative",
                    token,
                ).status_code,
                200,
            )
            self.assertIn(
                "Vui lòng bổ sung nội dung.",
                representative_client.get(
                    f"/evaluations/{form_id}"
                ).get_data(as_text=True),
            )
            with self.app.app_context():
                detail = EvaluationDetail.query.filter_by(
                    evaluation_form_id=form_id
                ).one()
                criterion_id = detail.criterion_id
            revised = representative_client.post(
                f"/evaluations/{form_id}/edit",
                data={
                    "proposed_title": "Khu dân cư văn hóa",
                    "summary": "Đã bổ sung",
                    "details-0-criterion_id": str(criterion_id),
                    "details-0-self_score": "8.50",
                    "details-0-self_note": "Đã cập nhật",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(revised.status_code, 200)
            resubmitted = representative_client.post(
                f"/evaluations/{form_id}/submit",
                data={"csrf_token": token},
                follow_redirects=True,
            )
            self.assertEqual(resubmitted.status_code, 200)
            with self.app.app_context():
                detail = EvaluationDetail.query.filter_by(
                    evaluation_form_id=form_id
                ).one()
                self.assertIsNone(detail.officer_score)
                family_culture = Criterion(
                    evaluation_period_id=self.period_id,
                    code="TC10",
                    group_name="Hạnh phúc",
                    name="Tỷ lệ gia đình văn hóa",
                    max_score=Decimal("9.00"),
                    display_order=10,
                )
                db.session.add(family_culture)
                db.session.flush()
                db.session.add(
                    EvaluationDetail(
                        evaluation_form_id=form_id,
                        criterion_id=family_culture.id,
                        self_score=Decimal("9.00"),
                    )
                )
                db.session.commit()
                family_detail_id = EvaluationDetail.query.filter_by(
                    evaluation_form_id=form_id,
                    criterion_id=family_culture.id,
                ).one().id

        with self.app.test_client() as officer_client:
            token = self._csrf_token(officer_client)
            self.assertEqual(
                self._login(officer_client, "test-officer", token).status_code,
                200,
            )
            review = officer_client.post(
                f"/evaluations/{form_id}/review",
                data={
                    "details-0-detail_id": str(detail_id),
                    "details-0-officer_score": "9.00",
                    "details-0-officer_note": "Đã kiểm tra",
                    "details-1-detail_id": str(family_detail_id),
                    "details-1-officer_score": "8.50",
                    "details-1-officer_note": "Tỷ lệ đạt yêu cầu",
                    "officer_note": "Đạt tiêu chuẩn.",
                    "complete_review": "Đã kiểm tra hồ sơ",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(review.status_code, 200)
            statistics = officer_client.get(
                f"/evaluations/statistics?period_id={self.period_id}"
            )
            self.assertEqual(statistics.status_code, 200)
            self.assertIn("Khu kiểm thử 1", statistics.get_data(as_text=True))

        with self.app.app_context():
            evaluation = db.session.get(EvaluationForm, form_id)
            self.assertEqual(evaluation.status, "approved")
            self.assertEqual(evaluation.total_self_score, Decimal("17.50"))
            self.assertEqual(evaluation.total_final_score, Decimal("17.50"))
            self.assertEqual(evaluation.award_grade, "excellent")
            self.assertEqual(
                evaluation.award_title,
                "Khu dân cư văn hóa tiêu biểu",
            )
            actions = {
                history.action
                for history in EvaluationHistory.query.filter_by(
                    evaluation_form_id=form_id
                ).all()
            }
            self.assertTrue(
                {
                    "created",
                    "self_scored",
                    "submitted",
                    "reviewed",
                    "needs_revision",
                    "graded",
                }
                <= actions
            )

    def test_officer_can_reject_with_reason(self):
        with self.app.app_context():
            evaluation = EvaluationForm(
                form_code="FORM-REJECT-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            evaluation.details.append(
                EvaluationDetail(
                    criterion_id=self.criterion_id,
                    self_score=Decimal("3.00"),
                )
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id
            detail_id = evaluation.details.one().id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            rejected = client.post(
                f"/evaluations/{form_id}/review",
                data={
                    "details-0-detail_id": str(detail_id),
                    "details-0-officer_score": "2.00",
                    "details-0-officer_note": "Không đạt",
                    "officer_note": "Không đáp ứng tiêu chí.",
                    "reject": "Từ chối",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(rejected.status_code, 200)

        with self.app.app_context():
            evaluation = db.session.get(EvaluationForm, form_id)
            self.assertEqual(evaluation.status, "rejected")
            self.assertEqual(evaluation.officer_note, "Không đáp ứng tiêu chí.")

    def test_below_rate_threshold_sets_zero_and_blocks_approval(self):
        with self.app.app_context():
            criterion = Criterion(
                evaluation_period_id=self.period_id,
                code="TC02",
                group_name="An toàn",
                name="Tỷ lệ hòa giải thành",
                max_score=Decimal("8.00"),
                display_order=2,
            )
            evaluation = EvaluationForm(
                form_code="FORM-THRESHOLD-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            evaluation.details.append(
                EvaluationDetail(
                    criterion=criterion,
                    self_score=Decimal("8.00"),
                )
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id
            detail_id = evaluation.details.one().id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            review_data = {
                "details-0-detail_id": str(detail_id),
                "details-0-officer_score": "7.00",
                "details-0-actual_percentage": "84.00",
                "details-0-officer_note": "",
                "officer_note": "",
                "save_review": "Lưu kết quả kiểm tra",
                "csrf_token": token,
            }
            saved = client.post(
                f"/evaluations/{form_id}/review",
                data=review_data,
                follow_redirects=True,
            )
            self.assertEqual(saved.status_code, 200)
            with self.app.app_context():
                detail = db.session.get(EvaluationDetail, detail_id)
                self.assertEqual(detail.actual_percentage, Decimal("84.00"))
                self.assertEqual(detail.officer_score, Decimal("0.00"))
                self.assertIn("85.00%", saved.get_data(as_text=True))
                self.assertEqual(
                    db.session.get(EvaluationForm, form_id).status,
                    "under_review",
                )

            review_data.pop("save_review")
            review_data.update(
                {
                    "details-0-officer_score": "7.00",
                    "complete_review": "Đã kiểm tra hồ sơ",
                }
            )
            blocked = client.post(
                f"/evaluations/{form_id}/review",
                data=review_data,
                follow_redirects=True,
            )
            self.assertEqual(blocked.status_code, 200)
            self.assertIn(
                "Tự động từ chối do điểm liệt",
                blocked.get_data(as_text=True),
            )

        with self.app.app_context():
            evaluation = db.session.get(EvaluationForm, form_id)
            self.assertEqual(evaluation.status, "rejected")
            self.assertEqual(evaluation.award_grade, "not_achieved")

    def test_absolute_violation_blocks_all_awards(self):
        with self.app.app_context():
            criterion = Criterion(
                evaluation_period_id=self.period_id,
                code="TC04",
                group_name="An toàn",
                name="An ninh trật tự",
                max_score=Decimal("8.00"),
                display_order=4,
            )
            evaluation = EvaluationForm(
                form_code="FORM-ABSOLUTE-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            evaluation.details.append(
                EvaluationDetail(
                    criterion=criterion,
                    self_score=Decimal("8.00"),
                )
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id
            detail_id = evaluation.details.one().id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            blocked = client.post(
                f"/evaluations/{form_id}/review",
                data={
                    "details-0-detail_id": str(detail_id),
                    "details-0-officer_score": "8.00",
                    "details-0-critical_violation": "y",
                    "details-0-officer_note": "Có vi phạm nghiêm trọng",
                    "officer_note": "",
                    "complete_review": "Đã kiểm tra hồ sơ",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(blocked.status_code, 200)
            self.assertIn(
                "có vi phạm điểm liệt tuyệt đối",
                blocked.get_data(as_text=True).lower(),
            )

        with self.app.app_context():
            evaluation = db.session.get(EvaluationForm, form_id)
            self.assertEqual(evaluation.status, "rejected")
            self.assertEqual(evaluation.award_grade, "not_achieved")
            self.assertIsNone(evaluation.award_title)

    def test_score_below_half_maximum_blocks_approval(self):
        with self.app.app_context():
            evaluation = EvaluationForm(
                form_code="FORM-SCORE-FLOOR-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            evaluation.details.append(
                EvaluationDetail(
                    criterion_id=self.criterion_id,
                    self_score=Decimal("8.00"),
                )
            )
            family_culture = Criterion(
                evaluation_period_id=self.period_id,
                code="TC10",
                group_name="Hạnh phúc",
                name="Tỷ lệ gia đình văn hóa",
                max_score=Decimal("9.00"),
                display_order=10,
            )
            evaluation.details.append(
                EvaluationDetail(
                    criterion=family_culture,
                    self_score=Decimal("9.00"),
                )
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id
            details = evaluation.details.order_by(EvaluationDetail.id).all()

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            blocked = client.post(
                f"/evaluations/{form_id}/review",
                data={
                    "details-0-detail_id": str(details[0].id),
                    "details-0-officer_score": "4.99",
                    "details-0-officer_note": "",
                    "details-1-detail_id": str(details[1].id),
                    "details-1-officer_score": "9.00",
                    "details-1-officer_note": "",
                    "officer_note": "",
                    "complete_review": "Đã kiểm tra hồ sơ",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(blocked.status_code, 200)
            self.assertIn(
                "tiêu chí dưới 50% điểm chuẩn",
                blocked.get_data(as_text=True),
            )

        with self.app.app_context():
            evaluation = db.session.get(EvaluationForm, form_id)
            self.assertEqual(evaluation.status, "rejected")
            self.assertIn("TC01", evaluation.grading_note)

    def test_excellent_grade_uses_group_average_not_each_criterion(self):
        with self.app.app_context():
            criteria = [
                Criterion(
                    evaluation_period_id=self.period_id,
                    code=code,
                    group_name=group_name,
                    name=code,
                    max_score=Decimal(maximum),
                    display_order=order,
                )
                for order, (code, group_name, maximum) in enumerate(
                    [
                        ("TC03", "Đoàn kết", "9.00"),
                        ("TC13", "Đoàn kết", "16.00"),
                        ("TC14", "An toàn", "25.00"),
                        ("TC15", "Ấm no", "25.00"),
                        ("TC10", "Hạnh phúc", "9.00"),
                        ("TC16", "Hạnh phúc", "16.00"),
                    ],
                    start=1,
                )
            ]
            evaluation = EvaluationForm(
                form_code="FORM-GROUP-FLOOR-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            evaluation.details.extend(
                EvaluationDetail(
                    criterion=criterion,
                    self_score=Decimal("0.00"),
                )
                for criterion in criteria
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id
            details = (
                EvaluationDetail.query.join(Criterion)
                .filter(EvaluationDetail.evaluation_form_id == form_id)
                .order_by(Criterion.display_order, Criterion.id)
                .all()
            )
            scores = ("7.00", "16.00", "23.00", "22.00", "8.00", "14.00")

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            response = client.post(
                f"/evaluations/{form_id}/review",
                data={
                    **{
                        f"details-{index}-detail_id": str(detail.id)
                        for index, detail in enumerate(details)
                    },
                    **{
                        f"details-{index}-officer_score": score
                        for index, score in enumerate(scores)
                    },
                    **{
                        f"details-{index}-officer_note": ""
                        for index in range(len(details))
                    },
                    "officer_note": "",
                    "complete_review": "Đã kiểm tra hồ sơ",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            evaluation = db.session.get(EvaluationForm, form_id)
            self.assertEqual(evaluation.total_final_score, Decimal("90.00"))
            self.assertEqual(evaluation.status, "approved")
            self.assertEqual(evaluation.award_grade, "excellent")

    def test_numeric_criterion_codes_use_semantic_rules_and_group_totals(self):
        criterion_data = [
            (
                "Đời sống văn hóa, khuyến học; tỷ lệ hộ đạt danh hiệu Gia đình văn hóa",
                "Khu dân cư hạnh phúc",
                "9.00",
                "9.00",
            ),
            (
                "Thực hiện nếp sống văn minh; không mê tín dị đoan",
                "Khu dân cư hạnh phúc",
                "8.00",
                "8.00",
            ),
            (
                "Sự hài lòng của nhân dân",
                "Khu dân cư hạnh phúc",
                "8.00",
                "6.00",
            ),
            (
                "Thực hiện dân chủ ở cơ sở",
                "Khu dân cư đoàn kết",
                "9.00",
                "8.00",
            ),
            (
                "Gắn bó, tương trợ, hòa giải; tỷ lệ hòa giải thành",
                "Khu dân cư đoàn kết",
                "8.00",
                "8.00",
            ),
            (
                "Hoạt động tự quản cộng đồng",
                "Khu dân cư đoàn kết",
                "8.00",
                "7.00",
            ),
            (
                "An ninh, trật tự xã hội",
                "Khu dân cư an toàn",
                "9.00",
                "8.00",
            ),
            (
                "Phòng ngừa rủi ro, bảo vệ người yếu thế",
                "Khu dân cư an toàn",
                "8.00",
                "7.00",
            ),
            (
                "Môi trường cảnh quan",
                "Khu dân cư an toàn",
                "8.00",
                "7.00",
            ),
            (
                "Phát triển kinh tế, giảm nghèo; không phát sinh hộ nghèo mới",
                "Khu dân cư ấm no",
                "9.00",
                "8.00",
            ),
            (
                "Chăm lo an sinh xã hội",
                "Khu dân cư ấm no",
                "8.00",
                "7.00",
            ),
            (
                "Tiếp cận dịch vụ thiết yếu; 100% trẻ em trong độ tuổi đến trường",
                "Khu dân cư ấm no",
                "8.00",
                "7.00",
            ),
        ]
        with self.app.app_context():
            criteria = [
                Criterion(
                    evaluation_period_id=self.period_id,
                    code=str(index),
                    group_name=group_name,
                    name=name,
                    max_score=Decimal(maximum),
                    display_order=index,
                )
                for index, (name, group_name, maximum, _) in enumerate(
                    criterion_data,
                    start=1,
                )
            ]
            criteria[1].evaluation_rule = "min_percent"
            criteria[1].threshold_value = Decimal("85.00")
            criteria[8].evaluation_rule = "min_percent"
            criteria[8].threshold_value = Decimal("100.00")
            evaluation = EvaluationForm(
                form_code="FORM-SEMANTIC-GROUP-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            evaluation.details.extend(
                EvaluationDetail(
                    criterion=criterion,
                    self_score=Decimal(score),
                )
                for criterion, (_, _, _, score) in zip(criteria, criterion_data)
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id
            details = (
                EvaluationDetail.query.join(Criterion)
                .filter(EvaluationDetail.evaluation_form_id == form_id)
                .order_by(Criterion.display_order, Criterion.id)
                .all()
            )

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            data = {
                "officer_note": "",
                "complete_review": "Đã kiểm tra hồ sơ",
                "csrf_token": token,
            }
            for index, detail in enumerate(details):
                data[f"details-{index}-detail_id"] = str(detail.id)
                data[f"details-{index}-officer_score"] = str(
                    criterion_data[index][3]
                )
                data[f"details-{index}-officer_note"] = ""
                if index + 1 in {5, 12}:
                    data[f"details-{index}-actual_percentage"] = "100.00"
            response = client.post(
                f"/evaluations/{form_id}/review",
                data=data,
                follow_redirects=True,
            )
            self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            evaluation = db.session.get(EvaluationForm, form_id)
            self.assertEqual(evaluation.total_final_score, Decimal("90.00"))
            self.assertEqual(evaluation.status, "approved")
            self.assertEqual(evaluation.award_grade, "excellent")

    def test_automatic_grade_uses_kha_band_and_rejects_criteria_below_sixty(self):
        with self.app.app_context():
            family_culture = Criterion(
                evaluation_period_id=self.period_id,
                code="TC10",
                group_name="Hạnh phúc",
                name="Tỷ lệ gia đình văn hóa",
                max_score=Decimal("9.00"),
                display_order=10,
            )
            eligible_form = EvaluationForm(
                form_code="FORM-GOOD-GRADE",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            eligible_form.details.extend(
                [
                    EvaluationDetail(
                        criterion_id=self.criterion_id,
                        self_score=Decimal("8.00"),
                    ),
                    EvaluationDetail(
                        criterion=family_culture,
                        self_score=Decimal("7.00"),
                    ),
                ]
            )
            weak_form = EvaluationForm(
                form_code="FORM-WEAK-GRADE",
                residential_area_id=self.other_area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.other_representative_id,
                status="submitted",
            )
            weak_form.details.extend(
                [
                    EvaluationDetail(
                        criterion_id=self.criterion_id,
                        self_score=Decimal("5.50"),
                    ),
                    EvaluationDetail(
                        criterion=family_culture,
                        self_score=Decimal("9.00"),
                    ),
                ]
            )
            db.session.add_all([eligible_form, weak_form])
            db.session.commit()
            eligible_form_id = eligible_form.id
            weak_form_id = weak_form.id
            cases = {
                eligible_form_id: [
                    EvaluationDetail.query.join(Criterion)
                    .filter(
                        EvaluationDetail.evaluation_form_id == eligible_form_id
                    )
                    .order_by(Criterion.display_order, Criterion.id)
                    .all(),
                    ("8.00", "7.00"),
                ],
                weak_form_id: [
                    EvaluationDetail.query.join(Criterion)
                    .filter(EvaluationDetail.evaluation_form_id == weak_form_id)
                    .order_by(Criterion.display_order, Criterion.id)
                    .all(),
                    ("5.50", "9.00"),
                ],
            }

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            for form_id, (details, scores) in cases.items():
                response = client.post(
                    f"/evaluations/{form_id}/review",
                    data={
                        "details-0-detail_id": str(details[0].id),
                        "details-0-officer_score": scores[0],
                        "details-0-officer_note": "",
                        "details-1-detail_id": str(details[1].id),
                        "details-1-officer_score": scores[1],
                        "details-1-officer_note": "",
                        "officer_note": "",
                        "complete_review": "Đã kiểm tra hồ sơ",
                        "csrf_token": token,
                    },
                    follow_redirects=True,
                )
                self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            eligible = db.session.get(EvaluationForm, eligible_form_id)
            self.assertEqual(eligible.status, "approved")
            self.assertEqual(eligible.award_grade, "good")
            self.assertIsNone(eligible.award_title)
            self.assertIn("chưa đủ điểm xét", eligible.grading_note)

            weak = db.session.get(EvaluationForm, weak_form_id)
            self.assertEqual(weak.status, "rejected")
            self.assertEqual(weak.award_grade, "not_achieved")
            self.assertIn("TC01", weak.grading_note)

    def test_expired_open_period_moves_to_reviewing_on_next_request(self):
        with self.app.app_context():
            today = date.today()
            expired_period = EvaluationPeriod(
                name="Đợt đã hết hạn",
                year=today.year,
                start_date=today - timedelta(days=10),
                end_date=today - timedelta(days=1),
                status="open",
                created_by_id=self.officer_id,
            )
            db.session.add(expired_period)
            db.session.commit()
            expired_period_id = expired_period.id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-representative", token).status_code,
                200,
            )
            create_page = client.get("/evaluations/new")
            self.assertEqual(create_page.status_code, 200)
            self.assertNotIn(
                "Đợt đã hết hạn",
                create_page.get_data(as_text=True),
            )

        with self.app.app_context():
            expired_period = db.session.get(EvaluationPeriod, expired_period_id)
            self.assertEqual(expired_period.status, "reviewing")

    def test_criteria_keep_creation_order_and_new_order_continues_sequence(self):
        with self.app.app_context():
            later_criterion = Criterion(
                evaluation_period_id=self.period_id,
                code="TC00",
                group_name="Nề nếp",
                name="Tiêu chí được thêm sau",
                max_score=Decimal("5.00"),
                display_order=1,
            )
            db.session.add(later_criterion)
            db.session.commit()

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            listing = client.get(
                f"/manage/criteria?period_id={self.period_id}"
            ).get_data(as_text=True)
            self.assertLess(
                listing.index("Thực hiện quy ước khu dân cư"),
                listing.index("Tiêu chí được thêm sau"),
            )

            new_criterion_page = client.get(
                f"/manage/criteria/new?period_id={self.period_id}"
            ).get_data(as_text=True)
            self.assertRegex(
                new_criterion_page,
                r'name="display_order"[^>]*value="2"',
            )

    def test_reviewing_period_closes_after_ten_days(self):
        with self.app.app_context():
            today = date.today()
            periods = {
                "reviewing_ten_days": EvaluationPeriod(
                    name="Ngày kiểm tra thứ mười",
                    year=today.year,
                    start_date=today - timedelta(days=30),
                    end_date=today - timedelta(days=10),
                    status="reviewing",
                    created_by_id=self.officer_id,
                ),
                "reviewing_expired": EvaluationPeriod(
                    name="Quá hạn kiểm tra",
                    year=today.year,
                    start_date=today - timedelta(days=30),
                    end_date=today - timedelta(days=11),
                    status="reviewing",
                    created_by_id=self.officer_id,
                ),
            }
            db.session.add_all(periods.values())
            db.session.commit()
            period_ids = {
                key: period.id for key, period in periods.items()
            }

        with self.app.test_client() as client:
            self.assertEqual(client.get("/auth/login").status_code, 200)

        with self.app.app_context():
            self.assertEqual(
                db.session.get(
                    EvaluationPeriod,
                    period_ids["reviewing_ten_days"],
                ).status,
                "reviewing",
            )
            self.assertEqual(
                db.session.get(
                    EvaluationPeriod,
                    period_ids["reviewing_expired"],
                ).status,
                "closed",
            )

    def test_open_period_notifies_representatives_and_can_be_marked_read(self):
        with self.app.app_context():
            draft_period = EvaluationPeriod(
                name="Đợt còn nháp",
                year=date.today().year,
                start_date=date.today(),
                end_date=date.today(),
                status="draft",
                created_by_id=self.officer_id,
            )
            db.session.add(draft_period)
            db.session.commit()
            draft_period_id = draft_period.id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            with self.app.app_context():
                notifications = Notification.query.filter_by(
                    evaluation_period_id=self.period_id
                ).all()
                self.assertEqual(len(notifications), 2)
                notified_user_ids = {notice.user_id for notice in notifications}
                self.assertEqual(
                    notified_user_ids,
                    {self.representative_id, self.other_representative_id},
                )
                self.assertEqual(
                    Notification.query.filter_by(
                        evaluation_period_id=draft_period_id
                    ).count(),
                    0,
                )
                notification_id = next(
                    notice.id
                    for notice in notifications
                    if notice.user_id == self.representative_id
                )

            self.assertEqual(
                self._login(client, "test-representative", token).status_code,
                200,
            )
            page = client.get("/notifications/")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Đợt kiểm thử", page.get_data(as_text=True))
            self.assertIn("Đánh dấu đã đọc", page.get_data(as_text=True))
            self.assertIn(
                "href=\"/notifications/\"",
                page.get_data(as_text=True),
            )

        with self.app.test_client() as other_client:
            other_token = self._csrf_token(other_client)
            self.assertEqual(
                self._login(
                    other_client,
                    "other-representative",
                    other_token,
                ).status_code,
                200,
            )
            forbidden_read = other_client.post(
                f"/notifications/{notification_id}/read",
                data={"csrf_token": other_token},
            )
            self.assertEqual(forbidden_read.status_code, 404)

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-representative", token).status_code,
                200,
            )
            marked_read = client.post(
                f"/notifications/{notification_id}/read",
                data={"csrf_token": token},
                follow_redirects=True,
            )
            self.assertEqual(marked_read.status_code, 200)

        with self.app.app_context():
            notification = db.session.get(Notification, notification_id)
            self.assertTrue(notification.is_read)
            self.assertEqual(
                Notification.query.filter_by(
                    user_id=self.officer_id,
                    evaluation_period_id=self.period_id,
                ).count(),
                0,
            )

    def test_officer_can_preview_pdf_evidence_in_browser(self):
        stored_filename = "review-preview.pdf"
        with open(
            os.path.join(self.upload_directory.name, stored_filename),
            "wb",
        ) as evidence_file:
            evidence_file.write(b"%PDF-1.4 test preview")

        with self.app.app_context():
            evaluation = EvaluationForm(
                form_code="FORM-PREVIEW-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="submitted",
            )
            detail = EvaluationDetail(
                criterion_id=self.criterion_id,
                self_score=Decimal("8.00"),
            )
            evaluation.details.append(detail)
            detail.evidences.append(
                Evidence(
                    original_filename="minh-chung.pdf",
                    stored_filename=stored_filename,
                    file_path=stored_filename,
                    mime_type="application/pdf",
                    file_size=len(b"%PDF-1.4 test preview"),
                    uploaded_by_id=self.representative_id,
                )
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id
            evidence_id = detail.evidences.one().id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            viewer = client.get(
                f"/evaluations/{form_id}/evidence/{evidence_id}/view"
            )
            self.assertEqual(viewer.status_code, 200)
            self.assertIn(
                "iframe",
                viewer.get_data(as_text=True),
            )
            form_detail = client.get(f"/evaluations/{form_id}")
            self.assertEqual(form_detail.status_code, 200)
            self.assertIn(
                f"/evaluations/{form_id}/evidence/{evidence_id}/view",
                form_detail.get_data(as_text=True),
            )
            preview = client.get(
                f"/evaluations/{form_id}/evidence/{evidence_id}/preview-file"
            )
            self.assertEqual(preview.status_code, 200)
            self.assertEqual(preview.mimetype, "application/pdf")
            self.assertIn("inline", preview.headers["Content-Disposition"])
            self.assertEqual(
                preview.headers["X-Content-Type-Options"],
                "nosniff",
            )
            preview.close()

    def test_adding_criterion_reopens_approved_forms_for_revision(self):
        with self.app.app_context():
            approved_form = EvaluationForm(
                form_code="FORM-APPROVED-CRITERION",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                reviewed_by_id=self.officer_id,
                reviewed_at=datetime.now(timezone.utc),
                status="approved",
                total_self_score=Decimal("8.00"),
                total_final_score=Decimal("9.00"),
                award_title="Khu dân cư văn hóa",
            )
            approved_form.details.append(
                EvaluationDetail(
                    criterion_id=self.criterion_id,
                    self_score=Decimal("8.00"),
                    officer_score=Decimal("9.00"),
                )
            )
            draft_form = EvaluationForm(
                form_code="FORM-DRAFT-CRITERION",
                residential_area_id=self.other_area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
                status="draft",
            )
            draft_form.details.append(
                EvaluationDetail(
                    criterion_id=self.criterion_id,
                    self_score=Decimal("5.00"),
                )
            )
            db.session.add_all([approved_form, draft_form])
            db.session.commit()
            approved_form_id = approved_form.id
            draft_form_id = draft_form.id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-officer", token).status_code,
                200,
            )
            response = client.post(
                f"/manage/criteria/new?period_id={self.period_id}",
                data={
                    "evaluation_period_id": str(self.period_id),
                    "code": "TC02",
                    "group_name": "Nề nếp",
                    "name": "Tiêu chí bổ sung sau xét duyệt",
                    "max_score": "5.00",
                    "display_order": "2",
                    "evaluation_rule": "none",
                    "threshold_value": "",
                    "description": "",
                    "is_active": "y",
                    "submit": "Lưu tiêu chí",
                    "csrf_token": token,
                },
                follow_redirects=True,
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn("Thêm tiêu chí thành công.", response.get_data(as_text=True))

        with self.app.app_context():
            new_criterion = Criterion.query.filter_by(
                evaluation_period_id=self.period_id,
                code="TC02",
            ).one()
            approved_form = db.session.get(EvaluationForm, approved_form_id)
            draft_form = db.session.get(EvaluationForm, draft_form_id)
            self.assertEqual(approved_form.status, "needs_revision")
            self.assertIsNone(approved_form.award_title)
            self.assertIsNone(approved_form.reviewed_by_id)
            self.assertIsNone(approved_form.reviewed_at)
            self.assertIsNone(approved_form.total_final_score)
            self.assertEqual(approved_form.details.count(), 2)
            self.assertEqual(draft_form.status, "draft")
            self.assertEqual(draft_form.details.count(), 2)
            added_detail = approved_form.details.filter_by(
                criterion_id=new_criterion.id
            ).one()
            self.assertEqual(added_detail.self_score, Decimal("0.00"))
            history = EvaluationHistory.query.filter_by(
                evaluation_form_id=approved_form_id,
                action="criterion_added",
            ).one()
            self.assertEqual(history.from_status, "approved")
            self.assertEqual(history.to_status, "needs_revision")

        with self.app.test_client() as representative_client:
            token = self._csrf_token(representative_client)
            self.assertEqual(
                self._login(
                    representative_client,
                    "test-representative",
                    token,
                ).status_code,
                200,
            )
            edit_page = representative_client.get(
                f"/evaluations/{approved_form_id}/edit"
            )
            self.assertEqual(edit_page.status_code, 200)
            self.assertIn(
                "Tiêu chí bổ sung sau xét duyệt",
                edit_page.get_data(as_text=True),
            )

    def test_required_evidence_blocks_submission_until_upload(self):
        with self.app.app_context():
            period = EvaluationPeriod(
                name="Đợt cần minh chứng",
                year=date.today().year,
                start_date=date.today(),
                end_date=date.today(),
                status="open",
                created_by_id=self.officer_id,
            )
            db.session.add(period)
            db.session.flush()
            criterion = Criterion(
                evaluation_period_id=period.id,
                code="TC02",
                group_name="Minh chứng",
                name="Minh chứng bắt buộc",
                max_score=Decimal("5.00"),
                display_order=1,
                require_evidence=True,
            )
            db.session.add(criterion)
            db.session.commit()
            period_id = period.id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "test-representative", token).status_code,
                200,
            )
            form_id = self._create_form(client, token, period_id)
            with self.app.app_context():
                detail = EvaluationDetail.query.filter_by(
                    evaluation_form_id=form_id
                ).one()
                detail_id = detail.id

            missing = client.post(
                f"/evaluations/{form_id}/submit",
                data={"csrf_token": token},
                follow_redirects=True,
            )
            self.assertIn(
                "Minh chứng bắt buộc",
                missing.get_data(as_text=True),
            )
            with self.app.app_context():
                self.assertEqual(
                    db.session.get(EvaluationForm, form_id).status,
                    "draft",
                )

            rejected = client.post(
                f"/evaluations/{form_id}/details/{detail_id}/evidence",
                data={
                    "file": (io.BytesIO(b"blocked"), "blocked.exe"),
                    "csrf_token": token,
                },
                content_type="multipart/form-data",
                follow_redirects=True,
            )
            self.assertIn(
                "Định dạng tệp này không được hỗ trợ.",
                rejected.get_data(as_text=True),
            )

            uploaded = client.post(
                f"/evaluations/{form_id}/details/{detail_id}/evidence",
                data={
                    "file": (io.BytesIO(b"%PDF-1.4 test"), "proof.pdf"),
                    "description": "Minh chứng kiểm thử",
                    "csrf_token": token,
                },
                content_type="multipart/form-data",
                follow_redirects=True,
            )
            self.assertEqual(uploaded.status_code, 200)
            submitted = client.post(
                f"/evaluations/{form_id}/submit",
                data={"csrf_token": token},
                follow_redirects=True,
            )
            self.assertEqual(submitted.status_code, 200)

            with self.app.app_context():
                evaluation = db.session.get(EvaluationForm, form_id)
                self.assertEqual(evaluation.status, "submitted")
                evidence = Evidence.query.join(EvaluationDetail).filter(
                    EvaluationDetail.evaluation_form_id == form_id
                ).one()
                file_path = os.path.join(
                    self.upload_directory.name,
                    evidence.stored_filename,
                )
                self.assertTrue(os.path.isfile(file_path))

    def test_representative_is_limited_to_assigned_area(self):
        with self.app.app_context():
            evaluation = EvaluationForm(
                form_code="FORM-SCOPE-TEST",
                residential_area_id=self.area_id,
                evaluation_period_id=self.period_id,
                created_by_id=self.representative_id,
            )
            evaluation.details.append(
                EvaluationDetail(
                    criterion_id=self.criterion_id,
                    self_score=Decimal("0.00"),
                )
            )
            db.session.add(evaluation)
            db.session.commit()
            form_id = evaluation.id

        with self.app.test_client() as client:
            token = self._csrf_token(client)
            self.assertEqual(
                self._login(client, "other-representative", token).status_code,
                200,
            )
            self.assertEqual(client.get(f"/evaluations/{form_id}").status_code, 403)
            form_list = client.get("/evaluations/")
            self.assertNotIn("FORM-SCOPE-TEST", form_list.get_data(as_text=True))
            self.assertEqual(client.get("/evaluations/statistics").status_code, 403)


if __name__ == "__main__":
    unittest.main()
