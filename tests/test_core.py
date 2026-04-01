"""Basic tests for ZiPDF."""

import os
import tempfile

from zipdf import ZiPDF
from zipdf.reader import read_file, register


def test_read_text_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("hello world")
        f.flush()
        content = read_file(f.name)
    assert content == "hello world"
    os.unlink(f.name)


def test_read_binary_fallback():
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(bytes(range(256)))
        f.flush()
        content = read_file(f.name)
    assert "[Binary file" in content
    os.unlink(f.name)


def test_register_custom_handler():
    @register(".xyz")
    def _read_xyz(path: str) -> str:
        return "custom handler"

    with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
        f.write(b"data")
        f.flush()
        content = read_file(f.name)
    assert content == "custom handler"
    os.unlink(f.name)


def test_build_pdf():
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create sample files.
        for name, text in [("a.py", "print('a')"), ("b.txt", "hello")]:
            with open(os.path.join(tmpdir, name), "w") as f:
                f.write(text)

        out = os.path.join(tmpdir, "out.pdf")
        ZiPDF(output=out).add(tmpdir).build()

        assert os.path.exists(out)
        assert os.path.getsize(out) > 0


def test_add_chaining():
    archive = ZiPDF()
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
        f.write(b"x")
        f.flush()
        result = archive.add(f.name)
    assert result is archive
    assert len(archive.files) == 1
    os.unlink(f.name)


def test_exclude_patterns():
    with tempfile.TemporaryDirectory() as tmpdir:
        open(os.path.join(tmpdir, "keep.py"), "w").close()
        open(os.path.join(tmpdir, "skip.log"), "w").close()

        archive = ZiPDF(exclude={"*.log"})
        archive.add(tmpdir)

        names = [os.path.basename(f) for f in archive.files]
        assert "keep.py" in names
        assert "skip.log" not in names
