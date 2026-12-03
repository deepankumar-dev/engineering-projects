"""approve / regen-scene / sample, and the store + synthetic-asset support they rely on."""

import wave

import pytest

from reelfactory import cli, media
from reelfactory.models import Status, is_approved
from reelfactory.stages.assemble import RenderError, assemble
from reelfactory.stages.runner import evolve
from reelfactory.store import JobStore
from reelfactory.style import load_style
from reelfactory.synthetic import SAMPLE_ID, build_sample_job, gradient_image, write_sine_wav


def main(root, *argv):
    return cli.main(["--jobs-dir", str(root), *argv])


# ======================= approve =======================


def test_approve_binds_this_video_and_this_content(copy_env, capsys):
    root, job = copy_env
    store = JobStore(root)
    store.save(job)  # the fixture's job was never saved
    assert main(root, "approve", "--job", job.job_id) == 0
    approved = store.load(job.job_id)
    assert is_approved(approved)
    assert (
        approved.review.approved_video_sha256
        == approved.assets.video_sha256
        == media.sha256_file(store.asset_path(job.job_id, approved.assets.video))
    )
    assert approved.review.approved_content_sha256 == approved.checks.content_sha256
    assert approved.review.approved_at is not None
    out = capsys.readouterr().out
    assert "approved" in out and "video.mp4" in out and "voids this approval" in out


def test_approve_refuses_a_job_that_is_not_rendered(tmp_path, capsys):
    store = JobStore(tmp_path)
    build_sample_job(store, 1.0, (1.0, 1.0, 1.0), side=640)  # verified, not rendered
    assert main(tmp_path, "approve", "--job", SAMPLE_ID) == 1
    assert "only a rendered job" in capsys.readouterr().err
    assert not is_approved(store.load(SAMPLE_ID))


def test_approve_refuses_a_video_that_changed_since_rendering(copy_env, capsys):
    root, job = copy_env
    store = JobStore(root)
    store.save(job)
    video = store.asset_path(job.job_id, job.assets.video)
    video.write_bytes(video.read_bytes() + b"x")  # someone touched the file
    assert main(root, "approve", "--job", job.job_id) == 1
    assert "changed since it was rendered" in capsys.readouterr().err
    assert not is_approved(store.load(job.job_id))


def test_approving_twice_is_harmless(copy_env):
    root, job = copy_env
    JobStore(root).save(job)
    assert main(root, "approve", "--job", job.job_id) == 0
    assert main(root, "approve", "--job", job.job_id) == 0
    assert is_approved(JobStore(root).load(job.job_id))


def test_approve_unknown_job(tmp_path, capsys):
    assert main(tmp_path, "approve", "--job", "2026-01-01-001") == 1
    assert "JobNotFound" in capsys.readouterr().err


# ======================= re-render invalidates approval =======================


def test_regen_scene_voids_the_approval_and_returns_to_verified(copy_env, capsys):
    root, job = copy_env
    store = JobStore(root)
    store.save(job)
    main(root, "approve", "--job", job.job_id)
    assert is_approved(store.load(job.job_id))

    assert main(root, "regen-scene", "--job", job.job_id, "--scene", "2") == 0
    after = store.load(job.job_id)
    assert after.status is Status.VERIFIED
    assert not is_approved(after) and after.review.approved_video_sha256 == ""
    assert after.assets.scenes == [] and after.assets.video == ""
    assert after.image_variants == {2: 1}
    assert "scene 2 will get a new picture" in capsys.readouterr().out


def test_regen_scene_counts_up(copy_env):
    root, job = copy_env
    JobStore(root).save(job)
    for expected in (1, 2, 3):
        assert main(root, "regen-scene", "--job", job.job_id, "--scene", "1") == 0
        assert JobStore(root).load(job.job_id).image_variants == {1: expected}


def test_regen_scene_unknown_scene(copy_env, capsys):
    root, job = copy_env
    JobStore(root).save(job)
    assert main(root, "regen-scene", "--job", job.job_id, "--scene", "9") == 1
    assert "scene 9 does not exist" in capsys.readouterr().err
    assert JobStore(root).load(job.job_id).status is Status.RENDERED  # untouched


def test_regen_scene_refuses_a_job_that_cannot_be_rerendered(tmp_path, capsys, job_at):
    store = JobStore(tmp_path)
    from reelfactory.models import Job

    store.save(Job.model_validate(job_at("scripted")))
    assert main(tmp_path, "regen-scene", "--job", "2026-10-14-001", "--scene", "1") == 1
    assert "only verified or rendered" in capsys.readouterr().err


