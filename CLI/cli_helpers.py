#!/usr/bin/env python3
# Domains: [global, python, data_bejson, branding, libraries_104]
"""
File Name & Relative Path: CLI/cli_helpers.py
Description:    Shared BEJSON 104a config loader, interactive prompt helpers,
                table printer, safe action runner, and flat menu dispatcher for
                CLI/Notes/notes_cli.py and CLI/Website/site_cli.py.
VERSION:        1.0.0
Author Credit:  Elton Boehnen | eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
RELATIONAL_ID:  4eb4e452-93d7-4235-8894-33056d33e3a1
"""

import json
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)


def cli_load_config(config_path: str) -> Dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as config_file:
        config_doc = json.load(config_file)
    field_index_map = {
        str(field_def["name"]).strip(): col_idx
        for col_idx, field_def in enumerate(config_doc.get("Fields", []))
    }
    settings_map: Dict[str, Any] = {}
    for row_values in config_doc.get("Values", []):
        setting_key = str(row_values[field_index_map["setting_name"]]).strip()
        setting_value = row_values[field_index_map["setting_value"]]
        if isinstance(setting_value, str):
            setting_value = setting_value.strip()
        settings_map[setting_key] = setting_value
    return settings_map


def cli_prompt_required(prompt_text: str, default_value: Optional[str] = None) -> str:
    suffix = f" [{default_value}]" if default_value is not None else ""
    entered_text = input(f"{prompt_text}{suffix}: ").strip()
    return entered_text if entered_text else (default_value or "")


def cli_prompt_optional(prompt_text: str) -> Optional[str]:
    entered_text = input(f"{prompt_text} (blank to skip): ").strip()
    return entered_text if entered_text else None


def cli_prompt_confirm(prompt_text: str, default_no: bool = True) -> bool:
    suffix = " [y/N]" if default_no else " [Y/n]"
    entered_text = input(f"{prompt_text}{suffix}: ").strip().lower()
    if not entered_text:
        return not default_no
    return entered_text.startswith("y")


def cli_print_rows(records: List[Dict[str, Any]], column_names: List[str]) -> None:
    if not records:
        print("  (none)")
        return
    for record in records:
        formatted_columns = [f"{col_name}={record.get(col_name)!r}" for col_name in column_names]
        print("  - " + "  ".join(formatted_columns))


def cli_run_action(action_label: str, target_callable: Callable[..., Any], *positional_args, **keyword_args):
    try:
        action_result = target_callable(*positional_args, **keyword_args)
        result_suffix = f" -> {action_result}" if action_result not in (None, True) else ""
        print(f"{action_label}: OK{result_suffix}")
        return action_result
    except (ValueError, RuntimeError, FileExistsError) as expected_error:
        print(f"{action_label}: FAILED - {expected_error}")
        return None
    except Exception as unexpected_error:
        log.exception("%s: unexpected error", action_label)
        print(f"{action_label}: FAILED (unexpected) - {unexpected_error}")
        return None


def cli_run_menu_loop(
    menu_title: str,
    menu_entries: List[Tuple[str, str, Callable[[], None]]],
    exit_label: str = "Back",
) -> None:
    dispatch_table = {hotkey: handler for hotkey, _, handler in menu_entries}
    while True:
        print(f"\n-- {menu_title} --")
        for hotkey, entry_label, _ in menu_entries:
            print(f" {hotkey}) {entry_label}")
        print(f" 0) {exit_label}")
        selected_key = input("> ").strip()
        if selected_key == "0":
            return
        selected_handler = dispatch_table.get(selected_key)
        if selected_handler is not None:
            selected_handler()
        else:
            print("Invalid choice.")
