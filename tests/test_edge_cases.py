"""Edge-case tests for ZiPDF."""

import os
import tempfile
import warnings

import pytest

from zipdf import ZiPDF
from zipdf.cli import main
from zipdf.core import _safe_text
from zipdf.reader import read_file, register, _HANDLERS, _MAX_CONTENT_CHARS


# ---------------------------------------------------------------------------
# Core: ZiPDF class
# ---------------------------------------------------------------------------


class TestBuildEdgeCases:
    def test_build_with_no_files_raises(self):
        archive = ZiPDF()
        with pytest.raises(ValueError, match="No files to archive"):
            archive.build()

    def test_add_nonexistent_path_warns(self):
        archive = ZiPDF()
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            archive.add("/no/such/path/anywhere")
        assert len(w) == 1
        assert "not found" in str(w[0].message)
        assert len(archive.files) == 0

    def test_duplicate_file_added_once(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"dup")
            f.flush()
            archive = ZiPDF()
            archive.add(f.name).add(f.name)
            assert len(archive.files) == 1
        os.unlink(f.name)

    def test_large_file_warns(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"x" * (6 * 1024 * 1024))  # 6 MB
            f.flush()
            archive = ZiPDF()
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                archive.add(f.name)
            assert any("Large file" in str(x.message) for x in w)
        os.unlink(f.name)

    def test_build_single_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = os.path.join(tmpdir, "solo.txt")
            with open(filepath, "w") as f:
                f.write("only file")
            out = os.path.join(tmpdir, "out.pdf")
            ZiPDF(output=out).add(filepath).build()
            assert os.path.exists(out)
            assert os.path.getsize(out) > 0

    def test_build_many_files_toc_pagination(self):
        """Ensure TOC pagination works for > 50 files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            for i in range(55):
                with open(os.path.join(tmpdir, f"file_{i:03d}.txt"), "w") as f:
                    f.write(f"content {i}")
            out = os.path.join(tmpdir, "out.pdf")
            ZiPDF(output=out, exclude=[]).add(tmpdir).build()
            assert os.path.exists(out)

    def test_build_with_binary_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            binpath = os.path.join(tmpdir, "data.bin")
            with open(binpath, "wb") as f:
                f.write(bytes(range(256)))
            out = os.path.join(tmpdir, "out.pdf")
            ZiPDF(output=out, exclude=[]).add(tmpdir).build()
            assert os.path.exists(out)

    def test_build_empty_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = os.path.join(tmpdir, "empty.txt")
            open(filepath, "w").close()
            out = os.path.join(tmpdir, "out.pdf")
            ZiPDF(output=out).add(filepath).build()
            assert os.path.exists(out)

    def test_build_file_with_unicode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = os.path.join(tmpdir, "unicode.txt")
            with open(filepath, "w", encoding="utf-8") as f:
                f.write("Hello \u2014 world \u201cquoted\u201d \u2026 bullet \u2022")
            out = os.path.join(tmpdir, "out.pdf")
            ZiPDF(output=out).add(filepath).build()
            assert os.path.exists(out)


# ---------------------------------------------------------------------------
# Exclusion patterns
# ---------------------------------------------------------------------------


class TestExcludePatterns:
    def test_exclude_trailing_slash(self):
        """Patterns like 'tmp/' should match directory named 'tmp'."""
        with tempfile.TemporaryDirectory() as tmpdir:
            subdir = os.path.join(tmpdir, "tmp")
            os.makedirs(subdir)
            with open(os.path.join(subdir, "data.txt"), "w") as f:
                f.write("should be excluded")
            with open(os.path.join(tmpdir, "keep.txt"), "w") as f:
                f.write("should be kept")

            archive = ZiPDF(exclude={"tmp/"})
            archive.add(tmpdir)
            names = [os.path.basename(f) for f in archive.files]
            assert "keep.txt" in names
            assert "data.txt" not in names

    def test_exclude_empty_list_excludes_nothing(self):
        """Passing exclude=[] should exclude nothing (not use defaults)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a __pycache__ dir (normally excluded by default)
            cachedir = os.path.join(tmpdir, "__pycache__")
            os.makedirs(cachedir)
            with open(os.path.join(cachedir, "mod.pyc"), "w") as f:
                f.write("cached")
            with open(os.path.join(tmpdir, "main.py"), "w") as f:
                f.write("code")

            archive = ZiPDF(exclude=[])
            archive.add(tmpdir)
            basenames = [os.path.basename(f) for f in archive.files]
            assert "mod.pyc" in basenames
            assert "main.py" in basenames

    def test_exclude_none_uses_defaults(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cachedir = os.path.join(tmpdir, "__pycache__")
            os.makedirs(cachedir)
            with open(os.path.join(cachedir, "mod.pyc"), "w") as f:
                f.write("cached")
            with open(os.path.join(tmpdir, "main.py"), "w") as f:
                f.write("code")

            archive = ZiPDF(exclude=None)
            archive.add(tmpdir)
            basenames = [os.path.basename(f) for f in archive.files]
            assert "mod.pyc" not in basenames
            assert "main.py" in basenames

    def test_exclude_glob_pattern(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for name in ["a.log", "b.log", "c.py"]:
                open(os.path.join(tmpdir, name), "w").close()
            archive = ZiPDF(exclude={"*.log"})
            archive.add(tmpdir)
            names = [os.path.basename(f) for f in archive.files]
            assert "c.py" in names
            assert "a.log" not in names
            assert "b.log" not in names


# ---------------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------------


class TestReader:
    def test_truncation(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("x" * (_MAX_CONTENT_CHARS + 1000))
            f.flush()
            content = read_file(f.name)
        assert "TRUNCATED" in content
        assert len(content) < _MAX_CONTENT_CHARS + 500
        os.unlink(f.name)

    def test_read_empty_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.flush()
            content = read_file(f.name)
        assert content == ""
        os.unlink(f.name)

    def test_read_file_no_extension(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix="", delete=False) as f:
            f.write("no extension content")
            f.flush()
            content = read_file(f.name)
        assert content == "no extension content"
        os.unlink(f.name)

    def test_custom_handler_overrides_default(self):
        @register(".customext")
        def _custom(path: str) -> str:
            return "CUSTOM"

        with tempfile.NamedTemporaryFile(suffix=".customext", delete=False) as f:
            f.write(b"raw")
            f.flush()
            assert read_file(f.name) == "CUSTOM"
        os.unlink(f.name)
        # Clean up handler
        _HANDLERS.pop(".customext", None)

    def test_register_multiple_extensions(self):
        @register(".ext1", ".ext2")
        def _multi(path: str) -> str:
            return "MULTI"

        with tempfile.NamedTemporaryFile(suffix=".ext1", delete=False) as f:
            f.write(b"raw")
            f.flush()
            assert read_file(f.name) == "MULTI"
        os.unlink(f.name)
        with tempfile.NamedTemporaryFile(suffix=".ext2", delete=False) as f:
            f.write(b"raw")
            f.flush()
            assert read_file(f.name) == "MULTI"
        os.unlink(f.name)
        _HANDLERS.pop(".ext1", None)
        _HANDLERS.pop(".ext2", None)


# ---------------------------------------------------------------------------
# _safe_text
# ---------------------------------------------------------------------------


class TestSafeText:
    def test_em_dash(self):
        assert "--" in _safe_text("hello\u2014world")

    def test_smart_quotes(self):
        result = _safe_text("\u201cHello\u201d")
        assert '"Hello"' == result

    def test_ellipsis(self):
        assert "..." in _safe_text("wait\u2026")

    def test_plain_ascii_unchanged(self):
        assert _safe_text("hello world 123") == "hello world 123"

    def test_non_latin1_replaced(self):
        # Characters not in our substitution table and not in latin-1
        result = _safe_text("\u4e16\u754c")  # Chinese characters
        assert "?" in result  # replaced by errors="replace"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


class TestCLI:
    def test_cli_basic(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = os.path.join(tmpdir, "hello.txt")
            with open(filepath, "w") as f:
                f.write("hello")
            outpath = os.path.join(tmpdir, "out.pdf")
            main([filepath, "-o", outpath])
            assert os.path.exists(outpath)

    def test_cli_no_matching_files_exits(self):
        with pytest.raises(SystemExit) as exc_info:
            main(["/nonexistent/dir/nowhere"])
        assert exc_info.value.code == 1

    def test_cli_exclude_flag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for name in ["keep.py", "skip.log"]:
                open(os.path.join(tmpdir, name), "w").close()
            outpath = os.path.join(tmpdir, "out.pdf")
            main([tmpdir, "--exclude", "*.log", "-o", outpath])
            assert os.path.exists(outpath)

    def test_cli_multiple_paths(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            a = os.path.join(tmpdir, "a.txt")
            b = os.path.join(tmpdir, "b.txt")
            with open(a, "w") as f:
                f.write("aaa")
            with open(b, "w") as f:
                f.write("bbb")
            outpath = os.path.join(tmpdir, "out.pdf")
            main([a, b, "-o", outpath])
            assert os.path.exists(outpath)

    def test_cli_output_default(self, tmp_path, monkeypatch):
        filepath = tmp_path / "test.txt"
        filepath.write_text("content")
        monkeypatch.chdir(tmp_path)
        main([str(filepath)])
        assert (tmp_path / "context.pdf").exists()


# ---------------------------------------------------------------------------
# Nested directory structure
# ---------------------------------------------------------------------------


class TestNestedDirectories:
    def test_recursive_add(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            os.makedirs(os.path.join(tmpdir, "a", "b"))
            with open(os.path.join(tmpdir, "a", "top.py"), "w") as f:
                f.write("top")
            with open(os.path.join(tmpdir, "a", "b", "deep.py"), "w") as f:
                f.write("deep")

            archive = ZiPDF(exclude=[])
            archive.add(tmpdir)
            basenames = [os.path.basename(f) for f in archive.files]
            assert "top.py" in basenames
            assert "deep.py" in basenames

    def test_excluded_dir_prunes_subtree(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            os.makedirs(os.path.join(tmpdir, "node_modules", "pkg"))
            with open(os.path.join(tmpdir, "node_modules", "pkg", "index.js"), "w") as f:
                f.write("module")
            with open(os.path.join(tmpdir, "app.js"), "w") as f:
                f.write("app")

            archive = ZiPDF()  # uses default excludes
            archive.add(tmpdir)
            basenames = [os.path.basename(f) for f in archive.files]
            assert "app.js" in basenames
            assert "index.js" not in basenames

    def test_sorted_output(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for name in ["z.txt", "a.txt", "m.txt"]:
                open(os.path.join(tmpdir, name), "w").close()
            archive = ZiPDF(exclude=[])
            archive.add(tmpdir)
            basenames = [os.path.basename(f) for f in archive.files]
            assert basenames == sorted(basenames)