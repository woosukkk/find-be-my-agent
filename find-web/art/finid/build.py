"""피니(캐릭터) 애니메이션 패키지(finid-animations-v5)를 웹용으로 줄인다.

python build.py <패키지 폴더> <find-web 폴더>
- 패키지의 runtime-data.json(상태 6개 + 상태 사이 전환 30개)을 읽는다. 713번 쓰이는 그림 중 다른 것은 217장뿐이라
  픽셀이 같은 그림은 한 칸만 쓴다.
- 칸 128px로 줄여 묶음 두 장(webp)에 담는다: states(상태 반복 — 바로 받음), moves(전환에만 나오는 것 — 나중에 받음).
- src/finid.json: {cell, cols, sheets: {이름: 줄 수}, states: {상태: [[묶음, 칸, ms, 전환 가능(0/1)], ...]},
  transitions: {"a__b": [[묶음, 칸, ms], ...]}}. 전환은 지금 상태가 '전환 가능' 칸에 왔을 때 시작한다(패키지 mori-player.js와 같은 규칙).
"""
import hashlib
import json
import math
import sys

from PIL import Image

src, web = sys.argv[1], sys.argv[2]
data = json.load(open(f'{src}/runtime-data.json', encoding='utf-8'))
CELL, COLS = 128, 16

cells = {'states': [], 'moves': []}  # 묶음마다 칸에 들어갈 그림
where = {}  # 그림 해시 → (묶음, 칸)
small = {}  # 경로 → (해시, 줄인 그림)


def place(path: str, sheet: str) -> tuple[str, int]:
    if path not in small:
        im = Image.open(f'{src}/{path}').convert('RGBA')
        assert im.size == (256, 256), (path, im.size)
        small[path] = (hashlib.sha1(im.tobytes()).hexdigest(), im.resize((CELL, CELL), Image.LANCZOS))
    h, im = small[path]
    if h not in where:
        cells[sheet].append(im)
        where[h] = (sheet, len(cells[sheet]) - 1)
    return where[h]


states = {name: [[*place(f['src'], 'states'), f['duration'], int(bool(f.get('anchor')))] for f in s['frames']]
          for name, s in data['states'].items()}
transitions = {key: [[*place(f['src'], 'moves'), f['duration']] for f in t['frames']] for key, t in data['transitions'].items()}
for name, frames in states.items():
    assert any(f[3] for f in frames), f'{name}: 전환 가능한 칸이 없다'

rows = {}
for sheet, ims in cells.items():
    rows[sheet] = math.ceil(len(ims) / COLS)
    out = Image.new('RGBA', (COLS * CELL, rows[sheet] * CELL), (0, 0, 0, 0))
    for i, im in enumerate(ims):
        out.paste(im, ((i % COLS) * CELL, (i // COLS) * CELL))
    out.save(f'{web}/public/finid/{sheet}.webp', quality=90, method=6)

json.dump({'cell': CELL, 'cols': COLS, 'sheets': rows, 'states': states, 'transitions': transitions},
          open(f'{web}/src/finid.json', 'w', encoding='utf-8'), separators=(',', ':'))
print({k: len(v) for k, v in cells.items()}, rows, len(transitions))
