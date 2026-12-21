"""
Library:        lib_bejson_Management_media
Family:         Management
Description:    Unified Media registry backed by Content/Media/MFDB.
                Tracks local uploads (with SHA-256 hash and optional WebP
                conversion via Pillow) and external media (YouTube / image URLs)
                in a single Media entity with primary key media_id.
Version:        3.0.0
Date:           2026-12-05
Author:         Elton Boehnen
Contact:        eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  c634f414-ad1a-42ce-a2cc-c3299296068b
"""

import hashlib
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

LIB_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.normpath(os.path.join(LIB_DIR, "..", "Core"))
if CORE_DIR not in sys.path:
    sys.path.append(CORE_DIR)

import lib_bejson_Core_mfdb_core as MFDBCore

try:
    from PIL import Image
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False

MEDIA_FIELDS = [
    {"name": "media_id",         "type": "string"},
    {"name": "filename",         "type": "string"},
    {"name": "original_path",    "type": "string"},
    {"name": "file_type",        "type": "string"},
    {"name": "mime_type",        "type": "string"},
    {"name": "file_size_bytes",  "type": "integer"},
    {"name": "width",            "type": "integer"},
    {"name": "height",           "type": "integer"},
    {"name": "file_hash",        "type": "string"},
    {"name": "webp_path",        "type": "string"},
    {"name": "alt_text",         "type": "string"},
    {"name": "created_at",       "type": "string"},
    {"name": "external_url",     "type": "string"},
]

_IMAGE_MIME_PREFIXES = ("image/",)
_YOUTUBE_ID_PATTERNS = (
    r"(?:youtube\.com/watch\?v=|youtube\.com/embed/|youtu\.be/|youtube\.com/shorts/)([A-Za-z0-9_-]{11})",
)


def _compute_file_sha256(original_path: str) -> str:
    sha256_hasher = hashlib.sha256()
    with open(original_path, "rb") as media_file_handle:
        for byte_chunk in iter(lambda: media_file_handle.read(65536), b""):
            sha256_hasher.update(byte_chunk)
    return sha256_hasher.hexdigest()


def _generate_webp_variant(original_path: str, manifest_path: str) -> str:
    if not _PIL_AVAILABLE:
        return ""
    try:
        with Image.open(original_path) as source_image:
            webp_output_dir = Path(os.path.dirname(os.path.abspath(manifest_path))) / "media"
            webp_output_dir.mkdir(parents=True, exist_ok=True)
            file_stem = Path(original_path).stem
            webp_output_path = webp_output_dir / f"{file_stem}.webp"
            source_image.save(webp_output_path, "WEBP", quality=85)
            return str(webp_output_path.resolve())
    except Exception:
        return ""


def _extract_youtube_video_id(source_url: str) -> Optional[str]:
    for pattern_regex in _YOUTUBE_ID_PATTERNS:
        regex_match = re.search(pattern_regex, source_url)
        if regex_match:
            return regex_match.group(1)
    return None


def management_media_add(
    manifest_path: str,
    filename: str,
    original_path: str,
    file_type: str = "document",
    mime_type: Optional[str] = None,
    file_size_bytes: Optional[int] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    alt_text: Optional[str] = None,
) -> str:
    media_id = str(uuid.uuid4())
    created_at_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    file_hash = _compute_file_sha256(original_path) if os.path.exists(original_path) else ""
    webp_path = ""
    if mime_type and mime_type.startswith(_IMAGE_MIME_PREFIXES) and os.path.exists(original_path):
        webp_path = _generate_webp_variant(original_path, manifest_path)

    MFDBCore.mfdb_core_add_entity_record_by_name(manifest_path, "Media", {
        "media_id": media_id,
        "filename": filename,
        "original_path": original_path,
        "file_type": file_type,
        "mime_type": mime_type,
        "file_size_bytes": file_size_bytes,
        "width": width,
        "height": height,
        "file_hash": file_hash,
        "webp_path": webp_path,
        "alt_text": alt_text or "",
        "created_at": created_at_iso,
        "external_url": "",
    })
    return media_id


def management_media_add_external(
    manifest_path: str,
    media_type: str,
    source_url: str,
    title: str = "",
    alt_text: str = "",
) -> str:
    media_id = str(uuid.uuid4())
    created_at_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if media_type == "youtube":
        video_id = _extract_youtube_video_id(source_url)
        if not video_id:
            raise ValueError(f"Could not extract a YouTube video ID from: {source_url}")
        normalized_url = f"https://www.youtube.com/watch?v={video_id}"
        display_name = title or video_id
        record_payload = {
            "media_id": media_id, "filename": display_name, "original_path": "",
            "file_type": "youtube", "mime_type": "video/youtube",
            "file_size_bytes": None, "width": None, "height": None,
            "file_hash": "", "webp_path": "", "alt_text": alt_text,
            "created_at": created_at_iso, "external_url": normalized_url,
        }
    elif media_type == "external_image":
        display_name = title or source_url.rsplit("/", 1)[-1] or "external image"
        record_payload = {
            "media_id": media_id, "filename": display_name, "original_path": "",
            "file_type": "external_image", "mime_type": "image/external",
            "file_size_bytes": None, "width": None, "height": None,
            "file_hash": "", "webp_path": "", "alt_text": alt_text,
            "created_at": created_at_iso, "external_url": source_url,
        }
    else:
        raise ValueError(f"Unsupported external media_type: {media_type!r}")

    MFDBCore.mfdb_core_add_entity_record_by_name(manifest_path, "Media", record_payload)
    return media_id


def management_media_list(manifest_path: str) -> List[Dict[str, Any]]:
    return MFDBCore.mfdb_core_load_entity(manifest_path, "Media")


def management_media_get(manifest_path: str, media_id: str) -> Optional[Dict[str, Any]]:
    return MFDBCore.mfdb_core_get_entity_record_by_pk(manifest_path, "Media", "media_id", media_id)


def management_media_delete(manifest_path: str, media_id: str) -> bool:
    return MFDBCore.mfdb_core_remove_entity_record_by_pk(manifest_path, "Media", "media_id", media_id)
