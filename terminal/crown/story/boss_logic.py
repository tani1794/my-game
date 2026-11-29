# エリアのボス戦の決まり。Web 版 src/areas/bossLogic.js と同じ：頭脳は結晶獣（beast_brain）、
# ダメージは主人公の攻撃力と防御で計算、結晶の雨は1回で2発まで。
from .beast_brain import RAIN_HIT_CAP, STRIKE_DAMAGE, BeastBrain, body_colliders
from .damage import compute_damage
from .shapes import sector_hits_circle, shape_contains

MAX_DT = 0.05


class BossLogic:
    # boss = {'start', 'bounds', 'hp', 'defense', 'seed'?}
    def __init__(self, boss):
        self.boss = boss
        self.max_hp = boss['hp']
        self.brain = BeastBrain(seed=boss.get('seed', 7), start=boss['start'], bounds=boss['bounds'], max_hp=boss['hp'])
        self.reset(rebuild=False)

    def _idle_frame(self):
        s = self.boss['start']
        return self.brain.update(0, {'x': s['x'], 'z': s['z'] + 10})

    def reset(self, rebuild=True):
        if rebuild:
            self.brain.reset()
        self._active = False
        self._down = False
        self.reported = False
        self.rain_hits = 0
        self.last_phase = None
        self._frame = self._idle_frame()

    # hit_player(damage) → 当たったか（回避の無敵なら False）
    def update(self, raw_dt, player, hit_player):
        dt = min(raw_dt, MAX_DT)
        events = []
        if not self._active and not self._down:
            return {**self._frame, 'attack': None, 'strikes': [], 'events': events}
        self._frame = self.brain.update(dt, player)
        frame = self._frame
        if frame['phase'] == 'telegraph' and self.last_phase != 'telegraph':
            self.rain_hits = 0
        self.last_phase = frame['phase']
        kind = frame['strikeKind']
        for shape in frame['strikes']:
            if kind in ('slam', 'rain'):
                events.append({'type': 'shake', 'strength': 0.5})
            if not shape_contains(shape, player):
                continue
            if kind == 'rain' and self.rain_hits >= RAIN_HIT_CAP:
                continue
            if hit_player(STRIKE_DAMAGE[kind]):
                if kind == 'rain':
                    self.rain_hits += 1
                events.append({'type': 'shake', 'strength': 1})
        if self._down and not self.reported:
            self.reported = True
            events.append({'type': 'defeated'})
        # 倒れたあとは予告も当たりも出さない（崩れ落ちる動きだけ進める）
        if self._down:
            return {**frame, 'attack': None, 'strikes': [], 'events': events}
        return {**frame, 'events': events}

    def sword_hit(self, sword, attack, power, critical, colliders=None):
        """剣で斬る（体の3つの円のどれかに扇が届けば当たり）。戦っていなければ None"""
        if not self._active or self._down:
            return None
        if colliders is None:
            colliders = body_colliders(self._frame['position'], self._frame['facing'])
        if not any(sector_hits_circle(sword, c) for c in colliders):
            return None
        damage = compute_damage(attack, power, defense=self.boss['defense'], critical=critical)
        result = self.brain.take_damage(damage)
        if result['dead']:
            self._down = True
        return {'damage': damage, **result}

    def weaken(self, left):
        if self._frame['hp'] > left:
            self.brain.take_damage(self._frame['hp'] - left)
        self._frame = {**self._frame, 'hp': min(self._frame['hp'], left)}

    def start(self):
        self._active = True

    def active(self):
        return self._active and not self._down

    def down(self):
        return self._down

    def frame(self):
        return self._frame
