# 敵の共通の頭脳。Web 版 src/story/enemy.js と同じ（時間は dt だけで進む）。
# 種類ごとの違いは定義（defn）のデータで決める：攻撃の形と時間、回り込み、飛行（攻撃のあとは地上に降りる）、
# 正面の装甲、盾、味方を強める詠唱、糸を張る、壁に当たると止まる突進、腕の弱点。
# 流れ：眠る → 気づく → 追う → 予兆（足もとに印）→ 攻撃（当たる時間）→ 隙 → …
import math
import random as _random

from .damage import compute_damage, js_round


def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


def _sign(v):
    return (v > 0) - (v < 0)


DEFAULTS = {
    'hp': 120, 'defense': 45, 'radius': 0.5, 'speed': 2.4, 'notice': 10, 'awaken': 0.6, 'turnSpeed': math.pi * 1.6,
    'stun': 0.35, 'leash': 14,
}


def attack_shape(attack, x, z, facing):
    """攻撃の当たる形（向き facing、自分の位置から）"""
    fx, fz = math.sin(facing), math.cos(facing)
    ox = x + fx * attack.get('offset', 0)
    oz = z + fz * attack.get('offset', 0)
    if attack.get('shape') == 'circle':
        return {'type': 'circle', 'x': ox, 'z': oz, 'radius': attack['radius']}
    if attack.get('shape') == 'band':
        length = attack['length']
        return {'type': 'band', 'x': ox + fx * length / 2, 'z': oz + fz * length / 2, 'angle': facing,
                'length': length, 'width': attack['width']}
    return {'type': 'sector', 'x': ox, 'z': oz, 'angle': facing, 'radius': attack['radius'],
            'spread': attack.get('spread', math.pi / 2)}


