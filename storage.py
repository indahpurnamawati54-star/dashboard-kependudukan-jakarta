"""Dataset file storage using local uploads or configurable S3-compatible storage."""

from __future__ import annotations

import io
import os
from pathlib import Path
from uuid import uuid4

import boto3

from auth import require_role, setting


ALLOWED_SUFFIXES = {".csv", ".xlsx", ".xls", ".xlsm"}


def _backend() -> str:
    backend = (setting("STORAGE_BACKEND", "local") or "local").lower()
    if backend not in {"local", "s3"}:
        raise ValueError("STORAGE_BACKEND harus bernilai 'local' atau 's3'.")
    return backend


def _upload_directory() -> Path:
    configured = setting("UPLOAD_DIR")
    path = Path(configured) if configured else Path(__file__).resolve().parent / "data" / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _s3_client():
    if not setting("S3_BUCKET"):
        raise RuntimeError("S3_BUCKET wajib diatur saat STORAGE_BACKEND=s3.")
    options = {}
    endpoint = setting("S3_ENDPOINT_URL")
    region = setting("AWS_DEFAULT_REGION")
    access_key = setting("AWS_ACCESS_KEY_ID")
    secret_key = setting("AWS_SECRET_ACCESS_KEY")
    if endpoint:
        options["endpoint_url"] = endpoint
    if region:
        options["region_name"] = region
    if access_key:
        options["aws_access_key_id"] = access_key
    if secret_key:
        options["aws_secret_access_key"] = secret_key
    return boto3.client("s3", **options)


def save_dataset(dataset_id: str, filename: str, content: bytes) -> str:
    require_role("ADMIN")
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError("Format dataset harus CSV atau Excel (.xlsx, .xls, .xlsm).")
    storage_path = f"{dataset_id}{suffix}"
    if _backend() == "s3":
        _s3_client().upload_fileobj(
            io.BytesIO(content),
            setting("S3_BUCKET") or "",
            storage_path,
            ExtraArgs={"ContentType": _content_type(suffix)},
        )
    else:
        target = _upload_directory() / storage_path
        with target.open("xb") as file:
            file.write(content)
    return storage_path


def load_dataset(storage_path: str) -> bytes:
    require_role("ADMIN", "VIEWER")
    if _backend() == "s3":
        response = _s3_client().get_object(
            Bucket=setting("S3_BUCKET") or "", Key=storage_path
        )
        return response["Body"].read()
    target = (_upload_directory() / storage_path).resolve()
    if target.parent != _upload_directory().resolve():
        raise ValueError("Lokasi dataset tidak valid.")
    return target.read_bytes()


def delete_dataset_file(storage_path: str) -> None:
    require_role("ADMIN")
    if _backend() == "s3":
        _s3_client().delete_object(Bucket=setting("S3_BUCKET") or "", Key=storage_path)
        return
    target = (_upload_directory() / storage_path).resolve()
    if target.parent != _upload_directory().resolve():
        raise ValueError("Lokasi dataset tidak valid.")
    if target.exists():
        target.unlink()


def remove_saved_file(storage_path: str) -> None:
    """Clean up a stored file if metadata insertion fails."""
    require_role("ADMIN")
    if _backend() == "s3":
        _s3_client().delete_object(Bucket=setting("S3_BUCKET") or "", Key=storage_path)
        return
    target = (_upload_directory() / storage_path).resolve()
    if target.parent == _upload_directory().resolve() and target.exists():
        target.unlink()


def _content_type(suffix: str) -> str:
    if suffix == ".csv":
        return "text/csv"
    return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def new_dataset_id() -> str:
    return str(uuid4())


def original_filename(filename: str) -> str:
    return os.path.basename(filename.replace("\\", "/"))
