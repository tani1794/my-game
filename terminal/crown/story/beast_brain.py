# 結晶獣の頭脳。Web 版 src/combat/beastBrain.js と同じ：向き直り・接近・予告・攻撃・よろめき・怒り・倒れる。
# 時間は update の dt だけで進む。座標は Web 版と同じ（x 東・z 南・向き 0 は +z）
import math

from .rng import mulberry32
from .shapes import angle_diff, angle_to

BEAST_MAX_HP = 2800
MAX_HP = BEAST_MAX_HP
ENRAGE_BELOW = MAX_HP / 2
STAGGER_EVERY = 300
STAGGER_TIME = 2
DEATH_TIME = 1.5

NEAR = 6
FAR = 12
FRONT_HALF_ANGLE = math.pi / 3
TURN_SPEED = math.pi / 2
APPROACH_SPEED = 2.5

TELEGRAPH = {'slam': 0.9, 'charge': 1.1, 'spin': 0.8, 'rain': 1.3}
ENRAGE_FACTOR = 0.75
MIN_TELEGRAPH = 0.7
IMPACT_TIME = 0.15

SLAM = {'reach': 2.5, 'radius': 5, 'spread': math.radians(100)}
SPIN_RADIUS = 6
CHARGE = {'width': 4, 'maxLength': 14, 'overshoot': 4, 'speed': 14 / 0.9}
BODY_HALF_LENGTH = 5.35
TREE_LINE = 14.5
CENTER_BOUNDS = TREE_LINE - BODY_HALF_LENGTH
ALIGN_TOLERANCE = 0.15
ALIGN_MAX_TIME = 2.5
RAIN = {'count': 5, 'radius': 1.6, 'scatter': 3, 'spacing': 2.4, 'interval': 0.15}
CUE_TIME = {'slam': 0.5, 'spin': 0.6, 'rain': RAIN['interval'] * (RAIN['count'] - 1) + IMPACT_TIME}

# 戦いの当たり（Web 版 src/combat/battle.js）
STRIKE_DAMAGE = {'slam': 30, 'charge': 35, 'spin': 25, 'rain': 20}
RAIN_HIT_CAP = 2
BODY = {'radius': 2.6, 'reach': 2.75}


def body_colliders(position, facing):
    """胴の前・中・後の円（全長約10.7m、幅約5.2m）"""
    dx, dz = math.sin(facing) * BODY['reach'], math.cos(facing) * BODY['reach']
    return [{'x': position['x'] + dx, 'z': position['z'] + dz, 'radius': BODY['radius']},
            {'x': position['x'], 'z': position['z'], 'radius': BODY['radius']},
            {'x': position['x'] - dx, 'z': position['z'] - dz, 'radius': BODY['radius']}]


