# ゲーム本体：タイトル → 物語 ⇄ 一時停止、タイトル → 戦い ⇄ 一時停止 → 勝ち／負け（流れは story/flow.py の表）。
# タイトルは横から見た夕暮れの景色（world.py・knight.py）、戦いは斜め上から見下ろす森の広場（field.py・hero.py）。
# 戦いの描く順：地面 → 予告 → 立っている物（木・柱・結晶獣・騎士を奥から順に） → 効果 → 霧 → 文字。
import math
import random
import shutil
import time

from . import beast as beast_art
from . import hero as hero_art
from . import knight as knight_art
from .arena import M, Arena
from .field import DEPTH, Field
from .font import draw_center, measure
from .keyboard import Keyboard
from .palette import C, dither, hexint, mix
from .render import Canvas, Screen, text_width
from .story.beast_brain import BEAST_MAX_HP
from .story.player_actions import ATTACKS, MAX_STAMINA
from .story.shapes import shape_contains
from .story.flow import next_state
from .story.progress import Progress
from .story_scene import StoryScene
from .ui import Menu, draw_menu
from .world import World

FPS = 30
MIN_COLS, MIN_ROWS = 80, 24
GOLD_TEXT = [hexint(c) for c in ('#fff0b0', '#f0d070', '#d8b048', '#c09030', '#a07020', '#8a5c18', '#6a4410')]
RED_TEXT = [hexint(c) for c in ('#ff9080', '#f06050', '#d83a30', '#c02820', '#a01818', '#801010', '#600808')]
HELP = ' WASD/矢印 移動   J 攻撃（3連）   K/Space 回避   P/Q 一時停止 '
# ゲームの状態 → 流れの表（flow.py）の状態
FLOW = {'title': 'title', 'story': 'story', 'story_pause': 'storyPaused', 'play': 'playing', 'pause': 'paused',
        'won': 'result', 'lost': 'result'}
# 予告が始まったときの知らせ（種類ごとに最初の1回）
HINTS = {'slam': '前脚を振り上げた — 前に叩きつけが来る', 'charge': '頭を下げた — 突進が来る（帯の上から逃げる）',
         'rain': '結晶が光る — 印の場所に結晶が降る', 'spin': '体をひねった — まわりを尻尾がなぎ払う'}
STORY_PAUSE = [('resume', '続ける'), ('retry', 'チェックポイントからやり直す'), ('title', 'タイトルへ')]
BATTLE_PAUSE = [('resume', '続ける'), ('retry', 'やり直す'), ('title', 'タイトルへ')]


def screen_facing(facing):
    """Web 版の向き（atan2(x, z)）→ 画面の角度（0 が右、π/2 が手前）"""
    return math.atan2(math.cos(facing), math.sin(facing))


