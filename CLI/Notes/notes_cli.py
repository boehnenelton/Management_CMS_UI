#!/usr/bin/env python3
# Domains: [global, python, data_bejson, branding, libraries_104]
"""
File Name & Relative Path: CLI/Notes/notes_cli.py
Description:    Self-management terminal CLI (Notes, Tasks, Links) backed by
                lib_bejson_Management_cli.ManagementCLIProject and CLI/cli_helpers.py.
VERSION:        2.0.0
Author Credit:  Elton Boehnen | eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
RELATIONAL_ID:  f6d17e7f-8225-4b84-a470-fdcad8a0f344
"""

import logging
import os
import sys

SCRIPT_PATH = os.path.dirname(os.path.abspath(__file__))
CLI_PARENT_DIR = os.path.normpath(os.path.join(SCRIPT_PATH, ".."))
if CLI_PARENT_DIR not in sys.path:
    sys.path.insert(0, CLI_PARENT_DIR)

from cli_helpers import (  # noqa: E402
    cli_load_config,
    cli_print_rows,
    cli_prompt_confirm,
    cli_prompt_optional,
    cli_prompt_required,
    cli_run_action,
    cli_run_menu_loop,
)

CONFIG_PATH = os.path.join(SCRIPT_PATH, "config", "config.json")
cli_settings = cli_load_config(CONFIG_PATH)

LIB_MANAGEMENT_DIR = os.path.normpath(os.path.join(SCRIPT_PATH, cli_settings["lib_management_dir"]))
LIB_CORE_DIR = os.path.normpath(os.path.join(SCRIPT_PATH, cli_settings["lib_core_dir"]))
PROJECT_ROOT = os.path.normpath(os.path.join(SCRIPT_PATH, cli_settings["project_root_dir"]))

for lib_dir_path in (LIB_CORE_DIR, LIB_MANAGEMENT_DIR):
    if lib_dir_path not in sys.path:
        sys.path.insert(0, lib_dir_path)

import lib_bejson_Management_cli as CLI  # noqa: E402

logging.basicConfig(
    level=getattr(logging, str(cli_settings.get("log_level", "WARNING")).upper(), logging.WARNING),
    stream=sys.stderr,
    format="%(levelname)s: %(message)s",
)


def _notes_add(project: "CLI.ManagementCLIProject") -> None:
    title = cli_prompt_required("Title")
    if not title:
        print("Title required.")
        return
    content = cli_prompt_required("Content")
    color = cli_prompt_optional("Color")
    category_id = cli_prompt_optional("Category ID")
    cli_run_action("Add note", project.note_add, title, content, color=color, category=category_id)


def _notes_update(project: "CLI.ManagementCLIProject") -> None:
    note_id = cli_prompt_required("Note ID")
    if not note_id:
        return
    update_fields = {}
    for prompt_label, field_key in (("New title", "title"), ("New content", "content"), ("New color", "color"), ("New category ID", "category")):
        entered_value = cli_prompt_optional(prompt_label)
        if entered_value is not None:
            update_fields[field_key] = entered_value
    if update_fields:
        cli_run_action("Update note", project.note_update, note_id, **update_fields)


def _notes_delete(project: "CLI.ManagementCLIProject") -> None:
    note_id = cli_prompt_required("Note ID")
    if note_id and cli_prompt_confirm(f"Delete note {note_id}?"):
        cli_run_action("Delete note", project.note_delete, note_id)


def notes_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Notes", [
        ("1", "List notes", lambda: cli_print_rows(project.note_list(), ["id", "label", "category", "color"])),
        ("2", "Add note", lambda: _notes_add(project)),
        ("3", "Update note", lambda: _notes_update(project)),
        ("4", "Delete note", lambda: _notes_delete(project)),
        ("5", "List categories", lambda: cli_print_rows(project.note_category_list(), ["cat_id", "cat_name"])),
        ("6", "Add category", lambda: (
            (name := cli_prompt_required("Category name"))
            and cli_run_action("Add note category", project.note_category_add, name)
        )),
        ("7", "Delete category", lambda: (
            (cat_id := cli_prompt_required("Category ID"))
            and cli_prompt_confirm(f"Delete note category {cat_id}?")
            and cli_run_action("Delete note category", project.note_category_delete, cat_id)
        )),
    ])


def _tasks_add(project: "CLI.ManagementCLIProject") -> None:
    task_text = cli_prompt_required("Task text")
    if not task_text:
        print("Task text required.")
        return
    priority = cli_prompt_optional("Priority (low/med/high)")
    detail = cli_prompt_optional("Detail")
    category_id = cli_prompt_optional("Category ID")
    cli_run_action("Add task", project.task_add, task_text, priority=priority, detail=detail, category=category_id)


