"""
# ============================================================
# File:         app.py
# Description:  Management_CMS - administrative Flask/BEJSON-MFDB app for
#               Links, Notes, Todos, and the public-hosting CMS layer
#               (Pages, Posts, Categories, Site Nav, Media) with static Build.
#               See dev/change-log.md for release history.
# Version:      5.11.0
# Date:         2026-12-05
# Author:       Elton Boehnen
# Contact:      eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
# RELATIONAL_ID: 1d6dc228-d1a6-4f19-a8f8-f90d7bccb5e6
# ============================================================
"""

import tempfile
from flask import Flask, render_template, request, jsonify, send_file, Response
from werkzeug.utils import secure_filename
from pathlib import Path
import json, os, sys, shutil, threading, traceback, logging, secrets, hmac, zipfile, re
import time as _time
from typing import Dict

# AUDIT FIX (L-3): Python version floor was undocumented. Path.unlink's
# missing_ok= kwarg (used below, in the legacy-file archive step) requires
# 3.8+; enforced here instead of failing later with a confusing TypeError.
if sys.version_info < (3, 8):
    sys.exit("Management_CMS requires Python 3.8 or newer "
              f"(found {sys.version_info.major}.{sys.version_info.minor}).")

# AUDIT FIX (L-1): threading/traceback used to be imported mid-file, in the
# BUILD section, instead of at the top with every other import — worked,
# but hid a real dependency and violated import conventions. Moved here.

VERSION = "5.11.1"

def get_script_path() -> Path:
    return Path(__file__).resolve().parent

SCRIPT_PATH = get_script_path()

# ── lib/ bootstrapping (5.7.2 — check local dependencies before core logic) ──
for lib_subdir_name in ("Core", "Management"):
    lib_subdir_path = str(SCRIPT_PATH / "lib" / lib_subdir_name)
    if lib_subdir_path not in sys.path:
        sys.path.insert(0, lib_subdir_path)

import lib_bejson_Core_mfdb_core as MFDBCore
from lib_bejson_Core_bejson_path_guard import bejson_safe_join
import lib_bejson_Management_scaffold as WebFrameworkScaffold
import lib_bejson_Management_bootstrap as Bootstrap
import lib_bejson_Management_config as Config
# AUDIT FIX (H-2): this used to say Notes/Tasks/Links/Nav/Media come from
# a separate lib/Management_Live/ directory ("copy-then-fix instead of
# modify-in-place, to respect Library Immutability for
# lib_bejson_Management_cli.py, which still depends on the originals").
# That's not what's on disk: no lib/Management_Live/ directory exists,
# sys.path only ever adds lib/Core and lib/Management, and the imports
# below are the plain lib_bejson_Management_* names. Checked what actually
# happened: the by-name migration (positional
# mfdb_core_add_entity_record() calls -> mfdb_core_add_entity_record_by_name())
# landed IN PLACE in lib/Management/lib_bejson_Management_notes.py and its
# siblings — confirmed via those files' own header changelogs and by
# grepping for mfdb_core_add_entity_record_by_name() calls, which are
# present and are what actually executes. The fix itself is real and
# live; only the "copied to a separate directory, originals left
# untouched for the CLI" claim was never true — the CLI, if it imports
# these same files directly, gets the migrated version too. Checked
# rather than left open: lib_bejson_Management_cli.py imports these same
# in-place-modified files, but only their public functions
# (management_notes_add(), etc.) — never the internal
# mfdb_core_add_entity_record*() calls directly — so the CLI picks up the
# same by-name fix automatically, with no signature change on its end to
# account for.
import lib_bejson_Management_notes as NotesLib
import lib_bejson_Management_tasks as TasksLib
import lib_bejson_Management_links as LinksLib
import lib_bejson_Management_nav as NavLib
import lib_bejson_Management_media as MediaLib
import lib_bejson_Management_init as CmsInit
import lib_bejson_Management_content as CmsContent
import lib_bejson_Management_taxonomy as CmsTaxonomy
import lib_bejson_Management_static_builder as StaticBuilder

# AUDIT FIX (L-2): print()-based logging replaced with the stdlib logging
# module. Still on-device-friendly (stderr by default), but now has levels,
# a consistent format, and a named logger other modules could plug into —
# previously debugging remotely meant grepping raw print() output with no
# level/timestamp/source information at all.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("Management_CMS")

app = Flask(__name__)

# AUDIT FIX (H-4): no cap on request body size meant a single upload could
# exhaust disk/memory with no server-side limit at all — the client-side
# form was the only thing stopping a huge file. 64 MB is generous for
# images/short video/audio/documents; bump via config.bejson if needed.
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024

# AUDIT FIX (SEC-03, partial): baseline security response headers on
# every response. X-Content-Type-Options stops a browser from ever
# re-sniffing a response's Content-Type against what the server declared
# — relevant here specifically because /media-files/ serves user-uploaded
# files where the declared type matters (see that route's own SVG
# handling). X-Frame-Options is SAMEORIGIN, not DENY: this app's own
# Preview feature legitimately iframes /preview/... from this same
# origin, so DENY would break a real feature; SAMEORIGIN still blocks
# a third-party site from framing this admin panel (clickjacking).
# Referrer-Policy limits what leaks in the Referer header on outbound
# navigation (e.g. clicking an external link pasted into content).
@app.after_request
def _add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    # AUDIT FIX (SEC-06): Baseline CSP on all responses (setdefault preserves
    # stricter per-route CSP such as default-src 'none' on /media-files/*.svg).
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: https:; frame-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'self'",
    )
    return response

# AUDIT FIX (REL-01): Centralized JSON error handlers so Flask never leaks
# HTML tracebacks or raw exception details on 404/405/413/500 responses.
@app.errorhandler(404)
def _handle_404(_err):
    return jsonify({"error": "Not found"}), 404

@app.errorhandler(405)
def _handle_405(_err):
    return jsonify({"error": "Method not allowed"}), 405

@app.errorhandler(413)
def _handle_413(_err):
    return jsonify({"error": "Upload exceeds maximum allowed size"}), 413

@app.errorhandler(500)
def _handle_500(err):
    log.error("Unhandled server error: %s", err)
    return jsonify({"error": "Internal server error"}), 500

# AUDIT FIX (H-1/M-7): the app previously had ZERO authentication or CSRF
# protection on any route — every admin action (including
# POST /api/factory-reset) was reachable by anything that could reach the
# bound host:port, LAN-adjacent or not. This is a single shared bearer
# token, not a full auth system (multi-user login is out of scope for a
# solo-admin tool), but it closes the worst of H-1/M-7 with one small,
# additive hook. Token is generated once and persisted to
# config/admin_token.txt (gitignored-by-convention, not committed) so it
# survives restarts; set MANAGEMENT_CMS_TOKEN in the environment to pin a
# specific value instead (e.g. shared across a team, or set by a launcher
# script). Set MANAGEMENT_CMS_NO_AUTH=1 to explicitly opt out (e.g. for a
# fully offline/localhost-only dev session) — off by default is not an
# option here, since the whole point is that "internal use" was silently
# doing the job of "no auth needed", which H-1 flagged as false.
_TOKEN_FILE = SCRIPT_PATH / "config" / "admin_token.txt"

