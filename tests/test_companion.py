"""AI ghép vào app: khi nào chụp và lúc hỏng."""

from concurrent.futures import Future
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from focuscam.activity.arbiter import AI_REASON, Arbiter
from focuscam.activity.states import Activity as A
from focuscam.app import FocusCamApp
from focuscam.behavior.states import BehaviorState as S
from focuscam.fps import FPSCounter
from focuscam.storage.journal import ActivityJournal
from focuscam.storage.recording import AiLabel, read_recording
from focuscam.ui.overlay import Overlay
from focuscam.vision.companion import NO_FACE, NO_TURNS, Companion
from focuscam.vision.observer import (
    Context,
    Observation,
    VisionError,
    VisionUnavailable,
)

SEEN = Observation(A.EATING, "Bạn đang vừa ăn vừa nói chuyện", 0.9, ("bát cơm",))
FRAME = np.zeros((720, 1280, 3), np.uint8)


class FakeClient:
    """Trả lời khi test gọi answer."""

    def __init__(self) -> None:
        self.images: list[bytes] = []
        self.contexts: list[Context] = []
        self.jobs: list[Future] = []
        self.closed = 0

    def submit(self, image, context):
        self.images.append(image)
        self.contexts.append(context)
        self.jobs.append(Future())
        return self.jobs[-1]

    def close(self) -> None:
        self.closed += 1


class Rig:
    def __init__(self, config, result, **change) -> None:
        self.cfg = replace(config.ai, provider="local", **change)
        self.client = FakeClient()
        self.connect = Mock(return_value=self.client)
        self.notify = Mock()
        self.arbiter = Arbiter(self.cfg, config.activity)
        self.ai = Companion(self.cfg, self.connect, self.arbiter, self.notify)
        activity = SimpleNamespace(result=config.activity.result(A.TALKING, 0.9))
        focus = SimpleNamespace(activity=activity)
        self.result = replace(result, focus=focus)
        self.now = 0.0

    def run(self, seconds, result=None, context=None) -> None:
        for _ in range(round(seconds * 10)):
            self.now = round(self.now + 0.1, 1)
            self.ai.update(FRAME, result or self.result, self.now, context or Context())

    @property
    def sent(self) -> int:
        return len(self.client.images)


@pytest.fixture
def rig(config, result):
    return lambda **change: Rig(config, result, **change)


def test_periodic_small_jpeg(rig) -> None:
    r = rig()
    r.run(14)
    assert r.sent == 0
    r.run(2)
    assert r.sent == 1
    image = cv2.imdecode(np.frombuffer(r.client.images[0], np.uint8), 1)
    assert image.shape == (288, 512, 3)
    r.run(60)
    assert r.sent == 1  # Chưa trả lời thì không xếp hàng thêm


def test_answer_reaches_arbiter_text_and_listener(rig) -> None:
    r = rig()
    found = []
    r.ai.on_observation = lambda *a: found.append(a)
    r.run(15.5)
    r.client.jobs[0].set_result(SEEN)
    r.run(1)
    taken = found[0][1]
    assert found == [(SEEN, taken, r.arbiter.rule)] and 15 <= taken <= 15.2
    assert r.ai.text(taken + 8) == f"AI · 8 giây trước: {SEEN.description}"
    assert r.ai.text(taken + r.cfg.ttl_s + 1) is None
    r.ai.interrupt()
    assert r.ai.text(taken + 1) is None


def test_no_call_when_away_or_calibrating(rig, config) -> None:
    r = rig()
    away = SimpleNamespace(
        activity=SimpleNamespace(result=config.activity.result(A.ABSENT, 1))
    )
    r.run(20, replace(r.result, focus=away))
    r.run(20, replace(r.result, baseline=None))
    r.run(20, replace(r.result, face_present=False))
    assert r.sent == 0


