import struct
import sys

import pytest

from ffmpeg_helpers import require_ffmpeg
from reelfactory import media
from reelfactory.media import MediaError, VideoSpec, faststart_ok, locate, run, validate_video
from reelfactory.synthetic import write_sine_wav

# ---------- ffmpeg_helpers policy: skip locally, FAIL in CI ----------


def test_missing_ffmpeg_skips_locally():
    def nothing(_name):
        raise MediaError("not installed")

    with pytest.raises(pytest.skip.Exception, match="not installed"):
        require_ffmpeg(nothing, env={})
    with pytest.raises(pytest.skip.Exception):
        require_ffmpeg(nothing, env={"CI": "false"})


@pytest.mark.parametrize("value", ["true", "True", "TRUE"])
def test_missing_ffmpeg_FAILS_when_ci_is_true(value):
    def nothing(_name):
        raise MediaError("not installed")

    with pytest.raises(pytest.fail.Exception, match="CI=true"):
        require_ffmpeg(nothing, env={"CI": value})


def test_found_ffmpeg_is_returned():
    assert require_ffmpeg(lambda name: f"/bin/{name}", env={"CI": "true"}) == ("/bin/ffmpeg", "/bin/ffprobe")


# ---------- locate ----------


def test_locate_honours_the_env_override(monkeypatch):
    monkeypatch.setenv("FFMPEG_BIN", sys.executable)
    assert locate("ffmpeg") == sys.executable


def test_locate_rejects_an_override_that_does_not_exist(monkeypatch, tmp_path):
    monkeypatch.setenv("FFPROBE_BIN", str(tmp_path / "nope.exe"))
    with pytest.raises(MediaError, match="does not exist"):
        locate("ffprobe")


def test_locate_error_tells_you_how_to_install(monkeypatch):
    monkeypatch.delenv("NOSUCHTOOL_BIN", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", "")
    with pytest.raises(MediaError, match="NOSUCHTOOL_BIN"):
        locate("nosuchtool")


# ---------- run: no shell, timeouts, clear errors ----------


def py(code: str, *args: str) -> list[str]:
    return [sys.executable, "-c", code, *args]


def test_run_returns_output():
    assert run(py("print('hello')"), timeout=30).stdout.strip() == "hello"


def test_run_passes_arguments_verbatim_with_no_shell():
    nasty = 'a b; echo pwned && "quoted" $HOME `x` %PATH%'
    out = run(py("import sys; print(sys.argv[1])", nasty), timeout=30).stdout.strip()
    assert out == nasty  # a shell would have split, expanded or executed this


def test_run_failure_carries_the_tail_of_stderr():
    code = "import sys; [sys.stderr.write(f'line {i}\\n') for i in range(40)]; sys.exit(3)"
    with pytest.raises(MediaError, match=r"exit 3") as ei:
        run(py(code), timeout=30)
    assert "line 39" in str(ei.value) and "line 5\n" not in str(ei.value)  # last lines only


def test_run_times_out():
    with pytest.raises(MediaError, match="timed out"):
        run(py("import time; time.sleep(10)"), timeout=0.5)


def test_run_missing_binary():
    with pytest.raises(MediaError, match="could not run"):
        run(["definitely-not-a-real-binary-xyz"], timeout=5)


def test_run_never_waits_on_stdin():
    """ffmpeg hangs forever if it inherits a stdin; run() must hand the child an empty one."""
    assert run(py("import sys; print(repr(sys.stdin.read()))"), timeout=10).stdout.strip() == "''"


# ---------- faststart: parse the MP4 box layout ----------


def box(kind: bytes, payload: bytes = b"\0" * 8) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + kind + payload


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        ([b"ftyp", b"moov", b"mdat"], True),
        ([b"ftyp", b"mdat", b"moov"], False),  # the usual ffmpeg default: moov at the end
        ([b"ftyp", b"mdat"], False),
        ([b"ftyp", b"free", b"moov", b"free", b"mdat"], True),
    ],
)
def test_faststart_detection(tmp_path, layout, expected):
    f = tmp_path / "x.mp4"
    f.write_bytes(b"".join(box(k) for k in layout))
    assert faststart_ok(f) is expected


