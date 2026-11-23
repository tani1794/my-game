# 見下ろし（斜め上から）の王冠の騎士。上下左右の4方向の絵を持ち、脚・マント・剣は毎フレーム描く。
# 座標：sx, sy は画面上の足もと。地面の上の向き a（ラジアン、0 が右、π/2 が手前）と高さ h を
# proj() で画面へ移す（奥行きは 0.75 倍に縮め、高さはそのまま上へ）。
import math
from .palette import C
from .knight import PAL

DEPTH = 0.75
HEADS = {
    'down': ('G..G..G', 'GgGGGgG', 'KIHHHIK', 'KIIHIIK', 'KEEEEEK', '.KIIIK.'),
    'up': ('G..G..G', 'GgGGGgG', 'KIHHHIK', 'KIIHIIK', 'KIIIIIK', '.KcccK.'),
    'right': ('G.G.G.', 'GgGgG.', 'KIHHK.', 'KIIHIK', 'KIIEEK', '.KIIK.'),
}
TORSOS = {
    'down': ('.HHKKKHH.', 'HWIIGIIWH', 'KIIGGGIIK', '.KIIGIIK.', '.LLLGLLL.', '.KIKIKIK.'),
    'up': ('.HHKKKHH.', 'HWIIIIIWH', 'KIIIHIIIK', '.KIIIIIK.', '.LLLLLLL.', '.KIKIKIK.'),
    'right': ('..HHKH.', '.HWIIK.', '.KIGIIK', '.KIIIK.', '.LLGLL.', '.KIKIK.'),
}
SWORD_LEN = 11
HAND_H = 7


def direction(a):
    """向きの角度 → 'down' / 'up' / 'right' / 'left'"""
    c, s = math.cos(a), math.sin(a)
    if abs(s) > abs(c) * 0.9:
        return 'down' if s > 0 else 'up'
    return 'right' if c > 0 else 'left'


def proj(sx, sy, gx, gy, h=0.0):
    return sx + gx, sy + gy * DEPTH - h


def _sprite(cv, rows, x, y, flip):
    cv.sprite(rows, PAL, x, y, flip=flip)


def shadow(cv, sx, sy, rx=5, ry=2):
    dark = C['shadow']
    for y in range(-ry, ry + 1):
        span = rx * math.sqrt(max(0.0, 1 - (y / (ry + 0.5)) ** 2))
        for x in range(int(-span), int(span) + 1):
            if (x + y) % 2 == 0 or abs(x) < span - 1:
                cv.set(sx + x, sy + y, dark)


def sword_angle(state, facing, k, combo, t):
    """剣の向き（地面の上）と、剣先の高さ。攻撃は扇を描いて振り抜く"""
    if state == 'attack':
        if combo == 0:  # 右から左へ薙ぐ
            e = _ease(k)
            return facing + math.radians(85 - 170 * e), 7.0
        if combo == 1:  # 左から右へ返す
            e = _ease(k)
            return facing + math.radians(-85 + 170 * e), 7.0
        e = _ease(k)  # 頭上から正面へ振り下ろす
        return facing, 7.0 + 12 * (1 - e) - 6 * max(0.0, e - 0.9) * 10
    if state == 'dodge':
        return facing + math.radians(150), 6.0
    return facing + math.radians(35), 1.0 + math.sin(t * 2.2) * 0.5  # 構え：剣先を下げて前へ


def _ease(k):
    if k < 0.3:
        return (k / 0.3) * 0.08
    if k < 0.58:
        return 0.08 + ((k - 0.3) / 0.28) * 0.87
    return 0.95 + ((k - 0.58) / 0.42) * 0.05


def sword_tip(sx, sy, facing, angle, tip_h):
    side = facing + math.pi / 2
    hx, hy = math.cos(side) * 3.5 + math.cos(facing) * 2, math.sin(side) * 3.5 + math.sin(facing) * 2
    tx, ty = hx + math.cos(angle) * SWORD_LEN, hy + math.sin(angle) * SWORD_LEN
    return proj(sx, sy, hx, hy, HAND_H), proj(sx, sy, tx, ty, tip_h)


