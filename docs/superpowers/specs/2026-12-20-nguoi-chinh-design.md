# Bám đúng người chính khi có nhiều người trong khung

Ngày 20/12/2026. Trạng thái: đã duyệt.

## Mục đích

FocusCam chấm độ tập trung của **một** người: người dùng ngồi trước máy. Khi có người khác trong khung, app đang lẫn hai người. Đo trên cảnh mô phỏng: người dùng rời ghế thì app chuyển sang bám người ngồi cạnh, và khi người dùng quay lại vẫn bám người đó. Tay, điện thoại, đồ ăn của người bên cạnh cũng đang tính cho người dùng.

**Cần đạt**

- Luôn bám người dùng, kể cả khi mặt người khác to hơn.
- Người dùng rời ghế thì báo ABSENT, dù người khác còn ngồi đó.
- Tay và đồ vật của người khác không tạo ra HAND_ON_FACE, USING_PHONE, EATING, DRINKING, WRITING hay READING cho người dùng.
- Biết có người bên cạnh trong bao lâu và điểm tập trung lúc đó.

**Không làm**

- Không nhận dạng khuôn mặt (face embedding). Chỉ dùng vị trí và kích thước.
- Không gắn nhãn hành động, không chấm điểm, không lưu số đo của người khác (trừ trường hợp nêu ở mục Tệp ghi, Bước 4).
- Không xác định ai đang nói bằng âm thanh.

**Coi là hỏng**

- Lúc ngồi một mình, nhãn khác với bây giờ. "Bây giờ" là mã đang có trong thư mục làm việc, gồm cả phần sửa cười và uống nước chưa commit. Cần hai bằng chứng: phát lại bốn bản ghi hiện có cho đúng cùng kết quả (chứng minh luật không đổi), và chạy cùng chuỗi ảnh một người qua luồng cũ và mới cho đúng cùng số đo mặt, dáng, tay (chứng minh phần nhận diện không đổi).
- FPS cả app giảm quá 10%.

## Ràng buộc

- Bốn bước, xong mỗi bước dừng cho người dùng kiểm tra.
- Mọi ngưỡng nằm trong `config/default.yaml`, được kiểm tra khi nạp. Clock truyền từ ngoài vào. Docstring tiếng Việt. Ruff, mypy, pytest đều đạt, độ phủ ≥ 80%.
- Không thêm thư viện hay tải thêm model.
- Không lưu ảnh, video, âm thanh.
- Các luật nhận diện hành động giữ nguyên, trừ lý do của TALKING.
- Tệp ghi vẫn đọc được bằng bộ luật cũ trong `baseline/luat_buoc_A.zip`. Bộ đọc cũ bỏ qua khóa lạ ở cấp dòng, nhưng báo lỗi khi `scene` có khóa lạ, `label` có giá trị lạ hoặc `version` lớn hơn 2.
- Phải dùng được ở nơi có người ngồi xa phía sau. Bản ghi `20261220_202442` có 4 hộp `person` ở cả 98 khung: người dùng và ba hộp nhỏ hơn ở hai bên.

## Các cách đã cân nhắc

| | Được | Mất |
| --- | --- | --- |
| 1. Nhận 3 mặt ở mọi khung | Ít code | MediaPipe chỉ làm mượt khi `num_faces = 1`: số đo mắt rung gấp 6 lần cả khi một mình. Có 2 người thì bước nhận mặt tốn 18,1 ms thay vì 8,7 ms |
| **2. Bám riêng một mặt, thỉnh thoảng quét (đã chọn)** | Số đo êm như cũ. 9,6 ms khi một mình, 10,4 ms khi có 2 người | Thêm một bộ nhận mặt. Khung quét tốn khoảng 27 ms. Người mới được phát hiện trễ tối đa khoảng 1/3 giây |
| 3. Cắt vùng quanh người dùng rồi nhận một mặt | Không cần che | Vùng cắt di chuyển làm hỏng bộ bám của MediaPipe, cử động nhanh thì mất mặt |

Người dùng chọn cách 2 vì số liệu trên. Số đo lấy từ mặt vẽ, chưa phải người thật.

## Thiết kế

### Luồng xử lý

```
khung hình ─┬─ SceneDetector ── dáng, tay, vật (chưa lọc) ────────────┐
            │                                                        ├─ lọc theo chủ ─ cảnh CHỈ CỦA NGƯỜI DÙNG ─ luật cũ
            └─ bộ nhận mặt người chính ── mặt người dùng, mặt khác ───┘
```

Việc lọc xảy ra trước bộ luật. Luật hiện tại nhận một cảnh chỉ có người dùng nên không phải sửa, kể cả luật ABSENT.

### Bước 1: người chính (`detectors/primary_person.py`)

Hai phần tách rời:

