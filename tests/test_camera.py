"""카메라 창 크기·위치 계산 테스트 (카메라, 화면 없이)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

import camera  # noqa: E402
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


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


class HighlightDrawTest(unittest.TestCase):
    def view(self):
        v = camera.CameraView.__new__(camera.CameraView)
        v._boxes = [(box(100, 200, 140, 240), "75", 1.0), (box(200, 200, 240, 240), "2", 1.0),
                    (box(300, 200, 340, 240), "99", 1.0)]
        v._focus, v._area = [], []
        return v

    def test_focus_card_gets_a_yellow_box(self):
        v = self.view()
        v.highlight([2], [])
        image = np.zeros((480, 640, 3), np.uint8)
        v._draw_highlight(image)
        self.assertEqual(tuple(image[220, 192]), (0, 220, 255))   # '2' 상자 왼쪽 테두리
        self.assertEqual(tuple(image[220, 92]), (0, 0, 0))        # '75' 에는 표시 없음

    def test_area_gets_one_border_around_the_cards(self):
        v = self.view()
        v.highlight([], [75, 2, 99])
        image = np.zeros((480, 640, 3), np.uint8)
        v._draw_highlight(image)
        self.assertEqual(tuple(image[220, 86]), (255, 200, 80))   # 75 왼쪽 바깥
        self.assertEqual(tuple(image[220, 354]), (255, 200, 80))  # 99 오른쪽 바깥

    def test_nothing_drawn_for_cards_not_seen(self):
        v = self.view()
        v.highlight([5], [7])
        image = np.zeros((480, 640, 3), np.uint8)
        v._draw_highlight(image)
        self.assertFalse(image.any())


if __name__ == "__main__":
    unittest.main()
