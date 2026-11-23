# 景色：夕暮れの空・月・山並み・丘の上の古城・霧・針葉樹の森・遺跡の柱・草地。
# 奥の層ほどカメラに対してゆっくり動く（視差）。各層は前もって「同じ色の横の並び」にまとめておき、毎フレームは切り貼りするだけ。
import math
import random
from .palette import hexint, mix, dither

SKY = [(0.0, '#0c0e1e'), (0.35, '#241c3c'), (0.62, '#5a3450'), (0.78, '#a8584a'), (0.88, '#d8884e')]


class Layer:
    def __init__(self, width, height, parallax, drift=0.0):
        self.width = width
        self.height = height
        self.parallax = parallax
        self.drift = drift
        self.grid = [[None] * width for _ in range(height)]
        self.runs = []

    def set(self, x, y, color):
        if 0 <= y < self.height:
            self.grid[y][x % self.width] = color

    def column(self, x, top, bottom, color):
        for y in range(max(0, int(top)), min(self.height, int(bottom))):
            self.grid[y][x % self.width] = color

    def bake(self):
        """行ごとに、同じ色の連続を (始まり, 終わり, 色) にまとめる"""
        self.runs = []
        for row in self.grid:
            runs = []
            x = 0
            while x < self.width:
                color = row[x]
                if color is None:
                    x += 1
                    continue
                start = x
                while x < self.width and row[x] == color:
                    x += 1
                runs.append((start, x, color))
            self.runs.append(runs)
        self.grid = None
        return self

    def draw(self, cv, cam_x, t):
        offset = int(cam_x * self.parallax + t * self.drift) % self.width
        w = cv.w
        for y, runs in enumerate(self.runs):
            if not runs or y >= cv.h:
                continue
            for start, end, color in runs:
                for base in (-offset, self.width - offset):
                    a = start + base
                    b = end + base
                    if b <= 0 or a >= w:
                        continue
                    cv.span(y, a, b, color)


