import unittest

from squash_master.core.rules import (
    is_game_won,
    next_server_and_side,
    valid_opposite_rear_quarter,
    valid_serve_front_height,
)


class RulesTests(unittest.TestCase):
    def test_par11_requires_two_point_margin(self):
        self.assertFalse(is_game_won(11, 10))
        self.assertTrue(is_game_won(12, 10))
        self.assertTrue(is_game_won(15, 13))

    def test_server_retains_and_alternates_box(self):
        self.assertEqual(next_server_and_side(0, 0, 1), (0, -1))

    def test_receiver_becomes_server(self):
        self.assertEqual(next_server_and_side(1, 0, -1), (1, 1))

    def test_serve_front_height(self):
        self.assertTrue(valid_serve_front_height(2.8))
        self.assertFalse(valid_serve_front_height(1.2))
        self.assertFalse(valid_serve_front_height(4.8))

    def test_serve_lands_in_opposite_rear_quarter(self):
        self.assertTrue(valid_opposite_rear_quarter(-1.5, 7.0, 1))
        self.assertFalse(valid_opposite_rear_quarter(1.5, 7.0, 1))
        self.assertFalse(valid_opposite_rear_quarter(-1.5, 4.0, 1))


if __name__ == "__main__":
    unittest.main()
