#!/usr/bin/env python3
# Domains: [global, python, data_bejson, branding, libraries_104]
"""
File Name & Relative Path: CLI/Website/site_cli.py
Description:    Website/CMS terminal CLI (Pages, Posts, Categories, Media,
                Navigation, Landing sections, SEO, and Static Build) backed by
                lib_bejson_Management_cli.ManagementCLIProject and CLI/cli_helpers.py.
VERSION:        2.0.0
Author Credit:  Elton Boehnen | eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
RELATIONAL_ID:  085a54f4-fcc6-4278-b218-8518d60757e3
"""

import json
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
DEFAULT_EXPORT_DIR = os.path.normpath(os.path.join(SCRIPT_PATH, cli_settings.get("default_export_dir", "../../Export")))

for lib_dir_path in (LIB_CORE_DIR, LIB_MANAGEMENT_DIR):
    if lib_dir_path not in sys.path:
        sys.path.insert(0, lib_dir_path)

import lib_bejson_Management_cli as CLI  # noqa: E402
import lib_bejson_Management_static_builder as StaticBuilder  # noqa: E402

logging.basicConfig(
    level=getattr(logging, str(cli_settings.get("log_level", "WARNING")).upper(), logging.WARNING),
    stream=sys.stderr,
    format="%(levelname)s: %(message)s",
)


def _pages_add(project: "CLI.ManagementCLIProject") -> None:
    title = cli_prompt_required("Title")
    if not title:
        print("Title required.")
        return
    slug = cli_prompt_optional("Slug")
    status = cli_prompt_required("Status (draft/published/archived)", "draft")
    content_html = cli_prompt_optional("Content HTML") or ""
    cli_run_action("Add page", project.page_create, title, slug=slug, status=status, content_html=content_html)


def _pages_update(project: "CLI.ManagementCLIProject") -> None:
    page_id = cli_prompt_required("Page ID")
    if not page_id:
        return
    update_fields = {}
    for prompt_label, field_key in (("New title", "title"), ("New slug", "slug"), ("New status", "status"), ("New content HTML", "content_html")):
        entered_value = cli_prompt_optional(prompt_label)
        if entered_value is not None:
            update_fields[field_key] = entered_value
    if update_fields:
        cli_run_action("Update page", project.page_update, page_id, **update_fields)


def _pages_set_seo(project: "CLI.ManagementCLIProject") -> None:
    page_id = cli_prompt_required("Page ID")
    if not page_id:
        return
    seo_fields = {}
    for prompt_label, field_key in (("Meta title", "meta_title"), ("Meta keywords", "meta_keywords"), ("OG title", "og_title"), ("OG description", "og_description"), ("Canonical URL", "canonical_url")):
        entered_value = cli_prompt_optional(prompt_label)
        if entered_value is not None:
            seo_fields[field_key] = entered_value
    if seo_fields:
        cli_run_action("Set page SEO", project.seo_set, page_id, **seo_fields)


def pages_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Pages", [
        ("1", "List pages", lambda: cli_print_rows(project.page_list(), ["id", "title", "slug", "status"])),
        ("2", "Add page", lambda: _pages_add(project)),
        ("3", "Update page", lambda: _pages_update(project)),
        ("4", "Delete page", lambda: (
            (page_id := cli_prompt_required("Page ID"))
            and cli_prompt_confirm(f"Delete page {page_id}?")
            and cli_run_action("Delete page", project.page_delete, page_id)
        )),
        ("5", "Publish page", lambda: (
            (page_id := cli_prompt_required("Page ID"))
            and cli_run_action("Publish page", project.page_publish, page_id)
        )),
        ("6", "Archive page", lambda: (
            (page_id := cli_prompt_required("Page ID"))
            and cli_run_action("Archive page", project.page_archive, page_id)
        )),
        ("7", "View page SEO", lambda: (
            (page_id := cli_prompt_required("Page ID"))
            and print(project.seo_get(page_id))
        )),
        ("8", "Set page SEO", lambda: _pages_set_seo(project)),
    ])


def _posts_add(project: "CLI.ManagementCLIProject") -> None:
    title = cli_prompt_required("Title")
    if not title:
        print("Title required.")
        return
    slug = cli_prompt_optional("Slug")
    status = cli_prompt_required("Status (draft/published/archived)", "draft")
    content_html = cli_prompt_optional("Content HTML") or ""
    cli_run_action("Add post", project.post_create, title, slug=slug, status=status, content_html=content_html)


def _posts_update(project: "CLI.ManagementCLIProject") -> None:
    post_id = cli_prompt_required("Post ID")
    if not post_id:
        return
    update_fields = {}
    for prompt_label, field_key in (("New title", "title"), ("New slug", "slug"), ("New status", "status"), ("New content HTML", "content_html")):
        entered_value = cli_prompt_optional(prompt_label)
        if entered_value is not None:
            update_fields[field_key] = entered_value
    if update_fields:
        cli_run_action("Update post", project.post_update, post_id, **update_fields)


def posts_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Posts", [
        ("1", "List posts", lambda: cli_print_rows(project.post_list(), ["id", "title", "slug", "status"])),
        ("2", "Add post", lambda: _posts_add(project)),
        ("3", "Update post", lambda: _posts_update(project)),
        ("4", "Delete post", lambda: (
            (post_id := cli_prompt_required("Post ID"))
            and cli_prompt_confirm(f"Delete post {post_id}?")
            and cli_run_action("Delete post", project.post_delete, post_id)
        )),
        ("5", "Publish post", lambda: (
            (post_id := cli_prompt_required("Post ID"))
            and cli_run_action("Publish post", project.post_publish, post_id)
        )),
        ("6", "Archive post", lambda: (
            (post_id := cli_prompt_required("Post ID"))
            and cli_run_action("Archive post", project.post_archive, post_id)
        )),
    ])


