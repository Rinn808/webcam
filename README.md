# FocusCam

FocusCam dùng webcam của máy Mac hoặc Windows để ước lượng bạn đang làm gì (15 hành động), chấm điểm tập trung theo thời gian thực và nhắc khi bạn xao nhãng quá lâu. Toàn bộ hình ảnh được xử lý trên máy. Mặc định không lưu ảnh, video hay âm thanh.

<!-- Chèn GIF demo: đặt tệp ở docs/demo.gif rồi bỏ dấu chú thích ở dòng dưới. -->
<!-- ![FocusCam nhận ra người dùng cầm điện thoại](docs/demo.gif) -->

## Tính năng chính

- **15 hành động, 4 mức tập trung.** Ví dụ làm việc, đọc, viết (xanh); dùng điện thoại, nói chuyện (vàng); ngáp, buồn ngủ (đỏ); vắng mặt (xám). Mỗi nhãn có lý do và độ mạnh của dấu hiệu.
- **Mốc cá nhân.** Nhìn thẳng 5 giây đầu phiên để lấy góc đầu, độ mở mắt và miệng của riêng bạn.
- **Điểm tập trung 0–100**, số lần chớp mắt, PERCLOS (tỉ lệ thời gian nhắm mắt) và lịch sử màu 60 giây.
- **Nhắc nhở leo thang**: banner, thông báo của hệ điều hành, âm thanh, giọng đọc tiếng Việt. Có hoãn, Không làm phiền và giờ yên lặng.
- **Nhật ký SQLite, báo cáo cuối phiên và CSV.** Nếu có người khác bên cạnh, báo cáo thêm một dòng: bao lâu, điểm lúc có người và lúc một mình.
- **Phụ đề lời nói** bằng Whisper trên máy, hoặc đọc khẩu hình một bộ từ cố định khi mic tắt.
- **Tự giãn nhịp nhận diện** khi máy chậm, kèm bảng đo từng giai đoạn.
- **Ghi và phát lại số đo** để gỡ lỗi luật mà không cần camera.

## Cài mới

