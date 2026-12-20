# Bám đúng người chính: kế hoạch thực hiện

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Khi có nhiều người trong khung, FocusCam chỉ bám và chấm điểm người dùng.

**Architecture:** Một `PrimaryTracker` thuần logic nhớ vị trí người dùng và cờ "đang có người khác". `PrimaryFaceDetector` chạy Face Landmarker một mặt ở mọi khung, quét nhiều mặt mỗi 10 khung và che mặt người khác. Dáng, tay, vật được lọc theo chủ trước khi vào bộ luật cũ.

**Tech Stack:** Python 3.11, MediaPipe 0.10.35, YOLO11n ONNX, OpenCV, NumPy, SQLite, pytest, ruff, mypy. Không thêm thư viện.

**Spec:** `docs/superpowers/specs/2026-12-20-nguoi-chinh-design.md`

## Global Constraints

- Làm trong `.worktrees/nguoi-chinh`, nhánh `feature/nguoi-chinh`. Không push, không merge, không đụng thư mục chính.
- Bốn bước. Cuối mỗi bước có mục **DỪNG**: báo kết quả kèm danh sách tự kiểm tra rồi chờ người dùng.
- Không face embedding. Không lưu ảnh, video, âm thanh, hay số đo của người khác.
- Ngưỡng nằm trong `config/default.yaml`, kiểm tra khi nạp. Giá trị: `max_faces 3`, `scan_every_n 10`, `min_iou 0.3`, `max_shift 1.0`, `max_size_ratio 1.6`, `mask_margin 0.25`, `max_poses 2`, `max_hands 4`, `hand_wrist_distance 0.15`. Thời gian báo vắng dùng `behavior.absent_s`.
- Luật hành động giữ nguyên, trừ lý do của TALKING. Cờ tắt thì cảnh đưa vào luật phải y hệt hiện nay.
- Tệp ghi: `VERSION` vẫn là 2, `scene` không thêm khóa, `label` không thêm giá trị.
- Docstring tiếng Việt, hàm có kiểu, dòng ≤ 88. `focuscam.*` trong test, `src.focuscam.*` trong `main.py` và script.
- Không đọc `.env`. Không sửa dữ liệu trong `~/Library/Application Support/FocusCam`, chỉ đọc `recordings/`.
- Commit cuối mỗi task, thêm dòng `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

**Lệnh kiểm tra** (gọi là KIỂM TRA ở các task, chạy song song hai phần):

```bash
.venv/bin/python tasks.py test & .venv/bin/python tasks.py lint & wait
```

Đạt khi pytest không có ca hỏng, độ phủ ≥ 80%, ruff và mypy không báo lỗi.

## Review Focus

1. Ngồi một mình, quay đi rồi quay lại lệch hơn một bề rộng mặt: phải được bám lại sau tối đa hai lượt quét, không kẹt ở "Chưa thấy bạn" (Task 1).
2. YOLO báo thừa một người trong đúng một lượt: cờ không được bật, tay người dùng không bị lọc (Task 1).
3. Mặt người phía sau chồng lên mặt người dùng: vùng che không được đè lên mặt người dùng (Task 2).
4. Bấm `c` hoặc mở lại sau `p` khi đang có hai người: chọn mặt lớn, gần giữa, không giữ vị trí cũ (Task 1, 3).
5. Cơ sở dữ liệu và bản ghi từ trước khi có tính năng này: vẫn mở và chạy được (Task 6, 7).

## Cấu trúc tệp

| Tệp | Trách nhiệm |
| --- | --- |
| `detectors/primary_person.py` (mới) | `PrimaryTracker`, `PrimaryFaceDetector` |
| `detectors/ownership.py` (mới) | Hàm thuần: dáng, hộp người, tay, vật nào là của người dùng |
| `detectors/observations.py` | Thêm `Sighting`: kết quả thô trước khi lọc |
| `detectors/{face,pose,hand,landmarker,scene}.py` | Nhận được số lượng tối đa; `SceneDetector` trả `Sighting` |
| `analysis.py`, `main.py` | Ghép bộ theo dõi vào luồng |
| `activity/recognizer.py`, `behavior/monitor.py` | Lý do "nói chuyện với người bên cạnh" |
| `storage/{journal,report,recording,labels}.py`, `replay.py`, `evaluation.py` | Số người khác, báo cáo, nhãn phím 7 |
| `ui/people.py` (mới), `ui/overlay.py` | Dòng số người, viền xám |
| `tests/world.py` (mới) | Bộ nhận diện giả dùng chung cho các kịch bản |

---

# BƯỚC 1: Xác định người chính

### Task 1: Bộ theo dõi và cấu hình

**Files:** Create `src/focuscam/detectors/primary_person.py`, `tests/test_primary_person.py`. Modify `detectors/observations.py`, `settings.py`, `config/default.yaml`, `tests/test_settings.py`.

**Interfaces, produces:**

```python
# observations.py
@dataclass(frozen=True)
class Sighting:                      # Mọi người trong khung, chưa lọc
    poses: tuple[Pose, ...] = ()
    hands: tuple[Hand, ...] = ()
    objects: tuple[ObjectBox, ...] = ()
    hands_at: float | None = None
    objects_at: float | None = None  # Mốc ảnh của lượt YOLO, để phân biệt hai lượt