def _load_or_create_admin_token() -> str:
    env_token = os.environ.get("MANAGEMENT_CMS_TOKEN")
    if env_token:
        return env_token
    if _TOKEN_FILE.exists():
        existing = _TOKEN_FILE.read_text(encoding="utf-8").strip()
        if existing:
            # AUDIT FIX (SEC-05): also correct perms on a file that
            # already existed before this fix shipped — otherwise a
            # token file created by an older version of this app stays
            # world-readable forever, since the chmod below this branch
            # only ever runs on first creation.
            try:
                os.chmod(_TOKEN_FILE, 0o600)
            except OSError:
                pass
            return existing
    token = secrets.token_urlsafe(32)
    _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    # AUDIT FIX (SEC-03): Create token file with 0o600 mode atomically via
    # os.open() so it is never briefly world-readable under default umask.
    fd = os.open(str(_TOKEN_FILE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as tf:
        tf.write(token)
    try:
        os.chmod(_TOKEN_FILE, 0o600)
    except OSError:
        pass
    return token

ADMIN_TOKEN = _load_or_create_admin_token()
AUTH_DISABLED = os.environ.get("MANAGEMENT_CMS_NO_AUTH") == "1"

# AUDIT FIX (H-1, round 2): the round-1 fix gated every route BUT "/" —
# and then handed the token to anyone hitting "/" by rendering it straight
# into the page (`var ADMIN_TOKEN = {{ admin_token | tojson }}`). Reaching
# "/" requires no token, so that inlining made the entire gate a no-op:
# GET / -> read the token out of the HTML -> use it on everything else.
# Caught in the round-2 audit; this is the real fix.
#
# "/" now serves a shell that DOES NOT know the token. The token still has
# to reach the browser somehow — it's persisted to _TOKEN_FILE, whose path
# (not the token value itself — that's the point) gets printed to the
# console/log at startup, and the person running the app reads the actual
# value from that file (same as any CLI tool's "here's your API key"
# flow) and pastes it into a small login prompt the page shows on first
# load.
# The browser then remembers it for the tab's lifetime via sessionStorage
# — never written back into any HTML response, never logged, and no
# longer accepted from a URL query string (the round-1 `?token=` fallback
# for GET-only navigations leaked into server logs and browser history;
# removed below in favor of a cookie, which the browser attaches
# automatically and which never appears in a URL).
#
# Two channels, by request type:
#  - State-changing requests (POST/PUT/DELETE) MUST send X-Admin-Token as
#    a header. A cross-site page cannot set custom headers on a form
#    submission, so this alone closes CSRF (M-7) regardless of the cookie.
#  - Read-only GET requests may additionally authenticate via the
#    "admin_token" cookie, because the two GET-only call sites that can't
#    attach a header — the live-preview iframe's src, and the ZIP download
#    link — need *some* automatic channel, and a cookie set on the app's
#    own origin is the standard one. This does NOT reopen CSRF: GET
#    requests are non-destructive by contract in this app (every mutating
#    route here is POST/PUT/DELETE), so a forged cross-site GET achieves
#    nothing a public visitor to the built site couldn't already do.
# AUDIT FIX (LOW #1): _TOKEN_FILE was defined a second time here
# (identical line, copy-paste scar) — harmless since it's the same
# constant, but in security-critical code duplicate state is worth
# removing outright rather than leaving as "harmless." Removed; the
# definition above (right before _load_or_create_admin_token()) is the
# only one now.
_AUTH_EXEMPT_PREFIXES = ("/static/", "/media-files/")
_AUTH_EXEMPT_PATHS = ("/", "/api/auth/check")

# AUDIT FIX (SEC-04): no failed-auth-attempt logging and no rate limit
# anywhere — a script could try tokens indefinitely with zero record and
# zero slowdown, and the operator would have no way to know it was
# happening. In-memory, per-process, single-dict tracking is sufficient
# here (this is a single-process Flask dev server for a solo-admin tool,
# not a multi-worker deployment where per-process state would under-count
# — if that ever changes, this needs a shared store instead). Threshold
# and window are deliberately generous (an operator fat-fingering their
# own token a few times must never get locked out of their own app) while
# still meaningfully slowing down automated guessing.
_AUTH_FAILURE_WINDOW_SECONDS = 300
_AUTH_FAILURE_THRESHOLD = 10
_AUTH_FAILURES_MAX_IPS = 2048
_AUTH_FAILURES_LOCK = threading.Lock()
_auth_failures: Dict[str, list] = {}

def _prune_auth_failures_locked(now: float) -> None:
    expired = [
        k for k, ts_list in _auth_failures.items()
        if not any(now - t < _AUTH_FAILURE_WINDOW_SECONDS for t in ts_list)
    ]
    for k in expired:
        _auth_failures.pop(k, None)
    while len(_auth_failures) > _AUTH_FAILURES_MAX_IPS:
        _auth_failures.pop(next(iter(_auth_failures)), None)

def _record_auth_failure(ip: str) -> None:
    now = _time.time()
    with _AUTH_FAILURES_LOCK:
        _prune_auth_failures_locked(now)
        attempts = [t for t in _auth_failures.get(ip, []) if now - t < _AUTH_FAILURE_WINDOW_SECONDS]
        attempts.append(now)
        _auth_failures[ip] = attempts
        count = len(attempts)
    log.warning("Failed admin-token attempt from %s (%d in the last %ds)",
                ip, count, _AUTH_FAILURE_WINDOW_SECONDS)

def _is_auth_rate_limited(ip: str) -> bool:
    now = _time.time()
    with _AUTH_FAILURES_LOCK:
        attempts = [t for t in _auth_failures.get(ip, []) if now - t < _AUTH_FAILURE_WINDOW_SECONDS]
        if attempts:
            _auth_failures[ip] = attempts
        else:
            _auth_failures.pop(ip, None)
        return len(attempts) >= _AUTH_FAILURE_THRESHOLD

@app.before_request
def _require_admin_token():
    if AUTH_DISABLED:
        return None
    if request.path in _AUTH_EXEMPT_PATHS or request.path.startswith(_AUTH_EXEMPT_PREFIXES):
        return None
    if _is_auth_rate_limited(request.remote_addr or "unknown"):
        return jsonify({"error": "Too many failed attempts — try again later"}), 429
    header_token = request.headers.get("X-Admin-Token")
    if header_token and hmac.compare_digest(header_token, ADMIN_TOKEN):
        return None
    if request.method == "GET":
        cookie_token = request.cookies.get("admin_token")
        if cookie_token and hmac.compare_digest(cookie_token, ADMIN_TOKEN):
            return None
    _record_auth_failure(request.remote_addr or "unknown")
    return jsonify({"error": "Unauthorized — missing or invalid admin token"}), 401

@app.route("/api/auth/check", methods=["GET"])
def auth_check():
    # AUDIT FIX (H-1, round 2): dedicated endpoint the login prompt calls
    # to verify a pasted token before storing it — also sets the
    # "admin_token" cookie (GET-only-nav auth channel, see block above) on
    # success, scoped Strict/Lax same-site so it's never sent cross-site.
    if _is_auth_rate_limited(request.remote_addr or "unknown"):
        return jsonify({"ok": False, "error": "Too many failed attempts — try again later"}), 429
    supplied = request.headers.get("X-Admin-Token", "")
    if not supplied or not hmac.compare_digest(supplied, ADMIN_TOKEN):
        _record_auth_failure(request.remote_addr or "unknown")
        return jsonify({"ok": False}), 401
    resp = jsonify({"ok": True})
    # AUDIT FIX (M-4): httponly was False with no JS anywhere reading
    # document.cookie for this — confirmed, not assumed — so there was no
    # reason to leave it readable to a future XSS. True now, denying any
    # injected script read access. Secure is conditional rather than
    # hardcoded True: this app's default bind is 127.0.0.1 over plain
    # HTTP (that's the point of the H-1 round-2 fix), and a hardcoded
    # Secure flag would make the cookie silently never get set on that
    # default path, since browsers drop Secure cookies on non-HTTPS
    # requests. request.is_secure reflects the actual connection the
    # login request arrived on.
    resp.set_cookie("admin_token", supplied, samesite="Strict", httponly=True,
                     secure=request.is_secure, path="/")
    return resp

# ── MFDB layout (per Management bootstrap deploy) — consistent "MFDB"
# subfolder for all three taxonomies ─────────────────────────────
CONTENT_ROOT    = SCRIPT_PATH / "Content"
ROOT_MANIFEST   = SCRIPT_PATH / "104a.mfdb.bejson"
NOTES_MANIFEST  = CONTENT_ROOT / "Notes" / "MFDB" / "104a.mfdb.bejson"
TASKS_MANIFEST  = CONTENT_ROOT / "Tasks" / "MFDB" / "104a.mfdb.bejson"
LINKS_MANIFEST  = CONTENT_ROOT / "Links" / "MFDB" / "104a.mfdb.bejson"
# PAGES_MANIFEST: the OLD admin Pages MFDB Bootstrap already deploys (flat
# category, no page_type/hierarchy). NavLink and (admin) Media are secondary
# entities living IN THIS manifest, per management_bootstrap_deploy() — this
# is where /api/nav/tree and the admin media-upload handler point, NOT the
# new management_cms Content/Page manifest below, which is a separate,
# public-hosting-layer Page entity with its own folder ("Content/Page",
# singular — Bootstrap's is "Content/Pages", plural — no path collision).
PAGES_MANIFEST  = CONTENT_ROOT / "Page" / "MFDB" / "104a.mfdb.bejson"
MEDIA_MANIFEST  = CONTENT_ROOT / "Media" / "MFDB" / "104a.mfdb.bejson"

# CMS_MANIFESTS: populated by ensure_scaffold_deployed() via management_cms_init().
# Keys: "cms_category", "cms_page", "cms_post", "cms_media" — the
# "cms_" prefix avoids colliding with Bootstrap's existing bare "page"/"nav"/
# "media"-shaped registrations for the admin Pages MFDB above.
CMS_MANIFESTS: dict = {}

def ensure_scaffold_deployed():
    """Deploys the Web_Framework scaffold + Management sections on first run. Idempotent."""
    if not (ROOT_MANIFEST.exists() and NOTES_MANIFEST.exists() and TASKS_MANIFEST.exists() and LINKS_MANIFEST.exists()):
        Bootstrap.management_bootstrap_deploy(str(SCRIPT_PATH), "Management_CMS")

    # management_cms_init() is safe to call on every startup regardless of the
    # guard above — it no-ops on manifests that already exist and no longer
    # re-registers an already-registered taxonomy (fixed; see that file's
    # docstring for why the old unconditional-register behavior was a bug).
    global CMS_MANIFESTS
    CMS_MANIFESTS = CmsInit.management_cms_init(str(SCRIPT_PATH), str(ROOT_MANIFEST), taxonomy_prefix="cms_")
    _ensure_cms_components_registered()
    # Pushes the canonical component/skeleton content (including the 5 CMS
    # defaults _ensure_cms_components_registered() just seeded) into THIS
    # app's own root manifest's ComponentMap/SkeletonStore, so
    # management_cms_render_layout()'s per-app-first lookup actually finds
    # local copies to edit, instead of falling straight through to the
    # canonical library store every time. This is what makes "customize the
    # public site's skeletons from inside the dashboard, no library edits"
    # actually true — without this call, root_manifest_path's own store
    # stayed empty for these 5 components and every render fell back to
    # canonical regardless.
    WebFrameworkScaffold.webframework_scaffold_resync_components(str(SCRIPT_PATH))

def _factory_reset() -> dict:
    """
    Wipes the app back to a clean, freshly-scaffolded state and immediately
    re-bootstraps in-process (no restart required).

    Backs up rather than permanently destroys: everything live gets moved
    (not deleted) into Persist/factory_reset_backups/<UTC timestamp>/,
    preserving the same relative layout, before re-running the full
    bootstrap sequence.

    IMPORTANT: the two legacy Persist/*.bejson files (homepage_data.bejson,
    config.bejson) are backed up and moved away too, not just left in
    place. Leaving them would cause _migrate_legacy_data()/
    _migrate_legacy_config() to silently re-import the old data the moment
    ensure_scaffold_deployed() runs again immediately after this function —
    which would defeat the entire point of a "clean default state" reset.
    Nothing is unrecoverably destroyed; the backup folder holds everything
    that was live before the reset.

    Wipes: the root manifest, Content/ (Notes/Tasks/Links/Pages/Category/
    Nav/Page/Post/media — including uploaded files, since UPLOADS_DIR lives
    under Content/media/), config/ (resets all Settings to factory
    defaults), Export/ (any previously built static site), and the two
    legacy Persist files.

    Does NOT touch: lib/ (application code), lib/Web_Framework/
    ComponentsMFDB (the canonical HTML skeleton library used as the Static
    Builder's fallback — these are factory-shipped templates, not user
    data, and wiping them would just require immediately re-seeding them
    via _ensure_cms_components_registered() anyway).
    """
    import datetime
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    backup_dir = SCRIPT_PATH / "Persist" / "factory_reset_backups" / timestamp
    backup_dir.mkdir(parents=True, exist_ok=True)

    targets = {
        "root_manifest": ROOT_MANIFEST,
        "content": CONTENT_ROOT,
        "config": SCRIPT_PATH / "config",
        "export": SCRIPT_PATH / "Export",
    }
    moved = {}
    for name, src in targets.items():
        if src.exists():
            dest = backup_dir / src.name
            shutil.move(str(src), str(dest))
            moved[name] = str(dest)

    global CMS_MANIFESTS
    CMS_MANIFESTS = {}

    # Re-bootstrap immediately, in-process — the reset is usable right away,
    # no restart needed. This unconditionally re-deploys (not guarded by the
    # existence check in ensure_scaffold_deployed(), since we just moved
    # everything that check looks for).
    Bootstrap.management_bootstrap_deploy(str(SCRIPT_PATH), "Management_CMS")
    CMS_MANIFESTS = CmsInit.management_cms_init(str(SCRIPT_PATH), str(ROOT_MANIFEST), taxonomy_prefix="cms_")
    _ensure_cms_components_registered()
    WebFrameworkScaffold.webframework_scaffold_resync_components(str(SCRIPT_PATH))

    return {"backed_up_to": str(backup_dir), "moved": moved}

def _ensure_cms_components_registered():
    """
    One-time seed: registers factory-default HTML skeletons for the five
    component IDs lib_bejson_Management_static_builder.py expects
    (management_cms_home/page/post/category_archive/tag_archive), matching
    this app's BECSS design tokens (true black background, #DE2626 accent,
    white text). Without this, /api/build fails immediately on a fresh
    install — management_cms_render_layout() fails loudly by design rather
    than silently falling back to placeholder markup, so *something* has to
    register these once. Registered canonically (not per-app) since these
    are meant as the shared factory defaults every app falls back to; an
    app can still override any one of them locally later (see
    management_cms_render_layout()'s per-app-first lookup).

    BUG FIX (significant): every template now includes a real <header>
    (site title, linking home) + <nav>{{nav_html}}</nav> + <footer>,
    instead of a bare <h1>+content with no site chrome at all. Previously
    the nav_html token wasn't even threaded into these templates because
    nothing upstream was passing real nav data (see the fix in
    lib_bejson_Management_static_builder.py's _management_cms_get_nav_html())
    — a built site looked like disconnected page fragments with no shared
    navigation, which is very likely what "no website template, just
    nothing" was describing. Basic layout CSS (max-width container,
    reasonable type scale) is inlined directly in each template rather than
    a separate stylesheet, since these skeletons need to be fully
    self-contained (no guaranteed external asset pipeline at this stage).
    """
    import lib_bejson_Management_components as WebFrameworkComponents

    shared_style = (
        '<style>'
        'body{background:#000;color:#fff;font-family:Inter,sans-serif;margin:0;}'
        '.becss-c-site-header{display:flex;align-items:center;justify-content:space-between;'
        'padding:1rem 1.5rem;border-bottom:1px solid #2a2a2a;}'
        '.becss-c-site-header__title{color:#fff;text-decoration:none;font-size:1.1rem;font-weight:700;}'
        '.becss-c-site-header__title:hover{color:#DE2626;}'
        '.becss-c-nav{list-style:none;display:flex;gap:.4rem;margin:0;padding:0;flex-wrap:wrap;}'
        # SIDEBAR-STYLE FIX (2026-07-25, requested directly — "sidebar
        # looks kind of goofy, use the sidebar design from the two
        # templates"): previously nav links were plain inline text with
        # no padding or row treatment, and a group label sat crammed
        # inline next to its (horizontally wrapping) link list — looked
        # cramped and disorganized, especially in the narrow mobile
        # flyout. Reworked into proper tree-style rows: each link is now
        # a full padded row with a hover background + red left-accent
        # border on hover, matching the reference docs' .becss-tree__row
        # treatment, and each group is a labeled vertical stack instead
        # of an inline label-plus-wrapped-links strip. Not copying the
        # reference docs' JS expand/collapse behavior or admin-style
        # icons — just the row/hover visual language, applied to the
        # existing nav structure.
        '.becss-c-nav__link{display:inline-flex;align-items:center;color:#ccc;text-decoration:none;'
        'font-size:.9rem;padding:.45rem .7rem;border-radius:4px;'
        'transition:background-color .15s ease,color .15s ease;}'
        '.becss-c-nav__link:hover{background-color:#1a1a1a;color:#fff;}'
        '.becss-c-nav__submenu{list-style:none;margin:.2rem 0 .2rem 1rem;padding:0;'
        'display:flex;flex-direction:column;gap:.15rem;}'
        '.becss-c-nav-group{display:flex;flex-direction:column;gap:.15rem;}'
        '.becss-c-nav-group__label{font-size:.68rem;text-transform:uppercase;letter-spacing:.08em;'
        'color:#777;padding:.3rem .7rem 0;}'
        '.becss-c-main{max-width:720px;margin:0 auto;padding:2rem 1.5rem;line-height:1.6;}'
        '.becss-c-main h1{color:#DE2626;margin-top:0;}'
        '.becss-c-main a{color:#DE2626;}'
        '.becss-c-site-footer{text-align:center;padding:1.5rem;border-top:1px solid #2a2a2a;'
        'color:#777;font-size:.78rem;margin-top:2rem;}'
        '.becss-c-hamburger{display:none;background:none;border:0;color:#fff;font-size:1.4rem;'
        'line-height:1;cursor:pointer;padding:.25rem .5rem;}'
        '#becssNavOv{display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:998;}'
        '@media(max-width:640px){'
        '.becss-c-hamburger{display:block;}'
        '#becssNav{position:fixed;top:0;right:0;bottom:0;width:78vw;max-width:300px;'
        'background:#0a0a0a;border-left:1px solid #2a2a2a;padding:3.5rem 1.25rem 1.5rem;'
        'transform:translateX(100%);transition:transform .2s ease;z-index:999;overflow-y:auto;}'
        '#becssNav.becss-is-open{transform:translateX(0);}'
        '#becssNav.becss-is-open ~ #becssNavOv{display:block;}'
        '#becssNav .becss-c-nav{flex-direction:column;gap:.1rem;align-items:stretch;}'
        '#becssNav .becss-c-nav__link{padding:.7rem .9rem;border-radius:6px;}'
        '#becssNav .becss-c-nav__link:hover{background-color:#1a1a1a;color:#fff;'
        'border-left:3px solid #DE2626;padding-left:calc(.9rem - 3px);}'
        '#becssNav .becss-c-nav-group__label{padding:.9rem .3rem .2rem;}'
        '}'
        # SHARED-FEED-COMPONENT FIX (2026-07-22, requested directly): CSS
        # for management_cms_shared_render_feed()'s cards — one surface
        # shared by category archives, tag archives, and the homepage
        # recent-posts widget instead of three separately-styled lists.
        '.becss-c-feed{display:flex;flex-direction:column;gap:1.25rem;}'
        '.becss-c-feed__card{border:1px solid #2a2a2a;border-radius:6px;padding:1.1rem 1.25rem;'
        'transition:border-color .15s ease;}'
        '.becss-c-feed__card:hover{border-color:#DE2626;}'
        '.becss-c-feed__title{margin:0 0 .35rem;font-size:1.15rem;}'
        '.becss-c-feed__title a{color:#fff;}'
        '.becss-c-feed__title a:hover{color:#DE2626;}'
        '.becss-c-feed__meta{font-size:.8rem;color:#888;margin-bottom:.5rem;}'
        '.becss-c-feed__excerpt{margin:0;color:#ccc;font-size:.92rem;line-height:1.5;}'
        '.becss-c-feed__empty{color:#888;font-style:italic;}'
        '.becss-c-widget .becss-c-feed{margin-top:.75rem;}'
        '.becss-c-widget .becss-c-feed__card{padding:.75rem .9rem;}'
        # HOMEPAGE HERO FIX (2026-07-28): CSS for the new hero block on
        # the auto-generated homepage (site title + tagline, styled
        # distinctly from a regular <h1>/<p> so the front page reads as
        # a front page instead of just the top of a feed list).
        '.becss-c-hero{padding:2.5rem 0 2rem;margin-bottom:1.5rem;border-bottom:1px solid #2a2a2a;'
        'text-align:center;}'
        '.becss-c-hero__title{font-size:2.1rem;margin:0 0 .5rem;color:#fff;}'
        '.becss-c-hero__tagline{font-size:1.05rem;color:#999;margin:0;}'
        # FEED PAGINATION FIX (2026-07-28): CSS for
        # management_cms_shared_render_pagination_nav()'s output — used on
        # the homepage feed, category archives, and tag archives once any
        # of them has more than one page of posts.
        '.becss-c-pagination{display:flex;gap:.4rem;flex-wrap:wrap;margin-top:1.5rem;'
        'padding-top:1.25rem;border-top:1px solid #2a2a2a;}'
        '.becss-c-pagination__link{padding:.4rem .75rem;border:1px solid #2a2a2a;border-radius:4px;'
        'color:#ccc;text-decoration:none;font-size:.85rem;}'
        '.becss-c-pagination__link:hover{border-color:#DE2626;color:#fff;}'
        '.becss-c-pagination__link--active{background-color:#DE2626;border-color:#DE2626;color:#fff;}'
        '</style>'
    )

    def page_shell(title_tag_content, body_html, meta_description="", og_type="website"):
        # PROFESSIONAL-POLISH FIX (2026-07-22, requested after live-site
        # review): added lang="en" (was missing on every exported page —
        # a real accessibility/SEO gap) and a viewport meta tag (was
        # missing entirely, so the mobile-responsive CSS below had nothing
        # to actually engage on a phone — the hamburger nav existed in
        # CSS with no way to trigger mobile layout at all). Nav is now a
        # real collapsible hamburger menu on narrow screens instead of a
        # plain inline list that would have just wrapped/overflowed.
        meta = f'<meta name="description" content="{meta_description}">' if meta_description else ""
        # SEO/SOCIAL-SHARING FIX (2026-07-27, requested directly — "get to
        # work on whatever is not done"): previously no favicon and no
        # Open Graph tags at all, so shared links had no preview and
        # browser tabs had no icon. Favicon is a self-contained inline SVG
        # data URI (a red circle on black, matching the site's own
        # #DE2626/black palette) — no image asset to generate or ship.
        # OG tags use {{og_title}}/{{og_description}}/{{canonical_url}}
        # tokens populated per-page by each builder function in
        # lib_bejson_Management_static_builder.py; og:description
        # falls back to an empty string cleanly (no dangling content="").
        favicon = (
            "<link rel=\"icon\" href=\"data:image/svg+xml,"
            "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E"
            "%3Crect width='100' height='100' fill='%23000'/%3E"
            "%3Ccircle cx='50' cy='50' r='32' fill='%23DE2626'/%3E%3C/svg%3E\">"
        )
        og_tags = (
            f'<meta property="og:type" content="{og_type}">'
            f'<meta property="og:site_name" content="{{{{site_title}}}}">'
            f'<meta property="og:title" content="{{{{og_title}}}}">'
            f'<meta property="og:description" content="{{{{og_description}}}}">'
            f'<meta property="og:url" content="{{{{canonical_url}}}}">'
            f'<link rel="canonical" href="{{{{canonical_url}}}}">'
            f'<meta name="twitter:card" content="summary">'
        )
        return (
            f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title_tag_content}</title>{meta}{favicon}{og_tags}'
            f'{shared_style}</head><body>'
            f'<header class="becss-c-site-header">'
            f'<a class="becss-c-site-header__title" href="/index.html">{{{{site_title}}}}</a>'
            f'<button class="becss-c-hamburger" aria-label="Menu" '
            f'onclick="document.getElementById(\'becssNav\').classList.toggle(\'becss-is-open\')">&#9776;</button>'
            f'<nav id="becssNav">{{{{nav_html}}}}</nav>'
            f'<div id="becssNavOv" '
            f'onclick="document.getElementById(\'becssNav\').classList.remove(\'becss-is-open\')"></div>'
            f'</header>'
            f'<main class="becss-c-main">{body_html}</main>'
            f'<footer class="becss-c-site-footer">{{{{site_title}}}}</footer>'
            f'</body></html>'
        )

    defaults = {
        "management_cms_home": (
            "Home Page",
            page_shell("{{site_title}}", "{{content_html}}"),
        ),
        "management_cms_page": (
            "Page",
            page_shell("{{title}} — {{site_title}}", "<h1>{{title}}</h1>{{content_html}}", "{{meta_description}}"),
        ),
        "management_cms_post": (
            "Post",
            page_shell(
                "{{title}} — {{site_title}}",
                # PROFESSIONAL-POLISH FIX (2026-07-22): previously
                # hardcoded "By {{author}} · {{published_at}} ·
                # {{category_title}}" and "Tags: {{tags}}" unconditionally
                # — left a dangling "· " when category (or author) was
                # empty, an orphaned "Tags:" label with nothing after it,
                # and printed published_at as a raw ISO timestamp. Both
                # are now pre-built conditionally server-side (see
                # _management_cms_build_post() in
                # lib_bejson_Management_static_builder.py) into
                # {{post_meta_html}}/{{tags_html}} tokens that are already
                # empty strings when there's nothing to show.
                '<h1>{{title}}</h1>{{post_meta_html}}{{content_html}}{{tags_html}}',
                og_type="article",
            ),
        ),
        "management_cms_category_archive": (
            "Category Archive",
            # SHARED-FEED-COMPONENT FIX (2026-07-22): post_list_html is now
            # a self-contained management_cms_shared_render_feed() output
            # (a <div class="becss-c-feed"> of cards), not a bare list of
            # <li> — the old "<ul>{{post_list_html}}</ul>" wrapper would
            # have put a <div> directly inside a <ul>, which is invalid
            # HTML. Removed.
            page_shell("{{category_title}} — {{site_title}}", "<h1>{{category_title}}</h1><p>{{category_description}}</p>{{post_list_html}}"),
        ),
        "management_cms_tag_archive": (
            "Tag Archive",
            page_shell("#{{tag_name}} — {{site_title}}", "<h1>#{{tag_name}}</h1>{{post_list_html}}"),
        ),
    }
    for component_id, (label, html) in defaults.items():
        # BUG FIX (root cause of a repeatedly-recurring problem this
        # session): this loop used to call webframework_components_register()
        # unconditionally, every single time this function ran — which is
        # every app startup, per ensure_scaffold_deployed() above having no
        # guard around calling it. webframework_components_register()
        # itself unconditionally overwrites an existing skeleton's content
        # (see _upsert_skeleton() in lib_bejson_Management_components.py),
        # so despite this function's own docstring calling it a "one-time
        # seed," it actually clobbered the canonical SkeletonStore back to
        # these hardcoded factory defaults on every restart — silently
        # destroying any customization (like the exported-site redesign
        # built earlier this session) that only lived in the canonical
        # copy and wasn't also protected by a user_customized flag on some
        # app's own root manifest. Root-caused via direct code reading
        # after this exact symptom recurred three times; now actually
        # checks for an existing registration first, matching what the
        # docstring already claimed this did.
        if WebFrameworkComponents.webframework_components_get_record(component_id) is not None:
            continue
        WebFrameworkComponents.webframework_components_register(component_id, label, html_content=html)


ensure_scaffold_deployed()

# ── Row → response-dict (preserves the original API's JSON shape) ──────────

def link_to_dict(r):
    return {
        "link_id":     r["id"],
        "title":       r["label"],
        "url":         r["url"],
        "category":    r["category"],
        "icon":        r["icon"],
        "description": r["description"],
    }

def note_to_dict(r):
    return {
        "note_id":       r["id"],
        "note_title":    r["label"],
        "note_content":  r["content"],
        "note_color":    r["color"],
        "note_category": r["category"],
    }

def cat_to_dict(r):
    return {
        "cat_id":   r["cat_id"],
        "cat_name": r["cat_name"],
    }

def todo_to_dict(r):
    return {
        "todo_id":     r["id"],
        "todo_text":   r["label"],
        "done":        bool(r["done"]) if r["done"] is not None else False,
        "priority":    r["priority"] or "medium",
        "todo_detail": r["detail"] or "",
        "todo_category": r["category"],
    }

def page_to_dict(r):
    return {
        "id": r["id"], "category_id": r.get("category_id_fk"), "slug": r["slug"],
        "status": r["status"], "page_type": r.get("page_type", "content"),
        # BUG FIX: "title" is a newly-added field (see PAGE_FIELDS in
        # lib_bejson_Management_content.py) — existing pages created
        # before this fix won't have it at all. Falls back to slug so the
        # editor still shows something recognizable instead of a blank
        # title field for those older rows.
        "title": r.get("title") or r["slug"],
        "meta_description": r.get("meta_description", ""), "layout": r.get("layout", "default"),
        "content_html": r.get("content_html", ""), "content_markdown": r.get("content_markdown", ""),
        "author": r.get("author", ""), "featured_image": r.get("featured_image", ""),
        "parent_page_id": r.get("parent_page_id_fk"), "sort_order": r.get("sort_order", 0),
        "created_at": r.get("created_at"), "updated_at": r.get("updated_at"),
        "excerpt": r.get("excerpt", ""),  # FEATURE #6 (2026-09-12)
        "locked_at": r.get("locked_at") or "", "locked_by": r.get("locked_by") or "",  # FEATURE #5 (2026-09-12)
    }

def post_to_dict(r):
    return {
        "id": r["id"], "category_id": r.get("category_id_fk"), "title": r["title"], "slug": r["slug"],
        "status": r["status"], "content_html": r.get("content_html", ""),
        "content_markdown": r.get("content_markdown", ""), "author": r.get("author", ""),
        "featured_image": r.get("featured_image", ""), "published_at": r.get("published_at", ""),
        "scheduled_at": r.get("scheduled_at", ""), "tag_ids": r.get("tag_ids") or [],
        "created_at": r.get("created_at"), "updated_at": r.get("updated_at"),
        "excerpt": r.get("excerpt", ""),  # FEATURE #6 (2026-09-12)
        "locked_at": r.get("locked_at") or "", "locked_by": r.get("locked_by") or "",  # FEATURE #5 (2026-09-12)
    }

def cms_category_to_dict(r):
    return {
        "id": r["id"], "parent_id": r.get("parent_id"), "category_type": r.get("category_type", "post"),
        "title": r["title"], "description": r.get("description", ""), "slug": r.get("slug", ""),
    }

def navlink_to_dict(r):
    return {
        "nav_id": r["nav_id"], "parent_id": r.get("parent_id"), "label": r["nav_label"],
        "url": r["nav_url"], "target": r.get("nav_target", "_self"),
        "position": r.get("nav_position", 0), "active": bool(r.get("nav_active", True)),
    }

def admin_media_to_dict(r):
    file_type = r.get("file_type")
    external_url = r.get("external_url", "")

    if file_type == "youtube":
        video_id = MediaLib._extract_youtube_video_id(external_url) or ""
        url = external_url
        thumbnail_url = f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg" if video_id else None
    elif file_type == "external_image":
        url = external_url
        thumbnail_url = external_url
    else:
        url = f"/media-files/{os.path.basename(r['original_path'])}" if r.get("original_path") else None
        thumbnail_url = url

    return {
        "media_id": r["media_id"], "filename": r["filename"], "file_type": file_type,
        "mime_type": r.get("mime_type"), "file_size_bytes": r.get("file_size_bytes"),
        "width": r.get("width"), "height": r.get("height"), "file_hash": r.get("file_hash", ""),
        "webp_path": r.get("webp_path", ""), "alt_text": r.get("alt_text", ""),
        "external_url": external_url, "url": url, "thumbnail_url": thumbnail_url,
    }

# ── Config now lives in lib_bejson_Management_config.py ─────────────────

# ── Routes ───────────────────────────────────────────────────

@app.route("/")
def index():
    # AUDIT FIX (H-1, round 2): no longer passes admin_token to the
    # template — see the block above _require_admin_token for why that
    # was a full auth bypass. The page now prompts for the token
    # client-side instead of being handed it for free.
    return render_template("index.html", version=VERSION)

# LINKS

@app.route("/api/links", methods=["GET"])
def get_links():
    links = [link_to_dict(r) for r in LinksLib.management_links_list(str(LINKS_MANIFEST))]
    cats = {}
    for lnk in links:
        cats.setdefault(lnk["category"] or "Uncategorized", []).append(lnk)
    link_categories = [cat_to_dict(r) for r in LinksLib.management_links_category_list(str(LINKS_MANIFEST))]
    return jsonify({"links": links, "categories": cats, "link_categories": link_categories})

@app.route("/api/links", methods=["POST"])
def add_link():
    data = request.get_json(silent=True) or {}
    missing = [f for f in ["title", "url"] if not (data.get(f) or "").strip()]
    if missing: return jsonify({"error": f"Missing: {', '.join(missing)}"}), 400
    lid = LinksLib.management_links_add(
        str(LINKS_MANIFEST),
        title=data["title"].strip(),
        url=data["url"].strip(),
        category=data.get("category") or None,
        icon=(data.get("icon") or "").strip(),
        description=(data.get("description") or "").strip(),
    )
    return jsonify({"ok": True, "link_id": lid})

@app.route("/api/links/<lid>", methods=["PUT"])
def update_link(lid):
    data = request.get_json(silent=True) or {}
    fields = {}
    if "title"       in data: fields["label"]       = (data["title"] or "").strip()
    if "url"         in data: fields["url"]         = (data["url"] or "").strip()
    if "category"    in data: fields["category"]    = data["category"] or None
    if "icon"        in data: fields["icon"]        = (data["icon"] or "").strip()
    if "description" in data: fields["description"] = (data["description"] or "").strip()
    if LinksLib.management_links_update(str(LINKS_MANIFEST), lid, **fields):
        return jsonify({"ok": True})
    return jsonify({"error": "Not found"}), 404

@app.route("/api/links/<lid>", methods=["DELETE"])
def delete_link(lid):
    if LinksLib.management_links_delete(str(LINKS_MANIFEST), lid):
        return jsonify({"ok": True})
    return jsonify({"error": "Not found"}), 404

# LINK CATEGORIES

@app.route("/api/link-categories", methods=["GET"])
def get_link_categories():
    return jsonify({"categories": [cat_to_dict(r) for r in LinksLib.management_links_category_list(str(LINKS_MANIFEST))]})

@app.route("/api/link-categories", methods=["POST"])
def add_link_category():
    data = request.get_json(silent=True) or {}
    name = (data.get("cat_name") or "").strip()
    if not name: return jsonify({"error": "cat_name required"}), 400
    existing = [c["cat_name"].lower() for c in LinksLib.management_links_category_list(str(LINKS_MANIFEST))]
    if name.lower() in existing: return jsonify({"error": "Category already exists"}), 409
    cid = LinksLib.management_links_category_add(str(LINKS_MANIFEST), name)
    return jsonify({"ok": True, "cat_id": cid})

@app.route("/api/link-categories/<cid>", methods=["PUT"])
def update_link_category(cid):
    data = request.get_json(silent=True) or {}
    name = (data.get("cat_name") or "").strip()
    if not name: return jsonify({"error": "cat_name required"}), 400
    if not MFDBCore.mfdb_core_update_entity_record_bulk_by_pk(
        str(LINKS_MANIFEST), "LinkCategory", "cat_id", cid, {"cat_name": name}
    ):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/link-categories/<cid>", methods=["DELETE"])
def delete_link_category(cid):
    # management_links_category_delete already self-heals: nulls out
    # category on any links that referenced it before removing the category.
    if not LinksLib.management_links_category_delete(str(LINKS_MANIFEST), cid):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

# NOTE CATEGORIES

@app.route("/api/note-categories", methods=["GET"])
def get_note_categories():
    return jsonify({"categories": [cat_to_dict(r) for r in NotesLib.management_notes_category_list(str(NOTES_MANIFEST))]})

@app.route("/api/note-categories", methods=["POST"])
def add_note_category():
    data = request.get_json(silent=True) or {}
    name = (data.get("cat_name") or "").strip()
    if not name: return jsonify({"error": "cat_name required"}), 400
    existing = [c["cat_name"].lower() for c in NotesLib.management_notes_category_list(str(NOTES_MANIFEST))]
    if name.lower() in existing: return jsonify({"error": "Category already exists"}), 409
    cid = NotesLib.management_notes_category_add(str(NOTES_MANIFEST), name)
    return jsonify({"ok": True, "cat_id": cid})

@app.route("/api/note-categories/<cid>", methods=["PUT"])
def update_note_category(cid):
    data = request.get_json(silent=True) or {}
    name = (data.get("cat_name") or "").strip()
    if not name: return jsonify({"error": "cat_name required"}), 400
    if not MFDBCore.mfdb_core_update_entity_record_bulk_by_pk(
        str(NOTES_MANIFEST), "NoteCategory", "cat_id", cid, {"cat_name": name}
    ):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/note-categories/<cid>", methods=["DELETE"])
def delete_note_category(cid):
    if not NotesLib.management_notes_category_delete(str(NOTES_MANIFEST), cid):
        return jsonify({"error": "Not found"}), 404
    # Null out notes that referenced this category
    for n in NotesLib.management_notes_list(str(NOTES_MANIFEST)):
        if n["category"] == cid:
            MFDBCore.mfdb_core_update_entity_record_by_pk(str(NOTES_MANIFEST), "Note", "id", n["id"], "category", None)
    return jsonify({"ok": True})

# NOTES

@app.route("/api/notes", methods=["GET"])
def get_notes():
    notes = [note_to_dict(r) for r in NotesLib.management_notes_list(str(NOTES_MANIFEST))]
    cats  = [cat_to_dict(r)  for r in NotesLib.management_notes_category_list(str(NOTES_MANIFEST))]
    return jsonify({"notes": notes, "categories": cats})

# AUDIT FIX (M-2, round 2): the round-1 pass validated note_color only on
# the RENDER path (templates/index.html's card background) — the round-2
# audit correctly flagged that the SAVE path still round-trips whatever
# value is sent, so a raw API call (bypassing the swatch-only UI) could
# still store a non-palette value, which the next render would then just
# fall back from rather than actually rejecting. Mirrors the frontend's
# NOTE_COLS list — kept in sync manually since this is Python, not shared
# JS/Py constants; if the swatch palette in templates/index.html changes,
# update this too.
_NOTE_COLS = frozenset(("#f5f5f5", "#fef9c3", "#d1fae5", "#dbeafe", "#fce7f3", "#ede9fe"))

def _clean_note_color(value):
    return value if value in _NOTE_COLS else "#f5f5f5"

@app.route("/api/notes", methods=["POST"])
def add_note():
    data = request.get_json(silent=True) or {}
    if not (data.get("note_title") or "").strip():
        return jsonify({"error": "note_title required"}), 400
    nid = NotesLib.management_notes_add(
        str(NOTES_MANIFEST),
        title=data["note_title"].strip(),
        content=(data.get("note_content") or "").strip(),
        color=_clean_note_color(data.get("note_color")),
        category=data.get("note_category") or None,
    )
    return jsonify({"ok": True, "note_id": nid})

@app.route("/api/notes/<nid>", methods=["PUT"])
def update_note(nid):
    data = request.get_json(silent=True) or {}
    fields = {}
    if "note_title"    in data: fields["label"]    = (data["note_title"] or "").strip()
    if "note_content"  in data: fields["content"]  = (data["note_content"] or "").strip()
    if "note_color"    in data: fields["color"]    = _clean_note_color(data.get("note_color"))
    if "note_category" in data: fields["category"] = data["note_category"] or None
    if NotesLib.management_notes_update(str(NOTES_MANIFEST), nid, **fields):
        return jsonify({"ok": True})
    return jsonify({"error": "Not found"}), 404

@app.route("/api/notes/<nid>", methods=["DELETE"])
def delete_note(nid):
    if NotesLib.management_notes_delete(str(NOTES_MANIFEST), nid):
        return jsonify({"ok": True})
    return jsonify({"error": "Not found"}), 404

# TODOS

@app.route("/api/todos", methods=["GET"])
def get_todos():
    order = {"high": 0, "medium": 1, "low": 2}
    todos = [todo_to_dict(r) for r in TasksLib.management_tasks_list(str(TASKS_MANIFEST))]
    todos.sort(key=lambda t: (t["done"], order.get(t["priority"] or "low", 2)))
    task_categories = [cat_to_dict(r) for r in TasksLib.management_tasks_category_list(str(TASKS_MANIFEST))]
    return jsonify({"todos": todos, "task_categories": task_categories})

@app.route("/api/todos", methods=["POST"])
def add_todo():
    data = request.get_json(silent=True) or {}
    if not (data.get("todo_text") or "").strip():
        return jsonify({"error": "todo_text required"}), 400
    tid = TasksLib.management_tasks_add(
        str(TASKS_MANIFEST),
        text=data["todo_text"].strip(),
        priority=data.get("priority", "medium"),
        detail=(data.get("todo_detail") or "").strip(),
        category=data.get("todo_category") or None,
    )
    return jsonify({"ok": True, "todo_id": tid})

@app.route("/api/todos/<tid>", methods=["PUT"])
def update_todo(tid):
    data = request.get_json(silent=True) or {}
    fields = {}
    if "todo_text"     in data: fields["label"]    = (data["todo_text"] or "").strip()
    if "done"          in data: fields["done"]     = bool(data["done"])
    if "priority"      in data: fields["priority"] = data["priority"] or "medium"
    if "todo_detail"   in data: fields["detail"]   = (data["todo_detail"] or "").strip()
    if "todo_category" in data: fields["category"] = data["todo_category"] or None
    if TasksLib.management_tasks_update(str(TASKS_MANIFEST), tid, **fields):
        return jsonify({"ok": True})
    return jsonify({"error": "Not found"}), 404

@app.route("/api/todos/<tid>", methods=["DELETE"])
def delete_todo(tid):
    if TasksLib.management_tasks_delete(str(TASKS_MANIFEST), tid):
        return jsonify({"ok": True})
    return jsonify({"error": "Not found"}), 404

@app.route("/api/todos/clear-done", methods=["POST"])
def clear_done_todos():
    for t in TasksLib.management_tasks_list(str(TASKS_MANIFEST)):
        if t["done"] is True:
            TasksLib.management_tasks_delete(str(TASKS_MANIFEST), t["id"])
    return jsonify({"ok": True})

# TASK CATEGORIES

@app.route("/api/task-categories", methods=["GET"])
def get_task_categories():
    return jsonify({"categories": [cat_to_dict(r) for r in TasksLib.management_tasks_category_list(str(TASKS_MANIFEST))]})

@app.route("/api/task-categories", methods=["POST"])
def add_task_category():
    data = request.get_json(silent=True) or {}
    name = (data.get("cat_name") or "").strip()
    if not name: return jsonify({"error": "cat_name required"}), 400
    existing = [c["cat_name"].lower() for c in TasksLib.management_tasks_category_list(str(TASKS_MANIFEST))]
    if name.lower() in existing: return jsonify({"error": "Category already exists"}), 409
    cid = TasksLib.management_tasks_category_add(str(TASKS_MANIFEST), name)
    return jsonify({"ok": True, "cat_id": cid})

@app.route("/api/task-categories/<cid>", methods=["PUT"])
def update_task_category(cid):
    data = request.get_json(silent=True) or {}
    name = (data.get("cat_name") or "").strip()
    if not name: return jsonify({"error": "cat_name required"}), 400
    if not MFDBCore.mfdb_core_update_entity_record_bulk_by_pk(
        str(TASKS_MANIFEST), "TaskCategory", "cat_id", cid, {"cat_name": name}
    ):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/task-categories/<cid>", methods=["DELETE"])
def delete_task_category(cid):
    # management_tasks_category_delete already self-heals: nulls out
    # category on any tasks that referenced it before removing the category.
    if not TasksLib.management_tasks_category_delete(str(TASKS_MANIFEST), cid):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

# CMS: PAGES (public-hosting layer — lib_bejson_Management_content.py)

# CMS content_html/content_markdown safety pipeline (balanced-tag lint,
# AUDIT FIX SEC-01 sanitizer, FEATURE #2 markdown render) -- EXTRACTED
# (2026-09-26) to lib_bejson_Management_content_safety.py so
# lib_bejson_Management_cli.py's page/post create/update can run the
# exact same pipeline this app's own /api/pages*//api/posts* routes
# always have, instead of bypassing it entirely (a real stored-XSS gap
# for CLI-authored content). _lint_content_html/_sanitize_content_html/
# _render_markdown are unchanged from their former in-file definitions
# -- every call site below this point is untouched. See that module's
# own docstring for the full before/after.
from lib_bejson_Management_content_safety import _lint_content_html, _sanitize_content_html, _render_markdown

def _parse_front_matter(text: str):
    """
    FEATURE #15 (2026-09-12): minimal front-matter extraction for .md
    imports (see import_page()/import_post() below) — not a YAML parser
    (avoids adding pyyaml as a dependency; same Termux/stdlib-only
    reasoning _render_markdown() above already gives). Only supports
    flat "key: value" lines inside a leading "---\\n...\\n---" block;
    nested maps/lists are out of scope and would just be kept as a
    literal string value, not parsed further. Returns
    (front_matter_dict, remaining_body) — front_matter_dict is {} and
    body is the original text unchanged if no front-matter block is
    present at the very start of the file.
    """
    text = text.lstrip("\ufeff")
    front_matter_match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, flags=re.DOTALL)
    if not front_matter_match:
        return {}, text
    front_matter_fields = {}
    for raw_line in front_matter_match.group(1).split("\n"):
        stripped_line = raw_line.strip()
        if not stripped_line or stripped_line.startswith("#") or ":" not in stripped_line:
            continue
        field_key, _, field_value = stripped_line.partition(":")
        field_key = field_key.strip().lower()
        field_value = field_value.strip().strip('"').strip("'")
        if field_key:
            front_matter_fields[field_key] = field_value
    return front_matter_fields, text[front_matter_match.end():]

