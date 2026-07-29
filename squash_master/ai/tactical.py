"""Rule-based squash opponent used by VS AI mode."""
import random
import pygame

from squash_master.core.runtime import *
from squash_master.ui.shared import tr


class TacticalAIMixin:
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
