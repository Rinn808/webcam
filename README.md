# FocusCam

FocusCam dùng webcam của máy Mac hoặc Windows để ước lượng bạn đang làm gì (15 hành động), chấm điểm tập trung theo thời gian thực và nhắc khi bạn xao nhãng quá lâu. Hình ảnh được xử lý trên máy, không gửi đi đâu. Mặc định không lưu ảnh, video hay âm thanh.

FocusCam dành cho người học online **tự** theo dõi mình. Đây không phải công cụ để người khác giám sát bạn.

<!-- Chèn GIF demo: đặt tệp ở docs/demo.gif rồi bỏ dấu chú thích ở dòng dưới. -->
<!-- ![FocusCam nhận ra người dùng cầm điện thoại](docs/demo.gif) -->

## Tính năng chính

- **15 hành động, 4 mức tập trung.** Ví dụ làm việc, đọc, viết (xanh); dùng điện thoại, nói chuyện (vàng); ngáp, buồn ngủ (đỏ); vắng mặt (xám). Mỗi nhãn có lý do và độ mạnh của dấu hiệu.
- **Mốc cá nhân.** Nhìn thẳng 5 giây đầu phiên để lấy góc đầu, độ mở mắt và miệng của riêng bạn.
- **Điểm tập trung 0–100**, số lần chớp mắt, PERCLOS (tỉ lệ thời gian nhắm mắt) và lịch sử màu 60 giây.
- **Nhắc nhở leo thang**: banner, thông báo của hệ điều hành, âm thanh, giọng đọc tiếng Việt. Có hoãn, Không làm phiền và giờ yên lặng.
- **Nhật ký SQLite, báo cáo cuối phiên và CSV.** Nếu có người khác bên cạnh, báo cáo thêm một dòng: bao lâu, điểm lúc có người và lúc một mình.
- **Micro (tùy chọn)** cho biết có giọng người hay không. Cài thêm Whisper thì có phụ đề lời nói, vẫn chạy trên máy.
- **Thẻ "Đang làm dở"**: rời đi hơn 60 giây rồi quay lại thì nhắc ứng dụng đang dùng và mục tiêu của phiên.
- **AI quan sát (cài thêm, mặc định tắt)** xem một ảnh mỗi 15 giây và góp ý khi luật không chắc, chạy trên máy.
- **Tự giãn nhịp nhận diện** khi máy chậm, kèm bảng đo từng giai đoạn.
- **Biết lúc nào không nên chấm:** phòng quá tối thì hiện "Không đủ ánh sáng", ngừng trừ điểm và nhắc; đeo khẩu trang thì tắt các nhãn cần thấy miệng.
- **Dữ liệu của tôi (phím `t`):** xem, xuất, xóa từng phiên hoặc xóa hết. Dữ liệu cũ hơn 30 ngày tự xóa.
- **Ghi và phát lại số đo** để gỡ lỗi luật mà không cần camera.

## Cài bằng bộ cài

