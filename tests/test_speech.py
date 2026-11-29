"""음성 인식 중 마이크·인터넷 없이 확인할 수 있는 부분 테스트."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import queue  # noqa: E402
import threading  # noqa: E402

import io  # noqa: E402
from contextlib import redirect_stdout  # noqa: E402

from speech import (BLOCK, QUIT_WORD, SAMPLE_RATE, KeywordListener, VoiceDetector,  # noqa: E402
                    amplify, find_keyword, speech_level)

WORDS = ["확인", "버블", "거품"]


def blocks(level, count):
    """level 크기의 소리 블록 count 개 (사인파)"""
    t = np.arange(BLOCK)
    wave = (np.sin(t / 5) * level * np.sqrt(2)).astype(np.int16)
    return [wave.copy() for _ in range(count)]


def run(detector, sound):
    return [seg for seg in map(detector.feed, sound) if seg is not None]


class FindKeywordTest(unittest.TestCase):
    def test_finds_word(self):
        self.assertEqual(find_keyword("확인", WORDS), "확인")
        self.assertEqual(find_keyword("네 확인했어요", WORDS), "확인")
        self.assertEqual(find_keyword("버블 정렬", WORDS), "버블")
        self.assertEqual(find_keyword("Bubble sort", WORDS + ["bubble"]), "bubble")
        self.assertEqual(find_keyword("1번이요", WORDS + ["1번"]), "1번")

    def test_other_speech_is_ignored(self):
        self.assertIsNone(find_keyword("안녕하세요 선생님", WORDS))
        self.assertIsNone(find_keyword("", WORDS))


class VoiceDetectorTest(unittest.TestCase):
    def test_cuts_one_phrase(self):
        sound = blocks(100, 15) + blocks(3000, 8) + blocks(100, 10)
        segments = run(VoiceDetector(), sound)
        self.assertEqual(len(segments), 1)
        # 말 직전 0.3초 + 말 0.8초 + 끝난 뒤 조용한 0.6초
        self.assertEqual(len(segments[0]), (3 + 8 + 6) * BLOCK * 2)

    def test_quiet_room_gives_nothing(self):
        self.assertEqual(run(VoiceDetector(), blocks(100, 60)), [])

    def test_short_click_is_ignored(self):
        sound = blocks(100, 10) + blocks(3000, 1) + blocks(100, 10)
        self.assertEqual(run(VoiceDetector(), sound), [])

    def test_long_sound_is_cut_then_treated_as_noise(self):
        """끝없이 이어지는 큰 소리는 늦어도 5초에서 자르고, 그 뒤로는 소음(선풍기 등)으로 본다."""
        sound = blocks(100, 10) + blocks(3000, 120)
        segments = run(VoiceDetector(), sound)
        self.assertEqual(len(segments), 1)
        self.assertLessEqual(len(segments[0]), 50 * BLOCK * 2)

    def test_two_phrases(self):
        sound = blocks(100, 10) + (blocks(3000, 5) + blocks(100, 8)) * 2
        self.assertEqual(len(run(VoiceDetector(), sound)), 2)

    def test_quiet_laptop_mic(self):
        """노트북 내장 마이크처럼 말소리가 작게(150) 들어와도 소음(30)보다 크면 잡는다."""
        sound = blocks(30, 10) + blocks(150, 6) + blocks(30, 10)
        self.assertEqual(len(run(VoiceDetector(), sound)), 1)

    def test_speaking_right_at_start(self):
        """마이크가 켜지자마자 말해도 소음 기준이 올라가 버리지 않아서 다음 말은 잡는다."""
        sound = blocks(3000, 8) + blocks(100, 10) + blocks(3000, 6) + blocks(100, 10)
        self.assertEqual(len(run(VoiceDetector(), sound)), 1)


def tone(freq, level, count):
    """freq Hz 사인파 소리 블록 count 개"""
    t = np.arange(BLOCK) / SAMPLE_RATE
    wave = (np.sin(2 * np.pi * freq * t) * level * np.sqrt(2)).astype(np.int16)
    return [wave.copy() for _ in range(count)]


class NotSpeechTest(unittest.TestCase):
    def test_level_counts_only_the_speech_band(self):
        self.assertAlmostEqual(speech_level(tone(1000, 3000, 1)[0]), 3000, delta=60)
        self.assertLess(speech_level(tone(60, 3000, 1)[0]), 100)      # 웅 하는 팬·전기 소리
        self.assertLess(speech_level(tone(6000, 3000, 1)[0]), 100)    # 쉭 하는 잡음

    def test_loud_hum_or_hiss_is_not_speech(self):
        for freq in (60, 6000):
            sound = tone(freq, 30, 10) + tone(freq, 3000, 8) + tone(freq, 30, 10)
            self.assertEqual(run(VoiceDetector(), sound), [], freq)

    def test_voice_pitch_is_still_speech(self):
        sound = tone(1000, 30, 10) + tone(1000, 3000, 8) + tone(1000, 30, 10)
        self.assertEqual(len(run(VoiceDetector(), sound)), 1)

    def test_very_short_sound_is_ignored(self):
        sound = blocks(100, 10) + blocks(3000, 2) + blocks(100, 10)   # 0.2초 (책상 탁)
        self.assertEqual(run(VoiceDetector(), sound), [])


class NotUnderstoodLogTest(unittest.TestCase):
    def test_reported_once_with_a_count(self):
        listener = KeywordListener([], queue.Queue(), threading.Event())
        out = io.StringIO()
        with redirect_stdout(out):
            for _ in range(5):
                listener._recognize(FakeRecognizer(""), FakeSR, b"")
        lines = [line for line in out.getvalue().splitlines() if "건너뛰었어요" in line]
        self.assertEqual(lines, ["[음성] 말이 아니거나 알아듣지 못한 소리 1번을 건너뛰었어요."])
        self.assertEqual(listener.unheard, 4)


class SensitivityTest(unittest.TestCase):
    QUIET_VOICE = blocks(30, 10) + blocks(70, 6) + blocks(30, 10)       # 소음 30, 작은 목소리 70
    WHISPER = blocks(30, 10) + blocks(55, 6) + blocks(30, 10)           # 소음 30, 속삭임 55

    def detector(self, level):
        listener = KeywordListener([], queue.Queue(), threading.Event(), sensitivity=level)
        return listener.detector

    def test_default_catches_a_quiet_voice(self):
        self.assertEqual(len(run(self.detector(2), self.QUIET_VOICE)), 1)

    def test_low_sensitivity_ignores_it(self):
        self.assertEqual(run(self.detector(1), self.QUIET_VOICE), [])

    def test_high_sensitivity_catches_a_whisper(self):
        self.assertEqual(run(self.detector(2), self.WHISPER), [])
        self.assertEqual(len(run(self.detector(3), self.WHISPER)), 1)

    def test_high_sensitivity_still_ignores_steady_noise(self):
        self.assertEqual(run(self.detector(3), blocks(30, 60)), [])


class AmplifyTest(unittest.TestCase):
    def test_quiet_speech_is_made_louder(self):
        quiet = np.array([0, 1000, -2000, 500], dtype=np.int16)
        self.assertEqual(int(np.max(np.abs(amplify(quiet)))), 20000)

    def test_loud_speech_is_unchanged(self):
        loud = np.array([0, 30000, -25000], dtype=np.int16)
        self.assertTrue(np.array_equal(amplify(loud), loud))

    def test_gain_is_limited(self):
        tiny = np.array([0, 10, -10], dtype=np.int16)
        self.assertEqual(int(np.max(np.abs(amplify(tiny)))), 200)


class FakeSR:
    """speech_recognition 대신: 구글이 text 를 받아 적었다고 치는 가짜"""
    class UnknownValueError(Exception):
        pass

    class RequestError(Exception):
        pass

    @staticmethod
    def AudioData(*args):
        return args


class FakeRecognizer:
    def __init__(self, text):
        self.text = text

    def recognize_google(self, audio, language, show_all):
        return {"alternative": [{"transcript": self.text}]}


class QuitWordTest(unittest.TestCase):
    def listener(self):
        return KeywordListener(["확인", "버블"], queue.Queue(), threading.Event())

    def test_saying_quit_stops_the_program(self):
        listener = self.listener()
        listener._recognize(FakeRecognizer("이제 종료"), FakeSR, b"")
        self.assertTrue(listener.stop_event.is_set())
        self.assertTrue(listener.triggers.empty())

    def test_other_words_still_go_to_the_checker(self):
        listener = self.listener()
        listener._recognize(FakeRecognizer("확인"), FakeSR, b"")
        self.assertFalse(listener.stop_event.is_set())
        self.assertEqual(listener.triggers.get_nowait(), ("word", "확인"))

    def test_quit_word_is_always_listened_for(self):
        self.assertIn(QUIT_WORD, self.listener().words)


if __name__ == "__main__":
    unittest.main()
