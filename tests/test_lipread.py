"""Chuẩn hóa môi, DTW, ngưỡng từ chối và dữ liệu, dùng môi mô phỏng."""

from dataclasses import replace

import numpy as np
import pytest

from focuscam.lipread import neural
from focuscam.lipread.commands import load_commands
from focuscam.lipread.dataset import (
    OTHER,
    SILENT,
    Vocabulary,
    load_samples,
    load_vocab,
    remaining,
    save_sample,
    word_frames,
)
from focuscam.lipread.evaluation import accuracy, confusion_table, cross_validate
from focuscam.lipread.features import (
    EYE_CORNERS,
    LIP_POINTS,
    LipFrame,
    lip_vector,
    motion,
    resample,
)
from focuscam.lipread.neural import NeuralLipReader
from focuscam.lipread.reader import (
    LipWord,
    TemplateLipReader,
    dtw,
    load_reader,
    reader_ready,
)
from focuscam.model import ModelError
from focuscam.settings import SettingsError

WORDS = {"hai": (1, 0), "không": (2, 1), "một": (3, -1)}


def face(opening: float = 0.1, width: float = 0.5) -> np.ndarray:
    """478 điểm, hai khóe mắt cách nhau 1, môi là hai hình elip."""
    points = np.zeros((478, 2))
    points[EYE_CORNERS] = [[-0.5, 0], [0.5, 0]]
    angle = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    for ring, scale in ((LIP_POINTS[:20], 1.0), (LIP_POINTS[20:], 0.7)):
        points[ring, 0] = -np.cos(angle) * width / 2 * scale
        points[ring, 1] = 1 + np.sin(angle) * (opening / 2 + 0.05) * scale
    return points


def speak(word: str, rng, speed: float = 1.0, still: float = 0.8) -> list[LipFrame]:
    """Một từ giả: số nhịp mở miệng và hướng kéo môi khác nhau theo từ."""
    beats, pull = WORDS[word]
    length = 0.9 / speed
    frames = []
    for t in np.arange(0, 2 * still + length, 1 / 30):
        x = np.clip((t - still) / length, 0, 1)
        wave = abs(np.sin(np.pi * beats * x))
        points = face(0.02 + 0.3 * wave, 0.5 + 0.15 * pull * np.sin(np.pi * x))
        points += rng.normal(0, 0.002, points.shape)
        frames.append(LipFrame(float(t), lip_vector(points * 200, [wave, 0.0])))
    return frames


@pytest.fixture(scope="module")
def lips(config):
    return config.speech.lips


@pytest.fixture(scope="module")
def data(lips):
    """Năm mẫu mỗi từ, tốc độ nói khác nhau."""
    rng = np.random.default_rng(1)
    samples, words = [], []
    for i in range(5):
        for word in WORDS:
            frames = word_frames(speak(word, rng, 0.8 + i * 0.1), lips)
            assert frames is not None
            samples.append(resample(frames, lips.frames))
            words.append(word)
    return np.stack(samples), words


def test_vector_ignores_position_distance_and_roll() -> None:
    """Dời, phóng to và nghiêng đầu 25 độ không đổi đặc trưng."""
    base = face(0.2)
    turn = np.deg2rad(25)
    spin = np.array([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]])
    moved = base @ spin * 340 + [900, 120]
    first, second = lip_vector(base, (0.3,)), lip_vector(moved, (0.3,))
    assert first.shape == (40 * 2 + 1 + 1,)
    assert np.allclose(first, second, atol=1e-5)
    assert not np.allclose(first, lip_vector(face(0.3), (0.3,)), atol=1e-2)


def test_vector_rejects_bad_faces() -> None:
    """Thiếu blendshape, mất điểm hoặc hai mắt trùng nhau."""
    lost, flat = face(), face()
    lost[LIP_POINTS[3]] = np.nan
    flat[EYE_CORNERS] = 0
    assert lip_vector(face(), ()) is None
    assert lip_vector(lost, (0.1,)) is None
    assert lip_vector(flat, (0.1,)) is None


