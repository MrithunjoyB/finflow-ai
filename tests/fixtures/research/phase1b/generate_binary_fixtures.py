"""Regenerate deterministic binary Phase 1B engineering fixtures.

This script uses only the standard library. It does not create benchmark data.
"""

from pathlib import Path


ROOT = Path(__file__).resolve().parent


def _pdf_bytes(lines):
    commands = ["BT", "/F1 12 Tf", "72 740 Td"]
    for index, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if index:
            commands.append("0 -18 Td")
        commands.append(f"({escaped}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream
        + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)


def main():
    documents = ROOT / "documents"
    robustness = ROOT / "robustness"
    (documents / "mixed_ambiguous.pdf").write_bytes(
        _pdf_bytes(
            [
                "SYNTHETIC FIXTURE - Fictional Northstar Studio",
                "Revenue: USD 800.00",
                "Expense: USD 300.00",
                "Due Date: 2026-09-30",
            ]
        )
    )
    (robustness / "image_only.pdf").write_bytes(_pdf_bytes([]))
    (robustness / "invalid_utf8.txt").write_bytes(b"\xff\xfe\xfa")
    (robustness / "empty.txt").write_bytes(b"")


if __name__ == "__main__":
    main()
