"""회전 시트(6x4=24컷)에서 배경을 지우고 가로 한 줄 스프라이트(WebP)로 만든다.
사용: python make_sprite.py <시트.png> <출력.webp> <미리보기.png>
"""

import sys

import numpy as np
from PIL import Image, ImageFilter

SRC, OUT, PREVIEW = sys.argv[1], sys.argv[2], sys.argv[3]
COLS, ROWS = 6, 4
FRAME_H = 360  # 결과 프레임 높이(px)

im = np.asarray(Image.open(SRC).convert("RGB")).astype(np.int16)
H, W, _ = im.shape
cw, ch = W // COLS, H // ROWS


def dilate(m: np.ndarray) -> np.ndarray:
    """4방향 1px 팽창."""
    d = m.copy()
    d[1:] |= m[:-1]
    d[:-1] |= m[1:]
    d[:, 1:] |= m[:, :-1]
    d[:, :-1] |= m[:, 1:]
    return d


def erode(m: np.ndarray) -> np.ndarray:
    return ~dilate(~m)


def cut(cell: np.ndarray) -> np.ndarray:
    """한 칸의 유령 알파(0~1). 배경 = 테두리에서 이어지는 따뜻한 회색."""
    r, g, b = cell[..., 0], cell[..., 1], cell[..., 2]
    lum = (r + g + b) / 3
    # 회색 배경: 파랑이 빨강보다 크지 않고, 너무 밝지 않다 (유령은 보라라서 파랑이 크다)
    cand = ((b - r) < 7) & (lum < 182)
    reach = np.zeros_like(cand)
    reach[0, :] = reach[-1, :] = reach[:, 0] = reach[:, -1] = True
    reach &= cand
    while True:
        nxt = dilate(reach) & cand
        if (nxt == reach).all():
            break
        reach = nxt
    ghost = ~reach
    # 얇은 얼룩(치마 아래 회색 잔선) 제거: 3번 깎았다가 3번 되살리기
    for _ in range(3):
        ghost = erode(ghost)
    for _ in range(3):
        ghost = dilate(ghost)
    # 몸통과 이어진 부분만 남긴다
    loose = ghost
    keep = np.zeros_like(ghost)
    keep[ch // 2 + 20, cw // 2] = True
    while True:
        nxt = dilate(keep) & loose
        if (nxt == keep).all():
            break
        keep = nxt
    ghost &= keep
    # 바깥 흰 번짐 1px 정리
    ghost = erode(ghost)
    a = Image.fromarray((ghost * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    return np.asarray(a).astype(np.float32) / 255


cells, alphas = [], []
for row in range(ROWS):
    for col in range(COLS):
        cell = im[row * ch:(row + 1) * ch, col * cw:(col + 1) * cw].copy()
        cells.append(cell)
        alphas.append(cut(cell))

# 마지막 칸 오른쪽 아래 워터마크(✦)는 치마 끝에 겹쳐 있다.
# 마지막 칸은 첫 칸과 거의 같은 각도라 그 부분만 첫 칸에서 부드럽게 가져온다
yy, xx = np.mgrid[0:ch, 0:cw]
dist = np.hypot(xx - 296, yy - 295)
w = np.clip((34 - dist) / 8, 0, 1)[..., None]
cells[-1] = (cells[-1] * (1 - w) + cells[0] * w).astype(np.int16)
alphas[-1] = alphas[-1] * (1 - w[..., 0]) + alphas[0] * w[..., 0]

# 모든 프레임 공통 영역으로 자른다 (프레임마다 따로 자르면 돌 때 흔들림)
union = np.zeros_like(alphas[0], dtype=bool)
for a in alphas:
    union |= a > 0.05
ys, xs = np.where(union)
pad = 6
y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad, ch)
x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad, cw)
print("crop", x0, y0, x1, y1, "size", x1 - x0, y1 - y0)

fw = round((x1 - x0) * FRAME_H / (y1 - y0))
frames = []
for cell, a in zip(cells, alphas):
    rgba = np.dstack([cell.astype(np.uint8), (a * 255).astype(np.uint8)])[y0:y1, x0:x1]
    frames.append(Image.fromarray(rgba, "RGBA").resize((fw, FRAME_H), Image.LANCZOS))

strip = Image.new("RGBA", (fw * len(frames), FRAME_H))
for i, f in enumerate(frames):
    strip.paste(f, (i * fw, 0))
strip.save(OUT, "WEBP", quality=88, method=6)
print("frame", fw, FRAME_H, "frames", len(frames))

# 미리보기: 사이트 배경색 위에 6x4로
bg = Image.new("RGBA", (fw * COLS, FRAME_H * ROWS), (15, 11, 26, 255))
for i, f in enumerate(frames):
    bg.alpha_composite(f, ((i % COLS) * fw, (i // COLS) * FRAME_H))
bg.convert("RGB").save(PREVIEW)