def test_motion_and_word_cut(lips) -> None:
    """Nhiễu của landmark không phải cử động; từ được cắt sát lúc nói."""
    rng = np.random.default_rng(0)
    frames = speak("hai", rng)
    assert motion(frames[:1], 0.1) == 0
    assert motion(frames[:20], lips.motion_window_s) < lips.motion_speed
    cut = word_frames(frames, lips)
    assert cut[0].time == pytest.approx(0.8, abs=0.2)
    assert cut[-1].time == pytest.approx(1.7, abs=0.2)
    assert word_frames(frames[:20], lips) is None
    assert word_frames(frames, replace(lips, max_s=0.5)) is None


def test_resample_is_independent_of_fps() -> None:
    """15 và 30 FPS cho cùng một chuỗi 30 khung."""

    def ramp(fps: int) -> list[LipFrame]:
        return [LipFrame(i / fps, np.array([i / fps])) for i in range(fps + 1)]

    assert np.allclose(resample(ramp(15), 30), resample(ramp(30), 30), atol=1e-6)
    assert resample(ramp(15), 30).shape == (30, 1)


def test_dtw_matches_reference_and_ignores_tempo() -> None:
    """Bằng công thức gốc viết trực tiếp, và cho phép lệch nhịp."""
    rng = np.random.default_rng(3)
    a, b = rng.normal(size=(2, 8, 3))
    table = np.full((9, 9), np.inf)
    table[0, 0] = 0
    for i in range(1, 9):
        for j in range(1, 9):
            if abs(i - j) <= 3:
                before = min(table[i - 1, j], table[i, j - 1], table[i - 1, j - 1])
                table[i, j] = np.linalg.norm(a[i - 1] - b[j - 1]) + before
    assert dtw(a[None], b, 3)[0] == pytest.approx(table[8, 8] / 8)
    x = np.linspace(0, 1, 30)
    slow, fast = np.sin(6 * x)[:, None], np.sin(6 * x**1.2)[:, None]
    assert dtw(slow[None], fast, 6)[0] < 0.3 * np.abs(slow - fast).mean()


def test_template_reader_accepts_known_and_rejects_unknown(data, lips) -> None:
    """Từ đã ghi được nhận, chuyển động lạ bị từ chối."""
    reader = TemplateLipReader(*data, lips)
    rng = np.random.default_rng(9)
    for word in WORDS:
        frames = word_frames(speak(word, rng, 1.05), lips)
        found = reader.read(resample(frames, lips.frames))
        assert found is not None and found.text == word
        assert lips.min_confidence <= found.confidence <= 1
    strange = data[0][0] + rng.normal(0, 0.2, data[0][0].shape)
    assert reader.predict(strange).confidence < lips.min_confidence
    assert reader.read(strange) is None


def test_rejection_classes_are_never_shown(data, lips) -> None:
    """Chắc chắn là từ ngoài bộ cũng không hiện thành phụ đề."""
    samples, words = data
    names = {"hai": OTHER, "không": SILENT}
    reader = TemplateLipReader(samples, [names.get(w, w) for w in words], lips)
    assert reader.predict(samples[0]) == LipWord(OTHER, pytest.approx(1))
    assert reader.read(samples[0]) is None and reader.read(samples[1]) is None
    with pytest.raises(ModelError, match="hai mẫu"):
        TemplateLipReader(samples[:3], words[:3], lips)