def test_key_a_asks_now_within_the_limit(rig) -> None:
    r = rig(max_per_hour=1)
    r.ai.ask()
    r.run(0.1)
    assert r.sent == 1
    r.client.jobs[0].set_result(SEEN)
    r.run(0.1)
    r.ai.ask()
    r.run(0.1)
    assert r.sent == 1
    r.notify.assert_called_once_with(NO_TURNS)


def test_key_a_without_a_face(rig) -> None:
    r = rig()
    r.ai.ask()
    r.run(0.1, replace(r.result, face_present=False))
    assert r.sent == 0
    r.notify.assert_called_once_with(NO_FACE)


# --- Riêng tư


def test_pause_cancels_a_queued_photo(rig) -> None:
    """Ảnh còn xếp hàng sau lượt chậm không được tới model sau khi tạm dừng."""
    r = rig()
    r.run(16)
    r.ai.interrupt()
    assert r.client.jobs[0].cancelled()


def test_local_still_works_with_someone_else(rig) -> None:
    r = rig()
    r.run(16, replace(r.result, others=1))
    assert r.sent == 1


@pytest.mark.parametrize("share", [False, True])
def test_transcript_only_when_shared(rig, share) -> None:
    r = rig(share_transcript=share)
    r.run(16, context=Context(True, "mật khẩu là một hai ba"))
    assert r.client.contexts == [
        Context(True, "mật khẩu là một hai ba" if share else None)
    ]


# --- Hỏng thì luật chạy tiếp


def test_not_installed_is_quiet_until_asked(rig) -> None:
    r = rig()
    r.connect.side_effect = VisionUnavailable("Chưa cài AI.")
    r.run(40)
    r.notify.assert_not_called()
    assert r.connect.call_count == 1
    r.ai.ask()
    r.run(0.1)
    r.notify.assert_called_once_with("Chưa cài AI.")


def test_repeated_failures_turn_ai_off(rig) -> None:
    r = rig(max_failures=2, interval_s=5)
    for _ in range(2):
        before = r.sent
        while r.sent == before:
            r.run(0.1)
        r.client.jobs[-1].set_exception(VisionError("AI quá giờ."))
        r.run(0.1)
    assert r.client.closed == 1
    r.notify.assert_called_once()
    r.run(60)
    assert r.sent == 2
    r.ai.ask()  # Bấm A để thử lại
    r.run(1)
    assert r.sent == 3


def test_unexpected_error_does_not_crash(rig) -> None:
    r = rig(max_failures=1)
    r.run(15.5)
    r.client.jobs[0].set_exception(RuntimeError("lạ"))
    r.run(1)
    assert r.client.closed == 1


# --- Bộ luật, nhật ký, bản ghi


def test_score_follows_the_final_label(config, clock, neutral, baseline) -> None:
    from focuscam.activity.monitor import ActivityMonitor
    from focuscam.activity.recognizer import ActivityInput
    from focuscam.behavior.states import BehaviorResult
    from focuscam.detectors.observations import Scene

    model = Mock()
    model.predict.return_value = config.activity.result(A.WORKING_SCREEN, 0.4)
    arbiter = Arbiter(config.ai, config.activity)
    monitor = ActivityMonitor(config.activity, model, 60, arbiter)
    behavior = BehaviorResult(S.FOCUSED, 0.4, ["x"])
    sample = ActivityInput(Scene(), neutral, baseline, True, behavior, False)
    monitor.update(sample, S.FOCUSED, 0)
    arbiter.offer(SEEN, 1)
    status = monitor.update(sample, S.FOCUSED, 2)
    assert status.result.activity is A.EATING and status.result.reasons[0] == AI_REASON
    assert (status.charge, status.rate) == (S.UNKNOWN, -1.0)
    monitor.interrupt(2)
    status = monitor.update(sample, S.FOCUSED, 3)
    assert status.result.activity is A.WORKING_SCREEN


