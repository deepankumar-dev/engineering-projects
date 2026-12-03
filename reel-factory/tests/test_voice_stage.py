"""The voice stage and the TTS adapters. Fake engines, fake measuring; one real-ffmpeg test at the end."""

from __future__ import annotations

import subprocess
from functools import partial
from pathlib import Path

import pytest

from media_fakes import FakeTTS, fake_measure, verified_job
from reelfactory import media
from reelfactory.models import Status, resume
from reelfactory.providers.tts import build_tts_providers
from reelfactory.providers.tts.base import TTSError
from reelfactory.providers.tts.edge import EdgeTTSProvider, _load_factory
from reelfactory.providers.tts.piper import PiperProvider
from reelfactory.settings import get_settings
from reelfactory.stages.runner import run_stage
from reelfactory.stages.voice import ClipRejected, Measure, VoiceError, check_clip, default_measure, voice
from reelfactory.store import JobStore
from reelfactory.synthetic import SAMPLE_ID, write_sine_wav

S = get_settings()


@pytest.fixture
def store(tmp_path):
    st = JobStore(tmp_path)
    verified_job(st)
    return st


def run(store, providers, measure=None, **kw):
    fn = partial(
        voice, store=store, settings=kw.pop("settings", S), providers=providers,
        skipped=kw.pop("skipped", []), measure=measure or fake_measure(),
    )  # fmt: skip
    return run_stage(store, SAMPLE_ID, "voice", fn)


def audio_files(store):
    return sorted(p.name for p in (store.asset_dir(SAMPLE_ID) / "audio").glob("aud_*"))


# ---------------- the happy path ----------------


def test_hook_and_every_scene_get_audio_with_measured_lengths_and_the_voice_is_recorded(store):
    tts = FakeTTS("piper", "en_US-test", "CC0 test license")
    job = run(store, [tts])
    assert job.status is Status.VERIFIED
    assert tts.calls[0] == job.script.hook  # the hook is the first thing spoken  # type: ignore[union-attr]
    assert len(tts.calls) == 4 and len(audio_files(store)) == 4
    assert job.assets.hook_audio_file.startswith("audio/aud_") and job.assets.hook_audio_duration_sec > 0
    for sa in job.assets.scenes:
        assert sa.audio_file.endswith(".wav") and sa.audio_duration_sec > 0
    p = job.provenance
    assert (p.tts_provider, p.tts_voice, p.tts_voice_license) == ("piper", "en_US-test", "CC0 test license")


def test_a_second_run_reuses_every_clip(store):
    tts = FakeTTS()
    first = run(store, [tts])
    assert run(store, [tts]) == first and len(tts.calls) == 4


def test_file_names_depend_on_text_and_voice_so_a_new_voice_never_reuses_old_audio(store, tmp_path):
    run(store, [FakeTTS(voice="v1")])
    other = JobStore(tmp_path / "o")
    verified_job(other)
    run(other, [FakeTTS(voice="v2")])
    assert audio_files(store) != audio_files(other)


# ---------------- one voice per video ----------------


def test_a_failure_mid_job_fails_the_stage_and_never_switches_voice(store):
    primary = FakeTTS("primary", fail_on=lambda t: "Instead" in t)  # the second scene's text
    backup = FakeTTS("backup")
    with pytest.raises(TTSError):
        run(store, [primary, backup])
    assert backup.calls == []
    job = store.load(SAMPLE_ID)
    assert job.status is Status.FAILED and job.failed_at_stage is Status.VERIFIED
    assert not list((store.asset_dir(SAMPLE_ID) / "audio").glob("*.partial*"))  # no half-written clip left


def test_resume_reuses_saved_clips_and_only_makes_the_rest(store):
    broken = FakeTTS("primary", fail_on=lambda t: "Instead" in t)
    with pytest.raises(TTSError):
        run(store, [broken])
    store.save(resume(store.load(SAMPLE_ID)))
    healthy = FakeTTS("primary")
    run(store, [healthy])
    assert len(healthy.calls) == 2  # the hook and scene 1 are reused; only scenes 2 and 3 are made


def test_a_fallback_is_allowed_only_for_the_first_clip_then_the_voice_is_pinned(store):
    primary = FakeTTS("primary", fail_on=lambda t: True)
    backup = FakeTTS("backup", voice="bv")
    job = run(store, [primary, backup])
    assert len(backup.calls) == 4 and job.provenance.tts_provider == "backup"
    assert (store.asset_dir(SAMPLE_ID) / "audio" / "PROVIDER").read_text() == "backup|bv"


def test_a_pinned_voice_that_is_unavailable_blocks_the_job(store):
    run(store, [FakeTTS("one")])
    with pytest.raises(VoiceError, match="One voice narrates"):
        run(store, [FakeTTS("two")], skipped=["one: gone"])


def test_every_provider_failing_on_the_first_clip_lists_every_reason(store):
    with pytest.raises(VoiceError) as ei:
        run(store, [FakeTTS("a", fail_on=lambda t: True), FakeTTS("b", fail_on=lambda t: True)])
    assert "a: fake engine failure" in str(ei.value) and "b: fake engine failure" in str(ei.value)