def _import_content(kind: str):
    """
    FEATURE #15 (2026-09-12): shared by import_page()/import_post() —
    the .md/.html parsing and sanitization is identical either way, only
    which create_* function runs at the end differs. No magic-byte
    sniffing here (unlike upload_media()'s AUDIT FIX H-4 above) — these
    are read as text and go through the exact same
    _lint_content_html() -> _sanitize_content_html() pipeline as any
    hand-typed content_html, which is the actual security boundary for
    markup regardless of where it came from; extension is only used to
    pick a parser, not trusted for anything security-relevant.
    Always creates as status="draft" — an import is never auto-published,
    review is expected before that happens either way.
    """
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "No file provided"}), 400
    safe_filename = secure_filename(f.filename)
    if not safe_filename:
        return jsonify({"error": "Invalid filename"}), 400
    ext = os.path.splitext(safe_filename)[1].lower()
    if ext not in (".md", ".html"):
        return jsonify({"error": "Only .md and .html files are supported"}), 400
    try:
        raw = f.read().decode("utf-8")
    except UnicodeDecodeError:
        return jsonify({"error": "File is not valid UTF-8 text"}), 400

    title, slug = "", ""
    if ext == ".md":
        front_matter, body = _parse_front_matter(raw)
        title = front_matter.get("title", "")
        slug = front_matter.get("slug", "")
        content_html = _render_markdown(body)
    else:
        content_html = raw
        m = re.search(r"<title[^>]*>(.*?)</title>", raw, flags=re.IGNORECASE | re.DOTALL)
        if not m:
            m = re.search(r"<h1[^>]*>(.*?)</h1>", raw, flags=re.IGNORECASE | re.DOTALL)
        if m:
            title = re.sub(r"<[^>]+>", "", m.group(1)).strip()
    if not title:
        title = os.path.splitext(safe_filename)[0]

    issues = _lint_content_html(content_html)
    if issues:
        return jsonify({"error": "Imported content has malformed markup: " + "; ".join(issues)}), 400
    sanitized = _sanitize_content_html(content_html)

    if kind == "page":
        new_id = CmsContent.management_cms_content_create_page(
            str(CMS_MANIFESTS["cms_page"]), title, slug=slug, status="draft", content_html=sanitized)
    else:
        new_id = CmsContent.management_cms_content_create_post(
            str(CMS_MANIFESTS["cms_post"]), title, slug=slug, status="draft", content_html=sanitized)
    return jsonify({"ok": True, "id": new_id})

