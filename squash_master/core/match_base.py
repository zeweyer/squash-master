"""Shared match logic for VS AI and Local 2P.

The two match modes use the same scoring, serve, shot, collision and referee
systems. Only input/control policy and HUD details remain mode-specific.
"""
import math
import pygame

from squash_master.core.runtime import *
from squash_master.core.rules import is_game_won, next_server_and_side
from squash_master.ui.shared import tr, ui_font, localize_message, get_language


class MatchGameBase:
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

        self.server, self.serve_side = next_server_and_side(
            scorer,
            old_server,
            self.serve_side,
        )

        self.rally_active = False
        self.waiting_for_serve = True
        self.expected_hitter = None
        self.last_hitter = None
        self.serve_mode = None

        self.ball.active = False

        for p in self.players:
            p.reset_swing()

        # Standard PAR scoring: first to 11, win by 2.
        if is_game_won(self.scores[0], self.scores[1]):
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
