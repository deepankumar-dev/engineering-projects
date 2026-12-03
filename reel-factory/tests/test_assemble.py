"""assemble: timeline maths, the ffmpeg command, and a REAL render checked on decoded frames."""

import re
import wave

import pytest
from PIL import Image

from reelfactory import media
from reelfactory.imaging import region_stddev
from reelfactory.media import VideoSpec, run, sha256_file, validate_video
from reelfactory.models import Job, Status, is_approved
from reelfactory.settings import get_settings
from reelfactory.stages.assemble import (
    RenderError,
    assemble,
    build_command,
    build_filter_graph,
    compute_timeline,
    zoom_filter,
)
from reelfactory.stages.runner import evolve
from reelfactory.store import JobStore
from reelfactory.style import load_style, rgb
from reelfactory.synthetic import build_sample_job

V = get_settings().video
BRAND = load_style().brand


def tl3():
    return compute_timeline(2.6, [5.2, 5.8, 5.4], V.tail_sec)


# ======================= pure: timeline =======================


def test_timeline_maths():
    tl = tl3()
    assert tl.scene_starts == pytest.approx((2.95, 8.5, 14.65))
    # picture 1 stays up through the spoken hook; the others last their own segment
    assert tl.video_secs == pytest.approx((2.95 + 5.55, 6.15, 5.75))
    assert tl.total == pytest.approx(2.95 + 5.55 + 6.15 + 5.75) == pytest.approx(sum(tl.video_secs))


def test_audio_starts_at_t0_with_the_hook():
    assert tl3().scene_starts[0] == pytest.approx(
        2.6 + V.tail_sec
    )  # scene 1 follows the hook, nothing before it


def test_a_timeline_needs_scenes():
    with pytest.raises(ValueError):
        compute_timeline(2.0, [], 0.35)


# ======================= pure: filter graph and command =======================


def test_zoom_filter_upscales_before_zoompan():
    f = zoom_filter(0, 90, V)
    assert f.index("scale=") < f.index("zoompan=")
    assert f"scale={V.frame_size * V.zoom_upscale}:{V.frame_size * V.zoom_upscale}" in f
    assert f"s={V.frame_size}x{V.frame_size}" in f and ":d=90:" in f and f"fps={V.fps}" in f


def test_zoom_alternates_in_and_out():
    zoom_in, zoom_out, again = zoom_filter(0, 90, V), zoom_filter(1, 90, V), zoom_filter(2, 90, V)
    assert "z='1+0.080000*on/90'" in zoom_in
    assert f"z='{V.zoom_max:.6f}-0.080000*on/90'" in zoom_out
    assert zoom_in == again
    static = V.model_copy(update={"zoom_alternate": False})
    assert zoom_filter(1, 90, static) == zoom_in.replace("*on/90", "*on/90")


def test_zoom_never_exceeds_the_configured_maximum():
    for idx in (0, 1):
        expr = re.search(r"z='([^']+)'", zoom_filter(idx, 100, V)).group(1)
        for on in (0, 50, 99, 100):
            z = eval(expr.replace("on", str(on)))  # noqa: S307 - our own arithmetic expression
            assert 1.0 - 1e-9 <= z <= V.zoom_max + 1e-9


def test_filter_graph_wires_every_input():
    g = build_filter_graph(tl3(), V)
    for i in range(3):  # pictures 0..2
        assert f"[{i}:v]" in g and f"[v{i}]" in g
    for idx in (3, 4, 5, 6):  # hook audio then three scene audios
        assert f"[{idx}:a]" in g
    assert "[7:v]" in g  # the branded frame is the last input
    assert "concat=n=3:v=1:a=0" in g and "concat=n=4:v=0:a=1" in g
    assert f"pad={V.width}:{V.height}:{V.frame_x}:{V.frame_y}" in g
    assert "overlay=0:0" in g and "ass=captions.ass:fontsdir=fonts" in g
    up = (
        V.frame_size * V.zoom_upscale
    )  # the picture is upscaled BEFORE zoompan in the real graph, not just in the helper
    assert g.count(f"scale={up}:{up}") == 3 and g.index(f"scale={up}") < g.index("zoompan=")


def test_picture_frame_counts_follow_the_timeline():
    g = build_filter_graph(tl3(), V)
    for secs in tl3().video_secs:
        assert f":d={round(secs * V.fps)}:" in g


