# FocusCam · Hướng dẫn chi tiết

FocusCam ước lượng **15 hành động** từ webcam của một người trên macOS Apple Silicon. Bên dưới video có tên hành động, độ tin cậy, lý do, điểm, chớp mắt, PERCLOS và lịch sử màu 60 giây. Mỗi phiên lấy mốc cá nhân mới và bắt đầu ở 70/100 điểm. Từ bước 4.2 có khung màu quanh mặt, nhật ký SQLite, 5 hoạt động gần nhất ở bảng bên phải và báo cáo cuối phiên. Phase 5 thêm banner, thông báo macOS, âm thanh và giọng đọc tiếng Việt theo luật trong `config/alerts.yaml`. Bước 4.3 thêm phụ đề từ micro hoặc khẩu hình, cách dùng ở [README](../README.md#phụ-đề-lời-nói).

## Chạy ngay trên máy đã cài

Nhấp đúp **FocusCam.command** trong Finder. Hoặc mở Terminal tại thư mục có tệp `main.py` và chạy một trong hai lệnh sau.

```bash
.venv/bin/python main.py          # Chạy và lưu mốc cá nhân sau khi hiệu chuẩn
.venv/bin/python main.py --check  # Thử camera và model trong 5 giây, không ghi mốc
```

Muốn mở đúng thư mục từ Terminal, gõ `cd ` rồi kéo thư mục `focuscam` từ Finder vào Terminal và nhấn Return. Cách này giữ nguyên cả dấu tiếng Việt và khoảng trắng ở cuối tên thư mục cha.

### Chỉnh góc camera trên MacBook

1. Đặt máy trên mặt bàn ổn định, tránh cửa sổ sáng sau lưng. Để nguồn sáng chiếu từ phía trước.
2. Ngồi lùi dần và nghiêng màn hình từng chút đến khi thấy **trọn đầu, hai vai và phần ngực**. Chừa khoảng trống trên đầu để vươn vai. Nếu chỉ thấy mặt, đưa máy ra xa hơn.
3. Để thử viết, cho phần mép bàn, cổ tay và bàn tay cầm bút lọt vào cạnh dưới ảnh. Đưa sách hoặc cốc vào vùng sáng. Nếu góc đã thay đổi, bấm `c` rồi nhìn thẳng trong 5 giây để lấy lại mốc.

### Checklist khi có người khác

Cần một người nữa. **Xin phép họ trước.** Cách app phân biệt hai người nằm ở [phần giải thích](#bám-đúng-bạn-khi-có-người-khác).

- [ ] Ngồi một mình đến khi hiện **Đã hiệu chuẩn**: không có dòng số người.
- [ ] Nhờ người kia đi ngang qua khung hình, có lúc gần camera hơn bạn: khung màu vẫn ở mặt bạn, nhãn không đổi.
- [ ] Người kia ngồi cạnh: có dòng **2 người trong khung · đang theo dõi bạn**, quanh mặt họ là viền xám mảnh, không có nhãn.
- [ ] Người kia cầm điện thoại, ăn, uống: nhãn của bạn không đổi. Đến lượt bạn cầm điện thoại: vẫn hiện **Dùng điện thoại**.
- [ ] Nói chuyện với họ: nhãn **Nói chuyện**, lý do **Đang nói chuyện với người bên cạnh**. Đây là suy đoán, app không biết bạn đang nói với ai.
- [ ] Bạn rời ghế, người kia ở lại: sau khoảng 3–5 giây hiện **Vắng mặt** và dòng **Chưa thấy bạn · ngồi lại chỗ cũ hoặc bấm C**. Ngồi lại chỗ cũ: nhãn trở lại ngay, hoặc sau khoảng 3 giây nếu lúc đi ra app vẫn thấy mặt bạn; không phải lấy mốc mới.
- [ ] Bấm `f`, ghi FPS và hai dòng `pose`, `hands` lúc một mình rồi lúc có hai người. [README](../README.md#số-đo) chưa có số này với người thật.
- [ ] Bấm `q`: báo cáo có dòng **Có người khác bên cạnh** kèm hai điểm trung bình.

### Checklist bước 7.1: tầng nền tảng

- [ ] Chạy `.venv/bin/python main.py`. Terminal báo đã chép lịch sử cũ. `open ~/Library/Application\ Support/FocusCam` có `focuscam.sqlite`, `calibration.json` và `reports`; thư mục `data/` cũ trong dự án vẫn còn.
- [ ] Giao diện dùng phông mới, đủ dấu, không chữ nào bị cắt.
- [ ] Bấm `f`: FPS không thấp hơn trước bước này.
- [ ] Nhìn đi chỗ khác khoảng 60 giây: banner và thông báo hiện. Tiếp tục khoảng 2 phút: có tiếng chuông mới, video không khựng. Thêm 2 phút: giọng Linh đọc.
- [ ] Bấm `m` và nói một câu: phụ đề vẫn hiện.
- [ ] Bấm `q`: báo cáo in ra, CSV nằm trong thư mục dữ liệu mới.
- [ ] Đặt `platform.notifier: toast` trong `config/default.yaml` rồi chạy: Terminal báo không chạy được `powershell.exe` nhưng ứng dụng không dừng. Đổi lại `auto`.

### Checklist phụ đề lời nói

Làm trước: `python3 tasks.py install-captions`, rồi đặt `speech.captions: true`.

- [ ] Mở ứng dụng: cạnh tên FocusCam có **Mic tắt**. macOS chưa hỏi quyền micro.
- [ ] Bấm `m`, chọn **Cho phép**. Video không đứng hình trong lúc chờ. Biểu tượng chuyển sang **Mic đang bật**.
- [ ] Nói một câu 3–4 giây rồi dừng. Phụ đề `[mic]` hiện sau khoảng 1 giây, có đủ chữ đầu câu, rồi tự ẩn sau 6 giây.
- [ ] Quay mặt đi hoặc che miệng rồi nói: vẫn có phụ đề `[mic]`. Vạch âm lượng và chấm cạnh **Mic đang bật** sáng theo giọng.
- [ ] Mấp máy môi không thành tiếng: không có phụ đề `[mic]`.
- [ ] Tắt quyền Microphone của ứng dụng đang chạy rồi mở lại FocusCam, bấm `m`: lý do và cách sửa hiện ở cạnh dưới video.
- [ ] Bấm `p`: mic tắt theo camera. Bấm `p` lần nữa: mic bật lại. Bấm `m` lúc đang tạm dừng: hiện **Mic sẽ bật khi chạy lại**, bấm lần nữa để hủy.
- [ ] Bấm `f` khi đang nói: FPS không giảm rõ so với lúc im lặng.
- [ ] Không có bảng dữ liệu nào chứa lời nói: `sqlite3 ~/Library/Application\ Support/FocusCam/focuscam.sqlite "SELECT count(*) FROM transcripts"` trả về 0.

Nếu phụ đề mic không hiện dù bạn nói rõ, chạy `python3 tasks.py mic-check`. Nếu lệnh báo độ lớn chỉ hơi thấp, hạ `speech.quiet_dbfs` (ví dụ −55).

### Checklist AI quan sát

- [ ] Mặc định (`ai.provider: off`): app chạy như cũ, bấm `a` không có gì xảy ra. Đặt `local` mà chưa cài: bấm `a` thì hiện cách cài.
- [ ] Chạy `python3 tasks.py install-ai`, mở app, bấm `a`: dòng "AI · … giây trước" hiện dưới khung mặt. Lần đầu lâu hơn vì phải nạp model.
- [ ] Bấm `f` và so FPS lúc AI đang trả lời với lúc bình thường.

### Checklist thẻ "Đang làm dở"

1. Mở app, nhìn thẳng đến khi lấy xong mốc: hộp thoại "Bạn định làm gì?" hiện ra, video vẫn chạy. Gõ `Bài SQL câu 3` rồi bấm **Bắt đầu**.
2. Mở VS Code, làm việc hai phút, rồi rời khỏi ghế hơn 60 giây.
3. Ngồi lại, nhìn vào cửa sổ FocusCam: thẻ hiện 8 giây, đúng số phút, đúng ứng dụng và mục tiêu.
4. Cầm điện thoại khoảng 30 giây rồi làm tiếp: không có thẻ.
5. Chạy `python3 tasks.py forget-apps`: báo số lần đã xóa.

### Checklist bước 4.1

Dùng chế độ chạy bình thường. Khi thử từng động tác, giữ vài giây rồi trở về tư thế ban đầu. Nhãn đã qua làm mượt có thể đổi chậm hơn hình ảnh một chút.

- [ ] Nhìn thẳng, mắt mở tự nhiên, miệng thả lỏng trong 5 giây. Sau hiệu chuẩn, kiểm tra **Làm việc với màn hình** màu xanh và điểm tăng.
- [ ] Cúi đầu vừa phải, giữ cuốn sách mở trong khung hình để thử **Đọc sách**. Đặt sách xuống và viết vài dòng, tay ở thấp và di chuyển đều để thử **Viết**. Cả hai đều xanh.
- [ ] Đặt điện thoại xa tay và mặt, rồi cầm lên gần má. Chỉ lần cầm lên mới nên hiện **Dùng điện thoại** màu vàng.
- [ ] Cầm cốc hoặc chai đưa tới môi để thử **Uống nước**. Thử **Ăn** với một miếng trái cây nhìn rõ và vài nhịp nhai. Cốc trên bàn không đủ để kích hoạt luật uống. Khi tay che mất cốc, ứng dụng nhớ cốc vừa cầm trong `drink_memory_s` (5 giây); vì vậy đặt cốc xuống rồi chống cằm ngay sẽ vẫn hiện **Uống nước** đến hết khoảng đó.
- [ ] Chống cằm, sau đó bỏ tay ra và nâng cổ tay cao hơn vai, cách xa mặt. Kiểm tra hai nhãn vàng **Chạm tay lên mặt** và **Vươn vai**.
- [ ] Nói vài giây, quay mặt đi trên 3 giây, rồi giả ngáp. Kiểm tra hai nhãn vàng **Nói chuyện**, **Nhìn đi chỗ khác** và nhãn đỏ **Ngáp**. Trong 4.1 ứng dụng chỉ dùng hình ảnh.
- [ ] Ngồi yên, nhắm mắt trên 10 giây rồi mở lại. Quan sát thanh lịch sử chuyển đỏ. Nếu muốn đọc nhãn khi mắt nhắm, nhờ người bên cạnh nhìn màn hình từ ngoài khung hình. **Buồn ngủ** xuất hiện trước **Có thể đang ngủ**.
- [ ] Lấy bàn tay che miệng: phải báo **Chạm tay lên mặt**. Giơ bàn tay xòe giữa mặt và camera: không được báo **Chạm tay lên mặt**. Quay camera xuống đến khi mất đầu: không được báo **Có thể đang ngủ**.
- [ ] Hạ đầu thấp hơn vai để thử gục bàn. Khi mất dấu mặt nhưng còn nhận ra mũi ở dưới đường vai, nhãn là **Có thể đang ngủ**. Nếu chỉ thấy thân người, nhãn có thể là **Chưa xác định**. Rời hẳn khung hơn 3 giây để thử **Vắng mặt**.
- [ ] Quan sát FPS khi có mặt và hai bàn tay trong khung. Thử `p` tạm dừng và tiếp tục, `l` bật/tắt trục, `c` hiệu chuẩn lại, `q` thoát.

### Checklist Phase 5: nhắc nhở và cảnh báo

Để thử nhanh, tạm hạ `after_s` trong [config/alerts.yaml](../config/alerts.yaml): `absent_pause` 20, `focus_streak` 30, `eye_break_20_20_20` 30, `hydration` 60. Sau khi thử xong, đặt lại giá trị cũ.

- [ ] `say -v Linh "Xin chào"` đọc được tiếng Việt. Một thông báo thử hiện ở góc màn hình: `osascript -e 'display notification "Thử" with title "FocusCam"'`.
- [ ] Nhìn đi chỗ khác hơn 60 giây: banner vàng hiện trên video và có thông báo macOS. Tiếp tục nhìn đi: khoảng 2 phút sau có thêm âm thanh (mức 2), thêm 2 phút nữa có giọng đọc (mức 3), sau đó không báo nữa.
- [ ] Đang có banner mà quay lại màn hình: banner tắt ngay, tiếng đang phát dừng.
- [ ] Cầm điện thoại 30 giây: thông báo kèm âm thanh. Nhắm mắt khoảng 8 giây (1,5 giây để nhận Buồn ngủ, thêm 5 giây theo luật): âm thanh và giọng nói nhắc buồn ngủ.
- [ ] Nhấn `s`: banner **Tạm hoãn cảnh báo 10 phút**, trong 10 phút không có cảnh báo nào. Nhấn `d` hai lần: bật rồi tắt **Không làm phiền**.
- [ ] Rời ghế lâu hơn `absent_pause.after_s`: banner báo phiên tạm dừng. Quay lại: phiên chạy tiếp, mục **HOẠT ĐỘNG GẦN ĐÂY** không có dòng nào cho lúc vắng sau mốc tạm dừng.
- [ ] Đặt `quiet_hours: ["00:00-23:59"]`, chạy lại: không có cảnh báo nào, nhưng tạm dừng khi vắng vẫn hoạt động.
- [ ] Nhấn `q`: Terminal in **Cảnh báo theo loại**, thời gian phản hồi trung bình và luật kích hoạt nhiều nhất. Kiểm tra bảng: `sqlite3 ~/Library/Application\ Support/FocusCam/focuscam.sqlite "SELECT * FROM alerts"`.
- [ ] FPS không giảm khi đang phát âm thanh hoặc giọng đọc, vì mọi lệnh chạy nền.

### Nhắc nhở và cảnh báo

**Bật thông báo macOS.** Lệnh `osascript` gửi thông báo dưới tên **Script Editor** (Trình soạn thảo tập lệnh). Mở **System Settings → Notifications → Script Editor**, bật **Allow Notifications** và chọn kiểu **Banners** hoặc **Alerts**. Nếu không thấy Script Editor trong danh sách, chạy lệnh thử ở checklist một lần để macOS thêm vào. Khi bật Focus hoặc Do Not Disturb của macOS, thông báo bị ẩn nhưng banner, âm thanh và giọng đọc vẫn hoạt động.

**Cài giọng Linh.** Kiểm tra bằng `say -v '?' | grep Linh`. Nếu chưa có: **System Settings → Accessibility → Spoken Content → System Voice → Manage Voices…**, tìm **Vietnamese**, tải **Linh**. Đổi giọng khác bằng khóa `voices.say` trong `alerts.yaml`.

**Observer.** Pipeline không cần biết ai dùng kết quả của nó. Mỗi khung hình, `FocusCamApp` gọi `update(result, now)` cho từng observer đã đăng ký. `AlertEngine` là một observer như vậy. Ví dụ, khi muốn thêm bộ đếm Pomodoro, chỉ cần viết một lớp có `update` và thêm vào `app.observers`; camera, nhận dạng và nhật ký không phải sửa. Khi mất mặt, đang hiệu chuẩn hoặc nhấn `p`, observer nhận `None` để cắt các đợt liên tục.

**Leo thang.** Mỗi luật có danh sách `levels`, mỗi phần tử là các kênh của lần báo tương ứng. Ví dụ `distracted_long`: giây 60 báo bằng banner và thông báo. Nếu vẫn mất tập trung, sau `cooldown_s` 120 giây (giây 180) báo thêm âm thanh. Đến giây 300 báo âm thanh kèm giọng đọc, rồi dừng vì `max_repeats: 3`. Quay lại màu xanh thì đợt kết thúc: banner tắt, tiếng dừng, lần sau bắt đầu lại từ mức 1.

**Chống làm phiền.** Theo thứ tự kiểm tra: cooldown riêng từng luật, số lần tối đa trong đợt, Không làm phiền (`d`), tạm hoãn (`s`), tối đa `max_per_hour` cảnh báo trong 60 phút gần nhất và `quiet_hours` theo giờ máy. Tạm dừng phiên khi vắng không bị chặn và không tính vào giới hạn mỗi giờ. Khi bị chặn, cảnh báo không được ghi; nếu tình trạng còn kéo dài sau khi hết chặn thì báo ngay.

**Ba kiểu đếm.** `continuous` đếm thời gian giữ liên tục, `total` cộng dồn rồi đếm lại sau mỗi lần báo, `missing` đếm thời gian chưa thấy hành động. Nghỉ mắt 20-20-20 cộng dồn thời gian **Làm việc với màn hình**; đọc sách hoặc vắng mặt không cộng nhưng cũng không xóa số đã đếm.

**Thời gian phản hồi.** Là số giây từ lúc báo đến khi mức tập trung về **xanh**, ghi vào `alerts.response_time_s` và `acknowledged = 1`. Nhắc nhở phát ra lúc bạn đang xanh (nghỉ mắt, khen chuỗi tập trung, thường cả uống nước) không có thời gian phản hồi.

**An toàn lệnh hệ thống.** `osascript` và `say` nhận danh sách tham số qua `subprocess.Popen`, không dùng `shell=True`. Câu nhắc đi vào `argv` của AppleScript, nên dấu nháy, `$(...)` hay tiếng Việt không thể biến thành lệnh. Lệnh chạy nền nên video không đứng hình. Câu mới thì dừng tiếng cũ. Nếu thiếu lệnh, Terminal báo một dòng cảnh báo và app vẫn chạy.

**Giới hạn.** Cảnh báo chỉ tốt bằng nhãn hành động đã làm mượt; nhận sai điện thoại hay buồn ngủ sẽ báo sai. Khi điện thoại làm mức tập trung vàng, `phone_usage` (30 giây) và `distracted_long` (60 giây) có thể cùng báo. Thông báo macOS không thu hồi được sau khi đã hiện. FocusCam không ghi âm, chỉ phát âm thanh và giọng đọc.

### Checklist bước 4.2

- [ ] Sau hiệu chuẩn, khung **xanh** bao quanh mặt có nhãn dạng `Làm việc với màn hình · 82% · Focus 71`. Quay đầu nhanh: khung bám ngay như trục 3D. Ngồi yên: khung không rung.
- [ ] Cầm điện thoại lên: khung và nhãn chuyển **vàng**. Giả ngáp vài giây: khung chuyển **đỏ** và nhấp nháy nhẹ, không tắt hẳn.
- [ ] Gục đầu xuống thấp hơn vai đến khi mất dấu mặt: nhãn **Có thể đang ngủ**, khung đỏ chuyển sang bao quanh vai và đầu. Rời khung: khung biến mất.
- [ ] Bảng bên phải, mục **HOẠT ĐỘNG GẦN ĐÂY**, hiện tối đa 5 dòng, mới nhất ở trên, dạng `20:31–20:45 · 14 phút`, chấm và chữ cùng màu mức tập trung. Dòng đầu là hoạt động đang diễn ra.
- [ ] Nhấn `p` hai lần: hoạt động trước khi tạm dừng kết thúc tại lúc dừng, sau khi bật lại thì mở một dòng mới.
- [ ] Nhấn `q`. Terminal in **Báo cáo phiên #…** gồm tổng thời gian, phần trăm bốn mức, ba hành động gây mất tập trung nhiều nhất và chuỗi tập trung dài nhất, kèm đường dẫn CSV trong `reports/`. Mở CSV bằng Numbers hoặc Excel: tiếng Việt hiển thị đúng dấu.
- [ ] Chạy `--check`: không tạo phiên mới, không có CSV. Thư mục `snapshots` không xuất hiện trong thư mục dữ liệu khi `save_snapshots: false`.
- [ ] Ghi FPS trước và sau 4.2 trên cùng góc máy. Khung và bảng mới tốn khoảng vài mili giây mỗi khung.

### Khung màu và nhật ký

**Khung.** Hộp bao các mốc khuôn mặt, nới thêm `overlay.box_padding` mỗi cạnh. Khung và trục 3D dùng chung landmark của cùng một frame; panel `f` hiện ID của ảnh và của kết quả, hai số phải luôn bằng nhau. `overlay.box_style` chọn kiểu khung:

| Kiểu | Hình dạng | Lọc |
| --- | --- | --- |
| `rect` | Hình chữ nhật thẳng | One Euro |
| `rotated` | Ôm mặt và nghiêng theo góc roll | One Euro |
| `cube3d` | Hộp 3D, chiếu cùng `rvec`, `tvec` với trục | Không lọc, chuyển động y hệt trục |

`box_corners: true` chỉ nhấn bốn góc bo tròn, `false` vẽ viền liền.

**One Euro Filter.** Bộ lọc tự đổi độ mạnh theo tốc độ: `tần số cắt = min_cutoff + beta × tốc độ`. Ngồi yên, tốc độ gần 0 nên lọc mạnh và khung không rung; quay đầu nhanh, tần số cắt tăng vọt nên khung gần như không bị giữ lại. EMA chỉ có một độ mạnh cố định nên phải chọn một trong hai. Ví dụ: mặt nhảy 40 px, sau một frame khung EMA cũ mới đi được 8 px, khung One Euro đi được hơn 36 px. Tâm khung lọc nhẹ hơn kích thước. Khung rung thì giảm `min_cutoff`, khung chậm thì tăng `beta`.

Khi mất mặt mà hành động là **Có thể đang ngủ**, khung bao mũi, vai, khuỷu và cổ tay của pose. Màu lấy từ `activity.colors` theo mức tập trung. Mức đỏ làm độ sáng viền dao động 55–100% với nhịp `blink_hz`. Ví dụ: đọc sách 12 phút rồi cầm điện thoại, khung đổi từ xanh sang vàng ngay khi nhãn đã làm mượt đổi, không phải ở từng khung lẻ.

**Phông chữ.** Mọi chữ trên giao diện vẽ bằng Pillow vì `cv2.putText` không có dấu tiếng Việt. Phông Be Vietnam Pro đi kèm dự án. Đổi `overlay.font_path` và `overlay.font_bold_path` sang tệp `.ttf` khác nếu cần; thiếu tệp thì ứng dụng báo lỗi cấu hình.

**Nhật ký.** Tệp `focuscam.sqlite` trong [thư mục dữ liệu](../README.md#dữ-liệu-người-dùng) có sáu bảng, thời gian lưu là epoch giây.

| Bảng | Khi nào ghi |
| --- | --- |
| `sessions(id, start, end)` | Một dòng mỗi lần chạy, `end` ghi khi thoát. |
| `activity_events(session_id, activity, attention, start_ts, end_ts, duration_s, avg_confidence)` | Chỉ khi hành động **đã làm mượt** đổi, khi tạm dừng hoặc khi thoát. Ngồi làm việc 30 phút liền chỉ tạo một dòng. |
| `samples(session_id, ts, activity, attention, focus_score)` | Một dòng mỗi `journal.sample_s` giây, không phụ thuộc FPS. |
| `alerts(session_id, ts, rule, level, acknowledged, response_time_s)` | Mỗi lần báo một dòng; cập nhật `acknowledged` và `response_time_s` khi bạn quay về xanh. |
| `transcripts(session_id, ts, mode, text, confidence)` | Mỗi câu phụ đề một dòng, chỉ khi bật `speech.save_transcripts`. |
| `context_events(session_id, context, start_ts, end_ts, others)` | Mỗi đoạn liên tục có cùng số người khác (`others`) là một dòng, `context` là `OTHER_PERSON_PRESENT`. Một mình thì không ghi. |

Chỉ ghi sau khi hiệu chuẩn xong. Lỗi ghi ổ đĩa chỉ dừng nhật ký và báo trong Terminal, camera vẫn chạy. Báo cáo tính trên thời gian đã ghi, không tính lúc tạm dừng. Chuỗi tập trung nối các hành động xanh liền nhau, ví dụ đọc rồi viết, và đứt khi có hành động khác màu hoặc tạm dừng. Tên bốn mức trong báo cáo lấy từ `activity.level_labels`. Xem lại dữ liệu cũ bằng `sqlite3 ~/Library/Application\ Support/FocusCam/focuscam.sqlite "SELECT * FROM sessions"`.

**Lưu ảnh.** `journal.save_snapshots` mặc định `false`. Khi bật, mỗi lần hành động đổi ghi một ảnh JPEG khung hình gốc vào `snapshots/` của thư mục dữ liệu. Ảnh chứa khuôn mặt, chỉ bật khi cần kiểm tra luật và xóa sau khi dùng.

### Bám đúng bạn khi có người khác

App nhớ vị trí và cỡ mặt bạn ở khung trước rồi tìm mặt khớp nhất ở khung sau. Mặt to hơn không được ưu tiên.

**IoU** cho biết hai khung mặt chồng nhau bao nhiêu: diện tích phần chung chia cho diện tích cả hai cùng phủ. Ví dụ khung 200 × 250 px dịch sang phải 20 px: phần chung là 180 × 250 = 45.000 px², phần phủ là 50.000 + 50.000 − 45.000 = 55.000 px², nên IoU = 45.000 / 55.000 ≈ 0,82. Từ 0,3 trở lên là cùng một người. Mặt người ngồi cạnh không chồng lên nên IoU bằng 0. Nếu bạn cử động nhanh làm IoU thấp hơn 0,3, app vẫn nhận khi tâm mặt lệch không quá một cỡ mặt. Cả hai trường hợp, mặt không được to hoặc nhỏ đi quá 1,6 lần.

- **Quét:** mỗi 10 khung, app tìm mọi mặt một lần, tối đa 3 mặt kể cả bạn. Mặt người khác được tô xám trong bản sao của ảnh để bộ bám không nhảy sang họ. Hình bạn thấy không đổi.
- **Chọn bạn:** lúc mở app, khi bấm `c` và khi bấm `p` để chạy tiếp, app chọn mặt to và gần giữa khung nhất.
- **Tay và vật:** khi có người khác, app nhận tối đa 2 dáng và 4 tay. Tay thuộc về người có cổ tay gần nhất, không rõ thì xét tay nằm trong khung thân của ai. Vật thuộc về người có mặt hoặc tay gần nhất. Chỉ phần của bạn được đưa vào luật.

Các ngưỡng nằm ở `primary_person` trong [config/default.yaml](../config/default.yaml). Những trường hợp dễ sai nằm ở [Giới hạn](../README.md#giới-hạn).

### Từ tín hiệu đến hành động

Luật Phase 3 tiếp tục phân tích khuôn mặt. `ActivityRecognizer` kết hợp kết quả đó với tư thế, chuyển động tay và vật thể. Ví dụ, đầu cúi 25° đủ lâu có thể kích hoạt luật nhìn đi chỗ khác. Nếu còn thấy sách, thứ tự mặc định ưu tiên **Đọc sách** và cộng điểm. Nếu đang cầm điện thoại gần mặt, **Dùng điện thoại** ưu tiên hơn **Chạm tay lên mặt**.

| Mức tập trung | Màu nhãn và lịch sử | Hành động |
| --- | --- | --- |
| FOCUSED | Xanh | WORKING_SCREEN, READING, WRITING |
| DISTRACTED | Vàng | TALKING, USING_PHONE, DRINKING, EATING, HAND_ON_FACE, LOOKING_AWAY, STRETCHING |
| DROWSY | Đỏ | YAWNING, DROWSY, SLEEPING |
| ABSENT | Xám | ABSENT, UNKNOWN |

Trong [config/default.yaml](../config/default.yaml), `activity.entries` chọn mức, nhãn tiếng Việt, lý do mặc định và điểm cho từng hành động. `activity.colors` đặt màu theo mức. `activity.priority` xếp luật ưu tiên cao trước. Hành động thiếu bằng chứng nhận nhãn `UNKNOWN`, dùng chung màu xám với `ABSENT` và giữ nguyên điểm. Chỉ `ABSENT` thực sự mới trừ điểm vắng mặt. Thoát và chạy lại sau khi sửa YAML.

- Mặc định đọc, viết và làm việc dùng mức `FOCUSED` (+2 điểm/giây). Dùng điện thoại −4, ăn, uống, chạm mặt và vươn vai −1 mỗi giây. Ngủ dùng mức `DROWSY` (−5). Các hành động kế thừa dùng bảng điểm Phase 3 bên dưới.
- Nhận diện tư thế gục cần mất dấu mặt và mũi thấp hơn đường vai trên 0,65 giây. Nếu vai nằm trong khoảng một phần ba trên của khung (camera quay xuống) thì app không xét gục, vì đầu đã ở ngoài hình. Nhắm mắt liên tục trên 10 giây cũng đủ kích hoạt `SLEEPING`. Để báo `ABSENT`, phải mất mặt, tư thế, tay và cả nhãn người của YOLO trên 3 giây. Khi có người khác, chỉ tính phần của bạn. Nhãn `UNKNOWN` phù hợp khi còn thấy người nhưng thiếu dấu hiệu cụ thể.
- Bộ nhận diện dùng lại hysteresis của Phase 3 và biểu quyết theo **thời lượng** trong 0,65 giây. Khi đang đổi nhãn, điểm tạm giữ. Cửa sổ thời gian được ngắt khi tạm dừng hoặc hiệu chuẩn lại. Chỉ nhịp chạy các detector phụ được đặt theo số khung hình.

**Giới hạn độ chính xác** — Tín hiệu là ước lượng cho một người là bạn, kể cả khi có người khác trong khung. Camera chỉ đo hình chiếu 2D nên tay đi ngang mặt có thể trông giống chạm má. Gõ phím dễ bị nhầm với viết, nói có thể giống nhai. Đồ vật nhỏ, bị tay che, nằm ngoài khung hoặc thiếu ánh sáng dễ bị bỏ sót. Khi đầu và vai bị che hoàn toàn, camera có thể bỏ lỡ tư thế gục. Phần trăm thể hiện độ mạnh của dấu hiệu hoặc điểm của mô hình phát hiện vật thể. Chưa có kiểm định độ chính xác trên tập video gán nhãn thực tế.

### Kiểm tra lại các luật Phase 3

Các mã dưới đây là trạng thái nội bộ của bộ phân loại khuôn mặt. Nhãn hiển thị dùng tiếng Việt theo bảng hành động ở trên. Khi thử riêng luật nền, để tay và đồ vật ra khỏi vùng mặt.

Dùng chế độ chạy bình thường. Lệnh `--check` tự tắt sau 5 giây nên chỉ phù hợp để thử camera và model. Bảng điểm dùng EMA nên có thể thay đổi chậm hơn số điểm thô.

- [ ] Ngồi thẳng, nhìn vào giữa màn hình và mở mắt tự nhiên trong 5 giây. Khi hiệu chuẩn, nhãn là `UNKNOWN` và điểm giữ ở 70. Sau đó kiểm tra `FOCUSED` màu xanh và điểm tăng dần.
- [ ] Quay đầu để Yaw lệch khoảng 30° so với cột Mốc, giữ khoảng 2,8 giây rồi quay lại. Nhãn có thể chuyển vàng nhưng không có khoản trừ điểm cho lần nhìn ngắn này.
- [ ] Lặp lại trong 5 giây. Kiểm tra `LOOKING_AWAY`, số độ, thời gian và điểm giảm. Thử giữ ở 21° rồi giảm xuống 15° với Pitch gần mốc để xem hai ngưỡng vào và thoát.
- [ ] Chớp mắt ngắn vài lần, xem bộ đếm tăng. Nhắm mắt khoảng 2,5 giây rồi mở lại, xem đoạn đỏ `DROWSY` trên thanh lịch sử.
- [ ] Mở miệng đủ rộng để MAR tăng trên 0,38 so với mốc và giữ khoảng 2 giây. Kiểm tra `YAWNING`. Khép miệng và chờ nhãn trở lại.
- [ ] Nói liên tục với chuyển động môi rõ trong 3–4 giây. Kiểm tra `TALKING` và lý do có số đo dao động MAR.
- [ ] Ra khỏi khung hình hơn 3 giây. Nhãn chuyển từ `UNKNOWN` sang `ABSENT` màu xám. Quay lại và nhìn thẳng để tiếp tục.
- [ ] Sau một phút kể từ lúc hiệu chuẩn xong, kiểm tra PERCLOS nếu có ít nhất 45 giây đo mắt hợp lệ. Trên thanh lịch sử, thời gian cũ trôi ra bên trái, trạng thái mới xuất hiện bên phải.
- [ ] Nhấn `p` để tạm nghỉ rồi bật lại. Nhấn `c` để lấy mốc mới. Cả hai thao tác đều giữ điểm đã có, không tính thời gian nghỉ hay hiệu chuẩn. Nhấn `l` để ẩn/hiện trục và `q` để thoát.

### Luật nền và điểm Phase 3

| Ưu tiên mặc định | Điều kiện vào | Điểm thô/giây |
| --- | --- | ---: |
| ABSENT | Luật nền chỉ xét mặt. Bước 4.1 còn kiểm tra người trước khi tính điểm | −4 |
| DROWSY | EAR dưới 40% mốc trên 1,5 giây hoặc PERCLOS trên 30% | −5 |
| YAWNING | MAR cao hơn mốc trên 0,38 liên tục trên 1 giây | −1 |
| LOOKING_AWAY | Độ lệch tuyệt đối Yaw trên 25° hoặc Pitch trên 20° liên tục trên 2 giây | −3 sau ân hạn |
| TALKING | Độ lệch chuẩn của biến thiên MAR trên 0,06 trong cửa sổ 2 giây, miệng đổi chiều ít nhất 3 lần (há, khép rồi há lại). Bỏ qua khi đang cười (`mouthSmile` trên `smile_max` 0,20); khi cười cũng không xét ngáp | −2 |
| FOCUSED | Mặt hướng về màn hình, mắt mở và không có dấu hiệu khác đang chờ xác nhận | +2 |
| UNKNOWN | Thiếu dữ liệu, đang hiệu chuẩn hoặc đang chờ đủ thời gian | 0 |

**Hysteresis** dùng hai ngưỡng riêng để tránh đổi nhãn liên tục. Ví dụ Yaw lệch 27° đủ lâu sẽ kích hoạt nhìn đi chỗ khác. Khi giảm còn 21° nhãn vẫn giữ nguyên. Để thoát, cần đưa Yaw xuống dưới 18° và Pitch xuống dưới 14°. Ngoài ra, biểu quyết trong 1 giây gần nhất tính trọng số theo số giây mỗi nhãn tồn tại. Vì vậy, thời điểm hiện nhãn mới thường trễ thêm khoảng nửa giây. Khi mất mặt hoặc mốc không dùng được, ứng dụng ngắt biểu quyết để tránh giữ dự đoán cũ.

**PERCLOS** ở đây là thời gian mắt nhắm chia cho tổng thời gian quan sát mắt hợp lệ trong 60 giây gần nhất. Mỗi lần nhắm chỉ được tính tối đa `drowsy_s` (1,5 giây), vì nhắm lâu đã có luật EAR riêng. Nhờ vậy nhắm 20 giây rồi mở mắt thì nhãn Buồn ngủ hết ngay, không kéo dài thêm gần một phút. Ví dụ 20 lần nhắm 1 giây, mỗi lần cách nhau 2 giây, cho 20 / 60 ≈ 33%. Sau khi đủ một cửa sổ và ít nhất 45 giây hợp lệ, giá trị trên 30% kích hoạt luật buồn ngủ, dưới 24% thì nhả luật này. Khi chưa đủ dữ liệu, giao diện hiện dấu gạch. Chu kỳ EAR giảm dưới 40% rồi tăng trên 50% mốc trong 0,06–0,50 giây được tính là một lần chớp. Bộ đếm dùng cửa sổ 60 giây, trong phút đầu nó hiện số lần đã ghi nhận.

**Điểm và độ tin cậy.** Điểm thô nằm trong [0, 100]. Ân hạn tính từ lúc bắt đầu lệch đầu, bao gồm cả thời gian chờ luật. Ví dụ một lần nhìn lệch 5 giây, được xác nhận trước giây thứ ba, bị trừ 2 × 3 = 6 điểm. Khi nhãn vừa đo và nhãn biểu quyết chưa khớp, điểm thô được giữ nguyên. Điểm hiển thị theo EMA với hệ số một giây `ema_alpha`, có thể tiếp tục tiến về điểm thô sau khi hành vi kết thúc. Phần trăm trên nhãn phản ánh độ mạnh của dấu hiệu theo luật, chưa được kiểm định thành xác suất. Hướng đầu không thể xác nhận bạn đang nghĩ gì. Ngáp, nói và chuyển động môi khác có thể bị nhầm lẫn.

Tất cả ngưỡng hành vi, thời lượng, thứ tự ưu tiên và trọng số nằm trong `behavior` và `scoring` ở [config/default.yaml](../config/default.yaml). Thoát rồi mở lại ứng dụng sau khi chỉnh YAML.

### Kiểm tra lại camera và các chỉ số khuôn mặt

Thực hiện trong chế độ chạy bình thường, không thêm `--check`.

- [ ] Ngồi ở tư thế làm việc, chọn chỗ đủ sáng, giữ một khuôn mặt trong khung. Khi hiện **Nhìn thẳng vào màn hình**, mở mắt tự nhiên, thả lỏng miệng và nhìn vào giữa màn hình.
- [ ] Sau 5 giây có dữ liệu hợp lệ, kiểm tra **Đã hiệu chuẩn** và bốn giá trị ở cột **Mốc**. Khoảng bị gián đoạn quá 1 giây được bỏ qua; mất mặt từ 3 giây (`behavior.absent_s`) thì lấy mốc lại từ đầu, cả khi bạn ngồi một mình. Cúi hoặc ngửa quá 25°, hoặc quay quá 45°, thì bảng hiện **Chờ bạn nhìn thẳng** và tiến trình dừng lại. Mở `calibration.json` trong thư mục dữ liệu để kiểm tra `yaw`, `pitch`, `ear`, `mar`. Cột mốc của Roll và Gaze để trống có chủ ý.
- [ ] Quay đầu trái/phải, cúi/ngẩng, rồi nghiêng đầu. Quan sát lần lượt Yaw, Pitch và Roll. Nhấn `l` để ẩn/hiện sáu mốc và ba trục ở mũi. Trục X màu đỏ, Y xanh lá, hướng ra trước mặt màu xanh dương. Trục hướng về camera có thể trông rất ngắn khi nhìn thẳng.
- [ ] Chớp mắt chậm. EAR thường giảm trong lúc hai hệ số eyeBlink tăng. Há miệng rồi khép lại, kiểm tra MAR và jawOpen. Giữ đầu yên và liếc trái/phải để xem Gaze thay đổi.
- [ ] Nhấn `c`, đợi thanh tiến trình chạy rồi tạm rời khung hình. Thanh phải dừng, rời từ 3 giây thì về 0, các số hiện tại chuyển thành dấu gạch. Khi trở lại, nhìn thẳng đến khi có mốc mới. Tệp cũ được giữ nguyên đến lúc ghi thành công.
- [ ] Nhấn `p` để nhả camera, kiểm tra hình được xóa. Bật lại và kiểm tra thời gian nghỉ không bị tính vào hiệu chuẩn.
- [ ] Theo dõi FPS khi mặt đang ở trong khung, mục tiêu tối thiểu 20 FPS. Nhấn `q` để thoát, kiểm tra chỉ báo camera tắt khi không có ứng dụng khác sử dụng.

### Cấp quyền camera

1. Khi macOS hỏi, chọn **Cho phép** nếu bạn muốn dùng camera.
2. Nếu trước đó đã từ chối, mở **System Settings → Privacy & Security → Camera** (Cài đặt hệ thống → Quyền riêng tư & Bảo mật → Camera).
3. Bật quyền cho **Terminal** khi chạy từ Terminal hoặc Finder, hay **Visual Studio Code** nếu chạy từ VS Code. Kiểm tra tên ứng dụng thực tế hiện trong danh sách. Thoát hẳn ứng dụng đó rồi mở lại nếu cần.
4. Nếu không thấy tên ứng dụng, chạy `--check` từ chính ứng dụng đó để macOS hỏi quyền. Trong VS Code, chọn **Python: Select Interpreter** và trỏ đến `.venv/bin/python`.

FocusCam kiểm tra quyền video trước khi mở thiết bị và chờ tối đa 60 giây khi bạn chưa trả lời. Nếu bị từ chối hoặc hết giờ, chương trình dừng. Thời gian xin quyền không tính vào thời gian đo FPS. Xem [hướng dẫn cấp quyền của Apple](https://developer.apple.com/documentation/avfoundation/requesting-authorization-to-capture-and-save-media) và [cách OpenCV 4.11 xử lý yêu cầu quyền đầu tiên](https://github.com/opencv/opencv/blob/4.11.0/modules/videoio/src/cap_avfoundation_mac.mm#L294-L336).

### Điều khiển

Bấm vào cửa sổ **FocusCam** trước khi dùng phím.

| Thao tác | Kết quả |
| --- | --- |
| `c` | Lấy lại mốc cá nhân trong khi camera đang bật. |
| `l` (chữ L) | Ẩn hoặc hiện trục 3D và sáu điểm dùng tính tư thế. |
| `p` | Nhả camera và thay hình bằng màn hình tạm dừng. Nhả phím, đợi khoảng một giây rồi bấm lại để tiếp tục. |
| `s` | Tạm hoãn mọi cảnh báo trong `snooze_s` giây (mặc định 10 phút) và tắt tiếng đang phát. |
| `d` | Bật hoặc tắt Không làm phiền. Tạm dừng phiên khi vắng vẫn hoạt động. |
| `f` | Bật hoặc tắt panel hiệu năng: ms từng giai đoạn, ba loại FPS, mức chất lượng. |
| `r` | Bắt đầu hoặc dừng ghi số đo vào `recordings/` của thư mục dữ liệu, không ghi video. Phát lại bằng `--replay`. |
| `m` | Bật hoặc tắt micro và phụ đề `[mic]`. Lúc tạm dừng thì áp dụng khi chạy lại. |
| `k` | Sửa khi app nhận nhầm có hoặc không đeo khẩu trang. |
| `t` | Mở "Dữ liệu của tôi": xem, xuất, xóa, gói chẩn đoán, cập nhật. Camera tắt trong lúc xem. |
| `a` | Hỏi AI quan sát ngay. |
| `q` hoặc nút đóng cửa sổ | Nhả camera và thoát. |
| `Ctrl+C` trong Terminal | Ngắt vòng lặp, nhả camera và đóng cửa sổ. |

Khi camera đang bật, dòng chữ xanh **Camera đang bật** xuất hiện cạnh FPS. Khi nghỉ, dòng chữ chuyển thành **Camera đã tắt**.

## Cài mới

Nếu đã có môi trường Phase 3, chạy hai lệnh sau trong thư mục `focuscam` để cài ONNX Runtime và tải thêm ba mô hình. Nếu bốn mô hình đã có và thư viện đã cài, mở ứng dụng trực tiếp.

```bash
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python download_model.py
```

Nếu giải nén mã nguồn trên máy mới, tạo môi trường Python 3.11 arm64 trong thư mục dự án.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
python download_model.py
python main.py
```

Nếu máy có `uv` và chưa có lệnh `python3.11`, thay dòng tạo môi trường bằng `uv venv --python 3.11 --seed .venv`. Các lệnh tải gói chỉ dùng lúc cài đặt. Nếu bản sao bị mất quyền thực thi, chạy `chmod +x FocusCam.command` để mở lại bằng Finder.

Nếu nâng cấp từ Phase 1, gỡ `opencv-python` trong môi trường đó trước khi cài thư viện. Dự án dùng `opencv-contrib-python` cho MediaPipe. Hai gói dùng chung tên `cv2`. Tránh cài đồng thời.

[Trình tải mô hình](../download_model.py) kiểm tra SHA-256 trước khi ghi và bỏ qua tệp hợp lệ đã có. Các đường dẫn tính từ thư mục chứa `main.py`. Bản ZIP chỉ chứa mã nguồn, cấu hình, hướng dẫn và kiểm thử.

- [Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python), [Pose Landmarker Lite](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker/python) và [Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python) chạy bằng MediaPipe Tasks VIDEO. Tệp trong `models/` lần lượt là `face_landmarker.task`, `pose_landmarker_lite.task` và `hand_landmarker.task`.
- [Ultralytics YOLO11n](https://docs.ultralytics.com/models/yolo11/) chạy bằng ONNX Runtime trên Neural Engine qua CoreML, hoặc trên CPU khi đặt `sensors.object_device: cpu`. Dự án dùng [bản xuất ONNX của unileon-robotics](https://huggingface.co/unileon-robotics/YOLO11-ONNX) với phiên bản và mã băm cố định, lưu ở `models/yolo11n.onnx`. Cách này tránh cài thêm bộ huấn luyện và một gói OpenCV thứ hai. Bộ lọc giữ người, điện thoại, cốc, chai, sách, laptop và các lớp trong `sensors.food_classes`.

## Đọc các chỉ số

**EAR (Eye Aspect Ratio).** Với sáu điểm quanh mắt theo thứ tự P1 đến P6, lấy hai khoảng cách dọc cộng lại rồi chia cho hai lần chiều rộng. Các khoảng cách đều đo trên tọa độ pixel của ảnh gốc.

```text
EAR = (d(P2,P6) + d(P3,P5)) / (2 × d(P1,P4))
EAR trung bình = (EAR trái + EAR phải) / 2
```

Ví dụ hai khoảng dọc 4 và 8 px, rộng 20 px thì EAR bằng 0,30. Nếu mắt kia có EAR 0,20, giá trị hiển thị là 0,25. Hai nhóm điểm theo thứ tự yêu cầu là `33,160,158,133,153,144` và `362,385,387,263,373,380`.

**MAR và Gaze.** MAR bằng `d(13,14) / d(78,308)`. Mở môi 10 px và rộng 50 px cho MAR 0,20. Gaze là vị trí ngang của tâm mống mắt trên trục nối hai khóe, lấy trung bình hai mắt. Hai nhóm 468–472 và 473–477 cung cấp tâm và viền mống mắt. Giá trị gần 0,5 biểu thị vị trí gần giữa hai khóe. Chỉ số này không định vị chính xác điểm nhìn trên màn hình.

**Hướng đầu.** [OpenCV solvePnP](https://docs.opencv.org/4.x/d5/d1f/calib3d_solvePnP.html) tìm phép xoay và tịnh tiến để sáu điểm 3D của [mẫu khuôn mặt MediaPipe](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/modules/face_geometry/data/canonical_face_model.obj) chiếu gần nhất lên mũi 1, cằm 152, hai khóe mắt 33/263 và khóe miệng 61/291. Ảnh 1280 × 720 có tâm ước lượng (640, 360), tiêu cự mặc định 1280 px, giả sử không méo ống kính. Bài kiểm thử chiếu trước mẫu 3D với yaw 25°, pitch −12° và roll 8° rồi tìm lại ba góc với sai số dưới 0,01° trên dữ liệu giả. Sai số thực tế phụ thuộc góc đặt camera và hình dạng khuôn mặt.

**Hiệu chuẩn.** Chỉ cộng thời gian giữa các khung hợp lệ liên tiếp. Từng đại lượng yaw, pitch, EAR và MAR có trung vị riêng. Ví dụ ba mẫu EAR 0,04, 0,28 và 0,30 cho mốc 0,28, giúp hạn chế ảnh hưởng của một lần chớp mắt. Mỗi lần mở ứng dụng đều lấy mốc mới. Không thấy mặt hoặc phép đo không đáng tin thì `FrameFeatures` là `None`.

**Độ tin cậy.** [Face Landmarker Tasks API](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python) hoạt động ở chế độ VIDEO với thời gian tăng dần theo mili giây. Các ngưỡng phát hiện, hiện diện và theo dõi nằm trong mục `face` của YAML. Ba hệ số biểu cảm dùng để so sánh xu hướng với EAR/MAR. Chúng không đo độ tin cậy của tư thế. **Sai số chiếu** là RMSE khi chiếu lại sáu điểm chia cho khoảng cách hai khóe mắt ngoài. Mặc định loại khung có sai số trên 12% hoặc khoảng cách dưới 32 px. Kính phản quang, ánh sáng yếu, tay che mặt, góc rất nghiêng và camera đặt lệch có thể gây mất mốc. Chế độ gương ảnh hưởng chiều trái/phải trên hình.

## Các tệp thêm hoặc sửa trong Phase 5

| Tệp | Nội dung |
| --- | --- |
| [alerts.yaml](../config/alerts.yaml) | Tám luật, kênh theo từng mức, câu nhắc tiếng Việt, tạm hoãn, giới hạn mỗi giờ, giờ yên lặng. |
| [alerts/config.py](../src/focuscam/alerts/config.py) | `AlertRule`, `AlertSettings`, `load_alerts` và kiểm tra kênh, kiểu đếm, giờ. |
| [alerts/engine.py](../src/focuscam/alerts/engine.py) | `ActivityObserver`, `AlertEngine`, `AlertRecord`: đếm thời lượng, cooldown, leo thang, chặn, tự hủy, tạm dừng phiên. |
| [alerts/notifiers.py](../src/focuscam/alerts/notifiers.py) | `BaseNotifier`, `CommandNotifier`, `SoundNotifier`, `OverlayNotifier`. Thông báo và giọng đọc riêng của từng hệ điều hành nằm trong `platform/`. |
| [app.py](../src/focuscam/app.py), [main.py](../main.py) | Danh sách observer, phím `s`/`d`, ngừng ghi khi vắng lâu, báo cáo cảnh báo; bỏ qua khi `--check`. |
| [journal.py](../src/focuscam/storage/journal.py), [report.py](../src/focuscam/storage/report.py) | Bảng `alerts`, `save_alert`, `describe_alerts`. |
| [overlay.py](../src/focuscam/ui/overlay.py), [window.py](../src/focuscam/ui/window.py) | Banner trên video, phím S và D ở chân cửa sổ. |
| [test_alerts.py](../tests/test_alerts.py) | Đúng thời điểm ở 1 và 20 FPS, cooldown, leo thang, giới hạn giờ, tạm hoãn, Không làm phiền, giờ yên lặng, tự hủy, tạm dừng phiên, ký tự đặc biệt qua `osascript` thật, cấu hình sai, SQLite và vòng lặp app. |

## Các tệp thêm hoặc sửa trong bước 4.2

| Tệp | Vai trò |
| --- | --- |
| [face_box.py](../src/focuscam/ui/face_box.py) | Khung mặt (thẳng, nghiêng, hộp 3D) hoặc thân, nhãn và nhấp nháy. Bộ lọc ở [one_euro.py](../src/focuscam/utils/one_euro.py). |
| [storage/journal.py](../src/focuscam/storage/journal.py), [storage/report.py](../src/focuscam/storage/report.py) | SQLite, sự kiện khi đổi hành động, mẫu mỗi giây, báo cáo và CSV. |
| [app.py](../src/focuscam/app.py), [main.py](../main.py), [analysis.py](../src/focuscam/analysis.py) | Ghi nhật ký trong vòng lặp, ngắt khi tạm dừng, báo cáo khi thoát, bỏ qua với `--check`. |
| [overlay.py](../src/focuscam/ui/overlay.py), [window.py](../src/focuscam/ui/window.py), [metrics.py](../src/focuscam/ui/metrics.py), [style.py](../src/focuscam/ui/style.py) | Vẽ khung, bảng 5 hoạt động gần đây thay cho blendshapes, phông chữ từ cấu hình. |
| [settings.py](../src/focuscam/settings.py), [activity/config.py](../src/focuscam/activity/config.py), [default.yaml](../config/default.yaml), [.gitignore](../.gitignore) | Mục `overlay`, `journal`, `activity.level_labels`; bỏ qua `reports/`. |
| [test_face_box.py](../tests/test_face_box.py), [test_journal.py](../tests/test_journal.py), [test_launcher.py](../tests/test_launcher.py) | Ba kiểu khung, khung thân khi ngủ, nhấp nháy, ghi khi đổi trạng thái, mẫu mỗi giây, báo cáo, CSV và vòng lặp. |

## Các tệp thêm hoặc sửa trong bước 4.1

| Tệp | Vai trò |
| --- | --- |
| [activity](../src/focuscam/activity/__init__.py), [states.py](../src/focuscam/activity/states.py), [config.py](../src/focuscam/activity/config.py) | Kiểu dữ liệu, ánh xạ màu, điểm và kiểm tra cấu hình. |
| [geometry.py](../src/focuscam/activity/geometry.py), [motion.py](../src/focuscam/activity/motion.py) | Vị trí tương đối, tốc độ tay, độ đều của chuyển động và nhịp nhai. |
| [recognizer.py](../src/focuscam/activity/recognizer.py), [monitor.py](../src/focuscam/activity/monitor.py) | Xét các luật, xếp ưu tiên, làm mượt và chuyển kết quả sang bảng điểm. |
| [observations.py](../src/focuscam/detectors/observations.py), [landmarker.py](../src/focuscam/detectors/landmarker.py), [pose.py](../src/focuscam/detectors/pose.py), [hand.py](../src/focuscam/detectors/hand.py) | Dữ liệu chuẩn hóa, MediaPipe Tasks cho thân trên và tay. |
| [object.py](../src/focuscam/detectors/object.py), [scene.py](../src/focuscam/detectors/scene.py) | YOLO11n, khử trùng lặp theo lớp, điều phối ba detector mới và giới hạn tuổi kết quả. |
| [main.py](../main.py), [analysis.py](../src/focuscam/analysis.py), [behavior/monitor.py](../src/focuscam/behavior/monitor.py), [smoothing.py](../src/focuscam/behavior/smoothing.py) | Truyền dữ liệu cùng thời điểm, dùng lại luật và biểu quyết Phase 3, nhả tài nguyên. |
| [focus_scorer.py](../src/focuscam/scoring/focus_scorer.py), [focus.py](../src/focuscam/ui/focus.py) | Điểm theo hành động, nhãn và lịch sử màu. |
| [settings.py](../src/focuscam/settings.py), [default.yaml](../config/default.yaml), [requirements.txt](../requirements.txt), [download_model.py](../download_model.py), [model.py](../src/focuscam/model.py), [.gitignore](../.gitignore), [README.md](../README.md) | Cài đặt, kiểm tra mô hình và hướng dẫn. |
| [test_activities.py](../tests/test_activities.py), [test_activity_config.py](../tests/test_activity_config.py), [test_activity_pipeline.py](../tests/test_activity_pipeline.py) | 15 hành động, nhiều tốc độ khung hình, màu, thứ tự luật, khoảng ân hạn và điểm. |
| [test_activity_detectors.py](../tests/test_activity_detectors.py), [test_scene.py](../tests/test_scene.py), [test_focus_overlay.py](../tests/test_focus_overlay.py), [test_launcher.py](../tests/test_launcher.py) | Detector giả, lịch suy luận, giao diện, khởi chạy và đóng mô hình. |

Để thay luật bằng mô hình khác, triển khai `BaseActivityRecognizer.predict(sample, now)` và `reset()`, rồi truyền đối tượng vào `build_app(..., recognizer=...)`. Đầu vào `ActivityInput` chứa tư thế, tay, vật thể, số đo khuôn mặt, mốc hiệu chuẩn và kết quả Phase 3. Dùng `config.activity.result(...)` để tạo kết quả đúng nhãn và màu. Vòng lặp `app.py` giữ nguyên.

## Các tệp thêm hoặc sửa trong Phase 3

| Tệp | Vai trò |
| --- | --- |
| [clock.py](../src/focuscam/clock.py), [intervals.py](../src/focuscam/intervals.py) | Một nguồn thời gian đơn điệu, cắt các đoạn theo giây ở biên cửa sổ. |
| [behavior](../src/focuscam/behavior/__init__.py), [states.py](../src/focuscam/behavior/states.py), [classifier.py](../src/focuscam/behavior/classifier.py), [speech.py](../src/focuscam/behavior/speech.py) | Bảy trạng thái, mức tin cậy, lý do, các luật và độ lệch chuẩn MAR theo thời lượng. |
| [smoothing.py](../src/focuscam/behavior/smoothing.py), [monitor.py](../src/focuscam/behavior/monitor.py), [blink.py](../src/focuscam/features/blink.py) | Hysteresis, biểu quyết, lịch sử, chớp mắt và PERCLOS. |
| [scoring](../src/focuscam/scoring/__init__.py), [focus_scorer.py](../src/focuscam/scoring/focus_scorer.py) | Tính điểm thô, ân hạn và EMA theo giây. |
| [focus.py](../src/focuscam/ui/focus.py), [overlay.py](../src/focuscam/ui/overlay.py), [window.py](../src/focuscam/ui/window.py) | Bảng điểm, trạng thái, lý do, các đoạn màu và điều khiển. |
| [app.py](../src/focuscam/app.py), [analysis.py](../src/focuscam/analysis.py), [main.py](../main.py), [session.py](../src/focuscam/calibration/session.py) | Lắp ghép, điều khiển, truyền thời gian và hiệu chuẩn theo giây. |
| [config.py](../src/focuscam/behavior/config.py), [settings.py](../src/focuscam/settings.py), [default.yaml](../config/default.yaml), [README.md](../README.md) | Kiểm tra tham số và hướng dẫn. |
| [conftest.py](../tests/conftest.py), [test_classifier.py](../tests/test_classifier.py), [test_timing.py](../tests/test_timing.py), [test_scoring.py](../tests/test_scoring.py), [test_monitor.py](../tests/test_monitor.py) | FakeClock, các chuỗi số đo giả, điều kiện biên và kiểm tra thay bộ phân loại. |
| [test_phase3_settings.py](../tests/test_phase3_settings.py), [test_focus_overlay.py](../tests/test_focus_overlay.py), [test_app.py](../tests/test_app.py), [test_calibration.py](../tests/test_calibration.py), [test_preview.py](../tests/test_preview.py) | Cấu hình, hiển thị, hiệu chuẩn và điều khiển bằng đồng hồ giả. |

Để thay bằng mô hình ML, triển khai `BaseClassifier.predict(features, now)` trả về `BehaviorResult` rồi truyền hàm khởi tạo vào `build_app(..., classifier_factory=...)`. Hàm nhận mốc cá nhân hoặc `None` khi chưa có mốc. Vòng lặp trong `app.py` không cần thay đổi. `Clock.now()` được đọc một lần cho mỗi khung xử lý và mốc đó được truyền xuống các phép tính thuần.

## Các tệp thêm hoặc sửa trong Phase 2

| Tệp trong dự án | Vai trò |
| --- | --- |
| [download_model.py](../download_model.py), [model.py](../src/focuscam/model.py), [files.py](../src/focuscam/files.py) | Tải, kiểm tra model và ghi tệp an toàn. Model nằm ở `models/face_landmarker.task`. |
| [detectors](../src/focuscam/detectors/__init__.py), [base.py](../src/focuscam/detectors/base.py), [face.py](../src/focuscam/detectors/face.py) | Giao diện chung và MediaPipe Face Landmarker, một hoặc nhiều mặt. |
| [features](../src/focuscam/features/__init__.py), [geometry.py](../src/focuscam/features/geometry.py), [eye.py](../src/focuscam/features/eye.py), [mouth.py](../src/focuscam/features/mouth.py), [head_pose.py](../src/focuscam/features/head_pose.py), [extractor.py](../src/focuscam/features/extractor.py) | Tính các chỉ số và tạo `FrameFeatures`. |
| [calibration](../src/focuscam/calibration/__init__.py), [session.py](../src/focuscam/calibration/session.py), [storage.py](../src/focuscam/calibration/storage.py) | Tách việc lấy trung vị khỏi ghi tệp JSON. |
| [analysis.py](../src/focuscam/analysis.py), [app.py](../src/focuscam/app.py), [main.py](../main.py), [stream.py](../src/focuscam/camera/stream.py) | Nối các thành phần, xử lý phím, nhả tài nguyên. |
| [metrics.py](../src/focuscam/ui/metrics.py), [style.py](../src/focuscam/ui/style.py), [overlay.py](../src/focuscam/ui/overlay.py), [window.py](../src/focuscam/ui/window.py) | Bảng số đo, nhắc hiệu chuẩn, trục 3D và phím điều khiển. |
| [default.yaml](../config/default.yaml), [settings.py](../src/focuscam/settings.py), [requirements.txt](../requirements.txt), [.gitignore](../.gitignore), [README.md](../README.md) | Tham số, thư viện và hướng dẫn vận hành. |
| [test_model.py](../tests/test_model.py), [test_detector.py](../tests/test_detector.py), [test_features.py](../tests/test_features.py), [test_head_pose.py](../tests/test_head_pose.py), [test_calibration.py](../tests/test_calibration.py), [test_phase2_pipeline.py](../tests/test_phase2_pipeline.py), [test_launcher.py](../tests/test_launcher.py) | Kiểm tra model, dữ liệu giả, tích hợp giao diện và khởi chạy. |

## Nền tảng từ Phase 1

| Tệp tạo trong Phase 1 | Vai trò |
| --- | --- |
| [main.py](../main.py), [FocusCam.command](../FocusCam.command) | Lắp ghép các thành phần và cung cấp cách chạy từ Terminal hoặc Finder. |
| [config/default.yaml](../config/default.yaml), [settings.py](../src/focuscam/settings.py) | Chọn camera, độ phân giải, FPS mong muốn, thời gian chờ và kiểm tra tham số trước khi bật camera. |
| [platform/macos.py](../src/focuscam/platform/macos.py) | Dùng PyObjC để lấy quyết định cấp quyền video từ AVFoundation. |
| [camera/stream.py](../src/focuscam/camera/stream.py) | Mở camera bằng OpenCV, đọc ảnh BGR, tùy chọn lật ngang và nhả thiết bị. |
| [camera/latest.py](../src/focuscam/camera/latest.py) | Đọc camera ở luồng riêng, chỉ giữ khung mới nhất. |
| [utils/profiler.py](../src/focuscam/utils/profiler.py), [utils/quality.py](../src/focuscam/utils/quality.py), [ui/perf.py](../src/focuscam/ui/perf.py) | Đo từng giai đoạn, tự giãn nhịp detector khi chậm, panel phím `f`. |
| [fps.py](../src/focuscam/fps.py) | Đo FPS từ các mốc thời gian gần nhất, loại khoảng nghỉ khi bật lại. |
| [ui/overlay.py](../src/focuscam/ui/overlay.py), [ui/window.py](../src/focuscam/ui/window.py) | Pillow vẽ chữ tiếng Việt. OpenCV ghép ảnh đúng tỉ lệ, hiển thị và nhận phím. |
| [app.py](../src/focuscam/app.py) | Nhận camera, cửa sổ, bộ đo FPS và đồng hồ qua hàm khởi tạo. Dọn tài nguyên cả khi có ngoại lệ. |
| [focuscam](../src/focuscam/__init__.py), [camera](../src/focuscam/camera/__init__.py), [ui](../src/focuscam/ui/__init__.py) | Các tệp `__init__.py` khai báo gói Python. |
| [requirements.txt](../requirements.txt), [pyproject.toml](../pyproject.toml), [.gitignore](../.gitignore) | Phiên bản thư viện, cấu hình pytest và Ruff, loại trừ môi trường cục bộ khỏi Git. |
| [test_camera.py](../tests/test_camera.py), [test_permissions.py](../tests/test_permissions.py), [test_app.py](../tests/test_app.py) | Kiểm tra quyền truy cập, lỗi camera, tạm dừng, thoát và dọn tài nguyên. |
| [test_fps.py](../tests/test_fps.py), [test_preview.py](../tests/test_preview.py), [test_settings.py](../tests/test_settings.py), [test_launcher.py](../tests/test_launcher.py) | Kiểm tra FPS, hiển thị, phím tắt, cấu hình và cách khởi chạy. |

**Ví dụ tính FPS** — Camera trả về 3 khung hình ở các mốc 0,00 giây, 0,04 giây và 0,08 giây. Có 2 khoảng thời gian nên tốc độ là `2 / 0,08 = 25 FPS`. Ứng dụng dùng tối đa 30 mốc gần nhất theo mặc định. Nếu nghỉ 10 phút rồi bật lại, FPS sẽ hiện dấu gạch cho đến khi có đủ hai khung hình mới.

## Kiểm tra và xử lý sự cố

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m pip check
```

Bộ pytest dùng dữ liệu giả, không bật webcam. Trong lần kiểm tra tích hợp 4.1 trên **M1 Pro**, bốn mô hình thật và phần vẽ giao diện xử lý 258 khung 1280 × 720 lặp từ [ảnh thử MediaPipe](https://storage.googleapis.com/mediapipe-assets/portrait.jpg) với tốc độ **36,4 FPS** trong 7,1 giây đầu. Khi chuyển sang khung trống, nhãn đổi từ `WORKING_SCREEN` qua `UNKNOWN` sang `ABSENT` sau khoảng 3,1 giây rồi trở về `WORKING_SCREEN` khi ảnh xuất hiện lại. Hiệu chuẩn ghi vào thư mục tạm. Phép đo bỏ qua thu hình, hiển thị cửa sổ thật và chờ phím. Chưa xác nhận mục tiêu 20 FPS trên MacBook Air M1 với webcam thực tế.

**Các luồng** — Luồng camera giữ khung mới nhất. Luồng phân tích chạy khuôn mặt, tư thế, tay và bộ luật cho khung N trong lúc luồng chính vẽ khung N−1 cùng kết quả của chính nó. YOLO có luồng riêng. Cửa sổ và phím bấm luôn ở luồng chính như macOS yêu cầu.

**Nhịp mặc định** — Khuôn mặt chạy mỗi khung, thêm một lượt quét mọi mặt mỗi 10 khung. Tư thế chạy mỗi 3 khung. Tay chạy mỗi 3 khung khi thấy cổ tay hoặc bàn tay, mỗi 6 khung khi không thấy. YOLO chạy mỗi 0,5 giây và bỏ kết quả quá 0,8 giây. Khi FPS dưới `quality.target_fps` suốt `hold_s` giây, các nhịp này giãn gấp 2 rồi gấp 3, và tăng lại khi FPS đạt `recover_fps`. Webcam chỉ cấp 15 FPS vì phòng tối thì không bị tính là máy chậm.

**Đọc số đo** — Nhấn `f` khi chạy. Khi thoát, bảng trung bình được in ra Terminal và lưu vào `reports/phien_N_hieu_nang.txt`. Dòng `(luồng nền)` chạy song song nên không cộng vào thời gian mỗi khung.

**Cách giảm tải nếu vẫn dưới 20 FPS** — Đo lại từng thay đổi với tay, mặt và vật thể trong khung.

1. Trong `sensors`, tăng `pose_every_n` và `hand_every_n`, hoặc tăng `object_interval_s` cùng `object_ttl_s`.
2. Giảm `sensors.landmark_width` từ 512 xuống 416. Thử YOLO với `sensors.input_width` bằng 416 và `sensors.input_height` bằng 256. Cả hai kích thước YOLO phải chia hết cho 32.
3. Nếu cần, giảm `face.input_width` từ 640 xuống 512. Hiệu chuẩn lại sau khi thay đổi. Độ phân giải thấp hoặc lấy mẫu thưa có thể bỏ sót vật nhỏ và động tác nhanh.

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| Có mã lỗi như `CAM-02` | Tra bảng trong [SUPPORT.md](../SUPPORT.md). |
| Thiếu model hoặc lỗi SHA-256 | Dùng bộ cài: cài lại. Dùng mã nguồn: chạy `python3 tasks.py install` khi có mạng rồi mở lại. |
| MediaPipe không khởi tạo được đồ họa | Chạy từ Finder hoặc Terminal trong phiên macOS có giao diện. Sandbox hạn chế Metal có thể khiến thư viện dừng ngay khi khởi tạo. |
| Tiến trình hiệu chuẩn dừng | Đưa mặt vào giữa khung, giảm ánh sáng ngược và nhìn thẳng. Kiểm tra camera đang bật và có số ở cột Hiện tại. |
| Chưa lưu được mốc | Kiểm tra quyền ghi thư mục `data`, sau đó nhấn `c`. |
| Không mở được camera | Xem quyền của ứng dụng chạy Python. Thoát FaceTime, Zoom hoặc ứng dụng đang giữ webcam rồi thử lại. |
| Hình đến từ camera khác | Kiểm tra `camera.index` trong YAML. Mặc định là `0`. Thứ tự thiết bị có thể thay đổi nếu nối camera ngoài. |
| FPS thấp | Đóng ứng dụng nặng, thử `camera.width: 640` và `camera.height: 480` trong nhóm `camera`. Thiết bị có thể chọn chế độ gần nhất nó hỗ trợ. |
| Thông báo lỗi cấu hình | Kiểm tra tên khóa, thụt lề và giá trị trong YAML. Chạy lại sau khi sửa. |
| Lỗi thiếu thư viện | Dùng đúng Python của `.venv` rồi cài lại các gói từ `requirements.txt`. |

## Quyền riêng tư

Chỉ sử dụng để tự theo dõi. Hãy bảo đảm những người khác trong khung hình biết và đồng ý. FocusCam xử lý hình ảnh trên máy, không gửi dữ liệu camera qua mạng. Mặc định không ghi ảnh, video hoặc âm thanh. Trên ổ đĩa, [thư mục dữ liệu](../README.md#dữ-liệu-người-dùng) chỉ có bốn số hiệu chuẩn ở `calibration.json`, nhật ký hành động, điểm, số người khác trong khung và tên ứng dụng bạn dùng trước mỗi lần rời đi lâu ở `focuscam.sqlite`, và CSV trong `reports/`. Bản cũ trong `data/` và `reports/` của dự án vẫn còn nếu bạn chưa xóa. Âm thanh chỉ ở trong bộ nhớ; văn bản phụ đề chỉ được lưu khi bật `speech.save_transcripts`. Phím `r` ghi thêm số đo, không có ảnh, vào `recordings/`. App lọc người khác ra khỏi tệp này, nhưng trước khi app nhận ra họ (thường chưa đến một hai giây đầu, khi người kia vừa vào khung), tọa độ tay hoặc thân của họ có thể nằm trong tệp. Khi app nhầm người khác, hoặc tay, đồ vật của họ, là của bạn thì số đo đó được ghi như của bạn. Các tệp này cho biết bạn làm gì và lúc nào, nên đừng chia sẻ nếu chưa xem lại. Phiên, báo cáo và bản ghi cũ hơn 30 ngày tự xóa khi mở app; muốn xóa sớm hơn thì bấm `t`. Ảnh chỉ được lưu khi bạn tự bật `journal.save_snapshots`. Khi rời bàn, nhấn `p` và kiểm tra chỉ báo **Camera đã tắt** hoặc thoát bằng `q`.
