# Ghi kịch bản có nhãn để đánh giá

Mỗi kịch bản là một bản ghi 1–2 phút có nhãn thật do bạn bấm. Script đánh giá chạy luật hiện tại trên các bản ghi này rồi so với nhãn của bạn. Tệp chỉ có số đo, **không có ảnh, video hay âm thanh**. Khi mic bật, mỗi khung có thêm một con số: xác suất có giọng người.

## Chuẩn bị

1. Mở ứng dụng: `python3 tasks.py run`. Ngồi đúng chỗ, đúng ánh sáng như khi dùng hằng ngày.
2. Chờ hiện **Đã hiệu chuẩn**. Đổi chỗ ngồi thì bấm `c` để lấy lại mốc.
3. Bấm `d` để bật Không làm phiền, tránh tiếng nhắc chen vào.
4. Bấm `m` để bật mic và **để bật trong mọi kịch bản**, kể cả lúc ăn. Thiếu tín hiệu này thì sau không đánh giá được phần kết hợp âm thanh.
5. Tắt nhạc, video và tránh có người khác nói gần đó. App chỉ biết có giọng người, không biết là giọng của ai. Kịch bản 11 đến 14 là ngoại lệ vì cần người khác trong khung, nhưng vẫn nhờ họ đừng nói.

## Cách ghi một kịch bản

1. Bấm `r` để bắt đầu ghi. Dòng chữ phía trên video nhắc các phím số.
2. Bấm số của nhãn, rồi làm hành động đó. Dòng chữ hiện nhãn kèm **Có giọng** hoặc **Không giọng**; nói thử một câu để chắc mic đang thu. 3 giây đầu sau khi bấm không tính điểm, nên bạn có thời gian rời tay khỏi bàn phím.
3. Nếu dừng hành động giữa chừng, bấm `0`. Khi làm tiếp, bấm lại số cũ.
4. Bấm `r` để kết thúc. Mỗi kịch bản một lần `r`, để báo cáo tách được từng tệp.

| Phím | Nhãn |
| --- | --- |
| `1` | Nói chuyện |
| `2` | Ăn, gồm cả lúc gắp và lúc nhai |
| `3` | Vừa ăn vừa nói |
| `4` | Uống |
| `5` | Chống cằm |
| `6` | Nhai kẹo cao su |
| `0` | Khác, làm việc |
| `7` | Vắng mặt, lúc bạn rời ghế |
| `8` | Dùng điện thoại |
| `9` | Nhắm mắt hoặc ngủ gục |

## Các kịch bản

| # | Kịch bản | Phím | Làm gì |
| --- | --- | --- | --- |
| 1 | Nói, không khua tay | `1` | Nói liên tục như đang họp, hai tay để dưới bàn |
| 2 | Nói, có khua tay | `1` | Vừa nói vừa đưa tay, có lúc tay ngang mặt |
| 3 | Ăn bằng tay | `2` | Bánh mì, trái cây, bánh. Không nói |
| 4 | Ăn bằng thìa hoặc đũa | `2` | Cơm, phở, mì. Ăn với tốc độ thường ngày, không nói |
| 5 | Nhai ngậm miệng | `2` | Miếng to, nhai kỹ 10–30 giây, tay để xuống, môi khép |
| 6 | Vừa ăn vừa nói | `3` | Nói khi trong miệng còn đồ ăn, như đang ăn với bạn |
| 7 | Uống nước | `4`, `0` | Bấm `4` rồi uống vài ngụm, đặt cốc thì bấm `0`. Lặp 5–6 lần, mỗi lần uống trên 5 giây |
| 8 | Chống cằm | `5` | Tay đỡ cằm hoặc má, miệng yên, đổi tay một lần |
| 9 | Làm việc bình thường | `0` | Gõ phím, đọc màn hình. Cần để biết app có báo nhầm khi không có gì |
| 10 | Nhai kẹo cao su (nếu có) | `6` | Vừa nhai vừa nhìn màn hình |
| 11 | Người khác đi ngang sau lưng | `0` | Làm việc bình thường, một người đi ngang qua khung hình |
| 12 | Người khác ngồi cạnh | `0` | Làm việc bình thường, người kia ngồi yên trong khung hình |
| 13 | Bạn rời ghế, người kia ở lại | `0`, `7`, `0` | Bấm `7` ngay trước khi đứng dậy, đi ra 20–30 giây, ngồi lại rồi bấm `0` |
| 14 | Người kia cầm điện thoại hoặc ăn | `0` | Bạn làm việc bình thường, người kia dùng điện thoại hoặc ăn trong khung hình |

Kịch bản 11 đến 14 cần thêm một người. **Xin phép người đó trước khi ghi.** Tệp không lưu ảnh. App lọc người kia ra và chỉ lưu số người khác trong khung (ví dụ `1`). Nhưng trước khi app nhận ra họ (thường chưa đến một hai giây đầu, khi người kia vừa vào khung), tọa độ tay hoặc thân của họ có thể nằm trong tệp. Khi app nhầm người khác, hoặc tay, đồ vật của họ, là của bạn thì số đo đó được ghi như của bạn. Hãy nói đúng điều này với người được quay.