def test_neural_reader_learns_saves_and_loads(data, lips, tmp_path) -> None:
    """Tệp trọng số cho cùng kết quả sau khi nạp lại."""
    cfg = replace(lips, reader="neural", model_path=tmp_path / "lip.pt")
    assert not reader_ready(cfg)
    samples, words = data
    reader = NeuralLipReader.train(samples, words, cfg)
    assert [reader.predict(s).text for s in samples] == words
    reader.save(cfg)
    assert reader_ready(cfg)
    again = load_reader(cfg)(samples[0])
    assert again.text == "hai"
    assert again.confidence == pytest.approx(reader.predict(samples[0]).confidence)
    with pytest.raises(ModelError, match="train lại"):
        load_reader(replace(cfg, frames=10))
    cfg.model_path.write_bytes(b"hong")
    with pytest.raises(ModelError, match="train lại"):
        load_reader(cfg)


def test_cross_validation_and_table(data, lips, monkeypatch) -> None:
    """Mỗi mẫu được đoán đúng một lần bởi bộ đọc chưa thấy nó."""
    samples, words = data
    found = cross_validate(samples, words, lambda x, y: TemplateLipReader(x, y, lips))
    assert len(found) == len(words) and accuracy(words, found) > 0.9
    monkeypatch.setattr(neural, "EPOCHS", 1)
    seen = cross_validate(
        samples, words, lambda x, y: NeuralLipReader.train(x, y, lips)
    )
    assert len(seen) == len(words)
    table = confusion_table(
        ["a", "a", "b"], [LipWord("a", 1), LipWord("b", 1)] * 1 + [LipWord("b", 1)]
    )
    assert table.splitlines()[1].split() == ["1.", "a", "1", "1"]
    assert table.splitlines()[2].split() == ["2.", "b", "·", "1"]
    with pytest.raises(ValueError, match="3 mẫu"):
        cross_validate(samples[:6], words[:6], lambda x, y: None)


def test_samples_hold_numbers_only(lips, tmp_path) -> None:
    """Tệp chỉ có nhãn, thời gian và đặc trưng; nhãn giữ nguyên dấu."""
    cfg = replace(lips, data_dir=tmp_path / "lips")
    assert load_samples(cfg.data_dir, 30)[1] == [] and not reader_ready(cfg)
    rng = np.random.default_rng(0)
    for word in ("không", "không", "hai"):
        path = save_sample(cfg.data_dir, word, speak(word, rng))
    with np.load(path) as saved:
        assert set(saved.files) == {"word", "times", "vectors"}
        assert saved["vectors"].ndim == 2
    samples, words = load_samples(cfg.data_dir, 30)
    assert samples.shape[:2] == (3, 30) and sorted(words) == ["hai", "không", "không"]
    assert reader_ready(cfg) and load_reader(cfg)(samples[1]) is not None
    path.write_bytes(b"hong")
    with pytest.raises(ModelError, match="bị hỏng"):
        load_reader(cfg)


def test_vocab_and_remaining(tmp_path) -> None:
    """Bộ từ mặc định hợp lệ, phần còn thiếu được ghi xen kẽ."""
    assert len(load_vocab().words) == 10
    vocab = Vocabulary(("a", "b"), 2, 1)
    todo = remaining(vocab, ["a", "a", "b", SILENT])
    assert todo == [OTHER, "b", OTHER, SILENT]
    bad = tmp_path / "v.yaml"
    bad.write_text("samples: 5\nseconds: 2\nwords: [a, a]\n")
    with pytest.raises(SettingsError, match="v.yaml"):
        load_vocab(bad)


def test_commands(tmp_path) -> None:
    """Mặc định tắt; khi bật, có khoảng chờ giữa hai lệnh."""
    assert load_commands() is None
    path = tmp_path / "c.yaml"
    path.write_text("enabled: true\ncooldown_s: 3\ncommands: {Dừng: pause}\n")
    commands = load_commands(path)
    assert commands.key("hai", 0) == ""
    assert [commands.key("dừng", t) for t in (0, 1, 2.9, 3)] == ["p", "", "", "p"]
    path.write_text("enabled: true\ncooldown_s: 3\ncommands: {dừng: quit}\n")
    with pytest.raises(SettingsError, match="c.yaml"):
        load_commands(path)
