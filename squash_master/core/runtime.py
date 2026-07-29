"""Shared Pygame runtime, rendering, player and ball primitives.

All three game modes import these objects instead of maintaining separate
copies of court constants, camera projection, sprites and ball physics.
"""
import math
from array import array
from pathlib import Path

import pygame

from squash_master.core.config import *
from squash_master.ui.shared import ui_font

pygame.init()

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Squash Master / 壁球大师")
clock = pygame.time.Clock()

FONT = ui_font(26)
SMALL = ui_font(19)
BIG = ui_font(42, True)
TINY = ui_font(15)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = PROJECT_ROOT / "assets"


def make_tone(freq, duration=0.055, volume=0.18):
    sample_rate = 44100
    count = int(sample_rate * duration)
    samples = array("h")
    for i in range(count):
        fade = max(0.0, 1.0 - i / max(1, count))
        value = int(
            32767
            * volume
            * fade
            * math.sin(2.0 * math.pi * freq * i / sample_rate)
        )
        samples.append(value)
    return pygame.mixer.Sound(buffer=samples.tobytes())


AUDIO_OK = False
SND_HIT = None
SND_WALL = None
SND_MISS = None

try:
    if pygame.mixer.get_init() is None:
        pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
    SND_HIT = make_tone(880, 0.045, 0.18)
    SND_WALL = make_tone(470, 0.035, 0.11)
    SND_MISS = make_tone(190, 0.060, 0.09)
    AUDIO_OK = True
except Exception:
    AUDIO_OK = False


def load_asset(name, scale=None, alpha=True):
    path = ASSET_DIR / name
    try:
        img = pygame.image.load(str(path))
        img = img.convert_alpha() if alpha else img.convert()
        if scale is not None:
            img = pygame.transform.smoothscale(img, scale)
        return img
    except Exception:
        return None


COURT_BG = load_asset("court_bg.png", (WIDTH, HEIGHT), alpha=False)
SPRITES = {
    "P1": {
        "idle": load_asset("p1_idle.png"),
        "forehand": load_asset("p1_forehand.png"),
        "backhand": load_asset("p1_backhand.png"),
    },
    "P2": {
        "idle": load_asset("p2_idle.png"),
        "forehand": load_asset("p2_forehand.png"),
        "backhand": load_asset("p2_backhand.png"),
    },
}
SPRITES["AI"] = SPRITES["P2"]

REF_BANNERS = {
    "LET!": load_asset("let_banner.png"),
    "STROKE!": load_asset("stroke_banner.png"),
}


def get_player_sprite(player):
    states = SPRITES.get(player.name, {})
    if player.swing_active:
        key = "backhand" if player.swing_side == "BACKHAND" else "forehand"
    else:
        key = "idle"
    return states.get(key)


def blit_scaled_center_bottom(surface, img, x, y, target_h, flip_x=False):
    if img is None:
        return
    iw, ih = img.get_size()
    if ih <= 0:
        return
    scale = max(0.05, target_h / ih)
    w = max(1, int(iw * scale))
    h = max(1, int(ih * scale))
    sprite = pygame.transform.smoothscale(img, (w, h))
    if flip_x:
        sprite = pygame.transform.flip(sprite, True, False)
    rect = sprite.get_rect(midbottom=(int(x), int(y)))
    surface.blit(sprite, rect)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def v3(x, y, z):
    return pygame.Vector3(float(x), float(y), float(z))


class Camera:
    def __init__(self):
        self.pos = v3(0.0, 13.7, 5.8)
        self.target = v3(0.0, 4.3, 1.25)
        self.focal = 660.0
        self.cx = WIDTH / 2
        self.cy = 345
        self.up_world = v3(0, 0, 1)
        self._basis()

    def _basis(self):
        self.forward = (self.target - self.pos).normalize()
        self.right = self.up_world.cross(self.forward).normalize()
        self.up = self.forward.cross(self.right).normalize()

    def project(self, p):
        rel = p - self.pos
        cx = rel.dot(self.right)
        cy = rel.dot(self.up)
        depth = rel.dot(self.forward)

        if depth <= 0.05:
            return None

        scale = self.focal / depth
        sx = self.cx + cx * scale
        sy = self.cy - cy * scale
        return pygame.Vector2(sx, sy), depth, scale

    def line(self, surface, color, a, b, width=2):
        pa = self.project(a)
        pb = self.project(b)
        if pa and pb:
            pygame.draw.line(surface, color, pa[0], pb[0], width)

    def polygon(self, surface, color, pts, width=0):
        out = []
        for p in pts:
            q = self.project(p)
            if not q:
                return
            out.append(q[0])
        pygame.draw.polygon(surface, color, out, width)

