# 戦いのルール：見下ろしの平面（x が左右、y が奥行き＝画面の上下）で、主人公と結晶獣が動く。
# 画面にも入力にも依存しない（テストできる）。単位はピクセルと秒。
# 起きたことは events に積み、見た目（効果・数字・揺れ）は game.py が受け持つ。
import math
import random

# ── 主人公 ──
WALK_SPEED = 44
MAX_HP = 100
MAX_STAMINA = 100
STAMINA_REGEN = 35
REGEN_DELAY = 0.4
DODGE_TIME = 0.38
DODGE_INVULNERABLE = 0.28
DODGE_SPEED = 120
DODGE_COST = 25
HURT_TIME = 0.35
COMBO_WINDOW = 0.35
REACH = 24  # 剣の届く距離（足もとの中心から）
ARC = math.radians(75)  # 剣の扇の半分の角度
ATTACKS = (
    # 長さ, 当たり始め, 当たり終わり, 威力
    (0.42, 0.13, 0.24, 10),
    (0.42, 0.11, 0.22, 12),
    (0.56, 0.20, 0.34, 22),
)
PLAYER_RADIUS = 4

# ── 結晶獣 ──
BEAST_HP = 360
BODY_RX = 30  # 足もとの楕円（左右）
BODY_RY = 9  # 足もとの楕円（奥行き）
BEAST_SPEED = 16
SLAM_WIND = 0.9
SLAM_RADIUS = 22  # 頭の前の円
SLAM_DAMAGE = 28
CHARGE_WIND = 0.8
CHARGE_SPEED = 150
CHARGE_DAMAGE = 25
CHARGE_WIDTH = 16
RAIN_WIND = 1.0
RAIN_RADIUS = 9
RAIN_DAMAGE = 20
STAGGER_DAMAGE = 60
STAGGER_TIME = 1.6


def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


def inside_body(px, py, beast, margin=0.0):
    """足もとの楕円（少し広げたもの）の中か"""
    dx = (px - beast.x) / (BODY_RX + margin)
    dy = (py - beast.y) / (BODY_RY + margin)
    return dx * dx + dy * dy <= 1.0


class Player:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.facing = 0.0  # 向き（ラジアン、0 が右、π/2 が画面の下＝手前）
        self.hp = MAX_HP
        self.stamina = float(MAX_STAMINA)
        self.since_stamina = REGEN_DELAY
        self.state = 'idle'
        self.timer = 0.0
        self.combo = 0
        self.next_combo = 0
        self.combo_left = 0.0
        self.queued = False
        self.swing_id = 0
        self.dodge = (0.0, 1.0)
        self.knock = (0.0, 0.0)
        self.speed = 0.0
        self.move = (0.0, 0.0)

    @property
    def invulnerable(self):
        return self.state == 'dodge' and self.timer < DODGE_INVULNERABLE or self.state == 'dead'

    def attack_progress(self):
        if self.state != 'attack':
            return 0.0
        return min(1.0, self.timer / ATTACKS[self.combo][0])

    def hitting(self):
        if self.state != 'attack':
            return False
        _, start, end, _ = ATTACKS[self.combo]
        return start <= self.timer <= end


class Beast:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.side = -1  # 絵の向き（-1 で左向き）
        self.hp = BEAST_HP
        self.state = 'idle'
        self.timer = 1.2
        self.recent_damage = 0.0
        self.recent_timer = 0.0
        self.markers = []  # 結晶の雨：[x, y, 残り時間]
        self.charge_dir = (1.0, 0.0)
        self.charge_hit = False
        self.flash = 0.0
        self.dead_time = 0.0
        self.moving = False

    @property
    def enraged(self):
        return self.hp <= BEAST_HP / 2

    def head(self):
        return self.x + (BODY_RX + 4) * self.side, self.y

    def slam_center(self):
        hx, hy = self.head()
        return hx + 14 * self.side, hy + 2


