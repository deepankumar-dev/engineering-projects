import sys
from pathlib import Path

# Make the `explainer` package importable when running pytest from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "sample_project"
JS_FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "sample_js_project"
TS_ALIAS_FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "sample_ts_alias_project"
