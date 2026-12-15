"""A small synthetic H.264 clip for HTTP and browser checks."""

import base64
import io

import av
from PIL import Image


def encoded():
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp4") as target:
        target.metadata["title"] = "Private test metadata"
        stream = target.add_stream("libx264", rate=12)
        stream.cctx.width, stream.cctx.height = 320, 180
        stream.cctx.pix_fmt = "yuv420p"
        for n in range(24):
            image = Image.new("RGB", (320, 180), (32, 48 + 4 * n, 128))
            for packet in stream.encode(av.VideoFrame.from_image(image)):
                target.mux(packet)
        for packet in stream.encode():
            target.mux(packet)
    return base64.b64encode(buf.getvalue()).decode()


if __name__ == "__main__":
    print(encoded())