def test_no_provider_explains_why_each_was_left_out(store):
    with pytest.raises(VoiceError, match="piper: no voice configured"):
        run(store, [], skipped=["piper: no voice configured", "edge: disabled in config"])


# ---------------- license ----------------


def test_a_voice_without_a_license_string_is_refused(store):
    with pytest.raises(VoiceError, match="license"):
        run(store, [FakeTTS(license="  ")])


# ---------------- clip checks ----------------


def clip(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "c.wav"
    path.write_bytes(text.encode())
    return path


def test_check_clip_accepts_normal_speech_and_returns_its_length(tmp_path):
    text = "one two three four five"
    assert check_clip(clip(tmp_path, text), text, S.tts, fake_measure(2.5)) == pytest.approx(2.0)


@pytest.mark.parametrize(
    ("measure", "why"),
    [
        (fake_measure(peak_db=-60.0), "silent"),
        (fake_measure(words_per_sec=10.0), "words/s"),  # 10 words/s of speech is garbage
        (fake_measure(words_per_sec=0.05), "words/s|allowed"),  # almost nothing said over a long time
        (Measure(duration=lambda p: 0.05, peak_db=lambda p: -6.0), "allowed"),  # shorter than min_clip_sec
        (Measure(duration=lambda p: 99.0, peak_db=lambda p: -6.0), "allowed"),  # longer than max_clip_sec
    ],
)
def test_check_clip_rejects_silent_garbled_and_wrong_length_clips(tmp_path, measure, why):
    text = "one two three four five six seven eight"
    with pytest.raises(ClipRejected, match=why):
        check_clip(clip(tmp_path, text), text, S.tts, measure)


def test_an_unreadable_clip_is_rejected_not_crashed_on(tmp_path):
    def broken(path: Path) -> float:
        raise media.MediaError("ffprobe failed")

    with pytest.raises(ClipRejected, match="cannot read"):
        check_clip(clip(tmp_path, "a b c"), "a b c", S.tts, Measure(duration=broken, peak_db=lambda p: -6.0))


def test_a_silent_clip_fails_the_stage_and_is_not_kept(store):
    with pytest.raises(ClipRejected, match="silent"):
        run(store, [FakeTTS()], measure=fake_measure(peak_db=-80.0))
    assert audio_files(store) == []


# ---------------- total length is checked BEFORE any picture is requested ----------------


def test_a_narration_that_makes_too_long_a_video_fails_here_not_in_assemble(store):
    with pytest.raises(VoiceError, match="allowed 8..45s"):
        run(store, [FakeTTS()], measure=fake_measure(words_per_sec=0.9))  # slow speech: 40 s+ in total
    assert store.load(SAMPLE_ID).status is Status.FAILED


def test_a_narration_that_is_too_short_also_fails(store):
    tiny = S.model_copy(deep=True)
    tiny.video.min_sec = 30.0
    tiny.video.max_sec = 45.0
    tiny.target_duration_sec = 30.0
    with pytest.raises(VoiceError, match="allowed 30..45s"):
        run(store, [FakeTTS()], settings=tiny)


def test_voice_needs_a_verified_job(tmp_path):
    st = JobStore(tmp_path)
    job = verified_job(st).model_copy(update={"status": Status.SCRIPTED})
    with pytest.raises(RuntimeError, match="verified"):
        voice(job, store=st, settings=S, providers=[], measure=fake_measure())


# ======================= Piper adapter (fake command runner) =======================


def piper_files(tmp_path: Path) -> Path:
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"x")
    Path(str(model) + ".json").write_text("{}")
    return model


def make_piper(tmp_path, run, **kw):
    args = {"model_file": piper_files(tmp_path), "voice": "v", "license": "CC0", "timeout_sec": 5}
    return PiperProvider(**{**args, **kw}, run=run, python="PY")


def test_piper_runs_the_command_line_with_the_text_on_stdin(tmp_path):
    seen = {}

    def runner(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        Path(cmd[cmd.index("--output_file") + 1]).write_bytes(b"RIFF")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    out = tmp_path / "o.wav"
    make_piper(tmp_path, runner).synthesize("Hello\n  there world", out)
    assert seen["cmd"][:3] == ["PY", "-m", "piper"] and "--model" in seen["cmd"]
    assert seen["input"] == "Hello there world\n"  # one utterance, one line
    assert seen["timeout"] == 5 and out.read_bytes() == b"RIFF"


@pytest.mark.parametrize(
    ("proc", "message"),
    [
        (subprocess.CompletedProcess([], 1, "", "No module named piper"), "not installed"),
        (subprocess.CompletedProcess([], 2, "", "boom happened"), "boom happened"),
        (subprocess.CompletedProcess([], 0, "", ""), "no audio"),  # exits 0 but writes nothing
    ],
)
def test_piper_failures_become_readable_errors(tmp_path, proc, message):
    with pytest.raises(TTSError, match=message):
        make_piper(tmp_path, lambda cmd, **kw: proc).synthesize("hello", tmp_path / "o.wav")


def test_piper_timeout_and_missing_python_are_errors(tmp_path):
    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 5)

    def gone(cmd, **kw):
        raise FileNotFoundError("PY")

    with pytest.raises(TTSError, match="timed out"):
        make_piper(tmp_path, slow).synthesize("hello", tmp_path / "o.wav")
    with pytest.raises(TTSError, match="could not start"):
        make_piper(tmp_path, gone).synthesize("hello", tmp_path / "o.wav")


