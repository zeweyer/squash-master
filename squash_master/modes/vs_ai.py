"""Squash Master — vs_ai mode."""
import math
import random

import pygame


from squash_master.core.runtime import *
from squash_master.core.match_base import MatchGameBase
from squash_master.ui.shared import tr, ui_font, localize_message, pause_menu, get_language
from squash_master.ai.tactical import TacticalAIMixin


class Game(TacticalAIMixin, MatchGameBase):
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
