from explainer.scanner import scan

from .conftest import FIXTURE_ROOT, JS_FIXTURE_ROOT


def test_scan_finds_all_python_files():
    result = scan(FIXTURE_ROOT)
    names = {p.relative_to(FIXTURE_ROOT).as_posix() for p in result.python_files}

    assert "main.py" in names
    assert "models/user.py" in names
    assert "routes/api.py" in names
    assert "utils/helpers.py" in names
    assert "utils/misplaced.py" in names


def test_scan_finds_requirements_txt():
    result = scan(FIXTURE_ROOT)
    other_names = {p.name for p in result.other_files}
    assert "requirements.txt" in other_names


def test_scan_rejects_non_directory(tmp_path):
    file_path = tmp_path / "not_a_dir.py"
    file_path.write_text("x = 1")
    import pytest
    with pytest.raises(NotADirectoryError):
        scan(file_path)


def test_scan_finds_all_js_files():
    result = scan(JS_FIXTURE_ROOT)
    names = {p.relative_to(JS_FIXTURE_ROOT).as_posix() for p in result.js_files}

    assert "index.js" in names
    assert "routes/users.js" in names
    assert "models/user.js" in names
    assert "utils/db.js" in names


def test_scan_finds_package_json():
    result = scan(JS_FIXTURE_ROOT)
    other_names = {p.name for p in result.other_files}
    assert "package.json" in other_names


def test_scan_finds_infra_files():
    result = scan(JS_FIXTURE_ROOT)
    infra_names = {p.name for p in result.infra_files}
    assert "Dockerfile" in infra_names
    assert "docker-compose.yml" in infra_names
    assert ".env.example" in infra_names


def test_infra_files_not_mistaken_for_js_or_other_files():
    result = scan(JS_FIXTURE_ROOT)
    js_names = {p.name for p in result.js_files}
    other_names = {p.name for p in result.other_files}
    assert "Dockerfile" not in js_names
    assert "Dockerfile" not in other_names