- **Bộ theo dõi**: logic thuần, nhận danh sách khung mặt và thời gian, không biết MediaPipe. Test được không cần camera.
- **Bộ nhận mặt người chính**: giữ hai Face Landmarker dùng chung tệp model. Bộ bám có `num_faces = 1`, chạy mọi khung. Bộ quét có `num_faces = max_faces`, chạy mỗi `scan_every_n` khung.

**Một khung hình đi qua như sau**

1. Đến lượt quét thì chạy bộ quét trên ảnh gốc. Mặt khớp với người dùng là mặt người dùng, các mặt còn lại là mặt khác.
2. Trong bản sao của ảnh, tô xám vùng các mặt khác, nới thêm `mask_margin` mỗi cạnh. Không tô lên vùng mặt người dùng. Ảnh hiển thị không đổi.
3. Chạy bộ bám trên bản sao đó. Kết quả khớp thì dùng. Không khớp thì xét theo bảng bên dưới, và quét ngay ở khung sau để biết đó là ai. Quét sớm như vậy chỉ một lần giữa hai lượt quét định kỳ, nên lúc người dùng vắng không bị quét liên tục.

**Khớp** nghĩa là: cỡ mặt không lệch quá `max_size_ratio` lần, và IoU với vị trí trước ≥ `min_iou` hoặc tâm cách không quá `max_shift` lần bề rộng mặt. Nhiều mặt cùng khớp thì lấy IoU cao nhất, bằng nhau thì lấy tâm gần nhất. "Vị trí trước" là khung mặt đã qua One Euro Filter, dùng lại `OneEuroFilter` có sẵn. Không có luật nào xét mặt to nhất sau khi đã chọn xong.

**Ghế** là chỗ cuối cùng mà mặt người dùng lệch không quá nửa cỡ mặt trong `behavior.absent_s`; nhích dần thì ghế nhích theo. Cần nhớ riêng vì "vị trí trước" đi theo mặt khi người dùng đi ra hay cúi xuống. Vắng từ `absent_s` trở lên thì đếm lại từ đầu, để quãng vắng không tính là ngồi yên. Bấm `c` hoặc `p` thì quên ghế. Chỉ bộ quét xét ghế, khi cờ "đang có người khác" bật và không mặt nào khớp vị trí trước, bằng đúng luật khớp ở trên.

Ví dụ IoU: khung 200×250 px dịch sang phải 20 px. Phần chung 180×250 = 45.000, phần phủ 55.000, IoU ≈ 0,82 nên là cùng một người. Người ngồi cạnh không chồng lên nên IoU = 0. Trong hai bản ghi thật, IoU giữa hai khung liền nhau thấp nhất là 0,68.

**Chọn người chính** ở lần quét đầu khi mở app, khi bấm `c`, và khi bấm `p` để chạy tiếp, vì cả ba lúc đều có người dùng ngồi trước máy. Chọn mặt có diện tích × (1 − khoảng cách tới giữa khung / nửa đường chéo) lớn nhất. Đang lấy mốc mà mất người chính quá `behavior.absent_s` thì chọn lại và lấy mốc lại từ đầu.

**Đang có người khác** là cờ quyết định cách xử lý ở mọi bước.

- Bật khi có một trong các dấu hiệu: một mặt nữa trong lần quét, một mặt không gắn với dáng người dùng đang thấy, hoặc từ 2 hộp `person` trong hai lượt YOLO liền nhau. Hộp gần trùng hoặc nằm gọn trong hộp của người dùng thì không đếm.
- Tắt khi thấy người dùng mà không còn dấu hiệu nào ở trên, hoặc khi khung trống liên tục ≥ `behavior.absent_s`. Khung trống là không có mặt, dáng, tay hay `person`.

**Rời đi và quay lại**

| Tình huống | Cờ | App làm |
| --- | --- | --- |
| Có mặt khớp với vị trí cũ | bất kỳ | Bám tiếp, giữ mốc hiệu chuẩn |
| Đúng một mặt nhưng không khớp vị trí cũ | tắt | Đó là người dùng, bám ngay như hiện nay. Gồm cả lúc quay đi rồi quay lại lệch chỗ, và lúc khung đã trống rồi có một người vào |
| Mặt khớp với ghế, vừa mất mặt dưới `absent_s` | bật | Đó là người dùng (cúi xuống, với tay), bám ngay. Trừ khi lượt này không nhiều mặt hơn lượt quét trước, vì có thể là người khác vừa đi tới ghế: xét như dòng dưới |
| Mặt khớp với ghế, đã mất mặt lâu hơn | bật | Bám sau khi mọi lượt quét trong `absent_s` đều thấy mặt ở ghế, để không nhận nhầm người đi ngang |
| Chỉ có mặt không khớp cả vị trí cũ lẫn ghế | bật | Không bám. Quá `absent_s` thì ABSENT và hiện "Chưa thấy bạn · ngồi lại chỗ cũ hoặc bấm C" |
| Hai người cùng vào khi khung đang trống | bật | Chỉ nhận mặt khớp vị trí cũ hoặc ghế |
| Mất mặt, thân còn ở chỗ cũ | bất kỳ | Như hiện nay: chưa rõ, hoặc ngủ nếu gục. Không báo vắng |

