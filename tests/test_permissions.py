"""Giả lập quyết định của người dùng, không gửi yêu cầu đến macOS."""

import sys
from collections.abc import Callable
from unittest.mock import Mock

import pytest

from focuscam.platform.macos import MacPermissions


@pytest.fixture
def device(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Cung cấp các trạng thái giả của AVFoundation."""
    framework = Mock(
        AVAuthorizationStatusAuthorized=3, AVAuthorizationStatusNotDetermined=0
    )
    monkeypatch.setitem(sys.modules, "AVFoundation", framework)
    return framework.AVCaptureDevice


def test_already_allowed(device: Mock) -> None:
    """Không hỏi lại khi đã có quyền."""
    device.authorizationStatusForMediaType_.return_value = 3
    MacPermissions().ensure("camera", 1)
    device.requestAccessForMediaType_completionHandler_.assert_not_called()


@pytest.mark.parametrize("status", [1, 2])
def test_no_access(device: Mock, status: int) -> None:
    """Tôn trọng trường hợp macOS chặn quyền hoặc người dùng từ chối."""
    device.authorizationStatusForMediaType_.return_value = status
    with pytest.raises(PermissionError):
        MacPermissions().ensure("camera", 1)
    device.requestAccessForMediaType_completionHandler_.assert_not_called()


@pytest.mark.parametrize("allowed", [True, False])
def test_first_prompt(device: Mock, allowed: bool) -> None:
    """Chỉ mở camera khi có câu trả lời đồng ý."""
    device.authorizationStatusForMediaType_.return_value = 0

    def answer(media: object, callback: Callable[[bool], None]) -> None:
        """Trả quyết định giả lập cho hàm xử lý quyền."""
        callback(allowed)

    request = device.requestAccessForMediaType_completionHandler_
    request.side_effect = answer
    if allowed:
        MacPermissions().ensure("camera", 1)
    else:
        with pytest.raises(PermissionError):
            MacPermissions().ensure("camera", 1)
    request.assert_called_once()


def test_unanswered_prompt(device: Mock) -> None:
    """Quá thời gian chờ thì dừng và để camera tắt."""
    device.authorizationStatusForMediaType_.return_value = 0
    with pytest.raises(PermissionError, match="chờ"):
        MacPermissions().ensure("camera", 0)
