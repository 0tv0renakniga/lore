"""pytest for scripts/check_wiki_schema.py"""
import pytest
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.check_wiki_schema import validate_observation_page, main


class TestValidObservation:
    """A valid observation page should pass validation."""

    def test_valid_observation(self, tmp_path, monkeypatch):
        # Create a valid observation page
        wiki_root = tmp_path
        observations_dir = wiki_root / "wiki" / "pages" / "observations"
        observations_dir.mkdir(parents=True, exist_ok=True)

        page = observations_dir / "valid_obs.md"
        page.write_text(
            "---\n"
            "title: \"Payment checkout flow exists\"\n"
            "repeat_count: 3\n"
            "first_seen: 2026-12-04T10:00:00+00:00\n"
            "last_seen: 2026-12-04T10:00:00+00:00\n"
            "evidence: src/payments/checkout.py:42\n"
            "scope: \"behavioral\"\n"
            "status: \"candidate\"\n"
            "---\n"
            "Valid observation about the checkout flow with 3 repeat locations.\n",
            encoding="utf-8",
        )

        result_code, detail = validate_observation_page(wiki_root, page)
        assert result_code == "valid", f"Expected valid, got {result_code}: {detail}"


class TestMissingFrontMatter:
    """A page without --- delimiters should fail."""

    def test_missing_front_matter(self, tmp_path, monkeypatch):
        wiki_root = tmp_path
        observations_dir = wiki_root / "wiki" / "pages" / "observations"
        observations_dir.mkdir(parents=True, exist_ok=True)

        page = observations_dir / "no_front_matter.md"
        page.write_text("Just some markdown without front matter.\n", encoding="utf-8")

        result_code, detail = validate_observation_page(wiki_root, page)
        assert result_code == "missing_front_matter", f"Expected missing_front_matter, got {result_code}"


class TestInvalidRepeatCount:
    """A page with negative repeat_count should fail."""

    def test_negative_repeat_count(self, tmp_path, monkeypatch):
        wiki_root = tmp_path
        observations_dir = wiki_root / "wiki" / "pages" / "observations"
        observations_dir.mkdir(parents=True, exist_ok=True)

        page = observations_dir / "negative_rc.md"
        page.write_text(
            "---\n"
            "title: \"Test\"\n"
            "repeat_count: -1\n"
            "first_seen: 2026-12-04T10:00:00+00:00\n"
            "last_seen: 2026-12-04T10:00:00+00:00\n"
            "evidence: src/payments/checkout.py:42\n"
            "scope: \"behavioral\"\n"
            "status: \"observed\"\n"
            "---\n"
            "Test\n",
            encoding="utf-8",
        )

        result_code, detail = validate_observation_page(wiki_root, page)
        assert result_code == "invalid_repeat_count", f"Expected invalid_repeat_count, got {result_code}"


class TestInvalidStatus:
    """A page with invalid status should fail."""

    def test_invalid_status(self, tmp_path, monkeypatch):
        wiki_root = tmp_path
        observations_dir = wiki_root / "wiki" / "pages" / "observations"
        observations_dir.mkdir(parents=True, exist_ok=True)

        page = observations_dir / "invalid_st.md"
        page.write_text(
            "---\n"
            "title: \"Test\"\n"
            "repeat_count: 3\n"
            "first_seen: 2026-12-04T10:00:00+00:00\n"
            "last_seen: 2026-12-04T10:00:00+00:00\n"
            "evidence: src/payments/checkout.py:42\n"
            "scope: \"behavioral\"\n"
            "status: \"non_existent\"\n"
            "---\n"
            "Test\n",
            encoding="utf-8",
        )

        result_code, detail = validate_observation_page(wiki_root, page)
        assert result_code == "invalid_status", f"Expected invalid_status, got {result_code}"


class TestInvalidScope:
    """A page with invalid scope should fail."""

    def test_invalid_scope(self, tmp_path, monkeypatch):
        wiki_root = tmp_path
        observations_dir = wiki_root / "wiki" / "pages" / "observations"
        observations_dir.mkdir(parents=True, exist_ok=True)

        page = observations_dir / "invalid_sp.md"
        page.write_text(
            "---\n"
            "title: \"Test\"\n"
            "repeat_count: 3\n"
            "first_seen: 2026-12-04T10:00:00+00:00\n"
            "last_seen: 2026-12-04T10:00:00+00:00\n"
            "evidence: src/payments/checkout.py:42\n"
            'scope: "invalid_value"\n'
            "status: \"observed\"\n"
            "---\n"
            "Test\n",
            encoding="utf-8",
        )

        result_code, detail = validate_observation_page(wiki_root, page)
        assert result_code == "invalid_scope", f"Expected invalid_scope, got {result_code}"


class TestMainEntryPoint:
    """Test the main entry point with the test fixtures."""

    def test_main_with_valid_and_invalid(self, tmp_path, monkeypatch):
        # Create the test fixture structure inside tmp_path
        wiki_root = tmp_path
        obs_dir = wiki_root / "wiki" / "pages" / "observations"
        obs_dir.mkdir(parents=True, exist_ok=True)

        # Copy the valid and invalid fixture pages
        valid_src = Path("/home/scotty/dev/lore/tests/fixtures/wiki_pages/observations/valid_observation.md")
        invalid_status_src = Path("/home/scotty/dev/lore/tests/fixtures/wiki_pages/observations/invalid_status.md")
        invalid_scope_src = Path("/home/scotty/dev/lore/tests/fixtures/wiki_pages/observations/invalid_scope.md")

        import shutil
        shutil.copy(str(valid_src), str(obs_dir / "valid_obs.md"))
        shutil.copy(str(invalid_status_src), str(obs_dir / "invalid_status.md"))
        shutil.copy(str(invalid_scope_src), str(obs_dir / "invalid_scope.md"))

        # Monkeypatch sys.argv to pass the wiki_root
        old_argv = sys.argv
        sys.argv = ["check_wiki_schema.py", str(wiki_root)]
        try:
            result = main()
        finally:
            sys.argv = old_argv
        assert result == 1, f"Expected exit code 1 (some invalid), got {result}"


class TestNonMdFilesIgnored:
    """Non-.md files in observations dir should not cause errors."""

    def test_non_md_ignored(self, tmp_path, monkeypatch):
        wiki_root = tmp_path
        observations_dir = wiki_root / "wiki" / "pages" / "observations"
        observations_dir.mkdir(parents=True, exist_ok=True)

        # Create a .txt file - should be ignored since rglob("*.md")
        txt_file = observations_dir / "readme.txt"
        txt_file.write_text("Not a markdown observation page.\n", encoding="utf-8")

        # Since main() only processes .md files via rglob, this tests the boundary
        result_code, detail = validate_observation_page(wiki_root, txt_file)
        # A .txt file won't have --- delimiters, so it should be missing_front_matter
        assert result_code in ("missing_front_matter", "valid")  # either is acceptable
