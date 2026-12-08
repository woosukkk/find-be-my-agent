"""제출물 md를 PDF로 (Edge 헤드리스 인쇄). 문서를 고친 뒤 다시 돌리면 된다.

  find-mcp/.venv/Scripts/python 제출물/pdf_만들기.py
결과: 제출물/pdf/<이름>.pdf
"""
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from markdown_it import MarkdownIt  # find-mcp 가상환경에 있음

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
DOCS = {"증빙자료_초안.md": "증빙자료.pdf", "기획서_초안.md": "기획서_검토용.pdf", "기획서_양식본.md": "기획서.pdf"}  # 기획서.pdf가 제출본(공모전 양식 표)
CSS = """body{font-family:'Malgun Gothic',sans-serif;font-size:10.5pt;line-height:1.55;margin:18mm;color:#222}
h1{font-size:17pt;border-bottom:2px solid #333;padding-bottom:4px}h2{font-size:13.5pt;margin-top:1.4em}h3{font-size:11.5pt}
table{border-collapse:collapse;width:100%;margin:.6em 0;font-size:9.5pt}th,td{border:1px solid #999;padding:4px 6px;vertical-align:top}
th{background:#eee}code,pre{font-family:Consolas,monospace;font-size:9pt}pre{background:#f4f4f4;padding:6px;white-space:pre-wrap}
blockquote{color:#555;border-left:3px solid #bbb;margin:.5em 0;padding-left:8px}
h1.form-title{text-align:center;border:0;font-size:18pt}.form-notes{list-style:'· ';font-size:9.5pt;color:#333;padding-left:1em}
table.form{border:1.5px solid #222;font-size:9.5pt}table.form>tbody>tr>th{width:24%;background:#f0f0f0;text-align:left;vertical-align:middle;padding:8px 10px}
table.form>tbody>tr>td{padding:8px 10px}table.form p,table.form ul,table.form ol{margin:.3em 0}table.inner{font-size:9pt}
.small{font-size:8.8pt;color:#444}ol.scenario li{margin-bottom:.5em;break-inside:avoid}"""

here = Path(__file__).parent
(here / "pdf").mkdir(exist_ok=True)
md = MarkdownIt("commonmark").enable("table")
for src, dst in DOCS.items():
    tmp = Path(tempfile.mkdtemp())  # Edge는 한글·특수문자 경로와 이미 열린 창 때문에 조용히 실패할 수 있어 임시 폴더에서 인쇄
    html = tmp / "doc.html"
    html.write_text(f"<!doctype html><meta charset=utf-8><title>{Path(dst).stem}</title><style>{CSS}</style>"
                    + md.render((here / src).read_text(encoding="utf-8")), encoding="utf-8")
    out = here / "pdf" / dst
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={tmp / 'edge'}",
                    f"--print-to-pdf={tmp / 'doc.pdf'}", html.as_uri()], check=True, capture_output=True, timeout=120)
    for _ in range(60):  # Edge가 창을 넘기고 먼저 끝나는 경우가 있어 파일이 생길 때까지 기다림
        if (tmp / "doc.pdf").exists() and (tmp / "doc.pdf").stat().st_size:
            break
        time.sleep(0.5)
    time.sleep(1)
    shutil.move(tmp / "doc.pdf", out)
    shutil.rmtree(tmp, ignore_errors=True)
    print(out, out.stat().st_size, "bytes")
