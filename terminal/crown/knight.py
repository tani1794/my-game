# 王冠の騎士（主人公）の絵。
# 頭・王冠・胴は文字で描いたドット絵、脚・腕・剣・マントは関節の位置から毎フレーム描く（動きはコードで作る）。
# 座標は「足もと」が原点、上がマイナス。dir が 1 なら右向き、-1 なら左向き。
import math
from .palette import C

PAL = {
    'K': C['iron_dark'], 'I': C['iron'], 'H': C['iron_hi'], 'W': C['iron_edge'], 'E': C['visor'],
    'G': C['gold'], 'g': C['gold_dark'], 'L': C['leather'],
    'C': C['cape'], 'c': C['cape_dark'], 'V': C['cape_vein'],
}

# 右向きの絵（左向きは左右反転）
CROWN = (
    '..G.G..',
    'G.GgG.G',
    'GgGgGgG',
)
HEAD = (
    '..KKK..',
    '.KIHHK.',
    'KIIHHIK',
    'KIIEEEK',  # 目の切れ込み（正面＝右）
    '.KIIIK.',
)
TORSO = (
    '.HHKKKHH.',
    'HWIIGIIWH',  # 肩当て
    'KIIGGGIIK',  # 胸の金の飾り
    '.KIIGIIK.',
    '.KIIIIIK.',
    '.KIIHIIK.',
    '.LLLGLLL.',  # 革のベルトと金の留め金
    '.KIKIKIK.',  # 腰の板
    '..KI.IK..',
)
FALLEN = (
    '........cCCCCCc.........',
    '....ccCCVCCCCCCVCc.KKKK.',
    '.KKIIIIIIKIIIIIIIIKKIHIK',
    'KIIHHIIIIKIIGGIIIHIKIEEK',
    'KIKKKIIKKLLLGLLLIIKK.KK.',
)
FALLEN_CROWN = ('G.G.G', 'GgGgG')

THIGH = 6
SHIN = 6
UPPER_ARM = 4
FOREARM = 4
BLADE = 12


