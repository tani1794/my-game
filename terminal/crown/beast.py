# 結晶獣（ボス）の絵。岩の体と、背中に生えた青い結晶。左向きのドット絵を2倍に拡大して描く。
# 脚は関節の位置から描き、歩く・前脚を振り上げる・突進・よろめく・崩れる、をコードで動かす。
import math
from .palette import C, mix

PAL = {
    'R': C['rock_dark'], 'r': C['rock'], 'm': C['rock_mid'], 'l': C['rock_hi'],
    'C': C['crystal'], 'W': C['crystal_hi'], 'D': C['crystal_dark'], 'Y': C['eye'], 'y': C['eye_core'],
}

# 左向き（頭が左）。幅36・高さ15
BODY = (
    '...................W................',
    '..........W.......DCW......W........',
    '.........DCW....W.DCCW....DCW...W...',
    '........DCCW...DCWDCCCW..DCCW..DCW..',
    '.......DDCCCW.DCCCDCCCCW.DCCCWDCCW..',
    '......RRrDCCCRRDCCrDCCCRRRDCCRRRRR..',
    '....RRrrrrrrrrrrrrrrrrrrrrrrrrrrrrRR.',
    '..RRrrrmmrrrrrmmmmrrrrrrmmmmrrrrrrrR',
    '.RrrrrmllmrrrrmllmmrrrrrmllmrrrrrrrR',
    'RrrYyrrmmrrrrrrmmrrrrrrrrmmrrrrrrrrR',
    'RrrrYrrrrrrrrrrrrrrrrrrrrrrrrrrrrrR.',
    'RRrrrrrrRrrrrrrrrrrrrrrrrrrrrrrrrRR.',
    'RWRWRWRRrrrrrrrrrrrrrrrrrrrrrrrrRR..',
    '.RRRRRR.RRrrrrrrrrrrrrrrrrrrrrRRR...',
    '.........RRRRRRRRRRRRRRRRRRRRRR.....',
)
BODY_W = max(len(r) for r in BODY)
BODY_H = len(BODY)
SCALE = 2
# 脚の付け根（絵の中の位置）：前脚2本、後ろ脚2本
LEGS = ((10, 12), (14, 12), (25, 12), (29, 12))
LEG_LEN = 7  # 絵の中の長さ（2倍で描く）


def size():
    return BODY_W * SCALE, (BODY_H + LEG_LEN) * SCALE


def draw(cv, ox, oy, d, pose, t):
    """ox, oy は画面上の体の中心の真下の地面。d=-1 で左向き（絵のまま）、1 で右向き（反転）"""
    w = BODY_W * SCALE
    lift = pose.get('lift', 0.0)  # 前を持ち上げる（叩きつけの溜め）
    lower = pose.get('lower', 0.0)  # 頭を下げる（突進の溜め）
    bob = pose.get('bob', 0)
    glow = pose.get('glow', 0.0)  # 結晶の光（0〜1）
    stride = pose.get('stride', 0.0)
    flash = pose.get('flash', False)
    crumble = pose.get('crumble', 0.0)
    legs = pose.get('legs', 1.0)  # 脚の長さの倍率（見下ろしでは短く）

    body_top = oy - (BODY_H + LEG_LEN * legs) * SCALE + bob * SCALE
    left = ox - w // 2

    def to_screen(bx, by, front):
        """絵の中の座標 → 画面。front=True の部分（頭の側）は lift/lower で上下に動く"""
        sx = left + (bx * SCALE if d < 0 else (BODY_W - 1 - bx) * SCALE)
        k = max(0.0, 1.0 - bx / (BODY_W * 0.75))  # 頭に近いほど大きく動く
        sy = body_top + by * SCALE - (lift * 10 - lower * 4) * k
        return sx, sy

    # 脚（奥の2本を先に、暗く）
    for i, (bx, by) in enumerate(LEGS):
        front = i < 2
        phase = t * 7 + (0 if i in (0, 3) else math.pi)
        swing = math.sin(phase) * stride * 3
        hx, hy = to_screen(bx, by, front)
        hx += SCALE // 2
        foot_x = hx + (swing * SCALE) * (-d if d < 0 else d)
        foot_y = oy - (max(0.0, math.cos(phase)) * stride * 2 * SCALE)
        if front and lift > 0:
            foot_x = hx - 4 * d * -1 * lift
            foot_y = hy + 6 * SCALE - lift * 8
        knee_x = (hx + foot_x) / 2 + (2 * SCALE if d < 0 else -2 * SCALE) * (0.5 if front else -0.5)
        knee_y = (hy + foot_y) / 2
        dark = i % 2 == 1
        color = C['rock_dark'] if dark else C['rock']
        heavy = 2 if front else 0  # 前脚は太い
        cv.line(hx, hy, knee_x, knee_y, C['rock_dark'], thick=SCALE * 2 + 1 + heavy)
        cv.line(knee_x, knee_y, foot_x, foot_y, C['rock_dark'], thick=SCALE * 2 + 1 + heavy // 2)
        cv.line(hx, hy, knee_x, knee_y, color, thick=SCALE * 2 - 1 + heavy)
        cv.line(knee_x, knee_y, foot_x, foot_y, color, thick=SCALE * 2 - 1 + heavy // 2)
        # 爪
        for c in range(3):
            cv.set(foot_x - 2 * d * -1 + c * -d * -1, foot_y, C['rock_hi'] if not dark else C['rock_mid'])

    # 体
    crystal = mix(C['crystal'], C['crystal_hi'], glow * 0.6)
    pal = dict(PAL, C=crystal)
    if flash:  # 斬られた瞬間：白へ寄せて光らせる（真っ白にはしない）
        pal = {k: mix(v, C['hit'], 0.6) for k, v in pal.items()}
    for by, line in enumerate(BODY):
        for bx, key in enumerate(line):
            if key == '.':
                continue
            if crumble and ((bx * 7 + by * 13) % 10) / 10 < crumble:
                continue
            sx, sy = to_screen(bx, by, bx < BODY_W * 0.5)
            cv.rect(sx, sy + crumble * by * 1.5, SCALE, SCALE, pal[key])


def head_x(ox, d):
    """頭の先の x（攻撃の届く範囲の基準）"""
    return ox + (BODY_W * SCALE // 2) * d
