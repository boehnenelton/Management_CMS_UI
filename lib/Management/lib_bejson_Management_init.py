"""
Library:         lib_bejson_Management_init
Family:          management_cms
Description:     Centralized initialization for all CMS MFDB manifests under
                 Content/ (Category, Page + PageSeo + LandingSection + NavLink,
                 Post + Tag, Media) and Section V audit hooks.
Version:         3.0.0
Library_Version: 003
Date:            2026-12-05
Author:          Elton Boehnen
Contact:         eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator:  Elton Boehnen
RELATIONAL_ID:   0a623511-c7d5-42bf-8ed0-12759518e2ce
"""

import os
import sys
from typing import Any, Dict

LIB_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.normpath(os.path.join(LIB_DIR, "..", "Core"))
for search_dir in (CORE_DIR, LIB_DIR):
    if search_dir not in sys.path:
        sys.path.append(search_dir)

import lib_bejson_Core_mfdb_core as MFDBCore
import lib_bejson_Management_scaffold_taxonomy as WebFrameworkTaxonomy

from lib_bejson_Management_taxonomy import CATEGORY_FIELDS, TAG_FIELDS
from lib_bejson_Management_content import PAGE_FIELDS, PAGE_SEO_FIELDS, POST_FIELDS
from lib_bejson_Management_landing import LANDING_SECTION_FIELDS
from lib_bejson_Management_nav import NAV_LINK_FIELDS
from lib_bejson_Management_media import MEDIA_FIELDS

_MFDB_LAYOUT = {
    "category": {
        "root": "Content/Category/MFDB",
        "db_name": "management_cms_category",
        "entities": [
            {"name": "Category", "fields": CATEGORY_FIELDS, "primary_key": "id"},
        ],
    },
    "page": {
        "root": "Content/Page/MFDB",
        "db_name": "management_cms_page",
        "entities": [
            {"name": "Page", "fields": PAGE_FIELDS, "primary_key": "id"},
            {"name": "PageSeo", "fields": PAGE_SEO_FIELDS, "primary_key": "seo_id"},
            {"name": "LandingSection", "fields": LANDING_SECTION_FIELDS, "primary_key": "section_id"},
            {"name": "NavLink", "fields": NAV_LINK_FIELDS, "primary_key": "nav_id"},
        ],
    },
    "post": {
        "root": "Content/Post/MFDB",
        "db_name": "management_cms_post",
        "entities": [
            {"name": "Post", "fields": POST_FIELDS, "primary_key": "id"},
            {"name": "Tag", "fields": TAG_FIELDS, "primary_key": "id"},
        ],
    },
    "media": {
        "root": "Content/Media/MFDB",
        "db_name": "management_cms_media",
        "entities": [
            {"name": "Media", "fields": MEDIA_FIELDS, "primary_key": "media_id"},
        ],
    },
}


def management_cms_init(
    project_root: str,
    root_manifest_path: str,
    taxonomy_prefix: str = "",
) -> Dict[str, str]:
    manifest_map: Dict[str, str] = {}
    existing_taxonomies = None

    for section_name, section_spec in _MFDB_LAYOUT.items():
        taxonomy_key = f"{taxonomy_prefix}{section_name}"
        entity_root = os.path.join(project_root, section_spec["root"])
        manifest_path = os.path.join(entity_root, "104a.mfdb.bejson")
        is_newly_created = not os.path.exists(manifest_path)

        if is_newly_created:
            manifest_path = MFDBCore.mfdb_core_create_database(
                root_dir=entity_root,
                db_name=section_spec["db_name"],
                entities=section_spec["entities"],
                db_description=f"management_cms {section_name} entity - public hosting layer",
            )

        is_already_registered = False
        if not is_newly_created:
            if existing_taxonomies is None:
                existing_taxonomies = WebFrameworkTaxonomy.webframework_taxonomy_list_types(root_manifest_path)
            is_already_registered = any(
                taxonomy_row.get("taxonomy") == taxonomy_key for taxonomy_row in existing_taxonomies
            )

        if not is_already_registered:
            root_dir = os.path.dirname(root_manifest_path)
            try:
                stored_mfdb_path = os.path.relpath(manifest_path, root_dir)
            except ValueError:
                stored_mfdb_path = manifest_path
            WebFrameworkTaxonomy.webframework_taxonomy_register_type(
                root_manifest_path,
                taxonomy=taxonomy_key,
                type_="management_cms",
                category="public_hosting",
                label=section_name.capitalize(),
                mfdb_path=stored_mfdb_path,
            )

        manifest_map[taxonomy_key] = manifest_path

    return manifest_map


def management_cms_audit(manifest_path: str) -> Dict[str, Any]:
    sync_result = MFDBCore.mfdb_core_sync_all_counts(manifest_path)
    verify_result = MFDBCore.mfdb_core_deep_verify(manifest_path)
    heal_result = MFDBCore.mfdb_core_self_heal(manifest_path) if verify_result else None
    return {"sync": sync_result, "verify": verify_result, "heal": heal_result}
