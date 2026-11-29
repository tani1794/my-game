# 攻撃の形（円・扇・帯）の当たり判定。Web 版 src/combat/shapes.js と同じ。
# 座標は Web 版と同じ（x は東、z は南、向き 0 は +z、角度 = atan2(x, z)）
import math

EPSILON = 1e-9
TAU = math.pi * 2


def angle_to(a, b):
    return math.atan2(b['x'] - a['x'], b['z'] - a['z'])


def angle_diff(a, b):
    # JS の % は割られる数の符号を残すので math.fmod を使う
    d = math.fmod(b - a, TAU)
    if d > math.pi:
        d -= TAU
    if d < -math.pi:
        d += TAU
    return d


def _inside_angle(sector, angle):
    if sector['spread'] >= TAU - EPSILON:
        return True
    return abs(angle_diff(sector['angle'], angle)) <= sector['spread'] / 2 + EPSILON


def _sector_contains(sector, point):
    dx, dz = point['x'] - sector['x'], point['z'] - sector['z']
    distance = math.hypot(dx, dz)
    if distance > sector['radius'] + EPSILON:
        return False
    if distance <= EPSILON:
        return True
    return _inside_angle(sector, math.atan2(dx, dz))


def shape_contains(shape, point):
    dx, dz = point['x'] - shape['x'], point['z'] - shape['z']
    kind = shape['type']
    if kind == 'circle':
        return math.hypot(dx, dz) <= shape['radius'] + EPSILON
    if kind == 'sector':
        return _sector_contains(shape, point)
    if kind == 'band':
        s, c = math.sin(shape['angle']), math.cos(shape['angle'])
        forward = dx * s + dz * c
        sideways = dx * c - dz * s
        return -EPSILON <= forward <= shape['length'] + EPSILON and abs(sideways) <= shape['width'] / 2 + EPSILON
    return False


def _distance_to_segment(p, a, b):
    vx, vz = b['x'] - a['x'], b['z'] - a['z']
    wx, wz = p['x'] - a['x'], p['z'] - a['z']
    length2 = vx * vx + vz * vz
    if length2 == 0:
        return math.hypot(wx, wz)
    t = max(0.0, min(1.0, (wx * vx + wz * vz) / length2))
    return math.hypot(p['x'] - (a['x'] + vx * t), p['z'] - (a['z'] + vz * t))


def sector_hits_circle(sector, circle):
    if _sector_contains(sector, circle):
        return True
    dx, dz = circle['x'] - sector['x'], circle['z'] - sector['z']
    center = math.hypot(dx, dz)
    if center <= circle['radius'] + EPSILON:
        return True
    half = min(sector['spread'] / 2, math.pi)
    start = {'x': sector['x'], 'z': sector['z']}
    for edge in (sector['angle'] - half, sector['angle'] + half):
        end = {'x': sector['x'] + math.sin(edge) * sector['radius'], 'z': sector['z'] + math.cos(edge) * sector['radius']}
        if _distance_to_segment(circle, start, end) <= circle['radius'] + EPSILON:
            return True
    return _inside_angle(sector, math.atan2(dx, dz)) and abs(center - sector['radius']) <= circle['radius'] + EPSILON
