# ME4509 · Hiệu chuẩn và đo bằng camera điện thoại

[Cài đặt trên Windows](README.md#setup) · [Mẫu 11 × 8 ô](docs/Ban_co_A4_11x8_o_20mm.pdf) · [Mẫu 10 × 7 ô](docs/Ban_co_A4_10x7_o_20mm.pdf)

Nếu iVCam đã hiện hình trên máy tính, mở **Calib.cmd** để vào thẳng **2 Calib**. Lối tắt chọn camera 0, DirectShow, 640 × 480 px và bàn cờ 11 × 8 ô. Để dùng camera khác, thay `1` bằng chỉ số phù hợp trong lệnh sau.

```powershell
.\Calib.cmd 1
```

Bạn cũng có thể chạy `.\.venv\Scripts\python.exe -B me4509.py --calib 1`. Nếu đã thấy đúng hình, chuyển đến mục 3. Muốn chọn nguồn bằng tay hoặc chạy thử, mở **ME4509.cmd**. Mỗi lần đổi nguồn, phần mềm bắt đầu phiên theo dõi mới.

## 1 · Kiểm tra nhanh không cần camera

Chọn **1 Nguồn → Demo**. Bạn sẽ thấy ba khối chuyển động (chữ nhật, tam giác đều, tròn), nhãn, ID, tọa độ G, số đo và góc. Chọn danh sách phía trên ảnh để xem ảnh gốc, ảnh đã khử méo hoặc ảnh nhị phân. Dữ liệu demo luôn mang nhãn mô phỏng. Ứng dụng từ chối hồ sơ mô phỏng cho nguồn thật.

## 2 · Đặt điện thoại lên chân máy và nhận ảnh

1. Mở [iVCam](https://www.e2esoft.com/ivcam/) trên PC và điện thoại. Chờ thấy hình trên PC. Có thể thử USB hoặc Wi-Fi. Ứng dụng đọc webcam ảo trên Windows.
2. Đặt camera sau nhìn xuống, gá chắc, chừa độ chùng cho dây. Dùng nền trắng mờ, hai nguồn sáng tán xạ, ba khối cùng màu tối. Tắt lật gương, thay nền và hiệu ứng. Giữ nguyên ống kính, chiều ảnh và zoom. Khóa nét nếu điện thoại và phiên bản iVCam hỗ trợ.
3. Chọn **1 Nguồn → Mở iVCam**. Nếu thấy webcam laptop, đổi chỉ số 0 sang 1, 2… rồi mở lại. Nếu hình đen hoặc không mở được, thử chế độ DirectShow hay MSMF và đóng chương trình khác đang chiếm webcam. Kiểm tra kích thước thực ở thanh trên.
4. Chờ ảnh ổn định. Di chuyển tay rồi rút ra, quan sát xem ảnh có đổi tỷ lệ. Giữ chữ chèn của iVCam bên ngoài vùng đo.

Trước khi tính H, ứng dụng vẫn theo dõi bằng pixel. Trong lúc hiệu chuẩn, không cần đóng nguồn hay tắt iVCam.

## 3 · Hiệu chuẩn lần đầu

Bài giảng ME4509 của TS. Dương Văn Lạc, chương 8, slide 51–55 trình bày cách tìm góc bàn cờ và xác định tham số camera. Xem [ghi chú và các hàm OpenCV tương ứng](docs/THAM_KHAO.md).

### A. Tính thông số camera K, D

- In A4 ngang ở tỷ lệ 100%. Dùng [bàn cờ 11 × 8 ô](docs/Ban_co_A4_11x8_o_20mm.pdf) (10 × 7 góc trong, tổng 70) hoặc [bàn cờ 10 × 7 ô](docs/Ban_co_A4_10x7_o_20mm.pdf) (9 × 6 góc trong, tổng 54). Dán phẳng lên nền cứng, giữ đủ lề trắng.
- Mở **2 Calib**, đưa trọn bảng vào khung và bấm **Kiểm tra góc • không lưu**. Khi chưa chụp ảnh, phần mềm thử cả hai kích thước và chọn bảng tìm được. Kiểm tra các chấm màu có trùng với mọi giao điểm bên trong hay không. Bước này chưa tính hiệu chuẩn.
- Đo 5 ô liền nhau theo cả hai chiều bằng thước thật. Nếu hai chiều bằng nhau, chia chiều dài cho 5 rồi nhập **Cạnh một ô (mm)**. Chỉ giữ 20 mm nếu 5 ô dài 100 mm. Nếu hai chiều lệch nhau, kiểm tra tỷ lệ in và độ phẳng.
- Bấm **Chụp bàn cờ** khi ảnh rõ. Di chuyển và nghiêng bảng về các phía, giữ chân máy đứng yên. Chụp 15–25 ảnh khác nhau. Phần mềm từ chối tư thế gần trùng và khóa thông số bảng từ ảnh đầu tiên. Để đổi bảng, chọn **Bắt đầu lại bộ ảnh nội tại**.
- Bấm **Tính và lưu K, D**. Xem giá trị RMS tái chiếu theo pixel. Nếu cao, xem lại độ nét, độ phẳng và độ đa dạng tư thế. Ảnh và intrinsics.json nằm trong calibration/lens_…/. Độ chính xác theo mm cần đối chứng riêng.

### B. Tính H sau khi cố định chân máy

1. Bỏ mẫu khỏi bàn. Kê mặt có in bàn cờ ngang mặt trên thực tế của khối, tính cả tấm đỡ và giấy. Đo chiều cao thực tế của khối và bề mặt chuẩn trước khi tính H. Chỉnh cạnh dài của bảng theo chiều ngang màn hình, tâm bảng trùng tâm vùng muốn đo.
2. Nhập **rộng và cao của vùng đo**, ví dụ 300 × 200 mm nếu vùng này nằm gọn trong ảnh thật. Phần mềm dùng toàn bộ giao điểm bên trong và đặt gốc O ở góc dưới trái của vùng đo. X tăng sang phải, Y tăng lên trên.
3. Kiểm tra lại loại bảng và cạnh ô, nhất là sau khi nạp K, D. Bấm **Tìm 70 góc, tính H và lưu** với bảng 11 × 8 ô hoặc **Tìm 54 góc, tính H và lưu** với bảng 10 × 7 ô. Nếu vùng vượt khung, giảm vùng đo hoặc đặt lại bảng ở giữa. Khi chân máy thay đổi, tính H lại. Nếu bảng quá nhỏ so với vùng cần đo, kiểm tra kỹ các góc vì H phải ngoại suy.
4. Hồ sơ nằm trong calibration/plane_…/profile.json. Ảnh reference.png ghi lại gốc và các trục. Lưu dấu trên đế để lần sau tái lập vị trí bàn cờ. Nhấc bảng và đế kê ra, giữ điện thoại đứng yên.

**Phương án thủ công** — Nếu không nhận được đủ góc, nhập đúng kích thước một vùng chữ nhật đã đo, rồi chọn bốn góc theo thứ tự trên trái → trên phải → dưới phải → dưới trái. Các mốc phải đồng phẳng với mặt trên khối. Phím Esc hủy chọn. Có thể chạy thử chỉ với H, nhưng khi đó méo ống kính vẫn còn.

### C. Kiểm tra độc lập

Chọn **3 Đo**. Đặt đoạn chuẩn 100 mm riêng ngang cao độ vừa hiệu chuẩn. Bấm **Đóng băng ảnh và chọn 2 điểm** rồi bấm đúng hai vạch cách nhau 100 mm. Đặt trung điểm đoạn thước lần lượt theo sơ đồ. Đảm bảo cả hai đầu nằm trong vùng. Có thể xoay thước để tránh chạm biên.

```text
      Y ↑
        ┌───────────────────────────────┐
        │    P2                   P3    │
        │                               │
        │              P1               │
        │                               │
        │    P4                   P5    │
        O───────────────────────────────┘ → X
```

Khoảng kiểm tra đề xuất cho đoạn chuẩn là 99–101 mm. Nếu đo lại, giữ kết quả lần đầu và ghi rõ điều chỉnh đã thực hiện. Khi số đo nằm ngoài khoảng này, kiểm tra lại hai điểm bấm, chiều cao, tỷ lệ in, lấy nét và H. Ảnh chụp và giá trị kiểm tra được lưu trong results/checks_…/. Kiểm tra thêm một tâm và hướng đã biết vì khoảng cách đúng chưa bảo đảm đúng gốc.

## 4 · Mở lại hồ sơ theo tình trạng chân máy

| Trường hợp | Thao tác |
|---|---|
| Mọi thứ còn nguyên | Mở đúng nguồn rồi **2 Calib → Nạp hồ sơ đã lưu**. Chọn profile.json, kiểm tra năm vị trí. |
| Chỉ dịch, xoay hoặc nâng hạ chân máy, không đổi thông số quang học | **Nạp K, D từ tệp** rồi làm lại B và C. Có thể lấy K, D từ intrinsics.json hoặc hồ sơ cũ có nội tại. |
| Đổi điện thoại, ống kính, nét, zoom, độ phân giải, lật hoặc cắt khung | Làm lại A, B và C. |
| Mất kết nối hoặc mở lại iVCam | Chọn đúng nguồn và kiểm tra khung thực. Nạp lại hồ sơ phù hợp. ID bắt đầu lại. |

Phần mềm kiểm tra độ phân giải, chỉ số và chế độ mở đã lưu cho iVCam. Không thể tự phát hiện mọi dịch chuyển của chân máy nếu ảnh vẫn cùng kích thước.

## 5 · Đo, tracking và lưu kết quả

- Đặt mỗi vật cách vật khác, không chạm biên. Ở **3 Đo**, tracking có sẵn. Mặc định ghép theo lớp hình, tâm và tỷ lệ kích thước với bộ lọc Kalman. ID được xác nhận sau 3 lần phát hiện liên tiếp. Khi mất dấu, chương trình dự đoán tâm tối đa 0,65 giây và để trống kích thước, góc. Nếu mất lâu hoặc đi quá xa, vật có thể nhận ID mới.
- **Ghép ID tối đa** mặc định 75 mm. Khi chưa có H dùng 160 px. **Áp dụng** bắt đầu lại ID và kết thúc tệp đang ghi.
- **Khử bóng trên giấy sáng** bật mặc định cho khối đen trên nền giấy sáng. Trong **3 Đo**, chọn **dark** và ngưỡng **−1**, sau đó bấm **Áp dụng và khởi tạo lại ID** nếu vừa đổi cài đặt. Mở **Nhị phân** để kiểm tra. Mỗi khối phải là một vùng trắng riêng, phần bóng trên giấy phải đen. Giữ mọi đỉnh cách đường xanh ít nhất 1 cm.
- Bộ lọc giới hạn ngưỡng Otsu theo mức tối của khối và độ sáng của giấy, sau đó tìm mép theo độ sáng cục bộ. Nếu bóng tối gần bằng vật, dùng ánh sáng tản đều từ hai bên. Với khối xám nhạt, bỏ chọn khử bóng để dùng Otsu thông thường. Chọn **light** cho vật sáng hoặc nhập ngưỡng thủ công 0–255 sẽ bỏ qua bộ lọc. Khử bóng không bù chiều cao hay thành bên của khối.
- Khi cần số đo ổn định, rút tay, chờ vật đứng yên, kiểm tra đường bao theo mặt trên rồi chụp. Nếu đường xanh lá không trùng mép mặt trên hoặc bóng dính biên, kiểm tra chiều dày, K, D, H và ánh sáng.
- **Chiều dày khối (mm)** mặc định 15. Khi hồ sơ có K, D, phần mềm tính vị trí camera và loại thành bên cùng màu khỏi mặt trên. Đường xám là biên nhìn thấy, đường xanh lá là mặt trên đã tính. Thanh trạng thái ghi **Bù thành bên** hoặc **Không bù thành bên**. Nhập chiều dày đo bằng thước cặp rồi bấm **Áp dụng**. Nếu dán trắng thành bên thì **phải nhập 0**, vì khi đó ảnh nhị phân chỉ còn mặt trên. Chỉ áp dụng một trong hai cách bù thành bên.
- Nếu chỉ có H mà không có K, D thì không bù được. Vật ở P2–P5 có thể sai vài mm. Đoạn thước 100 mm không phát hiện lỗi này vì thước không có thành bên.
- **Lưu bộ ảnh** lưu ảnh gốc, ảnh đã khử méo, nhị phân, ảnh chú thích, objects.csv và hồ sơ nếu có. **Bắt đầu ghi CSV** ghi theo khung hình. Có thể chọn video trước khi ghi. Dừng ghi trước khi thoát. Video AVI dùng tốc độ phát cố định. Dùng time_s trong CSV khi phân tích thời gian.
- S là diện tích theo mm² hoặc px². P là chu vi theo mm hoặc px. CN có dài × rộng. TG có a/b/c và h. TR có D và R. Góc của TR để trống. CN, TG có chu kỳ lần lượt 180°, 120°. Vật hình vuông, nếu có, được xem là chữ nhật.

## 6 · Đo đối chứng theo vị trí

Mẫu thử trong chương trình chia mỗi loại hình thành 5 vị trí, mỗi vị trí 2 lượt. Bạn có thể lưu đợt đo đang làm và phân tích các lượt đã có. Khi trình bày kết quả, ghi rõ số lượt đã thực hiện và số mẫu có chuẩn đối chiếu.

1. Chỉnh xong thông số trên ảnh thử rồi giữ cố định. Mở **4 Thử → Tạo đợt đo mới**. Đặt đúng một khối theo mã và góc trên giao diện. Góc 0° của tam giác nghĩa là một đỉnh hướng sang phải từ G.
2. Bấm **Chốt lượt và nhập chuẩn**. Phần mềm dùng ảnh tại lúc nhấn. Nhập lần lượt kích thước đại diện, X, Y, góc thực cách nhau bằng khoảng trắng. Với hình tròn chỉ nhập R, X, Y. Ví dụ định dạng cho chữ nhật là `49.92 150 100 30`. Dùng số từ thước cặp và dưỡng độc lập của chính bạn.
3. Để trống để bổ sung sau. Nếu bổ sung qua CSV, giữ UTF-8, dấu phẩy phân cột, tiêu đề gốc và đóng tệp trước khi ghi lượt tiếp. Giữ lại cả lượt sai và lượt bỏ sót. Cảnh cả ba khối lưu riêng.
4. Chọn **Tính sai số và lưu báo cáo** để tạo summary.json. Chương trình tổng hợp sai số theo vị trí và loại hình. Mỗi chỉ tiêu chỉ dùng các lượt nhận dạng đúng có đủ dữ liệu đối chiếu cho chỉ tiêu đó.

## 7 · Tính lại sai số từ một đợt đã ghi

Trong PowerShell, mở thư mục chứa `me4509.py` và thay đường dẫn mẫu bằng tệp của đợt cần phân tích.

```powershell
.\.venv\Scripts\python.exe -B me4509.py --report ".\results\trials_...\trials.csv"
```

Tệp `summary.json` được ghi vào cùng thư mục với `trials.csv`. Trường `completed` cho biết số lượt đã thực hiện. Trường `accuracy` chỉ có giá trị khi hoàn thành cả 30 lượt. Mỗi nhóm sai số có số mẫu hợp lệ `n` riêng.

Xem [Bảng 9 trong báo cáo, trang 28](Bao-cao-ME4509.pdf) và [mẫu CSV chưa điền](docs/trials.csv).