class World:
    def __init__(self, w, h, world_w, seed=7):
        self.w = w
        self.h = h
        self.world_w = world_w
        self.ground_y = h - 9
        self.horizon = int(h * 0.62)
        rng = random.Random(seed)
        self.sky = self._sky()
        self.stars = [(rng.randrange(w), rng.randrange(int(h * 0.4)), rng.random() * 6.28) for _ in range(w // 6)]
        self.layers = [
            self._mountains(rng),
            self._castle(rng),
            self._mist(rng),
            self._forest(rng, parallax=0.32, color='#1a2024', edge='#2a3036', count=0.18, tall=0.32, base=self.horizon + 6),
            self._forest(rng, parallax=0.55, color='#10161a', edge='#1c262a', count=0.12, tall=0.42, base=self.ground_y - 2),
            self._ruins(rng),
            self._ground(rng),
        ]
        self.front = self._foreground(rng)
        self.fireflies = [(rng.random() * world_w, self.ground_y - 4 - rng.random() * 18, rng.random() * 6.28) for _ in range(world_w // 14)]

    # ── 空：上から下へのグラデーションを網点でなめらかに ──
    def _sky(self):
        px = []
        stops = [(p, hexint(c)) for p, c in SKY]
        for y in range(self.h):
            k = y / max(1, self.horizon)
            for i in range(len(stops) - 1):
                if stops[i][0] <= k <= stops[i + 1][0]:
                    a, b = stops[i], stops[i + 1]
                    break
            else:
                a = b = stops[-1]
            span = (b[0] - a[0]) or 1
            t = (k - a[0]) / span
            # 4段に分けて、段の間を網点で混ぜる
            steps = 4
            level = t * steps
            lo = int(level)
            frac = level - lo
            c_lo = mix(a[1], b[1], min(1.0, lo / steps))
            c_hi = mix(a[1], b[1], min(1.0, (lo + 1) / steps))
            for x in range(self.w):
                px.append(c_hi if dither(x, y, frac) else c_lo)
        # 月（右上）と、まわりの光の輪
        mx, my, r = int(self.w * 0.78), int(self.h * 0.2), max(3, self.h // 14)
        moon, glow = hexint('#f2dcae'), hexint('#7a5a6a')
        for y in range(my - r * 3, my + r * 3):
            for x in range(mx - r * 3, mx + r * 3):
                if not (0 <= x < self.w and 0 <= y < self.h):
                    continue
                d = math.hypot(x - mx, y - my)
                if d <= r:
                    shade = hexint('#d8c090') if (x - mx) + (y - my) > r * 0.6 else moon
                    px[y * self.w + x] = shade
                elif d < r * 2.6 and dither(x, y, (1 - (d - r) / (r * 1.6)) * 0.55):
                    px[y * self.w + x] = mix(px[y * self.w + x], glow, 0.7)
        return px

    def _mountains(self, rng):
        width = self.w * 3
        layer = Layer(width, self.h, 0.06)
        far, near, snow = hexint('#2e2442'), hexint('#3a2c4e'), hexint('#6a5a7a')
        p1, p2 = rng.random() * 6, rng.random() * 6
        for x in range(width):
            u = x / width * math.tau
            h1 = self.horizon - 10 - (math.sin(u * 3 + p1) * 6 + math.sin(u * 7 + p2) * 3 + math.sin(u * 17) * 1.5) - 4
            h2 = self.horizon - 3 - (math.sin(u * 5 + p2) * 4 + math.sin(u * 11 + p1) * 2)
            layer.column(x, h1, self.horizon + 6, far)
            layer.set(x, int(h1), snow if math.sin(u * 3 + p1) > 0.55 else far)
            layer.column(x, h2, self.horizon + 6, near)
        return layer.bake()

    def _castle(self, rng):
        """丘の上の古城：塔・尖った屋根・胸壁・灯りのともる窓"""
        width = self.w * 3
        layer = Layer(width, self.h, 0.14)
        hill, wall, roof, lit = hexint('#1e1828'), hexint('#18131f'), hexint('#120e18'), hexint('#f0a040')
        cx = int(self.w * 0.62)
        base = self.horizon + 2
        for x in range(width):
            dx = (x - cx) / (self.w * 0.22)
            top = base - max(0.0, 1 - dx * dx) * 10
            layer.column(x, top, self.horizon + 8, hill)
        top_of_hill = base - 10
        # 城壁と胸壁
        for x in range(cx - 18, cx + 19):
            layer.column(x, top_of_hill - 9, top_of_hill + 1, wall)
            if x % 3 == 0:
                layer.column(x, top_of_hill - 11, top_of_hill - 9, wall)
        # 塔（高さの違う4本）と尖った屋根
        for tx, th, tw in ((cx - 16, 18, 5), (cx - 4, 26, 6), (cx + 6, 21, 5), (cx + 15, 15, 4)):
            for x in range(tx - tw // 2, tx + tw - tw // 2):
                layer.column(x, top_of_hill - th, top_of_hill, wall)
            for i in range(tw + 4):
                layer.column(tx, top_of_hill - th - i, top_of_hill - th - i + 1, roof)
                for k in range(-(tw + 4 - i) // 3, (tw + 4 - i) // 3 + 1):
                    layer.set(tx + k, top_of_hill - th - i, roof)
            # 窓（いくつかに灯り）
            for wy in range(top_of_hill - th + 4, top_of_hill - 3, 4):
                if rng.random() < 0.55:
                    layer.set(tx, wy, lit)
        return layer.bake()

    def _mist(self, rng):
        width = self.w * 2
        layer = Layer(width, self.h, 0.3, drift=1.5)
        color = hexint('#8a7890')
        for y in range(self.horizon - 2, self.horizon + 10):
            k = 1 - abs(y - (self.horizon + 3)) / 7
            for x in range(width):
                wave = 0.5 + 0.5 * math.sin(x / width * math.tau * 3 + y * 0.7)
                if dither(x, y, max(0.0, k) * 0.45 * wave):
                    layer.set(x, y, color)
        return layer.bake()

    def _forest(self, rng, parallax, color, edge, count, tall, base):
        width = self.w * 3
        layer = Layer(width, self.h, parallax)
        color, edge = hexint(color), hexint(edge)
        trunk = hexint('#0c0e10')
        x = 0
        while x < width:
            height = int(self.h * tall * (0.6 + rng.random() * 0.5))
            half = max(3, height // 4)
            top = base - height
            for y in range(top, base):
                k = (y - top) / height
                # 段になった針葉樹の枝
                tier = (y - top) % max(3, height // 5)
                spread = int(half * k * 1.1) + (1 if tier < 2 else 0)
                for dx in range(-spread, spread + 1):
                    layer.set(x + dx, y, edge if dx == -spread and y % 2 == 0 else color)
            layer.column(x, base - 2, base + 3, trunk)
            x += max(4, int(half * 1.6 + rng.random() * (1 / count)))
        # 木の根元から地面までを森の色で埋める（木の間から夕焼けが見えないように）
        for xx in range(width):
            layer.column(xx, base, self.ground_y + 1, color)
        return layer.bake()

    def _ruins(self, rng):
        """遺跡の柱（ところどころ折れて、苔むしている）"""
        width = self.world_w + self.w
        layer = Layer(width, self.h, 0.82)
        stone, stone_hi, moss = hexint('#3a3a44'), hexint('#585864'), hexint('#3a5030')
        base = self.ground_y + 1
        x = 30
        while x < width:
            height = 10 + rng.randrange(14)
            broken = rng.random() < 0.5
            for y in range(base - height, base):
                for dx in range(4):
                    if broken and y == base - height and dx in (0, 3):
                        continue
                    c = stone_hi if dx == 0 else stone
                    if (y * 3 + dx * 5) % 7 == 0 and y > base - height + 2:
                        c = moss
                    layer.set(x + dx, y, c)
            layer.column(x - 1, base - height, base - height + 1, stone_hi)
            layer.column(x + 4, base - height, base - height + 1, stone_hi)
            x += 60 + rng.randrange(70)
        return layer.bake()

    def _ground(self, rng):
        width = self.world_w + self.w
        layer = Layer(width, self.h, 1.0)
        earth, earth_dark = hexint('#2a2218'), hexint('#1c160f')
        grass, grass_hi, blade = hexint('#3e5a2c'), hexint('#5a7a38'), hexint('#2e4422')
        stone, flower = hexint('#5a5660'), hexint('#e8e4f0')
        g = self.ground_y
        for x in range(width):
            layer.column(x, g + 1, self.h, earth)
            for y in range(g + 2, self.h):
                if rng.random() < 0.08:
                    layer.set(x, y, earth_dark)
            layer.set(x, g, grass_hi if rng.random() < 0.3 else grass)
            layer.set(x, g + 1, grass)
            if rng.random() < 0.35:
                for k in range(1, 2 + rng.randrange(3)):
                    layer.set(x, g - k, blade if k > 1 else grass)
            if rng.random() < 0.02:
                layer.set(x, g - 1, flower)
            if rng.random() < 0.015:
                for dx in range(3):
                    layer.set(x + dx, g + 2 + rng.randrange(3), stone)
        return layer.bake()

    def _foreground(self, rng):
        width = self.world_w + self.w
        layer = Layer(width, self.h, 1.25)
        dark = hexint('#0c120a')
        x = 0
        while x < width:
            h = 2 + rng.randrange(5)
            for k in range(h):
                layer.set(x + (k // 3), self.h - 1 - k, dark)
            x += 1 + rng.randrange(4)
        return layer.bake()

    def draw_back(self, cv, cam_x, t):
        cv.px[:] = self.sky
        cv.text = {}
        star = hexint('#e8e8ff')
        for sx, sy, ph in self.stars:
            if math.sin(t * 1.7 + ph) > 0.2:
                cv.set(sx, sy, star)
        for layer in self.layers:
            layer.draw(cv, cam_x, t)
        # 蛍（地面の少し上を漂う）
        glow = hexint('#d8f080')
        for fx, fy, ph in self.fireflies:
            x = fx + math.sin(t * 0.7 + ph) * 6 - cam_x
            y = fy + math.sin(t * 1.3 + ph * 2) * 2
            if math.sin(t * 2.3 + ph * 3) > 0.3:
                cv.set(x, y, glow)

    def draw_front(self, cv, cam_x, t):
        self.front.draw(cv, cam_x, t)
