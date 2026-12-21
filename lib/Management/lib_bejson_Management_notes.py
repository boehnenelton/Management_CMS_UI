"""
Library:        lib_bejson_Management_notes
Family:         Management
Description:    Notes section (Note + NoteCategory) thin adapter backed by
                lib_bejson_Management_section_crud.
Version:        3.0.0
Date:           2026-12-05
Author:         Elton Boehnen
Contact:        eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  8971aad0-962a-4c76-8645-a68e0afe405f
"""

from typing import Any, Dict, List, Optional
import lib_bejson_Management_section_crud as SectionCrud

NOTE_FIELDS = [
    {"name": "content", "type": "string"},
    {"name": "color",   "type": "string"},
]


def management_notes_add(manifest_path: str, title: str, content: str,
                         color: Optional[str] = None, category: Optional[str] = None) -> str:
    return SectionCrud.management_section_item_add(
        manifest_path, "Note", "note", title, category_id=category,
        extra_fields={"content": content, "color": color},
    )


def management_notes_list(manifest_path: str) -> List[Dict[str, Any]]:
    return SectionCrud.management_section_item_list(manifest_path, "Note")


def management_notes_update(manifest_path: str, note_id: str, **update_fields) -> bool:
    return SectionCrud.management_section_item_update(manifest_path, "Note", note_id, update_fields)


def management_notes_delete(manifest_path: str, note_id: str) -> bool:
    return SectionCrud.management_section_item_delete(manifest_path, "Note", note_id)


def management_notes_category_add(manifest_path: str, name: str) -> str:
    return SectionCrud.management_section_category_add(manifest_path, "NoteCategory", name)


def management_notes_category_list(manifest_path: str) -> List[Dict[str, Any]]:
    return SectionCrud.management_section_category_list(manifest_path, "NoteCategory")


def management_notes_category_delete(manifest_path: str, cat_id: str) -> bool:
    return SectionCrud.management_section_category_delete(manifest_path, "NoteCategory", "Note", cat_id)