Mọi việc chạy qua `tasks.py`, giống nhau trên hai hệ điều hành. `install` tạo `.venv`, cài thư viện, tải 4 model nhận diện và Whisper (480 MB).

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
| Microphone | Chỉ hỏi khi bấm `m` lần đầu. Nếu đã từ chối: **System Settings → Privacy & Security → Microphone**, bật cho Terminal hoặc VS Code rồi mở lại ứng dụng đó. |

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
# Đọc môi. Nếu card không hỗ trợ cu132, lấy lệnh đúng ở pytorch.org/get-started/locally
.venv\Scripts\python -m pip install torch==2.16.0 --index-url https://download.pytorch.org/whl/cu132
# YOLO
.venv\Scripts\python -m pip uninstall -y onnxruntime
.venv\Scripts\python -m pip install onnxruntime-gpu==1.22.0
```

ONNX Runtime và faster-whisper còn cần thư viện CUDA và cuDNN của NVIDIA. Thiếu thì ONNX Runtime ghi cảnh báo và dùng CPU; nếu Whisper báo lỗi thiếu DLL, cài theo [hướng dẫn của faster-whisper](https://github.com/SYSTRAN/faster-whisper#gpu).

**Lưu ý**

- **Chip ARM (Snapdragon):** chưa cài được. MediaPipe đã có bản ARM nhưng các thư viện khác được khóa phiên bản, ví dụ NumPy 1.26, thì chưa.
- **Webcam mở chậm:** đặt `platform.camera: dshow` trong [config/default.yaml](config/default.yaml).
- **Màn hình scaling 125%/150%:** cửa sổ tự vẽ đúng tỉ lệ nên chữ không bị mờ, và tự thu lại cho vừa màn hình. Muốn cỡ khác, đặt `preview.scale`, ví dụ `1.25`. Các cửa sổ thu giọng và ghi mẫu môi chưa có phần này nên có thể hơi mờ.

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
| `0`–`7` | Khi đang ghi: gắn nhãn thật để [đánh giá nhận diện](docs/ghi-kich-ban.md) |
| `m` | Bật hoặc tắt micro. Trạng thái luôn hiện cạnh tên ứng dụng |
| `q` | Thoát và in báo cáo |

### Ghi và phát lại

Phím `r` ghi các con số đo được ở mỗi khung (góc đầu, độ mở mắt, tọa độ vai, tay, vật thể, số người khác) vào `recordings/*.jsonl` trong [thư mục dữ liệu](#dữ-liệu-người-dùng). Tệp **không chứa ảnh hay video**, khoảng 4 MB mỗi phút.

```bash
python3 tasks.py replay          # Tệp mẫu trong tests/samples
python3 tasks.py replay "$HOME/Library/Application Support/FocusCam/recordings/TÊN_TỆP.jsonl"
```

Phát lại tính lại nhãn và điểm bằng luật hiện tại. Vì vậy có thể sửa ngưỡng trong YAML rồi phát lại cùng một tệp để so sánh. Chế độ này không chạy cảnh báo và không ghi vào nhật ký. Khi mic bật, mỗi dòng có thêm xác suất có giọng người (một con số, không phải âm thanh).

Để đo độ chính xác, ghi các đoạn có nhãn theo [hướng dẫn](docs/ghi-kich-ban.md) rồi chạy `python3 tasks.py evaluate`.

### Phụ đề lời nói

Ứng dụng tự chọn nguồn và ghi nhãn ở cạnh dưới video. Phụ đề tự ẩn sau 6 giây.

| Nhãn | Khi nào | Nhận được gì |
| --- | --- | --- |
| `[mic] …` | Mic bật và nghe rõ tiếng khi bạn đang nói | Câu tự do |
| `[môi 87%] …` | Mic tắt, nói không thành tiếng hoặc phòng quá ồn | Chỉ các từ trong [config/lip_vocab.yaml](config/lip_vocab.yaml) mà bạn đã ghi mẫu |

Micro mặc định tắt. Muốn bật ngay khi mở ứng dụng, đặt `speech.mic_on_start: true`.

**Dạy máy đọc môi của bạn:**

```bash
python3 tasks.py record-lips   # Đếm 3-2-1 rồi nói từng từ, 5 mẫu mỗi từ, khoảng 6 phút
python3 tasks.py run           # Mic tắt, nói một từ rồi dừng nửa giây
python3 tasks.py train-lips    # Tùy chọn: in độ chính xác, ma trận nhầm lẫn và train mạng GRU
```

- Có thể nghỉ giữa chừng, lần chạy sau ghi tiếp phần còn thiếu. Muốn ghi lại một mẫu, xóa tệp tương ứng trong `lips` ở [thư mục dữ liệu](#dữ-liệu-người-dùng) rồi chạy lại.
- Ngoài các từ, máy hỏi thêm hai lớp để biết khi nào nên im lặng: `_khac` (từ ngoài danh sách) và `_im_lang` (cười, mím môi).
- `template` so với từng mẫu bằng DTW và dùng được ngay với 3–5 mẫu. `neural` nên có khoảng 20 mẫu mỗi từ; chọn bằng `speech.lips.reader`.
- Đổi `camera.mirror` hoặc người dùng thì cần ghi lại mẫu.
- Điều khiển bằng khẩu hình, ví dụ "dừng" để tạm dừng, nằm trong [config/lip_commands.yaml](config/lip_commands.yaml) và mặc định tắt.

**Đổi model giọng nói:** sửa `repo`, `revision` và `path` trong `speech.models`, rồi chạy `.venv/bin/python download_model.py`. Trên Mac, model phải ở định dạng MLX; PhoWhisper cần được chuyển đổi trước. `mlx-community/whisper-large-v3-turbo` (1,6 GB) là lựa chọn lớn hơn. Windows dùng `faster-whisper`, cần model định dạng CTranslate2; mặc định là `Systran/faster-whisper-small`.

### Giọng nói

Câu nhắc nằm trong `config/voice_lines.yaml`. Ứng dụng chỉ phát tệp có sẵn trong
`assets/voices`, theo thứ tự: giọng người thật (`human`), giọng Gemini (`gemini`),
giọng đi kèm (`neural`), rồi giọng hệ thống khi thiếu câu. Không có API key thì ứng
dụng vẫn nói bằng gói đi kèm.

Tạo giọng Gemini (cần mạng, chỉ lúc tạo gói):

1. Cài thư viện: `.venv/bin/python -m pip install -r requirements-voice.txt`
2. Lấy key tại [Google AI Studio](https://aistudio.google.com/apikey), chép
   `.env.example` thành `.env` rồi dán key vào. `.env` không được đưa vào Git.
3. Nghe thử 8 giọng: `python3 tasks.py build-voice --engine gemini --preview`, rồi mở
   các tệp trong `voice_preview/`.
4. Ghi tên giọng vào `engines.gemini.voice` trong [config/voice.yaml](config/voice.yaml).
5. Tạo gói: `python3 tasks.py build-voice`. Chỉ câu đổi lời, style, giọng hoặc model
   mới được gọi API lại. Bị giới hạn tốc độ thì tự chờ rồi thử lại; dừng giữa chừng thì
   lần sau chạy tiếp.

Lời câu nhắc được gửi tới Google, không có hình ảnh hay âm thanh từ máy bạn.

Cách khác:

- Thu giọng thật: `python3 tasks.py record-voice`. Bấm phím cách để thu và dừng, `Enter` để lưu. Chỉ thu giọng của
  bạn hoặc người đã đồng ý. Gói này không được đưa vào Git.
- So sánh các engine: `python3 tasks.py build-voice --compare`. Câu mẫu được gửi tới
  Google (`gemini`) và Microsoft (`edge`).
- Tạo gói không cần mạng: `python3 tasks.py build-voice --engine korva`.

| Engine | Chạy ở đâu | License |
| --- | --- | --- |
| Gemini 3.8 Flash TTS (mặc định) | Cần mạng và API key | [Điều khoản Gemini API](https://ai.google.dev/gemini-api/terms) |
| KorvaTTS (gói đi kèm, giọng `khanh_vy`) | Trên máy | Apache-2.0; dữ liệu huấn luyện PhoAudiobook có điều kiện truy cập riêng |
| VieNeu-TTS v3 Turbo | Trên máy | Apache-2.0 |
| edge-tts | Cần mạng | LGPL-3.0; giọng thuộc Microsoft |

Trang của KorvaTTS và VieNeu-TTS không nêu ai đã thu các giọng có sẵn. Hãy kiểm tra
lại trước khi phát hành gói giọng ra công chúng.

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
| `speech` | Micro, ngưỡng âm lượng, model Whisper, `save_transcripts` mặc định `false`, phát hiện giọng người (`vad`), đọc môi |
| [config/voice.yaml](config/voice.yaml) | Thứ tự các gói giọng, engine, giọng và phong cách đọc |

Luật nhắc, tên giọng hệ thống và giờ yên lặng nằm trong [config/alerts.yaml](config/alerts.yaml); câu nhắc nằm trong [config/voice_lines.yaml](config/voice_lines.yaml).

### Dữ liệu người dùng

| Hệ điều hành | Thư mục |
| --- | --- |
| macOS | `~/Library/Application Support/FocusCam` |
| Windows | `%LOCALAPPDATA%\FocusCam` |

Trong đó có `focuscam.sqlite`, `calibration.json`, `reports/`, `recordings/` và `lips/`. Lần chạy đầu, dữ liệu cũ ở `data/` và `reports/` của dự án được **chép** sang đây. Bản gốc không bị xóa; hãy tự xóa khi đã kiểm tra bản mới.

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
    SCORE --> UI["ui<br/>cửa sổ, luồng chính"]
    SCORE --> STORE
    ACT --> UI
    ALERT --> UI
    MIC["Micro<br/>bộ đệm trong RAM"] --> SP["speech<br/>cắt câu, chọn mic hay môi"]
    ACT --> SP
    DET --> LIP["lipread<br/>đặc trưng môi"] --> SP
    SP <--> PROC["Tiến trình riêng<br/>Whisper, bộ đọc môi"]
    SP --> UI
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
| `speech`, `lipread` | Phụ đề từ micro hoặc khẩu hình; model chạy ở tiến trình riêng |
| `voice` | Câu nhắc, gói giọng tạo sẵn và hàng đợi đọc |
| `utils` | Đo hiệu năng, gợi ý profile, tự giãn nhịp, One Euro Filter |

Mọi khoảng thời gian tính bằng giây, không bằng số khung, nên luật cho kết quả gần như nhau ở 15 hay 30 FPS. Công thức và từng luật được giải thích trong [hướng dẫn chi tiết](docs/huong-dan-chi-tiet.md).

### Tầng nền tảng

Mọi khác biệt giữa macOS và Windows nằm trong [src/focuscam/platform](src/focuscam/platform). [factory.py](src/focuscam/platform/factory.py) là nơi duy nhất xem `sys.platform`; phần còn lại chỉ biết giao diện chung.

| Việc | macOS | Windows |
| --- | --- | --- |
| Camera | AVFoundation | MSMF, rồi DirectShow; định dạng MJPG |
| Thông báo | `osascript`, dự phòng plyer | toast qua PowerShell, dự phòng plyer |
| Âm thanh | sounddevice + soundfile | sounddevice + soundfile |
| Giọng dự phòng | `say` | pyttsx3 (SAPI5) |
| YOLO | CoreML | CUDA hoặc OpenVINO nếu bản ONNX Runtime đã cài có hỗ trợ, còn lại CPU |
| PyTorch (đọc môi) | MPS | CUDA, còn lại CPU |
| Whisper | mlx-whisper | faster-whisper: `float16` trên NVIDIA, `int8` trên CPU |

Phần Windows mới được kiểm tra bằng giả lập trên Mac, **chưa chạy trên máy Windows thật**.

## Hiệu năng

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

- Hình ảnh và âm thanh chỉ nằm trong bộ nhớ và không gửi qua mạng. Mạng chỉ dùng khi cài thư viện và tải model.
- Trên đĩa có mốc hiệu chuẩn, nhật ký hành động, điểm và báo cáo trong [thư mục dữ liệu](#dữ-liệu-người-dùng). Bản ghi số đo chỉ có khi bạn bấm `r`.
- **Người khác trong khung:** app chỉ dùng vị trí và cỡ mặt, không nhận dạng khuôn mặt. Nhật ký chỉ lưu có bao nhiêu người khác và trong khoảng thời gian nào. Bản ghi bằng phím `r` lọc họ ra và chỉ lưu số người. Nhưng trước khi app nhận ra họ (thường chưa đến một hai giây đầu, khi người kia vừa vào khung), tọa độ tay hoặc thân của họ, không phải ảnh, có thể nằm trong tệp. Khi app nhầm người khác, hoặc tay, đồ vật của họ, là của bạn thì số đo đó được ghi như của bạn. Các trường hợp dễ nhầm nằm ở [Giới hạn](#giới-hạn).
- Silero VAD chạy trên máy để biết có giọng người hay không, chỉ khi mic bật. Bản ghi bằng phím `r` giữ lại xác suất này, không giữ âm thanh.
- Âm thanh nằm trong bộ đệm khoảng 15 giây, bị xóa khi tắt mic và không có tùy chọn lưu ra đĩa. Văn bản phụ đề chỉ vào SQLite khi tự bật `speech.save_transcripts`; nó có thể chứa lời của người khác trong phòng.
- Mẫu môi trong `lips` là các con số, không có ảnh hay âm thanh.
- Ảnh chỉ được lưu khi tự bật `journal.save_snapshots`. Đó là ảnh cả khung hình, gồm cả người khác nếu có.
- Các tệp này cho biết bạn làm gì và lúc nào. Chúng nằm ngoài thư mục dự án; hãy xem lại trước khi tự chia sẻ.
- Chỉ dùng để tự theo dõi. Người khác có mặt trong khung hình cần biết và đồng ý.

## Giới hạn

- **Ánh sáng:** phòng tối hoặc ngược sáng làm mất mốc khuôn mặt và khiến webcam tự giảm FPS.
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
- **Hình 2D:** app bỏ qua bàn tay xòe giơ trước ống kính, nên úp cả bàn tay lên mặt hoặc che miệng cũng có thể không tính là chạm mặt. Ngược lại, nắm tay hoặc tay nghiêng đi ngang mặt vẫn có thể giống chạm má. Gõ phím có thể giống viết.
- **Độ chính xác:** chưa được kiểm định trên tập video có gán nhãn. Phần trăm trên nhãn là độ mạnh của dấu hiệu, không phải xác suất đúng.
- **Không phải thiết bị y tế hay an toàn.** Đừng dựa vào cảnh báo buồn ngủ khi lái xe.
- **Đọc môi:** chỉ nhận bộ từ cố định bạn đã ghi, không đọc câu tự do. Từ chỉ khác thanh điệu hoặc khác p/b/m (ba, má, bà) trông giống nhau. Quay đầu, râu, khẩu trang hoặc đổi góc camera làm giảm độ chính xác. Hiện mới thử với môi mô phỏng.
- **Phụ đề mic:** Whisper small có thể nhầm từ, nhất là tên riêng, giọng địa phương và tiếng ồn. Từ quá ngắn dễ bị bỏ vì nhãn Nói chuyện cần khoảng một giây để bật. Không phân biệt ai đang nói.

## Model và phông chữ

Khuôn mặt, tư thế và tay dùng [MediaPipe Tasks](https://ai.google.dev/edge/mediapipe/solutions/guide). Vật thể dùng [YOLO11n của Ultralytics](https://docs.ultralytics.com/models/yolo11/), phát hành theo giấy phép AGPL-3.0. Hãy xem điều khoản này trước khi phân phối lại hoặc dùng cho mục đích thương mại.

Phát hiện giọng người dùng [Silero VAD](https://github.com/snakers4/silero-vad), giấy phép MIT.

Giao diện dùng [Be Vietnam Pro](https://github.com/bettergui/BeVietnamPro), [giấy phép OFL 1.1](assets/fonts/OFL.txt). Hai tệp trong `assets/fonts` đã bỏ phần hinting bằng `fonttools subset --no-hinting` vì phần này làm mỗi lần vẽ chữ chậm khoảng 4 lần; hình chữ và bộ ký tự giữ nguyên. Âm báo `assets/sounds/alert.wav` được tạo riêng cho dự án.

## Giấy phép

Mã nguồn phát hành theo [GNU AGPL-3.0](LICENSE). Bạn được dùng, sửa và chia sẻ lại. Bản đã sửa khi phân phối, hoặc cho người khác dùng qua mạng, cũng phải công khai mã nguồn theo cùng giấy phép. Model, phông chữ và giọng đọc ở mục trên giữ giấy phép riêng của chúng.
