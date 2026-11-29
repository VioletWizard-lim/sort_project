"""카메라 창 크기·위치 계산 테스트 (카메라, 화면 없이)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from camera import window_rect  # noqa: E402


class WindowRectTest(unittest.TestCase):
    def test_quarter_of_a_full_hd_screen_in_the_middle(self):
        # 1920x1080 화면의 가로·세로 절반(960x540) 안에 4:3 영상 -> 720x540, 정중앙
        self.assertEqual(window_rect((1920, 1080), (640, 480), 0.5), (600, 270, 720, 540))

    def test_keeps_the_frame_ratio_on_a_tall_screen(self):
        x, y, width, height = window_rect((1080, 1920), (640, 480), 0.5)
        self.assertEqual((width, height), (540, 405))
        self.assertEqual((x, y), ((1080 - 540) // 2, (1920 - 405) // 2))

    def test_widescreen_camera(self):
        self.assertEqual(window_rect((1920, 1080), (1280, 720), 0.5), (480, 270, 960, 540))

    def test_bigger_fraction(self):
        self.assertEqual(window_rect((1920, 1080), (640, 480), 0.8)[2:], (1152, 864))


if __name__ == "__main__":
    unittest.main()
