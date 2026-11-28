import os
import shutil
from pathlib import Path
from uuid import UUID


class Storage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def prepare(self):
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def directory(self, document_id: str) -> Path:
        return self.root / str(UUID(document_id))

    def original(self, document_id: str) -> Path:
        return self.directory(document_id) / "original"

    def report(self, document_id: str, report_id: str) -> Path:
        return self.directory(document_id) / f"{UUID(report_id)}.pdf"

    def write(self, path: Path, content: bytes) -> None:
        path.parent.mkdir(mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(content)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def stage_deletion(self, document_id: str) -> tuple[Path, Path] | None:
        active = self.directory(document_id)
        if not active.exists():
            return None
        tombstone = active.with_name(f".deleting-{active.name}")
        active.rename(tombstone)
        return active, tombstone

    @staticmethod
    def purge(path: Path) -> None:
        shutil.rmtree(path)
