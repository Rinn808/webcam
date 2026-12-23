# So sánh bộ nhận diện vật thể thay YOLO11n

Đo ngày 23/12/2026 trên MacBook chip M1 Pro. **Chưa đổi model trong app và chưa đổi file LICENSE. CẦN TÔI LÀM: chọn một dòng.**

## Kết quả

AP50 càng cao càng tốt. Tốc độ là trung vị cho một ảnh 1280×720, gồm cả chuẩn bị ảnh và lọc kết quả.

| Model | Mã / trọng số | Điện thoại | Cốc | Sách | GPU Mac (CoreML) | Chỉ CPU | Tệp |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **YOLO11n (đang dùng)** | AGPL-3.0 / AGPL-3.0 | 0,37 | 0,42 | 0,14 | 12 ms | 26 ms | 11 MB |
| YOLOX-Nano | Apache-2.0 / xem dưới | 0,29 | 0,30 | 0,06 | 14 ms | 19 ms | 3,7 MB |
| **YOLOX-Tiny** | Apache-2.0 / xem dưới | 0,39 | 0,41 | 0,14 | 22 ms | 50 ms | 20 MB |
| YOLOX-S | Apache-2.0 / xem dưới | 0,55 | 0,61 | 0,20 | 67 ms | 180 ms | 36 MB |
| EfficientDet-Lite0 (MediaPipe) | Apache-2.0 / Apache-2.0 | 0,28 | 0,22 | 0,05 | — | 43 ms | 14 MB |
| EfficientDet-Lite2 (MediaPipe) | Apache-2.0 / Apache-2.0 | 0,42 | 0,37 | 0,11 | — | 129 ms | 23 MB |
| **RF-DETR Nano** | Apache-2.0 / Apache-2.0 | 0,61 | 0,66 | 0,26 | 55 ms | 208 ms | 108 MB |
| RT-DETRv2 R18 | Apache-2.0 / Apache-2.0 | 0,60 | 0,65 | 0,22 | 85 ms | 401 ms | 81 MB |

Tỉ lệ tìm thấy khi giữ độ đúng 80%:

| Model | Điện thoại | Cốc | Sách |
| --- | --- | --- | --- |
| YOLO11n | 29% | 27% | 0% |
| YOLOX-Nano | 23% | 11% | 0% |
| YOLOX-Tiny | 33% | 24% | 2% |
| YOLOX-S | 46% | 41% | 5% |
| EfficientDet-Lite0 | 21% | 5% | 0% |
| EfficientDet-Lite2 | 32% | 15% | 2% |
| RF-DETR Nano | 54% | 53% | 11% |
| RT-DETRv2 R18 | 46% | 50% | 3% |

## Nên chọn gì

- **YOLOX-Tiny** nếu muốn đổi ít rủi ro nhất: điểm ngang YOLO11n, chạy được trên máy Windows không có GPU. App chạy nhận diện vật thể 2 lần mỗi giây nên 50 ms vẫn thoải mái.
- **RF-DETR Nano** nếu cần nhận điện thoại tốt hơn hẳn và chấp nhận tệp 108 MB. Trên máy chỉ có CPU, 208 ms cho mỗi lần chạy là nặng. Có bản 54 MB và 29 MB nhưng chưa đo.
- Không model nào nhận sách tốt trên bộ ảnh này. Đổi model không cứu được nhãn Đọc sách.

## Giấy phép

- **YOLOX**: [LICENSE](https://github.com/Megvii-BaseDetection/YOLOX/blob/main/LICENSE) của kho là Apache-2.0 và trọng số nằm ở mục phát hành của chính kho đó, nhưng không có câu nào nói riêng về trọng số. Muốn chắc chắn thì hỏi tác giả.
- **RF-DETR Nano**: trang [trọng số](https://huggingface.co/Roboflow/rf-detr-nano) ghi Apache-2.0. [Bản của Google](https://huggingface.co/litert-community/MediaPipe-ObjectDetector-RFDETR-Nano) cũng ghi mã và trọng số Apache-2.0, dựa trên DINOv2 (Apache-2.0). Bản đã đo là [bản ONNX](https://huggingface.co/onnx-community/rfdetr_nano-ONNX).
- **RT-DETRv2**: [mã](https://github.com/lyuwenyu/RT-DETR/blob/main/LICENSE) và [trọng số](https://huggingface.co/PekingU/rtdetr_v2_r18vd) đều Apache-2.0.
- **EfficientDet**: [trang model của Google](https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0) ghi Apache-2.0.
- Tất cả đều học từ bộ ảnh COCO, gồm ảnh Flickr có nhiều loại giấy phép. Việc đó ảnh hưởng gì tới trọng số thì hỏi luật sư.
- Đổi YOLO chưa đủ để đóng mã nguồn, xem mục OpenCV trong [LICENSES.md](../LICENSES.md).

## Cách đo và giới hạn

- Lúc đo, một phiên FocusCam cùng AI trên máy vẫn đang chạy. Số ms vì vậy có thể hơi cao hơn thực tế; mọi model chịu cùng điều kiện nên thứ hạng vẫn dùng được.
- 284 ảnh COCO val2017 nằm ngang, có người và có ít nhất một trong ba vật, cắt giữa theo tỉ lệ 16:9: 141 điện thoại, 379 cốc, 261 sách. Mọi model xem cùng ảnh. Không model nào được học từ các ảnh này.
- Mỗi model dùng cỡ ảnh vào của nó; YOLO11n dùng 512×320 như trong app. Khớp khi IoU từ 0,5.
- **Đây không phải ảnh webcam người học online.** Vật trong COCO thường nhỏ và xa hơn. Thứ hạng đáng tin hơn con số tuyệt đối. Bộ cài MediaPipe chỉ đo CPU.
- Chưa đo trên Windows, và chưa chạy app thật với model nào ngoài YOLO11n. Sau khi bạn chọn, cần chỉnh lại ngưỡng `object_confidence` rồi so macro-F1 và FPS với mốc.
