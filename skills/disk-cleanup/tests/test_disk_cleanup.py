"""Lean tests for the disk-cleanup skill: structure, entry points and safety invariants."""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
from dclean import everything, safety, sizes, sysinfo, text
from dclean import rules as catalogue

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_DIR / "scripts"
SCRIPT_NAMES = ("scan.py", "clean.py", "debloat.py", "report.py", "toolcheck.py", "venvs.py")


def _load(name: str) -> ModuleType:
    """Import a top-level script as a module."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_frontmatter_names_this_directory_and_says_when() -> None:
    text_body = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert text_body.startswith("---\n")
    assert "\nname: disk-cleanup\n" in text_body
    assert "Use when" in text_body


@pytest.mark.parametrize("name", SCRIPT_NAMES)
def test_script_answers_help(name: str, capsys: pytest.CaptureFixture[str]) -> None:
    original_argv = sys.argv
    sys.argv = [str(SCRIPTS / name), "--help"]
    try:
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_path(str(SCRIPTS / name), run_name="__main__")
    finally:
        sys.argv = original_argv
    assert excinfo.value.code == 0
    assert "usage" in capsys.readouterr().out


@pytest.mark.parametrize("name", SCRIPT_NAMES)
def test_script_is_portable(name: str) -> None:
    """Every script is a PEP 723 entry point that installs the local dclean package."""
    source = (SCRIPTS / name).read_text(encoding="utf-8")
    assert "# /// script" in source
    assert '# dependencies = ["dclean"]' in source
    assert '# dclean = { path = ".", editable = true }' in source
    assert "sys.path" not in source
    assert "disk_cleaner_skill" not in source


def test_every_linked_reference_exists() -> None:
    body = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    for target in re.findall(r"\]\((references/[^)#]+)\)", body):
        assert (SKILL_DIR / target).is_file(), target


def test_rule_ids_are_unique_and_tiers_are_known() -> None:
    ids = [rule.id for rule in catalogue.all_rules()] + [rule.id for rule in catalogue.ARTIFACT_RULES]
    assert len(ids) == len(set(ids))
    for rule in catalogue.all_rules():
        assert rule.tier in catalogue.TIERS, rule.id
        assert rule.title, rule.id
        assert rule.what, rule.id
        assert rule.cost, rule.id


def test_direct_deletion_rules_never_target_protected_locations() -> None:
    for rule in catalogue.rules_for(sysinfo.os_name()):
        if rule.tier not in catalogue.DELETABLE_TIERS or rule.native:
            continue
        for path in catalogue.rule_paths(rule):
            assert safety.protected_reason(path) is None, f"{rule.id}: {path}"


def test_protected_reason_refuses_the_usual_suspects(tmp_path: Path) -> None:
    assert safety.protected_reason(str(tmp_path / ".git" / "objects")) is not None
    assert safety.protected_reason(str(tmp_path / "sub" / "id_rsa")) is not None
    assert safety.protected_reason(str(tmp_path / "a" / "Cache" / "file.bin")) is None


def test_measure_counts_files_and_skips_links(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.txt").write_text("aa")
    (tmp_path / "sub" / "b.txt").write_text("bbb")
    result = sizes.measure(str(tmp_path), cutoff=None)
    assert result.files == 2
    assert result.bytes == 5
    assert result.denied == 0


def test_clean_keeps_protected_names_inside_an_approved_tree(tmp_path: Path) -> None:
    clean = _load("clean")
    (tmp_path / "sub" / ".git").mkdir(parents=True)
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "Cookies").write_text("c")
    (tmp_path / "sub" / ".git" / "config").write_text("g")
    ctx = clean.Context(
        args=argparse.Namespace(execute=True, apparent=True, file_glob=""),
        elevated=False,
        boot=None,
        drives=[],
        script="clean.py",
    )
    result = clean.delete_tree(str(tmp_path), cutoff=None, ctx=ctx)
    assert result.files == 1
    assert not (tmp_path / "a.txt").exists()
    assert (tmp_path / "Cookies").exists()
    assert (tmp_path / "sub" / ".git" / "config").exists()


def test_clean_refuses_paths_outside_the_catalogue(tmp_path: Path) -> None:
    clean = _load("clean")
    rule = catalogue.rule_by_id("win.inet-cache")
    assert rule is not None
    assert clean.safety.validate_target(str(tmp_path), rule) is not None


def test_sizes_parse_and_format() -> None:
    assert text.parse_size("100MB") == 100_000_000
    assert text.parse_size("2GiB") == 2 << 30
    assert text.human(1536) == "1.5 KiB"
    assert text.human(None) == "n/a"
    with pytest.raises(ValueError, match="not a size"):
        text.parse_size("big")


def test_drop_nested_removes_children() -> None:
    entries = [everything.Entry(r"C:\a\node_modules", 10), everything.Entry(r"C:\a\node_modules\b\node_modules", 5)]
    kept = everything.drop_nested(entries)
    assert [entry.path for entry in kept] == [r"C:\a\node_modules"]


def test_tools_reference_lists_every_catalogued_tool() -> None:
    toolcheck = _load("toolcheck")
    document = (SKILL_DIR / "references" / "tools.md").read_text(encoding="utf-8")
    missing = [tool.name for tool in toolcheck.TOOLS if f"`{tool.name}`" not in document]
    assert not missing, missing


def test_scan_prints_the_rule_catalogue() -> None:
    done = subprocess.run([sys.executable, str(SCRIPTS / "scan.py"), "--rules"], capture_output=True, text=True, check=False)
    assert done.returncode == 0
    assert "rules for" in done.stdout
    assert any(key in done.stdout for key in ("win.user-temp", "lin.user-tmp", "mac.user-caches"))


def test_venv_judge_names_the_link_mode_a_relink_should_use() -> None:
    venvs = _load("venvs")
    copies = {"bytes": 100, "copied": 100, "hardlinked": 0, "linked": 0, "files": 10, "denied": 0, "partial": 0, "sampled": 10}
    assert venvs.judge(copies, True, cache_same_volume=True)[0] == "hardlink"
    assert venvs.judge(copies, True, cache_same_volume=False)[0] == "symlink"
    assert venvs.judge(copies, False, cache_same_volume=True)[0] == "foreign"
    assert venvs.judge(dict(copies, copied=0, hardlinked=100), True, cache_same_volume=True)[0] == "efficient"
    assert venvs.judge(dict(copies, copied=0, linked=10), True, cache_same_volume=True)[0] == "symlinked"
    assert venvs.judge(dict(copies, copied=30, hardlinked=70), True, cache_same_volume=True)[0] == "hardlink"
    env = venvs.Env("venv-001", "x", "x", "uv 0.9.25", verdict="hardlink")
    assert env.command.endswith("--link-mode hardlink --reinstall")
    env.verdict = "symlink"
    assert env.command.endswith("--link-mode symlink --reinstall")


def test_cache_rules_follow_the_tool_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    moved = os.path.join("elsewhere", "uv")
    monkeypatch.setenv("UV_CACHE_DIR", moved)
    assert catalogue.env_map()["UVCACHE"] == moved
    rule = catalogue.rule_by_id("win.uv-cache")
    assert rule is not None
    assert catalogue.rule_paths(rule) == [moved]
    monkeypatch.delenv("UV_CACHE_DIR")
    assert catalogue.env_map()["UVCACHE"] != moved


def test_measure_reports_bytes_shared_through_hard_links(tmp_path: Path) -> None:
    first = tmp_path / "a.txt"
    first.write_text("abc")
    os.link(first, tmp_path / "b.txt")
    (tmp_path / "c.txt").write_text("de")
    result = sizes.measure(str(tmp_path), cutoff=None)
    assert result.hardlinks == 1
    assert result.shared_bytes == 3
    assert result.exclusive_bytes == 2


def _fake_venv(tmp_path: Path) -> Path:
    packages = tmp_path / ".venv" / "Lib" / "site-packages" / "pkg"
    packages.mkdir(parents=True)
    config = tmp_path / ".venv" / "pyvenv.cfg"
    config.write_text("home = x\nuv = 0.9.25\n", encoding="utf-8")
    for index in range(20):
        (packages / f"m{index}.py").write_text("x" * 10, encoding="utf-8")
    return config


def test_venv_walk_and_tree_sample_agree_on_a_copied_tree(tmp_path: Path) -> None:
    venvs = _load("venvs")
    config = _fake_venv(tmp_path)
    venv = str(tmp_path / ".venv")
    walked = venvs.classify(venv)
    sampled = venvs.tree_sample_counts(venv, 200, 5)
    assert (walked["copied"], walked["hardlinked"]) == (200 + config.stat().st_size, 0)
    assert (sampled["copied"], sampled["hardlinked"]) == (200, 0)
    env = venvs.inspect(venv, None, None, full=False, sample=5, deadline=None)
    assert not env.sampled and env.made_by == "uv 0.9.25" and env.verdict == "hardlink"
    assert [path for path, _ in venvs.find_environments(str(tmp_path), False)] == [venv]


def test_venv_index_sample_splits_by_large_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    venvs = _load("venvs")
    venv = tmp_path / ".venv"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text("uv = 0.9.25\n", encoding="utf-8")
    linked = venv / "big-linked.bin"
    linked.write_bytes(b"x" * 1000)
    os.link(linked, venv / "big-linked-2.bin")
    copied = venv / "big-copied.bin"
    copied.write_bytes(b"x" * 3000)
    entries = [everything.Entry(str(linked), 1000), everything.Entry(str(venv / "big-linked-2.bin"), 1000), everything.Entry(str(copied), 3000)]
    monkeypatch.setattr(venvs.everything, "files", lambda *args, **kwargs: entries)
    counts = venvs.index_sample_counts(str(venv), 6000, 100)
    assert counts["sampled"] == 2
    assert (counts["copied"], counts["hardlinked"], counts["bytes"]) == (4500, 1500, 6000)
    assert venvs.inspect(str(venv), 6000, None, full=False, sample=100, deadline=None).verdict == "hardlink"


def test_rule_paths_counts_one_folder_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The temp rule reaches one folder through two aliases."""
    shared_dir = tmp_path / "AppData" / "Local" / "Temp"
    shared_dir.mkdir(parents=True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))
    monkeypatch.setenv("TEMP", str(shared_dir))
    rule = catalogue.rule_by_id("win.user-temp")
    assert rule is not None
    assert catalogue.rule_paths(rule) == [str(shared_dir)]


