"""Câu chữ cho người dùng khi ánh sáng, góc quay hoặc khẩu trang làm khó phép đo."""

from ..activity.states import Activity
from ..analysis import AnalysisResult
from ..conditions import DARK

DARK_NOTICE = f"{DARK}. Đang tạm ngừng chấm điểm và cảnh báo."
MASK_NOTICE = "Đang đeo khẩu trang: không nhận nói, ăn, ngáp. Nhận sai thì bấm K."
LOST_NOTICE = "Không thấy rõ mặt. Hãy kiểm tra ánh sáng và góc camera."


def setup_text(result: AnalysisResult) -> str:
    """Việc cần sửa trước khi lấy mốc, quan trọng nhất trước."""
    seen = result.conditions
    if seen.dark:
        return f"{DARK}: phòng quá tối, hãy bật thêm đèn"
    if not result.face_present:
        return "Chưa thấy mặt, hãy ngồi vào giữa khung hình"
    if result.features is None:
        return "Chưa thấy rõ mặt, hãy ngồi gần camera hơn"
    if not result.facing:
        return "Mặt đang lệch, hãy nhìn thẳng hoặc xoay lại camera"
    if seen.backlit:
        return "Ngược sáng, nên quay lưng khỏi cửa sổ. Vẫn đang lấy mốc"
    if seen.masked:
        return "Nên tháo khẩu trang khi lấy mốc. Vẫn đang lấy mốc"
    return "Nhìn thẳng vào màn hình"


def notice(result: AnalysisResult) -> str | None:
    """Phần nào đang tắt và vì sao; None khi mọi thứ bình thường."""
    if result.baseline is None:
        return None  # Lúc này đã có dòng hướng dẫn lấy mốc
    if result.conditions.dark:
        return DARK_NOTICE
    activity = result.focus.activity if result.focus else None
    unsure = activity is None or activity.result.activity == Activity.UNKNOWN
    body = result.scene is not None and result.scene.pose is not None
    if result.features is None and unsure and body:
        return LOST_NOTICE
    return MASK_NOTICE if result.conditions.masked else None
