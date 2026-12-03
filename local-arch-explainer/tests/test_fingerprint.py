from explainer.fingerprint import build_fingerprint

from .conftest import FIXTURE_ROOT, JS_FIXTURE_ROOT


def test_declared_dependencies_parsed_from_requirements_txt():
    other_files = [FIXTURE_ROOT / "requirements.txt"]
    fp = build_fingerprint(other_files, observed_top_level_imports=[])

    assert "flask" in fp.declared_dependencies
    assert "requests" in fp.declared_dependencies


def test_known_libraries_mapped_to_category():
    other_files = [FIXTURE_ROOT / "requirements.txt"]
    fp = build_fingerprint(other_files, observed_top_level_imports=[])

    assert fp.libraries.get("flask") == "web framework"
    assert fp.libraries.get("requests") == "HTTP client"


def test_unknown_dependency_not_in_libraries_map():
    other_files: list = []
    fp = build_fingerprint(other_files, observed_top_level_imports=["some_totally_unknown_pkg"])
    assert "some_totally_unknown_pkg" not in fp.libraries


def test_declared_dependencies_parsed_from_package_json():
    other_files = [JS_FIXTURE_ROOT / "package.json"]
    fp = build_fingerprint(other_files, observed_top_level_imports=[])

    assert "express" in fp.declared_dependencies
    assert "mongoose" in fp.declared_dependencies
    assert "jest" in fp.declared_dependencies
    assert fp.libraries.get("express") == "web framework"
