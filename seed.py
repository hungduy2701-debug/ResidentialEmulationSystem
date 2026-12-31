"""Khởi tạo dữ liệu mẫu ban đầu: vai trò, khu dân cư và tài khoản (không ghi đè mật khẩu cũ)."""
import getpass
import os
from app import create_app
from app.extensions import db
from app.models import Role, User, ResidentialArea


def seed_roles() -> dict[str, Role]:
    roles_data = [
        (
            "ward_officer",
            "Cán bộ phường",
            "Quản lý khu dân cư, đợt bình xét, tiêu chí, kiểm tra hồ sơ và thống kê.",
        ),
        (
            "area_representative",
            "Đại diện khu dân cư",
            "Tạo, tự chấm điểm, đính kèm minh chứng và theo dõi hồ sơ của khu dân cư được phân công.",
        ),
    ]
    result = {}
    for code, name, desc in roles_data:
        role = Role.query.filter_by(code=code).first()
        if not role:
            role = Role(code=code, name=name, description=desc)
            db.session.add(role)
            db.session.flush()
            print(f"[+] Đã tạo vai trò: {name} ({code})")
        else:
            print(f"[=] Vai trò đã tồn tại: {name} ({code})")
        result[code] = role
    return result


def seed_residential_areas() -> dict[str, ResidentialArea]:
    areas_data = [
        ("KDC01", "Khu dân cư số 1", "Nguyễn Văn An", "0901000001", 120, "Tổ 1–3, Phường Trung tâm"),
        ("KDC02", "Khu dân cư số 2", "Trần Thị Bình", "0901000002", 95, "Tổ 4–6, Phường Trung tâm"),
        ("KDC03", "Khu dân cư số 3", "Lê Văn Cường", "0901000003", 110, "Tổ 7–9, Phường Trung tâm"),
    ]
    result = {}
    for code, name, leader, phone, count, address in areas_data:
        area = ResidentialArea.query.filter_by(code=code).first()
        if not area:
            area = ResidentialArea(
                code=code,
                name=name,
                leader_name=leader,
                leader_phone=phone,
                household_count=count,
                address=address,
                is_active=True,
            )
            db.session.add(area)
            db.session.flush()
            print(f"[+] Đã tạo khu dân cư: {name} ({code})")
        else:
            print(f"[=] Khu dân cư đã tồn tại: {name} ({code})")
        result[code] = area
    return result


def seed_user(
    username: str,
    full_name: str,
    email: str,
    role: Role,
    env_password_key: str,
    residential_area: ResidentialArea | None = None,
) -> None:
    user = User.query.filter_by(username=username).first()
    if user:
        # Chỉ bổ sung phân công khu dân cư nếu tài khoản đại diện chưa có
        if residential_area and user.residential_area_id is None:
            user.residential_area_id = residential_area.id
            print(f"[~] Đã gán {residential_area.name} cho tài khoản: {username}")
        else:
            print(f"[=] Tài khoản đã tồn tại: {username}")
        return

    password = os.getenv(env_password_key)
    if not password:
        password = getpass.getpass(f"Nhập mật khẩu cho tài khoản '{username}': ")
        if len(password) < 6:
            raise ValueError(f"Mật khẩu cho '{username}' phải có ít nhất 6 ký tự.")

    user = User(
        username=username,
        full_name=full_name,
        email=email,
        role_id=role.id,
        residential_area_id=residential_area.id if residential_area else None,
        is_active=True,
    )
    user.set_password(password)
    db.session.add(user)
    print(f"[+] Đã tạo tài khoản: {username} ({role.name})")


def seed_representative_users(
    roles: dict[str, Role],
    areas: dict[str, ResidentialArea],
) -> None:
    representatives = [
        (
            "daidienkdc1",
            "Đại diện Khu dân cư số 1",
            "kdc1@phuong.gov.vn",
            "SEED_REP_PASSWORD",
            "KDC01",
        ),
        (
            "daidienkdc2",
            "Đại diện Khu dân cư số 2",
            "kdc2@phuong.gov.vn",
            "SEED_REP_KDC02_PASSWORD",
            "KDC02",
        ),
        (
            "daidienkdc3",
            "Đại diện Khu dân cư số 3",
            "kdc3@phuong.gov.vn",
            "SEED_REP_KDC03_PASSWORD",
            "KDC03",
        ),
    ]
    for username, full_name, email, password_key, area_code in representatives:
        seed_user(
            username=username,
            full_name=full_name,
            email=email,
            role=roles["area_representative"],
            env_password_key=password_key,
            residential_area=areas[area_code],
        )


def main() -> None:
    app = create_app()
    with app.app_context():
        roles = seed_roles()
        areas = seed_residential_areas()
        seed_user(
            username="canbophuong",
            full_name="Cán bộ Thi đua Phường",
            email="canbo@phuong.gov.vn",
            role=roles["ward_officer"],
            env_password_key="SEED_OFFICER_PASSWORD",
        )
        seed_representative_users(roles, areas)
        db.session.commit()
        print("Hoàn tất khởi tạo dữ liệu mẫu!")


if __name__ == "__main__":
    main()