def test_a_fresh_render_after_approval_starts_unapproved(copy_env, ffmpeg_tools, render_settings):
    """Full loop: render, approve, regenerate (images/voice would refill assets), render again."""
    root, job = copy_env
    store = JobStore(root)
    store.save(job)
    main(root, "approve", "--job", job.job_id)
    approved = store.load(job.job_id)
    assert is_approved(approved)

    main(root, "regen-scene", "--job", job.job_id, "--scene", "1")
    back = store.load(job.job_id)
    # stand-in for the images + voice stages: restore the per-scene files they would have produced
    refilled = evolve(
        back,
        assets={
            k: v
            for k, v in approved.assets.model_dump().items()
            if k in ("scenes", "hook_audio_file", "hook_audio_duration_sec")
        },
    )
    store.save(refilled)
    done = assemble(
        store.load(job.job_id),
        store=store,
        settings=render_settings,
        style=load_style(),
        ffmpeg=ffmpeg_tools[0],
        ffprobe=ffmpeg_tools[1],
    )
    store.save(done)
    final = store.load(job.job_id)
    assert final.status is Status.RENDERED and not is_approved(final)  # must be approved again
    assert final.review.approved_video_sha256 == ""


# ======================= the CLI wiring =======================


def test_stage_order_is_voice_then_images_then_assemble_and_run_stops_at_a_missing_voice(
    tmp_path, capsys, monkeypatch
):
    # voice is free and checks the video length, so it runs BEFORE images (no image quota for a bad script)
    assert [name for name, _ in cli.STAGES][-3:] == ["voice", "images", "assemble"]
    store = JobStore(tmp_path)
    build_sample_job(store, 1.0, (1.0, 1.0, 1.0), side=640)
    job = store.load(SAMPLE_ID)
    store.save(evolve(job, assets={}))  # as if images/voice never ran (verified -> verified is legal)
    monkeypatch.setattr(cli, "build_providers", lambda settings: [])
    monkeypatch.setattr(cli, "http_fetcher", lambda timeout: None)
    assert main(tmp_path, "run", "--job", SAMPLE_ID, "--through", "rendered") == 1
    err = capsys.readouterr().err
    assert "VoiceError" in err and "no narration provider is available" in err
    assert store.load(SAMPLE_ID).status is Status.FAILED


# ======================= store: per-job asset directory =======================


def test_asset_dir_is_created_per_job_and_not_listed_as_a_job(tmp_path):
    store = JobStore(tmp_path)
    d = store.asset_dir("2026-10-14-001")
    assert d.is_dir() and d.name == "2026-10-14-001" and d.parent == tmp_path
    assert store.list_ids() == []


@pytest.mark.parametrize("bad", ["../x", "a/b", "a\\b", "", "..", "x.y"])
def test_asset_dir_rejects_unsafe_job_ids(tmp_path, bad):
    with pytest.raises(ValueError):
        JobStore(tmp_path).asset_dir(bad)


def test_asset_path_stays_inside_the_job_directory(tmp_path):
    store = JobStore(tmp_path)
    ok = store.asset_path("2026-10-14-001", "images/a.png")
    assert ok == (tmp_path / "2026-10-14-001" / "images" / "a.png").resolve()
    for escape in ["../other/a.png", "../../etc/passwd", "images/../../x"]:
        with pytest.raises(ValueError, match="escapes"):
            store.asset_path("2026-10-14-001", escape)


# ======================= synthetic assets =======================


def test_sample_job_is_complete_verified_and_ready_for_assemble(tmp_path):
    store = JobStore(tmp_path)
    job = build_sample_job(store, 1.0, (1.0, 1.5, 2.0), side=640)
    assert job.status is Status.VERIFIED and store.load(SAMPLE_ID) == job
    adir = store.asset_dir(SAMPLE_ID)
    assert [s.audio_duration_sec for s in job.assets.scenes] == [1.0, 1.5, 2.0]
    for rel in [
        job.assets.hook_audio_file,
        *[s.image_file for s in job.assets.scenes],
        *[s.audio_file for s in job.assets.scenes],
    ]:
        assert (adir / rel).is_file()
    for s in job.assets.scenes:
        assert media.sha256_file(adir / s.image_file) == s.image_sha256  # recorded hash matches the file


def test_sine_wav_has_exactly_the_requested_length_and_no_clipping(tmp_path):
    f = tmp_path / "t.wav"
    write_sine_wav(f, 1.25, rate=48000)
    with wave.open(str(f)) as w:
        assert w.getnframes() == round(1.25 * 48000) and w.getframerate() == 48000 and w.getnchannels() == 1
        samples = memoryview(w.readframes(w.getnframes())).cast("h")
    assert 0 < max(abs(x) for x in samples) < 32767
    assert abs(samples[0]) < 50 and abs(samples[-1]) < 50  # faded in and out: no clicks


def test_gradient_picture_is_square_and_busy():
    img = gradient_image(512, (200, 80, 60), (30, 120, 140), "x")
    assert img.size == (512, 512)
    import io

    from reelfactory.imaging import validate_image

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    validate_image(buf.getvalue())  # passes the same checks real generated images must pass


def test_render_error_type_is_what_the_cli_reports():
    assert issubclass(RenderError, Exception)
