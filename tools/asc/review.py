"""App Review contact, notes and demo account, with the secrets kept out of git.

metadata.json is committed to a public repository, so the demo-account
password and the review mailbox cannot live in it. Any string in the "review"
block may contain ``${NAME}`` placeholders; they are filled from the process
environment, or from ``--env-file`` (KEY=VALUE lines, parsed, never executed).

    ASC_DEMO_BSKY_HANDLE        Bluesky review handle   -> demoAccountName
    ASC_DEMO_BSKY_APP_PASSWORD  its app password        -> demoAccountPassword
    ASC_DEMO_MASTODON_EMAIL     Mastodon review login   (named in the notes)
    ASC_DEMO_MASTODON_PASSWORD  its password            (named in the notes)

A placeholder with no value is an error: sending Apple a literal ``${...}``
promises a demo account and then hands over credentials that do not exist.
"""

from __future__ import annotations

import os
import pathlib
import re
from typing import Mapping

PLACEHOLDER = re.compile(r"\$\{([A-Z0-9_]+)\}")


class MissingSecret(RuntimeError):
    pass


def read_env_file(path: str | os.PathLike | None) -> dict[str, str]:
    if not path:
        return {}
    values: dict[str, str] = {}
    for line in pathlib.Path(path).expanduser().read_text().splitlines():
        m = re.match(r"\s*(?:export\s+)?([A-Za-z0-9_]+)\s*=\s*(.*)$", line)
        if not m or line.lstrip().startswith("#"):
            continue
        value = m.group(2).strip()
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[m.group(1)] = value
    return values


def placeholders(review: Mapping) -> set[str]:
    return {name for value in review.values() if isinstance(value, str)
            for name in PLACEHOLDER.findall(value)}


def expand(text: str, env: Mapping[str, str]) -> str:
    def sub(m: re.Match) -> str:
        value = env.get(m.group(1), "")
        if not value:
            raise MissingSecret(m.group(1))
        return value
    return PLACEHOLDER.sub(sub, text)


def attributes(review: Mapping, env: Mapping[str, str]) -> dict:
    """The appStoreReviewDetails / betaAppReviewDetails attribute set."""
    attrs = {
        "contactFirstName": review["firstName"],
        "contactLastName": review["lastName"],
        "contactEmail": review["email"],
        # Omitting the phone returns 409 and rejects every other field.
        "contactPhone": review["phone"],
        "demoAccountRequired": review["demoAccountRequired"],
        "notes": expand(review["notes"], env),
    }
    if review["demoAccountRequired"]:
        for key in ("demoAccountName", "demoAccountPassword"):
            if not review.get(key):
                raise MissingSecret(f"{key} (empty in metadata.json)")
            attrs[key] = expand(review[key], env)
    return attrs


def environment(env_file: str | None = None) -> dict[str, str]:
    """--env-file values, overridden by anything already in the environment."""
    return {**read_env_file(env_file), **{k: v for k, v in os.environ.items() if v}}
