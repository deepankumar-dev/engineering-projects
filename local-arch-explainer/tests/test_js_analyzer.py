from explainer.js_analyzer import analyze_file

from .conftest import JS_FIXTURE_ROOT, TS_ALIAS_FIXTURE_ROOT


def test_entry_point_detected_by_filename_and_listen_call():
    result = analyze_file(JS_FIXTURE_ROOT / "index.js")
    assert result.is_entry_point


def test_require_imports_collected_as_relative_and_bare():
    result = analyze_file(JS_FIXTURE_ROOT / "index.js")
    specifiers = {imp.module for imp in result.imports}
    assert "express" in specifiers
    assert "./routes/users" in specifiers
    assert "./utils/db" in specifiers

    relative = {imp.module for imp in result.imports if imp.is_relative}
    assert "./routes/users" in relative
    bare = {imp.module for imp in result.imports if not imp.is_relative}
    assert "express" in bare


def test_class_with_extends_and_methods():
    result = analyze_file(JS_FIXTURE_ROOT / "models" / "user.js")
    assert len(result.classes) == 1
    cls = result.classes[0]
    assert cls.name == "User"
    assert cls.bases == ["mongoose.Model"]
    assert set(cls.method_names) == {"findAll", "toJSON"}

    methods = [f for f in result.functions if f.is_method]
    assert {m.name for m in methods} == {"findAll", "toJSON"}


def test_top_level_and_arrow_functions_collected():
    result = analyze_file(JS_FIXTURE_ROOT / "utils" / "db.js")
    names = {f.name for f in result.functions}
    assert "connectDb" in names
    assert "disconnect" in names
    assert all(not f.is_method for f in result.functions)


def test_express_route_calls_detected():
    result = analyze_file(JS_FIXTURE_ROOT / "routes" / "users.js")
    route_funcs = [f for f in result.functions if f.name == "route_registrations"]
    assert route_funcs
    assert "get" in route_funcs[0].decorators


def test_barrel_index_file_not_flagged_entry_point():
    # utils/index.ts only re-exports a helper -- it's a barrel file, not a
    # runnable entry point, even though its filename is "index".
    result = analyze_file(TS_ALIAS_FIXTURE_ROOT / "src" / "utils" / "index.ts")
    assert not result.is_entry_point


def test_at_slash_alias_specifier_kept_intact(tmp_path):
    # '@/services/greeter' is a tsconfig baseUrl-relative alias, not a scoped
    # npm package -- it must not get truncated to '@/services' the way a
    # real scoped package '@scope/pkg/sub' truncates to '@scope/pkg'.
    src = tmp_path / "main.ts"
    src.write_text('import { greet } from "@/services/greeter";\n', encoding="utf-8")
    result = analyze_file(src)
    modules = {imp.module for imp in result.imports}
    assert "@/services/greeter" in modules


def test_scoped_package_import_still_truncated_to_package_root(tmp_path):
    src = tmp_path / "main.ts"
    src.write_text('import { Foo } from "@scope/pkg/sub";\n', encoding="utf-8")
    result = analyze_file(src)
    modules = {imp.module for imp in result.imports}
    assert "@scope/pkg" in modules


def test_syntax_unreadable_file_flagged(tmp_path):
    from pathlib import Path
    missing = tmp_path / "does_not_exist.js"
    result = analyze_file(missing)
    assert result.has_syntax_error
