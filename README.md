# Nhận dạng, đo và theo dõi các khối hình học bằng camera điện thoại

Báo cáo bài tập lớn học phần **ME4509 – Xử lý ảnh**, Trường Cơ khí, Đại học Bách khoa Hà Nội. Giảng viên hướng dẫn là TS. Dương Văn Lạc.

**[Đọc báo cáo PDF](Bao-cao-ME4509.pdf)** · [Tải bản Word để chỉnh sửa](Bao-cao-ME4509.docx?raw=1)

Một camera cố định quan sát các khối chữ nhật, tam giác đều và tròn trên mặt bàn. Hệ thống dùng Python và OpenCV để tách vật khỏi nền, đổi tọa độ ảnh sang milimét và theo dõi từng vật qua nhiều khung hình. Các chương về phương pháp đặt công thức toán bên cạnh đoạn mã thực hiện và ví dụ tính toán.

## Tra cứu theo chương

| Chương | Nội dung | Trang |
| --- | --- | ---: |
| I | Bài toán, chức năng và điều kiện đo | 8–10 |
| II | Thu ảnh, hiệu chuẩn camera và đổi tọa độ | 11–12 |
| III | Phân ngưỡng Otsu, xử lý bóng đổ và phân loại hình | 13–16 |
| IV | Xác định tâm, kích thước và góc đặt | 17–18 |
| V | Theo dõi bằng bộ lọc Kalman, ghép ID và lưu dữ liệu | 19–23 |
| VI | Đối chiếu kết quả trên ảnh thật và dữ liệu mô phỏng | 24–28 |
| VII | Kết luận, bài học kinh nghiệm và lời cảm ơn | 29–30 |
| | Tài liệu tham khảo và phụ lục | 31–32 |

## Đọc kết quả thực nghiệm

- **Đo đoạn chuẩn 100 mm (trang 24).** Ba trong năm vị trí đạt ngưỡng sai số 1 mm ngay lần đầu. Hai vị trí còn lại đạt sau khi đo lại. Bảng 5 giữ cả số đo ban đầu để người đọc đối chiếu.
- **Ảnh chụp thực tế (trang 25–26).** Ở khung hình 228, chương trình nhận được bốn khối tối và bỏ sót khối màu xanh. Hình 7 và Bảng 6 cho phép so sánh nhãn với số đo.
- **Mô phỏng (trang 27).** Ba vật giữ nguyên ID qua 360 khung hình. Sai số ở Bảng 8 được tính theo quỹ đạo và kích thước đã biết trong mô phỏng.

Đợt đánh giá 30 lượt trên vật thật ở trang 28 là kế hoạch kiểm chứng. Các ngưỡng trong Bảng 9 là mục tiêu cho đợt đo này.
