"""Native rendering of the active motion studies from Glyph.html."""
import numpy as np
from numpy import sin, cos, exp

STATES = {"listening": 0, "interpreting": 1, "running": 2}
RAMPS = (" .:;i!|I%#@", " .,:~+*xX#@", " .:--=+>>#@")
# Four-bit rows, with a blank column and baseline between characters.
FONT = {
    " ": "0000000", ".": "0000060", ",": "0000064", ":": "0060060",
    ";": "0060064", "i": "406444e", "!": "4444040", "|": "4444444",
    "I": "e44444e", "%": "99a4599", "#": "0afafa0",
    "@": "69bdb86", "~": "005a000", "+": "004e400", "*": "0a4e4a0",
    "x": "0009669", "X": "9966699", "-": "000f000", "=": "00f0f00",
    ">": "0842480",
}
H, W = 42, 140
Y, X = np.ogrid[:H, :W]
X = X - 69.5
Y = (Y - 20.5) / .6


def atlas():
    tiles = np.zeros((len(RAMPS), 11, 8, 5), dtype=np.uint8)
    for m, ramp in enumerate(RAMPS):
        for i, char in enumerate(ramp):
            rows = np.array([int(row, 16) for row in FONT[char]])
            tiles[m, i, :7, :4] = (rows[:, None] >> np.arange(3, -1, -1)) & 1
    return tiles


TILES = atlas()


def stamp(ink, x, y, brightness):
    u, v, b = np.broadcast_arrays(x + 69.5, y * .6 + 20.5, brightness)
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    valid = (i >= 0) & (i < W - 1) & (j >= 0) & (j < H - 1)
    for a in (i, i + 1):
        for k in (j, j + 1):
            value = b * (1 - .72 * abs(a-u)) * (1 - .78 * abs(k-v))
            np.maximum.at(ink, (k[valid], a[valid]), value[valid])


def pattern(mode, t, level=None):
    beat = .5 + .23*sin(6*t) + .15*cos(13*t) + .12*sin(21*t)
    if mode == 0:
        if level is not None:
            beat = .15*beat + .85*level
        x = X - 5*sin(t)
        r, a = np.hypot(x, Y), np.arctan2(Y, x)
        d = (18 + beat*5)*cos(X*.032) - abs(Y)
        iris = .52 + .24*sin(31*a + r*.55 + t*3) + .21*cos(r*1.4 - t*5)
        iris = np.where((d > 0) & (r < 16) & (r > 5 + beat*5), iris, 0)
        rim = np.where(d > 0, exp(-((r-15)**2)*.7), 0)
        ink = np.maximum.reduce((exp(-d*d*.33), iris, rim, .35*exp(-((d+5)**2)*.4)))
        return np.where(abs(X) < 49, ink, 0)
    ink = np.zeros((H, W))
    if mode == 1:
        k, a = np.arange(11)[:, None], np.arange(1050)*2*np.pi/1050
        b = a*3 + t*1.3 + k*.065
        stamp(ink, 39*sin(2*a+t*.27)+9*cos(b), 20*cos(b)+5*sin(5*a-t),
              .57+.43*cos(2*a+t+k*.16))
    elif mode == 2:
        k, x = np.arange(-4, 5)[:, None], np.arange(-52, 53, .35)
        p = (x+1000-31*(t%29)+4*abs(k)+k*k)%29
        stamp(ink, x, k*(2.3+2.3*cos(.06*x-t*2)), (.1+exp(-p*.19))*(1-(x/54)**6))
    return ink


class Renderer:
    def __init__(self):
        self.glow = np.zeros((H, W))

    def frame(self, mode, t, dt, level=None, large=False):
        self.glow += (pattern(mode, t, level) - self.glow)*(1-exp(-dt*19))
        index = np.where(self.glow < .045, 0, np.minimum(10, np.ceil(self.glow*11))).astype(int)
        light = np.minimum(250, 250*(.22+self.glow*1.45)).astype(np.uint8)
        atlas = LARGE if large else SMALL
        tiles = atlas[mode, index] * light[:, :, None, None]
        h, w = H*tiles.shape[2], W*tiles.shape[3]
        return tiles.transpose(0, 2, 1, 3).reshape(h, w)


# Downsample the font once, keeping a gap between individual glyphs.
LARGE = np.maximum.reduceat(np.maximum.reduceat(TILES, [0, 2, 3, 5, 7], axis=2), [0, 2, 4], axis=3)
SMALL = np.maximum.reduceat(np.maximum.reduceat(TILES, [0, 2, 5, 7], axis=2), [0, 3], axis=3)
SMALL[:, :, :, 1] &= SMALL[:, :, :, 0] == 0