def _tasks_update(project: "CLI.ManagementCLIProject") -> None:
    task_id = cli_prompt_required("Task ID")
    if not task_id:
        return
    update_fields = {}
    for prompt_label, field_key in (("New text", "text"), ("New priority", "priority"), ("New detail", "detail"), ("New category ID", "category")):
        entered_value = cli_prompt_optional(prompt_label)
        if entered_value is not None:
            update_fields[field_key] = entered_value
    if update_fields:
        cli_run_action("Update task", project.task_update, task_id, **update_fields)


def tasks_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Tasks", [
        ("1", "List tasks", lambda: cli_print_rows(project.task_list(), ["id", "label", "done", "priority", "category"])),
        ("2", "Add task", lambda: _tasks_add(project)),
        ("3", "Update task", lambda: _tasks_update(project)),
        ("4", "Toggle done", lambda: (
            (task_id := cli_prompt_required("Task ID"))
            and cli_run_action("Toggle task", project.task_toggle_done, task_id)
        )),
        ("5", "Delete task", lambda: (
            (task_id := cli_prompt_required("Task ID"))
            and cli_prompt_confirm(f"Delete task {task_id}?")
            and cli_run_action("Delete task", project.task_delete, task_id)
        )),
        ("6", "List categories", lambda: cli_print_rows(project.task_category_list(), ["cat_id", "cat_name"])),
        ("7", "Add category", lambda: (
            (name := cli_prompt_required("Category name"))
            and cli_run_action("Add task category", project.task_category_add, name)
        )),
        ("8", "Delete category", lambda: (
            (cat_id := cli_prompt_required("Category ID"))
            and cli_prompt_confirm(f"Delete task category {cat_id}?")
            and cli_run_action("Delete task category", project.task_category_delete, cat_id)
        )),
    ])


def _links_add(project: "CLI.ManagementCLIProject") -> None:
    title = cli_prompt_required("Title")
    link_url = cli_prompt_required("URL")
    if not title or not link_url:
        print("Title and URL required.")
        return
    category_id = cli_prompt_optional("Category ID")
    icon = cli_prompt_optional("Icon")
    description = cli_prompt_optional("Description")
    cli_run_action("Add link", project.link_add, title, link_url, category=category_id, icon=icon, description=description)


def _links_update(project: "CLI.ManagementCLIProject") -> None:
    link_id = cli_prompt_required("Link ID")
    if not link_id:
        return
    update_fields = {}
    for prompt_label, field_key in (("New title", "title"), ("New URL", "url"), ("New category ID", "category"), ("New icon", "icon"), ("New description", "description")):
        entered_value = cli_prompt_optional(prompt_label)
        if entered_value is not None:
            update_fields[field_key] = entered_value
    if update_fields:
        cli_run_action("Update link", project.link_update, link_id, **update_fields)


def links_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Links", [
        ("1", "List links", lambda: cli_print_rows(project.link_list(), ["id", "label", "url", "category"])),
        ("2", "Add link", lambda: _links_add(project)),
        ("3", "Update link", lambda: _links_update(project)),
        ("4", "Delete link", lambda: (
            (link_id := cli_prompt_required("Link ID"))
            and cli_prompt_confirm(f"Delete link {link_id}?")
            and cli_run_action("Delete link", project.link_delete, link_id)
        )),
        ("5", "List categories", lambda: cli_print_rows(project.link_category_list(), ["cat_id", "cat_name"])),
        ("6", "Add category", lambda: (
            (name := cli_prompt_required("Category name"))
            and cli_run_action("Add link category", project.link_category_add, name)
        )),
        ("7", "Delete category", lambda: (
            (cat_id := cli_prompt_required("Category ID"))
            and cli_prompt_confirm(f"Delete link category {cat_id}?")
            and cli_run_action("Delete link category", project.link_category_delete, cat_id)
        )),
    ])


def config_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Config", [
        ("1", "Show config", lambda: print(project.config_get())),
        ("2", "Set key", lambda: (
            (setting_key := cli_prompt_required("Setting key"))
            and cli_run_action("Update config", project.config_set, **{setting_key: cli_prompt_required("Setting value")})
        )),
    ])


def main() -> None:
    project = CLI.ManagementCLIProject(PROJECT_ROOT)
    print(f"Management_CMS Notes CLI | root={PROJECT_ROOT}")
    if not project.exists():
        print("Project not initialized yet.")
        if cli_prompt_confirm("Initialize project now?", default_no=False):
            site_name = cli_prompt_required("Site name", "Management_CMS")
            cli_run_action("Init project", project.init_project, site_name)
    cli_run_menu_loop("Main Menu", [
        ("1", "Notes", lambda: notes_menu(project)),
        ("2", "Tasks", lambda: tasks_menu(project)),
        ("3", "Links", lambda: links_menu(project)),
        ("4", "Config", lambda: config_menu(project)),
    ], exit_label="Quit")


if __name__ == "__main__":
    main()
