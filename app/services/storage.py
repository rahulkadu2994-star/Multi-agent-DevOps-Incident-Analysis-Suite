from __future__ import annotations

import uuid
from pathlib import Path

from app.config import get_settings


class StorageService:
    def __init__(self) -> None:
        self.settings = get_settings()
        if self.settings.storage_backend == "local":
            Path(self.settings.local_upload_dir).mkdir(parents=True, exist_ok=True)

    def save(self, filename: str, content: bytes) -> tuple[str, str]:
        run_id = str(uuid.uuid4())
        safe_name = f"{run_id}_{Path(filename).name}"

        if self.settings.storage_backend == "gcs" and self.settings.gcs_bucket:
            try:
                uri = self._save_gcs(safe_name, content)
                return run_id, uri
            except ImportError:
                pass

        path = Path(self.settings.local_upload_dir) / safe_name
        path.write_bytes(content)
        return run_id, str(path)

    def read_text(self, uri: str) -> str:
        if uri.startswith("gs://"):
            return self._read_gcs(uri)
        return Path(uri).read_text(encoding="utf-8", errors="replace")

    def _save_gcs(self, name: str, content: bytes) -> str:
        from google.cloud import storage

        client = storage.Client(project=self.settings.gcp_project_id or None)
        bucket = client.bucket(self.settings.gcs_bucket)
        blob = bucket.blob(f"logs/{name}")
        blob.upload_from_string(content)
        return f"gs://{self.settings.gcs_bucket}/logs/{name}"

    def _read_gcs(self, uri: str) -> str:
        from google.cloud import storage

        # gs://bucket-name/path/to/object
        without_scheme = uri.removeprefix("gs://")
        bucket_name, _, blob_name = without_scheme.partition("/")
        client = storage.Client(project=self.settings.gcp_project_id or None)
        blob = client.bucket(bucket_name).blob(blob_name)
        return blob.download_as_text(encoding="utf-8")
