# Nhật ký thay đổi

## 0.9.0 (chưa phát hành)

Bản đầu tiên hướng tới cho tổ chức dùng thử.

### Thêm

- Màn hình đồng ý trước khi mở camera lần đầu.
- Phím **T**, "Dữ liệu của tôi": xem, xuất, xóa từng phiên, xóa tất cả.
- Dữ liệu cũ hơn 30 ngày tự xóa khi mở ứng dụng, **gồm cả bản ghi số đo (phím R)**.
- Quá tối: hiện "Không đủ ánh sáng", ngừng trừ điểm và cảnh báo.
- Đeo khẩu trang: tắt nhận nói, ăn, ngáp. Phím **K** để sửa khi nhận sai.
- Kiểm tra ánh sáng và góc camera trước khi hiệu chuẩn.
- Mã lỗi kèm cách sửa, và gói chẩn đoán xem trước được.
- Bộ cài macOS và Windows, cập nhật có chữ ký, cấu hình đặt sẵn cho tổ chức.
- Chấm độ chính xác theo từng người và từng điều kiện.

### Thay đổi

- AI quan sát và phụ đề Whisper thành phần tùy chọn, **mặc định tắt**.
- Một model phụ hỏng thì chỉ phần đó tắt, ứng dụng vẫn chạy.
- Phiên chỉ tự tạm dừng khi vắng mặt thật, không còn tạm dừng khi chưa xác định được hành động.
- MediaPipe lùi về 0.10.33: từ bản 0.10.35 thư viện này tự gửi số liệu sử dụng về Google.

### Bỏ

- Đọc môi, AI trên đám mây, và các giọng VieNeu, Korva, Edge TTS.