def test_audio_normalisation_is_configurable():
    assert "loudnorm" in build_filter_graph(tl3(), V)
    assert "loudnorm" not in build_filter_graph(tl3(), V.model_copy(update={"normalize_audio": False}))


def test_every_audio_segment_gets_its_tail():
    g = build_filter_graph(tl3(), V)
    assert g.count(f"apad=pad_dur={V.tail_sec:.3f}") == 4  # hook + 3 scenes


def test_command_is_a_plain_argument_list_with_relative_paths():
    tl = tl3()
    cmd = build_command(
        "ffmpeg",
        tl,
        V,
        ["images/a.png", "images/b.png", "images/c.png"],
        "audio/hook.wav",
        ["audio/s1.wav", "audio/s2.wav", "audio/s3.wav"],
        "video.tmp.mp4",
    )
    assert all(isinstance(c, str) for c in cmd) and cmd[0] == "ffmpeg"
    for flag in ("-nostdin", "-y"):
        assert flag in cmd
    pairs = dict(zip(cmd, cmd[1:], strict=False))
    assert pairs["-c:v"] == "libx264" and pairs["-pix_fmt"] == "yuv420p" and pairs["-c:a"] == "aac"
    assert pairs["-r"] == str(V.fps) and pairs["-movflags"] == "+faststart"
    assert cmd[-1] == "video.tmp.mp4"
    inputs = [cmd[i + 1] for i, c in enumerate(cmd) if c == "-i"]
    assert inputs == [
        "images/a.png",
        "images/b.png",
        "images/c.png",
        "audio/hook.wav",
        "audio/s1.wav",
        "audio/s2.wav",
        "audio/s3.wav",
        "frame.png",
    ]
    for path in [*inputs, cmd[-1]]:
        assert (
            not path.startswith(("/", "\\")) and ":" not in path
        )  # relative: ffmpeg runs inside the job dir


def test_output_length_is_pinned_to_the_audio_timeline():
    cmd = build_command("ffmpeg", tl3(), V, ["a", "b", "c"], "h", ["x", "y", "z"], "o.mp4")
    assert cmd.count(f"{tl3().total:.3f}") == 2  # the looped frame input and the output


# ======================= preconditions (no ffmpeg needed) =======================


def settings_with(**video):
    s = get_settings()
    return s.model_copy(update={"video": s.video.model_copy(update=video)})


def fresh(tmp_path, hook=1.0, scenes=(1.0, 1.0, 1.0)):
    store = JobStore(tmp_path)
    return store, build_sample_job(store, hook, scenes, side=640)


def run_assemble(store, job, **kw):
    kw.setdefault("settings", get_settings())
    return assemble(
        job,
        store=store,
        style=load_style(),
        ffmpeg=kw.pop("ffmpeg", "x"),
        ffprobe=kw.pop("ffprobe", "y"),
        **kw,
    )


def test_assemble_needs_a_verified_job(tmp_path, job_at):
    store = JobStore(tmp_path)
    with pytest.raises(RuntimeError, match="verified job"):
        run_assemble(store, Job.model_validate(job_at("scripted")))


def test_assemble_says_exactly_what_is_missing(tmp_path, job_at):
    store = JobStore(tmp_path)
    with pytest.raises(
        RenderError, match="missing: scene 1 image, scene 1 audio, scene 2 image, scene 2 audio, hook audio"
    ):
        run_assemble(store, Job.model_validate(job_at("verified")))


def test_a_rendered_job_is_left_alone(job_at):
    job = Job.model_validate(job_at("rendered"))
    assert run_assemble(None, job) is job  # idempotent, no files or binaries touched


def test_a_missing_input_file_is_reported(tmp_path):
    store, job = fresh(tmp_path)
    (store.asset_dir(job.job_id) / job.assets.scenes[1].audio_file).unlink()
    with pytest.raises(RenderError, match="input file is missing: audio/scene_2.wav"):
        run_assemble(store, job)


def test_a_picture_changed_since_generation_is_refused(tmp_path):
    store, job = fresh(tmp_path)
    path = store.asset_dir(job.job_id) / job.assets.scenes[0].image_file
    path.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises(RenderError, match="hash mismatch"):
        run_assemble(store, job)


# ======================= real ffmpeg =======================


def spec_for(job, tl):
    return VideoSpec(V.width, V.height, V.fps, 3.0, V.max_sec, tl.total)