# settings.py
class PrimarySettings:               # Settings.primary_person
    max_faces: int; scan_every_n: int; min_iou: float; max_shift: float
    max_size_ratio: float; mask_margin: float; filter: BoxFilterSettings

# primary_person.py
def iou(a: Box, b: Box) -> float
class PrimaryTracker:
    def __init__(self, config: PrimarySettings, absent_s: float) -> None
    anchor: Box | None               # Vị trí người dùng, đã qua One Euro
    present: bool                    # Khung này thấy mặt người dùng
    accompanied: bool                # Cờ "đang có người khác"
    other_faces: tuple[Box, ...]     # Từ lần quét gần nhất
    rescan: bool                     # Xin quét ở khung sau
    def restart(self) -> None
    def observe(self, sighting: Sighting, now: float) -> None
    def scan(self, faces: Sequence[Box], now: float) -> int | None
    def follow(self, face: Box | None, now: float) -> bool
    def lost_for(self, now: float) -> float   # 0 khi chưa chọn ai
```

**Quyết định người làm không tự đoán được:**

- Mọi tọa độ chuẩn hóa 0–1. Độ lệch tâm = `hypot(dx / rộng mặt cũ, dy / cao mặt cũ)`. Tỉ lệ cỡ xét riêng chiều rộng và chiều cao.
- `observe` chạy trước `scan` và `follow` trong mỗi khung.
- `scan`, khi không mặt nào khớp: nếu cờ tắt và có đúng một mặt, mặt đó được nhận khi không có dáng nào, hoặc mũi của dáng cách tâm mặt không quá một cỡ mặt. Mặt không gắn với dáng thì chưa nhận và chưa bật cờ; hai lượt quét liền nhau đều như vậy mới bật cờ. Lý do: dáng chỉ cập nhật mỗi 3 khung nên có thể cũ.
- `follow` gặp mặt không khớp thì trả `False` và đặt `rescan = True`, tối đa một lần giữa hai lượt quét định kỳ. `follow` không bao giờ tự nhận người mới.
- Cờ bật khi `scan` thấy mặt thứ hai, hoặc khi hai `objects_at` khác nhau liên tiếp đều có ≥ 2 hộp `person`. Trước khi đếm, bỏ hộp có ≥ 80% diện tích nằm trong hộp người dùng (hộp lớn nhất chứa tâm `anchor`; chưa có `anchor` thì lấy hộp lớn nhất).
- Cờ tắt khi `present`, lượt quét gần nhất không có mặt khác và lượt YOLO gần nhất có ≤ 1 người; hoặc khi không có mặt, dáng, tay, `person` liên tục ≥ `absent_s`.
- Đổi người hoặc `restart` thì tạo bộ lọc One Euro mới.

- [ ] **Step 1: Viết test, hằng số dùng chung** `ME = (0.40, 0.30, 0.60, 0.70)`, `BIG = (0.65, 0.10, 1.00, 0.80)`, `FAR = (0.05, 0.30, 0.25, 0.70)`

| Test | Khẳng định |
| --- | --- |
| `test_iou_example` | `iou((0,0,200,250), (20,0,220,250)) == approx(45000/55000)`; hai hộp rời nhau bằng 0 |
| `test_picks_large_and_central` | `restart(); scan([FAR, ME]) == 1`; hai mặt cùng cỡ thì chọn mặt gần giữa; mặt lớn hơn nhưng sát mép `(0,0,0.22,0.44)` thua `ME` |
| `test_bigger_face_does_not_steal` | Đã chọn `ME`; `scan([BIG, ME]) == 1` trong 20 lượt; `follow(BIG)` là `False` |
| `test_stranger_left_behind` | Đã chọn `ME`, đã thấy `BIG`; `scan([BIG]) is None` trong 10 giây; `lost_for` tăng; `scan([BIG, ME]) == 1` |
| `test_return_needs_similar_size` | Cờ bật; mặt cùng tâm `ME` nhưng rộng và cao gấp 1,7 lần không khớp, gấp 1,5 lần thì khớp |
| `test_alone_moves_seat` (Review Focus 1) | Cờ tắt, mất mặt 1 giây, `follow(FAR)` là `False` và `rescan`; `scan([FAR]) == 0`. Với một dáng cũ có mũi ở `ME`: lượt đầu `None`, `observe` dáng mới có mũi ở `FAR` rồi lượt sau bằng 0 |
| `test_visitor_while_user_turned` | Dáng người dùng ở `ME`, chỉ thấy mặt `FAR`: hai lượt quét đều `None`, sau đó `accompanied` |
| `test_empty_frame_then_one_person` | Cờ bật, khung trống 3,1 giây thì `accompanied` là `False`, `scan([FAR]) == 0`. Trống 2 giây thì `None` |
| `test_two_enter_empty_room` | Khung trống rồi `scan([FAR, BIG]) is None`, `accompanied` |
| `test_single_yolo_blip` (Review Focus 2) | Một `objects_at` có 2 người, lượt sau 1 người: cờ không bật. Gọi `observe` nhiều lần với cùng `objects_at` cũng không bật. Hai lượt khác nhau thì bật |
| `test_duplicate_person_box` | Hộp nhỏ nằm trọn trong hộp người dùng không được đếm |
| `test_restart_forgets_position` (Review Focus 4) | Đã bám `FAR`, `restart()`, `scan([FAR, ME]) == 1` |
| `test_forced_scan_once` | `follow(BIG)` 5 lần giữa hai lượt quét chỉ đặt `rescan` một lần |
| `test_invalid_primary_settings` (trong `test_settings.py`) | `max_faces=0`, `scan_every_n=1.5`, `min_iou=1.2`, `max_size_ratio=1` đều báo `ValueError` |

- [ ] **Step 2:** `.venv/bin/python -m pytest -q tests/test_primary_person.py` → lỗi import.
- [ ] **Step 3:** Thêm mục `primary_person` vào YAML sau `face`, `filter` chép giá trị của `overlay.box_filter`, mỗi khóa một chú thích ngắn. Thêm `PrimarySettings` và nạp trong `load_settings`.
- [ ] **Step 4:** Viết `iou` và `PrimaryTracker`. Dùng lại `OneEuroFilter`: hai bộ `position` cho tâm, hai bộ `size` cho rộng và cao.
- [ ] **Step 5:** Chạy lại test → đạt. KIỂM TRA. Commit "Thêm bộ theo dõi người chính".

### Task 2: Nhận mặt người chính, che mặt người khác

**Files:** Modify `detectors/face.py`, `detectors/primary_person.py`, `tests/test_detector.py`. Create `tests/world.py`. Test `tests/test_primary_person.py`.

**Interfaces:**
- Consumes: `PrimaryTracker` (Task 1).
- Produces:

```python
# face.py
class FaceDetector:
    def __init__(self, config: FaceSettings, num_faces: int = 1) -> None
    def detect_all(self, frame: Frame, timestamp_ms: int) -> tuple[FaceDetection, ...]
    # detect() giữ nguyên chữ ký, trả phần tử đầu của detect_all hoặc None

