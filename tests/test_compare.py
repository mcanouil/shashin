"""Tests for the pixel comparison of two folders of images."""

from pathlib import Path

from PIL import Image

from shashin.compare import compare_folders, compare_images

SIZE = (100, 100)


def _save(path: Path, changed: int = 0, delta: int = 40, size=SIZE) -> Path:
    """Write a grey image where the first `changed` pixels differ by `delta`."""
    image = Image.new("RGB", size, (100, 100, 100))
    width = size[0]
    for index in range(changed):
        image.putpixel((index % width, index // width), (100 + delta, 100, 100))
    image.save(path)
    return path


def test_identical_images_pass(tmp_path):
    a = _save(tmp_path / "a.png")
    b = _save(tmp_path / "b.png")
    result = compare_images(a, b)
    assert result.same_size
    assert result.differing == 0


def test_different_size_fails(tmp_path):
    a = _save(tmp_path / "a.png")
    b = _save(tmp_path / "b.png", size=(100, 101))
    assert not compare_images(a, b).same_size
    base, cand = tmp_path / "base", tmp_path / "cand"
    base.mkdir()
    cand.mkdir()
    _save(base / "x.png")
    _save(cand / "x.png", size=(100, 101))
    messages = compare_folders(base, cand)
    assert len(messages) == 1
    assert "x.png" in messages[0]
    assert "size" in messages[0]


def test_difference_under_the_share_passes(tmp_path):
    base, cand = tmp_path / "base", tmp_path / "cand"
    base.mkdir()
    cand.mkdir()
    _save(base / "x.png")
    _save(cand / "x.png", changed=40)
    assert compare_images(base / "x.png", cand / "x.png").differing == 0.004
    assert compare_folders(base, cand) == []


def test_difference_over_the_share_fails(tmp_path):
    base, cand = tmp_path / "base", tmp_path / "cand"
    base.mkdir()
    cand.mkdir()
    _save(base / "x.png")
    _save(cand / "x.png", changed=60)
    messages = compare_folders(base, cand)
    assert len(messages) == 1
    assert "x.png" in messages[0]
    assert "0.6%" in messages[0]


def test_change_of_16_does_not_count(tmp_path):
    a = _save(tmp_path / "a.png")
    b = _save(tmp_path / "b.png", changed=10000, delta=16)
    assert compare_images(a, b).differing == 0
    c = _save(tmp_path / "c.png", changed=10000, delta=17)
    assert compare_images(a, c).differing == 1


def test_missing_file_is_reported(tmp_path):
    base, cand = tmp_path / "base", tmp_path / "cand"
    base.mkdir()
    cand.mkdir()
    _save(base / "only-base.png")
    _save(cand / "only-cand.png")
    messages = compare_folders(base, cand)
    assert len(messages) == 2
    assert any("only-base.png" in m and "candidate" in m for m in messages)
    assert any("only-cand.png" in m and "baseline" in m for m in messages)


def test_same_browser_binary_is_named_in_the_message(tmp_path):
    base, cand = tmp_path / "base", tmp_path / "cand"
    base.mkdir()
    cand.mkdir()
    _save(base / "x.png")
    _save(cand / "x.png", changed=600)
    _save(base / "y.png")
    _save(cand / "y.png", size=(50, 50))
    messages = compare_folders(base, cand)
    assert len(messages) == 2
    assert all("CHROME_PATH" in m for m in messages)