class Battle:
    def __init__(self, width, height, seed=1, obstacles=()):
        self.width = width
        self.height = height
        self.obstacles = list(obstacles)  # 柱などの丸い障害物：(x, y, 半径)
        self.rng = random.Random(seed)
        self.player = Player(width * 0.3, height * 0.6)
        self.beast = Beast(width * 0.62, height * 0.45)
        self.events = []
        self.time = 0.0
        self.outcome = None
        self.hit_swings = set()
        self.margin = 14

    def update(self, dt, move=(0, 0), attack=False, dodge=False):
        self.events = []
        self.time += dt
        self._update_player(dt, move, attack, dodge)
        self._update_beast(dt)
        self._resolve()
        return self.events

    # ── 主人公 ──
    def _update_player(self, dt, move, attack, dodge):
        p = self.player
        mx, my = move
        length = math.hypot(mx, my)
        if length > 1:
            mx, my = mx / length, my / length
            length = 1.0
        p.move = (mx, my)
        p.timer += dt
        p.since_stamina += dt
        p.speed = 0.0
        if p.state == 'dead':
            return

        if dodge and p.state not in ('dodge', 'hurt') and p.stamina >= DODGE_COST:
            p.state = 'dodge'
            p.timer = 0.0
            p.stamina -= DODGE_COST
            p.since_stamina = 0.0
            if length > 0.1:
                p.dodge = (mx, my)
            else:
                p.dodge = (-math.cos(p.facing), -math.sin(p.facing))  # 入力がなければ後ろへ
            p.next_combo = 0
            p.queued = False
            self.events.append(('dodge', p.x, p.y))

        if attack:
            if p.state in ('idle', 'walk'):
                if p.combo_left <= 0:
                    p.next_combo = 0
                self._start_attack()
            elif p.state == 'attack':
                p.queued = True

        nx, ny = p.x, p.y
        if p.state == 'attack':
            length_t = ATTACKS[p.combo][0]
            # 振る間は、わずかに前へ踏み込む
            if p.timer < length_t * 0.4:
                nx += math.cos(p.facing) * 14 * dt
                ny += math.sin(p.facing) * 14 * dt
            if p.timer >= length_t:
                last = p.combo == len(ATTACKS) - 1
                if p.queued and not last:
                    self._start_attack()
                else:
                    p.state = 'idle'
                    p.combo_left = COMBO_WINDOW
                    if last:
                        p.next_combo = 0
                    p.queued = False
        elif p.state == 'dodge':
            nx += p.dodge[0] * DODGE_SPEED * dt
            ny += p.dodge[1] * DODGE_SPEED * dt
            p.speed = DODGE_SPEED
            if p.timer >= DODGE_TIME:
                p.state = 'idle'
        elif p.state == 'hurt':
            nx += p.knock[0] * dt
            ny += p.knock[1] * dt
            p.knock = (p.knock[0] * 0.85, p.knock[1] * 0.85)
            if p.timer >= HURT_TIME:
                p.state = 'idle'
        else:
            p.combo_left -= dt
            if length > 0.1:
                p.facing = math.atan2(my, mx)
                nx += mx * WALK_SPEED * dt
                ny += my * WALK_SPEED * dt
                p.speed = WALK_SPEED * length
                p.state = 'walk'
            else:
                p.state = 'idle'

        p.x, p.y = self._clamp(nx, ny)
        if p.state != 'dodge' and p.since_stamina >= REGEN_DELAY:
            p.stamina = min(MAX_STAMINA, p.stamina + STAMINA_REGEN * dt)

    def _clamp(self, x, y):
        m = self.margin
        x = max(m, min(self.width - m, x))
        y = max(m + 10, min(self.height - m, y))
        for ox, oy, r in self.obstacles:
            dx, dy = x - ox, y - oy
            d = math.hypot(dx, dy)
            limit = r + PLAYER_RADIUS
            if d < limit:
                if d < 1e-6:
                    dx, dy, d = 1.0, 0.0, 1.0
                x, y = ox + dx / d * limit, oy + dy / d * limit
        return x, y

    def _start_attack(self):
        p = self.player
        p.state = 'attack'
        p.timer = 0.0
        p.combo = p.next_combo
        p.next_combo = (p.combo + 1) % len(ATTACKS)
        p.queued = False
        p.swing_id += 1
        # 振り始めに向きを決める：入力があればその向き、なければ近くの結晶獣の方
        b = self.beast
        mx, my = p.move
        if math.hypot(mx, my) > 0.1:
            p.facing = math.atan2(my, mx)
        elif b.state != 'dead' and math.hypot(b.x - p.x, b.y - p.y) < 80:
            p.facing = math.atan2(b.y - p.y, b.x - p.x)
        self.events.append(('swing', p.combo))

    # ── 結晶獣 ──
    def _update_beast(self, dt):
        b = self.beast
        p = self.player
        b.timer -= dt
        b.flash = max(0.0, b.flash - dt)
        b.recent_timer -= dt
        b.moving = False
        if b.recent_timer <= 0:
            b.recent_damage = 0.0
        speedup = 0.72 if b.enraged else 1.0

        for marker in b.markers:
            marker[2] -= dt
        for marker in [m for m in b.markers if m[2] <= 0]:
            b.markers.remove(marker)
            self.events.append(('impact', marker[0], marker[1]))
            if math.hypot(p.x - marker[0], p.y - marker[1]) <= RAIN_RADIUS and not p.invulnerable:
                self._hurt_player(RAIN_DAMAGE, marker[0], marker[1])

        if b.state == 'dead':
            b.dead_time += dt
            return
        if b.state in ('idle', 'approach'):
            if p.state != 'dead':
                b.side = 1 if p.x > b.x else -1
            hx, hy = b.head()
            dist = math.hypot(p.x - hx, p.y - hy)
            if dist > 20 and p.state != 'dead':
                b.state = 'approach'
                # 頭が主人公に届く位置へ寄る
                tx, ty = p.x - (BODY_RX + 10) * b.side, p.y
                dx, dy = tx - b.x, ty - b.y
                d = math.hypot(dx, dy) or 1
                speed = BEAST_SPEED * (1.3 if b.enraged else 1.0)
                b.x, b.y = self._clamp_beast(b.x + dx / d * speed * dt, b.y + dy / d * speed * dt)
                b.moving = True
            else:
                b.state = 'idle'
            if b.timer <= 0 and p.state != 'dead':
                self._choose_attack(dist, speedup)
        elif b.state == 'slam_wind':
            if b.timer <= 0:
                b.state = 'slam'
                b.timer = 0.45
                cx, cy = b.slam_center()
                self.events.append(('slam', cx, cy))
                if math.hypot(p.x - cx, (p.y - cy) * 1.3) <= SLAM_RADIUS and not p.invulnerable:
                    self._hurt_player(SLAM_DAMAGE, cx, cy)
        elif b.state == 'charge_wind':
            if b.timer <= 0:
                b.state = 'charge'
                b.charge_hit = False
                b.timer = 2.5
        elif b.state == 'charge':
            ux, uy = b.charge_dir
            nx, ny = b.x + ux * CHARGE_SPEED * dt, b.y + uy * CHARGE_SPEED * dt
            b.moving = True
            if not b.charge_hit and inside_body(p.x, p.y, b, margin=3) and not p.invulnerable:
                b.charge_hit = True
                self._hurt_player(CHARGE_DAMAGE, b.x, b.y)
            cx, cy = self._clamp_beast(nx, ny)
            blocked = abs(cx - nx) > 1e-6 or abs(cy - ny) > 1e-6
            b.x, b.y = cx, cy
            past = (p.x - b.x) * ux + (p.y - b.y) * uy < -50
            if past or blocked or b.timer <= 0:
                b.state = 'recover'
                b.timer = 0.8
                self.events.append(('stomp', b.x, b.y))
        elif b.state == 'rain_wind':
            if b.timer <= 0:
                b.state = 'recover'
                b.timer = 0.6
        elif b.state in ('slam', 'recover'):
            if b.timer <= 0:
                b.state = 'idle'
                b.timer = self.rng.uniform(0.7, 1.3) * speedup
        elif b.state == 'stagger':
            if b.timer <= 0:
                b.state = 'idle'
                b.timer = 0.6

    def _clamp_beast(self, x, y):
        m = self.margin + BODY_RX
        return max(m, min(self.width - m, x)), max(self.margin + 24, min(self.height - self.margin - 4, y))

    def _choose_attack(self, dist, speedup):
        b = self.beast
        p = self.player
        roll = self.rng.random()
        if dist < 30 and roll < 0.6:
            b.state = 'slam_wind'
            b.timer = SLAM_WIND * speedup
        elif roll < 0.55 or dist > 90:
            b.state = 'charge_wind'
            b.timer = CHARGE_WIND * speedup
            dx, dy = p.x - b.x, p.y - b.y
            d = math.hypot(dx, dy) or 1
            b.charge_dir = (dx / d, dy / d)
            b.side = 1 if dx > 0 else -1
        else:
            b.state = 'rain_wind'
            b.timer = 0.7
            count = 6 if b.enraged else 4
            spots = [(p.x, p.y)]
            for _ in range(count - 1):
                a = self.rng.uniform(0, math.tau)
                r = self.rng.uniform(16, 50)
                spots.append((p.x + math.cos(a) * r, p.y + math.sin(a) * r * 0.8))
            for i, (x, y) in enumerate(spots):
                x, y = self._clamp(x, y)
                b.markers.append([x, y, RAIN_WIND * speedup + i * 0.1])
        self.events.append(('warn', b.state))

    def _hurt_player(self, damage, sx, sy):
        p = self.player
        if p.state == 'dead':
            return
        p.hp = max(0, p.hp - damage)
        dx, dy = p.x - sx, p.y - sy
        d = math.hypot(dx, dy) or 1
        p.knock = (dx / d * 80, dy / d * 80)
        p.queued = False
        p.next_combo = 0
        self.events.append(('player_hurt', damage, p.x, p.y))
        if p.hp == 0:
            p.state = 'dead'
            p.timer = 0.0
            self.outcome = 'lost'
            self.events.append(('player_dead',))
        else:
            p.state = 'hurt'
            p.timer = 0.0

    def _resolve(self):
        p, b = self.player, self.beast
        if p.hitting() and p.swing_id not in self.hit_swings and b.state != 'dead':
            dx, dy = b.x - p.x, b.y - p.y
            ahead = abs(wrap(math.atan2(dy, dx) - p.facing)) <= ARC
            tip_x = p.x + math.cos(p.facing) * REACH * 0.7
            tip_y = p.y + math.sin(p.facing) * REACH * 0.7
            touching = inside_body(tip_x, tip_y, b, margin=6)
            if inside_body(p.x, p.y, b, margin=REACH) and (ahead or touching):
                self.hit_swings.add(p.swing_id)
                damage = ATTACKS[p.combo][3] * (1.5 if b.state == 'stagger' else 1.0)
                b.hp = max(0, b.hp - damage)
                b.flash = 0.08
                b.recent_damage += damage
                b.recent_timer = 2.5
                hx = p.x + math.cos(p.facing) * (REACH - 6)
                hy = p.y + math.sin(p.facing) * (REACH - 6)
                self.events.append(('beast_hurt', damage, hx, hy))
                if b.hp == 0:
                    b.state = 'dead'
                    b.markers = []
                    if self.outcome is None:
                        self.outcome = 'won'
                    self.events.append(('beast_dead',))
                elif b.recent_damage >= STAGGER_DAMAGE and b.state not in ('stagger', 'charge'):
                    b.state = 'stagger'
                    b.timer = STAGGER_TIME
                    b.recent_damage = 0.0
                    b.markers = []
                    self.events.append(('stagger',))
        # 主人公は結晶獣の体の中に入れない（突進中は通り抜け、当たり判定だけ）
        if b.state not in ('charge', 'dead') and p.state != 'dead' and inside_body(p.x, p.y, b, margin=PLAYER_RADIUS):
            dx = (p.x - b.x) / (BODY_RX + PLAYER_RADIUS)
            dy = (p.y - b.y) / (BODY_RY + PLAYER_RADIUS)
            d = math.hypot(dx, dy) or 1
            p.x = b.x + dx / d * (BODY_RX + PLAYER_RADIUS + 0.5)
            p.y = b.y + dy / d * (BODY_RY + PLAYER_RADIUS + 0.5)
            p.x, p.y = self._clamp(p.x, p.y)


def beast_pose(beast, t):
    """結晶獣の見た目のポーズ（beast.draw に渡す）"""
    s = beast.state
    pose = {'glow': 0.3 + 0.3 * math.sin(t * 3), 'stride': 1.0 if beast.moving else 0.0, 'bob': 0}
    if s == 'slam_wind':
        k = 1 - max(0.0, beast.timer) / SLAM_WIND
        pose['lift'] = min(1.0, k * 1.4)
        pose['glow'] = 0.6 + 0.4 * math.sin(t * 20)
    elif s == 'slam':
        pose['bob'] = 1 if beast.timer > 0.35 else 0
    elif s == 'charge_wind':
        pose['lower'] = 1.0
        pose['glow'] = 1.0
    elif s == 'charge':
        pose['lower'] = 0.6
        pose['stride'] = 2.2
    elif s == 'rain_wind':
        pose['glow'] = 1.0
        pose['lift'] = 0.3
    elif s == 'stagger':
        pose['lower'] = 1.0
        pose['bob'] = 1
        pose['glow'] = 0.0
    elif s == 'dead':
        pose['crumble'] = min(1.0, beast.dead_time / 2.0)
        pose['glow'] = 0.0
    pose['flash'] = beast.flash > 0
    return pose
