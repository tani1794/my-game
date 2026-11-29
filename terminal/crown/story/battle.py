# 戦い全体のまとめ役。Web 版 src/combat/battle.js と同じ：
# 主人公と結晶獣を進め、当たりを判定して体力を減らし、勝ち負けを決める。画面にも入力にも依存しない。
# 座標は Web 版と同じ（メートル、x 東・z 南、向き = atan2(x, z)）。intent の move は (x, z) の組
import math

from .beast_brain import RAIN_HIT_CAP, STRIKE_DAMAGE, BeastBrain, body_colliders
from .damage import compute_damage
from .player_actions import PlayerActions
from .shapes import sector_hits_circle, shape_contains

MAX_DT = 0.05
SWORD = {'radius': 1.6, 'spread': math.radians(120)}


def decide_outcome(beast_hp, player_hp):
    """同じ瞬間に両方の体力が0なら勝ち"""
    if beast_hp <= 0:
        return 'won'
    if player_hp <= 0:
        return 'lost'
    return 'fighting'


class Battle:
    """attack：主人公の攻撃力、defense：結晶獣の防御"""

    def __init__(self, seed=1, beast_hp=None, player_hp=None, attack=10, defense=0, stagger_every=None):
        self.attack = attack
        self.defense = defense
        self.actions = PlayerActions(attack=attack, **({} if player_hp is None else {'max_hp': player_hp}))
        kwargs = {'seed': seed}
        if beast_hp is not None:
            kwargs['max_hp'] = beast_hp
        if stagger_every is not None:
            kwargs['stagger_every'] = stagger_every
        self.brain = BeastBrain(**kwargs)
        self.reset()

    def reset(self, seed=None):
        self.actions.reset()
        self.brain.reset(seed)
        self.started = False
        self.outcome = 'fighting'
        self.time = 0.0
        self.facing = None  # 主人公の今の向き（攻撃の扇の向き）
        self.hit_swings = set()
        self.rain_hits = 0
        self.last_phase = None
        self.last_beast = self.brain.update(0, {'x': 0, 'z': 0})

    def update(self, raw_dt, intent, player_pos, beast_colliders=None):
        """intent = {'move': (x, z), 'run', 'attack', 'dodge', 'facing', 'lockOn'}、player_pos = {'x', 'z'}"""
        dt = min(raw_dt, MAX_DT)
        events = []
        if self.facing is None:
            self.facing = intent.get('facing', math.pi)
        mx, mz = intent.get('move', (0, 0))
        if not self.started and (math.hypot(mx, mz) > 0 or intent.get('attack')):
            self.started = True

        # ── 主人公 ──
        target = None if self.outcome == 'won' else self.last_beast['position']
        player = self.actions.update(dt, {
            **intent, 'facing': self.facing, 'self': (player_pos['x'], player_pos['z']),
            'target': None if target is None else (target['x'], target['z']),
        })
        if player['face'] is not None:
            self.facing = player['face']
        elif player['move']['speed'] > 0:
            self.facing = math.atan2(player['move']['x'], player['move']['z'])

        # ── 主人公の攻撃：1回の振りで1回だけ ──
        swing = player['swing']
        if self.outcome == 'fighting' and swing and swing['id'] not in self.hit_swings:
            sword = {'type': 'sector', 'x': player_pos['x'], 'z': player_pos['z'], 'angle': self.facing, **SWORD}
            body = beast_colliders or body_colliders(self.last_beast['position'], self.last_beast['facing'])
            if any(sector_hits_circle(sword, c) for c in body):
                self.hit_swings.add(swing['id'])
                damage = compute_damage(self.attack, swing['power'], defense=self.defense)
                result = self.brain.take_damage(damage)
                events.append({'type': 'beastHit', 'damage': damage,
                               'x': player_pos['x'] + math.sin(self.facing) * 1.2,
                               'z': player_pos['z'] + math.cos(self.facing) * 1.2})
                if result['stagger']:
                    events.append({'type': 'stagger'})
                if result['enraged']:
                    events.append({'type': 'enraged'})

        # ── 結晶獣：戦いが始まるまでは動かさない。負けた後は止める。勝った後は崩れ落ちる動きだけ進める ──
        beast = self.last_beast
        if self.started and self.outcome == 'won':
            beast = self.brain.update(dt, player_pos)
        if self.started and self.outcome == 'fighting':
            beast = self.brain.update(dt, player_pos)
            if beast['phase'] == 'telegraph' and self.last_phase != 'telegraph':
                self.rain_hits = 0
            self.last_phase = beast['phase']
            kind = beast['strikeKind']
            for shape in beast['strikes']:
                # 地面に落ちる攻撃は、当たらなくても揺れる
                if kind in ('slam', 'rain'):
                    events.append({'type': 'shake', 'strength': 0.5})
                if not shape_contains(shape, player_pos):
                    continue
                if kind == 'rain' and self.rain_hits >= RAIN_HIT_CAP:
                    continue
                if self.actions.take_hit(STRIKE_DAMAGE[kind]):
                    if kind == 'rain':
                        self.rain_hits += 1
                    events.append({'type': 'playerHit', 'damage': STRIKE_DAMAGE[kind]})
                    events.append({'type': 'shake', 'strength': 1})
        self.last_beast = beast

        # ── 勝ち負け ──
        hp_now = self.actions.hp()
        if self.outcome == 'fighting':
            nxt = decide_outcome(beast['hp'], hp_now)
            if nxt != 'fighting':
                self.outcome = nxt
                events.append({'type': 'won', 'time': self.time} if nxt == 'won' else {'type': 'lost'})
        if self.started and self.outcome == 'fighting':
            self.time += dt

        # 決着の後は、残っている予告を消し、当たりも出さない
        shown = beast if self.outcome == 'fighting' else {**beast, 'attack': None, 'strikes': []}
        return {'player': {**player, 'hp': hp_now}, 'beast': shown, 'events': events,
                'outcome': self.outcome, 'time': self.time, 'facing': self.facing}
