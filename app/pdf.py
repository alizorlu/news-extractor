"""Bounded plain-text extraction for KAP attachments and institutional PDFs."""

from subprocess import DEVNULL
from tempfile import TemporaryFile

import anyio


async def pdf_text(payload: bytes) -> str:
    # Some KAP downloads prefix the PDF with a Java byte-array header.
    start = payload.find(b"%PDF-", 0, 1024)
    if start < 0:
        return ""
    with TemporaryFile() as source:
        source.write(payload[start:])
        source.seek(0)
        async with await anyio.open_process(
            ["pdftotext", "-layout", "-enc", "UTF-8", "-l", "50", "-", "-"],
            stdin=source, stderr=DEVNULL,
        ) as process:
            output = bytearray()
            async for chunk in process.stdout:
                output.extend(chunk)
                if len(output) > 1_000_000:
                    process.kill()
                    return ""
            if await process.wait():
                return ""
    return output.decode("utf-8").replace("\f", "\n").strip()
