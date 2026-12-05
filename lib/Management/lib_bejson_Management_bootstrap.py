"""
Library:        lib_bejson_Management_bootstrap.py
Family:         Management
Description:    Deploys the root scaffold and personal-management sections
                (Notes, Tasks, Links) under <app_root>/Content/. Public CMS
                entities (Category, Page/PageSeo/LandingSection/NavLink, Post/Tag,
                Media) are deployed cleanly by lib_bejson_Management_init.py.
Version:        6.0.0
Date:           2026-12-05
Author:         Elton Boehnen
Contact:        eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  0e437e68-9afc-4338-9ad6-b60d43b11ece
"""

import os
import sys
from typing import Any, Dict

LIB_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.normpath(os.path.join(LIB_DIR, "..", "Core"))
for search_dir in (CORE_DIR, LIB_DIR):
    if search_dir not in sys.path:
        sys.path.append(search_dir)

import lib_bejson_Management_scaffold as Scaffold
import lib_bejson_Management_scaffold_taxonomy as Taxonomy
from lib_bejson_Management_notes import NOTE_FIELDS
from lib_bejson_Management_tasks import TODO_ITEM_FIELDS
from lib_bejson_Management_links import LINK_FIELDS


def _relative_manifest_path(manifest_path: str, project_root_dir: str) -> str:
    try:
        return os.path.relpath(manifest_path, project_root_dir)
    except ValueError:
        return manifest_path


def management_bootstrap_deploy(app_root: str, app_name: str) -> Dict[str, Any]:
    root_deploy = Scaffold.webframework_scaffold_deploy(app_root, app_name)
    content_root = os.path.join(app_root, "Content")

    notes_deploy = Scaffold.webframework_scaffold_deploy_taxonomy_mfdb(
        root_deploy["manifest_path"], content_root, "Notes", "Note", NOTE_FIELDS,
        mfdb_subfolder="MFDB", prepend_common_fields=True,
    )
    tasks_deploy = Scaffold.webframework_scaffold_deploy_taxonomy_mfdb(
        root_deploy["manifest_path"], content_root, "Tasks", "TodoItem", TODO_ITEM_FIELDS,
        mfdb_subfolder="MFDB", prepend_common_fields=True,
        category_entity_name="TaskCategory",
    )
    links_deploy = Scaffold.webframework_scaffold_deploy_taxonomy_mfdb(
        root_deploy["manifest_path"], content_root, "Links", "Link", LINK_FIELDS,
        mfdb_subfolder="MFDB", prepend_common_fields=True,
    )

    project_root_dir = os.path.dirname(root_deploy["manifest_path"])
    for taxonomy_key, deploy_info, display_label in (
        ("note", notes_deploy, "Notes"),
        ("task", tasks_deploy, "Tasks"),
        ("link", links_deploy, "Links"),
    ):
        Taxonomy.webframework_taxonomy_register_type(
            root_deploy["manifest_path"],
            taxonomy=taxonomy_key,
            mfdb_path=_relative_manifest_path(deploy_info["manifest_path"], project_root_dir),
            label=display_label,
        )

    return {
        "root": root_deploy,
        "notes": notes_deploy,
        "tasks": tasks_deploy,
        "links": links_deploy,
    }
