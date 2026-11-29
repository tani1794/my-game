# 地図の部品。Web 版 src/areas/kit.js と同じ：床（四角・道・円）と壁で、歩ける範囲と高さを決める。
# 上下に重なる場所もあるので、高さは「今いる高さから行ける床」で決める。
# 仕掛けで出る床・消える壁は when（その印があるとき）／unless（その印がないとき）で表す。
#
# 床：
#   {'type': 'rect', 'x0', 'x1', 'z0', 'z1', 'y'}                   平らな四角
#   {'type': 'rect', ..., 'y', 'toY', 'axis': 'z'}                  坂（axis の向きに y → toY）
#   {'type': 'path', 'points': [[x, z, y], ...], 'width'}           道・橋・階段
#   {'type': 'circle', 'x', 'z', 'radius', 'y'}                     円い広場
# 壁：{'from': [x, z], 'to': [x, z], 'thickness', 'height', 'base'?}
import math
from collections import deque

from .damage import js_round

STEP = 0.75  # 1回の移動で上り下りできる高さ
PLAYER_MARGIN = 0.3


def _active(item, state):
    if item.get('when') and not state.get(item['when']):
        return False
    if item.get('unless') and state.get(item['unless']):
        return False
    return True


def floor_height(floor, x, z):
    """床の上なら、その場所の高さ。床の外なら None"""
    if floor['type'] == 'rect':
        if x < floor['x0'] or x > floor['x1'] or z < floor['z0'] or z > floor['z1']:
            return None
        if 'toY' not in floor:
            return floor['y']
        if floor.get('axis') == 'x':
            t = (x - floor['x0']) / (floor['x1'] - floor['x0'])
        else:
            t = (z - floor['z0']) / (floor['z1'] - floor['z0'])
        return floor['y'] + (floor['toY'] - floor['y']) * t
    if floor['type'] == 'circle':
        return floor['y'] if math.hypot(x - floor['x'], z - floor['z']) <= floor['radius'] else None
    # 道：いちばん近い区間で、幅の内側なら高さをつなぐ
    best = None
    half = floor['width'] / 2
    pts = floor['points']
    for (ax, az, ay), (bx, bz, by) in zip(pts, pts[1:]):
        dx, dz = bx - ax, bz - az
        t = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz)))
        d = math.hypot(x - (ax + dx * t), z - (az + dz * t))
        if d <= half and (best is None or d < best[0]):
            best = (d, ay + (by - ay) * t)
    return best[1] if best else None


def wall_box(wall):
    (ax, az), (bx, bz) = wall['from'], wall['to']
    length = math.hypot(bx - ax, bz - az)
    base = wall.get('base', 0)
    return {'type': 'box', 'x': (ax + bx) / 2, 'z': (az + bz) / 2, 'hx': length / 2, 'hz': wall['thickness'] / 2,
            'angle': -math.atan2(bz - az, bx - ax), 'y0': base, 'y1': base + wall['height'],
            'when': wall.get('when'), 'unless': wall.get('unless')}


class Level:
    def __init__(self, floors=(), walls=(), colliders=()):
        self.floors = list(floors)
        self.walls = list(walls)
        self.wall_boxes = [wall_box(w) for w in self.walls]
        self.extra = list(colliders)
        self.all = self.wall_boxes + self.extra

    def heights(self, x, z, state):
        out = []
        for floor in self.floors:
            if not _active(floor, state):
                continue
            h = floor_height(floor, x, z)
            if h is not None:
                out.append(h)
        return out

    def height_at(self, x, z, y=0, state=None):
        """今の高さ y にいちばん近い床の高さ。床がなければ y のまま"""
        best = None
        for h in self.heights(x, z, state or {}):
            if best is None or abs(h - y) < abs(best - y):
                best = h
        return y if best is None else best

    def walkable(self, x, z, y=0, state=None):
        return any(abs(h - y) <= STEP for h in self.heights(x, z, state or {}))

    def colliders(self, state=None, y=None):
        state = state or {}
        out = []
        for c in self.all:
            if not _active(c, state):
                continue
            if y is None or c.get('y0') is None or c['y0'] - 1 <= y <= c['y1']:
                out.append(c)
        return out


def blocked(colliders, x, z):
    for c in colliders:
        if c.get('type') == 'box':
            dx, dz = x - c['x'], z - c['z']
            lx = dx * math.cos(c['angle']) - dz * math.sin(c['angle'])
            lz = dx * math.sin(c['angle']) + dz * math.cos(c['angle'])
            if abs(lx) < c['hx'] + PLAYER_MARGIN and abs(lz) < c['hz'] + PLAYER_MARGIN:
                return True
        elif math.hypot(x - c['x'], z - c['z']) < c['radius'] + PLAYER_MARGIN:
            return True
    return False


def reachable(level, start, goal, state=None, step=0.5, limit=400000):
    """格子の上を歩いてたどり、start から goal（の 1.5m 以内）へ行けるか。仕掛けの前後の確認用"""
    state = state or {}

    def key(x, z, y):
        return (js_round(x / step), js_round(z / step), js_round(y * 2))

    p0 = {'x': start['x'], 'z': start['z'], 'y': level.height_at(start['x'], start['z'], start.get('y', 0), state)}
    seen = {key(p0['x'], p0['z'], p0['y'])}
    queue = deque([p0])
    while queue and len(seen) < limit:
        p = queue.popleft()
        if math.hypot(p['x'] - goal['x'], p['z'] - goal['z']) < 1.5 and ('y' not in goal or abs(p['y'] - goal['y']) < 1.5):
            return True
        for dx, dz in ((step, 0), (-step, 0), (0, step), (0, -step)):
            x, z = p['x'] + dx, p['z'] + dz
            if not level.walkable(x, z, p['y'], state):
                continue
            y = level.height_at(x, z, p['y'], state)
            if blocked(level.colliders(state, y), x, z):
                continue
            k = key(x, z, y)
            if k in seen:
                continue
            seen.add(k)
            queue.append({'x': x, 'z': z, 'y': y})
    return False
