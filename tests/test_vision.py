"""Hợp đồng của AI quan sát, lịch gọi, trọng tài và tiến trình riêng."""

import json
import subprocess
import sys
import textwrap
import time
from dataclasses import replace
from unittest.mock import Mock

import pytest

from focuscam.activity.arbiter import AI_REASON, Arbiter
from focuscam.activity.states import Activity as A
from focuscam.settings import ROOT
from focuscam.vision.client import VisionClient
from focuscam.vision.observer import (
    SCHEMA,
    BaseVisionObserver,
    Context,
    Observation,
    VisionError,
    VisionUnavailable,
    parse,
    prompt,
)
from focuscam.vision.schedule import Schedule

GOOD = {
    "activity": "EATING",
    "description": "Bạn đang vừa ăn vừa nói chuyện",
    "confidence": 0.9,
    "evidence": ["bát cơm", "đũa"],
}
SEEN = Observation(A.EATING, GOOD["description"], 0.9, ("bát cơm", "đũa"))


class Scripted(BaseVisionObserver):
    """Model giả trả lần lượt các câu cho sẵn."""

    def __init__(self, *replies: str) -> None:
        self.ask = Mock(side_effect=replies)

    def _ask(self, image: bytes, text: str) -> str:
        return self.ask(image, text)


# --- Hợp đồng


def test_schema_lists_every_activity() -> None:
    assert SCHEMA["properties"]["activity"]["enum"] == [a.value for a in A]
    assert SCHEMA["additionalProperties"] is False
    assert parse(json.dumps(GOOD)) == SEEN


@pytest.mark.parametrize(
    "change",
    [
        {"activity": "DANCING"},
        {"activity": None},
        {"description": " "},
        {"description": 3},
        {"confidence": True},
        {"confidence": 1.2},
        {"confidence": float("nan")},
        {"confidence": "0.9"},
        {"evidence": "đũa"},
        {"evidence": [1]},
        {"extra": 1},
    ],
)
def test_wrong_schema_is_rejected(change) -> None:
    with pytest.raises(ValueError):
        parse(json.dumps({**GOOD, **change}))


@pytest.mark.parametrize("text", ["", "Đây là JSON: {}", "[]", '{"activity":"EATING"}'])
def test_not_the_object_we_asked_for(text) -> None:
    with pytest.raises(ValueError):
        parse(text)


def test_retry_once_then_give_up() -> None:
    observer = Scripted("hỏng", json.dumps(GOOD))
    assert observer.describe(b"anh", Context()) == SEEN
    observer = Scripted("hỏng", "vẫn hỏng", json.dumps(GOOD))
    with pytest.raises(VisionError):
        observer.describe(b"anh", Context())
    assert observer.ask.call_count == 2


def test_prompt_only_carries_speech_when_given() -> None:
    assert "xin chào" not in prompt(Context(voice=True))
    assert "xin chào" in prompt(Context(voice=True, transcript="xin chào"))


# --- Lịch gọi


def plan(config, **change) -> Schedule:
    return Schedule(replace(config.ai, **change))


def test_periodic_calls(config) -> None:
    p = plan(config)
    assert [t for t in range(61) if p.due(t, None)] == [15, 30, 45, 60]


def test_unsure_asks_at_once_but_only_once(config) -> None:
    """Không chắc kéo dài thì quay lại nhịp thường, không đốt hết lượt."""
    p = plan(config)
    called = [t for t in range(41) if p.due(t, 20 if t >= 20 else None)]
    assert called == [15, 20, 35]


def test_a_new_doubt_is_asked_even_without_a_calm_gap(config) -> None:
    p = plan(config, interval_s=60)
    assert [t for t in range(1, 20) if p.due(t, 1 if t < 10 else 10)] == [1, 10]


def test_flicker_keeps_a_gap(config) -> None:
    p = plan(config, interval_s=60, min_gap_s=5)
    called = [t for t in range(1, 20) if p.due(t, t if t % 2 else None)]
    assert called == [1, 7, 13, 19]


