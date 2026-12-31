# ResidentialEmulationSystem

Website Flask tiếng Việt để quản lý hồ sơ và bình xét danh hiệu thi đua khu dân cư.

## Công nghệ và môi trường

- Python 3.12 trở lên, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF.
- MySQL 8 hoặc MariaDB tương thích, PyMySQL và Flask-Migrate.
- Giao diện Bootstrap 5, JavaScript và Chart.js.
- Máy phát triển hiện dùng MariaDB đi kèm XAMPP. Trong XAMPP, khởi động dịch vụ **MySQL**; không cần bật Apache để chạy Flask.

## Cài đặt trên Windows

### Cài đặt lần đầu

Mở PowerShell tại thư mục dự án (hoặc chuyển đến thư mục bằng lệnh):

```powershell
Set-Location 'D:\Thực tập\ResidentialEmulationSystem'
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Yêu cầu Python 3.12 trở lên. Nếu PowerShell chặn kích hoạt môi trường ảo, chỉ mở quyền cho cửa sổ hiện tại rồi kích hoạt lại:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Tạo khóa bí mật và cập nhật `SECRET_KEY` trong `.env` bằng kết quả lệnh này:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Trong `.env`, cấu hình `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` và `DB_PASSWORD` theo MySQL trong XAMPP. Cổng mặc định là `3306`; nếu XAMPP của bạn dùng cổng khác, hãy dùng đúng cổng đó. Không chia sẻ hoặc commit `.env`; file này đã được thêm vào `.gitignore`.

Mở XAMPP Control Panel và khởi động **MySQL**. Tạo database một lần bằng phpMyAdmin hoặc công cụ SQL:

```sql
CREATE DATABASE residential_emulation
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

Áp dụng migration và tạo dữ liệu khởi tạo:

```powershell
flask --app run db upgrade
python seed.py
```

`seed.py` tạo hai vai trò, ba khu dân cư mẫu và tài khoản nếu chưa có. Mỗi khu dân cư có một tài khoản đại diện:

- `daidienkdc1` — Khu dân cư số 1.
- `daidienkdc2` — Khu dân cư số 2.
- `daidienkdc3` — Khu dân cư số 3.

Script cũng tạo tài khoản cán bộ `canbophuong`. Khi tạo tài khoản mới, script yêu cầu nhập mật khẩu riêng; mật khẩu được lưu dưới dạng hash. Có thể đặt trước các biến `SEED_OFFICER_PASSWORD`, `SEED_REP_PASSWORD`, `SEED_REP_KDC02_PASSWORD` và `SEED_REP_KDC03_PASSWORD` trong `.env`. Chạy lại `python seed.py` sẽ bổ sung tài khoản còn thiếu mà không đổi mật khẩu tài khoản đã tồn tại.

### Chạy ứng dụng

Mỗi lần mở dự án, mở PowerShell tại thư mục dự án, bật MySQL trong XAMPP rồi chạy:

```powershell
Set-Location 'D:\Thực tập\ResidentialEmulationSystem'
.\.venv\Scripts\Activate.ps1
python run.py
```

Giữ cửa sổ PowerShell mở trong khi sử dụng website. Mở `http://127.0.0.1:5050/auth/login` trên trình duyệt. Cổng mặc định là `5050`; có thể đổi bằng biến môi trường `FLASK_PORT`. Tên đăng nhập mẫu được khai báo trong [seed.py](./seed.py): `canbophuong`, `daidienkdc1`, `daidienkdc2` và `daidienkdc3`; dùng mật khẩu đã nhập khi khởi tạo.

## Luồng sử dụng

