from explainer.ts_config import find_tsconfig, parse_tsconfig

from .conftest import TS_ALIAS_FIXTURE_ROOT


def test_parse_tsconfig_reads_paths_and_base_url():
    config = parse_tsconfig(TS_ALIAS_FIXTURE_ROOT / "tsconfig.json")
    assert config is not None
    assert config.base_dir == TS_ALIAS_FIXTURE_ROOT.resolve()
    assert config.paths["@/*"] == ["src/*"]
    assert config.paths["@utils"] == ["src/utils/index.ts"]


def test_parse_tsconfig_tolerates_comments_and_trailing_commas():
    # The fixture file itself has a `//` comment and trailing commas after
    # both the last path entry and the closing compilerOptions block --
    # both would make plain json.loads raise.
    config = parse_tsconfig(TS_ALIAS_FIXTURE_ROOT / "tsconfig.json")
    assert config is not None


def test_find_tsconfig_locates_file_among_other_files():
    other_files = [TS_ALIAS_FIXTURE_ROOT / "tsconfig.json"]
    config = find_tsconfig(other_files)
    assert config is not None
    assert "@/*" in config.paths


def test_find_tsconfig_returns_none_when_absent():
    assert find_tsconfig([]) is None


def test_parse_tsconfig_missing_file_returns_none(tmp_path):
    assert parse_tsconfig(tmp_path / "does_not_exist.json") is None
