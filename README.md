# ME4509 · Nhận dạng, đo và theo dõi các khối hình học

**Bài tập lớn Xử lý ảnh · Trường Cơ khí, Đại học Bách khoa Hà Nội**

Giảng viên hướng dẫn **TS. Dương Văn Lạc**

[Đọc báo cáo PDF](Bao-cao-ME4509.pdf) · [Tải bản Word](Bao-cao-ME4509.docx?raw=1) · [Hướng dẫn iVCam](HUONG_DAN_ME4509.md) · [Đối chiếu mã nguồn với bài giảng](docs/THAM_KHAO.md)

PlanarVision nhận dạng hình chữ nhật, tam giác đều và hình tròn trên mặt bàn. Chương trình gán ID cho từng vật, theo dõi tâm và đo kích thước. Khi có hồ sơ hiệu chuẩn, chương trình đổi tọa độ ảnh sang milimét trên mặt phẳng đo.

| Bạn muốn làm gì? | Cách bắt đầu trên Windows |
| --- | --- |
| Chạy thử chưa cần camera | Sau khi [cài đặt](#setup), mở **ME4509.cmd** và chọn **1 Nguồn → Demo**. |
| Hiệu chuẩn camera điện thoại | Kết nối iVCam, mở **Calib.cmd** rồi chọn **Kiểm tra góc**. Xem [cách đặt bàn cờ](#camera). |
| Kiểm tra kết quả trong báo cáo | [Chạy mô phỏng 360 khung hình](#demo) và tính lại sai số ở Bảng 8. |
| Tìm thuật toán theo chương | Mở [bảng tra cứu mã nguồn](#source). |

![Khung hình mô phỏng 91 có chữ nhật ID 1, tam giác ID 2 và hình tròn ID 3](docs/demo-frame-91.png)

*Khung hình 91 trong mô phỏng. Mũi tên trên hình tròn biểu diễn bán kính. Hình tròn không có góc đặt xác định.*

<a name="setup"></a>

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

Cả [ME4509.cmd](ME4509.cmd) và [Calib.cmd](Calib.cmd) đều ưu tiên môi trường `.venv` trong thư mục dự án. Nếu đã tải bản cũ bằng Git, chạy `git pull --ff-only` trong thư mục đó để cập nhật.

## 2. Chạy thử với ba vật

Nhấp đúp **ME4509.cmd** hoặc chạy `.\.venv\Scripts\python.exe -B me4509.py` trong PowerShell.

1. Vào **1 Nguồn → Demo • 3 khối chuyển động**. Chương trình tự tạo cảnh và mặt phẳng chuẩn 300 × 200 mm.
2. Quan sát ID, tâm G và đường viền từng vật. Chuyển sang **Nhị phân** để xem vùng trắng mà chương trình dùng làm mặt nạ.
3. Trong **3 Đo**, chọn **Bắt đầu ghi CSV**, chờ vài giây rồi bấm **Dừng ghi và lưu**. Thanh trạng thái hiển thị thư mục kết quả.

<a name="camera"></a>

## 3. Đo bằng camera điện thoại

Mở [iVCam](https://www.e2esoft.com/ivcam/) trên điện thoại và máy tính. Khi đã thấy hình trên máy tính, cố định điện thoại và nhấp đúp **Calib.cmd**. Chương trình mở thẻ **2 Calib**, yêu cầu camera **0** qua **DirectShow** ở **640 × 480 px**. Kiểm tra kích thước ảnh thực tế trên thanh trạng thái trước khi chụp.

Nếu iVCam nằm ở chỉ số 1, bạn có thể chạy `.\Calib.cmd 1` hoặc vào **1 Nguồn** để chọn lại camera rồi bấm **Mở iVCam**. Lối tắt chỉ mở nguồn hình. Bạn quyết định lúc chụp và lưu hồ sơ.

| Mẫu bàn cờ A4 ngang | Giao điểm bên trong | Số điểm cần thấy |
| --- | --- | ---: |
| [11 × 8 ô](docs/Ban_co_A4_11x8_o_20mm.pdf) · mặc định của Calib.cmd | 10 × 7 | 70 |
| [10 × 7 ô](docs/Ban_co_A4_10x7_o_20mm.pdf) | 9 × 6 | 54 |

1. **Kiểm tra kích thước ô.** In ở tỷ lệ 100%, đo 5 ô liền nhau và chia chiều dài cho 5. Nhập kết quả vào **Cạnh một ô (mm)**.
2. **Tính K và D.** Đưa cả bàn cờ và viền trắng vào ảnh. Bấm **Kiểm tra góc**, đối chiếu số điểm rồi chụp ở nhiều tư thế. Phần mềm cần tối thiểu 10 ảnh hợp lệ để tính thông số nội tại và độ méo.
3. **Tính H.** Kê mặt in của bàn cờ ở cùng độ cao với mặt trên của vật. Nhập kích thước vùng đo rồi bấm **Tìm 70 góc, tính H và lưu** hoặc **Tìm 54 góc, tính H và lưu** theo mẫu đã chọn. Tính lại H nếu di chuyển chân máy.
4. **Đo và đối chiếu.** Trong **3 Đo**, kiểm tra đoạn chuẩn 100 mm ở tâm và bốn góc trước khi đặt vật. Ghi lại kết quả từng vị trí, kể cả lần đo lệch. Trong **4 Thử**, bạn có thể nhập số đo độc lập theo [mẫu CSV](docs/trials.csv).

Xem [hướng dẫn vận hành](HUONG_DAN_ME4509.md) để nạp lại hồ sơ, kiểm tra bóng đổ và bù ảnh hưởng của thành bên.

<a name="demo"></a>

## 4. Chạy từ dòng lệnh

### Đối chiếu Bảng 8 trong báo cáo

Chạy hai lệnh trong cùng cửa sổ PowerShell. Lệnh đầu lưu kết quả vào một thư mục mới và gán đường dẫn cho `$run`. Lệnh thứ hai tính lại sai số ở **Bảng 8, trang 27**.

```powershell
$run = .\.venv\Scripts\python.exe -B me4509.py --demo --frames 360
.\.venv\Scripts\python.exe -B scripts\verify_me4509_demo.py "$run\measurements.csv"
```

Bản chạy mẫu có 360 khung hình, 1.080 lần quan sát và ba ID ổn định. Các số dưới đây là sai số tuyệt đối trung bình trên **dữ liệu mô phỏng**. Mô hình dựng ảnh và mô hình tham chiếu dùng chung hình học lý tưởng. Các sai số nhỏ này cho biết mức khớp giữa hai phép tính, chưa phản ánh sai số do ống kính, ánh sáng và vị trí đặt vật.

| Vật | Sai số tâm (mm) | Sai số kích thước (mm) | Sai số góc (°) |
| --- | ---: | ---: | ---: |
| Chữ nhật, chiều dài L | 0,00065 | 0,00279 | 0,00154 |
| Tam giác đều, cạnh a | 0,00221 | 0,00437 | 0,00269 |
| Hình tròn, bán kính R | 0,00070 | 0,01067 | — |

### Đọc ảnh hoặc video

Thay đường dẫn ví dụ bằng tệp thực. Bỏ `--profile` nếu chỉ cần số đo theo pixel. Hồ sơ hiệu chuẩn phải khớp với camera, vị trí đặt máy và độ phân giải khi thu ảnh.

```powershell
.\.venv\Scripts\python.exe -B me4509.py --input ".\data\anh.jpg"
.\.venv\Scripts\python.exe -B me4509.py --input ".\data\video.mp4" --profile ".\calibration\plane_...\profile.json" --frames 300
```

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

Lệnh đầu chạy 49 kiểm thử. Lệnh thứ hai cần môi trường đồ họa và dùng camera mô phỏng để kiểm tra hai mẫu bàn cờ, hiệu chuẩn, nạp lại hồ sơ, theo dõi và ghi dữ liệu. Độ chính xác trên vật thật cần được đối chiếu riêng với thước đo.

Khi sửa mã, có thể dùng [cấu hình Ruff](ruff.toml) để kiểm tra định dạng. Ruff là công cụ phát triển tùy chọn.

```powershell
.\.venv\Scripts\python.exe -m pip install ruff==0.15.5
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
```

<a name="source"></a>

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
| Mở nhầm webcam hoặc ảnh đen | Xác nhận iVCam trên máy tính đã có hình. Thử `.\Calib.cmd 1` hoặc chọn lại chỉ số và chế độ mở tại **1 Nguồn**. |
| Chỉ thấy đơn vị `px` | Nạp đúng `profile.json` hoặc tính H trong **2 Calib**. |
| Bóng dính vào vật, vật sáng màu bị mất | Xem ảnh nhị phân, thử bật hoặc tắt **Khử bóng trên giấy sáng**, rồi chọn **Áp dụng và khởi tạo lại ID**. |
