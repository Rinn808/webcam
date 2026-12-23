# Giấy phép của các thành phần

Kiểm tra ngày 23/12/2026 trên bản macOS, từ thông tin đi kèm gói cài, tệp LICENSE và trang chính thức của từng dự án. Đây là bảng tra cứu, không phải tư vấn pháp lý.

> CẦN TÔI LÀM: nhờ luật sư xem mục "Cần xử lý trước khi bán" trước khi thu tiền hoặc phân phối bản đóng mã nguồn.

## Cần xử lý trước khi bán

| Vấn đề | Vì sao | Cách xử lý |
| --- | --- | --- |
| **YOLO11n (AGPL-3.0)** | Ultralytics nói giấy phép áp dụng cho cả mã lẫn model tạo ra từ mã đó. Dùng trong sản phẩm đóng mã nguồn cần [giấy phép Enterprise](https://www.ultralytics.com/license) | Mua Enterprise, giữ FocusCam mở theo AGPL-3.0, hoặc đổi model. Xem [bảng so sánh](docs/so-sanh-nhan-dien-vat-the.md) |
| **OpenCV bản pip cho macOS kèm x264 và x265 (GPL)** | Gói `opencv-contrib-python` ghi Apache-2.0, nhưng thư viện FFmpeg bên trong được dựng với `--enable-gpl --enable-libx264 --enable-libx265` (đọc trực tiếp từ `libavcodec.61`). Đổi YOLO mà quên phần này thì bản đóng mã nguồn vẫn vướng GPL | Hiện tại hợp lệ vì FocusCam là AGPL-3.0. Muốn đóng mã nguồn thì tự dựng OpenCV không kèm FFmpeg. Bản Windows chưa kiểm tra |
| **Giọng đọc `khanh_vy`** | Tác giả KorvaTTS công bố giọng và model theo Apache-2.0, nhưng model học từ PhoAudiobook, và trang bộ dữ liệu này không ghi giấy phép. Người có giọng gốc đồng ý tới đâu: **chưa rõ** | Hỏi tác giả, hoặc tự thu bằng `scripts/record_voice_pack.py` |

## Model

| Model | Giấy phép mã | Giấy phép trọng số | Nguồn |
| --- | --- | --- | --- |
| YOLO11n (bản ONNX) | AGPL-3.0 | AGPL-3.0 | [Ultralytics](https://github.com/ultralytics/ultralytics/blob/main/LICENSE), [bản ONNX](https://huggingface.co/unileon-robotics/YOLO11-ONNX) |
| MediaPipe Face Landmarker | Apache-2.0 | Apache-2.0 theo trang model của Google trên Hugging Face; tệp app tải từ `storage.googleapis.com` không kèm giấy phép riêng | [mã](https://github.com/google-ai-edge/mediapipe), [model](https://huggingface.co/litert-community/MediaPipe-FaceLandmarker) |
| MediaPipe Pose Landmarker Lite | Apache-2.0 | Như trên | [model](https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Lite) |
| MediaPipe Hand Landmarker | Apache-2.0 | Như trên | [model](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) |
| Silero VAD | MIT | MIT | [snakers4/silero-vad](https://github.com/snakers4/silero-vad/blob/master/LICENSE) |

Cài thêm, mặc định tắt:

| Model | Giấy phép | Nguồn |
| --- | --- | --- |
| Whisper small, bản gốc | Apache-2.0 | [openai/whisper-small](https://huggingface.co/openai/whisper-small) |
| Whisper small cho MLX (Mac) | **Chưa rõ**: trang của bản chuyển đổi không ghi giấy phép | [mlx-community](https://huggingface.co/mlx-community/whisper-small-mlx) |
| Whisper small cho faster-whisper (Windows) | MIT | [Systran](https://huggingface.co/Systran/faster-whisper-small) |
| Qwen3-VL 4B, bản 4-bit | Apache-2.0 | [bản dùng](https://huggingface.co/mlx-community/Qwen3-VL-4B-Instruct-4bit), [bản gốc](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) |

## Phông chữ, âm thanh, giọng đọc

| Thành phần | Giấy phép | Nguồn |
| --- | --- | --- |
| Be Vietnam Pro | OFL-1.1, bản quyền kèm tại `assets/fonts/OFL.txt` | [bettergui/BeVietnamPro](https://github.com/bettergui/BeVietnamPro) |
| `assets/voices/neural`, giọng `khanh_vy` | Apache-2.0 theo tác giả; nguồn dữ liệu học **chưa rõ**, xem trên | [dogenthq/KorvaTTS](https://huggingface.co/dogenthq/KorvaTTS) |
| `assets/sounds/alert.wav` | README ghi là tạo riêng cho dự án; không có hồ sơ nào khác để đối chiếu | trong dự án |
| Giọng hệ thống (`say`, SAPI5) | Theo hệ điều hành, không phân phối kèm | |

## Thư viện của bản lõi

| Thư viện | Phiên bản | Giấy phép | Nguồn |
| --- | --- | --- | --- |
| opencv-contrib-python | 4.11.0.86 | Apache-2.0; bên trong có FFmpeg dựng kiểu GPL, xem trên | [opencv-python](https://github.com/opencv/opencv-python) |
| mediapipe | 0.10.33. **Đừng tự nâng**: từ 0.10.35 thư viện gửi số liệu sử dụng về Google | Apache-2.0 | [mediapipe](https://github.com/google-ai-edge/mediapipe) |
| onnxruntime | 1.22.1 | MIT | [onnxruntime](https://github.com/microsoft/onnxruntime) |
| numpy | 1.26.4 | BSD-3-Clause | [numpy](https://github.com/numpy/numpy) |
| Pillow | 12.2.0 | MIT-CMU | [Pillow](https://github.com/python-pillow/Pillow) |
| PyYAML | 6.0.3 | MIT | [pyyaml](https://github.com/yaml/pyyaml) |
| sounddevice, kèm PortAudio | 0.5.6 | MIT | [sounddevice](https://github.com/spatialaudio/python-sounddevice), [PortAudio](http://www.portaudio.com/license.html) |
| soundfile | 0.14.0 | BSD-3-Clause; kèm **libsndfile LGPL-2.1**: phải để người dùng thay được tệp thư viện này | [soundfile](https://github.com/bastibe/python-soundfile) |
| platformdirs | 4.16.0 | MIT | [platformdirs](https://github.com/tox-dev/platformdirs) |
| cryptography, kèm OpenSSL | 51.0.1 | Apache-2.0 hoặc BSD-3-Clause; OpenSSL Apache-2.0 | [cryptography](https://github.com/pyca/cryptography) |
| certifi | 2026.11.20 | MPL-2.0 | [certifi](https://github.com/certifi/python-certifi) |
| plyer | 2.1.0 | MIT | [plyer](https://github.com/kivy/plyer) |
| pyobjc (core, AVFoundation, Cocoa, CoreAudio, CoreMedia, Quartz), chỉ macOS | 13.1 | MIT | [pyobjc](https://github.com/ronaldoussoren/pyobjc) |
| pyttsx3, chỉ Windows | 2.99 | MPL-2.0 | [pyttsx3](https://github.com/nateshmbhat/pyttsx3) |

Được kéo theo:

| Giấy phép | Thư viện |
| --- | --- |
| Apache-2.0 | absl-py, flatbuffers, tzdata |
| Apache-2.0 hoặc BSD-2-Clause | packaging |
| BSD | contourpy, cycler, kiwisolver, mpmath, protobuf, pycparser, python-dateutil, sympy |
| MIT | coloredlogs, fonttools, humanfriendly, pyparsing, setuptools |
| MIT-0 | cffi |
| PSF | matplotlib (giấy phép kiểu PSF), typing_extensions |

Bộ cài được đóng gói bằng PyInstaller 6.22.0 (GPL-2.0 có ngoại lệ cho phép phân phối app đóng gói theo giấy phép khác) và không kèm matplotlib. Bản Windows dùng Inno Setup, có [giấy phép riêng](https://jrsoftware.org/files/is/license.txt).

Windows kéo thêm `comtypes` (MIT), `pywin32` (PSF) và `pypiwin32` (**chưa rõ**, trang PyPI không ghi).

## Thư viện cài thêm

| Gói | Giấy phép |
| --- | --- |
| mlx-whisper 0.4.3, mlx 0.33.0, tiktoken 0.14.0 | MIT |
| torch 2.16.0 | Apache-2.0 cùng BSD, BSL-1.0, ISC, MIT, Zlib |
| numba 0.68.1, scipy 1.17.1 | BSD |
| huggingface_hub 2.8.0, tokenizers 0.23.3, transformers 5.27.1 | Apache-2.0 |
| faster-whisper 1.2.1, ctranslate2 (Windows) | MIT |
| mlx-vlm 0.8.6 | MIT |
| google-genai 3.12.0 (chỉ khi tạo giọng) | Apache-2.0 |
| python-dotenv 1.2.4 (chỉ khi tạo giọng) | BSD-3-Clause |

Các thư viện nhỏ mà nhóm này kéo theo chưa được liệt kê. Công cụ lập trình (pytest, ruff, mypy) không phân phối kèm app.

## Mã nguồn FocusCam

[GNU AGPL-3.0](LICENSE).