def draw(cv, sx, sy, facing, state, t, k=0.0, combo=0, speed=0.0, move=(0.0, 0.0)):
    """k は攻撃・回避の進み（0〜1）、speed はマントのなびきに使う"""
    sx, sy = int(round(sx)), int(round(sy))
    d = direction(facing)
    flip = d == 'left'
    view = 'right' if d in ('left', 'right') else d
    crouch = 3 if state == 'dodge' else (1 if state == 'attack' and combo == 2 and k > 0.5 else 0)
    walking = state == 'walk'
    step = math.sin(t * 10) if walking else 0.0
    bob = 1 if walking and abs(math.cos(t * 10)) > 0.7 else 0
    up = crouch + bob

    shadow(cv, sx, sy)
    angle, tip_h = sword_angle(state, facing, k, combo, t)
    (hx, hy), (tx, ty) = sword_tip(sx, sy, facing, angle, tip_h)
    behind = ty < hy - 1 or d == 'up'
    lift = min(1.0, speed / 60)

    if d == 'down' or view == 'right':
        _cape(cv, sx, sy, d, up, lift, t, front=False)
    if behind:
        _sword(cv, hx, hy, tx, ty)
    _legs(cv, sx, sy, view, flip, step, crouch)
    torso = TORSOS[view]
    w = len(torso[0])
    tx0 = sx - w // 2 if not flip else sx - (w - 1 - w // 2)
    _sprite(cv, torso, tx0, sy - 10 + up, flip)
    if d == 'up':
        _cape(cv, sx, sy, d, up, lift, t, front=True)
    head = HEADS[view]
    w = len(head[0])
    hx0 = sx - w // 2 if not flip else sx - (w - 1 - w // 2)
    _sprite(cv, head, hx0 + (1 if view == 'right' and not flip else (-1 if flip else 0)), sy - 16 + up, flip)
    # 剣を持つ手（籠手）
    if not behind:
        _sword(cv, hx, hy, tx, ty)
    cv.rect(hx - 0.5, hy - 0.5, 2, 2, C['iron_dark'])
    return (tx, ty)


def _legs(cv, sx, sy, view, flip, step, crouch):
    if crouch >= 3:
        cv.rect(sx - 3, sy - 2, 7, 2, C['iron_dark'])
        return
    outline, fill = C['iron_dark'], C['iron']
    if view in ('down', 'up'):
        for i, lx in enumerate((-2, 1)):
            lift = int(round((step if i == 0 else -step) * 1.2))
            top = sy - 4 - max(0, lift) + crouch
            cv.rect(sx + lx - 1, top, 3, sy - top - max(0, lift) + 1, outline)
            cv.rect(sx + lx, top, 1 if view == 'up' else 2, sy - top - max(0, lift), fill)
    else:
        sgn = -1 if flip else 1
        for i in (0, 1):
            off = (step if i == 0 else -step) * 2
            fx = sx + int(round(off)) * sgn
            top = sy - 4 + crouch
            cv.rect(fx - 1, top, 3, sy - top + 1, outline)
            cv.rect(fx, top, 1, sy - top, fill if i == 0 else outline)
            cv.set(fx + sgn, sy, outline)  # つま先


def _sword(cv, hx, hy, tx, ty):
    cv.line(hx, hy, tx, ty, C['steel'])
    dx, dy = tx - hx, ty - hy
    length = math.hypot(dx, dy) or 1
    ux, uy = dx / length, dy / length
    # 下の縁を暗く、鍔は刃に垂直に金
    cv.line(hx + ux * 2 - uy * 0.7, hy + uy * 2 + ux * 0.7, tx - uy * 0.7, ty + ux * 0.7, C['steel_dark'])
    gx, gy = hx + ux * 1.5, hy + uy * 1.5
    cv.line(gx - uy * 1.6, gy + ux * 1.6, gx + uy * 1.6, gy - ux * 1.6, C['gold'])
    cv.set(hx - ux * 1.5, hy - uy * 1.5, C['gold'])
    cv.set(tx, ty, C['iron_edge'])


def _cape(cv, sx, sy, d, up, lift, t, front):
    """マント。手前向きなら背中側に少し見え、奥向きなら背中全体を覆う。横向きなら後ろへなびく"""
    top = sy - 10 + up
    if d in ('down', 'up'):
        rows = (sy - 1) - top - int(lift * 3)
        for i in range(rows + 1):
            y = top + i
            k = i / max(1, rows)
            half = 4 + k * 2 if front else 5 + k * 1.5
            sway = math.sin(t * 2.5 + k * 3) * k * (0.6 + lift)
            for x in range(int(-half), int(half) + 1):
                col = x + int(round(sway))
                if i >= rows - 1 and (col * 7 + i) % 3 == 0:
                    continue  # 破れた裾
                edge = abs(x) >= half - 1
                if (col * 5 + i * 3) % 13 == 0 and not edge:
                    color = C['cape_vein']
                else:
                    color = C['cape_dark'] if edge or i >= rows - 1 else C['cape']
                cv.set(sx + col, y, color)
        return
    sgn = 1 if d == 'right' else -1
    rows = (sy - 1) - top
    for i in range(rows + 1):
        y = top + i
        k = i / max(1, rows)
        reach = 2 + k * 3 + lift * k * 6
        rise = -int(lift * k * k * 4)
        sway = math.sin(t * 2.6 + k * 4) * k * (0.5 + lift)
        for j in range(int(reach) + 1):
            x = sx - sgn * (1 + j) - int(round(sway)) * sgn
            if i >= rows - 1 and (j * 7 + i) % 3 == 0:
                continue
            color = C['cape_dark'] if j >= reach - 1 or i >= rows - 1 else (C['cape_vein'] if (j * 5 + i * 3) % 11 == 0 else C['cape'])
            cv.set(x, y + rise, color)
