"""
EchoScan Edge – File Utilities
Handles upload I/O: saving, path resolution, validation, and cleanup.
"""

import uuid
from pathlib import Path

import aiofiles

from app.config import Settings
from app.utils.logger import logger


class FileUtils:
    """
    Manages temporary audio file storage for the analysis pipeline.
    Each uploaded file is stored with a UUID filename to avoid collisions.
    Files should be cleaned up after analysis is complete.
    """

    def __init__(self, settings: Settings):
        self.upload_dir = settings.UPLOAD_DIR
        self.max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        self.allowed_extensions = settings.ALLOWED_AUDIO_EXTENSIONS
        # Ensure upload directory exists
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def validate_extension(self, filename: str) -> None:
        """Raise ValueError if the file extension is not in the allowed set."""
        suffix = Path(filename).suffix.lower()
        if suffix not in self.allowed_extensions:
            raise ValueError(
                f"Unsupported file type '{suffix}'. "
                f"Allowed: {self.allowed_extensions}"
            )

    async def save_upload(self, file_bytes: bytes, original_filename: str) -> Path:
        """
        Save raw bytes to the uploads directory.
        Returns the absolute path to the saved file.

        Raises:
            ValueError: If file is too large or has a disallowed extension.
        """
        self.validate_extension(original_filename)

        if len(file_bytes) > self.max_bytes:
            raise ValueError(
                f"File too large: {len(file_bytes) / 1024 / 1024:.1f} MB "
                f"(max {self.max_bytes // 1024 // 1024} MB)"
            )

        # Build a unique file path to prevent race conditions
        unique_name = f"{uuid.uuid4().hex}.wav"
        dest_path = self.upload_dir / unique_name

        async with aiofiles.open(dest_path, "wb") as f:
            await f.write(file_bytes)

        logger.info("Saved upload -> %s (%d bytes)", dest_path, len(file_bytes))
        return dest_path

    def cleanup(self, file_path: Path) -> None:
        """
        Delete a temporary file after processing.
        Safe to call even if the file does not exist.
        """
        try:
            file_path.unlink(missing_ok=True)
            logger.debug("Cleaned up temp file: %s", file_path)
        except Exception as exc:  # pragma: no cover
            logger.warning("Could not delete temp file %s: %s", file_path, exc)