def test_native_commands_fall_back_to_mise(monkeypatch: pytest.MonkeyPatch) -> None:
    clean = _load("clean")
    monkeypatch.setattr(clean.shutil, "which", lambda name: "C:/tools/mise.exe" if name == "mise" else None)
    assert clean.resolve_native(("npm", "cache", "verify")) == ["C:/tools/mise.exe", "exec", "--", "npm", "cache", "verify"]
    monkeypatch.setattr(clean.shutil, "which", lambda name: None)
    assert clean.resolve_native(("npm", "cache", "verify")) is None


def test_venv_interpreter_missing_and_recreate_gate(tmp_path: Path) -> None:
    venvs = _load("venvs")
    venv = tmp_path / ".venv"
    (venv / "Lib" / "site-packages").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = C:\\gone\\python\nuv = 0.9.25\n", encoding="utf-8")
    (tmp_path / "uv.lock").write_text("", encoding="utf-8")
    assert venvs.interpreter_missing(str(venv))
    env = venvs.inspect(str(venv), None, None, full=True, sample=10, deadline=None)
    assert env.broken and env.has_lock
    assert venvs.apply(env, execute=False) == "skipped: its interpreter is gone (pass --recreate to rebuild it)"
    env.recreate = True
    assert "would delete the environment" in venvs.apply(env, execute=False)
    assert venv.is_dir(), "a dry-run must not remove anything"