def face_box(points: Points, width: int, height: int) -> Box | None  # None khi có NaN

# primary_person.py
MASK = 127
class PrimaryFaceDetector:           # Detector[FaceDetection]
    def __init__(self, follower: FaceDetector, scanner: FaceDetector,
                 tracker: PrimaryTracker, config: PrimarySettings) -> None
    def detect(self, frame: Frame, timestamp_ms: int) -> FaceDetection | None
    def close(self) -> None

# tests/world.py
class World:                         # people: dict[str, Box] đang có mặt thật
    def frame(self) -> np.ndarray    # 720×1280, nền 0, vùng mặt 255
class FakeFace:                      # đóng vai FaceDetector
    # Chỉ thấy mặt có pixel ở tâm bằng 255. num_faces=1 thì dính vào mặt đang
    # bám đến khi mặt đó biến mất, rồi mới chọn mặt lớn nhất, như MediaPipe.
```

- [ ] **Step 1: Viết test**

| Test | Khẳng định |
| --- | --- |
| `test_scanner_reads_every_face` (`test_detector.py`) | `FaceDetector(cfg, 3)` truyền `num_faces=3`; kết quả giả có 2 mặt thì `detect_all` trả 2; `detect` trả mặt đầu |
| `test_leave_and_return` | Cảnh `ME`, thêm `BIG`, bỏ `ME` 60 khung, thêm lại `ME`: không khung nào trả mặt `BIG`; sau khi `ME` quay lại tối đa 2 khung thì trả `ME` |
| `test_alone_frame_is_untouched` | Một người: bộ bám nhận **chính đối tượng** `frame` gốc (`is`), mọi khung trả mặt đó |
| `test_mask_spares_the_user` (Review Focus 3) | Mặt khác chồng 40% lên mặt người dùng: mọi pixel trong hộp người dùng giữ nguyên, phần còn lại của mặt khác nới 25% bằng `MASK`, `frame` gốc không đổi |
| `test_scan_rhythm` | 60 khung, một người: bộ quét chạy đúng 6 lần. Người dùng vắng, `BIG` ở lại 60 khung: không quá 12 lần |
| `test_close_releases_both` | Bộ bám lỗi khi đóng thì bộ quét vẫn được đóng |

- [ ] **Step 2:** Chạy → hỏng.
- [ ] **Step 3:** Viết code. Thứ tự trong `detect`: quét nếu đến lượt hoặc `tracker.rescan`; che; chạy bộ bám; `tracker.follow`. Khung đầu sau `restart` luôn quét. `with_face` trong `scene.py` dùng lại `face_box`.
- [ ] **Step 4:** Chạy lại → đạt. KIỂM TRA. Commit "Bám một mặt và che mặt người khác".

### Task 3: Ghép vào luồng, báo vắng khi chỉ còn người lạ

**Files:** Create `detectors/ownership.py`, `tests/test_ownership.py`. Modify `detectors/scene.py`, `detectors/primary_person.py`, `analysis.py`, `main.py`, `tests/test_scene.py`, `tests/test_calibration.py`. Create `tests/test_people.py`.

**Interfaces:**
- Consumes: `PrimaryTracker`, `PrimaryFaceDetector`, `World`.
- Produces:

```python
# scene.py: SceneDetector.detect(...) -> Sighting
# ownership.py
def own_pose(poses: Sequence[Pose], near: Box, shoulders: Point | None) -> int | None
def own_person(boxes: Sequence[Box], near: Box, last: Box | None,
               other_faces: Sequence[Box], min_iou: float) -> int | None
