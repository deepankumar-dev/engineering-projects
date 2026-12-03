from explainer.ast_analyzer import analyze_file

from .conftest import FIXTURE_ROOT


def test_entry_point_detected_via_main_guard():
    analysis = analyze_file(FIXTURE_ROOT / "main.py")
    assert analysis.is_entry_point is True


def test_non_entry_point_file_not_flagged():
    analysis = analyze_file(FIXTURE_ROOT / "utils" / "helpers.py")
    assert analysis.is_entry_point is False


def test_class_bases_and_methods_captured():
    analysis = analyze_file(FIXTURE_ROOT / "models" / "user.py")
    classes_by_name = {c.name: c for c in analysis.classes}

    assert "User" in classes_by_name
    assert classes_by_name["User"].bases == ["Model"]
    assert "save" in classes_by_name["User"].method_names


def test_decorators_captured():
    analysis = analyze_file(FIXTURE_ROOT / "routes" / "api.py")
    func_by_name = {f.name: f for f in analysis.functions}

    assert "handle_request" in func_by_name
    assert func_by_name["handle_request"].decorators == ["route"]


def test_imports_captured():
    analysis = analyze_file(FIXTURE_ROOT / "main.py")
    modules = {imp.module for imp in analysis.imports}
    assert "routes.api" in modules
    assert "utils.helpers" in modules


def test_method_vs_top_level_function_distinguished():
    analysis = analyze_file(FIXTURE_ROOT / "utils" / "client.py")
    func_by_name = {f.name: f for f in analysis.functions}

    assert func_by_name["test_connection"].is_method is True
    assert func_by_name["test_client_can_connect"].is_method is False
    assert func_by_name["__init__"].is_method is True


def test_top_level_functions_excludes_methods():
    analysis = analyze_file(FIXTURE_ROOT / "utils" / "client.py")
    names = {f.name for f in analysis.top_level_functions()}
    assert names == {"test_client_can_connect"}


def test_syntax_error_is_flagged_not_raised(tmp_path):
    broken = tmp_path / "broken.py"
    broken.write_text("def f(:\n    pass")
    analysis = analyze_file(broken)
    assert analysis.has_syntax_error is True
    assert analysis.classes == []
    assert analysis.functions == []


def test_add_url_rule_call_detected_as_route_registration(tmp_path):
    # Flask Blueprints/apps can register routes via a method call instead of
    # a decorator -- no @decorator exists to match against, so this needs
    # its own signal (mirrors Express's `app.get(...)` in js_analyzer.py).
    src = tmp_path / "blueprint.py"
    src.write_text(
        "from flask import Blueprint\n"
        "bp = Blueprint('users', __name__)\n"
        "def list_users():\n"
        "    return []\n"
        "bp.add_url_rule('/users', view_func=list_users)\n"
    )
    analysis = analyze_file(src)
    route_funcs = [f for f in analysis.functions if f.name == "route_registrations"]
    assert route_funcs
    assert "route" in route_funcs[0].decorators


def test_no_route_registration_signal_when_no_such_call(tmp_path):
    src = tmp_path / "plain.py"
    src.write_text("def helper():\n    return 1\n")
    analysis = analyze_file(src)
    assert all(f.name != "route_registrations" for f in analysis.functions)
