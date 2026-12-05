# Management_CMS Change Log

## 2026-12-04 - v5.10.5 (Package 133) - Hostile 3rd-Party Audit Remediation
- **H3P-01**: Fixed `NameError` startup crash in `lib_bejson_Management_config.py:74` (`str(path)` -> `str(config_path)`).
- **H3P-02**: Restored atomic PK-locked `management_tasks_toggle_done`, `management_landing_update_section`, and `management_landing_remove_section` for `lib_bejson_Management_cli.py`.
- **H3P-03 / H3P-07**: Upgraded `bejson_core_acquire_lock()` / `release_lock()` to re-entrant depth-tracked `RLock` + `ResilientPIDLock` (0 self-deadlock) and included `st.st_ino` in `_DOC_CACHE` signatures.
- **H3P-04**: Migrated all 26 remaining dynamic inline `onclick`/`onchange` handlers in `templates/index.html` to `data-action` / `data-change-action` delegated event listeners (0 dynamic inline handlers remain).
- **H3P-05**: Synchronized `download_homepage()` with `_BUILD_LOCK`, excluded dotfiles (`.build_hash.sha256`) from `Export.zip` and release packaging, and wired `force=False` ISR default in `POST /api/build`.
- **H3P-06**: Upgraded `_update_manifest_record_count()` in `lib_bejson_Core_mfdb_core.py` to use `bejson_core_get_field_map()` and O(1) `bejson_core_find_row_index_by_pk()`.

## 2026-12-04 - v5.10.4 (Package 132) - Global Index & Field Map Caching + Final Remediation
- Upgraded `_FIELD_MAP_CACHE` in `lib_bejson_Core_bejson_core.py` to a thread-safe bounded LRU cache (`_INDEX_CACHE_LOCK`, max 256) and added a global mtime-validated O(1) primary-key index cache (`bejson_core_get_pk_index`, `bejson_core_find_row_index_by_pk`, `bejson_core_rows_as_dicts`) with automatic write/mutation invalidation.
- Wired `lib_bejson_Core_mfdb_validator.py` (`_load_json`, `_rows_as_dicts`), `lib_bejson_Core_mfdb_core.py` (`_find_row_index_by_pk`, `mfdb_core_get_entity_record_by_pk`, `mfdb_core_load_entity_window`), `lib_bejson_Management_config.py`, and `lib_bejson_Management_media.py` onto the global cache and windowed pagination.
- Removed the last 3 unused imports in `lib_bejson_Core_mfdb_validator.py` (reaching 0 unused imports across all 34 Python files) and fixed lazy `zipfile` import inside `_load_json()`.
- Added SHA-256 Incremental Static Regeneration (ISR) input hashing (`.build_hash.sha256`, `force=False` fast-path skip) to `lib_bejson_Management_static_builder.py`.

## 2026-12-04 - v5.10.3 (Package 131) - Deep-Trace Dead Code & Phantom Code Uprooting
- Migrated the last 4 positional-index `MFDBCore` update calls in `app.py` (`update_link_category`, `update_note_category`, `delete_note_category`, `update_task_category`) to atomic PK-locked `mfdb_core_update_entity_record*_by_pk`, enabling full uprooting of legacy positional mutators in `lib_bejson_Core_mfdb_core.py`.
- Uprooted 45 verified zero-caller Python functions and constants (480 lines) across `lib/Core/` and `lib/Management/`.
- Removed all remaining unused imports across `app.py`, `lib_bejson_Core_mfdb_validator.py`, `lib_bejson_Core_bejson_env.py`, `lib_bejson_Management_cli.py`, `lib_bejson_Management_scaffold.py`, and `lib_bejson_Management_static_builder.py`.
- Recorded complete uprooting ledger and documented retained phantom/legacy artifacts in `dev/dead_code.md`.