def test_faststart_handles_64_bit_box_sizes(tmp_path):
    big = struct.pack(">I", 1) + b"mdat" + struct.pack(">Q", 16 + 8) + b"\0" * 8
    f = tmp_path / "x.mp4"
    f.write_bytes(box(b"ftyp") + box(b"moov") + big)
    assert faststart_ok(f)


@pytest.mark.parametrize("junk", [b"", b"nonsense", b"\0\0\0\1mdat", struct.pack(">I", 2) + b"moov"])
def test_faststart_survives_garbage(tmp_path, junk):
    f = tmp_path / "x.mp4"
    f.write_bytes(junk)
    assert faststart_ok(f) is False


# ---------- real ffmpeg: probing and validation ----------


@pytest.fixture(scope="module")
def tools():
    return require_ffmpeg()


def make_clip(
    tools,
    out,
    *,
    size="1080x1920",
    fps=30,
    secs=2.0,
    pix="yuv420p",
    audio=True,
    faststart=True,
    vcodec="libx264",
):
    cmd = [
        tools[0],
        "-y",
        "-nostdin",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size={size}:rate={fps}:duration={secs}",
    ]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={secs}"]
    cmd += ["-c:v", vcodec, "-pix_fmt", pix, "-preset", "ultrafast"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    if faststart:
        cmd += ["-movflags", "+faststart"]
    run(cmd + [out], timeout=120)
    return out


SPEC = VideoSpec(width=1080, height=1920, fps=30, min_sec=1.0, max_sec=10.0, expected_sec=2.0)


def test_a_correct_video_has_no_problems(tools, tmp_path):
    clip = make_clip(tools, tmp_path / "ok.mp4")
    assert validate_video(clip, SPEC, tools[1]) == []
    p = media.probe_video(clip, tools[1])
    assert (p.width, p.height, p.video_codec, p.pix_fmt, p.audio_codec) == (
        1080,
        1920,
        "h264",
        "yuv420p",
        "aac",
    )
    assert (
        p.fps == pytest.approx(30) and p.duration_sec == pytest.approx(2.0, abs=0.15) and p.size_bytes > 1000
    )


@pytest.mark.parametrize(
    ("kwargs", "needle"),
    [
        ({"size": "720x1280"}, "size is 720x1280"),
        ({"fps": 24}, "frame rate"),
        ({"pix": "yuv444p"}, "pixel format"),
        ({"faststart": False}, "faststart"),
        ({"secs": 12.0}, "outside"),
    ],
)
def test_each_way_a_video_can_be_wrong_is_reported(tools, tmp_path, kwargs, needle):
    clip = make_clip(tools, tmp_path / "bad.mp4", **kwargs)
    problems = validate_video(clip, SPEC, tools[1])
    assert any(needle in p for p in problems), problems


def test_a_video_without_audio_is_reported(tools, tmp_path):
    clip = make_clip(tools, tmp_path / "silent.mp4", audio=False)
    assert any("no audio stream" in p for p in validate_video(clip, SPEC, tools[1]))


def test_audio_timeline_mismatch_is_reported(tools, tmp_path):
    clip = make_clip(tools, tmp_path / "ok.mp4")
    spec = VideoSpec(1080, 1920, 30, 1.0, 10.0, expected_sec=3.5)  # the audio plan said 3.5s
    assert any("audio timeline" in p for p in validate_video(clip, spec, tools[1]))


def test_a_file_that_is_not_a_video_is_reported_not_raised(tools, tmp_path):
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video at all")
    assert validate_video(junk, SPEC, tools[1])  # non-empty problem list, no exception


def test_audio_duration_matches_what_was_written(tools, tmp_path):
    wav = tmp_path / "t.wav"
    write_sine_wav(wav, 1.75)
    assert media.audio_duration(wav, tools[1]) == pytest.approx(1.75, abs=0.02)


def test_extract_frame_writes_an_image(tools, tmp_path):
    clip = make_clip(tools, tmp_path / "ok.mp4")
    out = tmp_path / "f.png"
    media.extract_frame(clip, 1.0, out, tools[0])
    assert out.stat().st_size > 1000


def test_sha256_file(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"abc")
    assert media.sha256_file(f) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
