from explainer.ast_analyzer import analyze_files
from explainer.graph_builder import build_graph
from explainer.js_analyzer import analyze_files as analyze_js_files
from explainer.role_classifier import classify_files, classify_infra_files
from explainer.scanner import scan

from .conftest import FIXTURE_ROOT, JS_FIXTURE_ROOT


def _classify():
    scan_result = scan(FIXTURE_ROOT)
    analyses = analyze_files(scan_result.python_files)
    graph = build_graph(FIXTURE_ROOT, analyses)
    roles = classify_files(FIXTURE_ROOT, analyses, graph)
    return {r.path.replace("\\", "/"): r for r in roles}


def test_entry_point_confirmed():
    roles = _classify()
    assert roles["main.py"].role == "entry_point"
    assert roles["main.py"].confidence == "confirmed"


def test_model_confirmed_by_base_class():
    roles = _classify()
    assert roles["models/user.py"].role == "model"
    assert roles["models/user.py"].confidence == "confirmed"


def test_route_confirmed_by_decorator():
    roles = _classify()
    assert roles["routes/api.py"].role == "route"
    assert roles["routes/api.py"].confidence == "confirmed"


def test_plain_utility_functions_classified_as_utility():
    roles = _classify()
    assert roles["utils/helpers.py"].role == "utility"


def test_method_named_test_does_not_trigger_test_role():
    # utils/client.py has a `test_connection` *method* and a top-level
    # `test_client_can_connect` function -- only the latter should read as
    # a test file; the method name alone must not trip the heuristic.
    roles = _classify()
    assert roles["utils/client.py"].role == "test"
    assert roles["utils/client.py"].tier2_guess == "test"


def test_misplaced_model_flagged_as_mismatch():
    roles = _classify()
    misplaced = roles["utils/misplaced.py"]
    # Path says utils -> tentatively "utility", but AST shows a Model subclass.
    assert misplaced.role == "model"
    assert misplaced.confidence == "confirmed"
    assert misplaced.mismatch is True
    assert misplaced.tier1_guess == "utility"
    assert misplaced.tier2_guess == "model"


def _classify_js():
    scan_result = scan(JS_FIXTURE_ROOT)
    analyses = analyze_js_files(scan_result.js_files)
    graph = build_graph(JS_FIXTURE_ROOT, analyses)
    roles = classify_files(JS_FIXTURE_ROOT, analyses, graph)
    return {r.path.replace("\\", "/"): r for r in roles}


def test_js_entry_point_confirmed_by_filename():
    roles = _classify_js()
    assert roles["index.js"].role == "entry_point"
    assert roles["index.js"].confidence == "confirmed"


def test_js_model_confirmed_by_extends_base():
    roles = _classify_js()
    assert roles["models/user.js"].role == "model"
    assert roles["models/user.js"].confidence == "confirmed"


def test_js_express_route_confirmed_by_call_pattern():
    roles = _classify_js()
    assert roles["routes/users.js"].role == "route"
    assert roles["routes/users.js"].confidence == "confirmed"
    assert roles["routes/users.js"].mismatch is False


def test_flask_blueprint_add_url_rule_confirmed_as_route(tmp_path):
    (tmp_path / "routes").mkdir()
    (tmp_path / "routes" / "users.py").write_text(
        "from flask import Blueprint\n"
        "bp = Blueprint('users', __name__)\n"
        "def list_users():\n"
        "    return []\n"
        "bp.add_url_rule('/users', view_func=list_users)\n"
    )
    scan_result = scan(tmp_path)
    analyses = analyze_files(scan_result.python_files)
    graph = build_graph(tmp_path, analyses)
    roles = {r.path.replace("\\", "/"): r for r in classify_files(tmp_path, analyses, graph)}

    assert roles["routes/users.py"].role == "route"
    assert roles["routes/users.py"].confidence == "confirmed"
    assert roles["routes/users.py"].mismatch is False


def test_classify_infra_files_all_config_and_confirmed():
    from explainer.scanner import scan
    scan_result = scan(JS_FIXTURE_ROOT)
    roles = classify_infra_files(JS_FIXTURE_ROOT, scan_result.infra_files)
    by_path = {r.path.replace("\\", "/"): r for r in roles}

    assert by_path["Dockerfile"].role == "config"
    assert by_path["Dockerfile"].confidence == "confirmed"
    assert by_path["Dockerfile"].mismatch is False
    assert by_path["docker-compose.yml"].role == "config"
    assert by_path[".env.example"].role == "config"
