# Thu mẫu 10 người

Mục đích: biết FocusCam đúng bao nhiêu **trên người mới**. Chỉ lưu số đo, không lưu video, ảnh hay âm thanh. Dùng mã thay cho tên.

## Trước khi thu

1. In [phiếu đồng ý](phieu-dong-y-thu-mau.md), điền chỗ trống, cho từng người đọc và ký. Cất phiếu riêng, không để chung với tệp số đo.
2. Phát mã `P01` đến `P10`. Bảng "mã là ai" chỉ nằm trên giấy, cùng chỗ với phiếu.
3. **Chia nhóm trước khi xem kết quả:** 3 người để chỉnh ngưỡng, 7 người để kiểm tra. Bốc thăm, ghi mã nhóm chỉnh vào `evaluation.tuning_people` trong [config/default.yaml](../config/default.yaml), ví dụ `[P02, P05, P09]`. Người đã dùng để chỉnh thì không bao giờ chuyển sang nhóm kiểm tra.
4. Chọn người đa dạng: có và không đeo kính, tóc và màu da khác nhau, nam và nữ. Mỗi điều kiện khó (kính, khẩu trang, phòng tối, ngược sáng, camera lệch) cần ít nhất 5 người thì báo cáo mới tính khoảng tin cậy.

## Kịch bản một người, khoảng 40 phút

Cách bấm phím và ghi nhãn: xem [Ghi kịch bản có nhãn](ghi-kich-ban.md). Mỗi dòng là một lần bấm `r`. **Người thu bấm phím nhãn**, người tham gia chỉ làm hành động; như vậy tay họ không phải với bàn phím.

| Phần | Phím | Thời gian | Làm gì |
| --- | --- | --- | --- |
| 1 | `0` | 10 phút | Học hoặc làm việc thật, không diễn. Đây là phần đo báo sai mỗi giờ nên đừng rút ngắn |
| 2 | `1` | 2 phút | Nói liên tục như đang họp |
| 3 | `2` | 3 phút | Ăn thật, không nói |
| 4 | `3` | 1 phút | Vừa ăn vừa nói |
| 5 | `4`, `0` | 2 phút | Bấm `4` đúng lúc uống, đặt cốc thì bấm `0`; lặp 5–6 lần |
| 6 | `5` | 1 phút | Chống cằm |
| 7 | `8`, `0` | 3 phút | Bấm `8` rồi cầm điện thoại lướt 60 giây, đặt xuống thì bấm `0`; làm 2 lần |
| 8 | `9`, `0` | 2 phút | Bấm `9` rồi nhắm mắt, gục đầu 30 giây; làm 2 lần, nghỉ ở giữa |
| 9 | `7`, `0` | 1 phút | Bấm `7` rồi rời ghế 30 giây, quay lại thì bấm `0` |
| 10 | như trên | 10 phút | Làm lại phần 1, 2, 5, 7 (mỗi phần 2 phút) trong **một** điều kiện khó được giao |

Ngoài phần điều kiện khó, ngồi nơi đủ sáng, mặt nhìn thẳng camera.

## Đặt tên tệp

Tệp nằm trong `recordings/` của [thư mục dữ liệu](../README.md#dữ-liệu-người-dùng). Thêm mã người và điều kiện vào **đầu** tên, giữ phần ngày giờ:

`P03_kinh_20261228_101500.jsonl`

| Từ trong tên | Điều kiện |
| --- | --- |
| `kinh` | Đeo kính |
| `khautrang` | Đeo khẩu trang |
| `toi` | Phòng tối |
| `nguocsang` | Cửa sổ hoặc đèn mạnh phía sau lưng |
| `lech` | Camera đặt lệch bên, quá cao hoặc quá thấp |

Có hai điều kiện thì viết cả hai: `P03_kinh_toi_…`. Tệp không có mã người bị xếp vào nhóm chỉnh ngưỡng, không được tính vào kết quả kiểm tra.

## Sau khi thu

**Chuyển tệp ra khỏi `recordings/` ngay trong ngày.** FocusCam tự xóa bản ghi cũ hơn 30 ngày (`privacy.keep_days`).

1. Mở thử một tệp bằng trình soạn văn bản: chỉ có số và tên trường. Thấy tên người thì đổi lại.
2. Chuyển tệp bằng USB hoặc kênh có mã hóa, không gửi qua nhóm chat. Xóa bản trên máy đã thu.
3. Chạy `python3 tasks.py evaluate`. Dưới 5 người, báo cáo ghi "chưa đủ dữ liệu".
4. Chỉ chỉnh ngưỡng dựa trên nhóm chỉnh. Mỗi lần nhìn điểm nhóm kiểm tra rồi quay lại sửa ngưỡng thì nhóm đó mất dần giá trị; muốn sửa nhiều vòng thì phải thu thêm người mới.
5. Ai yêu cầu xóa thì xóa mọi tệp mang mã đó rồi chạy lại đánh giá.

**Kết quả 7 người vẫn là ít.** Nó đủ để thấy lỗi lớn, chưa đủ để quảng cáo một con số chính xác.
