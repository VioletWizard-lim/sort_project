"""설정 저장·불러오기와 명령창 옵션 덮어쓰기 테스트 (설정 창은 띄우지 않는다)."""
import argparse
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import settings  # noqa: E402


class LoadSaveTest(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "settings.json")

    def test_defaults_when_there_is_no_file(self):
        self.assertEqual(settings.load(self.path), settings.DEFAULTS)

    def test_saved_values_come_back(self):
        saved = dict(settings.DEFAULTS, sort="insertion", port="COM4", hints=False, window_size=0.7)
        settings.save(saved, self.path)
        self.assertEqual(settings.load(self.path), saved)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["sort"], "insertion")

    def test_broken_or_unknown_entries_are_ignored(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{broken")
        self.assertEqual(settings.load(self.path), settings.DEFAULTS)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"cards": 6, "something_old": 1}, f)
        loaded = settings.load(self.path)
        self.assertEqual(loaded["cards"], 6)
        self.assertNotIn("something_old", loaded)


class SummaryTest(unittest.TestCase):
    def test_summary_lines(self):
        from sorts import SORTS
        text = settings.summary(dict(settings.DEFAULTS, sort="selection", port="ble", hints=False), SORTS)
        self.assertEqual(text, "정렬: 선택 정렬 · 카드 8장 · 카메라 0\n보드: 블루투스만 · 마이크: 보통 · 힌트: 꺼짐")
        self.assertIn("보드: COM4", settings.summary(dict(settings.DEFAULTS, port="COM4"), SORTS))


class ChooseSettingsTest(unittest.TestCase):
    def args(self, **given):
        values = dict(sort=None, camera=None, port=None, board_name=None, cards=None, window_size=None,
                      mic_sensitivity=None, no_hints=False, no_settings_window=True)
        values.update(given)
        return argparse.Namespace(**values)

    def choose(self, saved, args):
        import main
        with mock.patch.object(settings, "load", return_value=dict(settings.DEFAULTS, **saved)):
            return main.choose_settings(args)

    def test_saved_settings_are_used(self):
        config = self.choose({"port": "ble", "mic_sensitivity": 3}, self.args())
        self.assertEqual((config["port"], config["mic_sensitivity"]), ("ble", 3))

    def test_command_line_options_win(self):
        config = self.choose({"port": "ble", "hints": True}, self.args(port="none", no_hints=True, cards=5))
        self.assertEqual((config["port"], config["hints"], config["cards"]), ("none", False, 5))

    def test_launcher_result_is_used_and_quit_stops(self):
        import main
        chosen = dict(settings.DEFAULTS, sort="bubble")
        with mock.patch.object(settings, "load", return_value=dict(settings.DEFAULTS)), \
                mock.patch.object(settings, "launcher", return_value=chosen):
            self.assertEqual(main.choose_settings(self.args(no_settings_window=False)), chosen)
        with mock.patch.object(settings, "load", return_value=dict(settings.DEFAULTS)), \
                mock.patch.object(settings, "launcher", return_value=None):
            self.assertIsNone(main.choose_settings(self.args(no_settings_window=False)))

    def test_starts_with_saved_settings_when_the_window_cannot_open(self):
        import main
        with mock.patch.object(settings, "load", return_value=dict(settings.DEFAULTS, cards=6)), \
                mock.patch.object(settings, "launcher", side_effect=ImportError("no tkinter")):
            self.assertEqual(main.choose_settings(self.args(no_settings_window=False))["cards"], 6)


if __name__ == "__main__":
    unittest.main()