@app.route("/api/pages", methods=["GET"])
def list_pages():
    status = request.args.get("status") or None
    pages = CmsContent.management_cms_content_list_pages(str(CMS_MANIFESTS["cms_page"]), status=status)
    return jsonify({"pages": [page_to_dict(r) for r in pages]})

@app.route("/api/pages", methods=["POST"])
def create_page():
    request_payload = request.get_json(silent=True) or {}
    if not request_payload.get("title"):
        return jsonify({"error": "title is required"}), 400
    # FEATURE #2 (2026-09-12): markdown-authored content. Only kicks in
    # when content_html itself is blank — an explicit content_html value
    # is treated as authorial intent and always wins (matches the same
    # "explicit HTML wins" rule applied on update, below).
    if request_payload.get("content_markdown") and not request_payload.get("content_html"):
        request_payload["content_html"] = _render_markdown(request_payload["content_markdown"])
    # AUDIT FIX (L-4, round 2): reject malformed content_html at save time.
    issues = _lint_content_html(request_payload.get("content_html", ""))
    if issues:
        return jsonify({"error": "content_html has malformed markup: " + "; ".join(issues)}), 400
    # AUDIT FIX (SEC-01): defang whatever passed the lint above before it
    # ever reaches storage/export — see _sanitize_content_html()'s own
    # comment for what this does and why nh3 wasn't used.
    sanitized_content_html = _sanitize_content_html(request_payload.get("content_html", ""))
    pid = CmsContent.management_cms_content_create_page(
        str(CMS_MANIFESTS["cms_page"]), request_payload["title"], slug=request_payload.get("slug", ""),
        category_id_fk=request_payload.get("category_id_fk", request_payload.get("category_id")), page_type=request_payload.get("page_type", "content"),
        meta_description=request_payload.get("meta_description", ""), layout=request_payload.get("layout", "default"),
        author=request_payload.get("author", ""), featured_image=request_payload.get("featured_image", ""),
        parent_page_id_fk=request_payload.get("parent_page_id"), sort_order=request_payload.get("sort_order", 0),
        status=request_payload.get("status", "draft"), content_html=sanitized_content_html,
        content_markdown=request_payload.get("content_markdown", ""), excerpt=request_payload.get("excerpt", ""),
    )
    return jsonify({"ok": True, "id": pid})