## 2026-12-04 - v5.10.2 (Package 130) - Full Audit Remediation
- **SEC-01**: Hardened `_sanitize_is_safe_url()` in `lib_bejson_Management_content_safety.py` to strip ASCII control chars (`\x00-\x1f`, `\x7f`) before scheme parsing and reject protocol-relative `//` URLs.
- **SEC-02**: Migrated dynamic inline `onclick="..."` handlers in `templates/index.html` to `data-action` / `data-*` attributes with a delegated `click` listener and escaped remaining ID interpolations.
- **SEC-03**: Created `config/admin_token.txt` atomically with `0o600` mode via `os.open()`, hardened `.gitignore`, and excluded `config/admin_token.txt`, `.git/`, `__pycache__/`, `*.pyc`, and `Persist/` from release packaging.
- **SEC-04**: Removed `exec()` on external `env_file.py` in `lib_bejson_Core_bejson_env.py`, replacing it with safe `KEY=VALUE` parsing.
- **SEC-05**: Prevented Host Header Injection in `app.py` `/api/build` by resolving `site_url` from config/env instead of `request.host_url`.
- **SEC-06**: Added baseline `Content-Security-Policy` header in `app.py` `_add_security_headers`.
- **CONC-01**: Added atomic primary-key-locked `mfdb_core_*_by_pk` helpers in `lib_bejson_Core_mfdb_core.py` and migrated all 12 `lib/Management/` CRUD modules off stale positional-index targeting.
- **CONC-02**: Unified `bejson_core_acquire_lock()` onto `threading.RLock` + `ResilientPIDLock` (dead-PID + 120s stale recovery) and protected `_auth_failures` in `app.py` with a lock and bounded IP eviction.
- **REL-01**: Replaced destructive `shutil.rmtree(out)` in `lib_bejson_Management_static_builder.py` with a sibling staging directory + atomic swap; added `safe_path.is_file()` check in `serve_media_file()`, centralized JSON `@app.errorhandler` handlers (404/405/413/500), and sanitized `ValueError` responses.
- **DAT-01 / SCH-01**: Synchronized `data/skeleton_store.bejson` and `lib/Management/ComponentsMFDB/data/skeleton_store.bejson`; enforced strict POL-002 primitive allowlist in `lib_bejson_Core_bejson_validator.py`; fixed `setting_value` type (`any` -> `string`) in `CLI/Notes/config/config.json` and `CLI/Website/config/config.json`.
- **EFF-01 / EFF-03 / EFF-04 / EFF-06**: Added bounded mtime-validated LRU read cache with write invalidation in `lib_bejson_Core_bejson_core.py`, disk-spooled ZIP export (`SpooledTemporaryFile`) in `app.py`, 64KB chunked media copy in `static_builder.py`, and cleaned unused imports across Core and Management modules.
- **OPS-01 / GOV-01..04**: Added `create_app()` WSGI factory, synced `app.py` `VERSION` to `5.10.2`, bumped `Package_Version` `129 -> 130`, removed `print()` from `lib_bejson_Core_bejson_list_validator.py`, removed duplicate `.bejson_project.json`, and established `dev/change-log.md`.

## 2026-12-05 - v5.11.0 (PKG134)
- 2026-12-05 | PKG134 | Full taxonomy, self-describing variable, and code-simplicity remediation pass: (1) Collapsed dual Page and Media stores - removed Content/Pages/ and obsolete lib_bejson_Management_pages.py and lib_bejson_Management_media_cms.py, unified NavLink and LandingSection into Content/Page/MFDB, and consolidated Media into PascalCase Content/Media/MFDB with zero dual-write admin_media_id sync. (2) Factored shared section CRUD (lib_bejson_Management_section_crud.py) for Notes, Tasks, and Links, and deduplicated management_cms_shared_esc() in content_safety.py. (3) Simplified app.py (-722 LOC: stripped 532-line embedded changelog header, removed dead Persist/ migration, unified media routes, renamed cryptic payload/front-matter variables) and decomposed 479-line management_cms_static_build() (CC 42 -> 14) into modular phase functions. (4) Extracted CLI/cli_helpers.py and flattened CLI/Notes/notes_cli.py and CLI/Website/site_cli.py menus from 8-12 nesting levels down to 2, added task_toggle_done() to ManagementCLIProject, and namespaced cms init. (5) Freshly bootstrapped clean unified MFDBs and verified 0 errors across all 9 manifests via deep_verify() plus end-to-end CRUD and static build tests.

## 2026-12-05 - v5.11.1 (PKG135)
- 2026-12-05 | PKG135 | Playwright visual & CSP defect remediation pass: (1) Updated app.py Content-Security-Policy to allow https://fonts.googleapis.com in style-src and https://fonts.gstatic.com data: in font-src, eliminating Google Fonts CSP console errors and blocked requests. (2) Fixed active sidebar nav item hover contrast in templates/index.html via higher-specificity .becss-nav-item.becss-nav-item--active:hover keeping solid #DE2626 background and #FFFFFF text. (3) Fixed Preview iframe left-edge brand clipping ('...MS') by adding overflow:hidden on .becss-c-sidebar, tightening .becss-c-sidebar-header padding, and applying min-width:0/ellipsis on .becss-c-brand-title in both skeleton_store.bejson stores and rebuilding Export/. (4) Removed oklch() overrides and non-Tri-Color gray variables (#777, #f5f5f5, #ececec, #e2e2e2) in templates/index.html to enforce strict BECSS Tri-Color compliance (#000000, #FFFFFF, #DE2626).