def _ik(a, b, l1, l2, prefer):
    """2本の骨で a から b へ届く関節の位置。prefer(x, y) が大きい方を選ぶ"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = max(0.001, min(math.hypot(dx, dy), l1 + l2 - 0.01))
    base = math.atan2(dy, dx)
    cos = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    ang = math.acos(max(-1.0, min(1.0, cos)))
    options = [(a[0] + l1 * math.cos(base + s * ang), a[1] + l1 * math.sin(base + s * ang)) for s in (1, -1)]
    return max(options, key=lambda p: prefer(*p))


def default_pose():
    return {
        'bob': 0, 'crouch': 0, 'lean': 0,
        'feet': ((-2, 0), (2, 0)),  # 後ろ足・前足の位置
        'sword': 70,  # 剣の角度（0 が正面、90 が真下、-90 が真上）
        'hand': None,  # 剣を持つ手（None なら角度から決める）
        'back_hand': (-3, -11),
        'cape_lift': 0.0, 'head_bow': 0,
    }


def tip_of(pose):
    """剣先の位置（足もと基準・右向き）。斬撃の残像に使う"""
    sx, sy = _shoulder(pose, front=True)
    hx, hy = _hand(pose, sx, sy)
    a = math.radians(pose['sword'])
    return hx + math.cos(a) * BLADE, hy + math.sin(a) * BLADE


def _upper(pose):
    return pose['crouch'] + pose['bob']


def _shoulder(pose, front):
    return (3 if front else -3) + pose['lean'], -19 + _upper(pose)


def _hand(pose, sx, sy):
    if pose['hand'] is not None:
        return sx + pose['hand'][0], sy + pose['hand'][1]
    a = math.radians(pose['sword'])
    return sx + math.cos(a) * 5.5, sy + math.sin(a) * 5.5


def draw(cv, ox, oy, d, pose, t):
    """騎士を描く。ox, oy は画面上の足もと"""
    X = lambda lx: ox + lx * d  # noqa: E731
    up = _upper(pose)
    lean = pose['lean']

    def put_sprite(rows, lx, ly):
        w = len(rows[0])
        x = X(lx) if d > 0 else X(lx + w - 1)
        cv.sprite(rows, PAL, x, oy + ly, flip=d < 0)

    _cape(cv, X, oy, d, pose, t, up)

    hip_y = -11 + pose['crouch']
    legs = []
    for i, (fx, fy) in enumerate(pose['feet']):
        hip = ((-1 if i == 0 else 1) + lean * 0.3, hip_y)
        knee = _ik(hip, (fx, fy), THIGH, SHIN, prefer=lambda x, y: x)
        legs.append((hip, knee, (fx, fy)))
    _leg(cv, X, oy, legs[0], back=True)

    # 後ろの腕
    bsx, bsy = _shoulder(pose, front=False)
    bhx, bhy = pose['back_hand'][0] + lean, pose['back_hand'][1] + up
    belbow = _ik((bsx, bsy), (bhx, bhy), UPPER_ARM, FOREARM, prefer=lambda x, y: y - x * 0.3)
    _arm(cv, X, oy, (bsx, bsy), belbow, (bhx, bhy), back=True)

    put_sprite(TORSO, -4 + lean, -20 + up)
    put_sprite(HEAD, -3 + lean + pose['head_bow'], -25 + up + abs(pose['head_bow']) // 2)
    put_sprite(CROWN, -3 + lean + pose['head_bow'], -28 + up + abs(pose['head_bow']) // 2)

    _leg(cv, X, oy, legs[1], back=False)

    # 剣を持つ腕と剣
    sx, sy = _shoulder(pose, front=True)
    hx, hy = _hand(pose, sx, sy)
    elbow = _ik((sx, sy), (hx, hy), UPPER_ARM, FOREARM, prefer=lambda x, y: y + x * 0.2)
    _arm(cv, X, oy, (sx, sy), elbow, (hx, hy), back=False)
    _sword(cv, X, oy, d, (hx, hy), pose['sword'])


def _leg(cv, X, oy, leg, back):
    hip, knee, foot = leg
    outline = C['iron_dark']
    fill = C['iron_dark'] if back else C['iron']
    for a, b in ((hip, knee), (knee, foot)):
        cv.line(X(a[0]), oy + a[1], X(b[0]), oy + b[1], outline, thick=3)
    for a, b in ((hip, knee), (knee, foot)):
        cv.line(X(a[0]), oy + a[1], X(b[0]), oy + b[1], fill, thick=2)
    cv.set(X(knee[0] + 0.5), oy + knee[1], C['iron_hi'] if not back else C['iron'])  # 膝当て
    # 鉄靴：つま先を前へ
    fx, fy = foot
    cv.line(X(fx - 1), oy + fy - 0.4, X(fx + 2), oy + fy - 0.4, outline, thick=1)
    cv.line(X(fx - 1), oy + fy - 1, X(fx + 1), oy + fy - 1, fill, thick=1)


def _arm(cv, X, oy, shoulder, elbow, hand, back):
    fill = C['iron_dark'] if back else C['iron']
    for a, b in ((shoulder, elbow), (elbow, hand)):
        cv.line(X(a[0]), oy + a[1], X(b[0]), oy + b[1], C['iron_dark'], thick=3 if not back else 2)
        cv.line(X(a[0]), oy + a[1], X(b[0]), oy + b[1], fill, thick=2 if not back else 1)
    cv.set(X(elbow[0]), oy + elbow[1], C['iron_hi'] if not back else C['iron'])
    cv.rect(X(hand[0]) - 0.5, oy + hand[1] - 0.5, 2, 2, C['iron_dark'])  # 籠手


def _sword(cv, X, oy, d, hand, angle):
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux  # 刃に垂直
    hx, hy = hand
    # 柄と柄頭
    cv.line(X(hx - ux * 2), oy + hy - uy * 2, X(hx), oy + hy, C['leather'])
    cv.set(X(hx - ux * 3), oy + hy - uy * 3, C['gold'])
    # 鍔
    gx, gy = hx + ux, hy + uy
    cv.line(X(gx - px * 2), oy + gy - py * 2, X(gx + px * 2), oy + gy + py * 2, C['gold'])
    # 刃（下の縁を暗く）
    for i in range(2, BLADE + 1):
        bx, by = hx + ux * i, hy + uy * i
        cv.set(X(bx), oy + by, C['steel'] if i < BLADE else C['iron_edge'])
        if i < BLADE - 1:
            cv.set(X(bx + px * 0.6), oy + by + py * 0.6, C['steel_dark'])


def _cape(cv, X, oy, d, pose, t, up):
    """マント：肩から足首へ。後ろ（-d）へ広がり、速さで持ち上がり、裾は破れている"""
    lift = pose['cape_lift']
    top = -20 + up
    bottom = -1
    rows = bottom - top
    for i in range(rows + 1):
        y = top + i
        k = i / rows
        sway = math.sin(t * 2.6 + k * 4.0) * k * (1.0 + lift * 1.5)
        back = lift * (k ** 1.4) * 11 + sway
        rise = -lift * (k ** 1.6) * 6  # 速いほど裾が上がる
        inner = -1 - back
        width = 3 + k * 5 + lift * k * 2
        yy = round(y + rise)
        for j in range(int(width) + 1):
            lx = inner - j
            col = round(lx * 7 + i * 3)
            # 破れた裾：下の3行は、ところどころ欠ける
            if i > rows - 3 and (col * 2654435761 >> 5) % 5 < (i - (rows - 3)) + 1:
                continue
            if j >= width - 1 or (i > rows - 2):
                color = C['cape_dark']
            elif (round(lx) * 5 + i * 3) % 17 == 0 and i % 3 != 2:
                color = C['cape_vein']  # 金糸の葉脈
            else:
                color = C['cape'] if (j + i) % 5 else C['cape_dark']
            cv.set(X(lx), oy + yy, color)
    # 首の後ろの頭巾
    for j in range(3):
        cv.set(X(-1 - j), oy + top - 1, C['cape_dark'])
        cv.set(X(-2 - j), oy + top, C['cape'])


def draw_fallen(cv, ox, oy, d, t):
    """倒れた騎士：うつ伏せ、王冠は少し先に転がり、剣は手もとに"""
    w = len(FALLEN[0])
    x = ox - w // 2 if d > 0 else ox - w // 2
    cv.sprite(FALLEN, PAL, x, oy - len(FALLEN), flip=d < 0)
    cx = ox + (w // 2 + 3) * d
    cv.sprite(FALLEN_CROWN, PAL, cx - 2, oy - 2, flip=d < 0)
    cv.line(ox - 6 * d, oy - 1, ox + 8 * d, oy - 1, C['steel'])
    cv.set(ox - 7 * d, oy - 1, C['gold'])


# ── 動き：状態と時間から、ポーズを作る ──

def pose_for(state, t, timer, speed, combo, attack_progress, dodge_progress):
    p = default_pose()
    p['cape_lift'] = min(1.0, speed / 60)
    if state == 'idle':
        breathe = math.sin(t * 2.2)
        p['bob'] = 1 if breathe > 0.6 else 0
        p['sword'] = 72 + breathe * 3
        p['back_hand'] = (-3, -11 + (1 if breathe > 0.6 else 0))
    elif state == 'walk':
        phase = t * 9.0
        s = math.sin(phase)
        p['feet'] = ((-3.5 * s - 0.5, -max(0.0, math.cos(phase)) * 1.6), (3.5 * s + 0.5, -max(0.0, -math.cos(phase)) * 1.6))
        p['bob'] = 1 if abs(math.cos(phase)) > 0.7 else 0
        p['lean'] = 1
        p['sword'] = 55 + s * 8
        p['back_hand'] = (-3 + s * 2, -11)
    elif state == 'attack':
        p['lean'] = 1
        p['feet'] = ((-4, 0), (4, 0))
        p['crouch'] = 1
        k = attack_progress
        # 3段：斜め斬り（上から前下）・横薙ぎ（後ろから前）・振り下ろし（頭上から地面へ）
        if combo == 0:
            p['sword'] = _swing(k, -110, 45)
        elif combo == 1:
            p['sword'] = _swing(k, 170, -5) if k < 0.999 else -5
            p['hand'] = None
        else:
            p['sword'] = _swing(k, -100, 80)
            p['crouch'] = 1 + (2 if k > 0.45 else 0)
        p['back_hand'] = (-4, -12)
    elif state == 'dodge':
        k = dodge_progress
        p['crouch'] = 5 if 0.15 < k < 0.85 else 2
        p['lean'] = 2
        p['feet'] = ((-4, 0), (3, 0))
        p['sword'] = 20
        p['head_bow'] = 1
        p['cape_lift'] = 1.0
    elif state == 'hurt':
        p['lean'] = -1
        p['feet'] = ((-3, 0), (2, 0))
        p['sword'] = 95
        p['head_bow'] = -1
    elif state == 'kneel':
        k = min(1.0, timer / 0.6)
        p['crouch'] = round(5 * k)
        p['feet'] = ((-5, 0), (3, 0))
        p['sword'] = 88
        p['hand'] = (2, 4)
        p['head_bow'] = 1 if k > 0.5 else 0
    return p


def _swing(k, start, end):
    """溜め（前半ゆっくり）→ 一気に振り抜く（中盤）→ 余韻"""
    if k < 0.3:
        e = (k / 0.3) * 0.12
    elif k < 0.55:
        e = 0.12 + ((k - 0.3) / 0.25) * 0.83
    else:
        e = 0.95 + ((k - 0.55) / 0.45) * 0.05
    return start + (end - start) * e