class Game:
    def __init__(self, cols, rows, seed=None, storage='default'):
        """storage：保存先（既定は ~/.silent_crown/save.json。テストでは MemoryStorage）"""
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.state = 'title'
        self.t = 0.0
        self.truecolor = True
        self.progress = Progress(storage)
        self.story = None
        self.resize(cols, rows)
        self.new_battle()
        self.to_title()

    def to_title(self):
        self.state = 'title'
        items = [('story', 'はじめから'), ('start', '結晶獣と戦う')]
        if self.progress.has_save():
            items.insert(0, ('continue', '続きから'))
        self.title_menu = Menu(items)
        self.confirm = None

    def _go(self, action):
        """流れの表で許される切り替えだけ行う"""
        target = next_state(FLOW[self.state], action)
        return target is not None

    def new_story(self, fresh):
        if fresh:
            self.progress.new_game()
        self.story = StoryScene(self.field, self.progress)
        self.state = 'story'

    # ── 画面の大きさ ──
    def resize(self, cols, rows):
        self.cols, self.rows = cols, rows
        self.too_small = cols < MIN_COLS or rows < MIN_ROWS
        self.w = cols
        self.h = rows * 2
        self.world = World(self.w, self.h, max(self.w * 2, 320), seed=self.seed)  # タイトルの景色
        self.field = Field(self.w, self.h, seed=self.seed)  # 戦いの場
        self.canvas = Canvas(self.w, self.h)
        if self.story is not None:
            self.story.field = self.field
        if hasattr(self, 'arena'):
            self.arena.field = self.field

    def new_battle(self):
        self.seed += 1
        # 戦いの決まりは Web 版と同じ（story/battle.py）。結晶獣は最初に動くか攻撃するまで待つ
        self.arena = Arena(self.field, seed=self.seed)
        self.particles = []
        self.numbers = []
        self.ghosts = []
        self.trail = []
        self.shake = 0.0
        self.messages = []
        self.cam = (0.0, 0.0)
        self.end_timer = 0.0
        self.hints = set()
        self.last_phase = None
        self.state = 'play'
        self._follow(0, snap=True)
        self._say('結晶獣を討て。オレンジの予告が出たら、回避で逃げる', 5.0)

    def _say(self, text, seconds, color=None):
        self.messages = [m for m in self.messages if m[0] != text]
        self.messages.append([text, seconds, color or C['ui_text']])

    # ── 1フレーム進める。False を返したら終了 ──
    def update(self, dt, keys, move):
        self.t += dt
        if 'quit' in keys and self.state in ('title', 'won', 'lost'):
            return False
        if self.too_small:
            return 'quit' not in keys

        if self.state == 'title':
            self._title(keys)
        elif self.state == 'story':
            if ('pause' in keys or 'quit' in keys) and self._go('pause'):
                self.state = 'story_pause'
                self.pause_menu = Menu(STORY_PAUSE)
                return True
            self.story.update(dt, keys, move)
        elif self.state == 'story_pause':
            action = 'resume' if 'pause' in keys else ('title' if 'quit' in keys else self.pause_menu.handle(keys))
            if action and self._go(action):
                if action == 'resume':
                    self.state = 'story'
                elif action == 'retry':
                    self.story.retry()
                    self.state = 'story'
                else:
                    self.to_title()
        elif self.state == 'play':
            if ('pause' in keys or 'quit' in keys) and self._go('pause'):
                self.state = 'pause'
                self.pause_menu = Menu(BATTLE_PAUSE)
                return True
            self._play(dt, keys, move)
        elif self.state == 'pause':
            action = 'resume' if 'pause' in keys else ('title' if 'quit' in keys else self.pause_menu.handle(keys))
            if action and self._go(action):
                if action == 'resume':
                    self.state = 'play'
                elif action == 'retry':
                    self.new_battle()
                else:
                    self.to_title()
        elif self.state in ('won', 'lost'):
            if 'retry' in keys:
                self.new_battle()
            elif 'enter' in keys:
                self.to_title()
            self._effects(dt)
        return True

    def _title(self, keys):
        if self.confirm is not None:
            # はじめから（保存がある）：上書きしてよいか確かめる
            action = self.confirm.handle(keys)
            if 'pause' in keys or action == 'no':
                self.confirm = None
            elif action == 'yes':
                self.new_story(fresh=True)
            return
        action = self.title_menu.handle(keys)
        if action is None and 'dodge' in keys:
            action = self.title_menu.items[self.title_menu.selected][0]
        if action == 'continue':
            self.new_story(fresh=False)
        elif action == 'story':
            if self.progress.has_save():
                self.confirm = Menu([('no', 'やめる'), ('yes', 'はじめからにする（保存を消す）')])
            else:
                self.new_story(fresh=True)
        elif action == 'start':
            self.new_battle()

    def _play(self, dt, keys, move):
        a = self.arena
        r = a.update(dt, keys, move)
        for event in r['events']:
            self._on_event(event)
        self._on_beast(r['beast'])
        sx, sy = a.to_field(a.pos['x'], a.pos['z'])
        state, k, combo = a.player_anim()
        facing = screen_facing(a.facing)
        # 回避の残像
        if state == 'dodge' and int(a.battle.actions.timer * 30) % 3 == 0:
            self.ghosts.append([sx, sy, facing, 0.2])
        # 斬撃の軌跡（剣先の通り道。地面の座標で覚える）
        if state == 'attack' and 0.25 < k < 0.75:
            angle, tip_h = hero_art.sword_angle('attack', facing, k, combo, self.t)
            _, (tx, ty) = hero_art.sword_tip(sx, sy * DEPTH, facing, angle, tip_h)
            self.trail.append([tx, ty, 0.18])
        self._effects(dt)
        self._follow(dt)
        if r['outcome'] != 'fighting':
            self.end_timer += dt
            if self.end_timer > 2.8:
                self.state = r['outcome']

    def _effects(self, dt):
        for part in self.particles:
            part[0] += part[2] * dt
            part[1] += part[3] * dt
            part[3] += part[7] * dt
            part[4] -= dt
        self.particles = [q for q in self.particles if q[4] > 0]
        for n in self.numbers:
            n[1] -= 10 * dt
            n[3] -= dt
        self.numbers = [n for n in self.numbers if n[3] > 0]
        for g in self.ghosts:
            g[3] -= dt
        self.ghosts = [g for g in self.ghosts if g[3] > 0][-3:]
        for tr in self.trail:
            tr[2] -= dt
        self.trail = [tr for tr in self.trail if tr[2] > 0][-10:]
        for m in self.messages:
            m[1] -= dt
        self.messages = [m for m in self.messages if m[1] > 0]
        self.shake = max(0.0, self.shake - dt)

    def _burst(self, x, y, count, colors, speed=40, gravity=90, life=0.6):
        """画面上（地面の奥行きを縮めた座標）の x, y から、破片を飛ばす"""
        rng = random.Random(int(x * 13 + y * 7 + self.t * 1000))
        for _ in range(count):
            a = rng.uniform(-math.pi, 0)
            v = rng.uniform(0.3, 1.0) * speed
            self.particles.append([x, y, math.cos(a) * v, math.sin(a) * v, life * rng.uniform(0.6, 1.2), life,
                                   rng.choice(colors), gravity])

    def _on_event(self, event):
        kind = event['type']
        a = self.arena
        if kind == 'beastHit':
            x, y = a.to_field(event['x'], event['z'])
            self.numbers.append([x, y * DEPTH - 26, str(event['damage']), 0.8, C['crystal_hi']])
            self._burst(x, y * DEPTH - 10, 10, [C['crystal_hi'], C['spark'], C['crystal']], speed=55)
            self.shake = max(self.shake, 0.06)
        elif kind == 'playerHit':
            x, y = a.to_field(a.pos['x'], a.pos['z'])
            self.numbers.append([x, y * DEPTH - 22, '-%d' % event['damage'], 0.9, C['hp']])
            self._burst(x, y * DEPTH - 8, 12, [C['blood'], C['spark'], C['hit']], speed=45)
            self.shake = max(self.shake, 0.22)
        elif kind == 'shake':
            self.shake = max(self.shake, 0.25 * event['strength'])
        elif kind == 'stagger':
            self._say('結晶獣がよろめいた！ 今が斬りこむ好機', 2.5, C['spark'])
        elif kind == 'enraged':
            self._say('結晶獣が怒った — 予告が短くなり、突進は2回続く', 3.0, C['warn'])
        elif kind == 'won':
            b = a.result['beast']['position']
            x, y = a.to_field(b['x'], b['z'])
            self._burst(x, y * DEPTH - 16, 70, [C['crystal'], C['crystal_hi'], C['crystal_dark'], C['spark']],
                        speed=90, gravity=60, life=1.4)
            self._say('結晶獣は砕け散った', 3.0, C['gold'])
        elif kind == 'lost':
            self._say('騎士は膝をついた……', 3.0, C['hp'])

    def _on_beast(self, beast):
        """予告の始まりの知らせ（種類ごとに最初の1回）と、当たった場所の破片"""
        a = self.arena
        attack = beast['attack']
        if beast['phase'] == 'telegraph' and self.last_phase != 'telegraph' and attack:
            text = HINTS.get(attack['kind'])
            if text and text not in self.hints:
                self.hints.add(text)
                self._say(text, 2.2, C['warn'])
        self.last_phase = beast['phase']
        kind = beast['strikeKind']
        for shape in beast['strikes']:
            x, y = a.to_field(shape['x'], shape['z'])
            if kind == 'slam':
                self._burst(x, y * DEPTH, 28, [C['rock'], C['rock_mid'], C['rock_hi'], C['crystal']], speed=70, gravity=160)
            elif kind == 'rain':
                self._burst(x, y * DEPTH, 12, [C['crystal'], C['crystal_hi'], C['crystal_dark']], speed=50, gravity=140)
            else:
                self._burst(x, y * DEPTH, 14, [C['rock'], C['rock_mid']], speed=50, gravity=160)

    # ── カメラ：主人公を中心に、結晶獣の方へ少し寄せる ──
    def _follow(self, dt, snap=False):
        a = self.arena
        px, py = a.to_field(a.pos['x'], a.pos['z'])
        b = a.result['beast']['position']
        bx, by = a.to_field(b['x'], b['z'])
        tx = px * 0.72 + bx * 0.28 - self.w / 2
        ty = (py * 0.72 + by * 0.28) * DEPTH - self.h / 2 - 4
        k = 1.0 if snap else 1 - math.exp(-dt * 4)
        cx, cy = self.cam
        cx += (tx - cx) * k
        cy += (ty - cy) * k
        cx = max(0.0, min(self.field.width - self.w, cx))
        cy = max(0.0, min(self.field.screen_h - self.h + 2, cy))
        self.cam = (cx, cy)

    # ── 描く ──
    def render(self):
        cv = self.canvas
        if self.too_small:
            cv.clear(C['ui_bg'])
            cv.put_center(cv.rows // 2, 'ターミナルを %d×%d 以上に広げてください（いま %d×%d）' % (MIN_COLS, MIN_ROWS, self.cols, self.rows), C['ui_text'])
            return cv
        if self.state == 'title':
            self._draw_title(cv)
            return cv
        scale = 2 if self.w >= 120 else 1
        if self.state in ('story', 'story_pause'):
            self.story.render(cv)
        else:
            self._draw_battle(cv)
        if self.state in ('pause', 'story_pause'):
            self._shade(cv, 0.5)
            top = self.h // 2 - 8 * scale - 10
            draw_center(cv, 'PAUSED', top, GOLD_TEXT, scale=scale, shadow=C['visor'])
            draw_menu(cv, '一時停止', self.pause_menu, (top + 8 * scale) // 2 + 2, self.t)
        elif self.state == 'won':
            self._shade(cv, 0.45)
            draw_center(cv, 'VICTORY', self.h // 2 - 14, GOLD_TEXT, scale=scale, shadow=C['visor'])
            m, s = divmod(int(self.arena.result['time']), 60)
            cv.put_center(self.rows // 2 + 2, '♛ 結晶獣を討伐した   時間 %d:%02d   残りの体力 %d' % (m, s, self.arena.result['player']['hp']), C['gold'], C['ui_bg'])
            cv.put_center(self.rows // 2 + 4, ' R：もう一度    Enter：タイトルへ    Q：終了 ', C['ui_text'], C['ui_bg'])
        elif self.state == 'lost':
            self._shade(cv, 0.55)
            draw_center(cv, 'YOU DIED', self.h // 2 - 14, RED_TEXT, scale=scale, shadow=C['visor'])
            cv.put_center(self.rows // 2 + 2, '結晶獣の残りの体力 %d / %d' % (self.arena.result['beast']['hp'], BEAST_MAX_HP), C['ui_dim'], C['ui_bg'])
            cv.put_center(self.rows // 2 + 4, ' R：もう一度    Enter：タイトルへ    Q：終了 ', C['ui_text'], C['ui_bg'])
        return cv

    def _shade(self, cv, amount):
        """画面を網点で暗くする（半透明の代わり）"""
        dark = C['visor']
        w = cv.w
        for y in range(cv.h):
            row = y * w
            for x in range(w):
                if dither(x, y, amount):
                    cv.px[row + x] = dark

    def _draw_battle(self, cv):
        a = self.arena
        r = a.result
        jitter = math.sin(self.t * 80) * 2 * min(1.0, self.shake * 5) if self.shake > 0 else 0
        cam_x, cam_y = self.cam[0] + jitter, self.cam[1]
        self.field.draw_ground(cv, cam_x, cam_y)
        self._draw_warnings(cv, cam_x, cam_y)

        # 立っている物を、足もとの奥行きの順に
        items = list(self.field.props_in_view(cam_x, cam_y))
        beast = r['beast']
        bfx, bfy = a.to_field(beast['position']['x'], beast['position']['z'])
        bx, by = bfx - cam_x, bfy * DEPTH - cam_y
        pose = a.beast_pose(self.t)

        def draw_beast(cv=cv):
            if beast['phase'] != 'dead' or pose.get('crumble', 0) < 0.9:
                hero_art.shadow(cv, bx, by, rx=30, ry=5)
            beast_art.draw(cv, bx, by, a.side, pose, self.t)
        items.append((bfy, draw_beast))

        pfx, pfy = a.to_field(a.pos['x'], a.pos['z'])
        facing = screen_facing(a.facing)

        def draw_knight(cv=cv):
            sx, sy = pfx - cam_x, pfy * DEPTH - cam_y
            for gx, gy, gf, life in self.ghosts:
                if life < 0.08:
                    continue
                cv.tint = mix(C['ghost'], C['visor'], 1 - life / 0.2)
                hero_art.draw(cv, gx - cam_x, gy * DEPTH - cam_y, gf, 'dodge', self.t, k=0.5)
            cv.tint = None
            mode = r['player']['mode']
            if mode == 'dead':
                if a.dead_time > 0.8:
                    knight_art.draw_fallen(cv, int(sx), int(sy), 1 if math.cos(facing) >= 0 else -1, self.t)
                else:
                    hero_art.draw(cv, sx, sy + 1, facing, 'dodge', self.t, k=0.5)
                return
            if mode == 'hit' and a.battle.actions.timer < 0.1:
                cv.tint = C['hit']
            state, k, combo = a.player_anim()
            m = r['player']['move']
            hero_art.draw(cv, sx, sy, facing, state, self.t, k=k, combo=combo, speed=m['speed'] * M,
                          move=(m['x'], m['z']))
            cv.tint = None
        items.append((pfy, draw_knight))

        items.sort(key=lambda item: item[0])
        for _, draw in items:
            draw(cv)

        # 結晶の雨：落ちる直前の結晶（いちばん手前）
        attack = beast['attack']
        if attack and attack['kind'] == 'rain' and beast['phase'] == 'telegraph' and attack['progress'] > 0.7:
            fall = (1 - attack['progress']) / 0.3
            for shape in attack['shapes']:
                fx, fy = a.to_field(shape['x'], shape['z'])
                x, y = fx - cam_x, fy * DEPTH - cam_y - fall * 70
                cv.line(x, y - 7, x, y, C['crystal'], thick=2)
                cv.set(x, y, C['crystal_hi'])

        # 斬撃の軌跡：新しい区間ほど明るく、古い区間は青く消えていく
        for i in range(1, len(self.trail)):
            (x0, y0, _), (x1, y1, l1) = self.trail[i - 1], self.trail[i]
            color = mix(C['crystal_dark'], C['slash'], min(1.0, l1 / 0.18))
            cv.line(x0 - cam_x, y0 - cam_y, x1 - cam_x, y1 - cam_y, color)

        for x, y, _, _, life, total, color, _ in self.particles:
            cv.set(x - cam_x, y - cam_y, color)
            if life > total * 0.6:
                cv.set(x - cam_x + 1, y - cam_y, color)

        self.field.draw_air(cv, cam_x, cam_y, self.t)
        self._draw_hud(cv)
        for x, y, text, life, color in self.numbers:
            cv.put(int(x - cam_x) - len(text) // 2, int(y - cam_y) // 2, text, color)

    def _draw_warnings(self, cv, cam_x, cam_y):
        """地面に描く予告：Web 版と同じ形（円・扇・帯）をそのまま塗る。縁は点滅、中は予告が進むほど濃く"""
        attack = self.arena.result['beast']['attack']
        if not attack:
            return
        a = self.arena
        blink = math.sin(self.t * 14) > 0
        warn, warn_dark = C['warn'], C['warn_dark']
        for shape in attack['shapes']:
            reach = shape.get('radius', 0) + shape.get('length', 0) + shape.get('width', 0)
            fx, fy = a.to_field(shape['x'], shape['z'])
            x0, x1 = int(fx - reach * M - cam_x) - 1, int(fx + reach * M - cam_x) + 2
            y0, y1 = int((fy - reach * M) * DEPTH - cam_y) - 1, int((fy + reach * M) * DEPTH - cam_y) + 2

            def inside(sx, sy):
                mx, mz = a.to_meters(sx + cam_x, (sy + cam_y) / DEPTH)
                return shape_contains(shape, {'x': mx, 'z': mz})
            for sy in range(max(0, y0), min(cv.h, y1)):
                for sx in range(max(0, x0), min(cv.w, x1)):
                    if not inside(sx, sy):
                        continue
                    edge = not (inside(sx - 1, sy) and inside(sx + 1, sy) and inside(sx, sy - 1) and inside(sx, sy + 1))
                    if attack['impact']:
                        cv.set(sx, sy, warn if edge or dither(sx, sy, 0.5) else warn_dark)
                    elif edge:
                        cv.set(sx, sy, warn if blink else warn_dark)
                    elif dither(sx, sy, 0.12 + 0.3 * attack['progress']):
                        cv.set(sx, sy, warn_dark)

    def _bar(self, cv, col, row, value, total, cells, fg, bg):
        filled = round(cells * max(0, value) / total)
        cv.put(col, row, '█' * filled, fg, C['ui_bg'])
        cv.put(col + filled, row, '░' * (cells - filled), bg, C['ui_bg'])
        return col + cells

    def _draw_hud(self, cv):
        r = self.arena.result
        p, beast = r['player'], r['beast']
        actions = self.arena.battle.actions
        cv.fill_row(0, 0, cv.w, C['ui_bg'])
        c = cv.put(1, 0, '♛ 王冠の騎士 ', C['gold'], C['ui_bg'])
        c = cv.put(c, 0, 'HP ', C['ui_dim'], C['ui_bg'])
        c = self._bar(cv, c, 0, p['hp'], actions.max_hp, 14, C['hp'], C['hp_dark'])
        c = cv.put(c, 0, ' %3d  ' % p['hp'], C['ui_text'], C['ui_bg'])
        c = cv.put(c, 0, 'ST ', C['ui_dim'], C['ui_bg'])
        self._bar(cv, c, 0, p['stamina'], MAX_STAMINA, 10, C['st'], C['st_dark'])
        angry = beast['enraged'] and beast['phase'] != 'dead'
        label = '✦ 結晶獣' + ('【激昂】' if angry else '') + ' '
        cells = max(10, min(30, cv.w // 4))
        start = cv.w - cells - text_width(label) - 1
        cv.put(start, 0, label, C['warn'] if angry else C['boss'], C['ui_bg'])
        self._bar(cv, start + text_width(label), 0, beast['hp'], BEAST_MAX_HP, cells, C['boss'], C['boss_dark'])
        # 下の行：操作
        cv.fill_row(cv.rows - 1, 0, cv.w, C['ui_bg'])
        cv.put(max(0, (cv.w - text_width(HELP)) // 2), cv.rows - 1, HELP, C['ui_dim'], C['ui_bg'])
        # 知らせ（上の方、中央）
        for i, (text, left, color) in enumerate(self.messages[-2:]):
            if left > 0.25 or int(self.t * 10) % 2:
                cv.put_center(2 + i, ' %s ' % text, color, C['ui_bg'])
        # 連撃の段
        if p['mode'] == 'attack':
            cv.put(1, 1, '⚔' + '▮' * (actions.stage + 1) + '▯' * (len(ATTACKS) - actions.stage - 1), C['steel'], C['ui_bg'])

    def _title_text(self, cv, text, center, y, scale):
        from .font import draw_text
        draw_text(cv, text, center - measure(text, scale) // 2, y, GOLD_TEXT, scale=scale, shadow=C['visor'])

    def _put_at(self, cv, center, row, text, fg, bg):
        cv.put(center - text_width(text) // 2, row, text, fg, bg)

    def _draw_title_menu(self, cv, center, row):
        """題字の下の選択肢（今までの「▶ Enter ではじめる」と同じ場所・同じ色）"""
        menu = self.confirm or self.title_menu
        if self.confirm is not None:
            self._put_at(cv, center, row, ' 保存した進み具合を消して、はじめから？ ', C['warn'], C['ui_bg'])
            row += 1
        for i, label in enumerate(menu.labels()):
            chosen = i == menu.selected
            if chosen and int(self.t * 2) % 2 == 1:
                text = '   %s   ' % label
            else:
                text = (' ▶ %s   ' if chosen else '   %s   ') % label
            self._put_at(cv, center, row + i, text, C['ui_text'] if chosen else C['ui_dim'], C['ui_bg'])
        self._put_at(cv, center, row + len(menu.labels()), ' ↑↓ で選び、Enter で決める ', C['ui_dim'], None)

    def _draw_title(self, cv):
        cam = 40 + math.sin(self.t * 0.15) * 30
        self.world.draw_back(cv, cam, self.t)
        g = self.world.ground_y
        big = self.w >= 120 and self.h >= 60
        scale = 2 if big else 1
        # 騎士を大きく（別の画用紙に描いて拡大）
        figure = Canvas(40, 34)
        pose = knight_art.pose_for('idle', self.t, 0, 0, 0, 0, 0)
        pose['cape_lift'] = 0.25 + 0.15 * math.sin(self.t * 0.8)
        knight_art.draw(figure, 22, 32, 1, pose, self.t)
        fx = int(self.w * 0.14) - 22 * scale
        # 結晶獣（右奥、半分は画面の外）
        beast_art.draw(cv, int(self.w * 0.97), g, -1, {'glow': 0.4 + 0.4 * math.sin(self.t * 2)}, self.t)
        cv.blit(figure, fx, g - 32 * scale + 1, scale=scale)
        self.world.draw_front(cv, cam, self.t)
        # 題字：騎士の右、画面の上の方
        center = int(self.w * 0.52)
        top = max(3, self.h // 10)
        title_scale = 2 if self.h >= 90 and measure('THE SILENT', 2) < self.w * 0.6 else 1
        crown_scale = title_scale + 1
        self._title_text(cv, 'THE SILENT', center, top, title_scale)
        self._title_text(cv, 'CROWN', center, top + 9 * title_scale, crown_scale)
        row = (top + 9 * title_scale + 8 * crown_scale) // 2 + 2
        self._put_at(cv, center, row, '── 沈黙の王冠 ──', C['ui_frame'], None)
        self._draw_title_menu(cv, center, row + 2)
        # 操作の枠（罫線）
        lines = ['WASD / 矢印　移動', 'J / Z　　攻撃（3連）', 'K / Space　回避（無敵）', 'P / Esc　一時停止', 'Q　　　　終了']
        width = max(text_width(s) for s in lines) + 4
        col = cv.w - width - 3
        top_row = cv.rows - len(lines) - 4
        frame = C['ui_frame']
        cv.put(col, top_row, '┌' + '─' * (width - 2) + '┐', frame, C['ui_bg'])
        for i, s in enumerate(lines):
            cv.put(col, top_row + 1 + i, '│ ', frame, C['ui_bg'])
            end = cv.put(col + 2, top_row + 1 + i, s, C['ui_text'], C['ui_bg'])
            cv.put(end, top_row + 1 + i, ' ' * (col + width - 1 - end), C['ui_text'], C['ui_bg'])
            cv.put(col + width - 1, top_row + 1 + i, '│', frame, C['ui_bg'])
        cv.put(col, top_row + 1 + len(lines), '└' + '─' * (width - 2) + '┘', frame, C['ui_bg'])
        mode = '24ビット色' if self.truecolor else '256色'
        cv.put(1, cv.rows - 1, ' %s・%d×%d ' % (mode, self.cols, self.rows), C['ui_dim'], C['ui_bg'])


def run(seed=None, truecolor=None):
    size = shutil.get_terminal_size((100, 32))
    game = Game(size.columns, size.lines, seed=seed)
    with Keyboard() as keyboard, Screen(truecolor=truecolor) as screen:
        game.truecolor = screen.truecolor
        last = time.monotonic()
        checked = last
        while True:
            now = time.monotonic()
            dt = min(0.05, now - last)
            last = now
            if now - checked > 0.5:
                checked = now
                size = shutil.get_terminal_size((game.cols, game.rows))
                if (size.columns, size.lines) != (game.cols, game.rows):
                    game.resize(size.columns, size.lines)
                    screen.invalidate()
                    screen.stream.write('\x1b[2J')
            keys, move = keyboard.poll(now)
            if not game.update(dt, keys, move):
                break
            screen.draw(game.render())
            spare = 1 / FPS - (time.monotonic() - now)
            if spare > 0:
                time.sleep(spare)