Người dùng không cần Python hay Terminal. **Chưa có bản phát hành công khai**; tự dựng bằng `python3 tasks.py package`, kết quả nằm trong `dist/`: `.dmg` khi chạy trên Mac, `.exe` trên Windows (cần [Inno Setup 6](https://jrsoftware.org/isinfo.php)). Workflow [Bộ cài](.github/workflows/build.yml) dựng cả hai trên GitHub.

| | Đã kiểm chứng ngày 23/12/2026 | Chưa kiểm chứng |
| --- | --- | --- |
| macOS, M1 Pro | Chép từ `.dmg` sang thư mục nhà trống, chặn mạng và chặn đọc mã nguồn: tự kiểm tra xong. Mở lần đầu dừng ở trang đồng ý, chưa nạp model hay camera. Cập nhật từ máy chủ trên máy này, bản hỏng thì quay lại bản cũ. Gỡ có xóa dữ liệu | Máy Mac khác; camera và micro trong bản đóng gói; ký và công chứng của Apple |
| Windows | Chỉ có tệp dựng và workflow | **Tất cả**: chưa dựng, chưa cài lần nào |

Bộ cài chưa được ký nên hệ điều hành sẽ cảnh báo khi mở. Cài cho nhiều máy, cài im lặng, đặt sẵn cấu hình và danh sách việc phải làm trước: [Cài cho tổ chức](docs/cai-dat-cho-to-chuc.md). Gặp mã lỗi: [SUPPORT.md](SUPPORT.md). Thay đổi giữa các bản: [CHANGELOG.md](CHANGELOG.md).

## Cài từ mã nguồn

Mọi việc chạy qua `tasks.py`, giống nhau trên hai hệ điều hành. `install` tạo `.venv`, cài thư viện (khoảng 580 MB trên Mac) và tải 5 model nhận diện (29 MB). Hai phần sau cài thêm khi cần, mặc định tắt:

| Phần | Lệnh cài | Dung lượng thêm | Bật bằng |
| --- | --- | --- | --- |
| [Phụ đề Whisper](#phụ-đề-lời-nói) | `python3 tasks.py install-captions` | khoảng 1,1 GB thư viện (Mac) và model 480 MB | `speech.captions: true` |
| [AI quan sát](#ai-quan-sát) | `python3 tasks.py install-ai` | khoảng 1 GB thư viện và model 3 GB | `ai.provider: local` |

### macOS

Cần Mac Apple Silicon, macOS 14 trở lên, Python 3.11 bản arm64 hoặc [uv](https://docs.astral.sh/uv/).

```bash
python3 tasks.py install
python3 tasks.py run
```

Sau khi cài, có thể nhấp đúp **FocusCam.command** trong Finder để mở.

| Quyền | Cách cấp |
| --- | --- |
| Camera | Chọn **Cho phép** khi macOS hỏi. Nếu đã từ chối: **System Settings → Privacy & Security → Camera**, bật cho Terminal hoặc VS Code rồi mở lại ứng dụng đó. |
| Notifications | **System Settings → Notifications → Script Editor**, bật **Allow Notifications**. Chạy lệnh thử bên dưới một lần nếu chưa thấy Script Editor. |
| Microphone | Chỉ hỏi khi bấm `m` lần đầu. Nếu đã từ chối: **System Settings → Privacy & Security → Microphone**, bật cho đúng ứng dụng đã mở FocusCam (Terminal, VS Code…; app hiện tên trên màn hình) rồi mở lại ứng dụng đó. |

```bash
osascript -e 'display notification "Thử" with title "FocusCam"'
```

### Windows

Cần Windows 10/11 chip Intel hoặc AMD (x64).

1. Cài [Python 3.11 bản 64-bit](https://www.python.org/downloads/windows/), chọn **Add python.exe to PATH**.
2. Mở PowerShell trong thư mục dự án:

```powershell
py -3.11 tasks.py install
py -3.11 tasks.py run
```

Các lệnh trong README viết `python3 tasks.py …`; trên Windows thay bằng `py -3.11 tasks.py …`. Muốn gõ lệnh trực tiếp trong môi trường ảo thì chạy `.venv\Scripts\activate` trước.

3. Cấp quyền: **Settings → Privacy & security → Camera**, bật **Camera access** và **Let desktop apps access your camera**. Làm tương tự ở mục **Microphone** nếu dùng phụ đề lời nói.

**GPU NVIDIA (tùy chọn).** Bản cài mặc định chạy bằng CPU. Cập nhật driver NVIDIA rồi chạy các lệnh sau; ứng dụng tự nhận GPU ở lần mở kế tiếp.

```powershell
# YOLO
.venv\Scripts\python -m pip uninstall -y onnxruntime
.venv\Scripts\python -m pip install onnxruntime-gpu==1.22.0
```

ONNX Runtime và faster-whisper còn cần thư viện CUDA và cuDNN của NVIDIA. Thiếu thì ONNX Runtime ghi cảnh báo và dùng CPU; nếu Whisper báo lỗi thiếu DLL, cài theo [hướng dẫn của faster-whisper](https://github.com/SYSTRAN/faster-whisper#gpu).

**Lưu ý**

- **Chip ARM (Snapdragon):** chưa cài được. MediaPipe đã có bản ARM nhưng các thư viện khác được khóa phiên bản, ví dụ NumPy 1.26, thì chưa.
- **Webcam mở chậm:** đặt `platform.camera: dshow` trong [config/default.yaml](config/default.yaml).
- **Màn hình scaling 125%/150%:** cửa sổ tự vẽ đúng tỉ lệ nên chữ không bị mờ, và tự thu lại cho vừa màn hình. Muốn cỡ khác, đặt `preview.scale`, ví dụ `1.25`. Cửa sổ thu giọng chưa có phần này nên có thể hơi mờ.

## Sử dụng

Bấm vào cửa sổ FocusCam trước khi dùng phím.

| Phím | Tác dụng |
| --- | --- |
| `c` | Lấy lại mốc cá nhân |
| `p` | Tạm dừng và tắt camera, bấm lại để tiếp tục |
| `s` | Hoãn cảnh báo 10 phút |
| `d` | Bật hoặc tắt Không làm phiền |
| `l` | Ẩn hoặc hiện trục 3D của đầu |
| `f` | Ẩn hoặc hiện bảng hiệu năng, có độ trễ của khung mặt |
| `r` | Bắt đầu hoặc dừng ghi số đo |
| `0`–`9` | Khi đang ghi: gắn nhãn thật để [đánh giá nhận diện](docs/ghi-kich-ban.md) |
| `m` | Bật hoặc tắt micro. Trạng thái, độ lớn và chấm "có giọng" hiện cạnh tên ứng dụng. Bấm lúc tạm dừng thì áp dụng khi chạy lại |
| `k` | Sửa khi app nhận nhầm có hoặc không đeo khẩu trang |
| `t` | Mở [Dữ liệu của tôi](#dữ-liệu-người-dùng) |
| `a` | Hỏi AI ngay, xem [AI quan sát](#ai-quan-sát) |
| `q` | Thoát và in báo cáo |

### Ghi và phát lại

Phím `r` ghi các con số đo được ở mỗi khung (góc đầu, độ mở mắt, tọa độ vai, tay, vật thể, số người khác) vào `recordings/*.jsonl` trong [thư mục dữ liệu](#dữ-liệu-người-dùng). Tệp **không chứa ảnh hay video**, khoảng 4 MB mỗi phút.

```bash
python3 tasks.py replay          # Tệp mẫu trong tests/samples
python3 tasks.py replay "$HOME/Library/Application Support/FocusCam/recordings/TÊN_TỆP.jsonl"
```

Phát lại tính lại nhãn và điểm bằng luật hiện tại. Vì vậy có thể sửa ngưỡng trong YAML rồi phát lại cùng một tệp để so sánh. Chế độ này không chạy cảnh báo và không ghi vào nhật ký. Khi mic bật, mỗi dòng có thêm xác suất có giọng người (một con số, không phải âm thanh).

Để đo độ chính xác, ghi các đoạn có nhãn theo [hướng dẫn](docs/ghi-kich-ban.md) rồi chạy `python3 tasks.py evaluate`. Báo cáo có macro-F1, precision và recall từng lớp, tỉ lệ chưa xác định, số lần báo sai mỗi giờ và độ trễ của cảnh báo. Muốn đo trên người mới, xem [Thu mẫu 10 người](docs/thu-mau-10-nguoi.md).

### Phụ đề lời nói

Phần này cài thêm và mặc định tắt. Cài rồi đặt `speech.captions: true` trong [config/default.yaml](config/default.yaml):

```bash
python3 tasks.py install-captions
```

Bấm `m` để bật micro. Câu nghe được hiện dạng `[mic] …` ở cạnh dưới video rồi tự ẩn sau 6 giây. Chưa cài phụ đề thì `m` vẫn bật micro để đo có giọng người hay không; số này đi vào bản ghi và báo cáo `evaluate`.

Micro mặc định tắt. Muốn bật ngay khi mở ứng dụng, đặt `speech.mic_on_start: true`.

`speech.trigger` chọn lúc nào thì ghi:

| Giá trị | Ghi khi | Hợp với |
| --- | --- | --- |
| `vad` (mặc định) | Có giọng người, dù camera không thấy bạn nói | Phòng riêng |
| `both` | Có giọng và camera thấy bạn đang nói | Có TV hoặc người khác nói gần đó |
| `talking` | Camera thấy bạn đang nói | Chưa tải model nhận giọng |

Đã bật phụ đề mà nói không thấy chữ thì chạy lệnh dưới đây từ đúng ứng dụng bạn dùng để mở FocusCam. Lệnh in danh sách micro, quyền, rồi thu thử 3 giây trong RAM và cho biết cần sửa gì:

```bash
python3 tasks.py mic-check
```

**Đổi model giọng nói:** sửa `repo`, `revision` và `path` trong `speech.models`, rồi chạy lại `install-captions`. Trên Mac, model phải ở định dạng MLX; PhoWhisper cần được chuyển đổi trước. `mlx-community/whisper-large-v3-turbo` (1,6 GB) là lựa chọn lớn hơn. Windows dùng `faster-whisper`, cần model định dạng CTranslate2; mặc định là `Systran/faster-whisper-small`.

### Thẻ "Đang làm dở"

Lấy xong mốc cá nhân, app hỏi **"Bạn định làm gì?"** bằng hộp thoại của hệ điều hành, gõ được tiếng Việt. Bấm **Bỏ qua** cũng được; video vẫn chạy trong lúc hỏi.

Khi bạn mất tập trung hoặc vắng mặt hơn 60 giây rồi quay lại, thẻ hiện 8 giây trong cửa sổ FocusCam:

> Bạn rời đi 6 phút. Trước đó: VS Code, 18 phút. Mục tiêu: Bài SQL câu 3.

- "Trước đó" là ứng dụng bạn dùng ngay trước khi rời đi, và tổng số phút **tập trung** trong ứng dụng đó kể từ lần quay lại trước.
- App đo từ lúc quay lại đến khi bạn tập trung liên tục 30 giây, lưu ở cột `refocus_s` của bảng `returns` trong `focuscam.sqlite`. Số nhỏ nhất vì vậy là 30. Ô trống nghĩa là bạn rời đi lần nữa, tạm dừng hoặc thoát trước khi ổn định.
- Bấm `p` là chủ động nghỉ nên không tính là rời đi.

Tắt theo dõi ứng dụng: đặt `resume.track_apps: false`. Xóa tên ứng dụng đã lưu (các mốc thời gian được giữ lại):

```bash
python3 tasks.py forget-apps
```

### AI quan sát

Một model thị giác xem một ảnh thu nhỏ rồi mô tả bạn đang làm gì, ví dụ "AI · 8 giây trước: Bạn đang vừa ăn vừa nói chuyện". Phần này cài thêm và mặc định tắt. Lệnh dưới đây cài khoảng 1 GB thư viện vào `.venv-ai` và tải model khoảng 3 GB (Mac chip Apple). Cài xong, đặt `ai.provider: local`:

```bash
python3 tasks.py install-ai
```

**Vì sao AI chỉ là ý kiến thứ hai:**

- Một ảnh không có thời gian. Mắt nhắm trong ảnh có thể là chớp mắt hoặc đang ngủ. Luật đếm được mắt nhắm bao lâu nên phân biệt được, vì vậy AI không được kết luận Đang ngủ, Buồn ngủ, Ngáp hay Vắng mặt.
- AI mất vài giây mỗi lượt và có thể sai một cách tự tin. Luật chạy ở mọi khung, và khi sai thì lần ra được ngưỡng nào sai.
- AI hơn ở chỗ nhìn cả bối cảnh. Ví dụ hàm bạn cử động đều, luật đổi qua lại giữa Nói và Ăn. AI thấy bát cơm và đôi đũa nên trả lời Ăn, và nhãn đó được dùng trong tối đa 30 giây.

| Luật | AI | Nhãn hiện ra |
| --- | --- | --- |
| Chắc chắn | Bất kỳ | Của luật, AI chỉ có dòng mô tả |
| Không chắc (Nói ↔ Ăn, chưa xác định lâu, độ tin thấp) | Từ 70% | Của AI, lý do ghi "theo AI" |
| Không chắc | Dưới 70%, hết hạn, hoặc ảnh chụp trước lúc luật phân vân | Của luật |

App hỏi AI mỗi 15 giây, ngay khi luật bắt đầu không chắc, và khi bấm `a`. Mỗi giờ tối đa 300 lượt, luôn chừa lại một phần cho phím `a`. Các ngưỡng nằm ở mục `ai` trong [config/default.yaml](config/default.yaml).

### Giọng nói

Câu nhắc nằm trong `config/voice_lines.yaml`. Ứng dụng chỉ phát tệp có sẵn trong
`assets/voices`, theo thứ tự: giọng người thật (`human`), giọng Gemini (`gemini`),
giọng đi kèm (`neural`), rồi giọng hệ thống khi thiếu câu. Không có API key thì ứng
dụng vẫn nói bằng gói đi kèm.

Tạo giọng Gemini (cần mạng, chỉ lúc tạo gói):

1. Cài thư viện: `.venv/bin/python -m pip install -r requirements-voice.txt`
2. Lấy key tại [Google AI Studio](https://aistudio.google.com/apikey), chép
   `.env.example` thành `.env` rồi dán key vào. `.env` không được đưa vào Git.
3. Nghe thử 8 giọng: `python3 tasks.py build-voice --preview`, rồi mở
   các tệp trong `voice_preview/`.
4. Ghi tên giọng vào `engines.gemini.voice` trong [config/voice.yaml](config/voice.yaml).
5. Tạo gói: `python3 tasks.py build-voice`. Chỉ câu đổi lời, style, giọng hoặc model
   mới được gọi API lại. Bị giới hạn tốc độ thì tự chờ rồi thử lại; dừng giữa chừng thì
   lần sau chạy tiếp.

Lời câu nhắc được gửi tới Google, không có hình ảnh hay âm thanh từ máy bạn.

Cách khác:

- Thu giọng thật: `python3 tasks.py record-voice`. Bấm phím cách để thu và dừng, `Enter` để lưu. Chỉ thu giọng của
  bạn hoặc người đã đồng ý. Gói này không được đưa vào Git.

Gói `neural` đi kèm được tạo trước bằng KorvaTTS, giọng `khanh_vy`. Nguồn gốc và giấy phép của gói này ghi trong [LICENSES.md](LICENSES.md).

### Cấu hình

Thoát và mở lại ứng dụng sau khi sửa. Khóa hoặc giá trị sai sẽ được báo tên ngay khi khởi động.

| Mục trong [config/default.yaml](config/default.yaml) | Nội dung |
| --- | --- |
| `storage` | Thư mục dữ liệu; `null` là thư mục chuẩn của hệ điều hành |
| `platform` | Ép chọn camera, kênh thông báo, giọng đọc; mặc định `auto` |
| `camera`, `preview`, `overlay` | Chọn webcam, kích thước và tỉ lệ cửa sổ, phông chữ, kiểu khung mặt (`box_style`) |
| `performance` | Profile `low`, `balanced`, `high` |
| `quality` | FPS mục tiêu và các mức giãn nhịp |
| `journal` | Nơi lưu nhật ký, báo cáo, bản ghi số đo; `save_snapshots` mặc định `false` |
| `face`, `pose`, `calibration` | Ngưỡng nhận diện mặt, góc đầu, thời gian lấy mốc |
| `primary_person` | Bám đúng bạn khi có người khác: nhịp quét mặt, vị trí và cỡ mặt được lệch bao nhiêu, số mặt, dáng, tay tối đa |
| `sensors` | Nhịp chạy tư thế, tay, YOLO; `object_device` là `auto`, `coreml`, `cuda`, `openvino` hoặc `cpu` |
| `behavior`, `scoring` | Ngưỡng góc, mắt, miệng và điểm cộng trừ mỗi giây |
| `activity` | Nhãn, màu, mức, thứ tự ưu tiên của 15 hành động |
| `speech` | Micro, điều kiện ghi (`trigger`), ngưỡng âm lượng, phát hiện giọng người (`vad`), phụ đề (`captions`, `save_transcripts`, mặc định `false`) |
| `ai` | AI quan sát: `provider` là `off` (mặc định) hoặc `local`; nhịp hỏi, giới hạn mỗi giờ, ngưỡng tin |
| `resume` | Thẻ "Đang làm dở": rời đi bao lâu thì hiện, hiện mấy giây, thế nào là đã tập trung lại; `track_apps` tắt việc theo dõi ứng dụng |
| `conditions` | Ngưỡng thiếu sáng, ngược sáng và khẩu trang |
| `privacy` | `keep_days`: dữ liệu cũ hơn số ngày này tự xóa, mặc định 30 |
| `update` | Địa chỉ và khóa kiểm tra bản mới. Để trống như hiện tại thì app không bao giờ ra mạng |
| `support` | Nhật ký lỗi kỹ thuật trên máy |
| [config/voice.yaml](config/voice.yaml) | Thứ tự các gói giọng, giọng và phong cách đọc của Gemini |

Luật nhắc, tên giọng hệ thống và giờ yên lặng nằm trong [config/alerts.yaml](config/alerts.yaml); câu nhắc nằm trong [config/voice_lines.yaml](config/voice_lines.yaml).

### Dữ liệu người dùng

| Hệ điều hành | Thư mục |
| --- | --- |
| macOS | `~/Library/Application Support/FocusCam` |
| Windows | `%LOCALAPPDATA%\FocusCam` |

Trong đó có `focuscam.sqlite`, `calibration.json`, `consent.json`, `reports/`, `recordings/` và `logs/` (lỗi kỹ thuật).

Bấm `t` để mở **Dữ liệu của tôi**: xem đang lưu gì và ở đâu, xuất ra một tệp `.zip`, xóa từng phiên hoặc xóa tất cả. Xóa gồm cả báo cáo, bản ghi, ảnh và tệp tạm; tệp bạn tự đặt vào thư mục này thì được giữ lại. **Mỗi lần mở, app tự xóa dữ liệu cũ hơn 30 ngày, gồm cả bản ghi phím `r`**: muốn giữ thì chép ra chỗ khác hoặc tăng `privacy.keep_days`.

 Lần chạy đầu, dữ liệu cũ ở `data/` và `reports/` của dự án được **chép** sang đây. Bản gốc không bị xóa; hãy tự xóa khi đã kiểm tra bản mới.

## Kiến trúc

```mermaid
flowchart LR
    CAM["Webcam"] --> LATEST["camera<br/>luồng riêng, khung mới nhất"]
    LATEST --> DET["detectors<br/>mặt, tư thế, tay"]
    LATEST --> YOLO["detectors<br/>YOLO11n, luồng riêng"]
    DET --> FEAT["features<br/>góc đầu, EAR, MAR"]
    FEAT --> CAL["calibration<br/>mốc cá nhân"]
    FEAT --> BEH["behavior<br/>luật khuôn mặt"]
    CAL --> BEH
    BEH --> ACT["activity<br/>15 hành động"]
    DET --> ACT
    YOLO --> ACT
    ACT --> SCORE["scoring<br/>điểm tập trung"]
    ACT --> ALERT["alerts<br/>luật nhắc"]
    ACT --> STORE["storage<br/>SQLite, báo cáo"]
    ACT --> RES["resume<br/>thẻ Đang làm dở"]
    RES --> UI
    RES --> STORE
    SCORE --> UI["ui<br/>cửa sổ, luồng chính"]
    SCORE --> STORE
    ACT --> UI
    ALERT --> UI
    MIC["Micro<br/>bộ đệm trong RAM"] --> SP["speech<br/>có giọng hay không, cắt câu"]
    ACT --> SP
    SP <--> PROC["Tiến trình riêng<br/>Whisper, cài thêm"]
    SP --> UI
    LATEST -. "một ảnh nhỏ, thưa" .-> AI["vision<br/>tiến trình riêng, .venv-ai"]
    AI -. "khi luật không chắc" .-> ACT
    AI --> UI
    REC[("Số đo .jsonl")] -. "--replay" .-> BEH
    REC -.-> ACT
```

| Module | Vai trò |
| --- | --- |
| `app.py`, `main.py` | Vòng lặp chính và chỗ lắp ghép các thành phần |
| `analysis.py` | Chạy nhận diện, đo, hiệu chuẩn và luật cho một khung |
| `detectors/primary_person.py` | Mặt nào là của bạn, theo vị trí và cỡ mặt; có người khác trong khung hay không |
| `detectors/ownership.py` | Tay, dáng và vật nào là của bạn; phần của người khác bị bỏ trước khi vào luật |
| `behavior`, `activity` | Luật có hai ngưỡng vào/ra và biểu quyết theo thời gian để nhãn không nhảy |
| `alerts` | Đếm thời lượng, leo thang, chống làm phiền |
| `storage`, `replay.py`, `evaluation.py` | Nhật ký, báo cáo, ghi, phát lại và chấm số đo |
| `speech` | Đo giọng người từ micro và phụ đề; Whisper chạy ở tiến trình riêng |
| `vision`, `activity/arbiter.py` | AI quan sát ở tiến trình riêng; lúc nào hỏi và lúc nào nghe theo |
| `resume.py` | Thẻ "Đang làm dở": lúc nào là rời đi, quay lại và ổn định |
| `voice` | Câu nhắc, gói giọng tạo sẵn và hàng đợi đọc |
| `utils` | Đo hiệu năng, gợi ý profile, tự giãn nhịp, One Euro Filter |

Mọi khoảng thời gian tính bằng giây, không bằng số khung, nên luật cho kết quả gần như nhau ở 15 hay 30 FPS. Công thức và từng luật được giải thích trong [hướng dẫn chi tiết](docs/huong-dan-chi-tiet.md).

### Tầng nền tảng

Mọi khác biệt giữa macOS và Windows nằm trong [src/focuscam/platform](src/focuscam/platform). [factory.py](src/focuscam/platform/factory.py) là nơi duy nhất xem `sys.platform`; phần còn lại chỉ biết giao diện chung.

| Việc | macOS | Windows |
| --- | --- | --- |
| Camera | AVFoundation | MSMF, rồi DirectShow; định dạng MJPG |
| Thông báo | `osascript`, dự phòng plyer | toast qua PowerShell, dự phòng plyer |
| Hộp thoại hỏi mục tiêu | `osascript` | InputBox qua PowerShell |
| Ứng dụng phía trước | NSWorkspace | GetForegroundWindow, chỉ đọc tên tệp chương trình |
| Âm thanh | sounddevice + soundfile | sounddevice + soundfile |
| Giọng dự phòng | `say` | pyttsx3 (SAPI5) |
| YOLO | CoreML | CUDA hoặc OpenVINO nếu bản ONNX Runtime đã cài có hỗ trợ, còn lại CPU |
| Whisper | mlx-whisper | faster-whisper: `float16` trên NVIDIA, `int8` trên CPU |

Phần Windows mới được kiểm tra bằng giả lập trên Mac, **chưa chạy trên máy Windows thật**.

## Hiệu năng

**So bản trước và sau đợt thay đổi 0.9.0** (23/12/2026, M1 Pro, hai lượt xen kẽ, 420 khung mỗi lượt ở nhịp 30 khung mỗi giây, bốn ảnh công khai có mặt người, model thật): phân tích một khung 27,8–28,0 ms trước và 28,0–28,1 ms sau; vẽ 0,6 ms cả hai. Đây là ảnh tĩnh, chưa đo FPS với webcam thật. Phát lại 6.763 khung đã ghi cho đúng các nhãn như trước.

### Chọn profile

| `performance.profile` | Khi nào | Tư thế và tay | YOLO |
| --- | --- | --- | --- |
| `low` | Máy yếu, quạt kêu to | mỗi 4 khung | mỗi 0,8 giây |
| `balanced` | Mặc định | mỗi 3 khung | mỗi 0,5 giây |
| `high` | Máy còn dư sức | mỗi 2 khung | mỗi 0,3 giây |

Lần chạy đầu, ứng dụng đo 30 giây rồi gợi ý profile trên banner và Terminal, không tự đổi. Kết quả nằm ở `performance.json` trong [thư mục dữ liệu](#dữ-liệu-người-dùng); xóa tệp này để đo lại. Dù chọn profile nào, ứng dụng vẫn tự giãn nhịp khi FPS xuống dưới 20.

### Số đo

Đo bằng webcam thật trên Apple M1 Pro, mili giây mỗi khung.

| Giai đoạn | Trước tối ưu | Sau tối ưu |
| --- | ---: | ---: |
| Đọc camera (gồm chờ khung mới) | 17,3 | 11,1 |
| Hiển thị | 14,2 | 14,3 |
| Tay | 10,2 | 3,1 |
| Vẽ giao diện | 10,1 | 5,1 |
| Khuôn mặt | 7,8 | 8,6 |
| Tư thế | 5,6 | 3,9 |
| YOLO, mỗi lần chạy ở luồng nền | 31,1 | 17,5 |
| Đặc trưng, bộ luật, ghi SQLite | 0,6 | 1,0 |
| **FPS hiển thị** | **14,9** | **30,0** |

Cột "Sau tối ưu" lấy từ một phiên khoảng 2 phút, profile `balanced`. Mặt, tư thế, tay, YOLO và bộ luật giờ chạy song song với phần vẽ, nên các dòng không cộng lại thành thời gian một khung.

Nguyên nhân chính của mức 15 FPS: vòng lặp mất 48 ms trong khi camera cấp khung mỗi 33 ms, nên cứ hai khung lại lỡ một. Cách sửa là đọc camera ở luồng riêng, phân tích song song với vẽ, chỉ dò tay thường xuyên khi thấy cổ tay và chạy YOLO trên Neural Engine. Trong phép thử riêng, YOLO giảm từ 26,3 ms (CPU) còn 11,7 ms (CoreML), kết quả giống nhau trên 120 ảnh thử.

Whisper chạy ở tiến trình riêng nên không tranh GIL với vòng lặp video. Thử với **camera giả**, FPS là 28,3 khi tắt và 28,5 khi đang nhận dạng; câu 3 giây mất khoảng 0,2 giây. Chưa đo với webcam thật. Phát giọng nhắc cũng không đổi FPS (28,7 khi tắt, 28,8 khi phát liên tục) vì tiếng đã được tạo sẵn.

**Khi có người khác trong khung.** Đo ngày 21/12/2026 trên cùng máy M1 Pro (chạy pin), bằng **người vẽ và camera giả 30 FPS**, không phải người thật. Mỗi cảnh 15 giây, bỏ giây đầu, hai lượt xen kẽ rồi lấy trung bình. "Trước" là bản chưa có phần bám đúng bạn.

| Cảnh | FPS trước → sau | Phân tích một khung, ms | 95% số khung dưới, ms |
| --- | ---: | ---: | ---: |
| Một mình | 30,0 → 30,0 | 15,8 → 16,5 | 24,8 → 25,0 |
| Hai người | 30,0 → 29,8 | 15,7 → 17,6 | 24,8 → 26,7 |
| Bạn đi vắng, người kia ở lại | 30,0 → 30,0 | 16,1 → 14,5 | 24,7 → 26,7 |

Camera giả chặn FPS ở 30 nên hãy so cột ms. Phần tăng nằm ở bước mặt: quét mọi mặt mỗi 10 khung và che mặt người khác, hai việc này chưa đo riêng. Khi bạn đi vắng, mỗi lần nhận dáng tốn 22,1 ms thay vì 11,9 ms, bù lại phần mặt nhẹ hơn. **Chưa đo được phần dáng và tay của người thứ hai**: với hình vẽ, MediaPipe không thấy bàn tay nào. Ở cảnh hai người, bản sau không thấy dáng nào còn bản trước vẫn giữ được một dáng, nên phần dáng của hai bản không so ngang được. Muốn biết số thật, bấm `f` khi có người ngồi cạnh rồi xem FPS và hai dòng `pose`, `hands`.

Ba bộ nhận diện thêm cho phần này luôn được mở, cả khi bạn ngồi một mình, và tốn khoảng 145 MB bộ nhớ: đỉnh của phần phân tích tăng từ 457 lên 601 MB (M1 Pro, trung vị ba lần chạy 60 khung nhiễu).

Tự đo: chạy ứng dụng khoảng một phút rồi bấm `q`. Bảng được lưu ở `reports/phien_N_hieu_nang.txt` trong [thư mục dữ liệu](#dữ-liệu-người-dùng).

## Phát triển

```bash
python3 tasks.py test   # pytest và độ phủ, dưới 80% thì báo lỗi
python3 tasks.py lint   # ruff check, ruff format, mypy
```

Kiểm thử dùng dữ liệu giả, không bật webcam. Nếu thư mục có `.git`, `install` cài luôn hook để ruff và mypy chạy trước mỗi commit.

[GitHub Actions](.github/workflows/ci.yml) chạy `lint` và `test` trên macOS và Windows mỗi khi có pull request hoặc đẩy lên nhánh `main`. Workflow chỉ hoạt động khi thư mục này là gốc của repository.

## Quyền riêng tư

- Hình ảnh và âm thanh chỉ nằm trong bộ nhớ và không gửi qua mạng. Mạng chỉ dùng khi cài thư viện, tải model, khi bạn tự chạy `build-voice` (gửi các câu nhắc mẫu), và khi hỏi bản mới nếu bản cài có đặt `update.url`. Lúc hỏi, app chỉ gửi số phiên bản của nó; tắt được bằng phím `t`. Bài kiểm thử chạy trọn một phiên với mọi kết nối mạng bị chặn, và cấm mã mạng ở các phần khác.
- **Lần mở đầu**, app giải thích sẽ xem gì, lưu gì và chỉ mở camera sau khi bạn đồng ý.
- **MediaPipe được giữ ở 0.10.33.** Khi thử bản 0.10.35 ngày 23/12/2026, thư viện này tự gửi số liệu sử dụng về Google (bốn lượt, mỗi lượt vài trăm byte trở xuống) và không thấy cách tắt. Các bản FocusCam cài trước ngày đó dùng 0.10.35. Bản 0.10.33 không có kết nối nào trong cùng phép thử và cho tọa độ mặt giống hệt.
- **Không có trang cho quản lý, không chạy ẩn, không gửi báo cáo tự động.** Tệp cấu hình của tổ chức không bật được các việc này.
- **AI trên máy** (`ai.provider: local`): ảnh thu nhỏ đi thẳng qua bộ nhớ sang tiến trình AI, không ghi ra đĩa và không ra mạng.
- Câu mô tả và nhãn gợi ý của AI được lưu trong nhật ký SQLite, không kèm ảnh. Khi bật `ai.share_transcript` mà không bật `speech.save_transcripts` thì chỉ lưu nhãn, vì câu mô tả có thể chép lại lời bạn nói. Bản ghi bằng phím `r` chỉ giữ nhãn và độ tin.
- **Ứng dụng đang dùng:** mặc định app xem mỗi giây ứng dụng nào ở phía trước và chỉ lấy **tên**. Không chụp màn hình, không đọc phím gõ hay tiêu đề cửa sổ. Tên chỉ được lưu vào SQLite khi bạn quay lại sau lúc rời đi lâu, và không gửi đi đâu. Mục tiêu bạn gõ chỉ nằm trong bộ nhớ, thoát app là mất.
- Trên đĩa có mốc hiệu chuẩn, nhật ký hành động, điểm và báo cáo trong [thư mục dữ liệu](#dữ-liệu-người-dùng). Bản ghi số đo chỉ có khi bạn bấm `r`.
- **Người khác trong khung:** app chỉ dùng vị trí và cỡ mặt, không nhận dạng khuôn mặt. Nhật ký chỉ lưu có bao nhiêu người khác và trong khoảng thời gian nào. Bản ghi bằng phím `r` lọc họ ra và chỉ lưu số người. Nhưng trước khi app nhận ra họ (thường chưa đến một hai giây đầu, khi người kia vừa vào khung), tọa độ tay hoặc thân của họ, không phải ảnh, có thể nằm trong tệp. Khi app nhầm người khác, hoặc tay, đồ vật của họ, là của bạn thì số đo đó được ghi như của bạn. Các trường hợp dễ nhầm nằm ở [Giới hạn](#giới-hạn).
- Silero VAD chạy trên máy để biết có giọng người hay không, chỉ khi mic bật. Bản ghi bằng phím `r` giữ lại xác suất này, không giữ âm thanh.
- Âm thanh nằm trong bộ đệm khoảng 15 giây, bị xóa khi tắt mic và không có tùy chọn lưu ra đĩa. Văn bản phụ đề chỉ vào SQLite khi tự bật `speech.save_transcripts`; nó có thể chứa lời của người khác trong phòng, hoặc tiếng TV, vì mặc định có giọng là ghi. Đặt `speech.trigger: both` để chỉ ghi khi camera cũng thấy bạn nói.
- Ảnh chỉ được lưu khi tự bật `journal.save_snapshots`. Đó là ảnh cả khung hình, gồm cả người khác nếu có.
- Các tệp này cho biết bạn làm gì và lúc nào. Chúng nằm ngoài thư mục dự án; hãy xem lại trước khi tự chia sẻ.
- Chỉ dùng để tự theo dõi. Người khác có mặt trong khung hình cần biết và đồng ý.

## Giới hạn

- **Ánh sáng:** phòng tối hoặc ngược sáng làm mất mốc khuôn mặt và khiến webcam tự giảm FPS. App ngừng chấm khi mặt tối hơn mức 20 trên 255. Ngưỡng này lấy từ 30 ảnh công khai được làm tối bằng phần mềm, chưa thử trong phòng tối thật.
- **Khẩu trang:** mới thử trên khẩu trang **vẽ giả**. Không báo nhầm trên 45 ảnh không đeo, nhưng chỉ nhận ra từ 38% (đen) đến 69% (trắng) tùy màu, tính trên những mặt app còn thấy. Ngoài ra, 14 đến 29 trong 45 mặt đeo khẩu trang không được thấy là mặt. App bỏ sót thì bấm `k`.
- **Kính, camera lệch:** báo cáo `evaluate` tách riêng được, nhưng chưa có mẫu nào để đo.
- **Góc camera:** cần thấy đầu, hai vai và tay. Camera đặt lệch hoặc quá gần dễ làm sai nhãn đọc, viết, dùng điện thoại.
- **Nhiều người:** app chỉ chấm bạn, và nhận ra bạn bằng vị trí và cỡ mặt chứ không nhận dạng khuôn mặt. Lúc mở app, bấm `c`, hoặc bấm `p` để chạy tiếp, app chọn mặt to và gần giữa khung nhất. Khung màu nằm ở người khác thì ngồi vào giữa khung rồi bấm `c`. Các trường hợp dễ sai:
  - Bạn đi rồi mà ai ngồi đúng chỗ bạn với cỡ mặt tương tự khoảng 3 giây, hoặc ngồi vào khi khung đang trống, sẽ bị tính là bạn.
  - Nơi luôn có người phía sau, hoặc có vật bị nhận là người như áo khoác trên ghế: dòng "N người trong khung" và nhật ký người khác bật suốt. Quay lại mà ngồi lệch quá nửa bề rộng mặt thì có thể phải bấm `c`. Đổi sang ghế khác khi một mình mà ghế cũ còn vật cao tới chỗ đầu bạn thì app có thể không nhận ra bạn, cũng bấm `c`.
  - Bạn đang một mình và quay mặt đi: người đi ngang có thể bị nhận là bạn nếu app không thấy thân bạn, hoặc họ đi sát ngay sau lưng bạn. Nếu sau đó app báo "Chưa thấy bạn" dù bạn đã quay lại, bấm `c`.
  - Tay hai người gần chạm nhau có thể bị lẫn. Có người ngồi sát thì app có thể bỏ sót tay bạn, nhất là lúc chạm mặt. Khi không nhận ra thân người bên cạnh, tay họ có thể bị tính cho bạn.
  - Sách nằm phía người bên cạnh, lúc không thấy mặt và tay họ, có thể ra "Đọc sách".
  - Mặt bạn đang khuất và người bên cạnh đã đi hoặc đổi chỗ: nghiêng về phía chỗ cũ của họ có thể ra "Vắng mặt" đến khi thấy lại mặt bạn. Quay lại mà mặt lệch quá một bề rộng mặt thì bấm `c`.
  - Bạn đã đi mà người bên cạnh khuất mặt và che ghế trống, hoặc có từ ba người: có thể ra "Chưa xác định" thay vì "Vắng mặt".
  - Từ ba người trở lên, app có thể không thấy dáng của bạn vì chỉ nhận tối đa hai dáng.
- **Hình 2D:** app bỏ qua bàn tay xòe giơ trước ống kính, nên úp cả bàn tay lên mặt cũng có thể không tính là chạm mặt; che miệng thì có tính. Ngược lại, nắm tay, tay nghiêng hoặc tay trông nhỏ đi ngang mặt vẫn có thể giống chạm má. Gõ phím có thể giống viết.
- **Độ chính xác: chưa có số liệu đáng tin.** Tới 23/12/2026 mới có 65 giây có nhãn của một người, chính là người dùng để chỉnh ngưỡng. Phần trăm trên nhãn là độ mạnh của dấu hiệu, không phải xác suất đúng.
- **Không phải thiết bị y tế hay an toàn.** Đừng dựa vào cảnh báo buồn ngủ khi lái xe.
- **AI quan sát:** có thể mô tả sai hoặc thấy vật không có thật. Model trên máy cần Mac chip Apple và khoảng 3 GB bộ nhớ khi chạy; máy ít RAM thì đừng bật. Mỗi lần AI trả lời sai định dạng, app hỏi lại một lần, lượt này không tính vào giới hạn mỗi giờ. Phát lại và báo cáo `evaluate` luôn chạy luật một mình, nên có thể khác nhãn lúc chạy thật.
- **Thẻ "Đang làm dở":** chỉ hiện trong cửa sổ FocusCam, bị cửa sổ khác che thì không thấy. "Rời đi" dựa vào nhãn từ camera nên sai theo nhãn. Trong lúc máy ngủ, đồng hồ của app cũng dừng, nên thời gian rời đi bị báo ngắn hơn. Trên Windows, ứng dụng từ Microsoft Store có thể hiện là `ApplicationFrameHost`.
- **Phụ đề mic:** Whisper small có thể nhầm từ, nhất là tên riêng, giọng địa phương và tiếng ồn. Không phân biệt ai đang nói. App bỏ qua micro trong lúc tự đọc câu nhắc, nên câu bạn nói đúng lúc đó cũng bị bỏ. Tên ứng dụng cần cấp quyền là suy đoán, có thể thiếu khi chạy trong tmux.

## Model và phông chữ

Khuôn mặt, tư thế và tay dùng [MediaPipe Tasks](https://ai.google.dev/edge/mediapipe/solutions/guide). Vật thể dùng [YOLO11n của Ultralytics](https://docs.ultralytics.com/models/yolo11/), phát hành theo giấy phép AGPL-3.0. Hãy xem điều khoản này trước khi phân phối lại hoặc dùng cho mục đích thương mại.

Phát hiện giọng người dùng [Silero VAD](https://github.com/snakers4/silero-vad), giấy phép MIT.

Giao diện dùng [Be Vietnam Pro](https://github.com/bettergui/BeVietnamPro), [giấy phép OFL 1.1](assets/fonts/OFL.txt). Hai tệp trong `assets/fonts` đã bỏ phần hinting bằng `fonttools subset --no-hinting` vì phần này làm mỗi lần vẽ chữ chậm khoảng 4 lần; hình chữ và bộ ký tự giữ nguyên. Âm báo `assets/sounds/alert.wav` được tạo riêng cho dự án.

## Giấy phép

Bảng đầy đủ của thư viện, model, phông chữ và giọng đọc nằm trong [LICENSES.md](LICENSES.md).

Mã nguồn phát hành theo [GNU AGPL-3.0](LICENSE). Bạn được dùng, sửa và chia sẻ lại. Bản đã sửa khi phân phối, hoặc cho người khác dùng qua mạng, cũng phải công khai mã nguồn theo cùng giấy phép. Model, phông chữ và giọng đọc ở mục trên giữ giấy phép riêng của chúng.
