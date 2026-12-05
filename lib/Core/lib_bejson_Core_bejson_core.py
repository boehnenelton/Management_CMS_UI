"""
Library:        lib_bejson_Core_bejson_core.py
Family:         Core
Description:    Low-level atomic operations and data structure management.
Version:        2.0.4
Date:           2026-06-05
Author:         Elton Boehnen
Contact:        eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  cdc6557e-bd38-4a10-9b9f-9d464797463b
"""

import copy
import json
import os
import threading
import time
import tempfile
import logging
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Optional, Union

class BEJSONCoreError(Exception):
    """Raised when a BEJSON core operation fails."""
    def __init__(self, message: str, code: int = None):
        super().__init__(message)
        self.code = code

class ResilientPIDLock:
    def __init__(self, target_path: Union[str, Path], timeout_seconds: int = 10):
        self.target    = Path(target_path)
        self.lock_dir  = Path(f"{target_path}.lockdir")
        self.meta_file = self.lock_dir / "lock_meta.json"
        self.timeout   = timeout_seconds

    def acquire(self) -> bool:
        start_time = time.time()
        while time.time() - start_time < self.timeout:
            try:
                self.lock_dir.mkdir(exist_ok=False)
                self.meta_file.write_text(json.dumps({
                    "pid":       os.getpid(),
                    "timestamp": int(time.time())
                }))
                return True
            except FileExistsError:
                if self.meta_file.exists():
                    try:
                        meta      = json.loads(self.meta_file.read_text())
                        owner_pid = meta.get("pid")
                        lock_ts = meta.get("timestamp", 0)
                        if lock_ts and (time.time() - lock_ts) > 120:
                            self.release()
                            continue
                        if owner_pid and owner_pid != os.getpid():
                            os.kill(owner_pid, 0)  # Signal 0: check if alive
                    except (ProcessLookupError, OSError):
                        # Owner is dead — safely reclaim
                        self.release()
                        continue
                    except Exception:
                        pass
                time.sleep(0.1)
        return False

    def release(self):
        if self.meta_file.exists():
            try:
                self.meta_file.unlink()
            except OSError:
                pass
        try:
            self.lock_dir.rmdir()
        except OSError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise OSError(53, "Mutex lock timeout expired (E_MFDB_CORE_LOCK_FAILED)")
        return self

    def __exit__(self, *_):
        self.release()

from lib_bejson_Core_bejson_env import resolve_path

# AUDIT FIX (EFF-01): Bounded mtime/size-validated LRU cache for BEJSON reads,
# explicitly invalidated on every atomic write. Returns deep copies so callers
# cannot mutate shared cached structures.
_DOC_CACHE_MAX = 128
_DOC_CACHE_LOCK = threading.RLock()
_DOC_CACHE: "OrderedDict[str, tuple]" = OrderedDict()

def bejson_core_invalidate_cache(path: Optional[str] = None) -> None:
    """Invalidate cached BEJSON document(s) after a write or external change."""
    with _DOC_CACHE_LOCK:
        if path is None:
            _DOC_CACHE.clear()
        else:
            norm = os.path.abspath(resolve_path(path))
            _DOC_CACHE.pop(norm, None)

def bejson_core_load_file(path: str) -> Optional[dict]:
    """Loads a BEJSON file and returns a dictionary (mtime-validated LRU cache)."""
    path = resolve_path(path)
    if not path:
        return None
    norm = os.path.abspath(path)
    try:
        st = os.stat(norm)
        sig = (st.st_ino, st.st_mtime_ns, st.st_size)
        with _DOC_CACHE_LOCK:
            cached = _DOC_CACHE.get(norm)
            if cached is not None and cached[0] == sig:
                _DOC_CACHE.move_to_end(norm)
                out = copy.deepcopy(cached[1])
                out["_bejson_source_sig"] = (norm, sig[0], sig[1], sig[2])
                bejson_core_get_field_map(out)
                return out
        with open(norm, 'r', encoding='utf-8') as f:
            doc = json.load(f)
        bejson_core_get_field_map(doc)
        with _DOC_CACHE_LOCK:
            _DOC_CACHE[norm] = (sig, copy.deepcopy(doc))
            _DOC_CACHE.move_to_end(norm)
            while len(_DOC_CACHE) > _DOC_CACHE_MAX:
                _DOC_CACHE.popitem(last=False)
        doc["_bejson_source_sig"] = (norm, sig[0], sig[1], sig[2])
        return doc
    except Exception as e:
        logging.error(f"[BEJSON_CORE] Failed to load {path}: {e}")
        return None

