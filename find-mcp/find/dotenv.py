"""서버 비밀 값(ANTHROPIC_API_KEY 등)을 find-mcp/.env에서 읽는다. 이미 설정된 환경변수가 우선이다.

.env는 서버 컴퓨터에만 두고 git·채팅·기획서에 올리지 않는다(.gitignore에 있음).
"""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / ".env"


def load_dotenv(path: Path = DEFAULT) -> None:
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (s.strip() for s in line.split("=", 1))
        os.environ.setdefault(key, value.strip('"').strip("'"))