def tl_of(job):
    return compute_timeline(
        job.assets.hook_audio_duration_sec, [s.audio_duration_sec for s in job.assets.scenes], V.tail_sec
    )


def frame_at(video, t, tools, tmp_path, name="f.png"):
    out = tmp_path / name
    media.extract_frame(video, t, out, tools[0])
    with Image.open(out) as im:
        return im.convert("RGB")


def count_near(img, colour, box, tol=70):
    """Pixels inside `box` within `tol` of `colour` (per channel)."""
    crop = img.crop(box)
    r0, g0, b0 = colour
    raw = crop.tobytes()
    pixels = zip(raw[0::3], raw[1::3], raw[2::3], strict=True)
    return sum(1 for r, g, b in pixels if abs(r - r0) < tol and abs(g - g0) < tol and abs(b - b0) < tol)


@pytest.fixture(scope="module")
def video_path(rendered_env):
    root, job = rendered_env
    return root / job.job_id / job.assets.video


def test_the_render_is_a_valid_complete_video(rendered_env, ffmpeg_tools, video_path):
    _root, job = rendered_env
    assert job.status is Status.RENDERED
    assert validate_video(video_path, spec_for(job, tl_of(job)), ffmpeg_tools[1]) == []
    p = job.assets.video_probe
    assert (p.width, p.height, p.video_codec, p.pix_fmt, p.audio_codec) == (
        1080,
        1920,
        "h264",
        "yuv420p",
        "aac",
    )
    assert p.fps == pytest.approx(30)


def test_duration_follows_the_real_audio_timeline(rendered_env):
    _root, job = rendered_env
    assert job.assets.video_probe.duration_sec == pytest.approx(tl_of(job).total, abs=0.1)


def test_the_job_records_the_files_hash_and_a_fresh_unapproved_review(rendered_env, video_path):
    _root, job = rendered_env
    assert job.assets.video_sha256 == sha256_file(video_path)
    assert not is_approved(job) and job.review.approved_video_sha256 == ""


def test_supporting_files_exist_and_no_temp_file_is_left(rendered_env):
    root, job = rendered_env
    adir = root / job.job_id
    for rel in ("captions.ass", "frame.png", "preview.jpg", "video.mp4", f"fonts/{BRAND.font_path.name}"):
        assert (adir / rel).stat().st_size > 0, rel
    assert not (adir / "video.tmp.mp4").exists()
    assert not list(adir.glob("_frame_*"))


def test_the_rendered_job_passes_the_stores_checks(copy_env):
    root, job = copy_env
    store = JobStore(root)
    # the rendered job was never saved by the fixture; saving it must be a legal verified->rendered step
    store.save(Job.model_validate(store.load(job.job_id).model_dump() | {}))
    store.save(job)
    assert store.load(job.job_id) == job


def test_hook_audio_is_audible_from_t0(rendered_env, ffmpeg_tools, video_path, tmp_path):
    wav = tmp_path / "start.wav"
    run(
        [
            ffmpeg_tools[0],
            "-y",
            "-nostdin",
            "-v",
            "error",
            "-i",
            video_path,
            "-t",
            "0.15",
            "-vn",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            wav,
        ],
        timeout=60,
    )
    with wave.open(str(wav)) as w:
        samples = memoryview(w.readframes(w.getnframes())).cast("h")
    assert max(abs(x) for x in samples) > 200  # sound within the first 150 ms, not after a silent lead-in


def test_the_hook_is_on_screen_from_the_start(rendered_env, ffmpeg_tools, video_path, tmp_path):
    zone = (0, V.caption_zone[0], V.width, V.caption_zone[1])
    img = frame_at(video_path, 0.5, ffmpeg_tools, tmp_path)
    assert count_near(img, rgb(BRAND.accent), zone, tol=60) > 300  # big accent-coloured hook text


def test_spoken_captions_show_during_a_scene(rendered_env, ffmpeg_tools, video_path, tmp_path):
    _root, job = rendered_env
    t = job.assets.hook_audio_duration_sec + V.tail_sec + 0.6  # inside scene 1's speech
    zone = (0, V.caption_zone[0] + 80, V.width, V.caption_zone[1])
    img = frame_at(video_path, t, ffmpeg_tools, tmp_path)
    assert count_near(img, rgb(BRAND.text), zone, tol=40) > 300  # white caption text