@pytest.mark.parametrize("cap", [6, 60, 300])
def test_hourly_limit_covers_every_kind_of_call(config, cap) -> None:
    p = plan(config, interval_s=1, min_gap_s=1, max_per_hour=cap)
    called = sum(p.due(t, t // 7) for t in range(3600))
    extra = sum(p.take(3599) for _ in range(cap))
    assert called and extra and called + extra == cap


def test_constant_doubt_never_silences_the_ai(config) -> None:
    """Phân vân suốt giờ thì chỉ thưa ra, và phím A vẫn còn lượt."""
    p = plan(config)
    called = [t for t in range(7200) if p.due(t, t // 10)]
    gaps = [b - a for a, b in zip(called, called[1:], strict=False)]
    assert max(gaps) <= 30
    assert p.take(7200)


# --- Trọng tài


@pytest.fixture
def judge(config):
    return Arbiter(config.ai, config.activity)


def rule(config, activity, confidence=0.78):
    return config.activity.result(activity, confidence)


def run(judge, config, activity, start, end, confidence=0.78):
    """Mỗi giây một kết quả của luật; trả kết quả cuối."""
    for t in range(start, end):
        out = judge.update(rule(config, activity, confidence), t)
    return out


def test_ai_wins_only_when_rules_are_unsure(config, judge) -> None:
    low = config.ai.low_confidence - 0.1
    run(judge, config, A.TALKING, 0, 3, low)
    judge.offer(SEEN, 2)
    out = judge.update(rule(config, A.TALKING, low), 3)
    assert out.activity is A.EATING and out.confidence == 0.9
    assert out.reasons[0] == AI_REASON and out.label == "Ăn"
    sure = judge.update(rule(config, A.USING_PHONE, 0.9), 4)
    assert sure.activity is A.USING_PHONE and AI_REASON not in sure.reasons


def test_weak_ai_changes_nothing(config, judge) -> None:
    run(judge, config, A.TALKING, 0, 3, 0.4)
    judge.offer(replace(SEEN, confidence=config.ai.trust_confidence - 0.01), 2)
    assert judge.update(rule(config, A.TALKING, 0.4), 3).activity is A.TALKING


def test_ai_expires(config, judge) -> None:
    run(judge, config, A.TALKING, 0, 3, 0.4)
    judge.offer(SEEN, 2)
    ttl = config.ai.ttl_s
    assert (
        judge.update(rule(config, A.TALKING, 0.4), 2 + ttl - 0.1).activity is A.EATING
    )
    assert (
        judge.update(rule(config, A.TALKING, 0.4), 2 + ttl + 0.1).activity is A.TALKING
    )


def test_old_picture_cannot_judge_a_new_doubt(config, judge) -> None:
    run(judge, config, A.WORKING_SCREEN, 0, 5)
    judge.offer(SEEN, 4)
    assert judge.update(rule(config, A.TALKING, 0.4), 5).activity is A.TALKING


def test_doubt_about_something_else_needs_a_new_picture(config, judge) -> None:
    """Đang phân vân Nói/Ăn rồi cầm điện thoại: ảnh cũ không được gán tiếp nhãn Ăn."""
    run(judge, config, A.TALKING, 0, 3, 0.4)
    judge.offer(SEEN, 2)
    assert judge.update(rule(config, A.EATING, 0.4), 3).activity is A.EATING
    assert judge.unsure_since == 0
    phone = judge.update(rule(config, A.USING_PHONE, 0.45), 4)
    assert phone.activity is A.USING_PHONE and judge.unsure_since == 4


def test_talking_and_eating_conflict(config, judge) -> None:
    """Cả hai nhãn xuất hiện gần nhau là mâu thuẫn, dù mỗi nhãn đều tự tin."""
    run(judge, config, A.TALKING, 0, 3)
    assert judge.unsure_since is None
    run(judge, config, A.EATING, 3, 5)
    assert judge.unsure_since == 3
    judge.update(rule(config, A.USING_PHONE, 0.9), 5)
    assert judge.unsure_since is None
    later = 5 + int(config.ai.conflict_s) + 1
    run(judge, config, A.EATING, later, later + 2)
    assert judge.unsure_since is None


def test_long_unknown_is_unsure(config, judge) -> None:
    wait = int(config.ai.unknown_s)
    run(judge, config, A.UNKNOWN, 0, wait, 0.0)
    assert judge.unsure_since is None
    run(judge, config, A.UNKNOWN, wait, wait + 2, 0.0)
    assert judge.unsure_since == wait


@pytest.mark.parametrize("name", [A.SLEEPING, A.DROWSY, A.YAWNING, A.ABSENT, A.UNKNOWN])
def test_one_picture_cannot_tell_time_based_labels(config, judge, name) -> None:
    """Chớp mắt đúng lúc chụp không được làm chuông buồn ngủ kêu."""
    run(judge, config, A.TALKING, 0, 3, 0.4)
    judge.offer(replace(SEEN, activity=name), 2)
    assert judge.update(rule(config, A.TALKING, 0.4), 3).activity is A.TALKING


@pytest.mark.parametrize("name", [A.SLEEPING, A.DROWSY, A.ABSENT])
def test_ai_never_replaces_safety_labels(config, judge, name) -> None:
    run(judge, config, name, 0, 3, 0.4)
    judge.offer(SEEN, 2)
    assert judge.update(rule(config, name, 0.4), 3).activity is name


def test_reset_forgets_everything(config, judge) -> None:
    run(judge, config, A.TALKING, 0, 3, 0.4)
    judge.offer(SEEN, 2)
    judge.reset()
    assert judge.unsure_since is None
    assert judge.update(rule(config, A.TALKING, 0.4), 3).activity is A.TALKING


# --- Tiến trình riêng, chạy thật với model giả

CHILD = """
import os, sys, time
sys.path.insert(0, "src")
from focuscam.vision import child
from focuscam.vision.observer import BaseVisionObserver, VisionUnavailable
class Fake(BaseVisionObserver):
    def _ask(self, image, text):
        print("thư viện in linh tinh ra stdout")
        os.system("echo tiến trình cháu cũng in")
        {body}
        return {good!r}
def load(setup):
    print("đang nạp")
    {load}
    return Fake()
child.serve(load)
"""


@pytest.fixture
def client():
    made: list[VisionClient] = []

    def build(body="pass", load="pass", timeout=5.0) -> VisionClient:
        code = textwrap.dedent(CHILD).format(
            body=body, load=load, good=json.dumps(GOOD)
        )
        found = VisionClient([sys.executable, "-c", code], {}, 20, timeout, ROOT)
        made.append(found)
        return found

    yield build
    for one in made:
        one.close()


def test_round_trip_survives_noisy_libraries(client) -> None:
    c = client()
    assert c.submit(b"\xff\xd8anh", Context()).result(20) == SEEN
    assert c.submit(b"anh", Context()).result(20) == SEEN


def test_hung_model_is_stopped_and_restarted(client, tmp_path) -> None:
    flag = tmp_path / "lan2"
    body = (
        f"p={str(flag)!r}\n        if not os.path.exists(p):"
        "\n            open(p,'w').close(); time.sleep(60)"
    )
    c = client(body=body, timeout=1.0)
    with pytest.raises(VisionError):
        c.submit(b"anh", Context()).result(20)
    assert c.submit(b"anh", Context()).result(20) == SEEN


def test_crash_is_an_error_not_a_hang(client) -> None:
    with pytest.raises(VisionError):
        client(body="os._exit(3)").submit(b"anh", Context()).result(20)


def test_missing_model_is_reported_as_unavailable(client) -> None:
    c = client(load="raise VisionUnavailable('Chưa tải model')")
    with pytest.raises(VisionUnavailable, match="Chưa tải model"):
        c.submit(b"anh", Context()).result(20)


def test_child_ends_with_the_app(client) -> None:
    """Đóng app thì tiến trình con hết ngay, kể cả đang trả lời dở."""
    c = client(body="time.sleep(60)")
    job = c.submit(b"anh", Context())
    while c._process is None:
        pass
    process = c._process
    c.close()
    assert process.wait(5) is not None
    with pytest.raises((VisionError, OSError)):
        job.result(5)


def test_child_ends_when_the_app_is_killed(tmp_path) -> None:
    """App bị tắt ngang lúc model treo: đường ống đóng là tiến trình con phải hết."""
    code = textwrap.dedent(CHILD).format(
        body="time.sleep(60)", load="pass", good=json.dumps(GOOD)
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:
        process.stdin.write(b"{}\n")
        process.stdin.flush()
        assert b"ready" in process.stdout.readline()
        process.stdin.write(b'{"image": "", "voice": null, "transcript": null}\n')
        process.stdin.flush()
        time.sleep(0.3)  # Để model kịp treo
        process.stdin.close()
        assert process.wait(5) == 0
    finally:
        process.kill()
        process.wait()
        process.stdout.close()


def test_model_errors_do_not_quote_speech(client) -> None:
    """KeyError trong model không phải là thiếu key, và không được hiện nội dung."""
    with pytest.raises(VisionError) as caught:
        client(body="raise KeyError('lời nói bí mật')").submit(
            b"anh", Context()
        ).result(20)
    assert type(caught.value) is VisionError
    assert "bí mật" not in str(caught.value)


def test_load_error_is_the_same_every_time(client) -> None:
    c = client(load="raise RuntimeError('x')")
    for _ in range(2):
        with pytest.raises(VisionError, match="RuntimeError"):
            c.submit(b"anh", Context()).result(20)
