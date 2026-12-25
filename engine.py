"""Pure, testable touchpad logic. Coordinates are mirrored camera pixels."""
from dataclasses import dataclass
from math import exp, hypot, sqrt

@dataclass(frozen=True)
class Hand:
    tip: tuple[float, float]
    palm: float
    dorsal: float  # +1 = back of hand, -1 = palm, 0 = edge
    clearance: float  # fingertip height above hand plane / palm size
    pinch: float  # thumb-index separation / palm size
    wrist: tuple[float, float]
    straightness: float  # MCP-to-tip distance / finger segment length

@dataclass(frozen=True)
class Options:
    gain: float = 680.0
    smoothing: float = 0.045
    horizontal_axis: tuple[float, float] = (1., 0.)

    pinch_down: float = .24
    pinch_up: float = .40


def pinch_thresholds(open_gap, closed_gap):
    span = open_gap - closed_gap
    if span < .12:
        raise ValueError("Open and closed poses overlap")
    return closed_gap + min(.16, .28 * span), closed_gap + min(.30, .55 * span)


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def norm(a):
    return sqrt(dot(a,a))

def cross(a,b):
    x,y,z=a
    u,v,w=b
    return (y*w-z*v,z*u-x*w,x*v-y*u)

# Palm bones that keep their length; the least foreshortened one gives the
# image's pixels-per-metre at the hand.
SCALE_BONES = ((0, 5), (0, 9), (0, 13), (0, 17), (5, 9), (9, 13), (13, 17), (5, 17))
# MediaPipe's depth is a guess, worst when the thumb hides behind the index
# finger. Image positions are measured, so depth counts for less.
DEPTH_WEIGHT = .45


def _seg_dist(p, a, b):
    """Closest point parameter t in [0, 1] and 2D distance from p to segment a->b."""
    ab = sub(b, a)
    denom = dot(ab, ab)
    t = 0. if denom < 1e-9 else min(1., max(0., dot(sub(p, a), ab) / denom))
    closest = tuple(x + t * y for x, y in zip(a, ab))
    return t, norm(sub(p, closest))


def pinch_gap(image, world, palm):
    """Thumb-to-index pad separation divided by palm size.

    Sideways separation comes from the image, rescaled by the hand's own
    pixels-per-metre (using a robust upper bone ratio so one noisy bone
    cannot skew scale). Checks thumb tip & distal pad against the index
    finger's DIP-to-tip segment so tip and pad pinches both register cleanly.
    """
    ratios = sorted(
        norm(sub(image[a], image[b])) / norm(sub(world[a], world[b]))
        for a, b in SCALE_BONES if norm(sub(world[a], world[b])) > 1e-4
    )
    if not ratios:
        return norm(sub(world[4], world[8])) / palm
    # 2nd-largest ratio resists a single noisy short bone while skipping foreshortened bones.
    scale = ratios[-2] if len(ratios) >= 3 else ratios[-1]
    if scale <= 0:
        return norm(sub(world[4], world[8])) / palm

    # Thumb contact points: tip(4) and distal pad (80% toward tip from IP(3)).
    pad_img = tuple(.20 * u + .80 * v for u, v in zip(image[3], image[4]))
    pad_z = .20 * world[3][2] + .80 * world[4][2]

    best = float("inf")
    for p_img, p_z in ((image[4], world[4][2]), (pad_img, pad_z)):
        t, px_d = _seg_dist(p_img, image[7], image[8])
        sideways = px_d / scale
        depth = p_z - (world[7][2] + t * (world[8][2] - world[7][2]))
        d = hypot(sideways, DEPTH_WEIGHT * depth) / palm
        if d < best:
            best = d
    return best


def palm_dorsal(image, world, handedness):
    """Palm orientation in [-1, +1]: -1 = palm facing camera, +1 = back of hand, 0 = edge."""
    if len(image) != 21 or len(world) != 21:
        return 0.
    # A wrist-to-MCP triangle provides the palm's normal. MediaPipe
    # handedness assumes the selfie image is mirrored.
    n = cross(sub(world[5], world[0]), sub(world[17], world[0]))
    nlen = norm(n)
    palm = max(norm(sub(world[5], world[17])), norm(sub(world[0], world[9])))
    px = max(norm(sub(image[5], image[17])), norm(sub(image[0], image[9])))
    if palm < 1e-5 or px < 12:
        return 0.
    nlen = max(nlen, 1e-9)
    facing_sign = -1 if handedness == "Right" else 1
    world_facing = n[2] / nlen * facing_sign
    # A foreshortened palm triangle provides a second check against the
    # reconstructed 3D palm looking flatter than it does in the image.
    ix, iy = sub(image[5], image[0])
    lx, ly = sub(image[17], image[0])
    image_facing = (ix * ly - iy * lx) / (px * px) * (palm * palm / nlen) * facing_sign
    if world_facing >= 0:
        return max(0., min(world_facing, image_facing))
    return min(0., max(world_facing, image_facing))