# primary_person.py
PrimaryTracker.own(self, sighting: Sighting) -> Scene   # Gọi sau detect của mặt
# analysis.py
FaceAnalysis.tracker: PrimaryTracker | None = None      # None: giữ hành vi cũ
```

**Quyết định:**

- `own` khi cờ tắt: `Scene(pose=poses[0] hoặc None, hands, objects, hands_at)`, không bỏ gì.
- Khi cờ bật:
  - Dáng: thấy mặt thì chọn mũi gần tâm mặt nhất, trong một cỡ mặt. Mất mặt thì so điểm giữa hai vai với `shoulders` (lần cuối của người dùng), trong một bề rộng vai; chưa có thì dùng luật mũi với `anchor`.
  - Hộp `person`: thấy mặt thì lấy hộp lớn nhất chứa tâm mặt. Mất mặt thì lấy hộp có IoU ≥ `min_iou` với hộp cuối của người dùng và không chứa tâm mặt người khác. Các hộp `person` khác bị bỏ.
  - Tay: mất mặt và không có dáng của người dùng thì bỏ hết. Còn lại giữ nguyên, Task 5 lọc tiếp.
- `FaceAnalysis`: `c` và `p` gọi thêm `tracker.restart()`. Chưa có mốc mà `lost_for(now) >= absent_s` thì gọi `tracker.restart()` và `calibration.restart()`.
- `main._analysis` tạo một `PrimaryTracker(config.primary_person, config.behavior.absent_s)` dùng chung cho bộ nhận mặt và `FaceAnalysis`. `scripts/record_lip_words.py` vẫn dùng `FaceDetector` như cũ.

- [ ] **Step 1: Viết test**

| Test | Khẳng định |
| --- | --- |
| `test_own_pose`, `test_own_person` | Mỗi luật ở trên một ca đúng, một ca sai, gồm ca hộp người lạ chứa tâm mặt người lạ |
| `test_alone_scene_is_identical` | Cờ tắt: `own(sighting)` bằng `Scene` dựng từ cùng dữ liệu, kể cả khi có 4 bàn tay |
| `test_absent_while_stranger_stays` (`test_people.py`) | Luồng đầy đủ `FaceAnalysis` + `build_monitor`: lấy mốc xong, `BIG` vào có cả hộp `person` và dáng, người dùng rời: nhãn là ABSENT trong khoảng 3–4,5 giây và giữ suốt 30 giây |
| `test_back_without_recalibration` | Tiếp ca trên: người dùng về chỗ cũ, nhãn hết ABSENT trong 1 giây, `baseline` không đổi |
| `test_turned_away_is_not_absent` | Mất mặt, dáng còn ở chỗ cũ, `BIG` ngồi cạnh: 10 giây không có ABSENT |
| `test_recalibrate_with_two_people` (Review Focus 4) | Bấm `c` khi có `FAR` và `ME`, rồi `p`: cả hai lần đều bám `ME` |
| `test_lost_during_calibration` (`test_calibration.py`) | Mất mặt 3,1 giây khi đang lấy mốc: `progress` về 0 và chọn lại người |

- [ ] **Step 2:** Chạy → hỏng. Sửa `test_scene.py` cho kiểu trả về mới, không đổi ý nghĩa các khẳng định cũ.
- [ ] **Step 3:** Viết code. KIỂM TRA.
- [ ] **Step 4: Chứng minh một mình không đổi.** Viết script tạm trong scratchpad, chạy ở commit `22ad4b0` (dùng `git archive`) và ở nhánh, rồi so:
  - Bốn tệp trong `recordings/`: chuỗi `(now, activity, score)` qua `replay.play` giống hệt.
  - 90 khung vẽ một mặt có nhiễu, model thật: `FaceDetection.points` của `FaceDetector` và `PrimaryFaceDetector` bằng nhau (`np.array_equal`).
- [ ] **Step 5:** Commit "Báo vắng khi chỉ còn người khác trong khung".

### DỪNG 1

Báo số liệu Step 4. Lệnh mở bản trên nhánh: `cd` vào worktree rồi `python3 tasks.py run`; bản này dùng chung dữ liệu người dùng với bản chính. Việc cho người dùng thử: ngồi một mình như thường; nhờ một người ngồi cạnh rồi rời ghế, quá 3 giây phải thấy Vắng mặt; quay lại chỗ cũ; quay lại khi không có ai và ngồi lệch. Nói rõ tay và đồ vật của người kia **chưa** được lọc ở bước này.

---

# BƯỚC 2: Tay và vật theo chủ

### Task 4: Nhận 2 dáng, 4 tay khi có người khác

**Files:** Modify `detectors/landmarker.py`, `pose.py`, `hand.py`, `scene.py`, `analysis.py`, `settings.py`, `config/default.yaml`, `tests/test_activity_detectors.py`, `tests/test_scene.py`.

**Interfaces, produces:**

```python
PoseDetector(config: SensorSettings, count: int = 1).detect(...) -> tuple[Pose, ...]
HandDetector(config: SensorSettings, count: int = 2).detect(...) -> tuple[Hand, ...]
SceneDetector(..., worker=None, crowd: tuple[Detector, Detector] | None = None)  # (dáng, tay)
SceneDetector.crowded: bool = False
build_scene(config: SensorSettings, primary: PrimarySettings) -> SceneDetector
PrimarySettings.max_poses: int; .max_hands: int; .hand_wrist_distance: float
```

- [ ] **Step 1: Viết test**
  - `test_two_poses`: kết quả giả có 2 dáng thì trả 2; dáng không có mốc nào đủ rõ bị bỏ; `create_from_options` nhận `num_poses=2`, `num_hands=4`.
  - `test_crowd_models_only_when_needed`: 24 khung với `crowded=False` không gọi bộ đông người lần nào; bật `crowded` thì chỉ bộ đông người chạy, nhịp không đổi; tắt lại thì về bộ cũ.
  - `test_analysis_passes_the_flag`: sau `tracker.observe`, `scene_detector.crowded` của khung sau bằng `tracker.accompanied`.
  - `close()` đóng cả bốn model và YOLO, kể cả khi một model lỗi.
  - `max_poses=0`, `max_hands=2.5`, `hand_wrist_distance=0` bị báo `ValueError`.
- [ ] **Step 2:** Chạy → hỏng. **Step 3:** Viết code. Cập nhật các test cũ theo kiểu trả về `tuple`. **Step 4:** KIỂM TRA.
- [ ] **Step 5:** Đo và ghi lại: thời gian mở app trước và sau khi thêm hai model; ms mỗi lần chạy dáng và tay ở hai chế độ. Commit "Nhận thêm dáng và tay khi có người khác".

### Task 5: Lọc tay và vật

**Files:** Modify `detectors/ownership.py`, `detectors/primary_person.py`, `activity/geometry.py` (đổi `_gap` thành `gap` công khai), `tests/test_ownership.py`, `tests/test_people.py`.

**Interfaces, produces:**

```python
def own_hands(hands: Sequence[Hand], mine: Pose | None, others: Sequence[Pose],
              my_box: Box | None, other_boxes: Sequence[Box],
              distance: float) -> tuple[Hand, ...]