def test_piper_refuses_to_exist_without_license_voice_name_model_or_config(tmp_path):
    ok = {"model_file": piper_files(tmp_path), "voice": "v", "license": "CC0", "timeout_sec": 5}
    with pytest.raises(TTSError, match="license"):
        PiperProvider(**{**ok, "license": ""})
    with pytest.raises(TTSError, match="voice is empty"):
        PiperProvider(**{**ok, "voice": " "})
    with pytest.raises(TTSError, match="not found"):
        PiperProvider(**{**ok, "model_file": tmp_path / "missing.onnx"})
    Path(str(ok["model_file"]) + ".json").unlink()
    with pytest.raises(TTSError, match="config not found"):
        PiperProvider(**ok)


# ======================= edge-tts adapter (fake module; nothing real is imported) =======================


class FakeCommunicate:
    created: list[tuple[tuple, dict]] = []

    def __init__(self, *args, **kwargs):
        FakeCommunicate.created.append((args, kwargs))

    async def save(self, path):
        Path(path).write_bytes(b"ID3")


def test_edge_tts_is_asked_for_word_boundaries_explicitly(tmp_path):
    FakeCommunicate.created.clear()
    p = EdgeTTSProvider(voice="en-US-X", license="svc", rate="+5%", communicate_factory=FakeCommunicate)
    out = tmp_path / "o.mp3"
    p.synthesize("hi there", out)
    args, kwargs = FakeCommunicate.created[0]
    assert (
        args == ("hi there", "en-US-X") and kwargs["boundary"] == "WordBoundary" and kwargs["rate"] == "+5%"
    )
    assert out.read_bytes() == b"ID3" and p.suffix == ".mp3"


def test_edge_tts_errors_are_wrapped_and_a_missing_package_says_how_to_install(tmp_path, monkeypatch):
    class Failing(FakeCommunicate):
        async def save(self, path):
            raise ConnectionError("blocked")

    p = EdgeTTSProvider(voice="v", license="svc", communicate_factory=Failing)
    with pytest.raises(TTSError, match="ConnectionError"):
        p.synthesize("x", tmp_path / "o.mp3")

    def no_module(name):
        raise ImportError(name)

    monkeypatch.setattr("importlib.import_module", no_module)
    with pytest.raises(TTSError, match=r"pip install -e '\.\[edge\]'"):
        _load_factory()


# ======================= building the chain from config =======================


def test_default_config_has_no_voice_and_says_so():
    providers, skipped = build_tts_providers(S)
    assert providers == []
    assert any(x.startswith("piper: no voice configured") for x in skipped)
    assert any(x.startswith("edge: disabled") for x in skipped)  # off by default


def test_the_melotts_slot_is_reserved_and_reported_not_built():
    cfg = S.model_copy(deep=True)
    cfg.tts.providers = ["cloudflare_melotts"]
    providers, skipped = build_tts_providers(cfg)
    assert providers == [] and skipped == ["cloudflare_melotts: reserved slot, not built"]


def test_piper_is_built_from_config_and_unknown_names_are_errors(tmp_path):
    cfg = S.model_copy(deep=True)
    model = piper_files(tmp_path)
    cfg.tts.piper.model_file, cfg.tts.piper.voice, cfg.tts.piper.license = model.name, "vv", "CC0"
    providers, _ = build_tts_providers(cfg, root=tmp_path)
    assert [(p.name, p.voice, p.license) for p in providers] == [("piper", "vv", "CC0")]
    cfg.tts.providers = ["festival"]
    with pytest.raises(TTSError, match="unknown TTS provider"):
        build_tts_providers(cfg, root=tmp_path)


def test_edge_is_built_only_when_enabled():
    cfg = S.model_copy(deep=True)
    cfg.tts.edge.enabled = True
    providers, _ = build_tts_providers(cfg)
    assert [p.name for p in providers] == ["edge-tts"]


# ======================= real ffmpeg: the measuring really works =======================


def test_real_measuring_catches_silence_and_reports_true_lengths(tmp_path, ffmpeg_tools):
    ffmpeg, ffprobe = ffmpeg_tools
    measure = default_measure(ffmpeg, ffprobe)
    speech_like = tmp_path / "tone.wav"
    write_sine_wav(speech_like, 2.0)
    text = "one two three four five"  # 5 words in 2 s = 2.5 words/s
    assert check_clip(speech_like, text, S.tts, measure) == pytest.approx(2.0, abs=0.05)

    silent = tmp_path / "silent.wav"
    write_sine_wav(silent, 2.0, amp=0.0)
    with pytest.raises(ClipRejected, match="silent"):
        check_clip(silent, text, S.tts, measure)