def _app(config, clock, result, tmp_path, keys, ai):
    cfg = replace(config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path)
    journal = ActivityJournal(
        cfg, clock, config.activity.level_labels, wall=lambda: 1000.0
    )
    camera, window, analysis = Mock(), Mock(), Mock()
    analysis.process.return_value = result
    camera.read.return_value = FRAME
    pressed = iter(keys)

    def show(*args, **kwargs) -> str:
        clock.advance(0.5)
        return next(pressed)

    window.show.side_effect = show
    return FocusCamApp(
        camera,
        window,
        FPSCounter(3),
        clock,
        analysis,
        journal=journal,
        recordings=tmp_path / "rec",
        ai=ai,
    )


def test_suggestion_goes_to_journal_and_recording(
    config, clock, result, tmp_path
) -> None:
    ai = Mock(on_observation=None, hears=False)
    ai.text.return_value = "AI · 1 giây trước: x"
    app = _app(config, clock, result, tmp_path, ["r", "", "", "a", "p", "q"], ai)
    rows = []
    close = ActivityJournal.close

    def spy(journal, now):
        rows.extend(journal._db.execute("SELECT * FROM ai_suggestions"))
        return close(journal, now)

    app.journal.close = lambda now: spy(app_journal, now)
    app_journal = app.journal
    calls = iter([lambda: None, lambda: ai.on_observation(SEEN, 0.5, A.TALKING)])
    ai.update.side_effect = lambda *a: next(calls, lambda: None)()
    app.run()
    assert rows == [(1, 1000.5, "TALKING", "EATING", 0.9, SEEN.description, "bát cơm")]
    (path,) = (tmp_path / "rec").iterdir()
    labels = [e.ai for e in read_recording(path).entries if e and e.ai]
    assert labels == [AiLabel(0.5, A.EATING, 0.9)]
    assert SEEN.description not in path.read_text(encoding="utf-8")
    ai.ask.assert_called_once()
    ai.interrupt.assert_called_once()
    ai.close.assert_called_once()
    assert app.window.show.call_args_list[0].kwargs["ai"] == "AI · 1 giây trước: x"


@pytest.mark.parametrize(("shared", "save"), [(True, False), (True, True), (False, 0)])
def test_quoted_speech_is_not_saved_by_the_back_door(
    config, clock, result, tmp_path, shared, save
) -> None:
    """AI nghe được lời nói thì mô tả có thể chép lại lời đó vào nhật ký."""
    ai = Mock(hears=shared)
    app = _app(config, clock, result, tmp_path, ["q"], ai)
    app.save_transcripts = bool(save)
    app.journal = Mock()
    app._save_observation(SEEN, 1.0, A.TALKING)
    (saved, *_), _ = app.journal.save_suggestion.call_args
    hidden = shared and not save
    assert (saved.description == "") is hidden and (saved.evidence == ()) is hidden
    assert saved.activity is A.EATING


# --- Giao diện


def test_ai_line_sits_under_the_face_box(config, result) -> None:
    from focuscam.activity.monitor import ActivityStatus
    from focuscam.behavior.monitor import FocusStatus
    from focuscam.behavior.states import BehaviorResult

    status = ActivityStatus(config.activity.result(A.TALKING, 0.9), (), S.UNKNOWN, None)
    focus = FocusStatus(
        BehaviorResult(S.FOCUSED, 1, ["x"]), 80, None, None, (), 1.0, 60, status
    )
    shown = replace(result, focus=focus, others=0)
    overlay = Overlay(config.preview, config.overlay)
    frame = np.zeros((360, 640, 3), np.uint8)
    plain = overlay.render(frame, 20.0, shown).copy()
    text = f"AI · 8 giây trước: {'Bạn đang ăn cơm. ' * 6}"
    changed = (overlay.render(frame, 20.0, shown, ai=text) != plain).any(axis=2)
    rows = np.flatnonzero(changed.any(axis=1))
    bottom = 64 + 0.5 * config.preview.height  # Mép dưới mặt trong fixture
    assert rows.size and rows[0] >= bottom
    assert rows[-1] < 64 + config.preview.height
