import os
import shutil
from pathlib import Path
from uuid import UUID


class Storage:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.is_remote = any(os.getenv(key, "").strip() for key in (
            "BLOB_STORE_ID", "BLOB_READ_WRITE_TOKEN", "VERCEL_BLOB_READ_WRITE_TOKEN",
        ))

    def prepare(self):
        if not self.is_remote:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def directory(self, document_id: str) -> Path | str:
        key = str(UUID(document_id))
        return f"documents/{key}" if self.is_remote else self.root / key

    def original(self, document_id: str) -> Path | str:
        if self.is_remote:
            return f"{self.directory(document_id)}/original"
        return self.directory(document_id) / "original"

    def report(self, document_id: str, report_id: str) -> Path | str:
        key = f"{UUID(report_id)}.pdf"
        if self.is_remote:
            return f"{self.directory(document_id)}/reports/{key}"
        return self.directory(document_id) / key

    def write(self, path: Path | str, content: bytes, content_type: str = "application/octet-stream") -> None:
        if self.is_remote:
            from vercel.blob import sync as blob

            blob.put_blob(str(path), content, access="private", content_type=content_type, add_random_suffix=False)
            return
        path.parent.mkdir(mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(content)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def read(self, path: Path | str) -> bytes:
        if self.is_remote:
            from vercel.blob import sync as blob

            return blob.get_blob(str(path), access="private").body
        return path.read_bytes()

    def remove(self, path: Path | str) -> None:
        if self.is_remote:
            from vercel.blob import sync as blob

            try:
                blob.delete_blob(str(path))
            except blob.BlobNotFoundError:
                pass
            return
        path.unlink(missing_ok=True)

    def stage_deletion(self, document_id: str) -> tuple[Path, Path] | None:
        active = self.directory(document_id)
        if not active.exists():
            return None
        tombstone = active.with_name(f".deleting-{active.name}")
        active.rename(tombstone)
        return active, tombstone

    def purge(self, path: Path | str) -> None:
        if self.is_remote:
            from vercel.blob import sync as blob

            prefix = f"{str(path).rstrip('/')}/"
            batch = []
            for item in blob.query_blobs(prefix=prefix):
                batch.append(item.pathname)
                if len(batch) == 1000:
                    blob.delete_blob(batch)
                    batch.clear()
            if batch:
                blob.delete_blob(batch)
            return
        shutil.rmtree(path)