**Người dùng còn ở đó hay không khi mất mặt.** Cờ tắt thì giữ luật cũ: còn dáng, tay hoặc `person` là còn người. Cờ bật thì chỉ tính dáng và hộp `person` nằm ở chỗ cũ của người dùng, không tính hộp `person` chứa mặt người khác. Dáng không ở chỗ người dùng thì bị bỏ. App cũng nhớ chỗ của từng người khác: thân gần chỗ đó nhất là của họ nếu nó gần chỗ đó hơn chỗ của người dùng, và mỗi chỗ chỉ nhận một thân.

### Bước 2: tay và vật theo chủ

- Khi cờ tắt, dùng đúng bộ nhận hiện tại: 1 dáng, 2 tay. Khi cờ bật, chuyển sang bộ thứ hai: tối đa `max_poses` = 2 dáng và `max_hands` = 4 tay. Nhờ vậy lúc một mình không có gì thay đổi. Lý do: đo trên ảnh tĩnh thêm nhiễu, nhận 2 dáng làm mũi và vai rung gấp khoảng 8 lần (0,0103 so với 0,0012), trong khi ngưỡng ngủ gục chỉ là 0,025. Tăng số tay vì tay người bên cạnh có thể chiếm cả hai chỗ.
- Bước 2 phải đo lại độ rung khi cờ bật. Nếu SLEEPING hoặc STRETCHING nhấp nháy thì lọc dáng người dùng bằng `OneEuroFilter`.
- **Dáng của người dùng** là dáng có mũi gần tâm mặt người dùng nhất, không xa quá một bề rộng mặt. Khi mất mặt, dùng dáng có điểm giữa hai vai gần vị trí cũ nhất, không xa quá một bề rộng vai.
- **Tay** khi cờ tắt: giữ mọi bàn tay như hiện nay. Khi cờ bật:
  1. Cổ tay cách cổ tay trong dáng người dùng không quá `hand_wrist_distance`, và gần hơn mọi cổ tay của người khác: của người dùng.
  2. Gần cổ tay người khác hơn: bỏ.
  3. Không gần cổ tay nào: chỉ giữ khi nằm trong hộp `person` của người dùng và không nằm trong hộp của ai khác.

  Khi đã biết hộp của người dùng, chỉ một bên có cổ tay trong `hand_wrist_distance` mà lòng bàn tay nằm trong hộp của đúng một bên thì hộp quyết định, vì cổ tay của bên kia có thể đang khuất.
- **Vật** khi cờ tắt: giữ nguyên. Khi cờ bật: bỏ vật nằm gần mặt hoặc tay người khác hơn là gần mặt hoặc tay người dùng. Tay gồm cổ tay trong dáng và mọi điểm của bàn tay, vì vật nằm ở ngón tay. Luật này áp dụng cho cả sách, vì luật READING hiện không xét sách ở gần ai.

Trong bản ghi một người, 7–28% số lần thấy tay không có cổ tay nào trong dáng để so. Vì vậy chỉ lọc khi cờ bật, và có luật 3 để người dùng ngồi nơi đông người không bị mất tay của chính mình.

### Bước 3: hiển thị và ghi nhận

```
┌ 2 người trong khung · đang theo dõi bạn ┐
│   ╔═ Nói chuyện · 84% · Focus 71 ═╗      ┌ ─ ─ ─ ┐
│   ║            bạn                ║        xám mờ     (không nhãn)
│   ╚═══════════════════════════════╝      └ ─ ─ ─ ┘
```

- Dòng số người chỉ hiện khi có từ 2 người và đang thấy người dùng. Khi không thấy người dùng mà còn người khác, hiện câu "Chưa thấy bạn" ở trên. Dòng này nhường chỗ cho banner cảnh báo và banner ghi số đo.
- **Số người khác** là số lớn nhất trong ba cách đếm: mặt khác, dáng khác, hộp `person` không phải của người dùng. Nhờ vậy vẫn đếm được người đang quay ngang.
- TALKING khi có người khác: lý do ghi "Đang nói chuyện với người bên cạnh". Chỉ ghi khi lần quét gần nhất thấy **mặt** người khác; người ngồi xa phía sau chỉ thấy thân thì không tính. Đây là suy đoán, vì app không biết người dùng đang họp trực tuyến hay nói với ai.
- **Nhật ký**: thêm bảng `context_events(session_id, context, start_ts, end_ts, others)`, context là `OTHER_PERSON_PRESENT`. Mỗi đoạn liên tục cùng số người là một dòng. Bảng mới nên cơ sở dữ liệu cũ dùng tiếp, không phải chuyển đổi.
- **Báo cáo cuối phiên** thêm một dòng: số phút có người khác, điểm trung bình theo thời gian khi có người và khi một mình. Hai điểm này chỉ tính lúc người dùng có mặt. Phiên không có người khác thì không in dòng này. Phát lại cũng in dòng này.

