"""
Library:        lib_bejson_Management_section_crud
Family:         Management
Description:    Generic CRUD helper for taxonomy-backed personal-management
                sections (Notes, Tasks, Links) and their category lookup tables.
Version:        1.0.0
Date:           2026-12-05
Author:         Elton Boehnen
Contact:        eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  8aa87ef1-1c23-4f6e-b3f5-a9149e663631
"""

import os
import sys
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

LIB_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.normpath(os.path.join(LIB_DIR, "..", "Core"))
if CORE_DIR not in sys.path:
    sys.path.append(CORE_DIR)

import lib_bejson_Core_mfdb_core as MFDBCore


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def management_section_item_add(
    manifest_path: str,
    entity_name: str,
    taxonomy_name: str,
    label_text: str,
    category_id: Optional[str] = None,
    extra_fields: Optional[Dict[str, Any]] = None,
) -> str:
    item_id = str(uuid.uuid4())
    record_payload: Dict[str, Any] = {
        "taxonomy": taxonomy_name,
        "type": None,
        "category": category_id,
        "id": item_id,
        "label": label_text,
        "idx_position": 0,
        "idx_sorting": "default",
        "active": True,
        "hidden": False,
        "created_at": _utc_now_iso(),
    }
    if extra_fields:
        record_payload.update(extra_fields)
    MFDBCore.mfdb_core_add_entity_record_by_name(manifest_path, entity_name, record_payload)
    return item_id


def management_section_item_list(manifest_path: str, entity_name: str) -> List[Dict[str, Any]]:
    return MFDBCore.mfdb_core_load_entity(manifest_path, entity_name)


def management_section_item_update(
    manifest_path: str, entity_name: str, item_id: str, update_fields: Dict[str, Any]
) -> bool:
    return MFDBCore.mfdb_core_update_entity_record_bulk_by_pk(
        manifest_path, entity_name, "id", item_id, update_fields
    )


def management_section_item_delete(manifest_path: str, entity_name: str, item_id: str) -> bool:
    return MFDBCore.mfdb_core_remove_entity_record_by_pk(manifest_path, entity_name, "id", item_id)


def management_section_category_add(
    manifest_path: str, category_entity_name: str, category_name: str
) -> str:
    category_id = str(uuid.uuid4())
    MFDBCore.mfdb_core_add_entity_record_by_name(
        manifest_path,
        category_entity_name,
        {
            "cat_id": category_id,
            "cat_name": category_name,
            "cat_created_at": _utc_now_iso(),
        },
    )
    return category_id


def management_section_category_list(
    manifest_path: str, category_entity_name: str
) -> List[Dict[str, Any]]:
    return MFDBCore.mfdb_core_load_entity(manifest_path, category_entity_name)


def management_section_category_delete(
    manifest_path: str,
    category_entity_name: str,
    item_entity_name: str,
    category_id: str,
) -> bool:
    removed = MFDBCore.mfdb_core_remove_entity_record_by_pk(
        manifest_path, category_entity_name, "cat_id", category_id
    )
    if not removed:
        return False
    for item_record in MFDBCore.mfdb_core_load_entity(manifest_path, item_entity_name):
        if item_record.get("category") == category_id:
            MFDBCore.mfdb_core_update_entity_record_by_pk(
                manifest_path, item_entity_name, "id", item_record["id"], "category", None
            )
    return True
