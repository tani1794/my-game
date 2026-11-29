# 種（seed）から毎回同じ並びの乱数を作る。Web 版 src/world/random.js の mulberry32 と同じ数が出る
M32 = 0xFFFFFFFF


def _imul(a, b):
    r = (a * b) & M32
    return r - 0x100000000 if r & 0x80000000 else r


def _s32(v):
    v &= M32
    return v - 0x100000000 if v & 0x80000000 else v


def mulberry32(seed):
    state = [seed & M32]

    def nxt():
        state[0] = _s32(state[0] + 0x6d2b79f5)
        s = state[0]
        t = _imul(s ^ ((s & M32) >> 15), 1 | s)
        t = _s32(_s32(t + _imul(t ^ ((t & M32) >> 7), 61 | t)) ^ t)
        return ((t ^ ((t & M32) >> 14)) & M32) / 4294967296

    return nxt
