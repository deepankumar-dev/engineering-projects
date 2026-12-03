from explainer.ast_analyzer import analyze_files
from explainer.graph_builder import build_graph
from explainer.js_analyzer import analyze_files as analyze_js_files
from explainer.scanner import scan
from explainer.ts_config import find_tsconfig

from .conftest import FIXTURE_ROOT, JS_FIXTURE_ROOT, TS_ALIAS_FIXTURE_ROOT


def _build():
    scan_result = scan(FIXTURE_ROOT)
    analyses = analyze_files(scan_result.python_files)
    graph = build_graph(FIXTURE_ROOT, analyses)
    return graph


def _key(rel_path: str) -> str:
    return str(FIXTURE_ROOT / rel_path)


def test_main_imports_routes_and_utils():
    graph = _build()
    imports = graph.imports_of(_key("main.py"))
    assert _key("routes/api.py") in imports
    assert _key("utils/helpers.py") in imports


def test_routes_api_imports_models_user():
    graph = _build()
    imports = graph.imports_of(_key("routes/api.py"))
    assert _key("models/user.py") in imports


def test_importers_of_finds_reverse_edge():
    graph = _build()
    importers = graph.importers_of(_key("models/user.py"))
    assert _key("routes/api.py") in importers


def test_external_imports_are_not_resolved_to_project_files():
    graph = _build()
    imports = graph.imports_of(_key("utils/helpers.py"))
    # helpers.py has no internal imports at all
    assert imports == set()


def _build_js():
    scan_result = scan(JS_FIXTURE_ROOT)
    analyses = analyze_js_files(scan_result.js_files)
    graph = build_graph(JS_FIXTURE_ROOT, analyses)
    return graph


def _js_key(rel_path: str) -> str:
    return str(JS_FIXTURE_ROOT / rel_path)


def test_js_index_imports_routes_and_utils():
    graph = _build_js()
    imports = graph.imports_of(_js_key("index.js"))
    assert _js_key("routes/users.js") in imports
    assert _js_key("utils/db.js") in imports


def test_js_relative_import_resolves_across_extensions_and_folders():
    graph = _build_js()
    imports = graph.imports_of(_js_key("routes/users.js"))
    assert _js_key("models/user.js") in imports


def test_js_bare_package_imports_are_not_resolved_to_project_files():
    graph = _build_js()
    imports = graph.imports_of(_js_key("utils/db.js"))
    assert imports == set()


def _build_ts_alias():
    scan_result = scan(TS_ALIAS_FIXTURE_ROOT)
    analyses = analyze_js_files(scan_result.js_files)
    ts_config = find_tsconfig(scan_result.other_files)
    graph = build_graph(TS_ALIAS_FIXTURE_ROOT, analyses, ts_config=ts_config)
    return graph


def _ts_key(rel_path: str) -> str:
    return str(TS_ALIAS_FIXTURE_ROOT / rel_path)


def test_wildcard_alias_import_resolves_to_project_file():
    graph = _build_ts_alias()
    imports = graph.imports_of(_ts_key("src/main.ts"))
    assert _ts_key("src/services/greeter.ts") in imports


def test_exact_alias_import_resolves_to_project_file():
    graph = _build_ts_alias()
    imports = graph.imports_of(_ts_key("src/main.ts"))
    assert _ts_key("src/utils/index.ts") in imports


def test_alias_resolution_without_ts_config_leaves_import_unresolved():
    scan_result = scan(TS_ALIAS_FIXTURE_ROOT)
    analyses = analyze_js_files(scan_result.js_files)
    graph = build_graph(TS_ALIAS_FIXTURE_ROOT, analyses, ts_config=None)
    imports = graph.imports_of(_ts_key("src/main.ts"))
    assert imports == set()
