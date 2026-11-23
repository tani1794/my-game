# 見下ろしの戦いの場：月夜の森の空き地にある、古い石畳の円形の広場。
# 地面（草・土・石畳・花・結晶の欠片・木の影）は前もって1枚の絵にしておき、毎フレーム見える範囲を切り出す。
# 木と柱は「立っている物」として、足もとの奥行き（y）の順に、騎士や結晶獣と一緒に重ねて描く。
import math
import random

from .palette import C, dither, hexint, mix

DEPTH = 0.75  # 地面の奥行きを画面では 0.75 倍に縮める（斜め上から見下ろす）

GRASS = [hexint(c) for c in ('#141e14', '#18241a', '#1c2a1c', '#22321f')]
DIRT = [hexint(c) for c in ('#2a2219', '#30271c', '#3a2f22')]
STONE = [hexint(c) for c in ('#3c3c46', '#46464f', '#50505a')]
GROUT = hexint('#22222a')
MOSS = hexint('#2e4428')


def _tree_pixels(rng, height):
    """針葉樹（斜め上から）：段になった枝、左上に月明かり、幹は根元だけ見える"""
    pixels = []
    dark, mid, light = hexint('#0c1a14'), hexint('#14281e'), hexint('#244032')
    edge = hexint('#3a5a44')
    trunk = hexint('#2a1c14')
    for y in range(-3, 0):
        for x in (-1, 0):
            pixels.append((x, y, trunk))
    tiers = 4
    tier_h = max(3, height // tiers)
    for tier in range(tiers):
        base = -3 - tier * (tier_h - 1)
        radius = max(2, int((height / 2.2) * (1 - tier / (tiers + 0.6))))
        for y in range(base - tier_h, base + 1):
            k = (y - (base - tier_h)) / tier_h  # 段の上が0、下が1
            half = radius * (0.35 + 0.65 * k)
            for x in range(int(-half), int(half) + 1):
                if x < -half * 0.3 and k < 0.7:
                    color = light if (x + y) % 3 else edge
                elif x > half * 0.4 or k > 0.85:
                    color = dark
                else:
                    color = mid
                pixels.append((x, y, color))
    top = -3 - tiers * (tier_h - 1) - tier_h
    pixels.append((0, top - 1, edge))
    return pixels


def _pillar_pixels(rng):
    """折れた石柱：上の面は明るく、手前の面は暗く、苔"""
    top_c, face, face_dark = hexint('#6a6a76'), hexint('#4a4a56'), hexint('#34343e')
    height = 8 + rng.randrange(8)
    pixels = []
    for y in range(-height, 1):
        for x in range(-3, 4):
            c = face_dark if x >= 2 else face
            if (x * 5 + y * 3) % 9 == 0 and y > -height + 2:
                c = MOSS
            pixels.append((x, y, c))
    for x in range(-3, 4):
        for y in (-height - 2, -height - 1):
            if not (abs(x) == 3 and y == -height - 2):
                pixels.append((x, y, top_c))
    if rng.random() < 0.5:  # 折れ口のぎざぎざ
        pixels = [(x, y, c) for x, y, c in pixels if not (y <= -height - 1 and (x + 7) % 3 == 0)]
    return pixels, height


class Field:
    def __init__(self, view_w, view_h, seed=7):
        self.view_w = view_w
        self.view_h = view_h
        self.width = max(view_w * 2, 300)  # 地面の広さ（ゲームの単位）
        self.height = max(int(view_h / DEPTH * 2.2), 200)
        self.screen_h = int(self.height * DEPTH)
        rng = random.Random(seed)
        self.center = (self.width * 0.5, self.height * 0.52)
        self.props = []  # (x, y, pixels, 名前)
        self.obstacles = []
        self._place(rng)
        self.ground = self._ground(rng)
        self.fog = [(rng.random() * self.width, rng.random() * self.screen_h, 10 + rng.random() * 18, rng.random() * 6.28) for _ in range(10)]
        self.motes = [(rng.random() * self.width, rng.random() * self.screen_h, rng.random() * 6.28) for _ in range(self.width // 10)]

    # ── 配置：周りを木で囲み、広場の縁に柱 ──
    def _place(self, rng):
        cx, cy = self.center
        w, h = self.width, self.height
        # 外周の森（奥は密に、手前はまばらに）
        for x in range(-8, w + 8, 9):
            for band, (y0, y1, chance) in enumerate(((0, 26, 0.95), (h - 14, h + 6, 0.55))):
                if rng.random() < chance:
                    y = rng.uniform(y0, y1)
                    self.props.append((x + rng.uniform(-3, 3), y, _tree_pixels(rng, 16 + rng.randrange(10)), 'tree'))
        for y in range(10, h, 10):
            for x0, x1 in ((-6, 22), (w - 22, w + 6)):
                if rng.random() < 0.9:
                    self.props.append((rng.uniform(x0, x1), y + rng.uniform(-3, 3), _tree_pixels(rng, 14 + rng.randrange(10)), 'tree'))
        # 森の中に点々と
        for _ in range(int(w * h / 9000)):
            x, y = rng.uniform(30, w - 30), rng.uniform(40, h - 30)
            if math.hypot((x - cx) / 1.0, (y - cy) / 1.0) > 80:
                self.props.append((x, y, _tree_pixels(rng, 14 + rng.randrange(8)), 'tree'))
                self.obstacles.append((x, y, 3))
        # 広場の縁の折れた柱（7本、ひとつ欠け）
        for i in range(8):
            if i == 5:
                continue
            a = i / 8 * math.tau + 0.2
            x, y = cx + math.cos(a) * 60, cy + math.sin(a) * 48
            pixels, _ = _pillar_pixels(rng)
            self.props.append((x, y, pixels, 'pillar'))
            self.obstacles.append((x, y, 5))

    # ── 地面：前もって1枚の絵に ──
    def _ground(self, rng):
        w, sh = self.width, self.screen_h
        px = [0] * (w * sh)
        cx, cy = self.center
        scy = cy * DEPTH

        def noise(x, y):
            return (math.sin(x * 0.11 + y * 0.07) + math.sin(x * 0.031 - y * 0.05) * 1.3 + math.sin((x + y) * 0.19)) / 3.3

        for y in range(sh):
            gy = y / DEPTH
            for x in range(w):
                n = noise(x, gy) * 0.5 + 0.5
                color = GRASS[min(3, int(n * 3.2 + rng.random() * 0.9))]
                # 広場：外側は土、内側は石畳
                d = math.hypot((x - cx) / 70, (gy - cy) / 56)
                if d < 1.0:
                    t = (1.0 - d) * 4
                    if dither(x, y, min(1.0, t)):
                        color = DIRT[(x * 7 + y * 3) % 3]
                if d < 0.78:
                    edge = d > 0.74
                    tile = ((x // 6) + ((y // 4) % 2) * 3)
                    if x % 6 == 0 or y % 4 == 0:
                        color = GROUT
                    else:
                        color = STONE[(tile * 5 + (y // 4) * 7) % 3]
                        if (x * 13 + y * 7) % 17 == 0:
                            color = MOSS
                    if edge and rng.random() < 0.5:
                        color = DIRT[1]
                px[y * w + x] = color
        # 広場の中央の紋章（円と十字）
        for a in range(0, 360, 2):
            r = math.radians(a)
            for radius in (22, 23):
                x, y = int(cx + math.cos(r) * radius), int(scy + math.sin(r) * radius * DEPTH)
                if 0 <= x < w and 0 <= y < sh:
                    px[y * w + x] = hexint('#6a6070')
        for k in range(-18, 19):
            for x, y in ((int(cx + k), int(scy)), (int(cx), int(scy + k * DEPTH))):
                if 0 <= x < w and 0 <= y < sh:
                    px[y * w + x] = hexint('#5a5262')
        # 草むら・花・小石・光る結晶の欠片
        flower = [hexint('#e8e4f0'), hexint('#b0a0e0'), hexint('#f0d070')]
        for _ in range(w * sh // 25):
            x, y = rng.randrange(w), rng.randrange(1, sh)
            if px[y * w + x] in GRASS:
                px[y * w + x] = GRASS[3]
                px[(y - 1) * w + x] = hexint('#2c4426')
        for _ in range(w * sh // 300):
            x, y = rng.randrange(w), rng.randrange(sh)
            if px[y * w + x] in GRASS:
                px[y * w + x] = rng.choice(flower)
        for _ in range(w * sh // 1800):
            x, y = rng.randrange(2, w - 2), rng.randrange(2, sh - 2)
            for dx, dy, c in ((0, 0, C['crystal']), (0, -1, C['crystal_hi']), (1, 0, C['crystal_dark'])):
                px[(y + dy) * w + x + dx] = c
        # 木と柱の影（右下へ落ちる）
        shade = hexint('#0a100a')
        for x, y, pixels, kind in self.props:
            sx, sy = int(x), int(y * DEPTH)
            rx = 6 if kind == 'tree' else 4
            for yy in range(-1, 3):
                for xx in range(-rx, rx + 3):
                    gx, gy = sx + xx + 1, sy + yy
                    if 0 <= gx < w and 0 <= gy < sh and (xx + yy) % 2 == 0:
                        px[gy * w + gx] = mix(px[gy * w + gx], shade, 0.7)
        return px

    # ── 毎フレーム ──
    def draw_ground(self, cv, cam_x, cam_y):
        w = self.width
        cx, cy = int(cam_x), int(cam_y)
        for row in range(cv.h):
            gy = cy + row
            dst = row * cv.w
            if not 0 <= gy < self.screen_h:
                cv.px[dst:dst + cv.w] = [GRASS[0]] * cv.w
                continue
            src = gy * w
            a = max(0, cx)
            b = min(w, cx + cv.w)
            left = a - cx
            line = [GRASS[0]] * left + self.ground[src + a:src + b]
            line += [GRASS[0]] * (cv.w - len(line))
            cv.px[dst:dst + cv.w] = line
        cv.text = {}

    def props_in_view(self, cam_x, cam_y):
        for x, y, pixels, kind in self.props:
            sx, sy = x - cam_x, y * DEPTH - cam_y
            if -20 < sx < self.view_w + 20 and -4 < sy < self.view_h + 40:
                yield y, (lambda cv, sx=sx, sy=sy, pixels=pixels: self._draw_pixels(cv, sx, sy, pixels))

    @staticmethod
    def _draw_pixels(cv, sx, sy, pixels):
        sx, sy = int(round(sx)), int(round(sy))
        for x, y, c in pixels:
            cv.set(sx + x, sy + y, c)

    def draw_air(self, cv, cam_x, cam_y, t):
        """漂う霧と、光の粒（いちばん手前）"""
        fog = hexint('#6a6a88')
        for fx, fy, r, ph in self.fog:
            x = (fx + t * 3) % self.width - cam_x
            y = fy - cam_y
            if -r < x < cv.w + r and -r < y < cv.h + r:
                for yy in range(int(-r * 0.4), int(r * 0.4) + 1):
                    for xx in range(int(-r), int(r) + 1):
                        k = 1 - math.hypot(xx / r, yy / (r * 0.4))
                        if k > 0 and dither(int(x + xx), int(y + yy), k * 0.22):
                            cv.set(x + xx, y + yy, mix(cv.get(int(x + xx), int(y + yy)) or fog, fog, 0.5))
        glow = hexint('#d8f080')
        for mx, my, ph in self.motes:
            x = mx + math.sin(t * 0.6 + ph) * 8 - cam_x
            y = my + math.sin(t * 1.1 + ph * 2) * 4 - cam_y
            if math.sin(t * 2 + ph * 3) > 0.4:
                cv.set(x, y, glow)
