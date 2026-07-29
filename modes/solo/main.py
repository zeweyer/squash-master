
import math
import sys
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
# SOLO SQUASH RALLY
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

PLAYER_SPEED = 4.0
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

HIT_RANGE = 1.10
MAX_HIT_HEIGHT = 2.35
HIT_COOLDOWN = 0.28

# Swing is no longer an instant button-triggered collision.
# The racket is only "live" during this short impact window.
SWING_TOTAL = 0.30
IMPACT_START = 0.095
IMPACT_END = 0.175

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
P1_SPRITES = {
    "idle": load_asset("p1_idle.png"),
    "forehand": load_asset("p1_forehand.png"),
    "backhand": load_asset("p1_backhand.png"),
}

def blit_scaled_center_bottom(surface, img, x, y, target_h):
    if img is None:
        return
    iw, ih = img.get_size()
    if ih <= 0:
        return
    scale = max(0.05, target_h / ih)
    w = max(1, int(iw * scale))
    h = max(1, int(ih * scale))
    spr = pygame.transform.smoothscale(img, (w, h))
    rect = spr.get_rect(midbottom=(int(x), int(y)))
    surface.blit(spr, rect)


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

    floor = [
        v3(-HALF_W, 0, 0),
        v3(HALF_W, 0, 0),
        v3(HALF_W, COURT_L, 0),
        v3(-HALF_W, COURT_L, 0),
    ]
    camera.polygon(screen, (50, 59, 66), floor)

    wall = [
        v3(-HALF_W, 0, 0),
        v3(HALF_W, 0, 0),
        v3(HALF_W, 0, FRONT_WALL_H),
        v3(-HALF_W, 0, FRONT_WALL_H),
    ]
    camera.polygon(screen, (42, 49, 56), wall)

    # Side walls
    left_wall = [
        v3(-HALF_W, 0, 0),
        v3(-HALF_W, COURT_L, 0),
        v3(-HALF_W, COURT_L, FRONT_WALL_H),
        v3(-HALF_W, 0, FRONT_WALL_H),
    ]
    right_wall = [
        v3(HALF_W, 0, 0),
        v3(HALF_W, COURT_L, 0),
        v3(HALF_W, COURT_L, FRONT_WALL_H),
        v3(HALF_W, 0, FRONT_WALL_H),
    ]

    camera.polygon(screen, (34, 40, 47), left_wall)
    camera.polygon(screen, (38, 44, 51), right_wall)

    # floor outline
    line = (190, 195, 198)
    camera.line(screen, line, v3(-HALF_W,0,0), v3(-HALF_W,COURT_L,0), 3)
    camera.line(screen, line, v3(HALF_W,0,0), v3(HALF_W,COURT_L,0), 3)
    camera.line(screen, line, v3(-HALF_W,COURT_L,0), v3(HALF_W,COURT_L,0), 3)

    # Side-wall top edges and rear verticals
    side_top = (115, 126, 136)
    camera.line(screen, side_top, v3(-HALF_W,0,FRONT_WALL_H), v3(-HALF_W,COURT_L,FRONT_WALL_H), 2)
    camera.line(screen, side_top, v3(HALF_W,0,FRONT_WALL_H), v3(HALF_W,COURT_L,FRONT_WALL_H), 2)
    camera.line(screen, side_top, v3(-HALF_W,COURT_L,0), v3(-HALF_W,COURT_L,FRONT_WALL_H), 2)
    camera.line(screen, side_top, v3(HALF_W,COURT_L,0), v3(HALF_W,COURT_L,FRONT_WALL_H), 2)

    # front wall outline
    camera.line(screen, (130,140,148), v3(-HALF_W,0,0), v3(-HALF_W,0,FRONT_WALL_H), 2)
    camera.line(screen, (130,140,148), v3(HALF_W,0,0), v3(HALF_W,0,FRONT_WALL_H), 2)
    camera.line(screen, (130,140,148), v3(-HALF_W,0,FRONT_WALL_H), v3(HALF_W,0,FRONT_WALL_H), 3)

    # tin
    tin = [
        v3(-HALF_W, 0.002, 0),
        v3(HALF_W, 0.002, 0),
        v3(HALF_W, 0.002, TIN_H),
        v3(-HALF_W, 0.002, TIN_H),
    ]
    camera.polygon(screen, (92, 43, 42), tin)
    camera.line(screen, (238,95,82), v3(-HALF_W,0.004,TIN_H), v3(HALF_W,0.004,TIN_H), 4)

    # service line
    camera.line(
        screen, (210,210,210),
        v3(-HALF_W,0.006,SERVICE_LINE_H),
        v3(HALF_W,0.006,SERVICE_LINE_H),
        2
    )

    # Side-wall reference lines extending backward from the front-wall service line.
    # These make wall height and depth much easier to read in perspective.
    camera.line(
        screen, (88, 98, 108),
        v3(-HALF_W,0,SERVICE_LINE_H),
        v3(-HALF_W,COURT_L,SERVICE_LINE_H),
        1
    )
    camera.line(
        screen, (88, 98, 108),
        v3(HALF_W,0,SERVICE_LINE_H),
        v3(HALF_W,COURT_L,SERVICE_LINE_H),
        1
    )

    # short line and half-court
    camera.line(
        screen, (160,166,171),
        v3(-HALF_W,SHORT_LINE_Y,0.01),
        v3(HALF_W,SHORT_LINE_Y,0.01), 2
    )
    camera.line(
        screen, (160,166,171),
        v3(0,SHORT_LINE_Y,0.01),
        v3(0,COURT_L,0.01), 2
    )

    # Real service-box squares on the floor.
    # Each box is 1.60 m x 1.60 m and sits immediately behind the short line.
    box_back_y = SHORT_LINE_Y + SERVICE_BOX_SIZE

    # left service box inner edge
    left_inner_x = -HALF_W + SERVICE_BOX_SIZE
    camera.line(
        screen, (185,190,194),
        v3(left_inner_x, SHORT_LINE_Y, 0.014),
        v3(left_inner_x, box_back_y, 0.014), 2
    )
    camera.line(
        screen, (185,190,194),
        v3(-HALF_W, box_back_y, 0.014),
        v3(left_inner_x, box_back_y, 0.014), 2
    )

    # right service box inner edge
    right_inner_x = HALF_W - SERVICE_BOX_SIZE
    camera.line(
        screen, (185,190,194),
        v3(right_inner_x, SHORT_LINE_Y, 0.014),
        v3(right_inner_x, box_back_y, 0.014), 2
    )
    camera.line(
        screen, (185,190,194),
        v3(right_inner_x, box_back_y, 0.014),
        v3(HALF_W, box_back_y, 0.014), 2
    )


