# 物語の場面（段階1）：進行役（director）と会話の枠・目的・主人公の行動（Web 版の数値）をつなぐ。
# 地図は段階2で第一章の森を作るまで、戦いの森の広場（field.py）を仮の場所として使う。
# 物語の座標は Web 版と同じ（メートル、x 東・z 南）。画面へは 1m = PX_PER_M 単位で移す（奥行きは field の DEPTH で縮む）。
import math

from . import hero as hero_art
from .field import DEPTH
from .palette import C
from .story.director import Director
from .story.player_actions import ATTACKS, MAX_STAMINA, PlayerActions
from .story.script import CHAPTER_TITLE
from .render import text_width
from .ui import StoryHud, draw_dialogue, draw_interact, draw_objective

PX_PER_M = 44 / 3  # 戦いの歩く速さ（44）が Web 版の歩く速さ（3m/秒）になるように
HELP = ' WASD/矢印 移動  J 攻撃  K/Space 回避  Enter 会話を送る  Tab スキップ  P 一時停止 '


def screen_facing(facing):
    """Web 版の向き（atan2(x, z)）→ 画面の角度（0 が右、π/2 が手前）"""
    return math.atan2(math.cos(facing), math.sin(facing))


class StoryScene:
    def __init__(self, field, progress):
        self.field = field
        self.progress = progress
        self.director = Director(progress)
        self.hud = StoryHud()
        self.actions = PlayerActions()
        self.t = 0.0
        self.title_left = 0.0
        self.start()

    def _spawn(self):
        """復帰地点の位置。段階2で地図を作るまでは、どの復帰地点も広場の中央"""
        cx, cy = self.field.center
        self.x, self.z = cx / PX_PER_M, cy / PX_PER_M
        self.facing = 0.0
        self.anim = 'idle'
        self.anim_k = 0.0

    def start(self):
        """はじめて、または続きから入る"""
        self.actions.reset()
        self._spawn()
        out = self.director.begin()
        self.title_left = 4.0 if not self.progress.seen('wake') else 2.5
        self._apply(out)

    def retry(self):
        """チェックポイントからやり直す：流れている場面の結果だけ確定させ、復帰地点へ"""
        self.director.respawn()
        self.actions.reset()
        self._spawn()
        self._apply(self.director.update(0))

    def _apply(self, out):
        self.out = out
        self.hud.set_visible(True)
        self.hud.sync(out)

    def update(self, dt, keys, move):
        self.t += dt
        self.title_left = max(0.0, self.title_left - dt)
        advance = any(k in keys for k in ('enter', 'attack'))
        out = self.director.update(dt, {'advance': advance, 'skip': 'skip' in keys})
        self._apply(out)
        free = out['control'] and not out['blocking']
        mx, my = move if free else (0, 0)
        frame = self.actions.update(dt, {
            'move': (mx, my), 'attack': free and 'attack' in keys, 'dodge': free and 'dodge' in keys,
            'self': (self.x, self.z), 'facing': self.facing,
        })
        m = frame['move']
        nx = self.x + m['x'] * m['speed'] * dt
        nz = self.z + m['z'] * m['speed'] * dt
        if self._inside(nx, nz):
            self.x, self.z = nx, nz
        if frame['face'] is not None:
            self.facing = frame['face']
        elif m['speed'] > 0:
            self.facing = math.atan2(m['x'], m['z'])
        mode = frame['mode']
        if mode == 'attack':
            self.anim = 'attack'
            a = ATTACKS[self.actions.stage]
            self.anim_k = min(1.0, self.actions.timer / a['duration'])
        elif mode == 'dodge':
            self.anim = 'dodge'
            self.anim_k = min(1.0, self.actions.timer / 0.55)
        else:
            self.anim = 'walk' if m['speed'] > 0 else 'idle'
            self.anim_k = 0.0
        self.speed = m['speed'] * PX_PER_M
        self.move = (m['x'], m['z'])

    def _inside(self, x, z):
        px, py = x * PX_PER_M, z * PX_PER_M
        f = self.field
        if not (24 <= px <= f.width - 24 and 28 <= py <= f.height - 16):
            return False
        return all(math.hypot(px - ox, py - oy) >= r + 4 for ox, oy, r in f.obstacles)

    # ── 描く ──
    def camera(self, w, h):
        px, py = self.x * PX_PER_M, self.z * PX_PER_M
        cx = max(0.0, min(self.field.width - w, px - w / 2))
        cy = max(0.0, min(self.field.screen_h - h + 2, py * DEPTH - h / 2 - 4))
        return cx, cy

    def render(self, cv):
        cam_x, cam_y = self.camera(cv.w, cv.h)
        self.field.draw_ground(cv, cam_x, cam_y)
        items = list(self.field.props_in_view(cam_x, cam_y))
        px, py = self.x * PX_PER_M, self.z * PX_PER_M
        sx, sy = px - cam_x, py * DEPTH - cam_y

        def draw_knight(cv=cv):
            hero_art.shadow(cv, sx, sy, rx=5, ry=2)
            hero_art.draw(cv, sx, sy, screen_facing(self.facing), self.anim, self.t, k=self.anim_k,
                          combo=self.actions.stage, speed=getattr(self, 'speed', 0.0), move=getattr(self, 'move', (0, 0)))
        items.append((py, draw_knight))
        items.sort(key=lambda item: item[0])
        for _, draw in items:
            draw(cv)
        self.field.draw_air(cv, cam_x, cam_y, self.t)
        self._draw_hud(cv)

    def _draw_hud(self, cv):
        cv.fill_row(0, 0, cv.w, C['ui_bg'])
        c = cv.put(1, 0, '♛ 王冠の騎士 ', C['gold'], C['ui_bg'])
        c = cv.put(c, 0, 'HP ', C['ui_dim'], C['ui_bg'])
        hp = self.actions.hp()
        filled = round(14 * hp / self.actions.max_hp)
        c = cv.put(c, 0, '█' * filled + '░' * (14 - filled), C['hp'], C['ui_bg'])
        c = cv.put(c, 0, ' %3d  ST ' % hp, C['ui_dim'], C['ui_bg'])
        st = round(10 * self.actions.stamina / MAX_STAMINA)
        cv.put(c, 0, '█' * st + '░' * (10 - st), C['st'], C['ui_bg'])
        draw_objective(cv, self.hud, row=1)
        if self.title_left > 0 and (self.title_left > 0.4 or int(self.t * 10) % 2):
            cv.put_center(3, ' %s ' % CHAPTER_TITLE, C['gold'], C['ui_bg'])
        draw_dialogue(cv, self.hud, self.t)
        draw_interact(cv, self.hud, cv.rows - 2)
        if not self.hud.subtitle:
            cv.fill_row(cv.rows - 1, 0, cv.w, C['ui_bg'])
            cv.put(max(0, (cv.w - text_width(HELP)) // 2), cv.rows - 1, HELP, C['ui_dim'], C['ui_bg'])
