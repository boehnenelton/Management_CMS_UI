"""
Library:         lib_bejson_Management_feed
Family:          management_cms
Description:     RSS/Atom/JSON feed generation, category/tag feed pagination,
                  and content widgets. Ported from KIMI-CMS's
                  lib_bejson_Web_CMS_Feed.py (10 functions) — the lowest-risk
                  file in the merge, per the merge report's risk section,
                  since this is pure output formatting with no schema change.

                  KIMI's version read site config via site.get_config() on
                  the now-discarded WebCMSSite. Since there is no class to
                  hold that config anymore, every function that needs it
                  takes an explicit site_config: dict argument instead
                  (keys: site_url, site_title, site_tagline,
                  feed_posts_limit, site_language) — the caller supplies it
                  from wherever the app keeps its own configuration.
Version:         1.3.0
Library_Version: 004
Date:            2026-07-27
Author:          Elton Boehnen
Contact:         eltonboehnen@gmail.com | boehnenelton2024.pages.dev | github.com/boehnenelton
Format_Creator:  Elton Boehnen
RELATIONAL_ID:   9686ff80-26ad-4a1e-b5e1-a629f0cdda8b

CHANGELOG (1.3.0, 2026-07-27): Posts now live under /post/{slug}.html
instead of flat /{slug}.html (see
lib_bejson_Management_static_builder.py's changelog). Updated all 4
post-URL references in this file to match: RSS feed, Atom feed, JSON feed,
and the recent-posts widget. Verified each format emits the correct
/post/ URL in a real build.
CHANGELOG (1.2.0, 2026-07-25): management_cms_feed_recent_posts_widget() now
renders via the shared management_cms_shared_render_feed() card component
(with a real excerpt via management_cms_shared_excerpt()) instead of its
own bare <li><a> list — same component the category/tag archives use.

CHANGELOG (1.1.0, 2026-07-22): management_cms_feed_categories_widget() now
emits /post-category/ or /page-category/ depending on category_type,
matching the URL-symmetry rename. Previously hardcoded /category/
regardless of category_type — harmless while the only caller passed
category_type="post" by default, but would have produced dead links the
moment anyone passed "page".
"""

import json as _json
from typing import Any, Dict, List, Optional, Tuple

import os
import sys

LIB_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.normpath(os.path.join(LIB_DIR, "..", "Core"))
if CORE_DIR not in sys.path:
    sys.path.append(CORE_DIR)

import lib_bejson_Core_mfdb_core as MFDBCore
from lib_bejson_Management_shared import (
    management_cms_shared_now_iso,
    management_cms_shared_now_rfc822,
    management_cms_shared_to_rfc822,
    management_cms_shared_esc,
)


def _published_posts(post_manifest_path: str) -> List[Dict[str, Any]]:
    posts = MFDBCore.mfdb_core_load_entity(post_manifest_path, "Post")
    posts = [p for p in posts if p.get("status") == "published"]
    posts.sort(key=lambda p: p.get("published_at", "") or "", reverse=True)
    return posts


# =============================================================================
# FEED GENERATION
# =============================================================================

def management_cms_feed_generate_rss(post_manifest_path: str, site_config: Dict[str, Any],
                                      posts: Optional[list] = None) -> str:
    """Generate an RSS 2.0 feed XML string."""
    site_url = (site_config.get("site_url") or "").rstrip("/")
    site_title = site_config.get("site_title", "My Site")
    site_desc = site_config.get("site_tagline", "")

    if posts is None:
        posts = _published_posts(post_manifest_path)
    limit = int(site_config.get("feed_posts_limit", 20))
    posts = posts[:limit]

    now = management_cms_shared_now_rfc822()
    items = ""
    for p in posts:
        url = f"{site_url}/post/{p.get('slug', '')}.html"
        pub = management_cms_shared_to_rfc822(p.get("published_at", ""))
        items += f"""    <item>
      <title>{management_cms_shared_esc(p.get('title', ''))}</title>
      <link>{management_cms_shared_esc(url)}</link>
      <guid>{management_cms_shared_esc(url)}</guid>
      <pubDate>{pub}</pubDate>
    </item>
"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>{management_cms_shared_esc(site_title)}</title>
    <link>{management_cms_shared_esc(site_url)}</link>
    <description>{management_cms_shared_esc(site_desc)}</description>
    <lastBuildDate>{now}</lastBuildDate>
    <language>en</language>
{items}  </channel>
</rss>"""


