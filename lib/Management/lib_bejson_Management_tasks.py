"""
Library:        lib_bejson_Management_tasks
Family:         Management
Description:    Tasks section (TodoItem + TaskCategory) thin adapter backed by
                lib_bejson_Management_section_crud.
Version:        4.0.0
Date:           2026-12-05
Author:         Elton Boehnen
Contact:        eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  560e9e0a-273d-4394-9824-a907daf30d6c
"""

from typing import Any, Dict, List, Optional
import lib_bejson_Core_mfdb_core as MFDBCore
import lib_bejson_Management_section_crud as SectionCrud

TODO_ITEM_FIELDS = [
    {"name": "done",     "type": "boolean"},
    {"name": "priority", "type": "string"},
    {"name": "detail",   "type": "string"},
]


def management_tasks_add(manifest_path: str, text: str, priority: Optional[str] = None,
                         detail: Optional[str] = None, category: Optional[str] = None) -> str:
    return SectionCrud.management_section_item_add(
        manifest_path, "TodoItem", "task", text, category_id=category,
        extra_fields={"done": False, "priority": priority, "detail": detail},
    )


def management_tasks_list(manifest_path: str) -> List[Dict[str, Any]]:
    return SectionCrud.management_section_item_list(manifest_path, "TodoItem")


def management_tasks_update(manifest_path: str, todo_id: str, **update_fields) -> bool:
    return SectionCrud.management_section_item_update(manifest_path, "TodoItem", todo_id, update_fields)


def management_tasks_delete(manifest_path: str, todo_id: str) -> bool:
    return SectionCrud.management_section_item_delete(manifest_path, "TodoItem", todo_id)


def management_tasks_category_add(manifest_path: str, name: str) -> str:
    return SectionCrud.management_section_category_add(manifest_path, "TaskCategory", name)


def management_tasks_category_list(manifest_path: str) -> List[Dict[str, Any]]:
    return SectionCrud.management_section_category_list(manifest_path, "TaskCategory")


def management_tasks_category_delete(manifest_path: str, cat_id: str) -> bool:
    return SectionCrud.management_section_category_delete(manifest_path, "TaskCategory", "TodoItem", cat_id)


def management_tasks_toggle_done(manifest_path: str, todo_id: str) -> bool:
    todo_record = MFDBCore.mfdb_core_get_entity_record_by_pk(manifest_path, "TodoItem", "id", todo_id)
    if todo_record is None:
        return False
    return MFDBCore.mfdb_core_update_entity_record_by_pk(
        manifest_path, "TodoItem", "id", todo_id, "done", not bool(todo_record.get("done"))
    )