def own_objects(objects: Sequence[ObjectBox], mine: Sequence[Box],
                others: Sequence[Box]) -> tuple[ObjectBox, ...]
# mine, others: hộp mặt và cổ tay; cổ tay là hộp suy biến (x, y, x, y)
```

**Quyết định:** cổ tay của bàn tay là `points[0]`. Ba luật của `own_hands` theo đúng thứ tự trong spec; "gần cổ tay nào" nghĩa là trong `distance`. `own_objects` bỏ vật khi `gap` nhỏ nhất tới `others` nhỏ hơn hẳn tới `mine`; bằng nhau thì giữ. Không áp dụng cho `person`.

- [ ] **Step 1: Viết test**
  - `test_own_hands`, tham số hóa: gần cổ tay tôi → giữ; gần cổ tay người kia hơn → bỏ; không gần ai và chỉ trong hộp tôi → giữ; trong cả hai hộp → bỏ; không có hộp → bỏ.
  - `test_own_objects`: điện thoại cạnh cổ tay người kia → bỏ; cạnh cổ tay tôi → giữ; sách trên bàn người kia → bỏ.
  - `test_neighbour_gestures_are_ignored` (`test_people.py`), tham số hóa: người kia cầm `cell phone`, `apple`, `cup`, để tay lên mặt họ, và viết. Sau 5 giây nhãn của người dùng là WORKING_SCREEN. Cùng cảnh nhưng đồ vật và tay thuộc người dùng thì ra USING_PHONE, EATING, DRINKING, HAND_ON_FACE, WRITING.
  - `test_pose_noise_does_not_trigger`: người dùng ngồi thẳng, cờ bật, mốc dáng nhiễu Gauss σ = 0,0103 trong 60 giây: không có SLEEPING hay STRETCHING. Nếu hỏng thì lọc dáng bằng `OneEuroFilter`.
- [ ] **Step 2:** Chạy → hỏng. **Step 3:** Viết code, `own` gọi hai hàm khi cờ bật. **Step 4:** KIỂM TRA, chạy lại Step 4 của Task 3.
- [ ] **Step 5:** Trên bốn bản ghi, báo tỉ lệ bàn tay được giữ nếu ép cờ bật. Đây là số đo rủi ro mất tay của chính người dùng; dưới 80% thì chỉnh `hand_wrist_distance` và ghi căn cứ vào chú thích YAML. Commit "Chỉ dùng tay và vật của người dùng".

### DỪNG 2

Việc thử: người bên cạnh cầm điện thoại, ăn, chống cằm trong khi bạn làm việc; rồi đổi vai.

---

# BƯỚC 3: Hiển thị và ghi nhận

### Task 6: Số người, lý do nói chuyện, tệp ghi

**Files:** Modify `detectors/primary_person.py`, `analysis.py`, `behavior/monitor.py`, `activity/recognizer.py`, `activity/config.py`, `config/default.yaml`, `storage/recording.py`, `tests/test_activities.py`, `tests/test_replay.py`, `tests/test_primary_person.py`.

**Interfaces, produces:**

```python
PrimaryTracker.others: int      # 0 khi cờ tắt; cờ bật thì max(1, mặt khác, dáng khác, person khác)
AnalysisResult.others: int = 0
AnalysisResult.other_faces: tuple[Box, ...] = ()
BehaviorMonitor.update(..., scene=None, beside: bool = False)   # Thấy mặt người khác
ActivityInput.beside: bool = False
ActivitySettings.beside_reason: str   # YAML: "Đang nói chuyện với người bên cạnh"
Entry.others: int = 0
```

- [ ] **Step 1: Viết test**
  - TALKING với `beside=True` có `reasons == ["Đang nói chuyện với người bên cạnh"]`; `beside=False` giữ lý do cũ; hành động khác không đổi lý do.
  - `others`: một người quay ngang chỉ có hộp `person` vẫn đếm là 1 và `other_faces == ()`.
  - Ghi rồi đọc lại giữ `others`. Dòng JSON có khóa `others` ở cấp dòng, `scene` không có khóa mới, không chứa tọa độ mặt người khác.
  - `test_version_one_is_still_readable` và `tests/samples/session.jsonl` vẫn đọc được với `others == 0` (Review Focus 5).
- [ ] **Step 2:** Chạy → hỏng. **Step 3:** Viết code. **Step 4:** KIỂM TRA.
- [ ] **Step 5:** Đọc một tệp vừa ghi bằng mã trong `baseline/luat_buoc_A.zip` (giải nén vào scratchpad) → không lỗi. Commit "Ghi số người khác trong khung".

### Task 7: Nhật ký và báo cáo

**Files:** Modify `storage/journal.py`, `storage/report.py`, `app.py`, `replay.py`, `main.py`, `tests/test_journal.py`, `tests/test_replay.py`.

**Interfaces, produces:**

```python
# journal.py: bảng context_events(session_id, context, start_ts, end_ts, others)
OTHER_PERSON = "OTHER_PERSON_PRESENT"
ActivityJournal.update(result, score, now, others: int = 0) -> bool
ActivityJournal.company: Company
@dataclass(frozen=True)
class Company:
    seconds: float               # Thời gian có người khác
    score_with: float | None     # Trung bình theo thời gian, bỏ mức ABSENT
    score_alone: float | None
