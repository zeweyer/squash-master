"""Shared gameplay constants for Squash Master.

Keeping dimensions and physics parameters in one module prevents Solo,
VS AI, and Local 2P from silently drifting apart.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class CourtConfig:
    width: float = 6.40
    length: float = 9.75
    front_wall_height: float = 4.57
    tin_height: float = 0.48
    service_line_height: float = 1.78
    short_line_y: float = 5.44
    service_box_size: float = 1.60


@dataclass(frozen=True)
class PhysicsConfig:
    gravity: float = 9.81
    ball_radius: float = 0.055
    side_wall_restitution: float = 0.82
    front_wall_restitution: float = 0.77
    back_wall_restitution: float = 0.72
    floor_restitution: float = 0.57
    air_drag: float = 0.0
    shot_forward_speed: float = 9.0


@dataclass(frozen=True)
class PlayerConfig:
    speed: float = 4.3
    height: float = 1.78
    radius: float = 0.34
    hit_range: float = 1.16
    max_hit_height: float = 2.35
    hit_cooldown: float = 0.28
    swing_total: float = 0.30
    impact_start: float = 0.085
    impact_end: float = 0.190


@dataclass(frozen=True)
class RefereeConfig:
    interference_playable_range: float = 1.70
    swing_stroke_radius: float = 0.62
    swing_let_radius: float = 1.02
    access_corridor_radius: float = 0.52
    front_wall_block_radius: float = 0.46


COURT = CourtConfig()
PHYSICS = PhysicsConfig()
PLAYER = PlayerConfig()
REFEREE = RefereeConfig()

WIDTH, HEIGHT, FPS = 1100, 800, 60

COURT_W = COURT.width
COURT_L = COURT.length
FRONT_WALL_H = COURT.front_wall_height
TIN_H = COURT.tin_height
SERVICE_LINE_H = COURT.service_line_height
SHORT_LINE_Y = COURT.short_line_y
SERVICE_BOX_SIZE = COURT.service_box_size
HALF_W = COURT_W / 2.0

PLAYER_SPEED = PLAYER.speed
PLAYER_HEIGHT = PLAYER.height
PLAYER_RADIUS = PLAYER.radius
HIT_RANGE = PLAYER.hit_range
MAX_HIT_HEIGHT = PLAYER.max_hit_height
HIT_COOLDOWN = PLAYER.hit_cooldown
SWING_TOTAL = PLAYER.swing_total
IMPACT_START = PLAYER.impact_start
IMPACT_END = PLAYER.impact_end

BALL_RADIUS = PHYSICS.ball_radius
GRAVITY = PHYSICS.gravity
SHOT_FORWARD_SPEED = PHYSICS.shot_forward_speed
SIDE_WALL_RESTITUTION = PHYSICS.side_wall_restitution
FRONT_WALL_RESTITUTION = PHYSICS.front_wall_restitution
BACK_WALL_RESTITUTION = PHYSICS.back_wall_restitution
FLOOR_RESTITUTION = PHYSICS.floor_restitution
AIR_DRAG = PHYSICS.air_drag

INTERFERENCE_PLAYABLE_RANGE = REFEREE.interference_playable_range
SWING_STROKE_RADIUS = REFEREE.swing_stroke_radius
SWING_LET_RADIUS = REFEREE.swing_let_radius
ACCESS_CORRIDOR_RADIUS = REFEREE.access_corridor_radius
FRONT_WALL_BLOCK_RADIUS = REFEREE.front_wall_block_radius
