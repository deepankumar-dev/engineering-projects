"""Slice B rules: image validation, style suffix, prompt cap in write_script, quota and resume, manifest."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image

import reelfactory.assets_manifest as am
from helpers import FakeLLM, script_json
from media_fakes import jpeg_bytes, png_bytes
from reelfactory import cli
from reelfactory.blocklist import blocked_terms_for, find_blocked
from reelfactory.grounding import image_prompt_problem
from reelfactory.imageprompt import compose_prompt, max_scene_prompt_chars, variant_hint
from reelfactory.imaging import ImageRejected, normalize_image, validate_image
from reelfactory.models import Job, Provenance, StageError, rerender
from reelfactory.settings import get_settings
from reelfactory.stages.runner import evolve, mark_failed
from reelfactory.store import JobStore
from reelfactory.style import load_style
from reelfactory.synthetic import SAMPLE_ID, build_sample_job

S = get_settings()
STYLE = load_style()

# ======================= image validation: bytes are sniffed, not trusted =======================


def encode(img: Image.Image, fmt: str, **kw) -> bytes:
    out = io.BytesIO()
    img.save(out, format=fmt, **kw)
    return out.getvalue()


def test_a_jpeg_and_a_webp_are_accepted_and_come_out_as_png():
    for data in (jpeg_bytes(), encode(Image.open(io.BytesIO(png_bytes())), "WEBP")):
        out = normalize_image(data)
        assert out[:8] == b"\x89PNG\r\n\x1a\n" and Image.open(io.BytesIO(out)).format == "PNG"


def test_the_format_comes_from_the_bytes_not_from_a_name_or_content_type():
    # a PNG is a PNG whatever anyone calls it; there is no filename or header to lie with
    assert Image.open(io.BytesIO(normalize_image(png_bytes()))).format == "PNG"


@pytest.mark.parametrize(
    "junk",
    [
        b"",
        b"<html><body>429 Too Many Requests</body></html>",
        b'{"error": "rate limited"}',
        b"GIF89a" + b"\x00" * 50,  # looks like a GIF header, is not decodable
        png_bytes()[:200],  # truncated PNG
        b"<svg xmlns='http://www.w3.org/2000/svg' width='1000' height='1000'></svg>",
    ],
)
def test_non_images_and_broken_images_are_rejected(junk):
    with pytest.raises(ImageRejected):
        normalize_image(junk)


def test_a_real_gif_and_an_animated_image_are_rejected_by_type():
    frames = [Image.new("RGB", (600, 600), (i * 40, 80, 120)) for i in range(3)]
    with pytest.raises(ImageRejected, match="GIF|accepted image type"):
        normalize_image(encode(frames[0], "GIF", save_all=True, append_images=frames[1:]))
    with pytest.raises(ImageRejected, match="animated|accepted"):
        normalize_image(encode(frames[0], "WEBP", save_all=True, append_images=frames[1:]))


def test_a_huge_claimed_canvas_is_refused_before_it_is_decoded():
    big = Image.new("L", (5000, 5000), 128)  # 25 megapixels of flat grey: tiny file, big canvas
    with pytest.raises(ImageRejected, match="refusing to decode"):
        validate_image(encode(big, "PNG"))


def test_too_small_and_blank_pictures_are_rejected():
    with pytest.raises(ImageRejected, match="smaller than"):
        normalize_image(encode(Image.new("RGB", (200, 200), (10, 200, 30)), "PNG"))
    with pytest.raises(ImageRejected, match="blank"):
        normalize_image(encode(Image.new("RGB", (800, 800), (10, 200, 30)), "PNG"))


def test_metadata_does_not_survive_the_re_encode():
    img = Image.open(io.BytesIO(png_bytes())).convert("RGB")
    exif = Image.Exif()
    exif[0x010E] = "secret description"
    tagged = encode(img, "JPEG", exif=exif)
    assert b"secret description" in tagged
    assert b"secret description" not in normalize_image(tagged)


# ======================= the style suffix and the prompt composer =======================


def test_the_style_suffix_is_lowercase_and_passes_the_same_rules_as_scene_prompts():
    suffix = STYLE.image_style_suffix
    assert suffix == suffix.lower()
    assert image_prompt_problem(suffix, S.verify.allowed_capitalized) is None
    assert find_blocked(suffix, blocked_terms_for(S)) == []


def test_a_capitalized_suffix_is_rejected_when_the_style_is_loaded():
    from reelfactory.style import Style

    data = STYLE.model_dump()
    data["image_style_suffix"] = "in the style of Studio Ghibli"
    with pytest.raises(ValueError, match="lowercase"):
        Style.model_validate(data)


def test_variants_use_different_hints_in_turn_and_variant_zero_has_none():
    hints = ["h1", "h2"]
    assert variant_hint(0, hints) == "" and variant_hint(1, hints) == "h1"
    assert variant_hint(2, hints) == "h2" and variant_hint(3, hints) == "h1"
    assert compose_prompt("a bowl.", "flat", 0, hints) == "a bowl, flat"
    assert compose_prompt("a bowl", "flat", 2, hints) == "a bowl, flat, h2"


def test_the_longest_possible_final_prompt_fits_the_limit_by_construction():
    hints, suffix = S.images.variant_hints, STYLE.image_style_suffix
    cap = max_scene_prompt_chars(S.images.max_prompt_chars, suffix, hints)
    prompt = "a" * cap
    longest = max(len(compose_prompt(prompt, suffix, v, hints)) for v in range(len(hints) + 1))
    assert longest <= S.images.max_prompt_chars


# ======================= write_script: the cap becomes retry feedback =======================


def test_an_overlong_image_prompt_is_fixed_by_retry_not_by_failing_later(tmp_path):
    from functools import partial

    from reelfactory.stages.runner import run_stage
    from reelfactory.stages.write_script import write_script
    from test_stages import ID, fact_json, research_fn  # the same fixtures the other write_script tests use

    store = JobStore(tmp_path)
    job = Job.model_validate(
        {"job_id": ID, "topic": {"title": "Test", "source_url": "https://en.wikipedia.org/wiki/Test"}}
    )
    store.save(job)
    run_stage(store, ID, "research", research_fn(store, FakeLLM([fact_json(6)])))
    cap = max_scene_prompt_chars(S.images.max_prompt_chars, STYLE.image_style_suffix, S.images.variant_hints)
    llm = FakeLLM([script_json(image_prompt="a " + "word " * (cap // 4)), script_json()])
    done = run_stage(
        store, ID, "write_script", partial(write_script, providers=[llm], settings=S, style=STYLE)
    )
    assert done.script is not None
    assert f"at most {cap}" in llm.prompts[1]  # the retry feedback says the limit
    assert f"under {cap} characters" in llm.prompts[0]  # and so does the first prompt


# ======================= quota failures: retry_after, no attempt used, resume waits =======================


class FakeQuota(Exception):
    free_retry = True

    def __init__(self, retry_after: datetime) -> None:
        super().__init__("quota")
        self.retry_after = retry_after


def test_mark_failed_records_retry_after_and_does_not_use_an_attempt_when_free(tmp_path):
    job = build_sample_job(JobStore(tmp_path), 1.0, (1.0, 1.0, 1.0), side=640)
    when = datetime(2026, 10, 15, tzinfo=UTC)
    failed = mark_failed(job, "images", FakeQuota(when))
    assert failed.errors[-1].retry_after == when and failed.attempts == {"images": 0}
    ordinary = mark_failed(job, "images", RuntimeError("x"))
    assert ordinary.errors[-1].retry_after is None and ordinary.attempts == {"images": 1}


def failed_job_in(tmp_path, retry_after):
    store = JobStore(tmp_path)
    job = build_sample_job(store, 1.0, (1.0, 1.0, 1.0), side=640)
    job = evolve(job, assets={})
    store.save(job)
    store.save(mark_failed(job, "images", FakeQuota(retry_after)))
    return store


def test_resume_is_refused_before_the_quota_resets_unless_forced(tmp_path, capsys):
    store = failed_job_in(tmp_path, datetime.now(UTC) + timedelta(hours=5))
    assert cli.main(["--jobs-dir", str(tmp_path), "resume", "--job", SAMPLE_ID]) == 1
    assert "daily quota" in capsys.readouterr().err
    assert store.load(SAMPLE_ID).status.value == "failed"
    assert cli.main(["--jobs-dir", str(tmp_path), "resume", "--job", SAMPLE_ID, "--force"]) == 0
    assert store.load(SAMPLE_ID).status.value == "verified"


def test_resume_works_once_the_reset_time_has_passed(tmp_path):
    store = failed_job_in(tmp_path, datetime.now(UTC) - timedelta(minutes=1))
    assert cli.main(["--jobs-dir", str(tmp_path), "resume", "--job", SAMPLE_ID]) == 0
    assert store.load(SAMPLE_ID).status.value == "verified"


def test_a_stage_error_without_retry_after_is_unchanged():
    assert StageError(stage="x", message="y").retry_after is None


# ======================= provenance and regen =======================


def test_rerender_clears_the_voice_fields_too(tmp_path):
    store = JobStore(tmp_path)
    job = build_sample_job(store, 1.0, (1.0, 1.0, 1.0), side=640)
    job = evolve(job, provenance={**job.provenance.model_dump(), "tts_voice": "v", "tts_voice_license": "l"})
    cleared = rerender(job, scene=1)
    assert cleared.provenance.tts_voice == "" and cleared.provenance.tts_voice_license == ""
    assert Provenance().tts_voice == ""


# ======================= CLI wiring =======================


def test_the_run_command_accepts_voice_and_images_as_stopping_points():
    names = [t for _, t in cli.STAGES]
    assert names == ["researched", "scripted", "verified", "voice", "images", "rendered"]


# ======================= asset manifest =======================


def project(tmp_path):
    (tmp_path / "assets" / "fonts").mkdir(parents=True)
    (tmp_path / "assets" / "fonts" / "F.ttf").write_bytes(b"font-bytes")
    (tmp_path / "assets" / "fonts" / "OFL.txt").write_text("license text")
    return tmp_path


def test_the_real_project_manifest_matches_the_real_files():
    assert am.check_manifest() == []


def test_add_then_check_passes_and_tampering_is_caught(tmp_path):
    root = project(tmp_path)
    am.add_entry(root / "assets/fonts/F.ttf", source="test", license_file="assets/fonts/OFL.txt", root=root)
    assert am.check_manifest(root) == []
    (root / "assets/fonts/F.ttf").write_bytes(b"swapped")
    assert any("SHA-256 does not match" in p for p in am.check_manifest(root))


def test_an_unlisted_font_or_voice_is_a_problem(tmp_path):
    root = project(tmp_path)
    am.add_entry(root / "assets/fonts/F.ttf", source="test", license_file="assets/fonts/OFL.txt", root=root)
    (root / "assets/fonts/Other.ttf").write_bytes(b"x")
    (root / "assets/voices").mkdir()
    (root / "assets/voices/v.onnx").write_bytes(b"x")
    problems = am.check_manifest(root)
    assert any("Other.ttf: not in the manifest" in p for p in problems)
    assert any("v.onnx: not in the manifest" in p for p in problems)


def test_a_missing_required_file_or_license_is_a_problem_but_an_optional_voice_may_be_absent(tmp_path):
    root = project(tmp_path)
    am.add_entry(root / "assets/fonts/F.ttf", source="t", license_file="assets/fonts/OFL.txt", root=root)
    (root / "assets/voices").mkdir()
    voice = root / "assets/voices/v.onnx"
    voice.write_bytes(b"x")
    am.add_entry(voice, source="t", license_note="CC0", required=False, root=root)
    voice.unlink()
    assert am.check_manifest(root) == []  # optional + absent is fine
    (root / "assets/fonts/OFL.txt").unlink()
    (root / "assets/fonts/F.ttf").unlink()
    problems = am.check_manifest(root)
    assert any("F.ttf: listed in the manifest but missing" in p for p in problems)


def test_add_entry_requires_a_license(tmp_path):
    root = project(tmp_path)
    with pytest.raises(ValueError, match="license"):
        am.add_entry(root / "assets/fonts/F.ttf", source="t", root=root)
    with pytest.raises(FileNotFoundError):
        am.add_entry(root / "assets/fonts/F.ttf", source="t", license_file="assets/nope.txt", root=root)


def test_the_assets_command_reports_ok(capsys):
    assert cli.main(["assets", "check"]) == 0
    assert "assets: OK" in capsys.readouterr().out
    assert json.loads(am.MANIFEST_PATH.read_text(encoding="utf-8"))["assets"][0]["sha256"]