class BeastBrain:
    def __init__(self, seed=1, start=None, bounds=CENTER_BOUNDS, max_hp=MAX_HP, stagger_every=STAGGER_EVERY):
        self.seed = seed
        self.start = start or {'x': 0, 'z': -6, 'facing': 0}
        self.bounds = bounds
        self.max_hp = max_hp
        self.stagger_every = stagger_every
        self.enrage_below = max_hp * (ENRAGE_BELOW / MAX_HP)
        self.reset()

    def reset(self, seed=None):
        self.random = mulberry32(self.seed if seed is None else seed)
        self.position = {'x': self.start['x'], 'z': self.start['z']}
        self.facing = self.start['facing']
        self.hp = self.max_hp
        self.enraged = False
        self.phase = 'idle'
        self.timer = 0
        self.wait_time = self._between(0.6, 0.8)
        self.attack = None
        self.last_kind = None
        self.stagger_accum = 0
        self.second_charge = False

    def _between(self, lo, hi):
        return lo + (hi - lo) * self.random()

    def _choose_kind(self, player):
        distance = math.hypot(player['x'] - self.position['x'], player['z'] - self.position['z'])
        in_front = abs(angle_diff(self.facing, angle_to(self.position, player))) <= FRONT_HALF_ANGLE
        if distance <= NEAR:
            kind, other = ('slam', 'spin') if in_front else ('spin', 'slam')
        else:
            rain_chance = 0.65 if distance <= FAR else 0.35
            kind = 'rain' if self.random() < rain_chance else 'charge'
            other = 'charge' if kind == 'rain' else 'rain'
        return other if kind == self.last_kind else kind

    def _charge_length(self, player):
        p = self.position
        distance = math.hypot(player['x'] - p['x'], player['z'] - p['z'])
        length = min(CHARGE['maxLength'], distance + CHARGE['overshoot'])
        dx, dz = math.sin(self.facing), math.cos(self.facing)
        b = p['x'] * dx + p['z'] * dz
        c = p['x'] ** 2 + p['z'] ** 2 - self.bounds ** 2
        to_edge = -b + math.sqrt(max(0, b * b - c))
        return max(0, min(length, to_edge))

    def _rain_circles(self, player):
        centers = [{'x': player['x'], 'z': player['z']}]
        tries = 0
        while len(centers) < RAIN['count'] and tries < 400:
            angle = self.random() * math.pi * 2
            radius = RAIN['spacing'] + self.random() * (RAIN['scatter'] - RAIN['spacing'])
            cand = {'x': player['x'] + math.sin(angle) * radius, 'z': player['z'] + math.cos(angle) * radius}
            if all(math.hypot(c['x'] - cand['x'], c['z'] - cand['z']) >= RAIN['spacing'] for c in centers):
                centers.append(cand)
            tries += 1
        for i in range(len(centers), RAIN['count']):
            angle = (i / (RAIN['count'] - 1)) * math.pi * 2
            centers.append({'x': player['x'] + math.sin(angle) * RAIN['scatter'], 'z': player['z'] + math.cos(angle) * RAIN['scatter']})
        return [{'type': 'circle', 'x': c['x'], 'z': c['z'], 'radius': RAIN['radius']} for c in centers]

    def _shapes_for(self, kind, player):
        p, f = self.position, self.facing
        if kind == 'slam':
            return [{'type': 'sector', 'x': p['x'] + math.sin(f) * SLAM['reach'], 'z': p['z'] + math.cos(f) * SLAM['reach'],
                     'angle': f, 'radius': SLAM['radius'], 'spread': SLAM['spread']}]
        if kind == 'spin':
            return [{'type': 'circle', 'x': p['x'], 'z': p['z'], 'radius': SPIN_RADIUS}]
        if kind == 'charge':
            return [{'type': 'band', 'x': p['x'], 'z': p['z'], 'angle': f, 'width': CHARGE['width'], 'length': self._charge_length(player)}]
        return self._rain_circles(player)

    def _start_telegraph(self, kind, player):
        base = TELEGRAPH[kind] * (ENRAGE_FACTOR if self.enraged else 1)
        shapes = self._shapes_for(kind, player)
        self.attack = {'kind': kind, 'shapes': shapes, 'telegraphTime': max(MIN_TELEGRAPH, base),
                       'cueTime': shapes[0]['length'] / CHARGE['speed'] if kind == 'charge' else CUE_TIME[kind],
                       'dropsDone': 0, 'chargeFrom': dict(self.position)}
        self.last_kind = kind
        self.phase = 'telegraph'
        self.timer = 0

    def _go_idle(self, turn_time):
        self.phase = 'idle'
        self.timer = 0
        self.wait_time = turn_time
        self.attack = None

    def _turn_toward(self, player, dt):
        diff = angle_diff(self.facing, angle_to(self.position, player))
        step = max(-TURN_SPEED * dt, min(TURN_SPEED * dt, diff))
        self.facing = math.atan2(math.sin(self.facing + step), math.cos(self.facing + step))

    def update(self, dt, player):
        strikes = []
        cue = None
        self.timer += dt
        a = self.attack
        if self.phase == 'dead':
            cue = {'kind': 'death', 't': min(1, self.timer / DEATH_TIME)}
        elif self.phase == 'stagger':
            cue = {'kind': 'stagger', 't': min(1, self.timer / STAGGER_TIME)}
            if self.timer >= STAGGER_TIME:
                self._go_idle(self._between(0.6, 0.8))
        elif self.phase in ('idle', 'approach'):
            self._turn_toward(player, dt)
            p = self.position
            if math.hypot(player['x'] - p['x'], player['z'] - p['z']) > FAR:
                self.phase = 'approach'
                toward = angle_to(p, player)
                nx = p['x'] + math.sin(toward) * APPROACH_SPEED * dt
                nz = p['z'] + math.cos(toward) * APPROACH_SPEED * dt
                if math.hypot(nx, nz) <= self.bounds:
                    self.position = {'x': nx, 'z': nz}
            else:
                self.phase = 'idle'
            aligned = abs(angle_diff(self.facing, angle_to(self.position, player))) <= ALIGN_TOLERANCE
            ready = (aligned or self.timer >= ALIGN_MAX_TIME) if self.second_charge else self.timer >= self.wait_time
            if ready:
                self._start_telegraph('charge' if self.second_charge else self._choose_kind(player), player)
        elif self.phase == 'telegraph':
            if self.timer >= a['telegraphTime']:
                self.phase = 'strike'
                self.timer = 0
                if a['kind'] == 'rain':
                    strikes.append(a['shapes'][0])
                    a['dropsDone'] = 1
                else:
                    strikes += a['shapes']
        elif self.phase == 'strike':
            cue = {'kind': a['kind'], 't': min(1, self.timer / a['cueTime']) if a['cueTime'] else 1}
            if a['kind'] == 'charge':
                band = a['shapes'][0]
                along = min(band['length'], CHARGE['speed'] * self.timer)
                self.position = {'x': a['chargeFrom']['x'] + math.sin(band['angle']) * along,
                                 'z': a['chargeFrom']['z'] + math.cos(band['angle']) * along}
            if a['kind'] == 'rain':
                # 0.15 秒おきに1つずつ落ちる
                while a['dropsDone'] < RAIN['count'] and self.timer >= a['dropsDone'] * RAIN['interval']:
                    strikes.append(a['shapes'][a['dropsDone']])
                    a['dropsDone'] += 1
            if self.timer >= a['cueTime']:
                if a['kind'] == 'charge' and self.enraged and not self.second_charge:
                    self.second_charge = True
                    self._go_idle(0.4)
                else:
                    self.second_charge = False
                    self.phase = 'recover'
                    self.timer = 0
                    self.wait_time = self._between(1.0, 1.6) * (ENRAGE_FACTOR if self.enraged else 1)
        elif self.phase == 'recover':
            if self.timer >= self.wait_time:
                self._go_idle(self._between(0.6, 0.8))

        # 予告中と、塗りつぶし後 0.15 秒（rain は落ち終わるまで）は形を見せる
        shown = None
        a = self.attack
        if a and self.phase == 'telegraph':
            shown = {'kind': a['kind'], 'shapes': a['shapes'], 'progress': min(1, self.timer / a['telegraphTime']), 'impact': False}
        elif a and self.phase in ('strike', 'recover', 'idle') and self._strike_age() <= IMPACT_TIME:
            shown = {'kind': a['kind'], 'shapes': a['shapes'], 'progress': 1, 'impact': True}
        return {'phase': self.phase, 'position': dict(self.position), 'facing': self.facing, 'attack': shown,
                'strikes': strikes, 'strikeKind': a['kind'] if strikes else None,
                'cue': cue, 'enraged': self.enraged, 'hp': self.hp}

    def _strike_age(self):
        if self.phase == 'strike':
            a = self.attack
            if a['kind'] == 'rain':
                return 0 if a['dropsDone'] < RAIN['count'] else self.timer - RAIN['interval'] * (RAIN['count'] - 1)
            return self.timer
        return math.inf

    def take_damage(self, amount):
        if self.phase == 'dead':
            return {'stagger': False, 'enraged': False, 'dead': False}
        self.hp = max(0, self.hp - amount)
        if self.hp == 0:
            self.phase = 'dead'
            self.timer = 0
            self.attack = None
            self.second_charge = False
            return {'stagger': False, 'enraged': False, 'dead': True}
        newly = not self.enraged and self.hp < self.enrage_below
        if newly:
            self.enraged = True
        self.stagger_accum += amount
        stagger = self.stagger_accum >= self.stagger_every
        if stagger:
            # 超えた分は捨てる。出していた予告は消える
            self.stagger_accum = 0
            self.phase = 'stagger'
            self.timer = 0
            self.attack = None
            self.second_charge = False
        return {'stagger': stagger, 'enraged': newly, 'dead': False}
