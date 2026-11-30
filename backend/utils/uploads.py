"""
WORKZONE - Upload validation helpers

Central place for the rules every file-upload endpoint must follow:
  - extension allow-list (never trust the client's Content-Type header)
  - maximum file size
  - a safe, forced Content-Type derived from the extension so a file can
    never be stored as text/html (stored-XSS vector on the storage domain)
  - a sanitized display filename (no path segments, no control characters)

Used by: assignments (work documents), employees (documents), settings (logo).
"""
from werkzeug.utils import secure_filename

# Extensions accepted for document uploads (PDF + images only).
DOCUMENT_EXTENSIONS = frozenset({"pdf", "jpg", "jpeg", "png"})

# Extensions accepted for inline images (logo, photos). SVG deliberately
# excluded: SVG can carry scripts and would execute on the storage domain.
IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png"})

# Forced Content-Type per extension - the browser-facing type is always
# derived from the extension, never from the client-supplied header.
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}

# Size limits (bytes). Override with WORKZONE_MAX_UPLOAD_MB if needed.
import os as _os

try:
    MAX_DOCUMENT_BYTES = int(float(_os.getenv("WORKZONE_MAX_UPLOAD_MB", "10")) * 1024 * 1024)
except (TypeError, ValueError):
    MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAX_IMAGE_BYTES = min(MAX_DOCUMENT_BYTES, 5 * 1024 * 1024)


def file_extension(filename):
    """Lower-case extension without the dot, or '' when there is none."""
    if not filename or "." not in filename:
        return ""
    return filename.rsplit(".", 1)[-1].lower()


def safe_display_name(filename, max_length=120):
    """Sanitize a filename for storage/DB display (never used for the path)."""
    if not filename:
        return "file"
    # secure_filename strips path components, control chars and weird unicode
    cleaned = secure_filename(filename) or "file"
    return cleaned[:max_length]


def validate_upload(file, extensions=DOCUMENT_EXTENSIONS, max_bytes=MAX_DOCUMENT_BYTES):
    """
    Validate an incoming Werkzeug FileStorage.

    Returns (ext, error) - ext is the lower-case extension when valid,
    error is a human-readable message when invalid (ext is then None).
    Never raises, never reads the whole file into memory twice.
    """
    if file is None or not getattr(file, "filename", None):
        return None, "No file provided"

    ext = file_extension(file.filename)
    if not ext:
        return None, "File has no extension"
    if ext not in extensions:
        allowed = ", ".join(sorted(e.upper() for e in extensions))
        return None, f"Invalid file type '.{ext}' - only {allowed} allowed"

    # Seek to the end to measure the size without reading everything.
    try:
        pos = file.stream.tell()
        file.stream.seek(0, 2)
        size = file.stream.tell()
        file.stream.seek(pos)
    except Exception:
        size = None
    if size is not None and size > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        return None, f"File is too large (max {limit_mb} MB)"
    if size == 0:
        return None, "File is empty"

    return ext, None


def content_type_for(ext):
    """Forced, safe Content-Type for a known extension."""
    return CONTENT_TYPES.get(ext, "application/octet-stream")


def validate_and_read(file, extensions=DOCUMENT_EXTENSIONS, max_bytes=MAX_DOCUMENT_BYTES):
    """
    Validate then read the file bytes.

    Returns (ext, content_type, data, error). On failure data/content_type
    are None and error explains why.
    """
    ext, error = validate_upload(file, extensions=extensions, max_bytes=max_bytes)
    if error:
        return None, None, None, error
    data = file.read()
    if not data:
        return None, None, None, "File is empty"
    if len(data) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        return None, None, None, f"File is too large (max {limit_mb} MB)"
    return ext, content_type_for(ext), data, None
