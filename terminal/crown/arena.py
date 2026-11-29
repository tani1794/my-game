# 「結晶獣と戦う」の場：Web 版と同じ戦いの決まり（story/battle.py）を、見下ろしの森の広場（field.py）に置く。
# 決まりの座標はメートル（x 東・z 南）。画面の単位へは 1m = M ピクセル（結晶獣の絵の長さが Web 版の体の長さになる倍率）
import math

from .story.battle import Battle
from .story.beast_brain import BODY_HALF_LENGTH, body_colliders
from .story.player_actions import ATTACKS, DODGE_TIME

M = 30 / BODY_HALF_LENGTH  # 結晶獣の絵の半分の長さ（30）＝ 体の中心から頭の先（5.35m）
PLAYER_RADIUS = 0.4  # Web 版 src/player.js と同じ
ARENA_RADIUS = 13.6  # 木の輪（14.5m）の内側
PLAYER_START = {'x': 0.0, 'z': 6.0, 'facing': math.pi}  # Web 版 src/main.js の START


class Arena:
    def __init__(self, field, seed=1):
        self.field = field
        self.battle = Battle(seed=seed)
        cx, cy = field.center
        # 広場の柱（画面の単位の円）を、メートルの当たり判定に直す
        self.pillars = [{'x': (ox - cx) / M, 'z': (oy - cy) / M, 'radius': r / M} for ox, oy, r in field.obstacles]
        self.pos = {'x': PLAYER_START['x'], 'z': PLAYER_START['z']}
        self.facing = PLAYER_START['facing']
        self.dead_time = 0.0
        self.beast_flash = 0.0
        self.side = -1  # 結晶獣の絵の向き（-1 左・1 右）
        self.result = self.battle.update(0, {'move': (0, 0), 'facing': self.facing}, self.pos)

    # ── 座標 ──
    def to_field(self, x, z):
        """メートル → 広場の単位（奥行きを縮める前）"""
        cx, cy = self.field.center
        return cx + x * M, cy + z * M

    def to_meters(self, fx, fy):
        cx, cy = self.field.center
        return (fx - cx) / M, (fy - cy) / M

    def colliders(self):
        b = self.result['beast']
        return body_colliders(b['position'], b['facing'])

    # ── 進める ──
    def update(self, dt, keys, move):
        mx, my = move
        intent = {'move': (float(mx), float(my)), 'run': False, 'attack': 'attack' in keys, 'dodge': 'dodge' in keys,
                  'facing': self.facing, 'lockOn': False}
        body = self.colliders()
        r = self.battle.update(dt, intent, self.pos, body)
        self.result = r
        self.facing = r['facing']
        p = r['player']
        step = min(dt, 0.05)
        m = p['move']
        if m['speed'] > 0:
            nx = self.pos['x'] + m['x'] * m['speed'] * step
            nz = self.pos['z'] + m['z'] * m['speed'] * step
            # 斜めの壁ぞいに滑れるよう、x と z を別々に試す
            for tx, tz in ((nx, nz), (nx, self.pos['z']), (self.pos['x'], nz)):
                if self._can_move(tx, tz):
                    self.pos = {'x': tx, 'z': tz}
                    break
        self.pos = self._inside_ring(self._push_out(self.pos, self.colliders()))
        b = r['beast']
        s = math.sin(b['facing'])
        if abs(s) > 0.2:
            self.side = 1 if s > 0 else -1
        self.beast_flash = 0.12 if any(e['type'] == 'beastHit' for e in r['events']) else max(0.0, self.beast_flash - dt)
        self.dead_time = self.dead_time + dt if p['mode'] == 'dead' else 0.0
        return r

    def _clearance(self, c, x, z):
        return math.hypot(x - c['x'], z - c['z']) - c['radius'] - PLAYER_RADIUS

    def _can_move(self, x, z):
        """広場の外へは出ない。柱の中へは入らない（入り込んでいたら、離れる向きだけ許す）"""
        if math.hypot(x, z) > ARENA_RADIUS:
            return False
        for c in self.pillars:
            after = self._clearance(c, x, z)
            if after <= 0 and after <= self._clearance(c, self.pos['x'], self.pos['z']):
                return False
        return True

    @staticmethod
    def _inside_ring(pos):
        """結晶獣に押されても、広場の外（木の輪）へは出ない"""
        d = math.hypot(pos['x'], pos['z'])
        if d <= ARENA_RADIUS:
            return pos
        return {'x': pos['x'] / d * ARENA_RADIUS, 'z': pos['z'] / d * ARENA_RADIUS}

    def _push_out(self, pos, circles):
        """動く結晶獣に重なられたら、いちばん近い外側へ押し出す（Web 版 pushOut の円の場合）"""
        x, z = pos['x'], pos['z']
        for _ in range(4):
            for c in circles:
                dx, dz = x - c['x'], z - c['z']
                d = math.hypot(dx, dz)
                need = c['radius'] + PLAYER_RADIUS
                if d >= need:
                    continue
                if d < 1e-6:
                    dx, dz, d = 0.0, 1.0, 1.0
                x, z = c['x'] + dx / d * need, c['z'] + dz / d * need
        return {'x': x, 'z': z}

    # ── 見た目のための値 ──
    def player_anim(self):
        """主人公の絵の状態と進み（hero.draw に渡す）"""
        p = self.result['player']
        actions = self.battle.actions
        if p['mode'] == 'attack':
            return 'attack', min(1.0, actions.timer / ATTACKS[actions.stage]['duration']), actions.stage
        if p['mode'] == 'dodge':
            return 'dodge', min(1.0, actions.timer / DODGE_TIME), 0
        if p['mode'] == 'free' and p['move']['speed'] > 0:
            return 'walk', 0.0, 0
        return 'idle', 0.0, 0

    def beast_pose(self, t):
        """結晶獣の頭脳の状態 → 絵のポーズ（beast.draw に渡す）"""
        b = self.result['beast']
        phase, cue, attack = b['phase'], b['cue'], b['attack']
        pose = {'glow': 0.3 + 0.3 * math.sin(t * 3), 'stride': 1.0 if phase == 'approach' else 0.0, 'bob': 0, 'legs': 0.55}
        kind = attack['kind'] if attack else (cue['kind'] if cue else None)
        if phase == 'telegraph' and attack:
            k = attack['progress']
            if kind == 'slam':
                pose['lift'] = min(1.0, k * 1.4)
                pose['glow'] = 0.6 + 0.4 * math.sin(t * 20)
            elif kind == 'charge':
                pose['lower'] = 1.0
                pose['glow'] = 1.0
            elif kind == 'rain':
                pose['glow'] = 1.0
                pose['lift'] = 0.3
            elif kind == 'spin':
                pose['lower'] = 0.5
                pose['glow'] = 0.8
                pose['bob'] = 1 if int(t * 12) % 2 else 0
        elif phase == 'strike':
            if kind == 'slam':
                pose['bob'] = 1
            elif kind == 'charge':
                pose['lower'] = 0.6
                pose['stride'] = 2.2
            elif kind == 'spin':
                pose['stride'] = 1.5
        elif phase == 'stagger':
            pose.update(lower=1.0, bob=1, glow=0.0)
        elif phase == 'dead':
            pose['crumble'] = cue['t'] if cue else 1.0
            pose['glow'] = 0.0
        pose['flash'] = self.beast_flash > 0
        return pose
