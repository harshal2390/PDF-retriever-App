"""Supabase Storage: the only place that talks to the file store (D-006).

The bucket is private. The backend uses the secret key and only ever gives the
browser short-lived signed URLs:
- upload: a one-time URL for one exact path. The browser PUTs the file straight
  to Supabase, so large files never pass through our API.
- view: a GET link valid for 5 minutes, so a copied link soon stops working.

Supabase failures become a 502 ("storage not available") instead of a 500, so the
user knows to try again later.
"""

import logging

from storage3.exceptions import StorageApiError
from supabase import AsyncClient, acreate_client

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("documind")

VIEW_URL_SECONDS = 5 * 60
STORAGE_DOWN = "File storage is not available right now. Please try again."

# Created on first use and then reused, so all calls share one connection pool.
_client: AsyncClient | None = None


async def get_bucket():
    global _client
    if _client is None:
        settings = get_settings()
        _client = await acreate_client(settings.supabase_url, settings.supabase_service_key)
    return _client.storage.from_(get_settings().supabase_bucket)


async def create_upload_url(path: str) -> str:
    """A signed URL the browser can PUT one file to (Supabase keeps it valid for 2 hours)."""
    try:
        bucket = await get_bucket()
        return (await bucket.create_signed_upload_url(path))["signed_url"]
    except Exception:
        logger.exception("Storage: could not create an upload URL for %s", path)
        raise AppError(502, STORAGE_DOWN) from None


async def download_file(path: str) -> bytes:
    """The file's bytes. 400 if nothing was uploaded to this path yet."""
    try:
        bucket = await get_bucket()
        return await bucket.download(path)
    except StorageApiError as exc:
        if str(exc.status) == "404":
            raise AppError(400, "The file hasn't been uploaded yet. Please upload it again.") from None
        logger.exception("Storage: could not download %s", path)
        raise AppError(502, STORAGE_DOWN) from None
    except Exception:
        logger.exception("Storage: could not download %s", path)
        raise AppError(502, STORAGE_DOWN) from None


async def create_view_url(path: str, download_as: str | None = None) -> str:
    """A link valid for 5 minutes. With `download_as` the browser saves the file under
    that name (Word/Markdown/text); without it, a PDF opens in the browser tab."""
    try:
        bucket = await get_bucket()
        options = {"download": download_as} if download_as else {}
        return (await bucket.create_signed_url(path, VIEW_URL_SECONDS, options))["signedUrl"]
    except Exception:
        logger.exception("Storage: could not create a view URL for %s", path)
        raise AppError(502, STORAGE_DOWN) from None


async def delete_files(paths: list[str]) -> None:
    """Remove files. Called after the database rows are already deleted, so a storage
    failure is only logged: a leftover file costs a little space, but it must not stop
    the user from deleting a chat or document. Missing files are ignored by Supabase."""
    if not paths:
        return
    try:
        bucket = await get_bucket()
        await bucket.remove(paths)
    except Exception:
        logger.exception("Storage: could not delete %s", paths)
