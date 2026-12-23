"""Mọi thứ FocusCam lưu trên máy: liệt kê, xuất ra, xóa và tự xóa khi quá hạn."""

import csv
import io
import re
import shutil
import sqlite3
import time
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from ..errors import close_log, log_files
from ..files import TEMP_PREFIX
from ..settings import Settings
from .journal import SCHEMA

DAY = 86400.0
UPDATE_CHOICE = "update.json"
STAMP = re.compile(r"\d{8}_\d{6}")
README = """Dữ liệu FocusCam của bạn.

bang/*.csv      Nhật ký: phiên, hành động, điểm mỗi giây, cảnh báo, lần quay lại...
                Thời gian là số giây tính từ 01/01/1970 (giờ quốc tế).
tep/            Các tệp gốc: nhật ký SQLite, báo cáo, bản ghi số đo, mốc cá nhân.

Không có ảnh, video hay âm thanh, trừ khi bạn đã tự bật journal.save_snapshots.
"""


@dataclass(frozen=True)
class Place:
    """Một loại dữ liệu và chỗ của nó."""

    name: str
    path: Path
    files: tuple[Path, ...]

    @property
    def size(self) -> int:
        """Tổng dung lượng, byte."""
        return sum(p.stat().st_size for p in self.files)


@dataclass(frozen=True)
class Session:
    """Một phiên đã ghi; phiên bị ngắt giữa chừng lấy mẫu cuối làm lúc kết thúc."""

    id: int
    start: float
    end: float


def _found(folder: Path, *patterns: str) -> tuple[Path, ...]:
    return tuple(sorted(p for each in patterns for p in folder.glob(each)))


def _taken_at(path: Path) -> float:
    """Giờ ghi trong tên tệp; đổi tên mất giờ thì dùng giờ sửa tệp."""
    if stamp := STAMP.search(path.name):
        try:
            return time.mktime(time.strptime(stamp[0], "%Y%m%d_%H%M%S"))
        except ValueError:
            pass
    return path.stat().st_mtime


