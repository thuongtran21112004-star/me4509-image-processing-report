# Đối chiếu bài giảng, báo cáo và mã nguồn

[Chạy chương trình](../README.md) · [Báo cáo ME4509](../Bao-cao-ME4509.pdf) · [Thực hành với camera](../HUONG_DAN_ME4509.md)

Ký hiệu **[1]–[8]** trong chú thích mã nguồn theo thứ tự tài liệu ở trang 31 của báo cáo. Với bài giảng của **TS. Dương Văn Lạc (Dr. Duong Van Lac)**, số slide là số in trên từng trang chiếu. Một trang PDF bài giảng có thể chứa bốn slide.

## 1. Tra cứu theo bài giảng ME4509 [1]

| Chương và slide | Nội dung bài giảng | Cách dùng trong bài tập |
| --- | --- | --- |
| Ch. 3, *Image Enhancement in the Spatial Domain*, slide 92 | Gaussian Blurring | [Làm trơn ảnh xám](../src/me_shapes.py#L288-L294) với nhân 3 × 3 khi khử bóng, 5 × 5 trong các trường hợp còn lại. |
| Ch. 5, *Morphological Image Processing*, slide 65–68 | Erosion, Dilation, Opening, Closing | [Mở rồi đóng ảnh nhị phân](../src/me_shapes.py#L303-L307). Nhóm dùng phần tử cấu trúc elip 3 × 3. |
| Ch. 6, *Image Segmentation*, slide 37–40 và 62 | Intensity Thresholding, Global and Adaptive Thresholding | [Tạo mặt nạ](../src/me_shapes.py#L295-L302). Slide 39 minh họa cách lặp theo trung bình hai lớp. Khi đặt ngưỡng −1, chương trình dùng Otsu [5] trên vùng đo. |
| Ch. 8, *Camera Model and 3D Reconstruction*, slide 9–15 và 21 | Projection Matrix, Camera Calibration, Radial Distortion | [Tạo hồ sơ](../src/calibration.py) và [đổi tọa độ](../src/geometry.py#L25-L30) giữa ảnh và mặt phẳng đo. |
| Ch. 8, slide 51–55 | Tutorial OpenCV Camera Calibration | [Tìm góc bàn cờ](../src/me_calib.py#L30-L51), [tính K và D](../src/me_calib.py#L70-L104), kiểm tra sai số tái chiếu theo pixel. |

## 2. Ghi chú thực hành

### Camera Calibration · Báo cáo mục 2.1–2.2

**Đầu vào** gồm ảnh bàn cờ từ nhiều góc nhìn, kích thước ảnh và cạnh ô theo mm. **Đầu ra** gồm ma trận nội tại K, hệ số méo D và phép biến đổi H từ ảnh đã khử méo về mặt phẳng đo.

- `findChessboardCorners` nhận số **góc trong** theo chiều ngang và dọc. Với 11 × 8 ô, truyền `(10, 7)` và kiểm tra đủ 70 điểm. Xem [hướng dẫn hiệu chuẩn của OpenCV][calib].
- `cornerSubPix` tinh chỉnh tọa độ góc. Khi cách tìm ban đầu thất bại, chương trình thử `findChessboardCornersSB`.
- [Hàm make_plane](../src/me_calib.py#L114-L165) đặt gốc dưới trái. Trục X hướng sang phải và trục Y hướng lên. Sai số tái chiếu của K, D tính bằng pixel. Sai số khớp lưới của H tính bằng mm.
- **Kiểm tra** bằng một đoạn thước độc lập đặt ở cùng độ cao với mặt trên vật. Đổi độ cao mặt phẳng có thể làm thay đổi tỷ lệ đo.

### Thresholding and Morphology · Báo cáo mục 3.1–3.2

Đầu vào là ảnh BGR. Sau bước [Gaussian Blurring][blur], chương trình chọn ngưỡng trên ảnh xám và biểu diễn vật bằng các điểm trắng. Với khối tối trên giấy sáng, chương trình đảo kết quả nhị phân.

```python
# Select the threshold from the region of interest [5].
sample = gray[roi > 0] if cal else gray
thresh, _ = cv2.threshold(sample, 0, 255, cv2.THRESH_OTSU)
```

Đoạn trên minh họa nhánh tự động của [segment](../src/me_shapes.py#L288-L307). Khi bật khử bóng, [hàm _shadow_threshold](../src/me_shapes.py#L267-L276) còn giới hạn ngưỡng theo độ sáng của giấy và lõi vật. Hệ số 0,24 do nhóm chọn cho khối tối trên giấy sáng. Xem [cách OpenCV triển khai Otsu][threshold].

```python
# Remove small white regions, then fill small gaps [1, Ch. 5, slides 67–68] [6].
kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
for op in (cv2.MORPH_OPEN, cv2.MORPH_CLOSE):
    mask = cv2.morphologyEx(mask, op, kernel)
```

**Kiểm tra** ảnh nhị phân trước khi đo. Nếu khối màu nhạt biến mất, tắt khử bóng và quan sát lại. Hình 3 ở trang 13 minh họa tình huống này.

### Contour Features · Báo cáo mục 3.3–4.2

[Hàm classify](../src/me_shapes.py#L174-L264) dùng diện tích, chu vi, bao lồi và số đỉnh xấp xỉ [7]. Các giới hạn như độ tròn 0,78 và tỷ số cạnh 1,10 là tham số của dự án. Bảng 2 ở trang 15 liệt kê điều kiện cho từng hình.

**Ví dụ.** Hình vuông có độ tròn π/4 ≈ 0,785 nên vẫn vượt ngưỡng 0,78. Vì thế chương trình kiểm tra đa giác bốn đỉnh trước khi thử khớp đường tròn. Khi tính góc, chu kỳ của hình chữ nhật là 180° và của tam giác đều là 120°. Hình tròn để trống trường góc.

### Kalman Filter · Báo cáo mục 5.1–5.3

[Tracker.update](../src/tracking.py#L50-L110) dự đoán tâm từ vị trí và vận tốc [8]. [Hàm assignment](../src/tracking.py#L22-L40) dùng quy hoạch động để ghép được nhiều cặp hợp lệ nhất, sau đó chọn tổng chi phí nhỏ nhất. Việc ghép riêng theo loại hình, giữ dự đoán 0,65 giây và xác nhận ID sau ba khung liên tiếp là lựa chọn của nhóm cho ME4509.

**Kiểm tra** cột `status`. Khi một vật bị che, dòng `predicted` cho biết tâm dự đoán. Chỉ lấy kích thước mới khi quan sát lại được vật.

## 3. Tài liệu theo số trích dẫn trong báo cáo

1. Dương Văn Lạc. *ME4509: Image Processing in Mech.* Bài giảng học phần Xử lý ảnh, Trường Cơ khí, Đại học Bách khoa Hà Nội. Các chương và số slide được đối chiếu ở mục 1.
2. Zhengyou Zhang (2000). [A Flexible New Technique for Camera Calibration](https://doi.org/10.1109/34.888718). *IEEE Transactions on Pattern Analysis and Machine Intelligence*, 22(11), 1330–1334.
3. OpenCV 4.13.0. [Camera Calibration][calib].
4. OpenCV 4.13.0. [Basic Concepts of the Homography Explained with Code](https://docs.opencv.org/4.13.0/d9/dab/tutorial_homography.html).
5. Nobuyuki Otsu (1979). [A Threshold Selection Method from Gray-Level Histograms](https://doi.org/10.1109/TSMC.1979.4310076). *IEEE Transactions on Systems, Man, and Cybernetics*, 9(1), 62–66.
6. OpenCV 4.13.0. [Morphological Transformations](https://docs.opencv.org/4.13.0/d9/d61/tutorial_py_morphological_ops.html).
7. OpenCV 4.13.0. [Contour Features](https://docs.opencv.org/4.13.0/dd/d49/tutorial_py_contour_features.html).
8. R. E. Kalman (1960). [A New Approach to Linear Filtering and Prediction Problems](https://doi.org/10.1115/1.3662552). *Journal of Basic Engineering*, 82(1), 35–45.

[blur]: https://docs.opencv.org/4.13.0/d4/d13/tutorial_py_filtering.html
[threshold]: https://docs.opencv.org/4.13.0/d7/d4d/tutorial_py_thresholding.html
[calib]: https://docs.opencv.org/4.13.0/dc/dbb/tutorial_py_calibration.html
