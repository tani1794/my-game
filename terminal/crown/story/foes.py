# エリアの敵の群れ。Web 版 src/areas/foes.js と同じ。頭脳は enemy.py、種類の定義はエリアごと。
# 主人公への当たり（同じ攻撃は一度だけ）、剣で斬る、詠唱で仲間を強める、
# 敵が生む物（蜘蛛の糸・吹雪：中で遅くなる／氷の壁：しばらく道を塞ぐ／分身：一太刀で消える）を扱う。
import math

from .enemy import Enemy
from .shapes import sector_hits_circle, shape_contains

SAME_LEVEL = 2
SLOW = {'web': 0.45, 'blizzard': 0.75}
WALL_THICKNESS = 1.2
CLONE_RING = 2.5
FAR = {'x': 1e4, 'z': 1e4}


def _same_level(a, b):
    return abs(a - b) < SAME_LEVEL


class Foes:
    def __init__(self, posts, defs, random=None):
        self.posts = posts
        self.defs = defs
        self.random = random
        self.enemies = [(post, Enemy(defs[post['type']], post, random=random)) for post in posts]
        self.hazards = []   # {'id', 'kind': 'web'|'blizzard', 'x', 'z', 'y', 'radius', 'life'}
        self.walls = []     # {'id', 'x', 'z', 'y', 'angle', 'length', 'life'}
        self.spawn_count = 0
        self.defeated = []
        self.struck = set()

    # player = {'x','z','y'}, can_see(ax, az, bx, bz), step_for(y) → step, hit_player(damage, frame) → 当たったか
    def update(self, dt, player, can_see, step_for, hit_player):
        allies = [dict(id=e.id, alive=e.alive(), **e.position()) for _, e in self.enemies]
        frames, noticed = [], []
        for entry in list(self.enemies):
            post, enemy = entry
            y = post.get('y', 0)
            near = _same_level(y, player['y'])
            frame = enemy.update(dt, player if near else FAR, can_see, step_for(y), allies)
            frame['y'] = y
            if post.get('cloneOf'):
                frame['cloneOf'] = post['cloneOf']
            frames.append(frame)
            noticed += [ev['id'] for ev in frame['events'] if ev['type'] == 'noticed']
            for buff in frame['buffs']:
                target = self._find(buff['id'])
                if target:
                    target.buff(buff['seconds'])
            for spawn in frame['spawns']:
                self._add_spawn(spawn, entry)
            if not near:
                continue
            for strike in frame['strikes']:
                if strike['key'] in self.struck or not shape_contains(strike['shape'], player):
                    continue
                # 同じ攻撃は一度だけ（回避で外れたときも、その攻撃は終わり）
                self.struck.add(strike['key'])
                hit_player(strike['damage'], frame)
        self.hazards = [h for h in self.hazards if self._tick(h, dt)]
        self.walls = [w for w in self.walls if self._tick(w, dt)]
        # 分身は時間がたつか、斬られると消える（JS と同じく、生きている分身だけ寿命を減らす）
        self.enemies = [(p, e) for p, e in self.enemies if not p.get('cloneOf') or (e.alive() and self._tick(p, dt))]
        return {'frames': frames, 'noticed': noticed}

    @staticmethod
    def _tick(thing, dt):
        thing['life'] -= dt
        return thing['life'] > 0

    def _find(self, enemy_id):
        for _, e in self.enemies:
            if e.id == enemy_id:
                return e
        return None

    def _add_spawn(self, spawn, entry):
        post, enemy = entry
        y = post.get('y', 0)
        sid = f"{spawn['type']}-{self.spawn_count}"
        self.spawn_count += 1
        if spawn['type'] in ('web', 'blizzard'):
            self.hazards.append({'id': sid, 'kind': spawn['type'], 'x': spawn['x'], 'z': spawn['z'], 'y': y,
                                 'radius': spawn['radius'], 'life': spawn.get('life', 12)})
        elif spawn['type'] == 'wall':
            # 狙った場所に、敵から見て横向きに立つ
            src = enemy.position()
            self.walls.append({'id': sid, 'x': spawn['x'], 'z': spawn['z'], 'y': y,
                               'angle': math.atan2(spawn['x'] - src['x'], spawn['z'] - src['z']),
                               'length': spawn['length'], 'life': spawn.get('life', 8)})
        elif spawn['type'] == 'clone':
            src = enemy.position()
            defn = self.defs[post['type']]['clone']
            for i in range(spawn['count']):
                a = (i / spawn['count']) * math.pi * 2 + self.spawn_count
                clone_post = {'id': f"{post['id']}-clone{self.spawn_count}", 'type': post['type'],
                              'x': src['x'] + math.sin(a) * CLONE_RING, 'z': src['z'] + math.cos(a) * CLONE_RING,
                              'y': y, 'cloneOf': post['id'], 'life': spawn.get('life', 10)}
                self.spawn_count += 1
                clone = Enemy(defn, clone_post, random=self.random)
                clone.wake()
                self.enemies.append((clone_post, clone))

    # 剣の扇で斬る。斬った敵・糸の結果を返す
    def sword_hit(self, sword, attack, power, critical, y):
        results = []
        for post, enemy in self.enemies:
            if not enemy.alive() or enemy.hidden() or not _same_level(post.get('y', 0), y):
                continue
            p = enemy.position()
            if not sector_hits_circle(sword, {'x': p['x'], 'z': p['z'], 'radius': enemy.radius}):
                continue
            result = enemy.hit({'attack': attack, 'power': power, 'critical': critical, 'from': {'x': sword['x'], 'z': sword['z']}})
            if result.get('dead') and not post.get('cloneOf'):
                self.defeated.append(enemy.id)
            results.append({'id': enemy.id, 'x': p['x'], 'z': p['z'], 'y': post.get('y', 0), **result})
        # 糸は斬れば切れる（吹雪は斬れない）
        cut = [h for h in self.hazards if h['kind'] == 'web' and _same_level(h['y'], y) and sector_hits_circle(sword, h)]
        for web in cut:
            results.append({'id': web['id'], 'web': True, 'x': web['x'], 'z': web['z'], 'y': web['y'], 'damage': 0})
        self.hazards = [h for h in self.hazards if h not in cut]
        return results

    # 糸・吹雪の中では遅くなる（重なっていれば、いちばん遅いもの）
    def slow_at(self, x, z, y):
        slow = 1
        for h in self.hazards:
            if _same_level(h['y'], y) and math.hypot(x - h['x'], z - h['z']) < h['radius']:
                slow = min(slow, SLOW[h['kind']])
        return slow

    # 氷の壁の当たり判定（主人公と敵の両方を止める）
    def wall_colliders(self, y):
        return [{'type': 'box', 'x': w['x'], 'z': w['z'], 'hx': w['length'] / 2, 'hz': WALL_THICKNESS / 2, 'angle': w['angle']}
                for w in self.walls if _same_level(w['y'], y)]

    # 休む・倒れて戻る：通常の敵は持ち場に戻り、倒した記録のある精鋭は倒れたまま
    def reset(self, is_defeated):
        self.hazards = []
        self.walls = []
        self.enemies = [(p, e) for p, e in self.enemies if not p.get('cloneOf')]
        self.struck.clear()
        self.defeated = []
        for post, enemy in self.enemies:
            enemy.reset()
            if post.get('elite') and is_defeated(enemy.id):
                enemy.kill()

    def take_defeated(self):
        out, self.defeated = self.defeated, []
        return out

    def colliders(self, y):
        return [dict(radius=e.radius, **e.position()) for p, e in self.enemies
                if e.alive() and not e.hidden() and _same_level(p.get('y', 0), y)]

    # 近い敵（向き直り・ロックオン用）
    def nearest(self, p, reach):
        best = None
        for post, enemy in self.enemies:
            if not enemy.alive() or enemy.hidden() or not _same_level(post.get('y', 0), p['y']):
                continue
            e = enemy.position()
            d = math.hypot(e['x'] - p['x'], e['z'] - p['z'])
            if d <= reach and (best is None or d < best['d']):
                best = {'enemy': enemy, 'd': d, 'y': post.get('y', 0)}
        return best

    def wake(self, enemy_id):
        e = self._find(enemy_id)
        if e:
            e.wake()

    def webs(self):
        return [h for h in self.hazards if h['kind'] == 'web']

    def list(self):
        return [e for _, e in self.enemies]

    def post_of(self, enemy_id):
        for p, e in self.enemies:
            if e.id == enemy_id:
                return p
        return next((p for p in self.posts if p['id'] == enemy_id), None)
