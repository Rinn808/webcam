# Cài FocusCam cho nhiều máy

FocusCam để học viên tự theo dõi mình. Không có trang cho quản lý, không có báo cáo gửi về tổ chức, và tệp cấu hình của IT không bật được những thứ đó.

## Máy cần có

| | macOS | Windows |
|---|---|---|
| Phiên bản | 13 trở lên | 10 (1809) trở lên |
| Chip | Apple (M1 trở lên). **Mac Intel không chạy được** vì MediaPipe không còn bản cho Intel | x64 |
| Dung lượng | Khoảng 400 MB | Chưa đo |
| Đã thử | macOS 27, M1 Pro | **Chưa thử trên máy thật** |

Người dùng không cần Python hay Terminal. Các model bắt buộc nằm sẵn trong bộ cài.

## Cài

**macOS, một máy:** mở tệp `.dmg`, kéo FocusCam vào Applications.

**macOS, nhiều máy:** dùng công cụ quản lý máy (MDM) để chép `FocusCam.app` vào `/Applications`. MDM không thể bấm "Cho phép" camera thay người dùng; mỗi người tự trả lời hộp thoại của macOS.

**Windows, một máy:** mở tệp `.exe`. Mặc định cài cho riêng người đó, không cần quyền quản trị.

**Windows, im lặng cho mọi người dùng** (chạy bằng quyền quản trị):

```
FocusCam-0.9.0-windows-x64.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS
```

Mã thoát `0` là xong. Mã `10` là bản mới không tự kiểm tra được; nếu trước đó có bản cũ thì bản cũ đã được khôi phục.

**Thử sau khi cài** (không mở camera): chạy FocusCam với `--self-test`. Mã thoát `0` là đủ model và thư viện.

## Đặt sẵn cấu hình

Sửa [focuscam-mau.yaml](focuscam-mau.yaml), đổi tên thành `focuscam.yaml` rồi chép vào:

- macOS: `/Library/Application Support/FocusCam/`
- Windows: `C:\ProgramData\FocusCam\`

Hãy để thư mục đó chỉ quản trị viên ghi được. Mục không được phép hoặc giá trị sai làm ứng dụng dừng với lỗi `CFG-01`, để lỗi không bị bỏ qua trong im lặng.

IT **không** đổi được: màn hình đồng ý, phím T, việc xóa và tự xóa dữ liệu (chỉ đặt được ngắn hơn 30 ngày), chỗ lưu dữ liệu, việc lưu ảnh hoặc lời nói, trạng thái mic lúc mở, địa chỉ và khóa cập nhật.

## Cập nhật

- Ứng dụng hỏi bản mới lúc mở và chỉ hiện câu hỏi lúc người dùng thoát. Chưa bấm **Cập nhật** thì chưa tải gì.
- Máy chủ nhận được số phiên bản đang dùng. Như mọi kết nối mạng, nó cũng thấy địa chỉ IP.
- Bản kê có chữ ký Ed25519, gói tải về phải khớp SHA-256 trong bản kê. Bản mới phải tự kiểm tra được, không thì máy quay lại bản cũ.
- Tắt cho cả tổ chức: `update: {enabled: false}`. Từng người tắt bằng phím T.
- Máy do IT cài vào thư mục mà người dùng không ghi được thì IT cập nhật bằng cách cài bản mới đè lên.

## Gỡ

- macOS: mở FocusCam, bấm **T**, chọn **Gỡ ứng dụng**. Ứng dụng hỏi có xóa dữ liệu không. Nếu chỉ kéo vào Thùng rác thì dữ liệu vẫn còn ở `~/Library/Application Support/FocusCam`.
- Windows: Settings > Apps. Bộ gỡ hỏi có xóa dữ liệu không.
- Windows, im lặng: `unins000.exe /VERYSILENT` giữ dữ liệu. Thêm `/DELETEDATA` để xóa, nhưng chỉ xóa dữ liệu của tài khoản đang chạy lệnh.

## CẦN TÔI LÀM trước khi phát cho 100 máy

1. **Chứng chỉ Apple.** Đăng ký Apple Developer Program, tạo chứng chỉ "Developer ID Application" và mật khẩu ứng dụng. Thêm vào GitHub, mục Settings > Secrets and variables > Actions: `MACOS_CERTIFICATE_P12_BASE64`, `MACOS_CERTIFICATE_PASSWORD`, `MACOS_SIGN_IDENTITY`, `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD`. Chưa có thì macOS chặn lần mở đầu tiên.
2. **Chứng chỉ ký mã Windows.** Thêm secret `WINDOWS_SIGN_COMMAND`. Chưa có thì SmartScreen cảnh báo.
3. **Khóa cập nhật.** Chạy một lần:

   ```bash
   .venv/bin/python scripts/sign_update.py keygen ~/focuscam-update.key
   ```

   Chép dòng cuối in ra vào `update.public_key`, đặt `update.url` là `https://github.com/<tài khoản>/<kho>/releases/latest/download/update.json`, rồi đưa nội dung tệp khóa vào secret `FOCUSCAM_UPDATE_KEY`. Giữ thêm một bản ở nơi an toàn: mất khóa thì các máy đã cài không tự cập nhật được nữa. Kho phải công khai thì máy người dùng mới tải được.
4. **Chạy thử bộ cài.** Trên GitHub, mở tab Actions, chọn "Bộ cài", bấm Run workflow. Lần chạy này thử cài, cài đè và gỡ trên Windows sạch.
5. **Thử trên máy thật.** Ít nhất một Mac và một máy Windows chưa từng cài FocusCam: mở lần đầu, cho phép camera, học 10 phút, cập nhật, gỡ.