@app.route("/api/pages/<pid>", methods=["PUT"])
def update_page(pid):
    request_payload = request.get_json(silent=True) or {}
    # FEATURE #2 (2026-09-12): same "explicit HTML wins, else re-render
    # markdown" rule as create_page() above. Setting request_payload["content_html"]
    # here (a plain dict assignment) is what makes the existing
    # `"content_html" in request_payload` check below pick it up and run it through
    # the normal lint/sanitize/whitelist path unchanged.
    if request_payload.get("content_markdown") and not request_payload.get("content_html"):
        request_payload["content_html"] = _render_markdown(request_payload["content_markdown"])
    # AUDIT FIX (L-4, round 2): reject malformed content_html on update too.
    if "content_html" in request_payload:
        issues = _lint_content_html(request_payload.get("content_html", ""))
        if issues:
            return jsonify({"error": "content_html has malformed markup: " + "; ".join(issues)}), 400
        # AUDIT FIX (SEC-01): sanitize in place so the fields dict built
        # below picks up the defanged version automatically.
        request_payload["content_html"] = _sanitize_content_html(request_payload["content_html"])
    fields = {k: v for k, v in request_payload.items() if k in (
        "title", "slug", "category_id_fk", "page_type", "meta_description", "layout",
        "content_html", "content_markdown", "author", "featured_image",
        "parent_page_id_fk", "sort_order", "status", "excerpt", "locked_at", "locked_by")}
    if not CmsContent.management_cms_content_update_page(str(CMS_MANIFESTS["cms_page"]), pid, **fields):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/pages/<pid>", methods=["DELETE"])
def delete_page(pid):
    if not CmsContent.management_cms_content_delete_page(str(CMS_MANIFESTS["cms_page"]), pid):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/pages/<pid>/duplicate", methods=["POST"])
def duplicate_page(pid):
    """
    FEATURE #9 (2026-09-12): pure composition of the existing create —
    no new library function. Deliberately does NOT set created_at/
    updated_at/published_at itself: management_cms_content_create_page()
    already stamps those internally (see its own "now" handling), same
    as any other new page, so the copy gets a genuinely fresh timestamp
    rather than inheriting the original's. slug gets a "-copy" suffix;
    if duplicated more than once, or if a page already ends in "-copy",
    a resulting collision is caught by #21's canonical-URL check at the
    next build (see management_cms_static_build()'s seen_urls/
    _check_url_collision) rather than silently overwritten — this route
    doesn't itself enforce slug uniqueness, matching create_page()'s own
    behavior of not enforcing it either.
    """
    src = CmsContent.management_cms_content_get_page(str(CMS_MANIFESTS["cms_page"]), page_id=pid)
    if not src:
        return jsonify({"error": "Not found"}), 404
    new_id = CmsContent.management_cms_content_create_page(
        str(CMS_MANIFESTS["cms_page"]), (src.get("title") or "") + " (Copy)",
        slug=(src.get("slug") or "") + "-copy",
        category_id_fk=src.get("category_id_fk"), page_type=src.get("page_type", "content"),
        meta_description=src.get("meta_description", ""), layout=src.get("layout", "default"),
        author=src.get("author", ""), featured_image=src.get("featured_image", ""),
        parent_page_id_fk=src.get("parent_page_id_fk"), sort_order=src.get("sort_order", 0),
        status="draft", content_html=src.get("content_html", ""),
        content_markdown=src.get("content_markdown", ""), excerpt=src.get("excerpt", ""),
    )
    return jsonify({"ok": True, "id": new_id})

@app.route("/api/pages/import", methods=["POST"])
def import_page():
    return _import_content("page")

@app.route("/api/pages/<pid>/seo", methods=["GET"])
def get_page_seo(pid):
    """FEATURE #16 (2026-09-12): seo_get/seo_set/PAGE_SEO_FIELDS already
    existed in lib_bejson_Management_content.py before this feature —
    only these routes, the static_builder.py consumption, and the
    editor panel were actually missing. Returns an empty template (not
    404) when no PageSeo row exists yet, so the editor can always
    populate a form."""
    seo = CmsContent.management_cms_content_seo_get(str(CMS_MANIFESTS["cms_page"]), pid)
    if not seo:
        return jsonify({"meta_title": "", "meta_keywords": "", "og_title": "", "og_description": "",
                         "og_image": "", "canonical_url": "", "robots_directive": ""})
    return jsonify({k: seo.get(k, "") for k in (
        "meta_title", "meta_keywords", "og_title", "og_description",
        "og_image", "canonical_url", "robots_directive")})

@app.route("/api/pages/<pid>/seo", methods=["PUT"])
def set_page_seo(pid):
    request_payload = request.get_json(silent=True) or {}
    fields = {k: v for k, v in request_payload.items() if k in (
        "meta_title", "meta_keywords", "og_title", "og_description",
        "og_image", "canonical_url", "robots_directive")}
    seo_id = CmsContent.management_cms_content_seo_set(str(CMS_MANIFESTS["cms_page"]), pid, **fields)
    return jsonify({"ok": True, "id": seo_id})

# CMS: POSTS

@app.route("/api/posts", methods=["GET"])
def list_posts():
    status = request.args.get("status", "published")
    if status == "all":
        status = None
    posts = CmsContent.management_cms_content_list_posts(str(CMS_MANIFESTS["cms_post"]), status=status)
    return jsonify({"posts": [post_to_dict(r) for r in posts]})

@app.route("/api/posts", methods=["POST"])
def create_post():
    request_payload = request.get_json(silent=True) or {}
    if not request_payload.get("title"):
        return jsonify({"error": "title is required"}), 400
    # FEATURE #2 (2026-09-12): see create_page()'s matching comment.
    if request_payload.get("content_markdown") and not request_payload.get("content_html"):
        request_payload["content_html"] = _render_markdown(request_payload["content_markdown"])
    # AUDIT FIX (L-4, round 2): reject malformed content_html at save time.
    issues = _lint_content_html(request_payload.get("content_html", ""))
    if issues:
        return jsonify({"error": "content_html has malformed markup: " + "; ".join(issues)}), 400
    # AUDIT FIX (SEC-01): defang whatever passed the lint above before it
    # ever reaches storage/export — see _sanitize_content_html()'s own
    # comment for what this does and why nh3 wasn't used.
    sanitized_content_html = _sanitize_content_html(request_payload.get("content_html", ""))
    pid = CmsContent.management_cms_content_create_post(
        str(CMS_MANIFESTS["cms_post"]), request_payload["title"], slug=request_payload.get("slug", ""),
        category_id_fk=request_payload.get("category_id_fk", request_payload.get("category_id")), tag_ids=request_payload.get("tag_ids"),
        author=request_payload.get("author", ""), featured_image=request_payload.get("featured_image", ""),
        status=request_payload.get("status", "draft"), content_html=sanitized_content_html,
        content_markdown=request_payload.get("content_markdown", ""), excerpt=request_payload.get("excerpt", ""),
        scheduled_at=request_payload.get("scheduled_at", ""),
    )
    return jsonify({"ok": True, "id": pid})

