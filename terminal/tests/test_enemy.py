# 段階1：敵の共通の頭脳。Web 版の tests/enemy.test.js と同じ内容
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.enemy import Enemy, attack_shape  # noqa: E402


def free(pos, d, distance):
    return {'x': pos['x'] + d['x'] * distance, 'z': pos['z'] + d['z'] * distance}


def see(*_):
    return True


POST = {'id': 'e', 'x': 0, 'z': 0, 'facing': 0}
SWIPE = {'name': 'swipe', 'range': [0, 2], 'windup': 0.6, 'active': 0.2, 'recover': 0.8, 'cooldown': 1, 'damage': 10, 'shape': 'sector', 'radius': 2}
BASE = {'kind': 'test', 'hp': 100, 'defense': 0, 'awaken': 0.2, 'attacks': [SWIPE]}


def fixed():
    return 0.9


def make(defn, post=POST, random=fixed):
    return Enemy(defn, post, random=random)


def run(enemy, seconds, player, step=free, allies=()):
    frames = []
    t = 0.0
    while t < seconds - 1e-9:
        frames.append(enemy.update(1 / 60, {'x': player[0], 'z': player[1]}, see, step, allies))
        t += 1 / 60
    return frames


def tick(enemy, player, dt=1 / 60, allies=()):
    return enemy.update(dt, {'x': player[0], 'z': player[1]}, see, free, allies)


FRONT = {'attack': 10, 'power': 1, 'from': {'x': 0, 'z': 1}}
BACK = {'attack': 10, 'power': 1, 'from': {'x': 0, 'z': -1}}


