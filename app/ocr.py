"""Turkish OCR for single-image governorate announcements, in the parser worker."""

import re
import subprocess
from io import BytesIO

from PIL import Image


def read_announcement(payload: bytes, title: str) -> str:
    with Image.open(BytesIO(payload), formats=["JPEG", "PNG"]) as image:
        if image.width * image.height > 8_000_000 or max(image.size) > 5000:
            return ""
        gray = image.convert("L")
        if max(gray.size) < 1200:
            gray = gray.resize((gray.width * 2, gray.height * 2))
        buffer = BytesIO()
        gray.save(buffer, format="PNG")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "tur"],
        input=buffer.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        check=True, timeout=10,
    )
    lines = result.stdout.decode("utf-8").strip().splitlines()
    if lines and lines[0].strip() == title.strip():
        lines.pop(0)
    if lines and re.search(r"\bwww\.\S+\.gov\.tr\b", lines[-1], re.I):
        lines.pop()
    blocks = re.split(r"\n\s*\n", "\n".join(lines).strip())
    return "\n\n".join(" ".join(block.split()) for block in blocks if block.strip())