camera = Camera()


def draw_court():
    if COURT_BG is not None:
        screen.blit(COURT_BG, (0, 0))
        return
    screen.fill((16, 19, 23))


class Player:
    def __init__(self, name, color, controls, x, y):
        self.name = name
        self.color = color
        self.controls = controls

        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2()

        self.hit_cooldown = 0.0
        self.swing_timer = 0.0

        # Swing state
        self.swing_active = False
        self.swing_elapsed = 0.0
        self.swing_connected = False
        self.pending_shot = "straight"
        self.swing_side = "FOREHAND"

        # Swing diagnostics
        self.swing_min_distance = 999.0
        self.swing_height_valid_seen = False
        self.swing_side_valid_seen = False
        self.swing_geometry_before = False
        self.swing_geometry_during = False
        self.swing_geometry_after = False

        self.last_contact_quality = None
        self.last_contact_side = None
        self.last_miss_reason = None

    def reset_swing(self):
        self.swing_active = False
        self.swing_elapsed = 0.0
        self.swing_connected = False
        self.swing_timer = 0.0

    def update(self, dt, keys):
        d = pygame.Vector2()

        if keys[self.controls["left"]]:
            d.x -= 1
        if keys[self.controls["right"]]:
            d.x += 1
        if keys[self.controls["front"]]:
            d.y -= 1
        if keys[self.controls["back"]]:
            d.y += 1

        if d.length_squared() > 0:
            d.normalize_ip()

        self.vel = d * PLAYER_SPEED
        self.pos += self.vel * dt

        self.pos.x = clamp(
            self.pos.x,
            -HALF_W + PLAYER_RADIUS,
            HALF_W - PLAYER_RADIUS
        )
        self.pos.y = clamp(
            self.pos.y,
            0.7,
            COURT_L - 0.5
        )

        self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        self.swing_timer = max(0.0, self.swing_timer - dt)

    def draw(self):
        foot = camera.project(v3(self.pos.x, self.pos.y, 0.02))
        hip = camera.project(v3(self.pos.x, self.pos.y, 0.78))
        shoulder = camera.project(v3(self.pos.x, self.pos.y, 1.43))
        head = camera.project(v3(self.pos.x, self.pos.y, PLAYER_HEIGHT))

        if not all((foot, hip, shoulder, head)):
            return

        sw = max(22, int(0.62 * foot[2]))
        sh = max(8, int(0.20 * foot[2]))
        pygame.draw.ellipse(
            screen,
            (18, 19, 22),
            pygame.Rect(
                int(foot[0].x - sw / 2),
                int(foot[0].y - sh / 2),
                sw,
                sh
            )
        )

        sprite = get_player_sprite(self)
        body_h = abs(foot[0].y - head[0].y)
        target_h = max(105, int(body_h * 1.82))
        flip_x = self.name in ("P2", "AI")

        if sprite is not None:
            blit_scaled_center_bottom(
                screen,
                sprite,
                foot[0].x,
                foot[0].y + 8,
                target_h,
                flip_x=flip_x
            )
        else:
            body_w = max(7, int(0.24 * shoulder[2]))
            pygame.draw.line(screen, self.color, hip[0], shoulder[0], body_w)
            hr = max(6, int(0.11 * head[2]))
            pygame.draw.circle(screen, self.color, (int(head[0].x), int(head[0].y)), hr)

        label = SMALL.render(self.name, True, self.color)
        screen.blit(label, (int(head[0].x - label.get_width() / 2), int(head[0].y - 34)))

        if self.swing_active:
            pts = []
            for i in range(32):
                a = 2 * math.pi * i / 32
                q = camera.project(v3(self.pos.x + HIT_RANGE * math.cos(a), self.pos.y + HIT_RANGE * math.sin(a), 0.02))
                if q:
                    pts.append(q[0])

            if len(pts) > 2:
                pygame.draw.lines(screen, self.color, True, pts, 2)

