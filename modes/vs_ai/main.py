
import math
import sys
import random
from pathlib import Path
from array import array
import pygame

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from shared_ui import tr, ui_font, localize_message, pause_menu, get_language

pygame.init()

# Tiny procedural sound cues. If audio is unavailable, the game simply
# continues silently.
AUDIO_OK = False
SND_HIT = None
SND_WALL = None
SND_MISS = None

try:
    if pygame.mixer.get_init() is None:
        pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)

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

    SND_HIT = make_tone(880, 0.045, 0.18)
    SND_WALL = make_tone(470, 0.035, 0.11)
    SND_MISS = make_tone(190, 0.060, 0.09)
    AUDIO_OK = True
except Exception:
    AUDIO_OK = False

# ============================================================
# TWO-PLAYER SQUASH RALLY
#
# Goal of this version:
#   1. One player only.
#   2. Get the basic strike trajectory right.
#   3. Every legal normal strike is aimed at an explicit point
#      on the front wall.
#   4. The vertical launch velocity is solved from projectile
#      motion, rather than guessed.
#
# Coordinates:
#   x = left/right
#   y = distance from front wall
#   z = height
# ============================================================

WIDTH, HEIGHT = 1100, 800
FPS = 60

# Approximate real squash-court dimensions (metres)
COURT_W = 6.40
COURT_L = 9.75
FRONT_WALL_H = 4.57
TIN_H = 0.48
SERVICE_LINE_H = 1.78
SHORT_LINE_Y = 5.44
SERVICE_BOX_SIZE = 1.60
HALF_W = COURT_W / 2.0

PLAYER_SPEED = 4.3
PLAYER_HEIGHT = 1.78
PLAYER_RADIUS = 0.34

BALL_RADIUS = 0.055
GRAVITY = 9.81

# Deliberately readable training speeds.
SHOT_FORWARD_SPEED = 9.0
SIDE_WALL_RESTITUTION = 0.82
FRONT_WALL_RESTITUTION = 0.77
BACK_WALL_RESTITUTION = 0.72
FLOOR_RESTITUTION = 0.57
AIR_DRAG = 0.0  # disabled while validating basic strike trajectory

HIT_RANGE = 1.16
MAX_HIT_HEIGHT = 2.35
HIT_COOLDOWN = 0.28

# Swing is no longer an instant button-triggered collision.
# The racket is only "live" during this short impact window.
SWING_TOTAL = 0.30
IMPACT_START = 0.085
IMPACT_END = 0.190

# Simplified interference model (gameplay approximation).
# v14.1 uses more assertive interference thresholds so close-court
# situations produce LET/STROKE more reliably.
INTERFERENCE_PLAYABLE_RANGE = 1.70
SWING_STROKE_RADIUS = 0.62
SWING_LET_RADIUS = 1.02
ACCESS_CORRIDOR_RADIUS = 0.52
FRONT_WALL_BLOCK_RADIUS = 0.46

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Squash Master / 壁球大师")
clock = pygame.time.Clock()

FONT = ui_font(26)
SMALL = ui_font(19)
BIG = ui_font(42, True)
TINY = ui_font(15)

ASSET_DIR = Path(__file__).resolve().parent / "assets"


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

# AI uses the red P2 art set.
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


# ============================================================
# Camera
# ============================================================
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


# ============================================================
# Court
# ============================================================
def draw_court():
    if COURT_BG is not None:
        screen.blit(COURT_BG, (0, 0))
        return

    screen.fill((16, 19, 23))


# ============================================================
# Player
# ============================================================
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


# ============================================================
# Ball
# ============================================================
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


