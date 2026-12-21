"""
Library:        lib_bejson_Management_links
Family:         Management
Description:    Links section (Link + LinkCategory) thin adapter backed by
                lib_bejson_Management_section_crud.
Version:        4.0.0
Date:           2026-12-05
Author:         Elton Boehnen
Contact:        eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  154b9702-8d6b-404f-994f-c6faccbdc2f9
"""

from typing import Any, Dict, List, Optional
import lib_bejson_Management_section_crud as SectionCrud

LINK_FIELDS = [
    {"name": "url",         "type": "string"},
    {"name": "icon",        "type": "string"},
    {"name": "description", "type": "string"},
]


def management_links_add(manifest_path: str, title: str, url: str,
                         category: Optional[str] = None, icon: Optional[str] = None,
                         description: Optional[str] = None) -> str:
    return SectionCrud.management_section_item_add(
        manifest_path, "Link", "link", title, category_id=category,
        extra_fields={"url": url, "icon": icon, "description": description},
    )


def management_links_list(manifest_path: str) -> List[Dict[str, Any]]:
    return SectionCrud.management_section_item_list(manifest_path, "Link")


def management_links_update(manifest_path: str, link_id: str, **update_fields) -> bool:
    return SectionCrud.management_section_item_update(manifest_path, "Link", link_id, update_fields)


def management_links_delete(manifest_path: str, link_id: str) -> bool:
    return SectionCrud.management_section_item_delete(manifest_path, "Link", link_id)


def management_links_category_add(manifest_path: str, name: str) -> str:
    return SectionCrud.management_section_category_add(manifest_path, "LinkCategory", name)


def management_links_category_list(manifest_path: str) -> List[Dict[str, Any]]:
    return SectionCrud.management_section_category_list(manifest_path, "LinkCategory")


def management_links_category_delete(manifest_path: str, cat_id: str) -> bool:
    return SectionCrud.management_section_category_delete(manifest_path, "LinkCategory", "Link", cat_id)