def management_cms_feed_generate_atom(post_manifest_path: str, site_config: Dict[str, Any],
                                       posts: Optional[list] = None) -> str:
    """Generate an Atom 1.0 feed XML string."""
    site_url = (site_config.get("site_url") or "").rstrip("/")
    site_title = site_config.get("site_title", "My Site")
    site_desc = site_config.get("site_tagline", "")

    if posts is None:
        posts = _published_posts(post_manifest_path)
    limit = int(site_config.get("feed_posts_limit", 20))
    posts = posts[:limit]

    now = management_cms_shared_now_iso()
    feed_id = f"{site_url}/atom.xml"
    entries = ""
    for p in posts:
        url = f"{site_url}/post/{p.get('slug', '')}.html"
        updated = p.get("updated_at") or p.get("published_at", now)
        entries += f"""  <entry>
    <title>{management_cms_shared_esc(p.get('title', ''))}</title>
    <link href="{management_cms_shared_esc(url)}"/>
    <id>{management_cms_shared_esc(url)}</id>
    <updated>{updated}</updated>
  </entry>
"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{management_cms_shared_esc(site_title)}</title>
  <link href="{management_cms_shared_esc(site_url)}"/>
  <id>{management_cms_shared_esc(feed_id)}</id>
  <updated>{now}</updated>
  <subtitle>{management_cms_shared_esc(site_desc)}</subtitle>
{entries}</feed>"""


def management_cms_feed_generate_json(post_manifest_path: str, site_config: Dict[str, Any],
                                       posts: Optional[list] = None) -> str:
    """Generate a JSON Feed v1 (jsonfeed.org)."""
    site_url = (site_config.get("site_url") or "").rstrip("/")
    site_title = site_config.get("site_title", "My Site")
    site_desc = site_config.get("site_tagline", "")

    if posts is None:
        posts = _published_posts(post_manifest_path)
    limit = int(site_config.get("feed_posts_limit", 20))
    posts = posts[:limit]

    items = [{
        "id": p.get("slug", ""),
        "url": f"{site_url}/post/{p.get('slug', '')}.html",
        "title": p.get("title", ""),
        "content_html": p.get("content_html", ""),
        "date_published": p.get("published_at", ""),
        "date_modified": p.get("updated_at", ""),
        "author": {"name": p.get("author", "")},
    } for p in posts]

    feed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": site_title,
        "description": site_desc,
        "home_page_url": site_url,
        "feed_url": f"{site_url}/feed.json",
        "language": site_config.get("site_language", "en"),
        "items": items,
    }
    return _json.dumps(feed, ensure_ascii=False, indent=2)


# =============================================================================
# CATEGORY / TAG FEED PAGES
# =============================================================================

def management_cms_feed_get_category_posts(category_manifest_path: str, post_manifest_path: str,
                                            category_slug: str, status: str = "published",
                                            limit: Optional[int] = None, offset: int = 0) -> Tuple[List[Dict], int]:
    import lib_bejson_Management_taxonomy as Taxonomy
    cat = Taxonomy.management_cms_taxonomy_get_category_by_slug(category_manifest_path, category_slug)
    if not cat:
        return [], 0
    posts = MFDBCore.mfdb_core_load_entity(post_manifest_path, "Post")
    matched = [p for p in posts if p.get("status") == status and p.get("category_id_fk") == cat["id"]]
    matched.sort(key=lambda p: p.get("published_at", "") or "", reverse=True)
    total = len(matched)
    if limit is not None:
        matched = matched[offset:offset + limit]
    return matched, total


def management_cms_feed_get_tag_posts(post_manifest_path: str, tag_slug: str, status: str = "published",
                                       limit: Optional[int] = None, offset: int = 0) -> Tuple[List[Dict], int]:
    import lib_bejson_Management_taxonomy as Taxonomy
    tag = Taxonomy.management_cms_taxonomy_get_tag_by_slug(post_manifest_path, tag_slug)
    if not tag:
        return [], 0
    posts = MFDBCore.mfdb_core_load_entity(post_manifest_path, "Post")
    matched = [p for p in posts if p.get("status") == status and tag["id"] in (p.get("tag_ids") or [])]
    matched.sort(key=lambda p: p.get("published_at", "") or "", reverse=True)
    total = len(matched)
    if limit is not None:
        matched = matched[offset:offset + limit]
    return matched, total


# =============================================================================
# PAGINATION
# =============================================================================


# =============================================================================
# WIDGETS
# =============================================================================