@app.route("/api/posts/<pid>", methods=["PUT"])
def update_post(pid):
    request_payload = request.get_json(silent=True) or {}
    # FEATURE #2 (2026-09-12): see update_page()'s matching comment.
    if request_payload.get("content_markdown") and not request_payload.get("content_html"):
        request_payload["content_html"] = _render_markdown(request_payload["content_markdown"])
    # AUDIT FIX (L-4, round 2): reject malformed content_html on update too.
    if "content_html" in request_payload:
        issues = _lint_content_html(request_payload.get("content_html", ""))
        if issues:
            return jsonify({"error": "content_html has malformed markup: " + "; ".join(issues)}), 400
        # AUDIT FIX (SEC-01): sanitize in place so the fields dict built
        # below picks up the defanged version automatically.
        request_payload["content_html"] = _sanitize_content_html(request_payload["content_html"])
    fields = {k: v for k, v in request_payload.items() if k in (
        "title", "slug", "category_id_fk", "tag_ids", "author", "featured_image",
        "status", "content_html", "content_markdown", "scheduled_at", "excerpt", "locked_at", "locked_by")}
    if not CmsContent.management_cms_content_update_post(str(CMS_MANIFESTS["cms_post"]), pid, **fields):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/posts/<pid>", methods=["DELETE"])
def delete_post(pid):
    if not CmsContent.management_cms_content_delete_post(str(CMS_MANIFESTS["cms_post"]), pid):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/posts/<pid>/duplicate", methods=["POST"])
def duplicate_post(pid):
    """FEATURE #9 (2026-09-12): see duplicate_page()'s matching comment."""
    src = CmsContent.management_cms_content_get_post(str(CMS_MANIFESTS["cms_post"]), post_id=pid)
    if not src:
        return jsonify({"error": "Not found"}), 404
    new_id = CmsContent.management_cms_content_create_post(
        str(CMS_MANIFESTS["cms_post"]), (src.get("title") or "") + " (Copy)",
        slug=(src.get("slug") or "") + "-copy",
        category_id_fk=src.get("category_id_fk"), tag_ids=src.get("tag_ids") or [],
        author=src.get("author", ""), featured_image=src.get("featured_image", ""),
        status="draft", content_html=src.get("content_html", ""),
        content_markdown=src.get("content_markdown", ""), excerpt=src.get("excerpt", ""),
    )
    return jsonify({"ok": True, "id": new_id})

@app.route("/api/posts/import", methods=["POST"])
def import_post():
    return _import_content("post")

@app.route("/api/posts/<pid>/publish", methods=["POST"])
def publish_post(pid):
    if not CmsContent.management_cms_content_publish_post(str(CMS_MANIFESTS["cms_post"]), pid):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/posts/<pid>/archive", methods=["POST"])
def archive_post(pid):
    if not CmsContent.management_cms_content_archive_post(str(CMS_MANIFESTS["cms_post"]), pid):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

# CMS: CATEGORIES (shared, hierarchical — lib_bejson_Management_taxonomy.py)

@app.route("/api/categories", methods=["GET"])
def list_categories():
    category_type = request.args.get("type") or None
    cats = CmsTaxonomy.management_cms_taxonomy_get_categories(str(CMS_MANIFESTS["cms_category"]), category_type)
    return jsonify({"categories": [cms_category_to_dict(r) for r in cats]})

@app.route("/api/categories/tree", methods=["GET"])
def category_tree():
    category_type = request.args.get("type", "post")
    return jsonify({"tree": CmsTaxonomy.management_cms_taxonomy_get_category_tree(
        str(CMS_MANIFESTS["cms_category"]), category_type)})

@app.route("/api/categories", methods=["POST"])
def create_category():
    request_payload = request.get_json(silent=True) or {}
    if not request_payload.get("title"):
        return jsonify({"error": "title is required"}), 400
    cid = CmsTaxonomy.management_cms_taxonomy_add_category(
        str(CMS_MANIFESTS["cms_category"]), request_payload["title"], slug=request_payload.get("slug", ""),
        category_type=request_payload.get("category_type", "post"), description=request_payload.get("description", ""),
        parent_id=request_payload.get("parent_id"),
    )
    return jsonify({"ok": True, "id": cid})

@app.route("/api/categories/<cid>", methods=["PUT"])
def update_category(cid):
    request_payload = request.get_json(silent=True) or {}
    fields = {k: v for k, v in request_payload.items() if k in ("title", "description", "slug", "category_type", "parent_id")}
    if "parent_id" in fields and fields["parent_id"]:
        # AUDIT FIX (M-7): neither this route nor the drag-drop JS
        # checked for a cycle (dragging a category onto one of its own
        # descendants) — only direct self-parenting (id == new parent_id)
        # was blocked, client-side only. A cycle here isn't just bad
        # data: management_cms_taxonomy_get_category_tree() and the
        # static builder's category-archive generation both walk the
        # parent chain, and a cycle would hang or stack-overflow them.
        # Checked server-side (not just in the drag-drop handler) so this
        # is closed regardless of entry point — CLI, raw API call, or UI.
        all_cats = {c["id"]: c.get("parent_id") for c in CmsTaxonomy.management_cms_taxonomy_get_categories(str(CMS_MANIFESTS["cms_category"]))}
        walk = fields["parent_id"]
        seen = set()
        while walk:
            if walk == cid:
                return jsonify({"error": "Cannot move a category under its own descendant — that would create a cycle"}), 400
            if walk in seen:
                break  # existing cycle elsewhere in the data; don't hang on it, just stop walking
            seen.add(walk)
            walk = all_cats.get(walk)
    if not CmsTaxonomy.management_cms_taxonomy_update_category(str(CMS_MANIFESTS["cms_category"]), cid, **fields):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/categories/<cid>", methods=["DELETE"])
def delete_category(cid):
    if not CmsTaxonomy.management_cms_taxonomy_delete_category(str(CMS_MANIFESTS["cms_category"]), cid):
        return jsonify({"error": "Not found"}), 404
    # BUG FIX: the taxonomy delete only re-parents child categories — it has
    # no way to reach Page/Post's manifests (different files, and taxonomy.py
    # doesn't import content.py to avoid a circular dependency), so any
    # page/post that referenced this category was left with a category_id_fk
    # pointing at a category that no longer exists. Clean that up here,
    # where all three manifests are actually in scope.
    #
    # AUDIT FIX (DAT-02, minimum remediation): the category record is
    # already gone by the time this loop runs — if the process is killed
    # partway through (a real risk on a phone-hosted app: backgrounding,
    # OOM, force-stop), some pages/posts silently keep a category_id_fk
    # pointing at nothing, with no record anywhere that the cleanup was
    # incomplete. A full two-phase/transactional fix is a bigger design
    # change (this MFDB format has no cross-file transaction primitive);
    # the audit's own suggested floor — never let this fail silently, log
    # it loudly if it does — is what's implemented here. The delete
    # itself still succeeds and returns 200 even if cleanup hits an
    # error: the category is genuinely gone either way, and refusing to
    # report success would be worse (the operator has no retry action
    # available for a half-finished cleanup regardless).
    cleanup_errors = []
    for page in CmsContent.management_cms_content_list_pages(str(CMS_MANIFESTS["cms_page"])):
        if page.get("category_id_fk") == cid:
            try:
                CmsContent.management_cms_content_update_page(str(CMS_MANIFESTS["cms_page"]), page["id"], category_id_fk=None)
            except Exception as e:
                cleanup_errors.append(f"page {page.get('id')}: {e}")
    for post in CmsContent.management_cms_content_list_posts(str(CMS_MANIFESTS["cms_post"]), status=None):
        if post.get("category_id_fk") == cid:
            try:
                CmsContent.management_cms_content_update_post(str(CMS_MANIFESTS["cms_post"]), post["id"], category_id_fk=None)
            except Exception as e:
                cleanup_errors.append(f"post {post.get('id')}: {e}")
    if cleanup_errors:
        log.error(
            "delete_category(%s): category deleted, but %d orphaned category_id_fk "
            "cleanup(s) failed and were left dangling: %s",
            cid, len(cleanup_errors), "; ".join(cleanup_errors),
        )
    return jsonify({"ok": True})

# ADMIN NAV (hierarchical site navigation — lib_bejson_Management_nav.py, lives
# in PAGES_MANIFEST as a secondary NavLink entity, NOT the CMS Content/Nav
# manifest, per the module's own docstring on why the two are kept separate)

@app.route("/api/nav", methods=["GET"])
def list_nav():
    return jsonify({"nav": [navlink_to_dict(r) for r in NavLib.management_nav_list(str(PAGES_MANIFEST))]})

def _navlink_tree_to_dict(nodes):
    # BUG FIX: management_nav_get_tree() returns raw library field names
    # (nav_label, nav_url, nav_active) since it operates directly on
    # MFDBCore rows — unlike /api/nav (list_nav()), this route previously
    # returned that raw shape straight through instead of translating it
    # via navlink_to_dict(), so every tree node's label/url came back
    # undefined in the frontend, rendering blank despite real data
    # existing underneath. Recurses through "children" since the tree is
    # nested.
    result = []
    for n in nodes:
        d = navlink_to_dict(n)
        d["children"] = _navlink_tree_to_dict(n.get("children", []))
        result.append(d)
    return result

@app.route("/api/nav/tree", methods=["GET"])
def nav_tree():
    return jsonify({"tree": _navlink_tree_to_dict(NavLib.management_nav_get_tree(str(PAGES_MANIFEST)))})

@app.route("/api/nav", methods=["POST"])
def create_nav():
    request_payload = request.get_json(silent=True) or {}
    if not request_payload.get("label") or not request_payload.get("url"):
        return jsonify({"error": "label and url are required"}), 400
    nid = NavLib.management_nav_add(
        str(PAGES_MANIFEST), request_payload["label"], request_payload["url"], target=request_payload.get("target", "_self"),
        parent_id=request_payload.get("parent_id"), position=request_payload.get("position"), active=request_payload.get("active", True),
    )
    return jsonify({"ok": True, "id": nid})

@app.route("/api/nav/<nid>", methods=["PUT"])
def update_nav(nid):
    request_payload = request.get_json(silent=True) or {}
    fields = {}
    if "label" in request_payload: fields["nav_label"] = request_payload["label"]
    if "url" in request_payload: fields["nav_url"] = request_payload["url"]
    if "target" in request_payload: fields["nav_target"] = request_payload["target"]
    if "parent_id" in request_payload: fields["parent_id"] = request_payload["parent_id"]
    if "active" in request_payload: fields["nav_active"] = request_payload["active"]
    if not NavLib.management_nav_update(str(PAGES_MANIFEST), nid, **fields):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/nav/<nid>", methods=["DELETE"])
def delete_nav(nid):
    if not NavLib.management_nav_delete(str(PAGES_MANIFEST), nid):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})

@app.route("/api/nav/reorder", methods=["POST"])
def reorder_nav():
    request_payload = request.get_json(silent=True) or {}
    NavLib.management_nav_reorder(str(PAGES_MANIFEST), request_payload.get("nav_id_order", []))
    return jsonify({"ok": True})

# MEDIA UPLOAD
#
# Registers into BOTH stores on upload, since the two exist for different
# reasons and neither alone covers both jobs this app needs:
#   - PAGES_MANIFEST's admin "Media" entity (via lib_bejson_Management_media,
#     the function OFFICIAL_PLAN.MD's Phase 2.3 names literally) — the
#     general-purpose admin media library, richer schema (file_type,
#     dimensions), used by any admin-side feature that lists uploaded files.
#   - CMS_MANIFESTS["cms_media"] (via lib_bejson_Management_media_cms) — the
#     public-hosting layer's own Media entity, which is what
#     management_cms_static_build()'s _management_cms_copy_media() step
#     reads from when publishing. Skipping this one would mean uploaded
#     images never make it into a built site's /media/ folder.
# Both calls hash the same file independently (cheap; these are typically
# small image uploads) rather than sharing one media_id across two different
# schemas that don't agree on a primary-key field name ("media_id" vs "id").

UPLOADS_DIR = SCRIPT_PATH / "Content" / "media" / "uploads"

# AUDIT FIX (H-4): extension allow-list + magic-byte sniff table. Kept
# deliberately small — the media library is images/video/audio/PDF, not a
# general file store. Extend intentionally, not by widening a catch-all.
_EXTENSION_CATEGORY = {
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".gif": "image",
    ".webp": "image", ".svg": "image",
    ".mp4": "video", ".webm": "video", ".mov": "video",
    ".mp3": "audio", ".wav": "audio", ".ogg": "audio",
    ".pdf": "document",
}
_ALLOWED_UPLOAD_EXTENSIONS = frozenset(_EXTENSION_CATEGORY)