def bejson_core_atomic_write(path: str, data: dict) -> bool:
    """Writes a BEJSON file atomically using a temp file and sync."""
    abs_path = os.path.abspath(path)
    target_dir = os.path.dirname(abs_path)
    os.makedirs(target_dir, exist_ok=True)

    # Strip internal metadata keys (starting with _) before write
    clean_data = {k: v for k, v in data.items() if not k.startswith("_")}

    fd, tmp_path = tempfile.mkstemp(dir=target_dir, suffix=".tmp")
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(clean_data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, abs_path)
        bejson_core_invalidate_cache(abs_path)
        bejson_core_invalidate_pk_cache(abs_path)
        return True
    except Exception as e:
        logging.error(f"[BEJSON_CORE] Atomic write failed for {path}: {e}")
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        return False

# AUDIT FIX (CONC-02): Per-path in-process RLock + ResilientPIDLock (with dead-PID
# and stale-age recovery) so crashes never deadlock future writes and same-process
# Flask threads synchronize cleanly without spin-sleeping on mkdir.
_THREAD_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS: Dict[str, threading.RLock] = {}
_THREAD_LOCK_DEPTH: Dict[tuple, int] = {}
_ACTIVE_PID_LOCKS: Dict[str, ResilientPIDLock] = {}

def _get_thread_lock(norm_path: str) -> threading.RLock:
    with _THREAD_LOCKS_GUARD:
        lk = _THREAD_LOCKS.get(norm_path)
        if lk is None:
            lk = threading.RLock()
            _THREAD_LOCKS[norm_path] = lk
        return lk

def bejson_core_acquire_lock(file_path: str, timeout: int = 10) -> bool:
    """Acquire a re-entrant thread-safe + cross-process PID-tracked directory lock."""
    norm = os.path.abspath(file_path)
    tlock = _get_thread_lock(norm)
    if not tlock.acquire(timeout=timeout):
        return False
    tid = threading.get_ident()
    dkey = (norm, tid)
    with _THREAD_LOCKS_GUARD:
        depth = _THREAD_LOCK_DEPTH.get(dkey, 0)
        if depth > 0:
            _THREAD_LOCK_DEPTH[dkey] = depth + 1
            return True
    pid_lock = ResilientPIDLock(norm, timeout_seconds=timeout)
    if pid_lock.acquire():
        with _THREAD_LOCKS_GUARD:
            _ACTIVE_PID_LOCKS[norm] = pid_lock
            _THREAD_LOCK_DEPTH[dkey] = 1
        return True
    tlock.release()
    return False

def bejson_core_release_lock(file_path: str) -> None:
    """Release the re-entrant thread-safe + cross-process PID-tracked directory lock."""
    norm = os.path.abspath(file_path)
    tid = threading.get_ident()
    dkey = (norm, tid)
    pid_lock = None
    with _THREAD_LOCKS_GUARD:
        tlock = _THREAD_LOCKS.get(norm)
        depth = _THREAD_LOCK_DEPTH.get(dkey, 0)
        if depth > 1:
            _THREAD_LOCK_DEPTH[dkey] = depth - 1
            if tlock is not None:
                try:
                    tlock.release()
                except RuntimeError:
                    pass
            return
        _THREAD_LOCK_DEPTH.pop(dkey, None)
        pid_lock = _ACTIVE_PID_LOCKS.pop(norm, None)
    if pid_lock is not None:
        pid_lock.release()
    else:
        ResilientPIDLock(norm).release()
    if tlock is not None:
        try:
            tlock.release()
        except RuntimeError:
            pass

