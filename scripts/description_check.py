#!/usr/bin/env python3
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
"""Ask a calibrated model whether each skill description says when to use it.

Opt-in companion to ``skills-validate``: the structural checks run everywhere,
this one needs network access and a ``TYPESAFE_API_KEY``. One batched request
judges every skill at once; a failed call is reported as an error, never read
as a "no".

Verdicts per skill: pass (probability >= 0.7), fail (<= 0.3), review (between).
``--strict`` treats the review band as a failure too.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from disk_cleaner_skill.skills import discover_skills, repository_root

API_URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-latest"
PASS_THRESHOLD = 0.7
FAIL_THRESHOLD = 0.3
BODY_EXCERPT_LIMIT = 1500


def build_request(root: Path) -> dict:
    """Assemble the TypeSafe request: one state, one Noul question per skill."""
    skills = []
    questions = {}
    for skill in discover_skills(root):
        question_id = "describes_when_" + skill.name.replace("-", "_")
        skills.append(
            {
                "name": skill.name,
                "description": skill.description,
                "body_excerpt": skill.body[:BODY_EXCERPT_LIMIT],
            }
        )
        questions[question_id] = {
            "type": "noul",
            "instructions": (
                f"The agent skill `{skill.name}` declares its "
                f"`description` in `skills[{len(skills) - 1}].description` and the "
                "start of its instructions in `skills["
                f"{len(skills) - 1}].body_excerpt`. "
                "Does this description state when to use the skill — a concrete "
                "situation, trigger, or task in which an agent should load it — "
                "rather than only what the skill does?"
            ),
            "criteria": {
                "true": (
                    "The description names a situation, trigger, or task for "
                    "using the skill (for example 'Use when …', 'Use this when "
                    "the user …', or equivalent wording that lets an agent tell "
                    "the description applies to its current job)."
                ),
                "false": ("The description only names the skill's subject or capabilities, with no situation in which an agent should reach for it."),
            },
        }
    return {
        "model": MODEL,
        "state": {
            "purpose": (
                "Review the descriptions of the agent skills published in this "
                "repository. Every entry under `skills` is one skill's "
                "frontmatter description plus the start of its instructions."
            ),
            "skills": skills,
        },
        "questions": questions,
    }


def send_request(payload: dict) -> dict:
    """POST the request and return the parsed response body."""
    api_key = os.environ.get("TYPESAFE_API_KEY")
    if not api_key:
        print(
            "skills-description-check: TYPESAFE_API_KEY is not set; export it to run this check",
            file=sys.stderr,
        )
        raise SystemExit(2)
    if urllib.parse.urlparse(API_URL).scheme != "https":
        print(f"skills-description-check: refusing a non-https endpoint: {API_URL}", file=sys.stderr)
        raise SystemExit(2)
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as response:  # noqa: S310 - API_URL is a hard-coded https address
            return json.load(response)
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
        print(f"skills-description-check: API request failed: {error}", file=sys.stderr)
        raise SystemExit(2) from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="repository root (default: this repository)")
    parser.add_argument("--strict", action="store_true", help="treat the review band as a failure")
    parser.add_argument("--show-request", action="store_true", help="print the exact request payload")
    args = parser.parse_args(argv)

    root = args.root or repository_root()
    payload = build_request(root)
    if not payload["questions"]:
        print("skills-description-check: no skills found")
        return 0
    if args.show_request:
        print(json.dumps(payload, indent=2))

    response = send_request(payload)
    failures = 0
    reviews = 0
    for skill, question_id in zip([s["name"] for s in payload["state"]["skills"]], payload["questions"], strict=True):
        answer = response.get("answers", {}).get(question_id, {})
        probability = float(answer.get("noul", 0.5))
        if probability >= PASS_THRESHOLD:
            verdict = "ok"
        elif probability <= FAIL_THRESHOLD:
            verdict = "fail"
            failures += 1
        else:
            verdict = "review"
            reviews += 1
        print(f"{skill}: {verdict} ({probability:.2f})")

    failed = failures > 0 or (args.strict and reviews > 0)
    if failed:
        print(f"skills-description-check: {failures} fail(s), {reviews} review(s)")
        return 1
    print(f"skills-description-check: ok ({failures} fail(s), {reviews} review(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