# ============================================================
# Player
# ============================================================
class Player:
    def __init__(self):
        self.pos = pygame.Vector2(0.0, 7.15)
        self.vel = pygame.Vector2()
        self.hit_cooldown = 0.0
        self.swing_timer = 0.0

    def update(self, dt, keys):
        d = pygame.Vector2()

        if keys[pygame.K_a]:
            d.x -= 1
        if keys[pygame.K_d]:
            d.x += 1
        if keys[pygame.K_w]:
            d.y -= 1
        if keys[pygame.K_s]:
            d.y += 1

        if d.length_squared() > 0:
            d.normalize_ip()

        self.vel = d * PLAYER_SPEED
        self.pos += self.vel * dt

        self.pos.x = clamp(self.pos.x, -HALF_W + PLAYER_RADIUS, HALF_W - PLAYER_RADIUS)
        self.pos.y = clamp(self.pos.y, 0.7, COURT_L - 0.5)

        self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        self.swing_timer = max(0.0, self.swing_timer - dt)

    def draw(self, swing_active=False, swing_elapsed=0.0, swing_side="FOREHAND"):
        foot = camera.project(v3(self.pos.x, self.pos.y, 0.02))
        hip = camera.project(v3(self.pos.x, self.pos.y, 0.78))
        shoulder = camera.project(v3(self.pos.x, self.pos.y, 1.43))
        head = camera.project(v3(self.pos.x, self.pos.y, PLAYER_HEIGHT))
        if not all((foot, hip, shoulder, head)):
            return

        sw = max(22, int(0.62 * foot[2]))
        sh = max(8, int(0.20 * foot[2]))
        pygame.draw.ellipse(screen, (18,19,22), pygame.Rect(int(foot[0].x-sw/2), int(foot[0].y-sh/2), sw, sh))

        key = "idle"
        if swing_active:
            key = "backhand" if swing_side == "BACKHAND" else "forehand"
        sprite = P1_SPRITES.get(key)
        body_h = abs(foot[0].y - head[0].y)
        target_h = max(105, int(body_h * 1.82))
        if sprite is not None:
            blit_scaled_center_bottom(screen, sprite, foot[0].x, foot[0].y + 8, target_h)
        else:
            color=(75,155,255)
            body_w=max(7,int(0.24*shoulder[2]))
            pygame.draw.line(screen,color,hip[0],shoulder[0],body_w)
            hr=max(6,int(0.11*head[2]))
            pygame.draw.circle(screen,color,(int(head[0].x),int(head[0].y)),hr)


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
        self.player = Player()
        self.ball = Ball()

        self.rally_active = False
        self.can_strike = False

        self.rally_count = 0
        self.best_rally = 0

        self.message = "ENTER: feed practice ball  |  SPACE: serve"
        self.message_timer = 999

        # Swing state
        self.swing_active = False
        self.swing_elapsed = 0.0
        self.swing_connected = False
        self.pending_shot = "straight"
        self.swing_side = "FOREHAND"

        # Visual/diagnostic state
        self.target_x = 0.0
        self.target_height = 1.80
        self.last_contact_quality = None
        self.last_contact_side = None
        self.last_wall_impact = None
        self.last_miss_reason = None

        # Brief world-space contact flash.
        self.contact_flash_pos = None
        self.contact_flash_timer = 0.0
        self.contact_flash_text = ""

        # Per-swing diagnostic sampling.
        self.swing_min_distance = 999.0
        self.swing_height_valid_seen = False
        self.swing_side_valid_seen = False
        self.swing_geometry_before = False
        self.swing_geometry_during = False
        self.swing_geometry_after = False

        # Serve state
        self.serve_mode = None
        self.serve_front_valid = False
        self.serve_expected_bounce = None

    # --------------------------------------------------------
    # Rally start / end
    # --------------------------------------------------------
    def start_rally(self):
        self.player.pos.update(0.0, 7.15)
        self.player.vel.update(0, 0)

        self.ball.feed(self.player)
        self.ball.must_hit_front = False

        self.rally_active = True
        self.can_strike = True
        self.rally_count = 0

        self.swing_active = False
        self.swing_elapsed = 0.0
        self.swing_connected = False
        self.last_miss_reason = None
        self.contact_flash_timer = 0.0

        self.message = "RALLY START — move to the ball and swing"
        self.message_timer = 2.0

    def end_rally(self, reason):
        self.best_rally = max(self.best_rally, self.rally_count)

        self.rally_active = False
        self.can_strike = False
        self.ball.active = False

        self.swing_active = False
        self.player.swing_timer = 0

        self.message = (
            f"RALLY OVER — {reason}   "
            f"shots={self.rally_count}   best={self.best_rally}   "
            f"[ENTER feed / SPACE serve]"
        )
        self.message_timer = 999

    # --------------------------------------------------------
    # Shot solver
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

        travel_time = max(0.18, y0 / forward_speed)

        vx = (target_x - x0) / travel_time
        vy = -forward_speed

        # Pick vz so the ball reaches the requested front-wall height.
        vz = (
            target_z - z0
            + 0.5 * GRAVITY * travel_time * travel_time
        ) / travel_time

        return v3(vx, vy, vz), travel_time

    # --------------------------------------------------------
    # Serve setup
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

        t1 = max(0.18, y0 / forward_speed)

        vz = (
            wall_height - z0
            + 0.5 * GRAVITY * t1 * t1
        ) / t1

        vz_at_wall = vz - GRAVITY * t1

        disc = (
            vz_at_wall * vz_at_wall
            + 2.0 * GRAVITY * (wall_height - BALL_RADIUS)
        )
        t2 = (
            vz_at_wall + math.sqrt(max(0.0, disc))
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
            wall_height,
            pygame.Vector2(desired_bounce_x, bounce_y)
        )

    def start_serve(self, serve_type="normal"):
        # A serve starts a fresh rally.
        self.rally_active = True
        self.can_strike = False
        self.rally_count = 0

        self.swing_active = False
        self.swing_elapsed = 0.0
        self.swing_connected = False

        self.serve_mode = serve_type
        self.serve_front_valid = False

        # Right service box.
        self.player.pos.update(2.05, 6.22)
        self.player.vel.update(0, 0)

        # Contact point near racket.
        self.ball.pos = v3(1.72, 6.05, 1.12)
        self.ball.active = True
        self.ball.front_hit = False
        self.ball.must_hit_front = True
        self.ball.floor_bounces_after_front = 0
        self.ball.has_bounced_since_feed = False
        self.ball.trail.clear()

        if serve_type == "lob":
            wall_h = 4.12
            desired_bounce_x = -2.05
            forward_speed = 9.45
            label = "LOB SERVE"
            trail_color = (185, 145, 255)
        else:
            wall_h = 2.80
            desired_bounce_x = -1.55
            forward_speed = 11.0
            label = "NORMAL SERVE"
            trail_color = (255, 220, 95)

        (
            launch_v,
            wall_x,
            wall_h,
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

        self.serve_expected_bounce = bounce_point
        self.target_x = wall_x
        self.target_height = wall_h

        self.contact_flash_pos = self.ball.pos.copy()
        self.contact_flash_timer = 0.20
        self.contact_flash_text = label

        if AUDIO_OK and SND_HIT is not None:
            SND_HIT.play()

        self.message = (
            f"{label} → front wall {wall_h:.2f} m"
        )
        self.message_timer = 1.8

    # --------------------------------------------------------
    # Swing input
    # --------------------------------------------------------
    def begin_swing(self, shot_type):
        if not self.rally_active or not self.ball.active:
            self.message = "Press ENTER to feed a ball or SPACE to serve"
            self.message_timer = 1.2
            return

        if self.swing_active or self.player.hit_cooldown > 0:
            return

        # Volley is only a volley before the return ball has bounced.
        if shot_type == "volley":
            if self.ball.front_hit and self.ball.floor_bounces_after_front > 0:
                self.message = "VOLLEY unavailable — ball already bounced"
                self.message_timer = 0.9
                return

        self.serve_mode = None
        self.pending_shot = shot_type

        # Commit to forehand/backhand when the swing begins.
        if self.ball.pos.x >= self.player.pos.x:
            self.swing_side = "FOREHAND"
        else:
            self.swing_side = "BACKHAND"

        self.swing_active = True
        self.swing_elapsed = 0.0
        self.swing_connected = False

        self.swing_min_distance = 999.0
        self.swing_height_valid_seen = False
        self.swing_side_valid_seen = False
        self.swing_geometry_before = False
        self.swing_geometry_during = False
        self.swing_geometry_after = False
        self.last_miss_reason = None

        self.player.swing_timer = SWING_TOTAL
        self.player.hit_cooldown = HIT_COOLDOWN

        labels = {
            "straight": "STRAIGHT",
            "cross": "CROSS",
            "boast": "BOAST",
            "drop": "DROP",
            "lob": "LOB",
            "volley": "VOLLEY",
        }
        self.message = f"SWING: {labels.get(shot_type, shot_type.upper())}"
        self.message_timer = 0.5

    def contact_geometry(self):
        dxy = pygame.Vector2(
            self.ball.pos.x - self.player.pos.x,
            self.ball.pos.y - self.player.pos.y
        )
        return dxy, dxy.length()

    def sample_swing_diagnostics(self):
        if not self.ball.active:
            return

        dxy, distance = self.contact_geometry()
        self.swing_min_distance = min(
            self.swing_min_distance,
            distance
        )

        height_valid = self.ball.pos.z <= MAX_HIT_HEIGHT
        if height_valid:
            self.swing_height_valid_seen = True

        side_delta = self.ball.pos.x - self.player.pos.x
        side_valid = (
            (self.swing_side == "FOREHAND" and side_delta >= -0.10)
            or
            (self.swing_side == "BACKHAND" and side_delta <= 0.10)
        )
        if side_valid:
            self.swing_side_valid_seen = True

        geometry_valid = (
            self.can_strike
            and distance <= HIT_RANGE
            and height_valid
            and side_valid
        )

        if geometry_valid:
            if self.swing_elapsed < IMPACT_START:
                self.swing_geometry_before = True
            elif self.swing_elapsed <= IMPACT_END:
                self.swing_geometry_during = True
            else:
                self.swing_geometry_after = True

    def classify_miss(self):
        if not self.can_strike:
            return "BALL NOT READY"

        if self.swing_min_distance > HIT_RANGE:
            return "TOO FAR"

        if not self.swing_height_valid_seen:
            return "TOO HIGH"

        if not self.swing_side_valid_seen:
            return "WRONG SIDE"

        # The ball was in a valid contact geometry before the live racket
        # window, then escaped: the swing was initiated too late.
        if self.swing_geometry_before and not self.swing_geometry_during:
            return "TOO LATE"

        # The ball only arrived after the live window: swing was initiated
        # too early.
        if self.swing_geometry_after and not self.swing_geometry_during:
            return "TOO EARLY"

        return "BAD SPACING / TIMING"

    def try_swing_contact(self):
        if self.swing_connected:
            return

        # The outgoing ball cannot be hit again before reaching front wall.
        if not self.can_strike:
            return

        if not (
            IMPACT_START <= self.swing_elapsed <= IMPACT_END
        ):
            return

        dxy, distance = self.contact_geometry()

        if distance > HIT_RANGE:
            return

        if self.ball.pos.z > MAX_HIT_HEIGHT:
            return

        # The ball must also be on the same side as the selected swing.
        # This makes forehand/backhand positioning meaningful.
        side_delta = self.ball.pos.x - self.player.pos.x

        if self.swing_side == "FOREHAND" and side_delta < -0.10:
            return

        if self.swing_side == "BACKHAND" and side_delta > 0.10:
            return

        # ------------------------------
        # Contact quality
        # ------------------------------
        impact_mid = 0.5 * (IMPACT_START + IMPACT_END)
        impact_half = 0.5 * (IMPACT_END - IMPACT_START)

        timing_quality = 1.0 - min(
            1.0,
            abs(self.swing_elapsed - impact_mid) / impact_half
        )

        # Prefer contact slightly away from the body rather than dead-centre.
        ideal_side = 0.52
        lateral_distance = abs(self.ball.pos.x - self.player.pos.x)
        lateral_quality = 1.0 - min(
            1.0,
            abs(lateral_distance - ideal_side) / 0.60
        )

        # Prefer the ball slightly in front of the player.
        forward_offset = self.player.pos.y - self.ball.pos.y
        forward_quality = 1.0 - min(
            1.0,
            abs(forward_offset - 0.35) / 0.75
        )

        # Best contact is around waist/chest-ish ball height.
        ideal_height = 0.95
        height_quality = 1.0 - min(
            1.0,
            abs(self.ball.pos.z - ideal_height) / 1.35
        )

        quality = clamp(
            0.42 * timing_quality
            + 0.23 * lateral_quality
            + 0.20 * forward_quality
            + 0.15 * height_quality,
            0.0,
            1.0
        )

        # Use the side committed at the start of the swing.
        contact_side = self.swing_side
        side_sign = 1.0 if contact_side == "FOREHAND" else -1.0

        # ------------------------------
        # Shot selection
        # ------------------------------
        if self.pending_shot == "straight":
            # Same channel as contact point. Better contact = tighter line.
            base_x = self.ball.pos.x
            miss_inward = side_sign * (1.0 - quality) * 0.50

            self.target_x = clamp(
                base_x - miss_inward,
                -HALF_W + 0.18,
                HALF_W - 0.18
            )
            self.target_height = 1.60 + (1.0 - quality) * 0.30
            forward_speed = 9.40 + 0.85 * quality
            label = "STRAIGHT"

            launch_v, _ = self.solve_shot_velocity(
                self.target_x,
                self.target_height,
                forward_speed
            )

        elif self.pending_shot == "cross":
            opposite = (
                -HALF_W + 0.60
                if self.ball.pos.x > 0
                else HALF_W - 0.60
            )
            self.target_x = opposite * (0.72 + 0.28 * quality)
            self.target_height = 1.82 + (1.0 - quality) * 0.34
            forward_speed = 9.65 + 0.95 * quality
            label = "CROSS"

            launch_v, _ = self.solve_shot_velocity(
                self.target_x,
                self.target_height,
                forward_speed
            )

        elif self.pending_shot == "drop":
            # Low and soft. Poor contact sends it slightly higher/deeper.
            self.target_x = clamp(
                self.ball.pos.x - side_sign * (1.0 - quality) * 0.25,
                -HALF_W + 0.25,
                HALF_W - 0.25
            )
            self.target_height = 0.62 + (1.0 - quality) * 0.28
            forward_speed = 5.20 + 0.65 * quality
            label = "DROP"

            launch_v, _ = self.solve_shot_velocity(
                self.target_x,
                self.target_height,
                forward_speed
            )

        elif self.pending_shot == "lob":
            # High front-wall contact and slower pace.
            self.target_x = clamp(
                -0.15 * self.ball.pos.x,
                -HALF_W + 0.50,
                HALF_W - 0.50
            )
            self.target_height = 3.55 + 0.35 * quality
            forward_speed = 7.15 + 0.40 * quality
            label = "LOB"

            launch_v, _ = self.solve_shot_velocity(
                self.target_x,
                self.target_height,
                forward_speed
            )

        elif self.pending_shot == "volley":
            # Flatter and faster, but only legal before a bounce.
            self.target_x = clamp(
                self.ball.pos.x - side_sign * (1.0 - quality) * 0.35,
                -HALF_W + 0.20,
                HALF_W - 0.20
            )
            self.target_height = 1.45 + (1.0 - quality) * 0.28
            forward_speed = 10.25 + 0.90 * quality
            label = "VOLLEY"

            launch_v, _ = self.solve_shot_velocity(
                self.target_x,
                self.target_height,
                forward_speed
            )

        elif self.pending_shot == "boast":
            # Boast aims first at the near side wall.
            near_wall_x = (
                HALF_W - BALL_RADIUS
                if self.ball.pos.x > 0
                else -HALF_W + BALL_RADIUS
            )
            wall_y = 2.10 + (1.0 - quality) * 0.55
            wall_z = 0.95 + (1.0 - quality) * 0.35

            y0 = self.ball.pos.y
            x0 = self.ball.pos.x
            z0 = self.ball.pos.z

            forward_speed = 8.25 + 0.70 * quality
            travel_time = max(
                0.18,
                (y0 - wall_y) / forward_speed
            )

            vx = (near_wall_x - x0) / travel_time
            vy = -forward_speed
            vz = (
                wall_z - z0
                + 0.5 * GRAVITY * travel_time * travel_time
            ) / travel_time

            launch_v = v3(vx, vy, vz)

            self.target_x = near_wall_x
            self.target_height = wall_z
            self.ball.last_wall_target = v3(
                near_wall_x,
                wall_y,
                wall_z
            )
            label = "BOAST"

        else:
            return

        # Visual contact marker uses the actual contact point BEFORE
        # the ball accelerates away.
        self.contact_flash_pos = self.ball.pos.copy()
        self.contact_flash_timer = 0.20
        self.contact_flash_text = label

        shot_colors = {
            "STRAIGHT": (90, 220, 255),
            "CROSS": (245, 120, 235),
            "BOAST": (255, 180, 75),
            "DROP": (120, 240, 145),
            "LOB": (165, 145, 255),
            "VOLLEY": (255, 105, 105),
        }
        self.ball.shot_name = label
        self.ball.trail_color = shot_colors.get(
            label,
            (170, 170, 170)
        )

        if AUDIO_OK and SND_HIT is not None:
            SND_HIT.play()

        self.ball.vel = launch_v
        self.ball.front_hit = False
        self.ball.must_hit_front = True
        self.ball.floor_bounces_after_front = 0
        self.ball.has_bounced_since_feed = False

        if self.pending_shot != "boast":
            self.ball.last_wall_target = v3(
                self.target_x,
                0.0,
                self.target_height
            )

        self.can_strike = False
        self.swing_connected = True

        self.rally_count += 1
        self.best_rally = max(
            self.best_rally,
            self.rally_count
        )

        self.last_contact_quality = quality
        self.last_contact_side = contact_side

        if quality >= 0.80:
            grade = "PERFECT"
        elif quality >= 0.55:
            grade = "GOOD"
        else:
            grade = "LATE / STRETCHED"

        self.message = (
            f"{contact_side} {label} — {grade} "
            f"({quality:.2f})"
        )
        self.message_timer = 1.2

    # --------------------------------------------------------
    # Per-frame logic
    # --------------------------------------------------------
    def update_swing(self, dt):
        if not self.swing_active:
            return

        self.swing_elapsed += dt

        # Record where the ball was throughout the entire swing so a miss
        # can be diagnosed rather than reported generically.
        self.sample_swing_diagnostics()

        # Contact is checked every frame through the live racket window.
        self.try_swing_contact()

        if self.swing_elapsed >= SWING_TOTAL:
            if not self.swing_connected:
                reason = self.classify_miss()
                self.last_miss_reason = reason
                self.message = f"MISS — {reason}"
                self.message_timer = 1.15

                if AUDIO_OK and SND_MISS is not None:
                    SND_MISS.play()

            self.swing_active = False
            self.swing_elapsed = 0.0

    def update(self, dt):
        keys = pygame.key.get_pressed()
        self.player.update(dt, keys)

        self.contact_flash_timer = max(
            0.0,
            self.contact_flash_timer - dt
        )

        self.update_swing(dt)

        events = self.ball.update(dt)

        for event, data in events:
            if event == "front":
                self.last_wall_impact = data

                if AUDIO_OK and SND_WALL is not None:
                    SND_WALL.play()

                if self.serve_mode is not None:
                    self.serve_front_valid = (
                        SERVICE_LINE_H < data < FRONT_WALL_H
                    )

                    if self.serve_front_valid:
                        self.message = (
                            f"SERVE FRONT WALL ✓ {data:.2f} m"
                        )
                    else:
                        self.end_rally("SERVE FRONT-WALL FAULT")
                        break

                    self.message_timer = 0.9
                else:
                    # The same player may now return the ball.
                    self.can_strike = True
                    self.message = (
                        f"FRONT WALL ✓ {data:.2f} m — GET READY"
                    )
                    self.message_timer = 0.8

            elif event == "fault":
                self.end_rally(data)
                break

            elif event == "bounce":
                if data == 1:
                    if self.serve_mode is not None:
                        # Serving from right box: first bounce must be in
                        # the opposite LEFT rear quarter.
                        legal_quarter = (
                            self.ball.pos.x < 0.0
                            and self.ball.pos.y > SHORT_LINE_Y
                        )

                        if self.serve_front_valid and legal_quarter:
                            self.message = (
                                f"LEGAL {self.serve_mode.upper()} SERVE ✓  "
                                f"bounce x={self.ball.pos.x:+.2f}, "
                                f"y={self.ball.pos.y:.2f}"
                            )
                            self.message_timer = 1.8

                            # After serve has landed legally, continue solo rally.
                            self.serve_mode = None
                            self.can_strike = True
                        else:
                            self.end_rally("SERVE LANDING FAULT")
                            break
                    else:
                        self.message = (
                            "ONE BOUNCE — still playable"
                        )
                        self.message_timer = 0.8

                elif data >= 2:
                    self.end_rally("DOUBLE BOUNCE")
                    break

            elif event == "back":
                # Back-wall rebounds remain live.
                self.message = "BACK WALL — still live"
                self.message_timer = 0.5

        if 0 < self.message_timer < 900:
            self.message_timer -= dt

    # --------------------------------------------------------
    # Input
    # --------------------------------------------------------
    def handle_event(self, event):
        if event.type != pygame.KEYDOWN:
            return

        # ----------------------------------------------------
        # Unified P1 controls across Solo / VS AI / Local 2P
        # ----------------------------------------------------
        # Space = serve in every mode.
        if event.key == pygame.K_SPACE:
            if event.mod & pygame.KMOD_SHIFT:
                self.start_serve("lob")
            else:
                self.start_serve("normal")

        # Solo-only convenience: Enter feeds a practice ball.
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.start_rally()

        elif event.key == pygame.K_f:
            if event.mod & pygame.KMOD_SHIFT:
                self.begin_swing("cross")
            else:
                self.begin_swing("straight")

        elif event.key == pygame.K_g:
            self.begin_swing("boast")

        elif event.key == pygame.K_r:
            self.begin_swing("drop")

        elif event.key == pygame.K_t:
            self.begin_swing("lob")

        elif event.key == pygame.K_v:
            self.begin_swing("volley")

        # Reset uses the same non-shot keys as the match modes.
        elif event.key in (
            pygame.K_BACKSPACE,
            pygame.K_DELETE,
            pygame.K_F12,
        ):
            best = self.best_rally
            self.__init__()
            self.best_rally = best

    # --------------------------------------------------------
    # Drawing
    # --------------------------------------------------------
    def draw_target(self):
        if not self.ball.active:
            return

        target = camera.project(
            self.ball.last_wall_target
        )
        if not target:
            return

        c = (90, 220, 130)
        x, y = int(target[0].x), int(target[0].y)

        pygame.draw.circle(
            screen, c, (x, y), 11, 2
        )
        pygame.draw.line(
            screen, c,
            (x - 15, y), (x + 15, y), 2
        )
        pygame.draw.line(
            screen, c,
            (x, y - 15), (x, y + 15), 2
        )

    def draw_swing_meter(self):
        if not self.swing_active:
            return

        x0 = 25
        y0 = 214
        w = 310
        h = 17

        pygame.draw.rect(
            screen,
            (60, 65, 72),
            pygame.Rect(x0, y0, w, h),
            0
        )

        # Live impact window
        live_x0 = x0 + int(
            w * IMPACT_START / SWING_TOTAL
        )
        live_x1 = x0 + int(
            w * IMPACT_END / SWING_TOTAL
        )
        pygame.draw.rect(
            screen,
            (95, 130, 100),
            pygame.Rect(
                live_x0,
                y0,
                max(1, live_x1 - live_x0),
                h
            ),
            0
        )

        cursor_x = x0 + int(
            w * clamp(
                self.swing_elapsed / SWING_TOTAL,
                0.0,
                1.0
            )
        )
        pygame.draw.line(
            screen,
            (245, 245, 245),
            (cursor_x, y0 - 4),
            (cursor_x, y0 + h + 4),
            3
        )

        label = SMALL.render(
            "swing timing",
            True,
            (195, 200, 205)
        )
        screen.blit(label, (x0, y0 - 24))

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

        pygame.draw.circle(screen, c, (x, y), 14, 3)
        pygame.draw.line(screen, c, (x - 18, y), (x + 18, y), 2)
        pygame.draw.line(screen, c, (x, y - 18), (x, y + 18), 2)

        tag = SMALL.render(
            "SERVE 1st BOUNCE",
            True,
            c
        )
        screen.blit(
            tag,
            (x - tag.get_width() // 2, y + 20)
        )

    def draw_contact_flash(self):
        if (
            self.contact_flash_timer <= 0.0
            or self.contact_flash_pos is None
        ):
            return

        q = camera.project(self.contact_flash_pos)
        if not q:
            return

        life = clamp(
            self.contact_flash_timer / 0.20,
            0.0,
            1.0
        )
        radius = int(10 + 20 * life)

        x = int(q[0].x)
        y = int(q[0].y)

        pygame.draw.circle(
            screen,
            (255, 245, 175),
            (x, y),
            radius,
            3
        )
        pygame.draw.line(
            screen,
            (255, 245, 175),
            (x - radius, y),
            (x + radius, y),
            2
        )
        pygame.draw.line(
            screen,
            (255, 245, 175),
            (x, y - radius),
            (x, y + radius),
            2
        )

        tag = SMALL.render(
            f"CONTACT: {self.contact_flash_text}",
            True,
            (255, 245, 175)
        )
        screen.blit(
            tag,
            (x - tag.get_width() // 2, y - radius - 26)
        )

    def draw_ui(self):
        board_w, board_h = 500, 92
        board_x, board_y = WIDTH // 2 - board_w // 2, 12
        board = pygame.Surface((board_w, board_h), pygame.SRCALPHA)
        pygame.draw.rect(board, (15,19,26,232), board.get_rect(), border_radius=16)
        pygame.draw.rect(board, (55,65,78,255), board.get_rect(), 2, border_radius=16)
        pygame.draw.rect(board, (34,101,188,235), pygame.Rect(0,0,132,board_h), border_radius=16)
        title = FONT.render(tr("solo_rally"), True, (245,248,255))
        board.blit(title, (18,16))
        rally = ui_font(30, True).render(f"{tr('rally')} {self.rally_count}", True, (255,255,255))
        best = SMALL.render(f"{tr('best')} {self.best_rally}", True, (215,221,228))
        board.blit(rally, (170,12)); board.blit(best, (173,52))
        side_name = tr("backhand") if self.swing_side == "BACKHAND" else tr("forehand")
        side = SMALL.render(f"{tr('next_swing')}: {side_name}", True, (215,221,228))
        board.blit(side, (315,55))
        screen.blit(board, (board_x,board_y))

        controls = TINY.render(tr("solo_keys") + "   •   " + tr("pause_hint"), True, (235,238,242))
        bg = pygame.Surface((controls.get_width()+22,28), pygame.SRCALPHA)
        pygame.draw.rect(bg,(10,14,20,180),bg.get_rect(),border_radius=10); bg.blit(controls,(11,5))
        screen.blit(bg,(WIDTH-bg.get_width()-14,14))

        if self.ball.active:
            status = tr("ready_to_hit") if self.can_strike else tr("ball_outgoing")
            if self.ball.front_hit:
                status += f"  •  {tr('bounces')} {self.ball.floor_bounces_after_front}/1"
            st=SMALL.render(status,True,(225,229,234))
            sbg=pygame.Surface((st.get_width()+20,32),pygame.SRCALPHA)
            pygame.draw.rect(sbg,(11,15,20,190),sbg.get_rect(),border_radius=10); sbg.blit(st,(10,5))
            screen.blit(sbg,(18,122))

        self.draw_swing_meter()
        if self.last_contact_quality is not None:
            info=f"{tr('last_contact')}: {tr('quality')}={self.last_contact_quality:.2f}"
            if self.last_wall_impact is not None:
                info += f"  •  {tr('wall')}={self.last_wall_impact:.2f}m"
            screen.blit(TINY.render(info,True,(205,213,220)),(20,164))
        if self.last_miss_reason is not None:
            info=f"{tr('last_miss')}: {localize_message(self.last_miss_reason)}"
            screen.blit(TINY.render(info,True,(255,188,174)),(20,187))

        msg=ui_font(21,True).render(localize_message(self.message),True,(248,249,252))
        bar_w=min(WIDTH-60,msg.get_width()+48); bar_h=46; bx=WIDTH//2-bar_w//2; by=HEIGHT-68
        status=pygame.Surface((bar_w,bar_h),pygame.SRCALPHA)
        pygame.draw.rect(status,(12,16,22,220),status.get_rect(),border_radius=14)
        pygame.draw.rect(status,(80,90,105,220),status.get_rect(),1,border_radius=14)
        status.blit(msg,(bar_w//2-msg.get_width()//2,bar_h//2-msg.get_height()//2))
        screen.blit(status,(bx,by))

    def draw(self):
        draw_court()
        self.draw_target()
        self.player.draw(
            swing_active=self.swing_active,
            swing_elapsed=self.swing_elapsed,
            swing_side=self.swing_side
        )

        if self.ball.active:
            self.ball.draw()

        self.draw_serve_bounce_target()
        self.draw_contact_flash()
        self.draw_ui()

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
