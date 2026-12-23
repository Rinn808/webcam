# Phần 2: AI quan sát làm ý kiến thứ hai

**Duyệt:** người dùng ủy quyền tự quyết ngày 2026-12-22. Các quyết định tự đưa ra nằm ở mục cuối.

## Mục đích
Khi luật thời gian thực không chắc, một mô hình thị giác nhìn một ảnh và góp ý. Luật vẫn là chính.

## Vì sao AI chỉ là ý kiến thứ hai
- **Một ảnh không có thời gian.** Mắt nhắm trong ảnh có thể là chớp mắt hoặc đang ngủ; luật đếm được 10 giây nên phân biệt được.
- **AI chậm.** Mỗi lượt vài giây, còn luật chạy 30 lần mỗi giây.
- **AI có thể bịa** một cách tự tin. Luật sai thì lần ra được ngưỡng nào sai.
- **AI giỏi thứ luật yếu:** nhìn cả bối cảnh. Ví dụ luật thấy hàm cử động đều nên phân vân Nói với Ăn; AI thấy bát cơm và đôi đũa.

## Cách làm
```
luồng camera ─ luật ─ biểu quyết ─ Arbiter ─ nhãn, điểm, nhật ký
      │                               ▲
      └ ảnh nhỏ (thưa) → tiến trình AI (.venv-ai) → Observation
```
- `vision/observer.py`: `Observation`, schema, câu lệnh, `BaseVisionObserver.describe()` thử lại một lần.
- `vision/local.py` (mlx-vlm), `vision/gemini.py`: hai bản cài đặt.
- `vision/child.py` và `vision/client.py`: tiến trình riêng, JSON từng dòng, ảnh JPEG chỉ đi qua đường ống, không chạm đĩa.
- `vision/schedule.py`: khi nào gọi. `activity/arbiter.py`: khi nào tin.
- `vision/companion.py`: nối các phần trên với app.

## Quy tắc
1. Gọi mỗi `interval_s` (15), giãn ra nếu `max_per_hour` (300) không đủ; gọi ngay một lần cho mỗi lần luật không chắc; phím `a` gọi ngay. Mọi lượt đều tính vào giới hạn giờ, app tự hỏi chỉ dùng khoảng 80% để `a` luôn còn lượt. Không tự gọi khi vắng mặt hoặc chưa hiệu chuẩn.
2. Không chắc: Nói và Ăn cùng xuất hiện trong `conflict_s`; UNKNOWN từ `unknown_s`; độ tin dưới `low_confidence`.
3. Dùng nhãn AI khi: luật không chắc, AI đạt `trust`, ảnh chụp **sau** lúc luật bắt đầu không chắc về chính nhãn này (Nói và Ăn tính là một), và chưa quá `ttl_s`.
4. AI không được kết luận hay thay các nhãn cần thời gian: Vắng mặt, Đang ngủ, Buồn ngủ, Ngáp.
5. Cloud: đồng ý trước lần đầu; không gửi khi có người khác trong `clear_s` (5) giây trước hoặc sau lúc chụp, hoặc không thấy mặt người dùng; biểu tượng luôn hiện; không kèm lời nói trừ khi bật `share_transcript`.
6. Nhật ký có bảng `ai_suggestions`. Bản ghi phím R chỉ thêm nhãn và độ tin của AI, không có câu mô tả.
7. Hỏng `max_failures` lần liên tiếp, thiếu key hoặc thiếu model: tắt AI, báo trên màn hình, app chạy tiếp bằng luật.

## Quyết định tự đưa ra
- **Môi trường `.venv-ai` riêng:** mlx-vlm cần opencv-python ≥ 4.12 và numpy 2; app khóa opencv 4.11 và numpy 1.26. Cài chung sẽ hỏng app.
- **Lệnh `python3 tasks.py install-ai`** cài môi trường và model. Chưa cài thì app chạy như cũ.
- Bắt đầu không chắc chỉ gọi ngay **một lần**, sau đó theo nhịp, để UNKNOWN kéo dài không đốt hết lượt.
- Độ chính xác của AI được đo theo giây của tấm ảnh, không theo lúc có câu trả lời.
