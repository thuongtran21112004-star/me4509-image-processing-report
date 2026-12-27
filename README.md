# ME4509 · Nhận dạng, đo và theo dõi các khối hình học

Dùng camera điện thoại để đo các vật hình chữ nhật, tam giác đều và hình tròn trên mặt bàn. Chương trình xác định tâm, kích thước, góc đặt và giữ mã ID khi vật di chuyển. Có thể chạy thử bằng dữ liệu mô phỏng trước khi kết nối camera.

**Xử lý ảnh – Trường Cơ khí, Đại học Bách khoa Hà Nội**  ·  Giảng viên hướng dẫn **TS. Dương Văn Lạc**

[Đọc báo cáo PDF](Bao-cao-ME4509.pdf) · [Tải bản Word](Bao-cao-ME4509.docx?raw=1) · [Hướng dẫn đo bằng iVCam](HUONG_DAN_ME4509.md) · [Đối chiếu mã nguồn với bài giảng](docs/THAM_KHAO.md)

## 1. Cài đặt trên Windows

Cài [Python 3.12](https://www.python.org/downloads/windows/) với **pip**, **Tcl/Tk** và tùy chọn **Add Python to PATH**. Nếu tải bằng lệnh, cài thêm [Git](https://git-scm.com/downloads/win). Mở PowerShell và chạy từng dòng.

```powershell
git clone https://github.com/thuongtran21112004-star/me4509-image-processing-report.git
cd me4509-image-processing-report
```

Nếu tải bằng **Code → Download ZIP**, hãy giải nén và mở PowerShell trong thư mục chứa `me4509.py`. Bắt đầu từ các lệnh dưới đây.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Tệp [requirements.txt](requirements.txt) cố định phiên bản NumPy, OpenCV và Pillow. Các lệnh gọi thẳng Python trong `.venv` nên bạn có thể dùng PowerShell mà không cần kích hoạt môi trường.

## 2. Chạy thử với ba vật

Nhấp đúp **ME4509.cmd** hoặc mở giao diện bằng lệnh sau.

```powershell
.\.venv\Scripts\python.exe -B me4509.py
```

1. Vào **1 Nguồn → Demo • 3 khối chuyển động**. Chương trình tự tạo cảnh và mặt phẳng chuẩn 300 × 200 mm.
2. Quan sát ID, tâm G và đường viền từng vật. Chuyển sang **Nhị phân** để xem vùng trắng mà chương trình dùng làm mặt nạ.
3. Trong **3 Đo**, chọn **Bắt đầu ghi CSV**, chờ vài giây rồi bấm **Dừng ghi và lưu**. Thanh trạng thái hiển thị thư mục kết quả.

![Khung hình mô phỏng 91 có chữ nhật ID 1, tam giác ID 2 và hình tròn ID 3](docs/demo-frame-91.png)

*Khung hình 91 trong mô phỏng. Mũi tên trên hình tròn biểu diễn bán kính. Hình tròn không có góc đặt xác định.*

## 3. Chạy bằng dòng lệnh và đối chiếu báo cáo

Chạy hai lệnh trong cùng cửa sổ PowerShell. Lệnh đầu lưu kết quả vào một thư mục mới và gán đường dẫn cho `$run`. Lệnh thứ hai tính lại sai số ở **Bảng 8, trang 27**.

```powershell
$run = .\.venv\Scripts\python.exe -B me4509.py --demo --frames 360
.\.venv\Scripts\python.exe -B scripts\verify_me4509_demo.py "$run\measurements.csv"
```

Kết quả dự kiến gồm 360 khung hình, 1.080 lần quan sát và ba ID ổn định. Các số dưới đây là sai số tuyệt đối trung bình trên **dữ liệu mô phỏng**.

| Vật | Sai số tâm (mm) | Sai số kích thước (mm) | Sai số góc (°) |
| --- | ---: | ---: | ---: |
| Chữ nhật, chiều dài L | 0,00065 | 0,00279 | 0,00154 |
| Tam giác đều, cạnh a | 0,00221 | 0,00437 | 0,00269 |
| Hình tròn, bán kính R | 0,00070 | 0,01067 | — |

Để xử lý một ảnh hoặc video của bạn, thay đường dẫn ví dụ bằng tệp thực. Bỏ `--profile` nếu chỉ cần số đo theo pixel. Hồ sơ hiệu chuẩn phải khớp với camera, vị trí đặt máy và độ phân giải khi thu ảnh.

```powershell
.\.venv\Scripts\python.exe -B me4509.py --input ".\data\anh.jpg"
.\.venv\Scripts\python.exe -B me4509.py --input ".\data\video.mp4" --profile ".\calibration\plane_...\profile.json" --frames 300
```

## 4. Đo bằng camera điện thoại

| Bước | Thao tác | Kiểm tra |
| --- | --- | --- |
| **1 Nguồn** | Mở [iVCam](https://www.e2esoft.com/ivcam/) trên máy tính và điện thoại, cố định điện thoại rồi chọn **Mở iVCam**. | Thấy đúng mặt bàn, ảnh ổn định và không bị lật. |
| **2 Calib** | In một trong hai mẫu bàn cờ bên dưới ở tỷ lệ 100%. Chụp bảng ở nhiều góc để tính K, D. Sau đó đặt bảng ngang mặt trên của vật và tính H. | Xác nhận số góc trong và kiểm tra trục tọa độ trên ảnh chuẩn. |
| **3 Đo** | Dùng thước kiểm tra đoạn 100 mm tại tâm và bốn góc. Đặt các khối rời nhau trên nền sáng. | Đối chiếu đường viền với mặt trên của từng khối. Mục tiêu kiểm tra thước là 99–101 mm. |
| **4 Thử** | Tạo đợt đo mới, đặt một vật mỗi lượt và nhập số đo chuẩn độc lập. | Ghi nhận cả những lượt sai hoặc bỏ sót. Mẫu [trials.csv](docs/trials.csv) gồm 30 lượt chưa điền. |

**Mẫu in A4 ngang** · [11 × 8 ô, 70 góc trong](docs/Ban_co_A4_11x8_o_20mm.pdf) · [10 × 7 ô, 54 góc trong](docs/Ban_co_A4_10x7_o_20mm.pdf)

Đo lại chiều dài 5 ô liền nhau sau khi in. Chia kết quả cho 5 và nhập vào **Cạnh một ô (mm)**. Nếu di chuyển camera, hãy tính lại H. Xem [quy trình hiệu chuẩn và đánh giá](HUONG_DAN_ME4509.md) để kiểm tra từng bước.

## 5. Đọc dữ liệu đầu ra

Mỗi phiên ghi tạo thư mục riêng trong `results/`. Chương trình lưu hồ sơ máy ảnh trong `calibration/`. Hai thư mục này được tạo khi cần và được Git bỏ qua.

| Tệp | Nội dung |
| --- | --- |
| `measurements.csv` | Số khung hình, thời gian, ID, lớp hình, trạng thái, đơn vị và số đo |
| `metadata.json` | Nguồn ảnh, tham số xử lý, thông tin hiệu chuẩn và số khung đã ghi |
| `first/`, `last/` | Ảnh gốc, ảnh hiệu chỉnh, mặt nạ, ảnh chú thích và `objects.csv` ở đầu và cuối phiên chạy bằng dòng lệnh |
| `overlay.avi` | Video có chú thích khi chạy mô phỏng, xử lý video hoặc bật ghi video trong giao diện |
| `summary.json` | Tổng hợp sai số sau khi phân tích một đợt thử |

Để lọc số đo thực theo milimét, chọn các dòng có `status=measured`, `unit=mm` và `synthetic=False`. Dòng `predicted` chỉ có tâm dự đoán. Cột góc của hình tròn để trống.

## 6. Kiểm thử

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B scripts\verify_me4509_gui.py
```

Bộ kiểm thử gồm 46 trường hợp. Lệnh thứ hai cần môi trường đồ họa và dùng camera mô phỏng để kiểm tra giao diện, hiệu chuẩn, theo dõi, chụp ảnh và ghi CSV. Phần đánh giá 30 lượt trên vật thật ở trang 28 là kế hoạch thử nghiệm.

## 7. Tìm mã nguồn theo báo cáo

| Chương | Trang | Tệp chính |
| --- | ---: | --- |
| I. Bài toán và chức năng | 8–10 | [me4509.py](me4509.py), [me_station.py](src/me_station.py) |
| II. Hiệu chuẩn và tọa độ | 11–12 | [me_calib.py](src/me_calib.py), [geometry.py](src/geometry.py) |
| III–IV. Phân đoạn, nhận dạng, đo hình | 13–18 | [me_shapes.py](src/me_shapes.py), [segmentation.py](src/segmentation.py) |
| V. Theo dõi và lưu kết quả | 19–23 | [tracking.py](src/tracking.py), [me_pipeline.py](src/me_pipeline.py), [me_run.py](src/me_run.py) |
| VI. Thực nghiệm | 24–28 | [me_demo.py](src/me_demo.py), [me_trials.py](src/me_trials.py), [kiểm tra Bảng 8](scripts/verify_me4509_demo.py) |
| VII. Kết luận, tài liệu và phụ lục | 29–32 | [Ghi chú thuật toán và nguồn tham khảo](docs/THAM_KHAO.md) |

**Chương trình chính là `me4509.py`.** Tệp [app.py](app.py) chạy phiên bản PlanarVision ban đầu dành cho hình chữ nhật. Tệp [calibrate_camera.py](calibrate_camera.py) hỗ trợ hiệu chuẩn từ một thư mục ảnh bàn cờ.

## 8. Xử lý lỗi thường gặp

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| Windows không tìm thấy `python` | Thử `py -3.12 -m venv .venv` rồi tiếp tục từ bước cài thư viện. |
| Thiếu `cv2` hoặc `PIL` | Chạy lại lệnh cài `requirements.txt` bằng Python trong `.venv`. |
| Thiếu `tkinter` | Bổ sung Tcl/Tk trong bộ cài Python và mở lại chương trình. |
| Mở nhầm webcam hoặc ảnh đen | Chọn lại chỉ số camera, thử DirectShow hoặc MSMF và đóng ứng dụng khác đang dùng camera. |
| Chỉ thấy đơn vị `px` | Nạp đúng `profile.json` hoặc tính H trong **2 Calib**. |
| Bóng dính vào vật, vật sáng màu bị mất | Xem ảnh nhị phân, thử bật hoặc tắt **Khử bóng trên giấy sáng**, rồi chọn **Áp dụng và khởi tạo lại ID**. |
