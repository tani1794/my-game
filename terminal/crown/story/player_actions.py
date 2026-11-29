# 主人公の行動（Web 版 src/combat/playerActions.js）：連続攻撃・回避・のけぞり・倒れる、スタミナと無敵時間。
# 画面にも入力にも依存しない。時間は update の dt だけで進む。
# 座標と向きは Web 版と同じ：地面の x（東）と z（南）、向きは atan2(x, z)。単位はメートルと秒。
# intent の move・target・self は (x, z) の組（Web 版の {x, z} と同じ意味）
import math

from .damage import js_round

MAX_HP = 100
MAX_STAMINA = 100

WALK_SPEED = 3
RUN_SPEED = 6
RUN_COST = 15  # 1秒あたり
STAMINA_REGEN = 30  # 1秒あたり
REGEN_DELAY = 0.5

DODGE_TIME = 0.55
DODGE_INVULNERABLE = 0.35
DODGE_SPEED = 7
DODGE_COST = 20

HIT_STUN = 0.4
COMBO_WINDOW = 0.4  # 当たる時間の終わりから
FACE_RANGE = 5

# power：技の倍率（damage.py の COMBO_POWER と同じ）。攻撃力 10 で 10・12・22
ATTACKS = (
    {'animation': '1H_Melee_Attack_Slice_Diagonal', 'duration': 0.5, 'hitStart': 0.15, 'hitEnd': 0.3, 'power': 1},
    {'animation': '1H_Melee_Attack_Slice_Horizontal', 'duration': 0.5, 'hitStart': 0.12, 'hitEnd': 0.27, 'power': 1.2},
    {'animation': '1H_Melee_Attack_Chop', 'duration': 0.6, 'hitStart': 0.25, 'hitEnd': 0.42, 'power': 2.2},
)

IDLE_INTENT = {'move': (0.0, 0.0), 'run': False, 'attack': False, 'dodge': False, 'target': None,
               'self': (0.0, 0.0), 'facing': 0.0, 'lockOn': False}


def wrap_angle(a):
    return math.atan2(math.sin(a), math.cos(a))


def dodge_animation(facing, direction):
    """回避の向きと、主人公の向きとの差から、前・後・左・右を選ぶ"""
    rel = wrap_angle(direction - facing)
    if abs(rel) <= math.pi / 4:
        return 'Dodge_Forward'
    if abs(rel) >= math.pi * 3 / 4:
        return 'Dodge_Backward'
    return 'Dodge_Left' if rel > 0 else 'Dodge_Right'


def _once(name):
    return {'name': name, 'loop': False, 'timeScale': 1}


