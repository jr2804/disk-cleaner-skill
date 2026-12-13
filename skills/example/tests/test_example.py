"""Lean tests for the example skill: structure and entry points only."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPT = SKILL_DIR / "scripts" / "example.py"


def test_frontmatter_declares_this_directory() -> None:
    """The frontmatter names this directory and states when the skill applies."""
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    assert "\nname: example\n" in text
    assert "Use when" in text


def test_script_answers_help(capsys: pytest.CaptureFixture[str]) -> None:
    """The portable script runs on a plain interpreter and answers --help."""
    original_argv = sys.argv
    sys.argv = [str(SCRIPT), "--help"]
    try:
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_path(str(SCRIPT), run_name="__main__")
    finally:
        sys.argv = original_argv
    assert excinfo.value.code == 0
    assert "usage" in capsys.readouterr().out
