# AI ý kiến thứ hai: kế hoạch thực hiện

**Spec:** `docs/superpowers/specs/2026-12-22-ai-second-opinion-design.md`
**Ràng buộc:** không commit; không gọi API thật hay mở camera trong test; mọi ngưỡng trong mục `ai` của `config/default.yaml`; FPS không giảm; viết test trước.

- [ ] **Task 1: Hợp đồng.** `vision/observer.py`: `Observation(activity, description, confidence, evidence)`, `Context(voice, transcript)`, `SCHEMA`, `parse(text) -> Observation` (ném `ValueError`), `BaseVisionObserver.describe(image: bytes, context) -> Observation` (thử lại một lần rồi ném `VisionError`). Test: đúng schema; nhãn lạ, thiếu khóa, thừa khóa, `true` thay cho số, NaN, chữ quanh JSON đều bị từ chối; sai rồi đúng thì gọi hai lần; sai hai lần thì `VisionError`.
- [ ] **Task 2: Lịch gọi và trọng tài.** `vision/schedule.py`, `activity/arbiter.py`, gắn vào `ActivityMonitor`. Test từng quy tắc 1–4, điểm số tính theo nhãn cuối cùng, `interrupt()` xóa ý kiến cũ.
- [ ] **Task 3: Tiến trình.** `vision/child.py`, `vision/client.py`, `vision/local.py`, `vision/gemini.py`, `credentials.py`. Test bằng tiến trình con thật với model giả: thư viện in ra stdout không làm hỏng giao thức; treo quá `timeout_s` bị dừng; chết giữa chừng thì lượt sau mở lại; key không lọt vào lỗi.
- [ ] **Task 4: App.** `vision/companion.py`, `ui/consent.py`, overlay, phím `a`, `main.py`. Test: chặn gửi khi có người khác, từ chối đồng ý thì không gửi, biểu tượng cloud luôn hiện, thiếu model/key/mạng thì luật chạy tiếp, transcript chỉ gửi khi bật.
- [ ] **Task 5: Nhật ký, đánh giá, cài đặt, tài liệu.** Bảng `ai_suggestions`, `Entry.ai`, so luật với AI trên cùng các giây, `install-ai`, README.
- [ ] **Task 6: Kiểm chứng.** Chạy model thật trên máy, đo FPS khi AI đang chạy, reviewer độc lập, toàn bộ test.

**Review Focus:** ảnh cũ đánh giá tình huống mới; người lạ vừa vào khung khi đang ở chế độ cloud; tiến trình AI còn sống sau khi app thoát; AI làm chuông báo ngủ kêu nhầm; bản ghi cũ vẫn đọc được.
