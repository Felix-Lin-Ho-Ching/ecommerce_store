"""Local MP4 ingestion, byte ranges and canonical external player URLs."""

import base64
import io
import re
from urllib.parse import parse_qs, urlsplit

import av

from .content import Invalid, check

MAX_CLIP = 32 * 1024 * 1024


def provider(link):
    """Only the extracted video ID enters the player URL."""
    try:
        parsed = urlsplit(link)
    except ValueError as exc:
        raise Invalid("Enter a YouTube or Vimeo video URL.") from exc
    check(
        parsed.scheme == "https" and not re.search(r"\s", link),
        "Use an HTTPS video URL.",
    )
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.strip("/")
    if host in ("vimeo.com", "player.vimeo.com"):
        ident = path.removeprefix("video/")
        if re.fullmatch("[0-9]{1,15}", ident):
            return "Vimeo", f"https://player.vimeo.com/video/{ident}?dnt=1"
    if host in ("youtube.com", "m.youtube.com", "youtube-nocookie.com", "youtu.be"):
        if host == "youtu.be":
            ident = path
        elif path == "watch":
            ident = parse_qs(parsed.query).get("v", [""])[0]
        else:
            ident = re.sub("^(embed|shorts|live)/", "", path)
        if re.fullmatch("[a-zA-Z0-9_-]{11}", ident):
            return "YouTube", f"https://www.youtube-nocookie.com/embed/{ident}"
    raise Invalid("Paste a public YouTube or Vimeo video link, without embed code.")


def ingest(encoded):
    """Keep one H.264 video and optional AAC audio. Discard metadata and other tracks."""
    check(
        isinstance(encoded, str) and len(encoded) <= ((MAX_CLIP + 2) // 3) * 4,
        "MP4 must be at most 32 MB.",
    )
    try:
        raw = base64.b64decode(encoded, validate=True)
        check(
            len(raw) <= MAX_CLIP and raw[4:8] == b"ftyp" and raw[8:12] != b"qt  ",
            "Choose an MP4 file up to 32 MB.",
        )
        options = {
            "enable_drefs": "0",
            "use_absolute_path": "0",
            "protocol_whitelist": "pipe",
        }
        with av.open(
            io.BytesIO(raw), mode="r", format="mov", options=options
        ) as source:
            check(
                len(source.streams.video) == 1 and len(source.streams.audio) <= 1,
                "Use a single video track with optional AAC audio.",
            )
            video = source.streams.video[0]
            check(
                video.codec_context.name == "h264"
                and 0 < video.cctx.width <= 4096
                and 0 < video.cctx.height <= 4096
                and video.cctx.width * video.cctx.height <= 4096 * 2160
                and source.duration is not None
                and 0 < source.duration <= 300 * av.time_base,
                "Use H.264 MP4, up to 4K and 5 minutes.",
            )
            streams = [video, *source.streams.audio]
            check(
                all(s.codec_context.name == "aac" for s in source.streams.audio),
                "Use AAC audio or remove the audio track.",
            )
            poster = io.BytesIO()
            output = io.BytesIO()
            with av.open(output, mode="w", format="mp4") as target:
                tracks = {s.index: target.add_stream_from_template(s) for s in streams}
                for packet in source.demux(*streams):
                    if packet.stream is None or packet.dts is None or not packet.size:
                        continue
                    if packet.stream.index == video.index and not poster.tell():
                        for frame in packet.decode():
                            if not isinstance(frame, av.VideoFrame):
                                continue
                            frame.to_image().save(poster, format="WEBP", quality=85)
                            break
                    packet.stream = tracks[packet.stream.index]
                    target.mux(packet)
            check(
                poster.tell() and 0 < output.tell() <= MAX_CLIP,
                "No playable frames or output exceeds 32 MB.",
            )
            return poster.getvalue(), output.getvalue()
    except (ValueError, OSError, OverflowError, av.FFmpegError) as exc:
        raise Invalid(
            "Could not read this MP4. Export a valid H.264 video with optional AAC audio."
        ) from exc


def read_range(db, ident, header, *, gallery=False):
    table = "gallery_clips" if gallery else "cms_clips"
    row = db.execute(
        f"SELECT rowid,length(data) FROM {table} WHERE media=?", (ident,)
    ).fetchone()
    check(row, "Video not found.", 404)
    rowid, size = row
    headers = {"Accept-Ranges": "bytes"}
    start, end = 0, size - 1
    if header:
        match = re.fullmatch(r"bytes=(\d{0,16})-(\d{0,16})", header)
        if match and (match[1] or match[2]):
            if match[1]:
                start = int(match[1])
                if match[2]:
                    end = min(end, int(match[2]))
            else:
                start = max(0, size - int(match[2]))
        else:
            start = size
        if start > end:
            return 416, b"", headers | {"Content-Range": f"bytes */{size}"}
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    with db.blobopen(table, "data", rowid, readonly=True) as clip:
        clip.seek(start)
        return 206 if header else 200, clip.read(end - start + 1), headers