class Enemy:
    """defn：種類の定義。post：{'id', 'x', 'z', 'facing', 'leash'}。random：0〜1 の乱数を返す関数"""

    def __init__(self, defn, post, random=None):
        self.defn = {**DEFAULTS, **defn}
        self.post = post
        self.id = post['id']
        self.random = random or _random.random
        self.leash = post.get('leash', self.defn['leash'])
        self.elite = bool(self.defn.get('elite'))
        self.radius = self.defn['radius']
        self.reset()

    def reset(self):
        d, post = self.defn, self.post
        self.x, self.z = post['x'], post['z']
        self.facing = post.get('facing', 0)
        self._hp = d['hp']
        self.defense = d['defense']
        self.phase = 'hidden' if d.get('startHidden') else 'dormant'
        self.timer = 0.0
        self.cooldowns = [0.0] * len(d['attacks'])
        self.attack = None
        self._height = d['flyer']['height'] if d.get('flyer') else 0
        self.buffed_for = 0.0
        self.landed = 0.0
        self.parts_hp = [d['weakParts']['hp']] * d['weakParts']['count'] if d.get('weakParts') else []
        self.parts_broken = 0
        self.flank_side = -1 if self.random() < 0.5 else 1
        self.dash_blocked = False
        self.woke = False
        self.struck = False
        self.attack_count = 0
        self.aim = None
        self.scattered = None

    # ── 外から見る ──
    def position(self):
        return {'x': self.x, 'z': self.z}

    def alive(self):
        return self.phase != 'dead'

    def hp(self):
        return self._hp

    def hidden(self):
        return self.phase == 'hidden'

    def awake(self):
        return self.woke

    def height(self):
        return self._height

    def _turn_toward(self, tx, tz, max_turn):
        diff = wrap(math.atan2(tx - self.x, tz - self.z) - self.facing)
        self.facing = wrap(self.facing + _sign(diff) * min(abs(diff), max_turn))

    def _move_toward(self, tx, tz, speed, dt, step):
        dx, dz = tx - self.x, tz - self.z
        d = math.hypot(dx, dz)
        if d < 1e-6:
            return 0
        want = min(d, speed * dt)
        nxt = step({'x': self.x, 'z': self.z}, {'x': dx / d, 'z': dz / d}, want)
        moved = math.hypot(nxt['x'] - self.x, nxt['z'] - self.z)
        self.x, self.z = nxt['x'], nxt['z']
        return moved / want if want > 1e-6 else 1

    def _shield_up(self):
        return bool(self.defn.get('guard')) and self.phase in ('chase', 'idle', 'windup')

    # ── 斬られた。blow = {'attack', 'power', 'critical', 'from': {'x', 'z'}} ──
    def hit(self, blow):
        attack = blow['attack']
        power = blow.get('power', 1)
        critical = blow.get('critical', False)
        source = blow['from']
        d = self.defn
        if self.phase in ('dead', 'hidden'):
            return {'damage': 0, 'dead': False, 'blocked': True}
        # 飛んでいる間は剣が届かない
        if d.get('flyer') and self._height > 0.8:
            return {'damage': 0, 'dead': False, 'blocked': True, 'airborne': True}
        rel = abs(wrap(math.atan2(source['x'] - self.x, source['z'] - self.z) - self.facing))
        front = rel < (d['frontArmor']['angle'] if d.get('frontArmor') else 0)
        guarding = self._shield_up() and rel < math.pi / 2
        # 盾は強攻撃（倍率2以上）で崩れる
        if guarding and power >= 2 and not d['guard'].get('unbreakable'):
            damage = compute_damage(attack, power, defense=self.defense, critical=critical)
            self._hp = max(0, self._hp - damage)
            if self._hp <= 0:
                self.phase = 'dead'
                self.timer = 0.0
                return {'damage': damage, 'dead': True, 'guardBreak': True}
            self.phase = 'stun'
            self.timer = -d['guard']['breakStun']
            return {'damage': damage, 'dead': False, 'guardBreak': True}
        defense = d['frontArmor']['defense'] if front else self.defense
        exposed = bool(d.get('weakParts')) and self.phase == 'recover' and self.parts_broken < len(self.parts_hp)
        weak = exposed or (bool(d.get('backWeak')) and not front and rel > math.pi * 0.6)
        damage = compute_damage(attack, power, defense=defense, weak=weak, critical=critical, guarding=guarding)
        if exposed:
            # 腕の結晶を削る。割れるたびに防御が下がり、よろめく
            i = next(k for k, v in enumerate(self.parts_hp) if v > 0)
            self.parts_hp[i] -= damage
            if self.parts_hp[i] <= 0:
                self.parts_broken += 1
                self.defense = max(5, self.defense - d['weakParts']['defenseDrop'])
                self.phase = 'stun'
                self.timer = -d['weakParts']['stun']
        self._hp = max(0, self._hp - damage)
        if self._hp <= 0:
            self.phase = 'dead'
            self.timer = 0.0
            return {'damage': damage, 'dead': True, 'weak': exposed}
        if self.phase == 'dormant':
            self.phase = 'awaken'
            self.timer = 0.0
        # 詠唱は当たると中断される。飛ぶ敵は低いところで斬られると地面に落ちる
        if d.get('flyer'):
            self.landed = max(self.landed, d['flyer'].get('dropOnHit', 1.2))
            self._height = 0
        if self.phase == 'channel':
            self.phase = 'stun'
            self.timer = 0.0
        elif not d.get('superArmor') and not guarding and self.phase not in ('strike', 'awaken', 'stun'):
            self.phase = 'stun'
            self.timer = 0.0
        return {'damage': damage, 'dead': False, 'blocked': guarding, 'front': front, 'weak': exposed}

    def _choose_attack(self, distance, allies):
        for i, cand in enumerate(self.defn['attacks']):
            if self.cooldowns[i] > 0:
                continue
            lo, hi = cand['range']
            if distance < lo or distance > hi:
                continue
            if cand.get('buff') and not any(a['alive'] and a['id'] != self.id and
                                            math.hypot(a['x'] - self.x, a['z'] - self.z) <= cand['buff']['radius'] for a in allies):
                continue
            return i
        return -1

    def _enraged(self):
        """怒り：体力が一定を切ると、予兆と次の攻撃までの間が短くなる"""
        e = self.defn.get('enrage')
        return bool(e) and self._hp < self.defn['hp'] * e['below']

    def _tempo(self):
        return self.defn['enrage']['tempo'] if self._enraged() else 1

    def _frame(self, **extra):
        d = self.defn
        out = {
            'id': self.id, 'kind': d.get('kind'), 'x': self.x, 'z': self.z, 'height': self._height, 'facing': self.facing,
            'hp': self._hp, 'maxHp': d['hp'], 'phase': self.phase, 'timer': self.timer,
            'telegraph': [], 'strikes': [], 'spawns': [], 'buffs': [], 'events': [],
            'buffed': self.buffed_for > 0, 'guarding': self._shield_up(),
            'exposed': bool(d.get('weakParts') and self.phase == 'recover' and self.parts_broken < len(self.parts_hp)),
            'partsBroken': self.parts_broken, 'attackName': self.attack['name'] if self.attack else None,
            'enraged': self._enraged(), 'windupTime': self.attack['windup'] * self._tempo() if self.attack else 0,
        }
        out.update(extra)
        return out

    def update(self, dt, player, can_see, step, allies=()):
        """player = {'x','z'}、can_see(ax, az, bx, bz)、step(pos, dir, distance) → pos、allies = [{'id','x','z','alive'}]"""
        d = self.defn
        self.timer += dt
        self.cooldowns = [max(0.0, c - dt) for c in self.cooldowns]
        self.buffed_for = max(0.0, self.buffed_for - dt)
        px, pz = player['x'], player['z']
        distance = math.hypot(px - self.x, pz - self.z)
        from_home = math.hypot(px - self.post['x'], pz - self.post['z'])

        def visible():
            return can_see(self.x, self.z, px, pz)

        speed = d['speed'] * (1.2 if self.buffed_for > 0 else 1)
        events = []

        if self.phase == 'dead':
            return self._frame()
        # 地中・雪の下に隠れて待つ（盛り上がりで場所は分かる）
        if self.phase == 'hidden':
            if distance <= d.get('ambush', 4) and visible():
                self.phase = 'awaken'
                self.timer = 0.0
                events.append({'type': 'noticed', 'id': self.id})
            return self._frame(events=events)
        if self.phase == 'dormant':
            if distance <= d['notice'] and visible():
                self.phase = 'awaken'
                self.timer = 0.0
                events.append({'type': 'noticed', 'id': self.id})
            else:
                return self._frame()
        if self.phase == 'awaken':
            self._turn_toward(px, pz, d['turnSpeed'] * dt)
            if self.timer < d['awaken']:
                return self._frame(events=events)
            self.woke = True
            self.phase = 'chase'
            self.timer = 0.0
        if self.phase == 'stun':
            if self.timer < d['stun']:
                return self._frame(events=events)
            self.phase = 'chase'
            self.timer = 0.0
        # 飛ぶ敵：攻撃のあと（や斬られて落ちたあと）しばらく地上にいる。それ以外は空へ戻る
        if d.get('flyer'):
            if self.landed > 0:
                self.landed -= dt
                self._height = 0
            elif self.phase not in ('windup', 'strike'):
                self._height = d['flyer']['height']

        if self.phase in ('chase', 'idle') and (from_home > self.leash or not visible()):
            self.phase = 'return'
            self.timer = 0.0
        if self.phase == 'return':
            if from_home <= self.leash - 2 and distance <= d['notice'] and visible():
                self.phase = 'chase'
                self.timer = 0.0
            else:
                self._move_toward(self.post['x'], self.post['z'], speed * 0.8, dt, step)
                self._turn_toward(self.post['x'], self.post['z'], d['turnSpeed'] * dt)
                if math.hypot(self.x - self.post['x'], self.z - self.post['z']) < 0.1:
                    self.phase = 'idle'
                    self.timer = 0.0
                return self._frame(events=events)
        if self.phase == 'idle':
            if distance <= d['notice'] and visible() and from_home <= self.leash:
                self.phase = 'chase'
                self.timer = 0.0
            else:
                return self._frame(events=events)

        if self.phase == 'chase':
            self._turn_toward(px, pz, d['turnSpeed'] * dt)
            index = self._choose_attack(distance, allies)
            if index >= 0:
                self._begin_attack(index, player)
            else:
                # 近づく。回り込む敵は横へずれた点へ、距離を保つ敵は離れる
                tx, tz = px, pz
                keep = d.get('keepDistance', 0)
                if d.get('flank') and distance < d['flank'] * 2.2:
                    side = math.atan2(self.x - px, self.z - pz) + self.flank_side * 0.9
                    tx = px + math.sin(side) * d['flank']
                    tz = pz + math.cos(side) * d['flank']
                if keep > 0 and distance < keep:
                    away = math.atan2(self.x - px, self.z - pz)
                    tx = self.x + math.sin(away) * 2
                    tz = self.z + math.cos(away) * 2
                if distance > max(0.8, keep * 0.9) or keep > 0:
                    self._move_toward(tx, tz, speed, dt, step)
                return self._frame(events=events)

        a = self.attack
        # 味方を強める詠唱（予兆の円が出る。斬ると中断）
        if self.phase == 'channel':
            telegraph = [{'type': 'circle', 'x': self.x, 'z': self.z, 'radius': a['buff']['radius']}]
            if self.timer < a['windup']:
                return self._frame(events=events, telegraph=telegraph)
            buffs = [{'id': o['id'], 'seconds': a['buff']['seconds']} for o in allies
                     if o['alive'] and o['id'] != self.id and math.hypot(o['x'] - self.x, o['z'] - self.z) <= a['buff']['radius']]
            self.phase = 'recover'
            self.timer = 0.0
            return self._frame(events=events, buffs=buffs)

        if self.phase == 'windup':
            if a.get('track', True) is not False:
                self._turn_toward(px, pz, d['turnSpeed'] * 0.5 * dt)
            if not visible() and not a.get('blind'):
                self.phase = 'recover'
                self.timer = 0.0
                return self._frame(events=events)
            if d.get('flyer'):
                self._height = max(0.6, d['flyer']['height'] * (1 - self.timer / a['windup']))
            telegraph = self._shapes_now()
            if self.timer < a['windup'] * self._tempo():
                return self._frame(events=events, telegraph=telegraph)
            self.phase = 'strike'
            self.timer = 0.0

        if self.phase == 'strike':
            # 突進：向きのまま走る。壁や障害物に当たると、長くよろめく（大きな隙）
            if a.get('dash'):
                fx, fz = math.sin(self.facing), math.cos(self.facing)
                moved = self._move_toward(self.x + fx * 10, self.z + fz * 10, a['dash'], dt, step)
                if moved < 0.5 and d.get('wallStun'):
                    self.dash_blocked = True
                    events.append({'type': 'wallHit', 'id': self.id, 'x': self.x, 'z': self.z})
            # 同じ攻撃は一度しか当たらない（key で群れのまとめ役が重ねて当てない）
            damage = js_round(a['damage'] * (1.3 if self.buffed_for > 0 else 1))
            strikes = [{'key': f'{self.id}:{self.attack_count}', 'shape': s, 'damage': damage} for s in self._shapes_now()]
            first = not self.struck
            self.struck = True
            spawns = [{**a['spawn'], **self._spawn_point(a)}] if first and a.get('spawn') else []
            if self.dash_blocked:
                self.phase = 'stun'
                self.timer = -d['wallStun']
                return self._frame(events=events, strikes=[], spawns=spawns)
            if self.timer < a['active']:
                return self._frame(events=events, strikes=strikes if first or a.get('continuous') else [], spawns=spawns)
            # 続けて出す技は、隙をはさまずに次の予兆へ
            nxt = next((i for i, o in enumerate(d['attacks']) if o['name'] == a['next']), -1) if a.get('next') else -1
            if nxt >= 0:
                self._begin_attack(nxt, player)
                return self._frame(events=events, telegraph=self._shapes_now())
            self.phase = 'recover'
            self.timer = 0.0
            if d.get('flyer'):
                self.landed = a.get('landAfter', 1.6)
                self._height = 0

        if self.phase == 'recover':
            if self.timer < (self.attack.get('recover', 0.8) if self.attack else 0.8):
                return self._frame(events=events)
            self.phase = 'chase'
            self.timer = 0.0
        return self._frame(events=events)

    def _begin_attack(self, index, player):
        a = self.defn['attacks'][index]
        self.attack = a
        self.cooldowns[index] = a.get('cooldown', 1) * self._tempo()
        self.phase = 'channel' if a.get('buff') else 'windup'
        self.timer = 0.0
        self.dash_blocked = False
        self.struck = False
        self.attack_count += 1
        # 狙い撃ちは、予兆を出した時の主人公の場所に落ちる
        self.aim = {'x': player['x'], 'z': player['z']} if a.get('aim') == 'target' else None
        # ばらまく技：主人公のまわりに、いくつもの円（ひとつは足もと。すき間が安全）
        self.scattered = None
        if a.get('scatter'):
            self.scattered = [{'type': 'circle', 'x': player['x'], 'z': player['z'], 'radius': a['radius']}]
            for _ in range(1, a['scatter']['count']):
                ang = self.random() * math.pi * 2
                r = a['scatter']['spread'] * math.sqrt(self.random())
                self.scattered.append({'type': 'circle', 'x': player['x'] + math.sin(ang) * r,
                                       'z': player['z'] + math.cos(ang) * r, 'radius': a['radius']})

    def _shapes_now(self):
        if self.scattered:
            return self.scattered
        if self.aim:
            return [{'type': 'circle', 'x': self.aim['x'], 'z': self.aim['z'], 'radius': self.attack['radius']}]
        return [attack_shape(self.attack, self.x, self.z, self.facing)]

    def _spawn_point(self, a):
        if self.aim:
            return {'x': self.aim['x'], 'z': self.aim['z']}
        dist = a.get('spawnDistance', 3)
        return {'x': self.x + math.sin(self.facing) * dist, 'z': self.z + math.cos(self.facing) * dist}

    def buff(self, seconds):
        """詠唱で強められた"""
        self.buffed_for = max(self.buffed_for, seconds)

    def wake(self):
        """登場の合図で起こす（隠れて・眠って待っているボス）"""
        if self.phase not in ('hidden', 'dormant'):
            return
        self.phase = 'awaken'
        self.timer = 0.0

    def kill(self):
        self._hp = 0
        self.phase = 'dead'
        self.timer = 0.0
