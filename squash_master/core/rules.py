"""Pure squash rules helpers.

These functions intentionally avoid Pygame so they can be unit tested without
opening a display.
"""


def is_game_won(score_a: int, score_b: int, target: int = 11) -> bool:
    """PAR scoring: reach target and lead by at least two points."""
    return max(score_a, score_b) >= target and abs(score_a - score_b) >= 2


def next_server_and_side(
    scorer: int,
    old_server: int,
    old_side: int,
) -> tuple[int, int]:
    """Return (server, service_side) after a rally.

    If the server wins, they retain serve and alternate boxes.
    If the receiver wins, they become server and begin from the right box.
    """
    if scorer == old_server:
        return old_server, -old_side
    return scorer, 1


def valid_serve_front_height(
    height: float,
    service_line_height: float = 1.78,
    front_wall_height: float = 4.57,
) -> bool:
    return service_line_height <= height <= front_wall_height


def valid_opposite_rear_quarter(
    bounce_x: float,
    bounce_y: float,
    service_side: int,
    short_line_y: float = 5.44,
) -> bool:
    """Check the first-bounce service quarter.

    service_side = +1 means the server served from the right-hand box, so the
    legal first bounce is in the opposite (negative-x) rear quarter.
    """
    if bounce_y < short_line_y:
        return False
    return bounce_x * service_side < 0