### Bước 4: kiểm thử và đo

- **Test tự động** bằng bộ nhận diện giả chạy qua cả luồng phân tích, đủ bốn kịch bản: đi ngang, ngồi cạnh, người dùng rời ghế còn người kia ở lại, người kia cầm điện thoại và đồ ăn. Thêm test riêng cho từng mục trong yêu cầu. Viết test trước ở từng bước, bước 4 hoàn thiện phần còn thiếu.
- **Bản ghi thật**: thêm nhãn phím `7` "Vắng mặt" để ghi cảnh rời ghế (trong tệp, ghi `label` là `OTHER` kèm khóa `away: true` ở cấp dòng để bộ đọc cũ vẫn chạy), và thêm bốn kịch bản vào `docs/ghi-kich-ban.md`. Báo cáo đánh giá chấm cả lớp này.
- **Tệp ghi** chỉ thêm **số người khác** ở cấp dòng, `version` vẫn là 2. Cảnh được ghi là cảnh đã lọc người khác. Nhưng trước khi app nhận ra có người thứ hai, tọa độ (không phải ảnh) tay, dáng hoặc hộp người của họ có thể nằm trong tệp. Khi app nhầm người khác, hoặc tay, đồ vật của họ, là của người dùng thì số đo đó được ghi như của người dùng. Nhật ký chỉ có số người khác và khoảng thời gian. Đổi lại, phát lại không thử được luật gán tay mới; phần đó dựa vào test tự động.
- **FPS**: đo trước và sau bằng cùng một kịch bản, cho ba cảnh: một mình, có 2 người, và người dùng đi vắng còn người kia ở lại. Giảm quá 10% thì tăng `scan_every_n` trước, sau đó mới xem đến dáng và tay. Số thật cần người dùng mở bảng hiệu năng (phím `f`) trên máy mình.
- README: cập nhật mục Giới hạn, Quyền riêng tư và bảng cấu hình.

### Cấu hình mới

| Khóa trong `primary_person` | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `max_faces` | 3 | Số mặt tối đa khi quét, gồm cả người dùng; ít nhất 2 |
| `scan_every_n` | 10 | Quét mỗi bao nhiêu khung |
| `min_iou` | 0.3 | Chồng nhau từ mức này là cùng một người |
| `max_shift` | 1.0 | Tâm được lệch tối đa, tính theo bề rộng mặt |
| `max_size_ratio` | 1.6 | Cỡ mặt được lệch tối đa |
| `mask_margin` | 0.25 | Nới vùng che mặt người khác |
| `filter` | như `box_filter` | One Euro Filter cho vị trí và kích thước |
| `max_poses`, `max_hands` | 2, 4 | Bước 2 |
| `hand_wrist_distance` | 0.15 | Bước 2, theo tọa độ chuẩn hóa |

Số giây trước khi báo vắng dùng lại `behavior.absent_s`.

## Giới hạn đã biết, sẽ ghi vào README

- Người dùng đi rồi mà ai ngồi đúng chỗ đó với cỡ mặt tương tự khoảng 3 giây, hoặc ngồi vào khi khung đang trống, sẽ bị tính là người dùng. Đây là hệ quả của việc không nhận dạng khuôn mặt, người dùng đã chọn như vậy.
- Ở nơi luôn có người phía sau, khung không bao giờ trống. Quay lại mà ngồi lệch quá nửa bề rộng mặt thì có thể phải bấm `c`, vì ghế bị kéo theo tối đa chừng đó lúc đi ra. Áo khoác trên ghế bị nhận là người cũng vậy.
- YOLO chạy mỗi 0,5 giây. Người khác vào thế chỗ ngay lúc người dùng vừa quay đi có thể bị nhận nhầm.
- Khi có người bên cạnh, tay người dùng có thể bị bỏ qua lúc dáng không thấy cổ tay và hai người ngồi chồng lên nhau trong hình.
- Từ ba người trở lên, dáng của người dùng có thể không nằm trong hai dáng được nhận.

## Để người làm tự quyết

Tên lớp và hàm, kiểu dữ liệu chứa kết quả thô của dáng và tay trước khi lọc, cách vẽ viền xám, chữ chính xác trong bảng và báo cáo, cách chia test vào tệp, giá trị ngưỡng sau khi đo (ghi lại số đo làm căn cứ).