class MyData:
    """Chỉ đụng tới tệp đúng tên do FocusCam tạo, không xóa cả thư mục.

    storage.data_dir có thể trỏ vào thư mục người dùng để cả tệp khác.
    """

    def __init__(self, config: Settings, project: Path) -> None:
        self._cfg = config
        self._old = (project / "data", project / "reports")  # Bản trước khi chuyển chỗ

    def places(self) -> list[Place]:
        """Các loại dữ liệu đang có trên máy."""
        cfg, journal = self._cfg, self._cfg.journal
        root, db = cfg.data_dir, journal.path
        old, old_reports = self._old
        rows = [
            ("Nhật ký hành động và điểm", db.parent, (f"{db.name}*",)),
            ("Báo cáo", journal.reports_dir, ("phien_*.csv", "phien_*.txt")),
            ("Báo cáo đánh giá", journal.reports_dir, ("eval_*.md",)),
            ("Bản ghi số đo (phím R)", journal.recordings_dir, ("*.jsonl",)),
            ("Ảnh chụp", journal.snapshots_dir, ("*.jpg",)),
            ("Nhật ký lỗi", cfg.support.logs_dir, ("loi_*.log*",)),
            ("Mốc cá nhân", root, (cfg.calibration.path.name,)),
            (
                "Đo tốc độ và lựa chọn của bạn",
                root,
                (
                    cfg.performance.path.name,
                    cfg.privacy.consent_path.name,
                    UPDATE_CHOICE,
                ),
            ),
            ("Bản cũ trong thư mục cài", old, ("*.sqlite*", "*.json")),
            ("Báo cáo cũ trong thư mục cài", old_reports, ("phien_*",)),
        ]
        places = [Place(n, p, _found(p, *patterns)) for n, p, patterns in rows]
        folders = {p.path for p in places}
        temps = [t for f in folders for t in f.glob(f"{TEMP_PREFIX}*") if t.is_file()]
        places.append(Place("Tệp tạm", root, tuple(sorted(temps))))
        return [p for p in places if p.files]

    def _open(self, change: bool = True) -> sqlite3.Connection | None:
        path = self._cfg.journal.path
        if not path.exists():
            return None
        db = sqlite3.connect(path)
        if change:
            # Không có dòng này thì nội dung đã xóa vẫn nằm trong phần trống của tệp.
            db.execute("PRAGMA secure_delete = ON")
            db.executescript(SCHEMA)  # Tệp của bản cũ có thể thiếu bảng mới
        return db

    def sessions(self) -> list[Session]:
        """Mới nhất trước."""
        db = self._open()
        if db is None:
            return []
        try:
            rows = db.execute(
                "SELECT id, start, coalesce(end, (SELECT max(ts) FROM samples"
                " WHERE session_id = sessions.id), start)"
                " FROM sessions ORDER BY id DESC"
            ).fetchall()
        finally:
            db.close()
        return [Session(*row) for row in rows]

    @staticmethod
    def _tables(db: sqlite3.Connection) -> list[str]:
        sql = "SELECT name FROM sqlite_master WHERE type = 'table'"
        return [name for (name,) in db.execute(sql)]

    def _forget(self, session: Session) -> int:
        """Tệp của phiên: báo cáo theo số phiên, bản ghi và ảnh theo giờ."""
        cfg = self._cfg.journal
        files = list(_found(cfg.reports_dir, f"phien_{session.id}_*"))
        # Bản ghi bắt đầu trong phiên; dư 1 giây vì tên tệp không có phần lẻ.
        files += [
            p
            for p in (
                *_found(cfg.recordings_dir, "*.jsonl"),
                *_found(cfg.snapshots_dir, "*.jpg"),
            )
            if session.start - 1 <= _taken_at(p) <= session.end + 1
        ]
        for path in files:
            path.unlink(missing_ok=True)
        return len(files)

    def _drop(self, sessions: list[Session]) -> int:
        db = self._open()
        if db is None:
            return 0
        try:
            tables = [t for t in self._tables(db) if t != "sessions"]
            for s in sessions:
                for table in tables:
                    db.execute(f'DELETE FROM "{table}" WHERE session_id = ?', (s.id,))
                db.execute("DELETE FROM sessions WHERE id = ?", (s.id,))
            db.commit()
            db.execute("VACUUM")
        finally:
            db.close()
        # Xóa tệp sau cùng: nhật ký đang bị khóa thì dừng ở trên, chưa mất gì.
        return sum(self._forget(s) for s in sessions)

    def delete_session(self, number: int) -> int:
        """Xóa một phiên cùng báo cáo, bản ghi và ảnh của nó; trả số tệp đã xóa."""
        return self._drop([s for s in self.sessions() if s.id == number])

    def delete_all(self) -> int:
        """Xóa mọi thứ trong places(); trả số tệp đã xóa."""
        close_log()
        places, count = self.places(), 0
        folders = {p.path for p in places}
        for place in places:
            for path in place.files:
                path.unlink(missing_ok=True)
                count += 1
        # migrate() bị ngắt giữa chừng để lại thư mục này cạnh thư mục dữ liệu.
        root = self._cfg.data_dir
        for left in root.parent.glob(f".{root.name}-*"):
            if left.is_dir():
                shutil.rmtree(left)
        for folder in folders - {root, *self._old}:
            with suppress(OSError):  # Còn tệp lạ của người dùng thì giữ thư mục
                folder.rmdir()
        # Thư mục gốc phải còn, nếu không lần sau app lại chép dữ liệu cũ về.
        root.mkdir(parents=True, exist_ok=True)
        return count

    def purge(self, now: float) -> int:
        """Xóa phiên và tệp quá hạn privacy.keep_days; trả số phiên đã xóa."""
        limit = now - self._cfg.privacy.keep_days * DAY
        old = [s for s in self.sessions() if s.end < limit]
        if old:
            self._drop(old)
        cfg = self._cfg.journal
        for path in (
            *_found(cfg.reports_dir, "phien_*", "eval_*.md"),
            *_found(cfg.recordings_dir, "*.jsonl"),
            *_found(cfg.snapshots_dir, "*.jpg"),
            *log_files(self._cfg.support.logs_dir),
        ):
            if _taken_at(path) < limit and path.stat().st_mtime < limit:
                path.unlink(missing_ok=True)
        return len(old)

    def _sheets(self) -> Iterator[tuple[str, str]]:
        db = self._open(change=False)
        if db is None:
            return
        try:
            for table in self._tables(db):
                rows = db.execute(f'SELECT * FROM "{table}"')
                text = io.StringIO()
                writer = csv.writer(text)
                writer.writerow(column[0] for column in rows.description)
                writer.writerows(rows)
                yield table, text.getvalue()
        finally:
            db.close()

    def export(self, folder: Path) -> Path:
        """Gói mọi thứ vào một tệp zip trên máy, không gửi đi đâu."""
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / time.strftime("FocusCam_du_lieu_%Y%m%d_%H%M%S.zip")
        try:
            with ZipFile(path, "x", ZIP_DEFLATED) as out:
                out.writestr("DOC_TRUOC.txt", README)
                for table, text in self._sheets():
                    out.writestr(f"bang/{table}.csv", "\ufeff" + text)  # Excel cần BOM
                for i, place in enumerate(self.places()):
                    for file in place.files:
                        out.write(file, f"tep/{i}_{place.path.name}/{file.name}")
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return path
