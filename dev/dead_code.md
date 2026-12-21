# Dead Code & Phantom Code Uprooting Ledger
- **Domains**: `[global, document, data_bejson, branding, libraries_104]`

- **Date**: 2026-12-04
- **Release**: Management_CMS v5.10.3 (Package 131)
- **Total Uprooted Symbols**: 45 (480 lines removed) + 17 unused imports removed + last 4 positional-index mutator calls eliminated in `app.py`

## Uprooted Python Symbols (Zero Callers Verified via AST Call-Graph Trace)

| File | Symbol | Original Lines | Lines Removed |
| :--- | :--- | :---: | :---: |
| `lib/Management/lib_bejson_Management_feed.py` | `management_cms_feed_paginate` | L223-L234 | 12 |
| `lib/Management/lib_bejson_Management_feed.py` | `management_cms_feed_pagination_html` | L237-L256 | 20 |
| `lib/Management/lib_bejson_Management_feed.py` | `management_cms_feed_recent_posts_widget` | L263-L284 | 22 |
| `lib/Management/lib_bejson_Management_feed.py` | `management_cms_feed_categories_widget` | L287-L305 | 19 |
| `lib/Management/lib_bejson_Management_feed.py` | `management_cms_feed_tag_cloud_widget` | L308-L327 | 20 |
| `lib/Management/lib_bejson_Management_taxonomy.py` | `management_cms_taxonomy_is_valid_page_type` | L276-L277 | 2 |
| `lib/Management/lib_bejson_Management_taxonomy.py` | `management_cms_taxonomy_is_public_status` | L298-L299 | 2 |
| `lib/Management/lib_bejson_Management_taxonomy.py` | `management_cms_taxonomy_get_posts_by_category` | L306-L313 | 8 |
| `lib/Management/lib_bejson_Management_taxonomy.py` | `management_cms_taxonomy_get_posts_by_tag` | L316-L324 | 9 |
| `lib/Management/lib_bejson_Management_landing.py` | `management_landing_list_section_types` | L62-L63 | 2 |
| `lib/Management/lib_bejson_Management_landing.py` | `management_landing_update_section` | L87-L94 | 8 |
| `lib/Management/lib_bejson_Management_landing.py` | `management_landing_remove_section` | L97-L98 | 2 |
| `lib/Management/lib_bejson_Management_links.py` | `LINK_CATEGORY_FIELDS` | L52-L56 | 5 |
| `lib/Management/lib_bejson_Management_notes.py` | `NOTE_CATEGORY_FIELDS` | L50-L54 | 5 |
| `lib/Management/lib_bejson_Management_tasks.py` | `TASK_CATEGORY_FIELDS` | L50-L54 | 5 |
| `lib/Management/lib_bejson_Management_tasks.py` | `management_tasks_toggle_done` | L82-L88 | 7 |
| `lib/Management/lib_bejson_Management_media.py` | `management_media_update` | L210-L211 | 2 |
| `lib/Management/lib_bejson_Management_media_cms.py` | `management_cms_media_get` | L164-L168 | 5 |
| `lib/Management/lib_bejson_Management_media_cms.py` | `management_cms_media_update` | L171-L172 | 2 |
| `lib/Management/lib_bejson_Management_pages.py` | `management_pages_slugify` | L85-L88 | 4 |
| `lib/Management/lib_bejson_Management_scaffold_taxonomy.py` | `webframework_taxonomy_get_type` | L79-L84 | 6 |
| `lib/Management/lib_bejson_Management_scaffold_taxonomy.py` | `webframework_taxonomy_delete_type` | L87-L89 | 3 |
| `lib/Management/lib_bejson_Management_components.py` | `webframework_skeletons_set_customized` | L158-L168 | 11 |
| `lib/Management/lib_bejson_Management_components.py` | `webframework_components_get_css` | L192-L193 | 2 |
| `lib/Core/lib_bejson_Core_bejson_env.py` | `source_env` | L16-L42 | 27 |
| `lib/Core/lib_bejson_Core_bejson_env.py` | `get_env_path` | L95-L98 | 4 |
| `lib/Core/lib_bejson_Core_bejson_path_guard.py` | `resolve_storage_path` | L42-L59 | 18 |
| `lib/Core/lib_bejson_Core_bejson_core.py` | `bejson_core_create_104` | L241-L249 | 9 |
| `lib/Core/lib_bejson_Core_bejson_core.py` | `bejson_core_create_104a` | L251-L261 | 11 |
| `lib/Core/lib_bejson_Core_bejson_core.py` | `bejson_core_create_104db` | L263-L271 | 9 |
| `lib/Core/lib_bejson_Core_bejson_core.py` | `bejson_core_filter_rows` | L307-L310 | 4 |
| `lib/Core/lib_bejson_Core_bejson_core.py` | `bejson_core_sort_by_field` | L312-L322 | 11 |
| `lib/Core/lib_bejson_Core_bejson_core.py` | `bejson_core_is_valid` | L324-L327 | 4 |
| `lib/Core/lib_bejson_Core_bejson_core.py` | `bejson_core_get_stats` | L332-L337 | 6 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_discover` | L421-L444 | 24 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_smart_repair` | L579-L605 | 27 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_load_manifest` | L611-L620 | 10 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_get_stats` | L636-L665 | 30 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_query_entity` | L671-L678 | 8 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_join` | L689-L709 | 21 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_remove_entity_record` | L787-L802 | 16 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_update_entity_record` | L804-L820 | 17 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_update_entity_record_bulk` | L822-L838 | 17 |
| `lib/Core/lib_bejson_Core_mfdb_core.py` | `mfdb_core_resolve_path` | L1067-L1077 | 11 |
| `lib/Core/lib_bejson_Core_mfdb_validator.py` | `validate_mfdb_archive` | L99-L111 | 13 |

## Documented Phantom / Legacy Artifacts (Retained Intentionally to Preserve Legacy CLI/Registry Contracts)
- `config/config.bejson`: 4 keys (`show_clock`, `show_greeting`, `accent_color`, `bg_color`) are displayed in `templates/index.html` and read only by legacy `lib_bejson_Management_build.py` (used by Termux `lib_bejson_Management_cli.py`), never by `app.py` or `lib_bejson_Management_static_builder.py`.
- `Content/Pages/MFDB/data/pagecategory.bejson` (`PageCategory` entity): registered in `lib_bejson_Management_bootstrap.py` with 0 rows and 0 runtime readers/writers.
- `lib/Core/lib_bejson_Core_bejson_errors.py`: 51 unreferenced `E_*` constants retained as the canonical Core error code registry.
- `Content/*/*_style.css`: 8 byte-identical copies of `scaffold_style.css` (8,151 B each) generated by `lib_bejson_Management_scaffold.py`.

## v5.10.5 / PKG 133 Restoration Note (H3P-02)
- Restored `management_tasks_toggle_done`, `management_landing_update_section`, and `management_landing_remove_section` using atomic PK-locked implementations to preserve `lib_bejson_Management_cli.py` compatibility.