# ============================================================
# Game
# ============================================================
class Game:
    def __init__(self):
        self.players = [
            Player(
                "P1",
                (75, 155, 255),
                {
                    "left": pygame.K_a,
                    "right": pygame.K_d,
                    "front": pygame.K_w,
                    "back": pygame.K_s,
                },
                -0.65,
                7.45
            ),
            Player(
                "AI",
                (255, 100, 105),
                {
                    "left": pygame.K_LEFT,
                    "right": pygame.K_RIGHT,
                    "front": pygame.K_UP,
                    "back": pygame.K_DOWN,
                },
                0.65,
                7.45
            )
        ]

        self.ball = Ball()

        self.scores = [0, 0]
        self.server = 0
        self.serve_side = 1  # +1 = right box, -1 = left box
        self.waiting_for_serve = True

        self.rally_active = False
        self.expected_hitter = None
        self.last_hitter = None

        self.serve_mode = None
        self.serve_front_valid = False
        self.serve_expected_bounce = None

        self.point_shots = 0

        self.winner = None

        # Contact / feedback
        self.contact_flash_pos = None
        self.contact_flash_timer = 0.0
        self.contact_flash_text = ""
        self.last_wall_impact = None

        self.message = (
            "P1 TO SERVE — SPACE normal / SHIFT+SPACE lob | AI difficulty: 1/2/3"
        )
        self.message_timer = 999
        self.show_help = False

        # Large, unmistakable referee decision overlay.
        self.ref_overlay_text = None
        self.ref_overlay_reason = ""
        self.ref_overlay_timer = 0.0

        # ----------------------------------------------------
        # VS AI mode
        # ----------------------------------------------------
        self.ai_player_idx = 1
        self.ai_difficulty = 2
        self.ai_last_expected_hitter = self.expected_hitter
        self.ai_reaction_timer = 0.0
        self.ai_serve_timer = 0.75
        self.ai_error_lockout = 0.0
        self.ai_last_shot = "straight"

        self.ai_profiles = {
            1: {
                "name": "EASY",
                "move_speed": 3.35,
                "reaction": 0.24,
                "error_rate": 0.16,
                "swing_range": 0.88,
                "lead_time": 0.10,
                "volley_rate": 0.05,
            },
            2: {
                "name": "CLUB",
                "move_speed": 4.10,
                "reaction": 0.12,
                "error_rate": 0.07,
                "swing_range": 1.00,
                "lead_time": 0.15,
                "volley_rate": 0.16,
            },
            3: {
                "name": "ADVANCED",
                "move_speed": 4.65,
                "reaction": 0.055,
                "error_rate": 0.025,
                "swing_range": 1.08,
                "lead_time": 0.20,
                "volley_rate": 0.30,
            },
        }

    # --------------------------------------------------------
    # Match / point state
    # --------------------------------------------------------
    def reset_match(self):
        self.__init__()

    def position_for_serve(self):
        side = self.serve_side
        server = self.players[self.server]
        receiver = self.players[1 - self.server]

        # Server stands inside the selected service box.
        server.pos.update(
            side * 2.05,
            6.22
        )
        server.vel.update(0, 0)

        # Receiver starts in the opposite rear half.
        receiver.pos.update(
            -side * 1.35,
            7.65
        )
        receiver.vel.update(0, 0)

        for p in self.players:
            p.reset_swing()

    def score_point(self, scorer, reason):
        if self.winner is not None:
            return

        self.scores[scorer] += 1
        old_server = self.server

        # If the current server wins, retain serve and alternate box.
        if scorer == old_server:
            self.serve_side *= -1
        else:
            # Receiver becomes server; start from right box.
            self.server = scorer
            self.serve_side = 1

        self.rally_active = False
        self.waiting_for_serve = True
        self.expected_hitter = None
        self.last_hitter = None
        self.serve_mode = None

        self.ball.active = False

        for p in self.players:
            p.reset_swing()

        # Standard PAR scoring: first to 11, win by 2.
        if (
            self.scores[scorer] >= 11
            and abs(self.scores[0] - self.scores[1]) >= 2
        ):
            self.winner = scorer
            self.message = (
                f"{self.players[scorer].name} WINS "
                f"{self.scores[0]}-{self.scores[1]} — Backspace/Delete/F12 restart"
            )
            self.message_timer = 999
            return

        self.message = (
            f"{self.players[scorer].name} SCORES — {reason} | "
            f"{self.players[self.server].name} TO SERVE"
        )
        self.message_timer = 999

    # --------------------------------------------------------
    # Player separation
    # --------------------------------------------------------
    def resolve_player_collision(self):
        p1, p2 = self.players
        delta = p2.pos - p1.pos
        dist = delta.length()
        min_dist = PLAYER_RADIUS * 2.05

        if dist >= min_dist:
            return

        if dist < 1e-6:
            n = pygame.Vector2(1, 0)
        else:
            n = delta / dist

        overlap = (min_dist - dist)

        # During a live rally, the incoming striker gets a little more
        # right-of-way while the outgoing player is encouraged to clear.
        if self.rally_active and self.expected_hitter in (0, 1):
            if self.expected_hitter == 0:
                p1.pos -= n * (overlap * 0.28)
                p2.pos += n * (overlap * 0.72)
            else:
                p1.pos -= n * (overlap * 0.72)
                p2.pos += n * (overlap * 0.28)
        else:
            p1.pos -= n * (overlap * 0.50)
            p2.pos += n * (overlap * 0.50)

        for p in self.players:
            p.pos.x = clamp(
                p.pos.x,
                -HALF_W + PLAYER_RADIUS,
                HALF_W - PLAYER_RADIUS
            )
            p.pos.y = clamp(
                p.pos.y,
                0.7,
                COURT_L - 0.5
            )

    # --------------------------------------------------------
    # Simplified interference referee
    # --------------------------------------------------------
    def replay_let(self, reason):
        """Replay the point with score/server/service side unchanged."""
        if self.winner is not None:
            return

        self.rally_active = False
        self.waiting_for_serve = True
        self.expected_hitter = None
        self.last_hitter = None
        self.serve_mode = None
        self.serve_front_valid = False
        self.serve_expected_bounce = None
        self.point_shots = 0
        self.ball.active = False

        for p in self.players:
            p.reset_swing()

        self.position_for_serve()

        self.ref_overlay_text = "LET!"
        self.ref_overlay_reason = reason
        self.ref_overlay_timer = 1.75

        self.message = (
            f"LET — {reason} | "
            f"REPLAY: {self.players[self.server].name} SERVES SAME BOX"
        )
        self.message_timer = 999

    @staticmethod
    def point_segment_distance(point, a, b):
        ab = b - a
        denom = ab.length_squared()
        if denom <= 1e-9:
            return (point - a).length(), 0.0

        t = (point - a).dot(ab) / denom
        t_clamped = clamp(t, 0.0, 1.0)
        closest = a + ab * t_clamped
        return (point - closest).length(), t_clamped

    def approximate_front_target(self, player_idx, shot_type):
        player = self.players[player_idx]
        ball_xy = pygame.Vector2(self.ball.pos.x, self.ball.pos.y)

        if shot_type == "cross":
            tx = (
                -HALF_W + 0.60
                if self.ball.pos.x > 0
                else HALF_W - 0.60
            )
        elif shot_type == "boast":
            # A boast intentionally reaches a side wall first, so direct
            # front-wall blocking is not adjudicated here.
            return None
        elif shot_type == "lob":
            tx = -0.15 * self.ball.pos.x
        else:
            tx = self.ball.pos.x

        return pygame.Vector2(tx, 0.0)

    def interference_decision(self, player_idx, shot_type):
        """Return (decision, reason): STROKE / LET / None.

        This is a deliberately simplified automatic referee. It only acts
        when the striker is already close enough to make a plausible return.
        """
        if player_idx != self.expected_hitter:
            return None, None

        if self.ball.must_hit_front or not self.ball.active:
            return None, None

        player = self.players[player_idx]
        opponent = self.players[1 - player_idx]

        ball_xy = pygame.Vector2(self.ball.pos.x, self.ball.pos.y)
        player_ball = (ball_xy - player.pos).length()

        # Don't award LET/STROKE to a player who was nowhere near a return.
        if (
            player_ball > INTERFERENCE_PLAYABLE_RANGE
            or self.ball.pos.z > MAX_HIT_HEIGHT + 0.18
        ):
            return None, None

        side = 1.0 if self.ball.pos.x >= player.pos.x else -1.0
        contact_zone = pygame.Vector2(
            player.pos.x + side * 0.50,
            player.pos.y - 0.32,
        )
        swing_clearance = (opponent.pos - contact_zone).length()

        # Swing prevented: strongest automatic call.
        if swing_clearance < SWING_STROKE_RADIUS:
            return "STROKE", "SWING PREVENTED"

        # Freedom to strike toward the front wall. Only call this when the
        # non-striker is genuinely close to the outgoing ball corridor.
        front_target = self.approximate_front_target(player_idx, shot_type)
        if front_target is not None:
            corridor_dist, corridor_t = self.point_segment_distance(
                opponent.pos,
                ball_xy,
                front_target,
            )
            if (
                0.02 < corridor_t < 0.62
                and corridor_dist < FRONT_WALL_BLOCK_RADIUS
                and (opponent.pos - ball_xy).length() < 1.70
            ):
                return "STROKE", "FRONT-WALL PATH BLOCKED"

        # Affected but not fully prevented swing -> LET.
        if swing_clearance < SWING_LET_RADIUS:
            return "LET", "SWING SPACE AFFECTED"

        # General close-body interference. This catches realistic T-area
        # crowding even when the opponent is just outside the ideal racket
        # contact point or exact access corridor.
        body_clearance = (opponent.pos - player.pos).length()
        if body_clearance < 0.82:
            return "LET", "BODY INTERFERENCE"

        # Direct access to the ball. If the opponent sits inside the striker's
        # route to a playable ball, replay rather than forcing body contact.
        access_dist, access_t = self.point_segment_distance(
            opponent.pos,
            player.pos,
            ball_xy,
        )
        if (
            0.06 < access_t < 0.97
            and access_dist < ACCESS_CORRIDOR_RADIUS
        ):
            return "LET", "ACCESS BLOCKED"

        return None, None

    # --------------------------------------------------------
    # Ballistic shot solver
    # --------------------------------------------------------
    def solve_shot_velocity(
        self,
        target_x,
        target_z,
        forward_speed
    ):
        y0 = self.ball.pos.y
        z0 = self.ball.pos.z
        x0 = self.ball.pos.x

        travel_time = max(
            0.18,
            y0 / forward_speed
        )

        vx = (target_x - x0) / travel_time
        vy = -forward_speed
        vz = (
            target_z - z0
            + 0.5 * GRAVITY * travel_time * travel_time
        ) / travel_time

        return v3(vx, vy, vz)

    # --------------------------------------------------------
    # Serve
    # --------------------------------------------------------
    def solve_serve_from_wall_height(
        self,
        wall_height,
        desired_bounce_x,
        forward_speed
    ):
        x0 = self.ball.pos.x
        y0 = self.ball.pos.y
        z0 = self.ball.pos.z

        t1 = max(
            0.18,
            y0 / forward_speed
        )

        vz = (
            wall_height - z0
            + 0.5 * GRAVITY * t1 * t1
        ) / t1

        vz_at_wall = vz - GRAVITY * t1

        disc = (
            vz_at_wall * vz_at_wall
            + 2.0 * GRAVITY * (
                wall_height - BALL_RADIUS
            )
        )

        t2 = (
            vz_at_wall
            + math.sqrt(max(0.0, disc))
        ) / GRAVITY

        bounce_y = (
            forward_speed
            * FRONT_WALL_RESTITUTION
            * t2
        )

        ratio = t2 / t1
        wall_x = (
            desired_bounce_x + x0 * ratio
        ) / (1.0 + ratio)

        vx = (wall_x - x0) / t1
        vy = -forward_speed

        return (
            v3(vx, vy, vz),
            wall_x,
            pygame.Vector2(
                desired_bounce_x,
                bounce_y
            )
        )

    def start_serve(self, serve_type):
        if self.winner is not None:
            return

        if not self.waiting_for_serve:
            return

        self.position_for_serve()

        server = self.players[self.server]
        side = self.serve_side

        # Ball appears at a consistent racket-contact point.
        self.ball.pos = v3(
            server.pos.x - 0.30 * side,
            server.pos.y - 0.17,
            1.12
        )
        self.ball.active = True
        self.ball.front_hit = False
        self.ball.must_hit_front = True
        self.ball.floor_bounces_after_front = 0
        self.ball.has_bounced_since_feed = False
        self.ball.trail.clear()

        if serve_type == "lob":
            wall_h = 4.10
            desired_bounce_x = -side * 2.05
            forward_speed = 9.45
            label = "LOB SERVE"
            trail_color = (185, 145, 255)
        else:
            wall_h = 2.82
            desired_bounce_x = -side * 1.55
            forward_speed = 11.0
            label = "NORMAL SERVE"
            trail_color = (255, 220, 95)

        (
            launch_v,
            wall_x,
            bounce_point
        ) = self.solve_serve_from_wall_height(
            wall_h,
            desired_bounce_x,
            forward_speed
        )

        self.ball.vel = launch_v
        self.ball.last_wall_target = v3(
            wall_x,
            0.0,
            wall_h
        )
        self.ball.shot_name = label
        self.ball.trail_color = trail_color

        self.serve_mode = serve_type
        self.serve_front_valid = False
        self.serve_expected_bounce = bounce_point

        self.waiting_for_serve = False
        self.rally_active = True
        self.last_hitter = self.server
        self.expected_hitter = 1 - self.server
        self.point_shots = 1

        self.contact_flash_pos = self.ball.pos.copy()
        self.contact_flash_timer = 0.20
        self.contact_flash_text = (
            f"{server.name} {label}"
        )

        if AUDIO_OK and SND_HIT is not None:
            SND_HIT.play()

        self.message = (
            f"{server.name} {label} — "
            f"{self.players[self.expected_hitter].name} RECEIVE"
        )
        self.message_timer = 1.5

    # --------------------------------------------------------
    # Swing helpers
    # --------------------------------------------------------
    def begin_swing(self, player_idx, shot_type):
        if self.winner is not None:
            return

        if (
            not self.rally_active
            or not self.ball.active
        ):
            return

        if player_idx != self.expected_hitter:
            self.message = (
                f"NOT {self.players[player_idx].name}'S TURN"
            )
            self.message_timer = 0.7
            return

        player = self.players[player_idx]

        if (
            player.swing_active
            or player.hit_cooldown > 0
        ):
            return

        # Before the front wall, the receiver cannot strike the outgoing ball.
        if self.ball.must_hit_front:
            self.message = "BALL HAS NOT REACHED FRONT WALL"
            self.message_timer = 0.7
            return

        # Volley shot command is only allowed before a floor bounce.
        if (
            shot_type == "volley"
            and self.ball.floor_bounces_after_front > 0
        ):
            self.message = "VOLLEY unavailable — ball already bounced"
            self.message_timer = 0.8
            return

        player.pending_shot = shot_type

        if self.ball.pos.x >= player.pos.x:
            player.swing_side = "FOREHAND"
        else:
            player.swing_side = "BACKHAND"

        decision, reason = self.interference_decision(
            player_idx,
            shot_type
        )

        if decision == "STROKE":
            # The striker wins the rally.
            self.ref_overlay_text = "STROKE!"
            self.ref_overlay_reason = reason
            self.ref_overlay_timer = 1.90

            self.score_point(
                player_idx,
                f"STROKE — {reason}"
            )
            return

        if decision == "LET":
            self.replay_let(reason)
            return

        player.swing_active = True
        player.swing_elapsed = 0.0
        player.swing_connected = False

        player.swing_min_distance = 999.0
        player.swing_height_valid_seen = False
        player.swing_side_valid_seen = False
        player.swing_geometry_before = False
        player.swing_geometry_during = False
        player.swing_geometry_after = False
        player.last_miss_reason = None

        player.swing_timer = SWING_TOTAL
        player.hit_cooldown = HIT_COOLDOWN

    def contact_geometry(self, player):
        dxy = pygame.Vector2(
            self.ball.pos.x - player.pos.x,
            self.ball.pos.y - player.pos.y
        )
        return dxy, dxy.length()

    def sample_swing_diagnostics(self, player_idx):
        player = self.players[player_idx]

        if not self.ball.active:
            return

        _, distance = self.contact_geometry(player)
        player.swing_min_distance = min(
            player.swing_min_distance,
            distance
        )

        height_valid = (
            self.ball.pos.z <= MAX_HIT_HEIGHT
        )
        if height_valid:
            player.swing_height_valid_seen = True

        side_delta = (
            self.ball.pos.x - player.pos.x
        )

        side_valid = (
            (
                player.swing_side == "FOREHAND"
                and side_delta >= -0.10
            )
            or
            (
                player.swing_side == "BACKHAND"
                and side_delta <= 0.10
            )
        )

        if side_valid:
            player.swing_side_valid_seen = True

        geometry_valid = (
            player_idx == self.expected_hitter
            and not self.ball.must_hit_front
            and distance <= HIT_RANGE
            and height_valid
            and side_valid
        )

        if geometry_valid:
            if player.swing_elapsed < IMPACT_START:
                player.swing_geometry_before = True
            elif player.swing_elapsed <= IMPACT_END:
                player.swing_geometry_during = True
            else:
                player.swing_geometry_after = True

    def classify_miss(self, player_idx):
        player = self.players[player_idx]

        if player_idx != self.expected_hitter:
            return "NOT YOUR TURN"

        if self.ball.must_hit_front:
            return "BALL NOT READY"

        if player.swing_min_distance > HIT_RANGE:
            return "TOO FAR"

        if not player.swing_height_valid_seen:
            return "TOO HIGH"

        if not player.swing_side_valid_seen:
            return "WRONG SIDE"

        if (
            player.swing_geometry_before
            and not player.swing_geometry_during
        ):
            return "TOO LATE"

        if (
            player.swing_geometry_after
            and not player.swing_geometry_during
        ):
            return "TOO EARLY"

        return "BAD SPACING / TIMING"

    def try_swing_contact(self, player_idx):
        player = self.players[player_idx]

        if player.swing_connected:
            return

        if player_idx != self.expected_hitter:
            return

        if self.ball.must_hit_front:
            return

        if not (
            IMPACT_START
            <= player.swing_elapsed
            <= IMPACT_END
        ):
            return

        _, distance = self.contact_geometry(player)

        if distance > HIT_RANGE:
            return

        if self.ball.pos.z > MAX_HIT_HEIGHT:
            return

        side_delta = (
            self.ball.pos.x - player.pos.x
        )

        if (
            player.swing_side == "FOREHAND"
            and side_delta < -0.10
        ):
            return

        if (
            player.swing_side == "BACKHAND"
            and side_delta > 0.10
        ):
            return

        # Contact quality
        impact_mid = 0.5 * (
            IMPACT_START + IMPACT_END
        )
        impact_half = 0.5 * (
            IMPACT_END - IMPACT_START
        )

        timing_quality = 1.0 - min(
            1.0,
            abs(
                player.swing_elapsed - impact_mid
            ) / impact_half
        )

        lateral_distance = abs(
            self.ball.pos.x - player.pos.x
        )
        lateral_quality = 1.0 - min(
            1.0,
            abs(
                lateral_distance - 0.52
            ) / 0.60
        )

        forward_offset = (
            player.pos.y - self.ball.pos.y
        )
        forward_quality = 1.0 - min(
            1.0,
            abs(
                forward_offset - 0.35
            ) / 0.75
        )

        height_quality = 1.0 - min(
            1.0,
            abs(
                self.ball.pos.z - 0.95
            ) / 1.35
        )

        quality = clamp(
            0.42 * timing_quality
            + 0.23 * lateral_quality
            + 0.20 * forward_quality
            + 0.15 * height_quality,
            0.0,
            1.0
        )

        contact_side = player.swing_side
        side_sign = (
            1.0
            if contact_side == "FOREHAND"
            else -1.0
        )

        shot_type = player.pending_shot

        if shot_type == "straight":
            base_x = self.ball.pos.x
            miss_inward = (
                side_sign
                * (1.0 - quality)
                * 0.50
            )

            target_x = clamp(
                base_x - miss_inward,
                -HALF_W + 0.18,
                HALF_W - 0.18
            )
            target_z = (
                1.60 + (1.0 - quality) * 0.30
            )
            speed = 9.40 + 0.85 * quality
            label = "STRAIGHT"

            launch_v = self.solve_shot_velocity(
                target_x,
                target_z,
                speed
            )
            target_world = v3(
                target_x,
                0.0,
                target_z
            )

        elif shot_type == "cross":
            opposite = (
                -HALF_W + 0.60
                if self.ball.pos.x > 0
                else HALF_W - 0.60
            )

            target_x = (
                opposite
                * (0.72 + 0.28 * quality)
            )
            target_z = (
                1.82 + (1.0 - quality) * 0.34
            )
            speed = 9.65 + 0.95 * quality
            label = "CROSS"

            launch_v = self.solve_shot_velocity(
                target_x,
                target_z,
                speed
            )
            target_world = v3(
                target_x,
                0.0,
                target_z
            )

        elif shot_type == "drop":
            target_x = clamp(
                self.ball.pos.x
                - side_sign
                * (1.0 - quality)
                * 0.25,
                -HALF_W + 0.25,
                HALF_W - 0.25
            )
            target_z = (
                0.62 + (1.0 - quality) * 0.28
            )
            speed = 5.20 + 0.65 * quality
            label = "DROP"

            launch_v = self.solve_shot_velocity(
                target_x,
                target_z,
                speed
            )
            target_world = v3(
                target_x,
                0.0,
                target_z
            )

        elif shot_type == "lob":
            target_x = clamp(
                -0.15 * self.ball.pos.x,
                -HALF_W + 0.50,
                HALF_W - 0.50
            )
            target_z = (
                3.55 + 0.35 * quality
            )
            speed = 7.15 + 0.40 * quality
            label = "LOB"

            launch_v = self.solve_shot_velocity(
                target_x,
                target_z,
                speed
            )
            target_world = v3(
                target_x,
                0.0,
                target_z
            )

        elif shot_type == "volley":
            target_x = clamp(
                self.ball.pos.x
                - side_sign
                * (1.0 - quality)
                * 0.35,
                -HALF_W + 0.20,
                HALF_W - 0.20
            )
            target_z = (
                1.45 + (1.0 - quality) * 0.28
            )
            speed = 10.25 + 0.90 * quality
            label = "VOLLEY"

            launch_v = self.solve_shot_velocity(
                target_x,
                target_z,
                speed
            )
            target_world = v3(
                target_x,
                0.0,
                target_z
            )

        elif shot_type == "boast":
            near_wall_x = (
                HALF_W - BALL_RADIUS
                if self.ball.pos.x > 0
                else -HALF_W + BALL_RADIUS
            )

            wall_y = (
                2.10 + (1.0 - quality) * 0.55
            )
            wall_z = (
                0.95 + (1.0 - quality) * 0.35
            )

            y0 = self.ball.pos.y
            x0 = self.ball.pos.x
            z0 = self.ball.pos.z

            speed = 8.25 + 0.70 * quality
            travel_time = max(
                0.18,
                (y0 - wall_y) / speed
            )

            vx = (
                near_wall_x - x0
            ) / travel_time
            vy = -speed
            vz = (
                wall_z - z0
                + 0.5
                * GRAVITY
                * travel_time
                * travel_time
            ) / travel_time

            launch_v = v3(vx, vy, vz)
            target_world = v3(
                near_wall_x,
                wall_y,
                wall_z
            )
            label = "BOAST"

        else:
            return

        self.contact_flash_pos = (
            self.ball.pos.copy()
        )
        self.contact_flash_timer = 0.20
        self.contact_flash_text = (
            f"{player.name} {label}"
        )

        shot_colors = {
            "STRAIGHT": (90, 220, 255),
            "CROSS": (245, 120, 235),
            "BOAST": (255, 180, 75),
            "DROP": (120, 240, 145),
            "LOB": (165, 145, 255),
            "VOLLEY": (255, 105, 105),
        }

        self.ball.shot_name = label
        self.ball.trail_color = (
            shot_colors[label]
        )

        if AUDIO_OK and SND_HIT is not None:
            SND_HIT.play()

        self.ball.vel = launch_v
        self.ball.front_hit = False
        self.ball.must_hit_front = True
        self.ball.floor_bounces_after_front = 0
        self.ball.has_bounced_since_feed = False
        self.ball.last_wall_target = target_world

        player.swing_connected = True
        player.last_contact_quality = quality
        player.last_contact_side = contact_side

        self.last_hitter = player_idx
        self.expected_hitter = 1 - player_idx
        self.serve_mode = None
        self.point_shots += 1

        if quality >= 0.80:
            grade = "PERFECT"
        elif quality >= 0.55:
            grade = "GOOD"
        else:
            grade = "STRETCHED"

        self.message = (
            f"{player.name} {contact_side} {label} — "
            f"{grade} ({quality:.2f})"
        )
        self.message_timer = 1.0

    def update_player_swing(self, player_idx, dt):
        player = self.players[player_idx]

        if not player.swing_active:
            return

        player.swing_elapsed += dt

        self.sample_swing_diagnostics(
            player_idx
        )
        self.try_swing_contact(
            player_idx
        )

        if player.swing_elapsed >= SWING_TOTAL:
            if not player.swing_connected:
                reason = self.classify_miss(
                    player_idx
                )
                player.last_miss_reason = reason

                self.message = (
                    f"{player.name} MISS — {reason}"
                )
                self.message_timer = 0.9

                if AUDIO_OK and SND_MISS is not None:
                    SND_MISS.play()

            player.swing_active = False
            player.swing_elapsed = 0.0

    # --------------------------------------------------------
    # Ball events / rally result
    # --------------------------------------------------------
    def handle_ball_events(self, events):
        for event, data in events:
            if not self.rally_active:
                return

            if event == "front":
                self.last_wall_impact = data

                if (
                    AUDIO_OK
                    and SND_WALL is not None
                ):
                    SND_WALL.play()

                if self.serve_mode is not None:
                    self.serve_front_valid = (
                        SERVICE_LINE_H
                        < data
                        < FRONT_WALL_H
                    )

                    if not self.serve_front_valid:
                        self.score_point(
                            1 - self.server,
                            "SERVE FRONT-WALL FAULT"
                        )
                        return

                    # Receiver may volley immediately after legal front-wall hit.
                    self.message = (
                        f"LEGAL SERVE WALL ✓ — "
                        f"{self.players[self.expected_hitter].name} TO HIT"
                    )
                    self.message_timer = 0.8

                else:
                    self.message = (
                        f"FRONT WALL ✓ — "
                        f"{self.players[self.expected_hitter].name} TO HIT"
                    )
                    self.message_timer = 0.7

            elif event == "fault":
                # The player who made the outgoing shot loses the rally.
                loser = (
                    self.last_hitter
                    if self.last_hitter is not None
                    else self.server
                )
                self.score_point(
                    1 - loser,
                    data
                )
                return

            elif event == "bounce":
                if data == 1:
                    if self.serve_mode is not None:
                        # If not volleyed, actual first landing must be in
                        # the opposite rear quarter.
                        correct_x_side = (
                            self.ball.pos.x * self.serve_side < 0.0
                        )
                        behind_short_line = (
                            self.ball.pos.y > SHORT_LINE_Y
                        )

                        if (
                            self.serve_front_valid
                            and correct_x_side
                            and behind_short_line
                        ):
                            self.message = (
                                f"LEGAL SERVE BOUNCE ✓ — "
                                f"{self.players[self.expected_hitter].name} TO HIT"
                            )
                            self.message_timer = 0.8
                            self.serve_mode = None
                        else:
                            self.score_point(
                                1 - self.server,
                                "SERVE LANDING FAULT"
                            )
                            return
                    else:
                        self.message = (
                            f"ONE BOUNCE — "
                            f"{self.players[self.expected_hitter].name} STILL LIVE"
                        )
                        self.message_timer = 0.6

                elif data >= 2:
                    # Receiver failed to return; previous hitter wins point.
                    scorer = (
                        self.last_hitter
                        if self.last_hitter is not None
                        else self.server
                    )
                    self.score_point(
                        scorer,
                        "DOUBLE BOUNCE"
                    )
                    return

            elif event == "back":
                self.message = "BACK WALL — LIVE"
                self.message_timer = 0.4

    # --------------------------------------------------------
    # Update / input
    # --------------------------------------------------------
    # --------------------------------------------------------
    # AI opponent
    # --------------------------------------------------------
    def set_ai_difficulty(self, level):
        if level not in self.ai_profiles:
            return

        self.ai_difficulty = level
        profile = self.ai_profiles[level]
        self.message = f"AI DIFFICULTY: {profile['name']}"
        self.message_timer = 1.2

    def ai_profile(self):
        return self.ai_profiles[self.ai_difficulty]

    def ai_t_recovery_point(self):
        """Neutral squash recovery position.

        This is deliberately just behind the short-line T rather than
        aggressively creeping toward the front wall.
        """
        human = self.players[0]

        x = 0.0
        y = 5.68

        # Do not stand directly on top of the human around the T.
        if (
            abs(human.pos.x) < 0.48
            and abs(human.pos.y - y) < 0.85
        ):
            x = 0.52 if human.pos.x <= 0 else -0.52

        return pygame.Vector2(x, y)

    def ai_receiving_position(self):
        """Rear-court receiving base for a human serve."""
        side = self.serve_side

        # Server on +x (right box) serves into receiver's -x rear quarter,
        # and vice versa.
        x = -side * 1.40
        y = 7.48

        # Slightly bias toward the planned serve landing point, but never
        # allow the receiver to creep into mid/front court before the serve
        # has reached the front wall.
        if self.serve_expected_bounce is not None:
            x = clamp(
                0.70 * x + 0.30 * self.serve_expected_bounce.x,
                -2.25,
                2.25
            )

        return pygame.Vector2(x, y)

    def move_ai_toward(self, target, dt, speed):
        ai = self.players[self.ai_player_idx]
        delta = pygame.Vector2(
            target.x - ai.pos.x,
            target.y - ai.pos.y
        )

        if delta.length_squared() > 0.0025:
            delta.normalize_ip()
            ai.vel = delta * speed
            ai.pos += ai.vel * dt
        else:
            ai.vel.update(0, 0)

        ai.pos.x = clamp(
            ai.pos.x,
            -HALF_W + PLAYER_RADIUS,
            HALF_W - PLAYER_RADIUS
        )
        ai.pos.y = clamp(
            ai.pos.y,
            0.7,
            COURT_L - 0.5
        )

    def choose_ai_shot(self):
        ai = self.players[self.ai_player_idx]
        human = self.players[0]
        profile = self.ai_profile()

        # Take loose balls early.
        if (
            self.ball.floor_bounces_after_front == 0
            and 4.2 < ai.pos.y < 6.3
            and random.random() < profile["volley_rate"]
        ):
            return "volley"

        # Human is stranded deep: use the front.
        if (
            ai.pos.y < 4.8
            and human.pos.y > 6.2
            and random.random() < 0.58
        ):
            return "drop"

        # Human is too far forward: lift over them.
        if human.pos.y < 4.7 and random.random() < 0.62:
            return "lob"

        # Rear-corner defensive/attacking boast.
        if (
            ai.pos.y > 6.15
            and abs(ai.pos.x) > 1.35
            and random.random() < 0.24
        ):
            return "boast"

        # If the human is covering the same side, change direction.
        same_side = human.pos.x * self.ball.pos.x > 0
        if (
            same_side
            and abs(human.pos.x) > 0.65
            and random.random() < 0.58
        ):
            return "cross"

        # Squash default: keep a high straight-drive percentage.
        if random.random() < 0.72:
            return "straight"

        return "cross"

    def update_ai(self, dt):
        ai = self.players[self.ai_player_idx]
        profile = self.ai_profile()

        # P2 keyboard is disabled in VS-AI mode, so update its timers here.
        ai.hit_cooldown = max(
            0.0,
            ai.hit_cooldown - dt
        )
        ai.swing_timer = max(
            0.0,
            ai.swing_timer - dt
        )

        self.ai_error_lockout = max(
            0.0,
            self.ai_error_lockout - dt
        )

        # Detect a new receiving turn and apply reaction delay.
        if self.expected_hitter != self.ai_last_expected_hitter:
            self.ai_last_expected_hitter = self.expected_hitter
            if self.expected_hitter == self.ai_player_idx:
                self.ai_reaction_timer = profile["reaction"]

        self.ai_reaction_timer = max(
            0.0,
            self.ai_reaction_timer - dt
        )

        # AI serves automatically after a short pause.
        if (
            self.waiting_for_serve
            and self.server == self.ai_player_idx
            and self.winner is None
        ):
            self.ai_serve_timer -= dt

            # Move into a service-ready area before serving.
            service_target = pygame.Vector2(
                self.serve_side * 2.05,
                6.22
            )
            self.move_ai_toward(
                service_target,
                dt,
                profile["move_speed"]
            )

            if self.ai_serve_timer <= 0.0:
                serve_type = (
                    "lob"
                    if random.random() < (
                        0.18
                        if self.ai_difficulty == 1
                        else 0.32
                    )
                    else "normal"
                )
                self.start_serve(serve_type)
                self.ai_serve_timer = 0.75
            return
        else:
            self.ai_serve_timer = 0.75

        # ----------------------------------------------------
        # Human serve: AI must RECEIVE from the rear court.
        # ----------------------------------------------------
        # This is intentionally separate from normal T recovery.
        # Previously the AI saw ball.must_hit_front=True and immediately
        # rushed to the T as soon as the human served.
        if (
            self.rally_active
            and self.ball.active
            and self.server == 0
            and self.serve_mode is not None
            and self.expected_hitter == self.ai_player_idx
            and self.ball.must_hit_front
        ):
            receive_target = self.ai_receiving_position()

            self.move_ai_toward(
                receive_target,
                dt,
                profile["move_speed"] * 0.72
            )

            # Hard rear-court guard during the outgoing serve.
            # The AI cannot creep forward beyond this line before the ball
            # reaches the front wall.
            ai.pos.y = max(ai.pos.y, 6.85)
            return

        # ----------------------------------------------------
        # Normal rally recovery.
        # ----------------------------------------------------
        if (
            not self.rally_active
            or not self.ball.active
            or self.expected_hitter != self.ai_player_idx
        ):
            self.move_ai_toward(
                self.ai_t_recovery_point(),
                dt,
                profile["move_speed"] * 0.88
            )
            return

        # The opponent has just struck and the ball is still travelling
        # toward the front wall. AI recovers toward the T, but does NOT
        # chase into the front court before seeing the return trajectory.
        if self.ball.must_hit_front:
            self.move_ai_toward(
                self.ai_t_recovery_point(),
                dt,
                profile["move_speed"] * 0.82
            )
            ai.pos.y = max(ai.pos.y, 5.38)
            return

        # AI is receiving. Predict a short distance into the ball flight.
        lead = profile["lead_time"]
        predicted_x = clamp(
            self.ball.pos.x + self.ball.vel.x * lead,
            -HALF_W + 0.15,
            HALF_W - 0.15
        )
        predicted_y = clamp(
            self.ball.pos.y + self.ball.vel.y * lead,
            0.85,
            COURT_L - 0.35
        )

        # Right-handed squash positioning:
        # right-half ball -> stand left of it for forehand,
        # left-half ball  -> stand right of it for backhand.
        if predicted_x >= 0:
            contact_x = predicted_x - 0.48
        else:
            contact_x = predicted_x + 0.48

        contact_y = predicted_y + 0.34

        # Don't manufacture a front-court attack from a deep incoming ball.
        # Only enter genuinely short court when the returned ball itself is
        # already there.
        if predicted_y > 4.85:
            contact_y = max(contact_y, 4.95)

        self.move_ai_toward(
            pygame.Vector2(contact_x, contact_y),
            dt,
            profile["move_speed"]
        )

        if self.ai_reaction_timer > 0.0:
            return

        if ai.swing_active or ai.hit_cooldown > 0:
            return

        if self.ai_error_lockout > 0.0:
            return

        distance = pygame.Vector2(
            self.ball.pos.x - ai.pos.x,
            self.ball.pos.y - ai.pos.y
        ).length()

        forward_offset = ai.pos.y - self.ball.pos.y

        ready_geometry = (
            distance <= profile["swing_range"]
            and self.ball.pos.z <= MAX_HIT_HEIGHT
            and -0.18 <= forward_offset <= 0.92
        )

        if not ready_geometry:
            return

        shot = self.choose_ai_shot()
        self.ai_last_shot = shot

        # Difficulty-based unforced errors. It still uses the same swing
        # machinery; the AI simply mistimes some swings.
        deliberate_error = (
            random.random() < profile["error_rate"]
        )

        self.begin_swing(
            self.ai_player_idx,
            shot
        )

        if ai.swing_active:
            if deliberate_error:
                # Start too late so the live impact window is missed.
                ai.swing_elapsed = IMPACT_END + 0.035
                self.ai_error_lockout = 0.32
            else:
                # AI is allowed to time the impact deliberately, but it still
                # must be in legal reach / height / side geometry.
                ai.swing_elapsed = IMPACT_START + 0.012


    def update(self, dt):
        keys = pygame.key.get_pressed()

        # Human P1 uses keyboard controls.
        self.players[0].update(dt, keys)

        # P2 is fully controlled by the AI.
        self.update_ai(dt)

        self.resolve_player_collision()

        self.contact_flash_timer = max(
            0.0,
            self.contact_flash_timer - dt
        )

        self.ref_overlay_timer = max(
            0.0,
            self.ref_overlay_timer - dt
        )

        for i in range(2):
            self.update_player_swing(i, dt)

        events = self.ball.update(dt)
        self.handle_ball_events(events)

        if 0 < self.message_timer < 900:
            self.message_timer -= dt

    def handle_event(self, event):
        if event.type != pygame.KEYDOWN:
            return

        # Robust match reset.
        # On macOS the physical delete/backspace key may be reported as
        # BACKSPACE, DELETE, or the corresponding control character.
        reset_pressed = (
            event.key in (
                pygame.K_BACKSPACE,
                pygame.K_DELETE,
                pygame.K_F12,
            )
            or getattr(event, "unicode", "") in ("\b", "\x7f")
        )

        if reset_pressed:
            self.reset_match()
            return

        if event.key == pygame.K_h:
            self.show_help = not self.show_help
            return

        if event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.set_ai_difficulty(
                {
                    pygame.K_1: 1,
                    pygame.K_2: 2,
                    pygame.K_3: 3,
                }[event.key]
            )
            return

        if self.winner is not None:
            return

        # Human serve control. When AI is server it serves automatically.
        if event.key == pygame.K_SPACE:
            if self.server != 0:
                self.message = "AI IS SERVING — WAIT"
                self.message_timer = 0.7
                return

            if event.mod & pygame.KMOD_SHIFT:
                self.start_serve("lob")
            else:
                self.start_serve("normal")
            return

        # P1 shots
        if event.key == pygame.K_f:
            if event.mod & pygame.KMOD_SHIFT:
                self.begin_swing(0, "cross")
            else:
                self.begin_swing(0, "straight")
        elif event.key == pygame.K_g:
            self.begin_swing(0, "boast")
        elif event.key == pygame.K_r:
            self.begin_swing(0, "drop")
        elif event.key == pygame.K_t:
            self.begin_swing(0, "lob")
        elif event.key == pygame.K_v:
            self.begin_swing(0, "volley")

        # P2 controls are handled by the AI.

    # --------------------------------------------------------
    # Drawing
    # --------------------------------------------------------
    def draw_turn_indicator(self):
        if (
            self.waiting_for_serve
            or self.expected_hitter not in (0, 1)
            or not self.rally_active
        ):
            return

        p = self.players[self.expected_hitter]
        pts = []
        radius = 0.50

        for i in range(36):
            a = 2.0 * math.pi * i / 36
            q = camera.project(
                v3(
                    p.pos.x + radius * math.cos(a),
                    p.pos.y + radius * math.sin(a),
                    0.025
                )
            )
            if q:
                pts.append(q[0])

        if len(pts) > 2:
            pygame.draw.lines(
                screen,
                p.color,
                True,
                pts,
                4
            )

        head = camera.project(
            v3(p.pos.x, p.pos.y, PLAYER_HEIGHT + 0.22)
        )
        if head:
            tag = FONT.render(
                "HIT!",
                True,
                p.color
            )
            screen.blit(
                tag,
                (
                    int(head[0].x - tag.get_width() / 2),
                    int(head[0].y - tag.get_height() / 2)
                )
            )

    def draw_target(self):
        if not self.ball.active:
            return

        q = camera.project(
            self.ball.last_wall_target
        )

        if not q:
            return

        c = (90, 220, 130)
        x, y = int(q[0].x), int(q[0].y)

        pygame.draw.circle(
            screen,
            c,
            (x, y),
            10,
            2
        )

    def draw_contact_flash(self):
        if (
            self.contact_flash_timer <= 0
            or self.contact_flash_pos is None
        ):
            return

        q = camera.project(
            self.contact_flash_pos
        )

        if not q:
            return

        life = clamp(
            self.contact_flash_timer / 0.20,
            0.0,
            1.0
        )
        radius = int(
            10 + 20 * life
        )

        x = int(q[0].x)
        y = int(q[0].y)

        pygame.draw.circle(
            screen,
            (255, 245, 175),
            (x, y),
            radius,
            3
        )

        tag = SMALL.render(
            self.contact_flash_text,
            True,
            (255, 245, 175)
        )
        screen.blit(
            tag,
            (
                x - tag.get_width() // 2,
                y - radius - 24
            )
        )

    def draw_serve_bounce_target(self):
        if (
            self.serve_mode is None
            or self.serve_expected_bounce is None
        ):
            return

        q = camera.project(
            v3(
                self.serve_expected_bounce.x,
                self.serve_expected_bounce.y,
                0.025
            )
        )

        if not q:
            return

        c = (255, 185, 75)
        x, y = int(q[0].x), int(q[0].y)

        pygame.draw.circle(
            screen,
            c,
            (x, y),
            13,
            3
        )

    def draw_active_swing_meter(self):
        active_idx = None

        for i, p in enumerate(self.players):
            if p.swing_active:
                active_idx = i
                break

        if active_idx is None:
            return

        p = self.players[active_idx]

        w = 230
        h = 10
        x0 = WIDTH // 2 - w // 2
        y0 = HEIGHT - 126

        # Small dark timing plate.
        plate = pygame.Surface((w + 36, 42), pygame.SRCALPHA)
        pygame.draw.rect(
            plate,
            (12, 16, 22, 205),
            pygame.Rect(0, 0, w + 36, 42),
            border_radius=10
        )
        screen.blit(plate, (x0 - 18, y0 - 18))

        pygame.draw.rect(
            screen,
            (52, 58, 66),
            pygame.Rect(x0, y0, w, h),
            border_radius=5
        )

        live_x0 = x0 + int(w * IMPACT_START / SWING_TOTAL)
        live_x1 = x0 + int(w * IMPACT_END / SWING_TOTAL)

        pygame.draw.rect(
            screen,
            (95, 155, 105),
            pygame.Rect(
                live_x0,
                y0,
                max(1, live_x1 - live_x0),
                h
            ),
            border_radius=5
        )

        cursor_x = x0 + int(
            w * clamp(
                p.swing_elapsed / SWING_TOTAL,
                0.0,
                1.0
            )
        )

        pygame.draw.line(
            screen,
            p.color,
            (cursor_x, y0 - 4),
            (cursor_x, y0 + h + 4),
            3
        )

        label = TINY.render(
            f"{p.name} TIMING",
            True,
            (235, 238, 242)
        )
        screen.blit(
            label,
            (WIDTH // 2 - label.get_width() // 2, y0 - 16)
        )

    def draw_referee_overlay(self):
        if (
            self.ref_overlay_timer <= 0.0
            or self.ref_overlay_text is None
        ):
            return

        layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 72))
        screen.blit(layer, (0, 0))

        banner = REF_BANNERS.get(self.ref_overlay_text)
        if banner is not None:
            bw, bh = banner.get_size()
            scale_w = min(620, int(WIDTH * 0.58))
            scale_h = int(bh * (scale_w / bw))
            banner_scaled = pygame.transform.smoothscale(banner, (scale_w, scale_h))
            rect = banner_scaled.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 18))
            screen.blit(banner_scaled, rect)
            reason_y = rect.bottom + 18
        else:
            panel_w = 560
            panel_h = 210
            panel_x = WIDTH // 2 - panel_w // 2
            panel_y = HEIGHT // 2 - panel_h // 2
            pygame.draw.rect(screen, (0, 0, 0), pygame.Rect(panel_x, panel_y, panel_w, panel_h), border_radius=22)
            ref_font = pygame.font.SysFont(None, 100, bold=True)
            is_stroke = self.ref_overlay_text.startswith("STROKE")
            title_color = (255, 80, 80) if is_stroke else (255, 225, 70)
            title = ref_font.render(self.ref_overlay_text, True, title_color)
            screen.blit(title, (WIDTH // 2 - title.get_width() // 2, panel_y + 28))
            reason_y = panel_y + 135

        reason_font = pygame.font.SysFont(None, 34, bold=True)
        reason = reason_font.render(self.ref_overlay_reason, True, (245, 245, 245))
        shadow = reason_font.render(self.ref_overlay_reason, True, (25, 25, 25))
        screen.blit(shadow, (WIDTH // 2 - shadow.get_width() // 2 + 2, reason_y + 2))
        screen.blit(reason, (WIDTH // 2 - reason.get_width() // 2, reason_y))

    def draw_ui(self):
        # ----------------------------------------------------
        # Top scoreboard — high contrast and isolated from court.
        # ----------------------------------------------------
        board_w = 560
        board_h = 82
        board_x = WIDTH // 2 - board_w // 2
        board_y = 12

        board = pygame.Surface((board_w, board_h), pygame.SRCALPHA)
        pygame.draw.rect(
            board,
            (15, 19, 26, 232),
            pygame.Rect(0, 0, board_w, board_h),
            border_radius=16
        )
        pygame.draw.rect(
            board,
            (55, 65, 78, 255),
            pygame.Rect(0, 0, board_w, board_h),
            2,
            border_radius=16
        )

        # Team side accents.
        pygame.draw.rect(
            board,
            (34, 101, 188, 235),
            pygame.Rect(0, 0, 142, board_h),
            border_radius=16
        )
        pygame.draw.rect(
            board,
            (182, 52, 58, 235),
            pygame.Rect(board_w - 142, 0, 142, board_h),
            border_radius=16
        )

        p1 = FONT.render("P1", True, (245, 248, 255))
        p2 = FONT.render("AI", True, (255, 245, 245))
        board.blit(p1, (32, 16))
        board.blit(p2, (board_w - 32 - p2.get_width(), 16))

        p1_score = ui_font(46, True).render(
            str(self.scores[0]), True, (255, 255, 255)
        )
        p2_score = ui_font(46, True).render(
            str(self.scores[1]), True, (255, 255, 255)
        )
        colon = ui_font(38, True).render(
            ":", True, (185, 193, 204)
        )

        center_y = 9
        board.blit(p1_score, (218 - p1_score.get_width() // 2, center_y))
        board.blit(colon, (board_w // 2 - colon.get_width() // 2, 13))
        board.blit(p2_score, (342 - p2_score.get_width() // 2, center_y))

        server_name = self.players[self.server].name
        turn_name = (
            tr("serve")
            if self.waiting_for_serve
            else self.players[self.expected_hitter].name
        )
        sub = TINY.render(
            f"{tr('server')} {server_name}   •   {tr('turn')} {turn_name}",
            True,
            (220, 226, 234)
        )
        board.blit(
            sub,
            (board_w // 2 - sub.get_width() // 2, 59)
        )

        screen.blit(board, (board_x, board_y))

        # Small rally info — deliberately unobtrusive.
        rally = TINY.render(
            f"{tr('rally')} {self.point_shots}   •   AI {tr(self.ai_profile()['name'].lower())}   •   1/2/3 {tr('difficulty')}   •   {tr('show_controls')}",
            True,
            (235, 238, 242)
        )
        rally_bg = pygame.Surface(
            (rally.get_width() + 22, 28),
            pygame.SRCALPHA
        )
        pygame.draw.rect(
            rally_bg,
            (10, 14, 20, 175),
            rally_bg.get_rect(),
            border_radius=10
        )
        rally_bg.blit(rally, (11, 5))
        screen.blit(rally_bg, (WIDTH - rally_bg.get_width() - 14, 14))

        # ----------------------------------------------------
        # Optional controls — hidden by default.
        # ----------------------------------------------------
        if self.show_help:
            help_w = WIDTH - 40
            help_h = 82
            hx = 20
            hy = HEIGHT - 188
            help_panel = pygame.Surface((help_w, help_h), pygame.SRCALPHA)
            pygame.draw.rect(
                help_panel,
                (9, 13, 18, 220),
                help_panel.get_rect(),
                border_radius=14
            )

            line1 = TINY.render(
                tr("p1_keys"),
                True,
                self.players[0].color
            )
            line2 = TINY.render(
                tr("ai_control"),
                True,
                self.players[1].color
            )
            line3 = TINY.render(
                tr("ai_keys"),
                True,
                (215, 220, 226)
            )

            help_panel.blit(line1, (16, 10))
            help_panel.blit(line2, (16, 32))
            help_panel.blit(line3, (16, 54))
            screen.blit(help_panel, (hx, hy))

        # Last miss diagnostic only when relevant.
        diag_parts = []
        for p in self.players:
            if p.last_miss_reason:
                diag_parts.append(f"{p.name}: {p.last_miss_reason}")

        if diag_parts:
            diag = TINY.render(
                "  |  ".join(diag_parts),
                True,
                (255, 192, 175)
            )
            diag_bg = pygame.Surface(
                (diag.get_width() + 20, 26),
                pygame.SRCALPHA
            )
            pygame.draw.rect(
                diag_bg,
                (35, 15, 15, 180),
                diag_bg.get_rect(),
                border_radius=9
            )
            diag_bg.blit(diag, (10, 4))
            screen.blit(diag_bg, (18, 108))

        self.draw_active_swing_meter()

        # ----------------------------------------------------
        # Bottom status message — moved upward and given contrast.
        # ----------------------------------------------------
        msg_font = ui_font(22, True)
        msg = msg_font.render(
            localize_message(self.message),
            True,
            (248, 249, 252)
        )
        max_msg_w = WIDTH - 80
        if msg.get_width() > max_msg_w:
            # Fall back to smaller font for unusually long messages.
            msg_font = ui_font(17, True)
            msg = msg_font.render(
                localize_message(self.message),
                True,
                (248, 249, 252)
            )

        bar_w = min(WIDTH - 60, msg.get_width() + 48)
        bar_h = 46
        bx = WIDTH // 2 - bar_w // 2
        by = HEIGHT - 68

        status = pygame.Surface((bar_w, bar_h), pygame.SRCALPHA)
        pygame.draw.rect(
            status,
            (12, 16, 22, 220),
            status.get_rect(),
            border_radius=14
        )
        pygame.draw.rect(
            status,
            (80, 90, 105, 220),
            status.get_rect(),
            1,
            border_radius=14
        )
        status.blit(
            msg,
            (
                bar_w // 2 - msg.get_width() // 2,
                bar_h // 2 - msg.get_height() // 2
            )
        )
        screen.blit(status, (bx, by))

    def draw(self):
        draw_court()
        self.draw_target()
        self.draw_turn_indicator()

        # Farther player first for slightly better depth ordering.
        for p in sorted(
            self.players,
            key=lambda p: p.pos.y
        ):
            p.draw()

        if self.ball.active:
            self.ball.draw()

        self.draw_serve_bounce_target()
        self.draw_contact_flash()
        self.draw_ui()
        self.draw_referee_overlay()

def main():
    game = Game()
    running = True

    while running:
        dt = min(clock.tick(FPS)/1000.0, 0.033)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_p):
                action = pause_menu(screen, clock, game.draw)
                if action in ("menu", "quit"):
                    running = False
                continue
            else:
                game.handle_event(event)

        if not running:
            break
        game.update(dt)
        game.draw()
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
