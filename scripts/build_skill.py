#!/usr/bin/env python3
"""Build dist/vidsense.skill (a zip of skills/vidsense) for upload in claude.ai: Settings > Capabilities > Skills."""
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
src = root / "skills" / "vidsense"
out = root / "dist" / "vidsense.skill"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(src.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            z.write(f, Path("vidsense") / f.relative_to(src))
print(f"built {out} ({out.stat().st_size // 1024} KB)")
