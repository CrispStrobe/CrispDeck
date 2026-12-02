#!/usr/bin/env python3
"""Apply the version-controlled App Store listing from metadata.json.

Name, subtitle and privacy policy live on the app-level `appInfo`; description,
keywords, promotional text and URLs live on each version's localisation; the
review contact and demo account live on the version's review detail. This
pushes all three, for every locale in the file.

    python3 tools/asc/listing.py --dry-run
    python3 tools/asc/listing.py
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import client  # noqa: E402
import review as review_details  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
META = json.loads((HERE / "metadata.json").read_text())
APP = META["appId"]
LOCALES = {META["primaryLocale"]: META["app"], **{
    locale: copy["app"] for locale, copy in META.get("locales", {}).items()
}}


def change(method: str, path: str, body: dict, label: str, dry_run: bool) -> None:
    if dry_run:
        print("would", label)
    else:
        client.expect(method, path, body)
        print(label)


def editable_info() -> dict:
    """The one appInfo that is not already locked to a live listing."""
    infos = client.paged(f"/v1/apps/{APP}/appInfos?limit=50")
    editable = [item for item in infos if item["attributes"].get("appStoreState")
                not in ("READY_FOR_SALE", "REPLACED_WITH_NEW_VERSION")]
    if len(editable) != 1:
        raise SystemExit(f"expected one editable appInfo, found {len(editable)}")
    return editable[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-review-details", action="store_true",
                        help="push the listing copy only, leaving the review contact "
                             "and notes untouched — for when the rewritten notes "
                             "describe a demo account that does not exist yet")
    parser.add_argument("--env-file",
                        help="KEY=VALUE file holding the ASC_DEMO_* review secrets "
                             "(e.g. ~/code/.env); the process environment wins")
    args = parser.parse_args()
    dry_run = args.dry_run
    review_env: dict[str, str] = {}
    if not args.skip_review_details:
        # Resolve before touching anything, so a missing secret stops the run
        # instead of leaving a half-updated listing behind.
        review_env = review_details.environment(args.env_file)
        try:
            for platform in (None, *(p for p in META["review"].get("platformNotes", {})
                                     if not p.startswith("_"))):
                review_details.attributes(META["review"], review_env, platform)
        except review_details.MissingSecret as missing:
            raise SystemExit(f"review details need {missing}; set it in the "
                             "environment or pass --env-file")
    app = META["app"]

    info = editable_info()
    existing = {loc["attributes"]["locale"]: loc for loc in client.paged(
        f"/v1/appInfos/{info['id']}/appInfoLocalizations?limit=50")}
    for locale, copy in LOCALES.items():
        attributes = {"name": copy["name"], "subtitle": copy["subtitle"],
                      "privacyPolicyUrl": copy.get("privacyPolicyUrl",
                                                   app["privacyPolicyUrl"])}
        if locale in existing:
            loc_id = existing[locale]["id"]
            change("PATCH", f"/v1/appInfoLocalizations/{loc_id}", {
                "data": {"type": "appInfoLocalizations", "id": loc_id,
                         "attributes": attributes}},
                f"app info {locale}: updated", dry_run)
        else:
            change("POST", "/v1/appInfoLocalizations", {
                "data": {"type": "appInfoLocalizations",
                         "attributes": {**attributes, "locale": locale},
                         "relationships": {"appInfo": {"data": {
                             "type": "appInfos", "id": info["id"]}}}}},
                f"app info {locale}: created", dry_run)

    categories = {key: {"data": {"type": "appCategories", "id": app[key]}}
                  for key in ("primaryCategory", "primarySubcategoryOne",
                              "secondaryCategory") if app.get(key)}
    if categories:
        change("PATCH", f"/v1/appInfos/{info['id']}", {
            "data": {"type": "appInfos", "id": info["id"],
                     "relationships": categories}},
            f"categories: {', '.join(app[k] for k in categories)}", dry_run)

    versions = client.paged(f"/v1/apps/{APP}/appStoreVersions?limit=50")
    editable_versions = [v for v in versions if v["attributes"].get("appStoreState")
                         in ("PREPARE_FOR_SUBMISSION", "REJECTED",
                             "DEVELOPER_REJECTED", "METADATA_REJECTED")]
    if not editable_versions:
        raise SystemExit("no editable App Store version")

    # Release notes exist only for updates: the first version on a platform
    # rejects whatsNew, so it is sent where an earlier version is on sale.
    live_platforms = {v["attributes"]["platform"] for v in versions
                      if v["attributes"].get("appStoreState") in ("READY_FOR_SALE",
                                                                   "REPLACED_WITH_NEW_VERSION")}

    for version in editable_versions:
        platform = version["attributes"]["platform"]
        locs = {loc["attributes"]["locale"]: loc for loc in client.paged(
            f"/v1/appStoreVersions/{version['id']}/appStoreVersionLocalizations?limit=50")}
        for locale, copy in LOCALES.items():
            # Platform overrides apply to the primary locale's copy only.
            if locale == META["primaryLocale"]:
                copy = {**copy, **copy.get("platforms", {}).get(platform, {})}
            attributes = {
                "description": copy["description"], "keywords": copy["keywords"],
                "supportUrl": app["supportUrl"], "marketingUrl": app["marketingUrl"],
                "promotionalText": copy["promotionalText"],
            }
            if platform in live_platforms and copy.get("whatsNew"):
                attributes["whatsNew"] = copy["whatsNew"]
            if locale in locs:
                loc_id = locs[locale]["id"]
                change("PATCH", f"/v1/appStoreVersionLocalizations/{loc_id}", {
                    "data": {"type": "appStoreVersionLocalizations", "id": loc_id,
                             "attributes": attributes}},
                    f"{platform} listing {locale}: updated", dry_run)
            else:
                change("POST", "/v1/appStoreVersionLocalizations", {
                    "data": {"type": "appStoreVersionLocalizations",
                             "attributes": {**attributes, "locale": locale},
                             "relationships": {"appStoreVersion": {"data": {
                                 "type": "appStoreVersions", "id": version["id"]}}}}},
                    f"{platform} listing {locale}: created", dry_run)

        change("PATCH", f"/v1/appStoreVersions/{version['id']}", {
            "data": {"type": "appStoreVersions", "id": version["id"],
                     "attributes": {"copyright": app["copyright"]}}},
            f"{platform} copyright: updated", dry_run)

        if args.skip_review_details:
            print(f"{platform} review details: skipped (--skip-review-details)")
            continue

        attributes = review_details.attributes(META["review"], review_env, platform)
        status, review = client.call(
            "GET", f"/v1/appStoreVersions/{version['id']}/appStoreReviewDetail")
        if status == 200 and review.get("data"):
            review_id = review["data"]["id"]
            change("PATCH", f"/v1/appStoreReviewDetails/{review_id}", {
                "data": {"type": "appStoreReviewDetails", "id": review_id,
                         "attributes": attributes}},
                f"{platform} review details: updated", dry_run)
        else:
            change("POST", "/v1/appStoreReviewDetails", {
                "data": {"type": "appStoreReviewDetails", "attributes": attributes,
                         "relationships": {"appStoreVersion": {"data": {
                             "type": "appStoreVersions", "id": version["id"]}}}}},
                f"{platform} review details: created", dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