# Global Thread-Safe Field Map & Primary-Key Index Caches
# AUDIT FIX (EFF-01 / Global Index & Field Map Caching):
# 1. Bounded LRU _FIELD_MAP_CACHE guarded by _INDEX_CACHE_LOCK for thread safety.
# 2. Bounded LRU _PK_INDEX_CACHE + in-doc _bejson_pk_indexes for O(1) primary-key
#    row resolution, automatically invalidated on every write or in-memory mutation.
_FIELD_MAP_CACHE_MAX = 256
_PK_INDEX_CACHE_MAX = 256
_INDEX_CACHE_LOCK = threading.RLock()
_FIELD_MAP_CACHE: "OrderedDict[tuple, Dict[str, int]]" = OrderedDict()
_FIELD_NAMES_CACHE: "OrderedDict[tuple, tuple]" = OrderedDict()
_PK_INDEX_CACHE: "OrderedDict[tuple, Dict[Any, int]]" = OrderedDict()

def _invalidate_doc_pk_indexes(doc: dict) -> None:
    """Clear in-document PK index cache after any in-memory row mutation."""
    if isinstance(doc, dict):
        doc.pop("_bejson_pk_indexes", None)

def bejson_core_invalidate_pk_cache(path: Optional[str] = None) -> None:
    """Invalidate global PK index cache entries for a path (or all paths)."""
    with _INDEX_CACHE_LOCK:
        if path is None:
            _PK_INDEX_CACHE.clear()
        else:
            norm = os.path.abspath(resolve_path(path))
            stale = [k for k in _PK_INDEX_CACHE if k[0] == norm]
            for k in stale:
                _PK_INDEX_CACHE.pop(k, None)

def bejson_core_get_field_map(doc: dict) -> Dict[str, int]:
    """
    Returns a cached mapping of field name -> positional column index.
    Thread-safe bounded LRU global cache + O(1) in-document cache.
    """
    if not isinstance(doc, dict):
        return {}
    cached_in_doc = doc.get("_bejson_field_map")
    if cached_in_doc is not None:
        return cached_in_doc

    fields = doc.get("Fields", [])
    if not fields:
        return {}

    field_names = tuple(f["name"] for f in fields)
    cache_key = (doc.get("Format_Version"), field_names)

    with _INDEX_CACHE_LOCK:
        field_map = _FIELD_MAP_CACHE.get(cache_key)
        if field_map is not None:
            _FIELD_MAP_CACHE.move_to_end(cache_key)
        else:
            field_map = {name: i for i, name in enumerate(field_names)}
            _FIELD_MAP_CACHE[cache_key] = field_map
            _FIELD_NAMES_CACHE[cache_key] = field_names
            while len(_FIELD_MAP_CACHE) > _FIELD_MAP_CACHE_MAX:
                old_k, _ = _FIELD_MAP_CACHE.popitem(last=False)
                _FIELD_NAMES_CACHE.pop(old_k, None)

    try:
        doc["_bejson_field_map"] = field_map
        doc["_bejson_field_names"] = field_names
    except Exception:
        pass

    return field_map

def bejson_core_get_field_names(doc: dict) -> tuple:
    """Returns cached tuple of positional field names for a BEJSON document."""
    if not isinstance(doc, dict):
        return ()
    names = doc.get("_bejson_field_names")
    if names is not None:
        return names
    fmap = bejson_core_get_field_map(doc)
    names = doc.get("_bejson_field_names")
    if names is not None:
        return names
    return tuple(fmap.keys())

def bejson_core_get_field_index(doc: dict, field_name: str) -> int:
    """Returns the positional index of a field name using the global cache."""
    return bejson_core_get_field_map(doc).get(field_name, -1)