class Ball:
    def __init__(self):
        self.pos = v3(0.35, 6.8, 0.75)
        self.vel = v3(0, 0, 0)
        self.active = False

        self.last_wall_target = v3(0, 0, 1.75)
        self.front_hit = False
        self.must_hit_front = False
        self.has_bounced_since_feed = False
        self.floor_bounces_after_front = 0
        self.trail = []

        self.shot_name = "FEED"
        self.trail_color = (125, 125, 125)

    def feed(self, player):
        # Put the ball in an easy, hittable position slightly in front
        # of the player. It drops gently so the player can time F.
        side = 0.55 if player.pos.x <= 0 else -0.55

        self.pos = v3(
            clamp(player.pos.x + side, -HALF_W+0.3, HALF_W-0.3),
            max(1.2, player.pos.y - 0.72),
            1.05
        )
        self.vel = v3(0.0, 0.35, 0.25)

        self.active = True
        self.front_hit = False
        self.must_hit_front = False
        self.floor_bounces_after_front = 0
        self.has_bounced_since_feed = False
        self.shot_name = "FEED"
        self.trail_color = (125, 125, 125)
        self.trail.clear()

    def update(self, dt):
        if not self.active:
            return []

        events = []

        self.trail.append(self.pos.copy())
        if len(self.trail) > 10:
            self.trail.pop(0)

        # gravity + very mild drag
        self.vel.z -= GRAVITY * dt
        decay = max(0.0, 1.0 - AIR_DRAG * dt)
        self.vel.x *= decay
        self.vel.y *= decay

        self.pos += self.vel * dt

        # side walls
        if self.pos.x - BALL_RADIUS <= -HALF_W and self.vel.x < 0:
            self.pos.x = -HALF_W + BALL_RADIUS
            self.vel.x *= -SIDE_WALL_RESTITUTION
            events.append(("side", None))

        if self.pos.x + BALL_RADIUS >= HALF_W and self.vel.x > 0:
            self.pos.x = HALF_W - BALL_RADIUS
            self.vel.x *= -SIDE_WALL_RESTITUTION
            events.append(("side", None))

        # front wall
        if self.pos.y - BALL_RADIUS <= 0 and self.vel.y < 0:
            self.pos.y = BALL_RADIUS

            if self.pos.z < TIN_H:
                events.append(("fault", "TIN"))
            elif self.pos.z > FRONT_WALL_H:
                events.append(("fault", "OUT"))
            else:
                self.vel.y *= -FRONT_WALL_RESTITUTION
                self.front_hit = True
                self.must_hit_front = False
                self.floor_bounces_after_front = 0
                events.append(("front", self.pos.z))

        # back wall
        if self.pos.y + BALL_RADIUS >= COURT_L and self.vel.y > 0:
            self.pos.y = COURT_L - BALL_RADIUS
            self.vel.y *= -BACK_WALL_RESTITUTION
            events.append(("back", None))

        # floor
        if self.pos.z - BALL_RADIUS <= 0 and self.vel.z < 0:
            self.pos.z = BALL_RADIUS
            self.vel.z *= -FLOOR_RESTITUTION

            if abs(self.vel.z) < 0.35:
                self.vel.z = 0.35

            if self.front_hit:
                self.floor_bounces_after_front += 1
                events.append(("bounce", self.floor_bounces_after_front))
            elif self.must_hit_front:
                # Once the player has struck the ball, touching the floor
                # before the front wall is a bad shot.
                events.append(("fault", "FLOOR BEFORE FRONT"))
            else:
                # The initial hand-feed may bounce before the first strike.
                self.has_bounced_since_feed = True
                events.append(("feed_bounce", None))

        return events

    def draw(self):
        for i, p in enumerate(self.trail):
            q = camera.project(p)
            if q:
                k = (i + 1) / len(self.trail)
                r = max(2, int(BALL_RADIUS * q[2] * (0.8 + 0.5 * k)))

                fade = 0.30 + 0.70 * k
                col = tuple(
                    int(clamp(c * fade, 0, 255))
                    for c in self.trail_color
                )

                pygame.draw.circle(
                    screen,
                    col,
                    (int(q[0].x), int(q[0].y)),
                    r
                )

        ball = camera.project(self.pos)
        shadow = camera.project(v3(self.pos.x,self.pos.y,0.01))

        if not ball or not shadow:
            return

        sr = max(5, int(BALL_RADIUS*shadow[2]*2.2))
        pygame.draw.ellipse(
            screen, (18,20,23),
            pygame.Rect(int(shadow[0].x-sr), int(shadow[0].y-sr*0.25), sr*2, max(3,int(sr*0.5)))
        )

        pygame.draw.line(screen, (100,105,110), shadow[0], ball[0], 1)

        br = max(5, int(BALL_RADIUS*ball[2]*2.05))
        pygame.draw.circle(
            screen,
            (16, 16, 18),
            (int(ball[0].x), int(ball[0].y)),
            br
        )
        pygame.draw.circle(
            screen,
            (205, 205, 210),
            (int(ball[0].x), int(ball[0].y)),
            br,
            1
        )
