# Phần 1: mic nghe theo giọng nói

**Duyệt:** 2026-12-22. Phần 2 (AI quan sát) có thiết kế riêng, làm sau khi Phần 1 được kiểm tra.

## Mục đích
Bấm M rồi nói là có phụ đề, dù camera không nhận ra "Nói chuyện". Khi mic hỏng, lý do và cách sửa hiện ngay trên màn hình.

## Yêu cầu
1. `speech.trigger`: `vad` (mặc định, có giọng là ghi), `talking` (như cũ), `both` (cần cả hai). Hysteresis dùng `hold_s`, đầu câu dùng `pre_roll_s`.
2. Nhãn TALKING cộng `speech.talking_bonus: 0.15` khi so với `min_confidence`. Độ tin cậy hiển thị và lưu lại vẫn là số gốc của Whisper.
3. Tiếng nền chỉ đo khi không có giọng và không có nhãn TALKING; nếu không, giọng to tự bị coi là phòng ồn.
4. Không ghi trong lúc app đọc câu nhắc.
5. Thiếu model VAD: lùi về `talking` và báo trên màn hình.
6. Ô mic có 6 vạch âm lượng (từ `quiet_dbfs` đến 0 dBFS) và chấm "có giọng".
7. Lỗi mic hiện bằng tiếng Việt kèm cách sửa, giữ đến khi bấm M lại: chưa cấp quyền, hết giờ chờ, máy khóa quyền, không thấy thiết bị, thiếu thư viện, lỗi mở khác.
8. macOS: phân biệt NotDetermined, Restricted, Denied, Authorized; ghi log app được gán quyền và nêu tên app đó trong hướng dẫn.
9. `python3 tasks.py mic-check`: danh sách micro, micro mặc định, quyền, thu 3 giây trong RAM, in dBFS và xác suất VAD, gợi ý `speech.device` khi không có tín hiệu.
10. Bấm M lúc tạm dừng chỉ đổi ý định; mic vẫn tắt đến khi chạy lại.

## Không làm
Nhận dạng người nói, luồng VAD riêng, tự đổi micro, lưu âm thanh.

## Các cách đã cân nhắc
- **Đổi điều kiện trong `_listen()` (đã chọn):** ít thay đổi nhất, giữ bộ cắt câu và Whisper.
- Luồng VAD riêng: phản ứng nhanh hơn chưa đến một khung hình, đổi lại phải thêm khóa.
- Nới luật TALKING: vẫn phụ thuộc camera nên không sửa được gốc lỗi.

## Giới hạn
- Tên app được dò qua tiến trình cha. macOS không có API công khai cho việc này nên có thể sai, ví dụ trong tmux; khi đó dùng câu chung.
- Chế độ `vad` ghi cả TV và người bên cạnh. Muốn lọc thì dùng `both`.
- Cần người dùng nói thử thật; test chỉ dùng dữ liệu giả.