class PlayerActions:
    """attack：攻撃力（進化前 10、誓剣ルーメン 35）。振りのダメージは攻撃力 × 技の倍率（防御は相手の側で計算する）"""

    def __init__(self, max_hp=MAX_HP, attack=10):
        self.max_hp = max_hp
        self._attack = attack
        self.reset()

    def reset(self):
        self._hp = self.max_hp
        self.stamina = float(MAX_STAMINA)
        self.since_stamina = REGEN_DELAY
        self.mode = 'free'
        self.timer = 0.0
        self.stage = 0  # 振っている段（0〜2）
        self.next_stage = 0  # 次に出す段
        self.combo_left = 0.0  # 受付の残り時間（free のとき）
        self.reserved = False  # 振っている途中の早押し
        self.swing_id = 0
        self.swing_face = None
        self.dodge = None  # {'x', 'z', 'face', 'animation'}

    def hp(self):
        return self._hp

    def attack(self):
        return self._attack

    def set_attack(self, value):
        self._attack = value

    def _use_stamina(self, amount):
        self.stamina = max(0.0, self.stamina - amount)
        self.since_stamina = 0.0

    def _start_attack(self, intent):
        self.mode = 'attack'
        self.timer = 0.0
        self.stage = self.next_stage
        self.next_stage = (self.stage + 1) % len(ATTACKS)
        self.reserved = False
        self.swing_id += 1
        # 出だしで1回だけ、近くの相手（ロックオン中は距離を問わず）を向く
        target, me = intent['target'], intent['self']
        near = target is not None and math.hypot(target[0] - me[0], target[1] - me[1]) <= FACE_RANGE
        if target is not None and (near or intent['lockOn']):
            self.swing_face = math.atan2(target[0] - me[0], target[1] - me[1])
        else:
            self.swing_face = intent['facing']

    def _start_dodge(self, intent):
        self._use_stamina(DODGE_COST)
        mx, mz = intent['move']
        direction = math.atan2(mx, mz) if math.hypot(mx, mz) > 0.1 else wrap_angle(intent['facing'] + math.pi)
        self.mode = 'dodge'
        self.timer = 0.0
        self.reserved = False
        self.next_stage = 0
        self.combo_left = 0.0
        self.dodge = {'x': math.sin(direction), 'z': math.cos(direction), 'face': intent['facing'],
                      'animation': dodge_animation(intent['facing'], direction)}

    def _frame(self, **extra):
        frame = {'mode': self.mode, 'hp': self._hp, 'stamina': self.stamina, 'swing': None, 'invulnerable': False,
                 'face': None, 'move': {'x': 0.0, 'z': 0.0, 'speed': 0.0},
                 'animation': {'name': 'Idle', 'loop': True, 'timeScale': 1}}
        frame.update(extra)
        return frame

    def update(self, dt, intent=None):
        intent = {**IDLE_INTENT, **(intent or {})}
        if self.mode == 'dead':
            return self._frame(animation=_once('Death_A'))

        # ── 入力 ──
        if intent['dodge'] and self.mode != 'dodge' and self.stamina >= DODGE_COST:
            self._start_dodge(intent)
        if intent['attack']:
            if self.mode == 'free':
                if self.combo_left <= 0:
                    self.next_stage = 0
                self._start_attack(intent)
            elif self.mode == 'attack':
                self.reserved = True

        # ── 時間を進める（回避中はスタミナを使っている扱い。回復は回避が終わってから数える） ──
        self.since_stamina = 0.0 if self.mode == 'dodge' else self.since_stamina + dt
        self.timer += dt

        if self.mode == 'attack':
            move = ATTACKS[self.stage]
            if self.timer >= move['duration']:
                finisher = self.stage == len(ATTACKS) - 1
                # 3段目のあとは、早押しがあっても一度止まる（4段目はない）
                if self.reserved and not finisher:
                    self._start_attack(intent)
                else:
                    self.reserved = False
                    self.mode = 'free'
                    self.combo_left = COMBO_WINDOW - (move['duration'] - move['hitEnd'])
                    if finisher:
                        self.next_stage = 0
        elif self.mode == 'dodge' and self.timer >= DODGE_TIME:
            self.mode = 'free'
            self.dodge = None
        elif self.mode == 'hit' and self.timer >= HIT_STUN:
            self.mode = 'free'
        elif self.mode == 'free':
            self.combo_left -= dt

        # ── 出力 ──
        out = self._output(dt, intent)
        if self.since_stamina >= REGEN_DELAY:
            self.stamina = min(float(MAX_STAMINA), self.stamina + STAMINA_REGEN * dt)
        out['stamina'] = self.stamina
        return out

    def _output(self, dt, intent):
        if self.mode == 'attack':
            move = ATTACKS[self.stage]
            swing = None
            if move['hitStart'] <= self.timer <= move['hitEnd']:
                swing = {'id': self.swing_id, 'damage': js_round(self._attack * move['power']),
                         'power': move['power'], 'stage': self.stage}
            return self._frame(animation=_once(move['animation']), face=self.swing_face, swing=swing)

        if self.mode == 'dodge':
            return self._frame(animation=_once(self.dodge['animation']), face=self.dodge['face'],
                               invulnerable=self.timer < DODGE_INVULNERABLE,
                               move={'x': self.dodge['x'], 'z': self.dodge['z'], 'speed': DODGE_SPEED})

        if self.mode == 'hit':
            return self._frame(animation=_once('Hit_A'))

        # free：歩き・走り。走りは動いているときだけスタミナを使う
        mx, mz = intent['move']
        raw = math.hypot(mx, mz)
        length = min(1.0, raw)
        moving = length > 0
        running = moving and intent['run'] and self.stamina > 0
        if running:
            self._use_stamina(RUN_COST * dt)
        speed = RUN_SPEED if running else WALK_SPEED * length
        animation = {'name': 'Idle', 'loop': True, 'timeScale': 1}
        if running:
            animation = {'name': 'Running_A', 'loop': True, 'timeScale': 1}
        elif moving:
            animation = {'name': 'Walking_A', 'loop': True, 'timeScale': max(0.5, speed / WALK_SPEED)}
        move = {'x': mx / raw, 'z': mz / raw, 'speed': speed} if moving else {'x': 0.0, 'z': 0.0, 'speed': 0.0}
        return self._frame(animation=animation, move=move)

    def take_hit(self, damage):
        """攻撃を受ける。無敵中・倒れた後は何もしない（当たったら True）"""
        if self.mode == 'dead':
            return False
        if self.mode == 'dodge' and self.timer < DODGE_INVULNERABLE:
            return False
        self._hp = max(0, self._hp - damage)
        self.timer = 0.0
        self.reserved = False
        self.next_stage = 0
        self.combo_left = 0.0
        self.dodge = None
        self.mode = 'dead' if self._hp == 0 else 'hit'
        return True
