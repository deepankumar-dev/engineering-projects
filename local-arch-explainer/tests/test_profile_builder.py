from explainer.profile_builder import build_profile

from .conftest import FIXTURE_ROOT, JS_FIXTURE_ROOT


def test_infra_files_listed_in_summary_and_roles():
    profile = build_profile(JS_FIXTURE_ROOT)
    data = profile.as_dict()

    infra = set(data["summary"]["infra_files"])
    assert "Dockerfile" in infra
    assert "docker-compose.yml" in infra

    role_by_path = {r["path"].replace("\\", "/"): r for r in data["roles"]}
    assert role_by_path["Dockerfile"]["role"] == "config"
    assert data["summary"]["role_counts"]["config"] >= 3


def test_python_only_project_has_no_infra_files():
    profile = build_profile(FIXTURE_ROOT)
    data = profile.as_dict()
    assert data["summary"]["infra_files"] == []