def geometry(image, world, handedness):
    """image: 21 pixel pairs; world: 21 camera-relative XYZ triples."""
    if len(image)!=21 or len(world)!=21:
        return None
    n=cross(sub(world[5],world[0]),sub(world[17],world[0]))
    nlen=norm(n)
    palm=max(norm(sub(world[5],world[17])),norm(sub(world[0],world[9])))
    px=max(norm(sub(image[5],image[17])),norm(sub(image[0],image[9])))
    if palm<1e-5 or px<12:
        return None
    nlen = max(nlen, 1e-9)
    dorsal = palm_dorsal(image, world, handedness)
    # Normal always oriented toward the camera (negative z).
    toward=tuple(c/nlen*(-1 if n[2]>0 else 1) for c in n)
    height=dot(sub(world[8],world[5]),toward)/palm
    chain=sum(norm(sub(world[a],world[b])) for a,b in [(5,6),(6,7),(7,8)])
    straight=norm(sub(world[8],world[5]))/max(chain,1e-6)
    return Hand(image[8], px, dorsal, height, pinch_gap(image, world, palm), image[0], straight)

class Motion:
    def __init__(self):
        self.reset()

    def reset(self):
        self.raw = self.filtered = self.anchor = None
        self.remainder = [0.0, 0.0]

    def step(self, point, palm, dt, gain, smoothing, *, wheel=False):
        if self.raw is None:
            self.raw = self.filtered = self.anchor = point
            return (0, 0)
        speed = hypot(point[0] - self.raw[0], point[1] - self.raw[1]) / palm
        self.raw = point
        # Ignore implausibly large changes (occlusion / landmark reassignment).
        if speed > 0.45:
            self.reset()
            self.raw = self.filtered = self.anchor = point
            return (0, 0)
        tau = max(0.006, smoothing / (1.0 + 6.0 * speed))
        a = 1.0 - exp(-min(dt, 0.1) / tau)
        self.filtered = tuple(f + a * (p - f) for f, p in zip(self.filtered, point))
        dx, dy = ((f - q) / palm for f, q in zip(self.filtered, self.anchor))
        if hypot(dx, dy) < (0.012 if wheel else 0.009):
            return (0, 0)
        self.anchor = self.filtered
        if wheel:
            dx = 0.0
            dy = -dy  # Upward hand movement scrolls up.
            factor = gain
        else:
            # Slow motions remain precise; fast motions cross the desktop.
            factor = gain * (0.52 + 0.95 * min(1.0, speed / max(dt, 0.008) / 3.5))
        out = []
        for i, v in enumerate((dx, dy)):
            self.remainder[i] += v * factor
            n = int(self.remainder[i])
            self.remainder[i] -= n
            out.append(n)
        return tuple(out)


class Engine:
    """Relative touchpad, with a conservative touch/lift hysteresis."""
    def __init__(self):
        self.motion=Motion()
        self.reset()

    def reset(self,state="PAUSED"):
        self.state=state
        self.motion.reset()
        self.last=None
        self.dragging = False
        self.ready = False
        self.transition_since = None

    def step(self,h,now,enabled,opt=Options()):
        if not enabled or h is None:
            self.reset("NO HAND" if enabled else "PAUSED")
            return []
        if self.last is None or now-self.last>0.25:
            self.reset("ACQUIRING")
            self.last=now
            return []
        dt=max(0.001,now-self.last)
        self.last=now
        if not self.ready:
            self.ready = h.pinch >= opt.pinch_up
            if not self.ready:
                self.state = "OPEN FINGERS"
                return []
        closed = h.pinch < (opt.pinch_up if self.dragging else opt.pinch_down)
        if closed != self.dragging:
            self.motion.reset()
            if self.transition_since is None:
                self.transition_since = now
            if now - self.transition_since < .045:
                self.state = "PINCHING" if closed else "RELEASING"
                return []
            self.dragging = closed
        self.transition_since = None
        if not self.dragging and (h.pinch < opt.pinch_up or h.straightness < .72):
            self.motion.reset()
            self.state = "HOVER"
            return []
        self.state = "DRAG" if self.dragging else "POINT"
        ux, uy = opt.horizontal_axis
        tx, ty = h.wrist if self.dragging else h.tip
        point = (ux * tx + uy * ty, ux * ty - uy * tx)
        x, y = self.motion.step(point, h.palm, dt, opt.gain, opt.smoothing)
        return [("move",x,y)] if x or y else []
