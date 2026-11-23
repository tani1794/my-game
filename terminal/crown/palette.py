# 色：ターミナルの256色（xterm）へ、16進の色を近い番号に置き換える。
# macOS のターミナル.app も含め、ほとんどのターミナルで同じに見える。
from functools import lru_cache

_CUBE = (0, 95, 135, 175, 215, 255)


def _hex(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def hexint(color):
    """'#rrggbb' → 0xRRGGBB（画面の色はこの整数で持つ）"""
    r, g, b = _hex(color)
    return (r << 16) | (g << 8) | b


def split(value):
    return (value >> 16) & 255, (value >> 8) & 255, value & 255


@lru_cache(maxsize=None)
def xterm(value):
    """0xRRGGBB → 256色の番号（6×6×6 の色の箱と、24段の灰色のうち近い方）。
    色みのある色は、灰色に寄せず色の箱から選ぶ（暗い緑が灰色になるのを防ぐ）"""
    r, g, b = split(value)

    def around(v):
        """v をはさむ2段（同じなら1段）"""
        lo = max(i for i in range(6) if _CUBE[i] <= v)
        return {lo, min(5, lo + 1)}

    source = (r, g, b)
    saturated = max(source) - min(source) > 20
    strongest = source.index(max(source))
    best, best_d = None, None
    for ri in around(r):
        for gi in around(g):
            for bi in around(b):
                cand = (_CUBE[ri], _CUBE[gi], _CUBE[bi])
                d = sum((a - c) ** 2 for a, c in zip(cand, source))
                # 色みのある色は、いちばん強い成分が同じ候補を選ぶ（暗い深緑が灰色や黄土色にならないように）
                top = cand[strongest]
                if saturated and any(c >= top for i, c in enumerate(cand) if i != strongest):
                    d += 3500
                if best_d is None or d < best_d:
                    best, best_d = 16 + 36 * ri + 6 * gi + bi, d

    gray_i = max(0, min(23, round((((r + g + b) / 3) - 8) / 10)))
    gv = 8 + 10 * gray_i
    gray_d = sum((gv - c) ** 2 for c in source)
    if saturated:
        gray_d += 6000
    return 232 + gray_i if gray_d < best_d else best


def rgb256(index):
    """256色の番号 → (r, g, b)。256色で見たときの画面写真（tools/snapshot.py）で使う"""
    if index < 16:
        base = [(0, 0, 0), (128, 0, 0), (0, 128, 0), (128, 128, 0), (0, 0, 128), (128, 0, 128), (0, 128, 128), (192, 192, 192),
                (128, 128, 128), (255, 0, 0), (0, 255, 0), (255, 255, 0), (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255)]
        return base[index]
    if index >= 232:
        v = 8 + 10 * (index - 232)
        return (v, v, v)
    i = index - 16
    return (_CUBE[i // 36], _CUBE[(i // 6) % 6], _CUBE[i % 6])


def mix(a, b, t):
    """2色（0xRRGGBB）を t（0〜1）で混ぜる"""
    ra, ga, ba = split(a)
    rb, gb, bb = split(b)
    return (round(ra + (rb - ra) * t) << 16) | (round(ga + (gb - ga) * t) << 8) | round(ba + (bb - ba) * t)


# 4×4 の網点：2色の間をなめらかに見せる（ディザ）
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def dither(x, y, t):
    """t（0〜1）の割合で True を返す、位置で決まる網点"""
    return t * 16 > BAYER[y & 3][x & 3] + 0.5


# 名前のついた色（騎士・結晶獣・景色で共有）
C = {name: hexint(value) for name, value in {
    # 騎士：黒鉄・金・革・深緑のマント
    'iron_dark': '#18181f', 'iron': '#474756', 'iron_hi': '#8c8ca2', 'iron_edge': '#b4b8c6', 'visor': '#050507',
    'gold': '#d8b048', 'gold_dark': '#8a6a24', 'leather': '#4a3020',
    'cape': '#3c5532', 'cape_dark': '#22321c', 'cape_vein': '#b8963c',
    'steel': '#d0d4dc', 'steel_dark': '#7c8490',
    # 結晶獣：岩と青い結晶
    'rock_dark': '#1e1b18', 'rock': '#3a342c', 'rock_mid': '#5a5246', 'rock_hi': '#80776a',
    'crystal': '#40e0f0', 'crystal_hi': '#d0fcff', 'crystal_dark': '#1888a8', 'eye': '#ff7030', 'eye_core': '#ffd070',
    # 予告・効果
    'shadow': '#0e140c', 'warn': '#ff8a2a', 'warn_dark': '#a04010', 'hit': '#ffffff', 'blood': '#c02020', 'ghost': '#2a4878',
    'spark': '#ffe080', 'slash': '#e8f8ff',
    # 表示
    'ui_bg': '#0c0c14', 'ui_frame': '#c9a96a', 'ui_text': '#e8e2d0', 'ui_dim': '#7a7468',
    'hp': '#d04040', 'hp_dark': '#4a1818', 'st': '#d8b048', 'st_dark': '#3a3018', 'boss': '#40d0e8', 'boss_dark': '#103844',
}.items()}