def test_nothing_is_drawn_in_the_top_or_bottom_safe_zones(rendered_env, ffmpeg_tools, video_path, tmp_path):
    _root, job = rendered_env
    total = job.assets.video_probe.duration_sec
    for k, t in enumerate((0.5, 2.0, total * 0.5, total - 0.5)):
        img = frame_at(video_path, t, ffmpeg_tools, tmp_path, f"s{k}.png")
        for box in ((0, 0, V.width, V.safe_top), (0, V.height - V.safe_bottom, V.width, V.height)):
            assert img.crop(box).convert("L").getextrema()[1] < 90, (t, box)  # only dark background there


def test_the_picture_window_shows_the_moving_picture(rendered_env, ffmpeg_tools, video_path, tmp_path):
    window = (V.frame_x + 20, V.frame_y + 20, V.frame_x + V.frame_size - 20, V.frame_y + V.frame_size - 20)
    a = frame_at(video_path, 0.1, ffmpeg_tools, tmp_path, "a.png")
    b = frame_at(video_path, 2.4, ffmpeg_tools, tmp_path, "b.png")  # same scene-1 picture, later
    assert region_stddev(a, window) > 3 and region_stddev(b, window) > 3
    pa, pb = a.crop(window).convert("L").tobytes(), b.crop(window).convert("L").tobytes()
    diff = sum(abs(p - q) for p, q in zip(pa, pb, strict=True))
    assert diff / ((window[2] - window[0]) * (window[3] - window[1])) > 0.5  # the zoom actually moved pixels


def test_assembling_again_is_a_no_op(rendered_env):
    root, job = rendered_env
    again = assemble(
        job, store=JobStore(root), settings=get_settings(), style=load_style(), ffmpeg="x", ffprobe="y"
    )
    assert again is job


# ---------- failure paths (each does a real render attempt) ----------


def test_a_recorded_audio_length_that_is_wrong_is_caught(tmp_path, ffmpeg_tools):
    store, job = fresh(tmp_path)
    scenes = [s.model_dump() for s in job.assets.scenes]
    scenes[0]["audio_duration_sec"] = 0.4  # the file is really 1.0s
    wrong = evolve(job, assets={**job.assets.model_dump(), "scenes": scenes})
    with pytest.raises(RenderError, match="audio/scene_1.wav is 1.0\\ds but the job recorded 0.40s"):
        run_assemble(
            store, wrong, ffmpeg=ffmpeg_tools[0], ffprobe=ffmpeg_tools[1], settings=settings_with(min_sec=1.0)
        )


@pytest.mark.parametrize(
    ("limits", "needle"),
    [({"min_sec": 20.0}, "allowed 20..45"), ({"max_sec": 2.0, "min_sec": 1.0}, "allowed 1..2")],
)
def test_a_video_outside_the_length_limits_is_refused_before_rendering(
    tmp_path, ffmpeg_tools, limits, needle
):
    store, job = fresh(tmp_path)  # about 5.4s in total
    with pytest.raises(RenderError, match=needle):
        run_assemble(
            store, job, ffmpeg=ffmpeg_tools[0], ffprobe=ffmpeg_tools[1], settings=settings_with(**limits)
        )
    assert not (store.asset_dir(job.job_id) / "video.mp4").exists()


def test_an_undecodable_picture_fails_cleanly_and_leaves_no_video(tmp_path, ffmpeg_tools):
    store, job = fresh(tmp_path)
    adir = store.asset_dir(job.job_id)
    bad = adir / job.assets.scenes[1].image_file
    bad.write_bytes(b"this is not a png")
    scenes = [s.model_dump() for s in job.assets.scenes]
    scenes[1]["image_sha256"] = sha256_file(bad)  # so the tamper check passes and ffmpeg is what fails
    job = evolve(job, assets={**job.assets.model_dump(), "scenes": scenes})
    with pytest.raises(RenderError, match="ffmpeg failed"):
        run_assemble(
            store, job, ffmpeg=ffmpeg_tools[0], ffprobe=ffmpeg_tools[1], settings=settings_with(min_sec=1.0)
        )
    assert not (adir / "video.mp4").exists() and not (adir / "video.tmp.mp4").exists()


