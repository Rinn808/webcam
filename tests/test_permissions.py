"""Giả lập quyết định của người dùng, không gửi yêu cầu đến macOS."""

import sys
from collections.abc import Callable
from unittest.mock import Mock

import pytest

from focuscam.platform import macos
from focuscam.platform.base import Access
from focuscam.platform.macos import MacPermissions, host_app

TERMINAL = "/System/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal"
CODE = "/Applications/Visual Studio Code.app/Contents"


@pytest.fixture
def device(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Cung cấp các trạng thái giả của AVFoundation."""
    framework = Mock(
        AVAuthorizationStatusNotDetermined=0,
        AVAuthorizationStatusRestricted=1,
        AVAuthorizationStatusDenied=2,
        AVAuthorizationStatusAuthorized=3,
    )
    monkeypatch.setattr(macos, "_host", lambda: "Visual Studio Code")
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


@pytest.mark.parametrize(
    ("code", "status"),
    [
        (0, Access.NOT_DETERMINED),
        (1, Access.RESTRICTED),
        (2, Access.DENIED),
        (3, Access.AUTHORIZED),
        (9, Access.UNKNOWN),
    ],
)
def test_status(device: Mock, code: int, status: Access) -> None:
    device.authorizationStatusForMediaType_.return_value = code
    assert MacPermissions().status("micro") is status


@pytest.mark.parametrize(
    ("code", "message", "fix"),
    [
        (0, "Hết thời gian chờ cấp quyền micro.", "Microphone, bật Visual Studio Code"),
        (1, "Máy này đang khóa quyền micro.", "Screen Time"),
        (
            2,
            "Chưa cấp quyền micro.",
            "Microphone, bật Visual Studio Code",
        ),
    ],
)
def test_each_refusal_has_its_own_fix(
    device: Mock,
    caplog: pytest.LogCaptureFixture,
    code: int,
    message: str,
    fix: str,
) -> None:
    """Người dùng phải biết bật quyền cho đúng ứng dụng nào."""
    caplog.set_level("INFO")
    device.authorizationStatusForMediaType_.return_value = code
    permissions = MacPermissions()
    with pytest.raises(PermissionError) as error:
        permissions.ensure("micro", 0)
    assert str(error.value) == message
    assert fix in permissions.help("micro")
    assert "Visual Studio Code" in caplog.text


@pytest.mark.parametrize(
    ("table", "app"),
    [
        (f"1 0 /sbin/launchd\n5 1 {TERMINAL}\n6 5 login\n9 6 python", "Terminal"),
        (
            f"4 1 {CODE}/MacOS/Electron\n"
            f"5 4 {CODE}/Frameworks/Code Helper.app/Contents/MacOS/Code Helper\n"
            "9 5 /bin/zsh",
            "Visual Studio Code",
        ),
        ("9 1 /Library/Frameworks/Python.app/Contents/MacOS/Python", None),
        ("9 8 tmux\n8 1 tmux", None),
        ("9 8 a\n8 9 b", None),  # Không được lặp vô hạn
        ("hỏng", None),
    ],
)
def test_host_app(table: str, app: str | None) -> None:
    """macOS gán quyền cho ứng dụng ngoài cùng đã mở Python."""
    assert host_app(table, 9) == app


def test_unknown_host_names_the_usual_apps(
    device: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(macos, "_host", lambda: None)
    device.authorizationStatusForMediaType_.return_value = 2
    text = MacPermissions().help("micro")
    assert "Terminal" in text and "VS Code" in text and "Codex" in text
