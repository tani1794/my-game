# ダメージの計算。Web 版 src/combat/damage.js と同じ：
# ダメージ ＝ 攻撃力 × 技の倍率 × 防御の係数 × 弱点 × 会心 × 防御中
import math

BASE_ATTACK = 10
EVOLVED_ATTACK = 35  # 誓剣ルーメン
COMBO_POWER = (1, 1.2, 2.2)
STANDARD_DEFENSE = 45
WEAK = 1.5
CRITICAL = 1.5
GUARDING = 0.3


def js_round(v):
    """JS の Math.round と同じ（.5 は大きいほうへ）。Python の round は偶数へ寄せるので使わない"""
    return math.floor(v + 0.5)


def attack_power(evolved):
    return EVOLVED_ATTACK if evolved else BASE_ATTACK


def compute_damage(attack, power=1, defense=0, weak=False, critical=False, guarding=False):
    value = attack * power * (100 / (100 + max(0, defense)))
    if weak:
        value *= WEAK
    if critical:
        value *= CRITICAL
    if guarding:
        value *= GUARDING
    return max(1, js_round(value))