1. Cán bộ phường tạo khu dân cư, đợt bình xét và tiêu chí tại `/manage/areas`, `/manage/periods` và `/manage/criteria`.
2. Để nhận hồ sơ, đặt đợt ở trạng thái **Đang mở nộp hồ sơ**, chọn ngày bắt đầu/kết thúc nhận hồ sơ và thêm ít nhất một tiêu chí đang áp dụng. Khi đợt bắt đầu nhận hồ sơ, các tài khoản đại diện hoạt động sẽ thấy thông báo trong biểu tượng chuông. Sau ngày kết thúc, trạng thái tự chuyển sang **Đang kiểm tra** khi ứng dụng nhận request tiếp theo. Cán bộ có 10 ngày tính từ ngày kế tiếp để xét duyệt; hết thời hạn, đợt tự chuyển sang **Đã kết thúc**. Cán bộ cũng có thể đóng sớm nếu đã xử lý xong.
3. Đại diện đăng nhập, tạo hồ sơ tại `/evaluations/new`, tự chấm điểm và tải minh chứng cần thiết lên.
4. Cán bộ mở **Hồ sơ bình xét** để kiểm tra minh chứng (PDF/ảnh mở xem trực tiếp trong trình duyệt), điều chỉnh điểm, rồi chọn **Đã kiểm tra hồ sơ** để hệ thống tự từ chối hoặc xếp loại và gán kết quả.
5. Cán bộ xem báo cáo tại `/evaluations/statistics`.

Các route quản lý dành cho cán bộ phường. Đại diện chỉ xem và chỉnh sửa hồ sơ thuộc khu dân cư được phân công. Tệp minh chứng được lưu trong `uploads/`, giới hạn theo cấu hình ứng dụng; thư mục upload không được đưa lên GitHub. PDF và ảnh xem trực tiếp được; trình duyệt có thể không xem được Word/Excel nên các định dạng đó vẫn có liên kết tải xuống.

### Quy tắc điểm liệt

- Các tiêu chí về **hòa giải** và **trẻ em trong độ tuổi đến trường** yêu cầu cán bộ nhập tỷ lệ thực tế; dưới 85% ở TC2 hoặc dưới 100% ở TC9 là điểm liệt và hồ sơ tự bị từ chối. Khi mã hiển thị không theo thứ tự nghiệp vụ, phần mềm nhận diện theo nội dung tiêu chí.
- Các tiêu chí về **an ninh, trật tự**, **bảo vệ người yếu thế**, **phát sinh hộ nghèo mới** và **mê tín dị đoan/nếp sống văn minh** hiển thị cờ để cán bộ xác nhận vi phạm tuyệt đối; có vi phạm thì hồ sơ tự bị từ chối.
- Tiêu chí về **Gia đình văn hóa** được xét theo điểm cán bộ, không nhập tỷ lệ: với mức tối đa 9 điểm, từ 7,65 điểm đủ điều kiện xét Xuất sắc, từ 6,75 điểm đủ điều kiện xét Khá.
- Khi cán bộ chọn **Đã kiểm tra hồ sơ**, hệ thống xét tổng điểm theo thang 100, điểm từng tiêu chí và tổng điểm theo nhóm. Xuất sắc yêu cầu tổng 90–100, mỗi nhóm đạt ít nhất 80% điểm tối đa của nhóm và TC10 đạt ít nhất 85%; hệ thống gán danh hiệu Khu dân cư văn hóa tiêu biểu và ghi đề nghị khen thưởng. Khá yêu cầu tổng từ 75 đến dưới 90, mọi tiêu chí đạt ít nhất 60% và TC10 đạt ít nhất 75%; lưu mức Khá nhưng không gán danh hiệu.
- Hồ sơ tự bị từ chối nếu tổng dưới 75, có tiêu chí dưới 50%, hoặc không đạt điều kiện của bất kỳ mốc nào. Tiêu chí từ 50% đến dưới 60% cũng không được xếp Khá.
- Các tiêu chí ngoài những nhóm nêu trên không có điểm liệt theo cấu hình mặc định.
- Điều kiện sàn tối thiểu 20/25 điểm cho mỗi nhóm chưa được áp dụng tự động; hiện hệ thống chỉ kiểm tra ngưỡng 80% nhóm khi xét Xuất sắc.

## Kiểm thử

Chạy bộ kiểm thử tự động:

```powershell
python -m unittest discover -s tests -v
```

Kiểm thử dùng SQLite tạm thời và không thay đổi database XAMPP. Có thể kiểm tra migration đang áp dụng bằng:

```powershell
flask --app run db current
```
