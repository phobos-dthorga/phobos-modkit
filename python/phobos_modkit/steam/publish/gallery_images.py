"""Gallery copies, never originals. FFmpeg is optional until a picture needs converting."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile

from ... import paths
from ...files import sha256
from .project import PublishError

# Valve says under 1 MB. Decimal MB is the conservative interpretation; equality is refused.
MAX_BYTES = 1_000_000
FFMPEG = ("ffmpegPath", "PHOBOS_FFMPEG")


def image_kind(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    return None


def prepare(source, folder, ffmpeg=None, environ=None, settings_file=None, run=subprocess.run):
    source, folder = Path(source).resolve(), Path(folder).resolve()
    original = source.read_bytes()
    if not original:
        raise PublishError("The picture is empty.")
    kind = image_kind(original)
    folder.mkdir(parents=True, exist_ok=True)
    converted = len(original) >= MAX_BYTES or kind is None
    result = original
    if converted:
        program = paths.resolve(*FFMPEG, shutil.which("ffmpeg"), ffmpeg, environ, settings_file)
        if program is None or not program.is_file():
            raise PublishError("This picture needs FFmpeg to make a smaller JPEG copy. Install FFmpeg "
                               "(https://ffmpeg.org, LGPL/GPL depending on its build), then set ffmpegPath.")
        # Private scratch beside the result, outside the repository; ffmpeg never writes the source.
        with tempfile.TemporaryDirectory(dir=folder) as scratch:
            target = Path(scratch) / "picture.jpg"
            for edge, quality in ((3840, 3), (2560, 4), (1920, 5), (1600, 6), (1280, 7), (960, 8), (640, 10)):
                done = run([str(program), "-nostdin", "-v", "error", "-y", "-i", str(source),
                            "-frames:v", "1", "-vf", f"scale=w='min({edge},iw)':h='min({edge},ih)':"
                            "force_original_aspect_ratio=decrease", "-q:v", str(quality), str(target)],
                           capture_output=True, timeout=60)
                if done.returncode or not target.is_file():
                    raise PublishError("FFmpeg could not read this picture and make its gallery copy.")
                result = target.read_bytes()
                if 0 < len(result) < MAX_BYTES and image_kind(result) == ".jpg":
                    break
            else:
                raise PublishError("The picture could not be made small enough for Steam.")
        kind = ".jpg"
    digest = sha256(result)
    target = folder / (digest + kind)
    if not target.exists() or target.read_bytes() != result:
        target.write_bytes(result)
    return {"source": str(source), "sourceBytes": len(original), "sourceSha256": sha256(original),
            "prepared": str(target), "bytes": len(result), "sha256": digest, "converted": converted}


def verify(entry):
    data = Path(entry["prepared"]).read_bytes()
    if not 0 < len(data) < MAX_BYTES or sha256(data) != entry["sha256"] or image_kind(data) is None:
        raise PublishError("A prepared gallery picture changed or is missing. Prepare the gallery plan again.")