# report.py
def describe_company(company: Company) -> str | None   # None khi seconds == 0
# replay.py
def replay(...) -> tuple[list[Event], Company]
def describe_replay(events: list[Event], company: Company, config: Settings) -> str
```

Chữ in ra: `  Có người khác bên cạnh: 12 phút · điểm 71 khi có người, 78 khi một mình`. Thiếu một vế thì ghi `chưa có`.

- [ ] **Step 1: Viết test**
  - 10 giây một mình điểm 80, 20 giây có 1 người điểm 60, 5 giây có 2 người điểm 60: `context_events` có 2 dòng, `others` là 1 và 2; `company == Company(25, 60, 80)` với sai số 0,1.
  - Lúc ABSENT còn người khác: `seconds` vẫn tăng, hai điểm không đổi.
  - `interrupt()` đóng đoạn đang mở; khoảng tạm dừng không được cộng.
  - Mở cơ sở dữ liệu tạo bằng `SCHEMA` cũ, không có bảng mới: ghi được, dữ liệu cũ còn nguyên (Review Focus 5).
  - `--replay` in dòng này khi bản ghi có người khác, và không in với tệp mẫu.
- [ ] **Step 2:** Chạy → hỏng. **Step 3:** Viết code; `app._record` truyền `result.others`. **Step 4:** KIỂM TRA. Commit "Báo cáo thời gian có người bên cạnh".

### Task 8: Hiển thị

**Files:** Create `ui/people.py`, `tests/test_people_overlay.py`. Modify `ui/overlay.py`.

**Interfaces, produces:**

```python
def people_text(result: AnalysisResult) -> str | None
def draw_others(region: Frame, faces: Sequence[Box]) -> None   # Viền xám mờ, 1 px, không chữ
```

- [ ] **Step 1: Viết test**
  - `people_text`: `others=1` → `"2 người trong khung · đang theo dõi bạn"`; `others=3` → `"4 người…"`; nhãn ABSENT và `others ≥ 1` → `"Chưa thấy bạn · ngồi lại chỗ cũ hoặc bấm C"`; `others=0` hoặc chưa có mốc → `None`.
  - Có banner cảnh báo thì banner đó được vẽ, không phải dòng số người.
  - `draw_others` chỉ đổi pixel ở viền và chỉ dùng màu xám; không có mặt khác thì ảnh không đổi. Khung màu quanh người dùng vẽ sau cùng.
- [ ] **Step 2:** Chạy → hỏng. **Step 3:** Viết code, dùng lại `_banner`. **Step 4:** KIỂM TRA.
- [ ] **Step 5:** Dựng ảnh cửa sổ bằng `Overlay.render` với mặt vẽ cho ba cảnh: một mình, hai người, vắng còn người khác. Xem ảnh rồi gửi người dùng. Commit "Hiện số người và viền xám".

### DỪNG 3

Gửi ba ảnh trên. Việc thử: xem dòng số người, viền xám, bấm `q` và đọc báo cáo.

---

# BƯỚC 4: Kiểm thử và đo

### Task 9: Nhãn phím 7 và kịch bản ghi

**Files:** Modify `storage/labels.py`, `storage/recording.py`, `evaluation.py`, `docs/ghi-kich-ban.md`, `tests/test_evaluation.py`, `tests/test_replay.py`.

**Interfaces, produces:** `TrueLabel.ABSENT = "ABSENT"`, tên "Vắng mặt", phím `7`. Trong JSONL ghi `"label": "OTHER", "away": true`; đọc lại thành `TrueLabel.ABSENT`. `CLASSES` thêm `ABSENT`.

- [ ] **Step 1: Viết test:** phím `7` ghi và đọc lại đúng; dòng JSON đúng dạng trên; giây có nhãn thật ABSENT mà app báo ABSENT được tính đúng ở precision và recall; các phím 0–6 không đổi.
- [ ] **Step 2:** Chạy → hỏng. **Step 3:** Viết code. **Step 4:** Thêm bốn kịch bản vào tài liệu: 11 người đi ngang (`0`), 12 người ngồi cạnh (`0`), 13 bạn rời ghế còn người kia ở lại (`0`, rồi `7` ngay trước khi đứng dậy, `0` khi đã ngồi lại), 14 người kia cầm điện thoại hoặc ăn (`0`). Nhắc xin phép người được quay.
- [ ] **Step 5:** KIỂM TRA; đọc tệp có nhãn 7 bằng mã trong `luat_buoc_A.zip` → không lỗi. Commit "Thêm nhãn Vắng mặt".

### Task 10: Kịch bản tổng hợp, FPS, README

**Files:** Modify `tests/test_people.py`, `README.md`, `docs/huong-dan-chi-tiet.md`.

- [ ] **Step 1:** Soát `test_people.py` đủ bốn kịch bản trong spec; thêm `test_passer_by`: người lạ đi từ mép trái tới sát mặt người dùng rồi quay ra trong 3 giây, mặt to hơn mặt người dùng nhưng không che: mọi khung `features` là của người dùng, nhãn không đổi.
- [ ] **Step 2: Đo FPS** bằng script tạm trong scratchpad, cùng máy, so commit `22ad4b0` với nhánh. Camera giả 30 FPS phát cảnh vẽ: một mình, hai người, người dùng vắng còn người kia. Mỗi cảnh 15 giây, xen kẽ cũ và mới, 2 lượt. Ghi FPS và ms từng giai đoạn.
- [ ] **Step 3:** Cảnh nào giảm quá 10% thì tăng `scan_every_n` lên 15 rồi 20 và đo lại; vẫn quá thì dừng, báo người dùng kèm số đo.
- [ ] **Step 4:** README: thay dòng "**Một người**" ở Giới hạn bằng các giới hạn trong spec; Quyền riêng tư thêm: chỉ dùng vị trí và cỡ mặt, không nhận dạng khuôn mặt, chỉ lưu số người khác và khoảng thời gian; bảng cấu hình thêm `primary_person`; thêm hai module vào bảng Kiến trúc; thêm bảng FPS kèm ngày đo và ghi rõ là cảnh vẽ. Hướng dẫn chi tiết: cách bám bằng IoU kèm ví dụ 200×250 px lệch 20 px ≈ 0,82, và checklist tự thử.
- [ ] **Step 5:** KIỂM TRA, chạy lại Step 4 của Task 3. Commit "Kiểm thử nhiều người và cập nhật tài liệu".

### DỪNG 4

Soát toàn nhánh (superpowers:requesting-code-review), kiểm chứng lần cuối (superpowers:verification-before-completion), rồi hỏi người dùng trước khi merge hoặc mở PR. Số FPS với người thật cần người dùng mở bảng hiệu năng bằng phím `f`.