def _sniff_file_type(head: bytes):
    """Identify a file's real category from its leading bytes (magic
    numbers), independent of client-supplied filename/mimetype. Returns
    None (not "unknown") for formats we don't have a signature for
    (.svg/.ogg — text/container formats without a reliable fixed magic
    number here), so callers can choose to trust the extension for those
    rather than falsely flagging them as mismatched."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image"          # JPEG
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"          # PNG
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image"          # GIF
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "image"          # WebP
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "audio"          # WAV
    if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio"          # MP3
    if head.startswith(b"%PDF-"):
        return "document"       # PDF
    if head[4:8] == b"ftyp":
        return "video"          # MP4/MOV family (ISO base media file format)
    if head.startswith(b"\x1aE\xdf\xa3"):
        return "video"          # WebM/Matroska
    return None

@app.route("/media-files/<path:filename>", methods=["GET"])
def serve_media_file(filename):
    # BUG FIX: the <path:filename> converter permits "/" and ".." segments
    # in the URL, and this route previously joined that raw value straight
    # onto UPLOADS_DIR with no containment check — a real arbitrary-file-read
    # vulnerability (e.g. GET /media-files/../../app.py). bejson_safe_join()
    # (already hardened against the sibling-prefix bypass — see its own
    # BUG FIX note) raises ValueError on any attempt to escape UPLOADS_DIR.
    try:
        safe_path = Path(bejson_safe_join(str(UPLOADS_DIR), filename))
    except ValueError:
        return jsonify({"error": "Not found"}), 404
    if not safe_path.is_file():
        return jsonify({"error": "Not found"}), 404
    # AUDIT FIX (SEC-03): .svg is upload-allow-listed (H-4) but
    # _sniff_file_type() has no magic-number signature for SVG (it's
    # XML-based text, not a fixed binary header), so an SVG is trusted on
    # extension alone. An SVG can carry an embedded <script> — served
    # inline via plain send_file() (as this route did before), navigating
    # straight to /media-files/x.svg would execute that script in this
    # app's own origin, with access to the admin's session/cookie. Two
    # independent mitigations, both still useful even if one is bypassed:
    # Content-Security-Policy blocks the SVG's own script from doing
    # anything even if it runs, and Content-Disposition: attachment stops
    # the browser from rendering it as a top-level document if someone
    # navigates straight to the URL (an <img>/<picture> embed still
    # renders normally — that header only governs top-level navigation
    # behavior in every mainstream browser, not subresource loads).
    if safe_path.suffix.lower() == ".svg":
        resp = send_file(str(safe_path), mimetype="image/svg+xml")
        resp.headers["Content-Security-Policy"] = "default-src 'none'"
        resp.headers["Content-Disposition"] = "attachment"
        return resp
    return send_file(str(safe_path))

@app.route("/api/media/upload", methods=["POST"])
def upload_media():
    uploaded_file = request.files.get("file")
    if not uploaded_file or not uploaded_file.filename:
        return jsonify({"error": "No file provided"}), 400

    safe_filename = secure_filename(uploaded_file.filename)
    if not safe_filename:
        return jsonify({"error": "Invalid filename"}), 400

    file_extension = os.path.splitext(safe_filename)[1].lower()
    if file_extension not in _ALLOWED_UPLOAD_EXTENSIONS:
        return jsonify({"error": f"File type '{file_extension}' is not allowed"}), 400

    header_bytes = uploaded_file.stream.read(64)
    uploaded_file.stream.seek(0)
    sniffed_type = _sniff_file_type(header_bytes)
    claimed_category = _EXTENSION_CATEGORY.get(file_extension)
    if sniffed_type is not None and claimed_category is not None and sniffed_type != claimed_category:
        return jsonify({
            "error": f"File content does not match its '{file_extension}' extension "
                     f"(looks like {sniffed_type}, not {claimed_category})"
        }), 400
    file_type = sniffed_type or claimed_category or "document"

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    destination_path = UPLOADS_DIR / safe_filename
    if destination_path.exists():
        file_stem, file_suffix = os.path.splitext(safe_filename)
        collision_counter = 1
        while destination_path.exists():
            destination_path = UPLOADS_DIR / f"{file_stem}-{collision_counter}{file_suffix}"
            collision_counter += 1
        safe_filename = destination_path.name

    uploaded_file.save(str(destination_path))
    mime_type = uploaded_file.mimetype or "application/octet-stream"
    alt_text = request.form.get("alt_text", "")

    media_id = MediaLib.management_media_add(
        str(MEDIA_MANIFEST), safe_filename, str(destination_path), file_type=file_type,
        mime_type=mime_type, file_size_bytes=destination_path.stat().st_size, alt_text=alt_text,
    )
    media_record = MediaLib.management_media_get(str(MEDIA_MANIFEST), media_id)
    return jsonify({"ok": True, "media": admin_media_to_dict(media_record)})


@app.route("/api/media", methods=["GET"])
def list_media():
    media_records = MediaLib.management_media_list(str(MEDIA_MANIFEST))
    return jsonify({"media": [admin_media_to_dict(media_record) for media_record in media_records]})


@app.route("/api/media/<media_id>", methods=["DELETE"])
def delete_media(media_id):
    media_record = MediaLib.management_media_get(str(MEDIA_MANIFEST), media_id)
    if not media_record:
        return jsonify({"error": "Not found"}), 404

    for path_field in ("original_path", "webp_path"):
        stored_path = media_record.get(path_field)
        if stored_path:
            resolved_file_path = stored_path if os.path.isabs(stored_path) else str(SCRIPT_PATH / stored_path)
            try:
                Path(resolved_file_path).unlink(missing_ok=True)
            except OSError:
                pass

    if not MediaLib.management_media_delete(str(MEDIA_MANIFEST), media_id):
        return jsonify({"error": "Not found"}), 404

    return jsonify({"ok": True})


@app.route("/api/media/external", methods=["POST"])
def add_external_media():
    request_payload = request.get_json(silent=True) or {}
    media_type = request_payload.get("media_type")
    source_url = (request_payload.get("url") or "").strip()
    if media_type not in ("youtube", "external_image"):
        return jsonify({"error": "media_type must be 'youtube' or 'external_image'"}), 400
    if not source_url:
        return jsonify({"error": "url is required"}), 400
    try:
        media_id = MediaLib.management_media_add_external(
            str(MEDIA_MANIFEST), media_type, source_url,
            title=request_payload.get("title", ""), alt_text=request_payload.get("alt_text", ""),
        )
    except ValueError as validation_error:
        log.warning("Rejected external media input: %s", validation_error)
        return jsonify({"error": "Invalid external media URL or parameters"}), 400
    media_record = MediaLib.management_media_get(str(MEDIA_MANIFEST), media_id)
    return jsonify({"ok": True, "media": admin_media_to_dict(media_record)})


# CMS: registries + tags (needed by the Pages/Posts editor UI)

@app.route("/api/page-types", methods=["GET"])
def get_page_types():
    return jsonify({"page_types": CmsTaxonomy.management_cms_taxonomy_list_page_types()})

@app.route("/api/post-statuses", methods=["GET"])
def get_post_statuses():
    return jsonify({"post_statuses": CmsTaxonomy.management_cms_taxonomy_list_post_statuses()})

@app.route("/api/tags", methods=["GET"])
def list_tags():
    return jsonify({"tags": CmsTaxonomy.management_cms_taxonomy_get_tags(str(CMS_MANIFESTS["cms_post"]))})

@app.route("/api/tags", methods=["POST"])
def create_tag():
    request_payload = request.get_json(silent=True) or {}
    if not request_payload.get("name"):
        return jsonify({"error": "name is required"}), 400
    tid = CmsTaxonomy.management_cms_taxonomy_add_tag(str(CMS_MANIFESTS["cms_post"]), request_payload["name"])
    return jsonify({"ok": True, "id": tid})

@app.route("/api/tags/<tag_id>", methods=["DELETE"])
def delete_tag(tag_id):
    # Audit item 5: tags were previously add-only from the UI. The backend
    # function (management_cms_taxonomy_delete_tag, with orphan tag_ids
    # cleanup — see that function's docstring) already existed; this route
    # was simply missing.
    ok = CmsTaxonomy.management_cms_taxonomy_delete_tag(str(CMS_MANIFESTS["cms_post"]), tag_id)
    if not ok:
        return jsonify({"error": "tag not found"}), 404
    return jsonify({"ok": True})

# CONFIG

@app.route("/api/config", methods=["GET"])
def get_config():
    return jsonify({"settings": Config.management_config_get_settings_list(SCRIPT_PATH)})

@app.route("/api/config", methods=["POST"])
def update_config():
    data = request.get_json(silent=True) or {}
    Config.management_config_save(SCRIPT_PATH, data)
    return jsonify({"ok": True})

# ABOUT / DEBUG NOTES (policy S9.2: Web Applications/Flask deliverables
# require an About/Info section — credit, name, description, version,
# date — and a Debug section with a persistent text box synced to
# dev/persistent-notes.md, auto-saving to file. Neither existed before
# this remediation pass.)

_PROJECT_TRACKER_FILE = SCRIPT_PATH / "bejson_project.json"
_PERSISTENT_NOTES_FILE = SCRIPT_PATH / "dev" / "persistent-notes.md"

@app.route("/api/about", methods=["GET"])
def get_about():
    """
    Reads identity fields straight from bejson_project.json rather than
    hardcoding them a second time in app.py — Package_Version bumps on
    every delivery, so a hardcoded copy here would drift out of sync
    within one package.
    """
    try:
        with open(_PROJECT_TRACKER_FILE, encoding="utf-8") as f:
            tracker = json.load(f)
        fields = [x["name"] for x in tracker["Fields"]]
        row = tracker["Values"][0]
        get = lambda name: row[fields.index(name)] if name in fields else ""
        return jsonify({
            "name": get("Project_Name"), "description": get("Description") or get("Project_Description"),
            "version": get("Project_Version"), "package_version": tracker.get("Package_Version", get("Package_Version")),
            "date": get("Project_Modified_Date"),
            "author": "Elton Boehnen", "author_email": "boehnenelton2024@gmail.com",
            "author_site": "boehnenelton2024.pages.dev", "author_github": "github.com/boehnenelton",
        })
    except Exception as e:
        return jsonify({"error": f"Could not read project tracker: {e}"}), 500

@app.route("/api/debug-notes", methods=["GET"])
def get_debug_notes():
    if not _PERSISTENT_NOTES_FILE.exists():
        return jsonify({"content": ""})
    return jsonify({"content": _PERSISTENT_NOTES_FILE.read_text(encoding="utf-8")})

@app.route("/api/debug-notes", methods=["PUT"])
def set_debug_notes():
    data = request.get_json(silent=True) or {}
    content = data.get("content", "")
    _PERSISTENT_NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    _PERSISTENT_NOTES_FILE.write_text(content, encoding="utf-8")
    return jsonify({"ok": True})

# FACTORY RESET
#
# Requires the exact confirmation string server-side, as defense-in-depth
# beyond the UI's own confirm-tab flow (a stray/duplicate click on the
# client can't trigger this by accident — the request body itself has to
# carry the confirmation).

@app.route("/api/factory-reset", methods=["POST"])
def factory_reset():
    data = request.get_json(silent=True) or {}
    if data.get("confirm") != "RESET":
        return jsonify({"error": "Confirmation phrase did not match. Nothing was reset."}), 400
    result = _factory_reset()
    return jsonify({"ok": True, **result})

# BUILD
#
# Per Phase 3 / addendum Q5: full replacement, not additive. The old
# Notes/Tasks/Links-driven personal-dashboard export
# (management_build_render_homepage / management_build_write_export in
# lib_bejson_Management_build.py) is no longer called by any route in THIS
# file. DEAD CODE FIX (2026-07-21): this file's own `import
# lib_bejson_Management_build as Build` was therefore genuinely unused and
# has been removed. The library itself is NOT dead code, though — a prior
# comment here incorrectly implied the whole module was orphaned;
# lib_bejson_Management_cli.py (the Termux CLI menu) still calls both
# functions directly for its own export path, so the library file was left
# untouched per Library Immutability — only this app.py's redundant import
# of it was removed.
#
# BUG FIX: the build used to run synchronously inside the request handler
# with NO error handling at all — any exception (e.g.
# ManagementCmsMissingComponentError on a stale/never-restarted app
# instance, or anything else) propagated as an unhandled Flask 500 with no
# clear message reaching the UI, and on a slow/low-power device a large
# build risked exceeding a mobile WebView's request timeout entirely,
# which can look exactly like "it errored" with no useful detail. Adapted
# the async build + status-polling pattern from a reference CMS
# (Flask_CMS_Publisher.py's r_build()/r_log(): kick the build off in a
# background thread, return immediately, poll a status endpoint for
# progress/result) — not copied verbatim, but the same underlying idea,
# applied to this app's own MFDB/StaticBuilder architecture. Every
# exception is now caught, logged with its full traceback, and surfaced
# through /api/build/status in a form the UI can actually show the user.

_BUILD_STATE = {"running": False, "log": [], "result": None, "error": None, "error_type": None}
_BUILD_LOCK = threading.Lock()

def _build_log(message: str) -> None:
    """AUDIT FIX (M-5): every _BUILD_STATE mutation funnels through this
    (and _build_set below) so no write happens outside _BUILD_LOCK."""
    with _BUILD_LOCK:
        _BUILD_STATE["log"].append(message)

def _build_set(**kwargs) -> None:
    with _BUILD_LOCK:
        _BUILD_STATE.update(kwargs)

def _run_build_in_background():
    # BUG FIX: "running" is now set to True by the route handler, under
    # _BUILD_LOCK, before this thread is even started — see build_homepage()
    # below. Setting it here (as this used to do) left a real window between
    # the route's guard check and the flag actually being set, during which
    # two near-simultaneous POST /api/build requests could both pass the
    # guard and start two concurrent builds writing to the same shared
    # _BUILD_STATE dict and the same Export/ directory.
    # AUDIT FIX (M-5): _BUILD_STATE is written under _BUILD_LOCK at start
    # (see build_homepage()'s guard), but every mutation below this point
    # used to happen with no lock at all while /api/build/status read the
    # same dict concurrently from the request thread — benign for single
    # key writes in CPython today, but "result" could be observed set
    # before "running" flips to False, a real mid-transition read. Every
    # write to _BUILD_STATE in this worker now happens under _BUILD_LOCK.
    _build_set(log=["Build started…"], result=None, error=None, error_type=None)
    try:
        cfg = Config.management_config_load(SCRIPT_PATH)
        # AUDIT FIX (M-2): _site_url is written under _BUILD_LOCK in
        # build_homepage() before this thread starts; read it under the
        # same lock here so no _BUILD_STATE access ever bypasses the lock.
        with _BUILD_LOCK:
            resolved_site_url = _BUILD_STATE.get("_site_url", "")
            force_build = bool(_BUILD_STATE.get("_force", False))
        site_config = {
            "site_title": cfg.get("site_title", "My Homepage"),
            "site_tagline": cfg.get("site_subtitle", ""),
            "footer_text": cfg.get("footer_text", ""),
            "site_url": resolved_site_url,
            "feed_posts_limit": 20,
        }
        _build_log("Resolved site config.")
        result = StaticBuilder.management_cms_static_build(
            str(CMS_MANIFESTS["cms_page"]), str(CMS_MANIFESTS["cms_post"]),
            str(CMS_MANIFESTS["cms_category"]),
            str(CMS_MANIFESTS["cms_media"]), site_config, str(SCRIPT_PATH / "Export"),
            root_manifest_path=str(ROOT_MANIFEST),
            # BUG FIX: this used to be omitted entirely, meaning
            # management_cms_static_build() rendered nav from the CMS-layer
            # manifest above (cms_nav) — which nothing in this app ever
            # writes to — instead of PAGES_MANIFEST, where the "Site Nav"
            # panel's actual data lives. Every build silently produced a
            # site with no navigation menu regardless of what was
            # configured. See that function's own docstring for the fuller
            # explanation.
            admin_nav_manifest_path=str(PAGES_MANIFEST),
            force=force_build,
        )
        for w in result.get("warnings", []):
            _build_log(f"WARNING: {w}")
        _build_log(
            f"Build complete: {result['pages']} page(s), {result['posts']} post(s), "
            f"{result['category_pages']} category page(s), {result['tag_pages']} tag page(s), "
            f"{result['media_copied']} media file(s)."
        )
        _build_set(result=result)
    except Exception as e:
        tb = traceback.format_exc()
        _build_log(f"ERROR: {e}")
        _build_log(tb)
        _build_set(error=str(e), error_type=type(e).__name__)
        log.error("Build failed: %s\n%s", e, tb)  # also surfaces in the server log for local debugging
    finally:
        _build_set(running=False)

@app.route("/api/build", methods=["POST"])
def build_homepage():
    with _BUILD_LOCK:
        if _BUILD_STATE["running"]:
            return jsonify({"ok": False, "error": "A build is already running."}), 409
        _BUILD_STATE["running"] = True
    # AUDIT FIX (SEC-05): Avoid trusting raw HTTP Host header (request.host_url)
    # when generating sitemap.xml / RSS / Atom / canonical URLs. Prefer explicit
    # config/env site_url, falling back to loopback with configured port.
    cfg = Config.management_config_load(SCRIPT_PATH)
    configured_url = (
        os.environ.get("MANAGEMENT_CMS_SITE_URL")
        or cfg.get("site_url")
        or f"http://127.0.0.1:{cfg.get('port', 5030)}"
    ).strip().rstrip("/")
    req_data = request.get_json(silent=True) or {}
    _build_set(_site_url=configured_url, _force=bool(req_data.get("force", False)))
    thread = threading.Thread(target=_run_build_in_background, daemon=True)
    thread.start()
    return jsonify({"ok": True, "started": True})

@app.route("/api/build/status", methods=["GET"])
def build_status():
    # AUDIT FIX (M-5): snapshot every field under one lock acquisition so
    # the response can't straddle a mid-transition write (e.g. "result"
    # already set while "running" hasn't flipped to False yet).
    with _BUILD_LOCK:
        snapshot = dict(_BUILD_STATE)
    return jsonify({
        "running": snapshot["running"],
        "result": snapshot["result"],
        "error": snapshot["error"],
        "error_type": snapshot["error_type"],
        "log": snapshot["log"][-100:],
    })

@app.route("/api/build/download", methods=["GET"])
def download_homepage():
    # AUDIT FIX (M-6): this only ever served Export/index.html — a
    # multi-page/multi-file build (which every real build produces: post
    # pages, category archives, feeds, sitemap, robots.txt, media) was
    # silently truncated to just the homepage on download, with no error
    # or indication anything was missing. Confirmed against a live note
    # from Elton ("the download button only downloads the index page it
    # should be allowing you to download the zip file everything") dated
    # after the prior audit passes — still unfixed until now. Zips the
    # entire Export/ tree in memory and serves that instead.
    export_dir = SCRIPT_PATH / "Export"
    # AUDIT FIX (H3P-05): Synchronize download with _BUILD_LOCK so a concurrent
    # atomic Export/ swap cannot race with rglob/zip, and exclude internal
    # dotfiles such as .build_hash.sha256 from user downloads.
    with _BUILD_LOCK:
        if _BUILD_STATE["running"]:
            return jsonify({"error": "A build is currently running - try downloading once it completes"}), 409
        if not export_dir.exists() or not any(p for p in export_dir.iterdir() if not p.name.startswith(".")):
            return jsonify({"error": "No export yet - click Build first"}), 404
        buf = tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024)
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for file_path in export_dir.rglob("*"):
                if file_path.is_file() and not any(part.startswith(".") for part in file_path.relative_to(export_dir).parts):
                    zf.write(file_path, arcname=file_path.relative_to(export_dir))
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="Export.zip", mimetype="application/zip")

# PREVIEW
#
# Serves the built Export/ directory back through this same running app
# rather than spinning up a second server process — a separate process
# would need its own port allocation and lifecycle management, which is
# more fragile than necessary (especially on Android/Termux) for what's
# ultimately just "serve some static files," and a route on the existing
# app achieves the identical practical result.
#
# The one real wrinkle: management_cms_static_build() writes internal
# links as root-relative paths (e.g. "/about-us.html", "/feed.xml") so the
# exported site works correctly when deployed to a real domain root. Serve
# those same files back under /preview/ unmodified and every internal
# link would resolve to the app's OWN root instead of staying inside the
# preview — clicking a link would jump out of the preview overlay
# entirely. Fixed by injecting <base href="/preview/"> into every HTML
# page as it's served, so the browser resolves every root-relative link,
# image, and stylesheet reference against /preview/ instead.

EXPORT_DIR = SCRIPT_PATH / "Export"

def _rewrite_preview_html(html: str) -> str:
    """
    Shared by every HTML response serve_preview() returns (a real
    exported page, or the 404 fallback) so both get identical treatment
    — factored out after almost duplicating this logic for the 404
    fallback below and catching that a copy-paste would silently miss
    the same absolute-path bug this exact function was written to fix.
    """
    lower_html = html.lower()
    head_idx = lower_html.find("<head")
    if head_idx != -1:
        tag_end = html.find(">", head_idx)
        if tag_end != -1:
            html = html[:tag_end + 1] + '<base href="/preview/">' + html[tag_end + 1:]
    # BUG FIX: reported as "broken images and links" in the sidebar.
    # <base href="/preview/"> only ever rewrites RELATIVE URLs — every
    # link/image/feed URL this app's own static builder generates
    # (post/page/category/tag/media, all of it) is absolute
    # ("/post/...", "/media/...", by deliberate, consistent design —
    # the site is meant to be deployed at a real domain's root, where
    # that's exactly correct). An absolute href/src ignores <base>
    # entirely and resolves against the actual origin, so clicking a
    # sidebar link inside this preview iframe navigated to
    # http://host:port/post/... — a real top-level route that doesn't
    # exist — 404. Reproduced and confirmed via Playwright before
    # fixing: clicked a real nav link, landed on a genuine 404 page.
    # Root-caused as a general problem (not just the one media path
    # that happened to also break), so the fix is general: rewrite
    # every href="/..."/src="/..." that isn't already under /preview/
    # and isn't protocol-relative ("//host/...", a different origin)
    # to be under /preview/ too, so the entire absolute-path
    # convention stays inside the sandbox this route serves.
    return re.sub(r'((?:href|src)=")/(?!/|preview/)', r'\1/preview/', html)


@app.route("/preview/", methods=["GET"])
@app.route("/preview/<path:filename>", methods=["GET"])
def serve_preview(filename="index.html"):
    if not filename or filename.endswith("/"):
        filename += "index.html"
    try:
        safe_path = Path(bejson_safe_join(str(EXPORT_DIR), filename))
    except ValueError:
        return jsonify({"error": "Not found"}), 404

    if not safe_path.exists():
        # Feature request (Elton): custom 404 page. Distinguishes "never
        # built at all" (EXPORT_DIR itself missing/empty — the existing
        # message still makes sense there) from "site is built, this one
        # path just doesn't exist" (the real 404 case) — the latter now
        # serves the actual Export/404.html a real static host would
        # show, run through the same _rewrite_preview_html() as every
        # other previewed page (its own nav links need to stay inside
        # the /preview/ sandbox too, same as any other page), so the
        # in-app preview matches real deployed behavior instead of only
        # ever showing a generic JSON error.
        custom_404 = EXPORT_DIR / "404.html"
        if EXPORT_DIR.is_dir() and any(EXPORT_DIR.iterdir()) and custom_404.exists():
            html_404 = _rewrite_preview_html(custom_404.read_text(encoding="utf-8"))
            return Response(html_404, status=404, mimetype="text/html")
        return jsonify({"error": "Not found — build the site first"}), 404

    if safe_path.suffix.lower() in (".html", ".htm"):
        html = _rewrite_preview_html(safe_path.read_text(encoding="utf-8"))
        return Response(html, mimetype="text/html")

    return send_file(str(safe_path))

def create_app() -> Flask:
    """AUDIT FIX (OPS-01): WSGI application factory for production servers (gunicorn/waitress)."""
    return app

if __name__ == "__main__":
    cfg = Config.management_config_load(SCRIPT_PATH)
    port = cfg.get("port", 5030)
    # AUDIT FIX (H-1): defaulted to 0.0.0.0 (every interface, reachable by
    # anything on the LAN) with zero auth — now defaults to loopback-only.
    # Set MANAGEMENT_CMS_HOST=0.0.0.0 explicitly (e.g. to reach the
    # dashboard from another device on the same network) — combined with
    # the token gate above, that's now an informed opt-in, not the default.
    host = os.environ.get("MANAGEMENT_CMS_HOST", cfg.get("host", "127.0.0.1"))
    if AUTH_DISABLED:
        # AUDIT FIX (SEC-08): the log.warning() below documented the risk
        # but didn't stop it — nothing actually prevented
        # MANAGEMENT_CMS_NO_AUTH=1 combined with a non-loopback
        # MANAGEMENT_CMS_HOST, which is a fully unauthenticated,
        # network-exposed admin panel (including factory reset) reachable
        # by anything on the LAN. That combination is refused outright now
        # rather than merely logged; loopback + NO_AUTH is still allowed
        # (a deliberate, still-risky-but-locally-scoped opt-out for local
        # debugging), non-loopback + auth-enabled is unaffected.
        if host not in ("127.0.0.1", "localhost", "::1"):
            sys.exit(
                "Refusing to start: MANAGEMENT_CMS_NO_AUTH=1 combined with a "
                f"non-loopback MANAGEMENT_CMS_HOST ({host!r}) would expose a "
                "fully unauthenticated admin panel — including factory reset — "
                "to the network. Either drop MANAGEMENT_CMS_NO_AUTH, or bind to "
                "127.0.0.1 instead."
            )
        log.warning("MANAGEMENT_CMS_NO_AUTH=1 — running with NO admin-token auth.")

    # AUDIT FIX (N-3): factory-reset backups (Persist/factory_reset_backups/
    # <timestamp>/) and migration archives (Persist/_migrated_archive/
    # <timestamp>/) accumulate indefinitely by design — backup-never-delete
    # is a deliberate policy, not a bug — but that means nothing else ever
    # tells the operator how much space they're using on a phone-storage
    # device. Soft advisory only: a log line above a size threshold, never
    # an automatic deletion. Failure here (missing dir, permission error,
    # etc.) must never block startup, so it's wrapped and swallowed.
    try:
        _persist_dir = SCRIPT_PATH / "Persist"
        if _persist_dir.is_dir():
            _snapshot_dirs = [d for d in _persist_dir.glob("*/*") if d.is_dir()]
            _total_bytes = sum(f.stat().st_size for d in _snapshot_dirs for f in d.rglob("*") if f.is_file())
            _threshold_bytes = 500 * 1024 * 1024  # 500 MB — generous for a solo-admin phone deployment
            if _total_bytes >= _threshold_bytes:
                log.info(
                    "Persist/ snapshots total %.1f MB across %d backup(s) — "
                    "backups are never auto-deleted by design; review "
                    "Persist/factory_reset_backups/ and Persist/_migrated_archive/ "
                    "manually if storage is tight.",
                    _total_bytes / (1024 * 1024), len(_snapshot_dirs),
                )
    except OSError:
        pass

    log.info("Management_CMS v%s — http://%s:%s  (admin token: %s)",
              VERSION, host, port,
              "disabled" if AUTH_DISABLED else str(_TOKEN_FILE))
    app.run(host=host, port=port, debug=False, threaded=True)