class EnemyTest(unittest.TestCase):
    def test_windup_strike_recover_and_single_hit(self):
        frames = run(make(BASE), 3, (0, 1.5))
        first_strike = next(i for i, f in enumerate(frames) if f['strikes'])
        first_windup = next(i for i, f in enumerate(frames) if f['phase'] == 'windup')
        self.assertGreater(first_strike, first_windup)
        self.assertEqual(len(frames[first_windup]['telegraph']), 1)
        self.assertAlmostEqual((first_strike - first_windup) / 60, 0.6, places=1)
        keys = [s['key'] for f in frames for s in f['strikes']]
        self.assertEqual(keys.count(keys[0]), 1)
        self.assertTrue(any(f['phase'] == 'recover' for f in frames[first_strike:]))

    def test_dormant_until_near(self):
        enemy = make(BASE)
        self.assertEqual(run(enemy, 1, (0, 30))[-1]['phase'], 'dormant')
        self.assertEqual(run(enemy, 1, (0, 5))[-1]['phase'], 'chase')

    def test_hidden_until_close(self):
        enemy = make({**BASE, 'startHidden': True, 'ambush': 3})
        self.assertEqual(run(enemy, 1, (0, 6))[-1]['phase'], 'hidden')
        self.assertTrue(enemy.hit(FRONT)['blocked'])
        self.assertEqual(run(enemy, 0.1, (0, 2))[-1]['phase'], 'awaken')

    def test_flyer_lands_after_attack(self):
        dive = {**SWIPE, 'range': [0, 6], 'windup': 0.8, 'landAfter': 1.6}
        enemy = make({**BASE, 'flyer': {'height': 2.5}, 'attacks': [dive]})
        run(enemy, 0.3, (0, 4))
        self.assertGreater(enemy.height(), 2)
        result = enemy.hit(FRONT)
        self.assertEqual((result['damage'], result.get('airborne')), (0, True))
        frames = run(enemy, 1.2, (0, 4))
        self.assertTrue(any(f['strikes'] for f in frames))
        self.assertEqual(enemy.height(), 0)
        self.assertGreater(enemy.hit(FRONT)['damage'], 0)
        run(enemy, 2.2, (0, 30))
        self.assertGreater(enemy.height(), 2)

    def test_front_armor(self):
        defn = {**BASE, 'frontArmor': {'angle': math.pi / 3, 'defense': 300}}
        self.assertGreater(make(defn).hit(BACK)['damage'], make(defn).hit(FRONT)['damage'] * 2)

    def test_back_weak(self):
        defn = {**BASE, 'backWeak': True}
        self.assertEqual(make(defn).hit(BACK)['damage'], 15)
        self.assertEqual(make(defn).hit(FRONT)['damage'], 10)

    def test_shield_blocks_and_breaks(self):
        enemy = make({**BASE, 'guard': {'breakStun': 1.5}})
        run(enemy, 0.5, (0, 5))
        self.assertTrue(tick(enemy, (0, 5))['guarding'])
        light = enemy.hit({**FRONT, 'from': {'x': 0, 'z': 5}})
        self.assertTrue(light['blocked'])
        self.assertEqual(light['damage'], 3)
        before = tick(enemy, (0, 5))['hp']
        heavy = enemy.hit({**FRONT, 'power': 2.2, 'from': {'x': 0, 'z': 5}})
        self.assertTrue(heavy['guardBreak'])
        after = run(enemy, 1, (0, 5))[-1]
        self.assertEqual(after['hp'], before - heavy['damage'])
        self.assertEqual(after['phase'], 'stun')

    def test_chant_buffs_and_is_interrupted(self):
        chant = {'name': 'chant', 'range': [0, 12], 'windup': 1.5, 'recover': 1, 'cooldown': 6, 'buff': {'radius': 6, 'seconds': 8}}
        defn = {**BASE, 'superArmor': True, 'attacks': [chant]}
        allies = [{'id': 'friend', 'x': 2, 'z': 0, 'alive': True}, {'id': 'far', 'x': 20, 'z': 0, 'alive': True}]
        frames = run(make(defn), 2.2, (0, 8), allies=allies)
        self.assertEqual([b for f in frames for b in f['buffs']], [{'id': 'friend', 'seconds': 8}])
        other = make(defn)
        run(other, 0.6, (0, 8), allies=allies)
        self.assertEqual(tick(other, (0, 8), allies=allies)['phase'], 'channel')
        other.hit(FRONT)
        self.assertEqual([b for f in run(other, 2, (0, 8), allies=allies) for b in f['buffs']], [])

    def test_buffed_hits_harder(self):
        enemy = make(BASE)
        enemy.buff(5)
        strikes = [s for f in run(enemy, 2, (0, 1.5)) for s in f['strikes']]
        self.assertEqual(strikes[0]['damage'], 13)

    def test_charge_into_wall_stuns_long(self):
        charge = {'name': 'charge', 'range': [3, 12], 'windup': 0.8, 'active': 1.2, 'recover': 0.6, 'cooldown': 3, 'damage': 20, 'shape': 'circle', 'radius': 1.2, 'dash': 9}

        def wall(pos, d, distance):
            return {'x': pos['x'], 'z': pos['z']} if pos['z'] + d['z'] * distance > 2 else free(pos, d, distance)

        enemy = make({**BASE, 'attacks': [charge], 'wallStun': 2.5}, post={**POST, 'z': -4})
        frames = run(enemy, 2, (0, 4), step=wall)
        self.assertTrue(any(e['type'] == 'wallHit' for f in frames for e in f['events']))
        stunned = next(i for i, f in enumerate(frames) if f['phase'] == 'stun')
        stun_frames = len([f for f in frames[stunned:] if f['phase'] == 'stun'])
        self.assertGreater(stun_frames / 60, min(2.5, (len(frames) - stunned) / 60) - 0.1)

    def test_weak_parts_exposed_in_recover(self):
        slam = {**SWIPE, 'recover': 2}
        defn = {**BASE, 'hp': 2000, 'defense': 60, 'superArmor': True, 'attacks': [slam],
                'weakParts': {'count': 2, 'hp': 30, 'defenseDrop': 25, 'stun': 1.5}}
        enemy = make(defn)
        normal = make(defn).hit(FRONT)['damage']
        frame = None
        for _ in range(300):
            frame = tick(enemy, (0, 1.5))
            if frame['phase'] == 'recover':
                break
        self.assertTrue(frame['exposed'])
        weak_hit = enemy.hit(FRONT)
        self.assertTrue(weak_hit['weak'])
        self.assertGreater(weak_hit['damage'], normal)
        while tick(enemy, (0, 1.5), dt=0)['partsBroken'] == 0:
            if not enemy.hit(FRONT)['weak']:
                break
        broken = tick(enemy, (0, 1.5))
        self.assertEqual(broken['partsBroken'], 1)
        self.assertEqual(broken['phase'], 'stun')

    def test_leash_returns_home(self):
        enemy = make({**BASE, 'leash': 6, 'speed': 3})
        run(enemy, 1, (0, 5))
        frames = run(enemy, 8, (0, 20))
        self.assertTrue(any(f['phase'] == 'return' for f in frames))
        self.assertLess(math.hypot(frames[-1]['x'], frames[-1]['z']), 0.2)

    def test_dead_is_still_and_reset(self):
        enemy = make({**BASE, 'hp': 5})
        self.assertTrue(enemy.hit(FRONT)['dead'])
        self.assertFalse(enemy.alive())
        self.assertEqual(run(enemy, 1, (0, 1))[-1]['strikes'], [])
        enemy.reset()
        self.assertTrue(enemy.alive())

    def test_band_shape(self):
        band = attack_shape({'shape': 'band', 'length': 6, 'width': 1}, 0, 0, 0)
        self.assertEqual((band['type'], round(band['x'], 6), band['z'], band['length']), ('band', 0, 3, 6))

    def test_aimed_shot_and_web(self):
        shot = {'name': 'web', 'range': [2, 10], 'windup': 0.8, 'active': 0.2, 'recover': 1, 'cooldown': 5, 'damage': 4,
                'shape': 'circle', 'radius': 1.4, 'aim': 'target', 'spawn': {'type': 'web', 'radius': 1.4}}
        enemy = make({**BASE, 'attacks': [shot], 'keepDistance': 4})
        frames = run(enemy, 0.5, (0, 6))
        windup = next(f for f in frames if f['phase'] == 'windup')
        self.assertEqual((windup['telegraph'][0]['type'], windup['telegraph'][0]['x'], windup['telegraph'][0]['z']), ('circle', 0, 6))
        strike = next(f for f in run(enemy, 1, (3, 6)) if f['strikes'])
        self.assertEqual((strike['strikes'][0]['shape']['x'], strike['strikes'][0]['shape']['z']), (0, 6))
        self.assertEqual(strike['spawns'], [{'type': 'web', 'radius': 1.4, 'x': 0, 'z': 6}])

    def test_kill_keeps_dead(self):
        enemy = make(BASE)
        enemy.kill()
        self.assertFalse(enemy.alive())
        self.assertEqual(run(enemy, 1, (0, 1))[-1]['phase'], 'dead')

    def test_unbreakable_shield(self):
        enemy = make({**BASE, 'guard': {'breakStun': 1.5, 'unbreakable': True}})
        run(enemy, 0.5, (0, 5))
        heavy = enemy.hit({**FRONT, 'power': 2.2, 'from': {'x': 0, 'z': 5}})
        self.assertFalse(heavy.get('guardBreak'))
        self.assertTrue(heavy['blocked'])
        frame = None
        for _ in range(300):
            frame = tick(enemy, (0, 1.5))
            if frame['phase'] == 'recover':
                break
        self.assertFalse(frame['guarding'])
        self.assertFalse(enemy.hit({**FRONT, 'from': {'x': 0, 'z': 1.5}}).get('blocked'))

    def test_chained_attack(self):
        leap = {'name': 'leap', 'range': [0, 6], 'windup': 0.5, 'active': 0.3, 'recover': 0.2, 'cooldown': 4, 'damage': 10, 'shape': 'circle', 'radius': 1.5, 'dash': 8, 'next': 'slash'}
        slash = {'name': 'slash', 'range': [99, 100], 'windup': 0.3, 'active': 0.2, 'recover': 1.5, 'cooldown': 1, 'damage': 8, 'shape': 'sector', 'radius': 2}
        frames = run(make({**BASE, 'attacks': [leap, slash]}), 3, (0, 4))
        names = [f['attackName'] for f in frames if f['phase'] == 'windup']
        self.assertIn('leap', names)
        self.assertIn('slash', names)
        leap_end = next(i for i, f in enumerate(frames) if i > 0 and frames[i - 1]['attackName'] == 'leap' and f['attackName'] == 'slash')
        self.assertGreater(leap_end, 0)
        self.assertFalse(any(i > 0 and f['phase'] == 'chase' and frames[i - 1]['phase'] == 'strike' for i, f in enumerate(frames[:leap_end])))

    def test_scatter(self):
        snow = {'name': 'snow', 'range': [0, 12], 'windup': 1, 'active': 0.2, 'recover': 1, 'cooldown': 6, 'damage': 20,
                'shape': 'circle', 'radius': 1.6, 'scatter': {'count': 6, 'spread': 5}}
        counter = [0.0]

        def rnd():
            counter[0] = (counter[0] + 0.37) % 1
            return counter[0]

        frames = run(make({**BASE, 'attacks': [snow]}, random=rnd), 2, (0, 6))
        windup = next(f for f in frames if f['phase'] == 'windup')
        self.assertEqual(len(windup['telegraph']), 6)
        for shape in windup['telegraph']:
            self.assertLessEqual(math.hypot(shape['x'], shape['z'] - 6), 5.01)
        self.assertEqual(len(next(f for f in frames if f['strikes'])['strikes']), 6)

    def test_wake(self):
        enemy = make({**BASE, 'startHidden': True, 'ambush': 0})
        self.assertEqual(run(enemy, 1, (0, 2))[-1]['phase'], 'hidden')
        enemy.wake()
        self.assertEqual(run(enemy, 0.1, (0, 2))[-1]['phase'], 'awaken')

    def test_enrage_shortens_windup(self):
        slow = {**SWIPE, 'windup': 1}
        defn = {**BASE, 'hp': 1000, 'superArmor': True, 'attacks': [slow], 'enrage': {'below': 0.5, 'tempo': 0.7}}

        def measure(enemy):
            frames = run(enemy, 4, (0, 1.5))
            start = next(i for i, f in enumerate(frames) if f['phase'] == 'windup')
            end = next(i for i, f in enumerate(frames) if i > start and f['phase'] == 'strike')
            return (end - start) / 60, frames[-1]['enraged']

        calm = measure(make(defn))
        angry = make(defn)
        angry.hit({'attack': 600, 'power': 1, 'from': {'x': 0, 'z': 1}})
        fast = measure(angry)
        self.assertFalse(calm[1])
        self.assertTrue(fast[1])
        self.assertAlmostEqual(fast[0], calm[0] * 0.7, places=1)


if __name__ == '__main__':
    unittest.main()