def bejson_core_get_pk_index(doc: dict, pk_field: str) -> Dict[Any, int]:
    """
    Returns an O(1) {pk_value: row_index} map for a BEJSON document, cached both
    in-document and (when loaded from disk) in the global mtime-keyed PK cache.
    """
    if not isinstance(doc, dict):
        return {}
    in_doc = doc.get("_bejson_pk_indexes")
    if isinstance(in_doc, dict) and pk_field in in_doc:
        return in_doc[pk_field]

    source_sig = doc.get("_bejson_source_sig")
    if source_sig is not None:
        gkey = (*source_sig, pk_field)
        with _INDEX_CACHE_LOCK:
            cached = _PK_INDEX_CACHE.get(gkey)
            if cached is not None:
                _PK_INDEX_CACHE.move_to_end(gkey)
                idx_map = dict(cached)
                doc.setdefault("_bejson_pk_indexes", {})[pk_field] = idx_map
                return idx_map

    col = bejson_core_get_field_index(doc, pk_field)
    if col < 0:
        return {}
    idx_map: Dict[Any, int] = {}
    for i, row in enumerate(doc.get("Values", [])):
        if col < len(row):
            val = row[col]
            if val is not None and val not in idx_map:
                idx_map[val] = i

    if source_sig is not None:
        gkey = (*source_sig, pk_field)
        with _INDEX_CACHE_LOCK:
            _PK_INDEX_CACHE[gkey] = dict(idx_map)
            _PK_INDEX_CACHE.move_to_end(gkey)
            while len(_PK_INDEX_CACHE) > _PK_INDEX_CACHE_MAX:
                _PK_INDEX_CACHE.popitem(last=False)

    try:
        doc.setdefault("_bejson_pk_indexes", {})[pk_field] = idx_map
    except Exception:
        pass
    return idx_map

def bejson_core_find_row_index_by_pk(doc: dict, pk_field: str, pk_value: Any) -> int:
    """O(1) primary-key lookup returning row index or -1 if absent."""
    return bejson_core_get_pk_index(doc, pk_field).get(pk_value, -1)

def bejson_core_rows_as_dicts(doc: dict, offset: int = 0, limit: Optional[int] = None) -> list:
    """
    Convert BEJSON Values rows into dicts using the globally cached field map.
    Supports windowed pagination (offset/limit) so only requested rows are materialized.
    """
    names = bejson_core_get_field_names(doc)
    values = doc.get("Values", [])
    if offset or limit is not None:
        end = None if limit is None else (offset + limit)
        values = values[offset:end]
    return [dict(zip(names, row)) for row in values]


# --- Missing Functions for MFDB and Parser Compatibility ---

def bejson_core_load_string(content: str) -> Optional[dict]:
    try:
        return json.loads(content)
    except Exception as e:
        logging.error(f"[BEJSON_CORE] Failed to load JSON string: {e}")
        return None

def bejson_core_get_record_count(doc: dict) -> int:
    return len(doc.get("Values", []))

def bejson_core_add_record(doc: dict, record: list) -> bool:
    if len(record) != len(doc.get("Fields", [])):
        return False
    doc.setdefault("Values", []).append(record)
    return True

def bejson_core_remove_record(doc: dict, index: int) -> bool:
    values = doc.get("Values", [])
    if 0 <= index < len(values):
        values.pop(index)
        _invalidate_doc_pk_indexes(doc)
        return True
    return False

def bejson_core_update_field(doc: dict, row_index: int, field_name: str, value: Any) -> bool:
    idx = bejson_core_get_field_index(doc, field_name)
    if idx == -1: return False
    values = doc.get("Values", [])
    if 0 <= row_index < len(values):
        values[row_index][idx] = value
        return True
    return False


def bejson_core_get_version(doc: dict) -> str:
    return doc.get("Format_Version", "unknown")