def categories_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Categories", [
        ("1", "List page categories", lambda: cli_print_rows(project.category_list(), ["id", "title", "slug"])),
        ("2", "Add page category", lambda: (
            (title := cli_prompt_required("Category title"))
            and cli_run_action("Add page category", project.category_create, title)
        )),
        ("3", "List post categories", lambda: cli_print_rows(project.post_category_list(), ["id", "title", "slug"])),
        ("4", "Add post category", lambda: (
            (title := cli_prompt_required("Category title"))
            and cli_run_action("Add post category", project.post_category_create, title)
        )),
        ("5", "Delete category", lambda: (
            (category_id := cli_prompt_required("Category ID"))
            and cli_prompt_confirm(f"Delete category {category_id}?")
            and cli_run_action("Delete category", project.category_delete, category_id)
        )),
    ])


def _media_add(project: "CLI.ManagementCLIProject") -> None:
    source_path = cli_prompt_required("Source file path")
    if not source_path:
        return
    filename = cli_prompt_required("Display filename", os.path.basename(source_path))
    file_type = cli_prompt_required("File type (image/video/document/audio)", "image")
    alt_text = cli_prompt_optional("Alt text") or ""
    cli_run_action("Add media", project.media_add, filename, source_path, file_type, alt_text=alt_text)


def media_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Media", [
        ("1", "List media", lambda: cli_print_rows(project.media_list(), ["media_id", "filename", "file_type", "original_path"])),
        ("2", "Add media", lambda: _media_add(project)),
        ("3", "Delete media", lambda: (
            (media_id := cli_prompt_required("Media ID"))
            and cli_prompt_confirm(f"Delete media {media_id}?")
            and cli_run_action("Delete media", project.media_delete, media_id)
        )),
    ])


def nav_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Navigation", [
        ("1", "List nav links", lambda: cli_print_rows(project.nav_list(), ["nav_id", "nav_label", "nav_url", "nav_target"])),
        ("2", "Add nav link", lambda: (
            (label := cli_prompt_required("Label"))
            and (nav_url := cli_prompt_required("URL"))
            and cli_run_action("Add nav link", project.nav_add, label, nav_url, cli_prompt_required("Target", "_self"))
        )),
        ("3", "Delete nav link", lambda: (
            (nav_id := cli_prompt_required("Nav ID"))
            and cli_prompt_confirm(f"Delete nav link {nav_id}?")
            and cli_run_action("Delete nav link", project.nav_delete, nav_id)
        )),
    ])


def _landing_add(project: "CLI.ManagementCLIProject") -> None:
    page_id = cli_prompt_required("Page ID")
    section_type = cli_prompt_required("Section type (hero/features/pricing/testimonials/cta/custom)")
    raw_json = cli_prompt_required("Section data JSON", "{}")
    try:
        section_data = json.loads(raw_json)
    except json.JSONDecodeError as parse_error:
        print(f"Invalid JSON: {parse_error}")
        return
    cli_run_action("Add landing section", project.landing_add_section, page_id, section_type, section_data)


def landing_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Landing Sections", [
        ("1", "List sections for page", lambda: (
            (page_id := cli_prompt_required("Page ID"))
            and cli_print_rows(project.landing_get_sections(page_id), ["section_id", "section_type", "idx_position"])
        )),
        ("2", "Add section", lambda: _landing_add(project)),
    ])


def _run_cms_static_build(project: "CLI.ManagementCLIProject") -> None:
    output_dir = cli_prompt_required("Export directory", DEFAULT_EXPORT_DIR)
    site_url = cli_prompt_optional("Site URL (e.g. https://example.com)") or ""
    site_config = dict(project.config_get())
    site_config["site_url"] = site_url
    page_manifest = project._cms_manifest("page")
    cli_run_action(
        "Static CMS build",
        StaticBuilder.management_cms_static_build,
        page_manifest,
        project._cms_manifest("post"),
        project._cms_manifest("category"),
        project._cms_manifest("media"),
        site_config,
        output_dir,
        root_manifest_path=project.root_manifest,
        admin_nav_manifest_path=page_manifest,
    )


def build_menu(project: "CLI.ManagementCLIProject") -> None:
    cli_run_menu_loop("Build / Export", [
        ("1", "Build static CMS site", lambda: _run_cms_static_build(project)),
        ("2", "Build legacy personal homepage", lambda: (
            (output_dir := cli_prompt_required("Export directory", DEFAULT_EXPORT_DIR))
            and cli_run_action("Legacy homepage build", project.build_site, output_dir)
        )),
    ])


def main() -> None:
    project = CLI.ManagementCLIProject(PROJECT_ROOT)
    print(f"Management_CMS Website CLI | root={PROJECT_ROOT}")
    if not project.exists():
        print("Project not initialized yet.")
        if cli_prompt_confirm("Initialize project now?", default_no=False):
            site_name = cli_prompt_required("Site name", "Management_CMS")
            cli_run_action("Init project", project.init_project, site_name)
    cli_run_menu_loop("Main Menu", [
        ("1", "Pages & SEO", lambda: pages_menu(project)),
        ("2", "Posts", lambda: posts_menu(project)),
        ("3", "Categories", lambda: categories_menu(project)),
        ("4", "Media", lambda: media_menu(project)),
        ("5", "Navigation", lambda: nav_menu(project)),
        ("6", "Landing Sections", lambda: landing_menu(project)),
        ("7", "Build / Export", lambda: build_menu(project)),
    ], exit_label="Quit")


if __name__ == "__main__":
    main()