def test_a_blank_picture_window_is_caught(tmp_path, ffmpeg_tools):
    store, job = fresh(tmp_path)
    adir = store.asset_dir(job.job_id)
    path = adir / job.assets.scenes[0].image_file
    Image.new("RGB", (640, 640), (90, 90, 90)).save(path)
    scenes = [s.model_dump() for s in job.assets.scenes]
    scenes[0]["image_sha256"] = sha256_file(path)
    job = evolve(job, assets={**job.assets.model_dump(), "scenes": scenes})
    with pytest.raises(RenderError, match="picture window is blank"):
        run_assemble(
            store, job, ffmpeg=ffmpeg_tools[0], ffprobe=ffmpeg_tools[1], settings=settings_with(min_sec=1.0)
        )
    assert not (adir / "video.mp4").exists()  # an invalid file is never left looking finished


def test_a_video_that_fails_validation_is_deleted(tmp_path, ffmpeg_tools, monkeypatch):
    store, job = fresh(tmp_path)
    monkeypatch.setattr(media, "validate_video", lambda *a, **k: ["forced problem"])
    with pytest.raises(RenderError, match="failed validation: forced problem"):
        run_assemble(
            store, job, ffmpeg=ffmpeg_tools[0], ffprobe=ffmpeg_tools[1], settings=settings_with(min_sec=1.0)
        )
    assert not (store.asset_dir(job.job_id) / "video.mp4").exists()


def test_a_re_render_starts_unapproved(tmp_path, ffmpeg_tools):
    store, job = fresh(tmp_path)
    stale = evolve(job, review={})  # a verified job can never carry an approval (it would be stale)
    done = run_assemble(
        store, stale, ffmpeg=ffmpeg_tools[0], ffprobe=ffmpeg_tools[1], settings=settings_with(min_sec=1.0)
    )
    assert done.status is Status.RENDERED and not is_approved(done)


# ======================= zoom jitter =======================


def edge_positions(tools, video, tmp_path, frames=60):
    """Sub-pixel x of a sharp vertical edge in each frame of a zoom clip. A perfectly smooth zoom
    moves it along a straight line; the deviation from that line is the visible shimmer."""
    edge = Image.new("L", (1024, 1024), 0)
    edge.paste(255, (716, 0, 1024, 1024))
    src = tmp_path / "edge.png"
    edge.convert("RGB").save(src)
    out = tmp_path / f"k{video.zoom_upscale}"
    out.mkdir()
    run(
        [
            tools[0],
            "-y",
            "-nostdin",
            "-v",
            "error",
            "-i",
            src,
            "-vf",
            zoom_filter(0, frames, video),
            "-frames:v",
            str(frames),
            out / "f_%03d.png",
        ],
        timeout=300,
    )
    xs = []
    for i in range(1, frames + 1):
        with Image.open(out / f"f_{i:03d}.png") as im:
            row = list(im.convert("L").crop((0, im.height // 2, im.width, im.height // 2 + 1)).tobytes())
        for x in range(1, len(row)):
            if row[x - 1] < 127.5 <= row[x]:
                xs.append(x - 1 + (127.5 - row[x - 1]) / (row[x] - row[x - 1]))
                break
    assert len(xs) == frames
    return xs


def jitter(xs):
    """(95th percentile, max) absolute deviation, in output pixels, from the best straight line."""
    n = len(xs)
    mx, my = (n - 1) / 2, sum(xs) / n
    slope = sum((i - mx) * (x - my) for i, x in enumerate(xs)) / sum((i - mx) ** 2 for i in range(n))
    dev = sorted(abs(x - (my + slope * (i - mx))) for i, x in enumerate(xs))
    return dev[int(0.95 * n)], dev[-1]


def test_the_zoom_is_smooth_at_the_configured_upscale(ffmpeg_tools, tmp_path):
    p95, worst = jitter(edge_positions(ffmpeg_tools, V, tmp_path))
    # the edge moves ~0.25 px per frame; shimmer well under that is invisible
    assert p95 <= 0.2 and worst <= 0.35, (p95, worst)


def test_the_jitter_test_can_actually_detect_jitter(ffmpeg_tools, tmp_path):
    """Control: without the upscale the SAME measurement must fail, or the test above proves nothing."""
    naive = jitter(edge_positions(ffmpeg_tools, V.model_copy(update={"zoom_upscale": 1}), tmp_path))
    smooth = jitter(edge_positions(ffmpeg_tools, V.model_copy(update={"zoom_upscale": 4}), tmp_path))
    assert naive[0] > 0.3 and naive[0] > smooth[0] * 2, (naive, smooth)
