"""빼꼼 캐릭터 사진(회색 배경)에서 배경을 지우고 assets/hyuny_peek.png로 저장한다.
사용: python tools/make_peek.py <원본.png> <출력.png>
몸통 아래가 평평하게 잘린 모양이라, 그 선이 그림 높이의 몇 %인지도 출력한다 (CSS로 카드 윗변에 맞출 때 쓴다).
"""

import sys

import numpy as np
from PIL import Image, ImageFilter

SRC, OUT = sys.argv[1], sys.argv[2]
WIDTH = 360  # 결과 그림 폭(px). 화면에선 72px 정도로 쓴다

im = np.asarray(Image.open(SRC).convert("RGB")).astype(np.int16)
H, W, _ = im.shape


def dilate(m: np.ndarray) -> np.ndarray:
    """4방향 1px 팽창."""
    d = m.copy()
    d[1:] |= m[:-1]
    d[:-1] |= m[1:]
    d[:, 1:] |= m[:, :-1]
    d[:, :-1] |= m[:, 1:]
    return d


def grow(seed: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    """seed에서 allowed 안으로 이어지는 영역 전체."""
    while True:
        nxt = dilate(seed) & allowed
        if (nxt == seed).all():
            return seed
        seed = nxt


r, g, b = im[..., 0], im[..., 1], im[..., 2]
lum = (r + g + b) / 3
# 회색 배경: 파랑이 빨강보다 크지 않고 너무 밝지 않다 (캐릭터는 보라라서 파랑이 크다)
bg_like = ((b - r) < 7) & (lum < 190)
edge = np.zeros_like(bg_like)
edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
bg = grow(edge & bg_like, bg_like)
ghost = ~bg
# 가운데(몸통)와 이어진 부분만 남긴다 → 오른쪽 아래 워터마크(✦)와 잡티 제거
seed = np.zeros_like(ghost)
seed[H * 2 // 5, W // 2] = True
ghost = grow(seed, ghost)
# 바깥 흰 번짐 1px 정리 후 가장자리를 부드럽게
ghost = ~dilate(~ghost)
alpha = Image.fromarray((ghost * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))

rgba = Image.fromarray(np.dstack([im.astype(np.uint8), np.asarray(alpha)]), "RGBA")
box = rgba.getbbox()
rgba = rgba.crop(box)
rgba = rgba.resize((WIDTH, round(rgba.height * WIDTH / rgba.width)), Image.LANCZOS)
rgba.save(OUT, optimize=True)

# 몸통 아래 평평한 선: 가운데 세로줄에서 불투명이 끝나는 높이
a = np.asarray(rgba)[..., 3]
col = a[:, WIDTH // 2]
flat = int(np.nonzero(col > 128)[0].max())
print("size", rgba.size, "flat_line", f"{flat / rgba.height:.3f}")
# 오른손 끝 위치 (오른쪽 1/4에서 가장 아래 불투명 점)
right = a[:, WIDTH * 3 // 4:]
ys, xs = np.nonzero(right > 128)
i = ys.argmax()
print("right_hand", f"x={(xs[i] + WIDTH * 3 // 4) / WIDTH:.3f}", f"y={ys[i] / rgba.height:.3f}")