Kịch bản 1 đến 6 quyết định tỉ lệ nhầm Nói ↔ Ăn, nên ưu tiên ghi trước. Bấm nhầm nhãn thì xóa tệp đó rồi ghi lại.

Tệp nằm trong `recordings/` của [thư mục dữ liệu](../README.md#dữ-liệu-người-dùng). Nên đổi tên cho dễ đọc trong báo cáo, ví dụ `noi_khua_tay.jsonl`.

## Chạy đánh giá

```bash
python3 tasks.py evaluate
```

Lệnh này chấm mọi tệp có nhãn và lưu `eval_<ngày>.md` vào `reports/` của thư mục dữ liệu. Chạy lại trong ngày thì thêm số thứ tự, không ghi đè báo cáo cũ.

- **Macro-F1**: trung bình điểm F1 của các lớp có nhãn thật, mỗi lớp nặng như nhau. Khoảng tin cậy 95% tính theo **số người**, không theo số giây; dưới `evaluation.min_people` người thì ghi "chưa đủ dữ liệu".
- **Chưa xác định**: phần thời gian app không kết luận được.
- **Nhầm Nói ↔ Ăn**: số giây nói bị báo Ăn cộng số giây ăn bị báo Nói, chia cho tổng số giây nói và ăn. Mục tiêu dưới 10%. Luôn xem cùng dòng **Nhận ra Nói, nhận ra Ăn**: app bỏ sót hết thì tỉ lệ nhầm cũng là 0%.
- **Vừa ăn vừa nói**: app chưa có nhãn này nên recall đang là 0%. Báo Ăn hoặc Nói ở đoạn này không bị tính là báo nhầm.
- **Có giọng**: phần thời gian nghe thấy giọng người trong từng tệp. Tệp nói nên cao, tệp ăn nên gần 0%; hiện `mic tắt` thì nên ghi lại tệp đó. Luật nhận diện hiện tại chưa dùng số này.
- **Số đo miệng theo nhãn thật**: trung vị và khoảng 10%–90% của từng đặc trưng. Nhai thường đều và chậm (khoảng 1–2,5 nhịp mỗi giây), môi hay khép; nói thì nhịp rối, khẩu hình đổi nhiều. Hiện chỉ để xem số đo nào tách được hai nhãn, luật nhận diện chưa dùng.
- **Vắng mặt** (kịch bản 13): app chờ một lúc rồi mới báo vắng, nên vài giây đầu sau khi bạn đi có thể tính là bỏ sót. Vì vậy hãy đi ra 20–30 giây. Xem cột **Đúng** của dòng Vắng mặt, và bảng nhầm lẫn để biết app báo gì khi bạn đã đi.
- **Kịch bản 11 đến 14**: điểm chỉ cho biết app có nhận nhầm người kia thành bạn hay không. Bạn làm việc (phím `0`) mà app báo Dùng điện thoại hay Ăn thì là đã nhầm tay người kia với tay bạn.
- **Cảnh báo**: báo sai mỗi giờ, bỏ sót và báo muộn, cho ba loại có nhãn thật để so. Cần đoạn làm việc dài (phím `0`) thì số báo sai mỗi giờ mới có nghĩa.
- **Tập kiểm tra và tập chỉnh ngưỡng**: chia theo mã người trong tên tệp. Muốn đo trên nhiều người, làm theo [Thu mẫu 10 người](thu-mau-10-nguoi.md).
- **Luật và AI** (chỉ có khi AI chạy lúc ghi): so luật với AI trên đúng những giây AI đã xem ảnh.
- **Nhai kẹo cao su**: chỉ theo dõi xem có bị báo thành Nói hay không.

## So với mốc

`baseline/moc_buoc_B.json` giữ kết quả ngày 23/12/2026: 1 người, 65 giây có nhãn Uống, macro-F1 35%. Con số này chỉ dùng để biết sửa code có làm tệ đi không, **không phải độ chính xác của app**. Sau khi thu đủ người, lưu mốc mới:

```bash
python3 tasks.py evaluate --save-baseline
```

## Chấm bằng luật cũ

`baseline/luat_buoc_A.zip` là mã nguồn trước khi sửa lỗi nhầm Nói và Ăn. Chấm cùng các bản ghi bằng bản này sẽ ra mốc để so sánh. Giải nén ra thư mục nào cũng được:

```bash
unzip -q baseline/luat_buoc_A.zip -d /tmp/focuscam_moc && .venv/bin/python /tmp/focuscam_moc/scripts/evaluate_activity.py
```

Báo cáo của cả hai bản đều vào `reports/` của thư mục dữ liệu, nên chạy luật cũ trước rồi luật mới để số thứ tự dễ theo dõi.
