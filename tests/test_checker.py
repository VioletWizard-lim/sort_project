"""카메라와 아두이노 없이 정렬 확인 로직을 테스트한다.

    python -m unittest discover tests
"""
import os
import queue
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checker import BLUE, RED, SortChecker, Stopped, parse_card  # noqa: E402
from sorts import SORTS, apply, bubble_sort, insertion_sort, selection_sort  # noqa: E402


class FakeView:
    def __init__(self):
        self.messages = []

    def say(self, message):
        if message:
            self.messages.append(message)

    def read_text(self, expected=None):
        return []

    def highlight(self, focus, area):
        self.focus, self.area = list(focus), list(area)


class FakeBoard:
    def __init__(self):
        self.leds = []
        self.lcd_lines = ["", ""]

    def rgb(self, color):
        self.leds.append(tuple(color))

    def lcd(self, row0="", row1=""):
        self.lcd_lines = [row0, row1]


def make_checker(cards, sort="bubble"):
    checker = SortChecker(FakeView(), FakeBoard(), queue.Queue(), threading.Event(),
                          SORTS, sort=sort, num_cards=len(cards))
    checker._sleep = lambda secs: None
    checker.celebrate = lambda: setattr(checker, "done", True)  # 무지개 반복 대신
    checker.start(cards)
    return checker


class ParseCardTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_card("1 2"), 12)
        self.assertEqual(parse_card("7"), 7)
        self.assertIsNone(parse_card("가"))
        self.assertIsNone(parse_card(""))


class SortsTest(unittest.TestCase):
    CASES = [[5, 2, 8, 1, 7, 3, 6, 4], [1, 2, 3, 4], [4, 3, 2, 1], [2, 2, 1], [1]]

    def test_steps_sort_the_cards(self):
        for name, method in SORTS.items():
            for cards in self.CASES:
                arr = list(cards)
                for step in method.make_steps(cards):
                    arr = apply(arr, step)
                self.assertEqual(arr, sorted(cards), f"{name} {cards}")

    def test_bubble_stops_after_pass_without_swap(self):
        self.assertEqual(len(bubble_sort([1, 2, 3, 4])), 3)
        self.assertEqual(len(bubble_sort([2, 1, 3, 4])), 3 + 2)


class ReadCardsTest(unittest.TestCase):
    def test_sorted_by_x_and_filtered(self):
        checker = make_checker([3, 1, 2])
        checker.view.read_text = lambda expected: [("2", 300), ("9", 50), ("3", 10), ("1", 200), ("abc", 5)]
        self.assertEqual(checker.read_cards(), [3, 1, 2])


class CheckTest(unittest.TestCase):
    def test_correct_swap(self):
        checker = make_checker([3, 1, 2])
        checker.check([1, 3, 2])
        self.assertEqual(checker.prev, [1, 3, 2])
        self.assertEqual(checker.index, 1)
        self.assertIn(BLUE, checker.board.leds)

    def test_swap_not_needed(self):
        checker = make_checker([1, 3, 2])
        checker.check([3, 1, 2])
        self.assertEqual(checker.wrongs, 1)
        self.assertEqual(checker.index, 0)
        self.assertIn(RED, checker.board.leds)

    def test_pass_without_swap(self):
        checker = make_checker([1, 3, 2])
        checker.check([1, 3, 2])
        self.assertEqual(checker.index, 1)
        self.assertEqual(checker.wrongs, 0)

    def test_should_have_swapped(self):
        checker = make_checker([3, 1, 2])
        checker.check([3, 1, 2])
        self.assertEqual(checker.wrongs, 1)
        self.assertEqual(checker.board.lcd_lines, ["Pos 1 <-> 2", "3 ? 1"])

    def test_other_cards_moved(self):
        checker = make_checker([3, 1, 2, 4])
        checker.check([1, 3, 4, 2])
        self.assertEqual(checker.wrongs, 1)
        self.assertEqual(checker.prev, [3, 1, 2, 4])

    def test_missing_card(self):
        checker = make_checker([3, 1, 2])
        checker.check([3, 1])
        self.assertEqual(checker.index, 0)
        self.assertEqual(checker.view.messages, ["카드가 제대로 안보여요!"])

    def test_student_follows_every_sort(self):
        for name in SORTS:
            cards = [5, 2, 8, 1, 7, 3, 6, 4]
            checker = make_checker(cards, name)
            arr = list(cards)
            while not checker.done:
                arr = apply(arr, checker.step)
                checker.check(list(arr))
            self.assertEqual(arr, sorted(cards), name)
            self.assertEqual(checker.wrongs, 0, name)

    def test_pass_end_message(self):
        checker = make_checker([2, 1, 3])
        checker.check([1, 2, 3])
        checker.check([1, 2, 3])
        self.assertIn("한바퀴 끝! 처음으로!!", checker.view.messages)
        self.assertEqual(checker.board.lcd_lines[0], "Pos 1 <-> 2")


class SelectionSortTest(unittest.TestCase):
    def test_steps(self):
        steps = selection_sort([5, 2, 8, 1])
        self.assertEqual([(s.a, s.b, s.swap) for s in steps], [(0, 3, True), (1, 1, False), (2, 3, True)])

    def test_lcd_does_not_reveal_where_the_smallest_card_is(self):
        checker = make_checker([5, 2, 8, 1], "selection")
        self.assertEqual(checker.board.lcd_lines, ["Select pos 1", "min of 1-4"])

    def test_correct_swap_then_already_in_place(self):
        checker = make_checker([5, 2, 8, 1], "selection")
        checker.check([1, 2, 8, 5])
        self.assertIn("1번째 자리 완성!", checker.view.messages)
        self.assertEqual(checker.board.lcd_lines, ["Select pos 2", "min of 2-4"])
        checker.check([1, 2, 8, 5])  # 2 는 이미 제자리
        self.assertIn("통과! 안 바꿔도 돼요!", checker.view.messages)
        self.assertEqual(checker.wrongs, 0)

    def test_left_alone_when_a_smaller_card_exists(self):
        checker = make_checker([5, 2, 8, 1], "selection")
        checker.check([5, 2, 8, 1])
        self.assertIn("더 작은 카드가 있어요!", checker.view.messages)
        self.assertEqual(checker.wrongs, 1)

    def test_swapped_with_a_card_that_is_not_the_smallest(self):
        checker = make_checker([5, 2, 8, 1], "selection")
        checker.check([2, 5, 8, 1])
        self.assertIn("틀렸어요", checker.view.messages)
        self.assertEqual(checker.prev, [5, 2, 8, 1])

    def test_fits_on_the_lcd(self):
        for step in selection_sort(list(range(16, 0, -1))):
            self.assertTrue(all(len(line) <= 16 for line in step.lcd))


class InsertionSortTest(unittest.TestCase):
    def test_steps(self):
        steps = insertion_sort([2, 5, 7, 3])
        self.assertEqual([(s.a, s.b, s.swap) for s in steps], [(1, 1, False), (2, 2, False), (3, 1, True)])
        self.assertEqual([s.lcd for s in steps],
                         [("Insert card 2", "value 5"), ("Insert card 3", "value 7"), ("Insert card 4", "value 3")])
        self.assertEqual(apply([2, 5, 7, 3], steps[2]), [2, 3, 5, 7])

    def test_one_check_per_card(self):
        self.assertEqual(len(insertion_sort([8, 7, 6, 5, 4, 3, 2, 1])), 7)

    def test_take_out_and_insert(self):
        checker = make_checker([2, 5, 7, 3], "insertion")
        checker.check([2, 5, 7, 3])
        self.assertIn("앞의 2장 정렬 완료!", checker.view.messages)
        checker.check([2, 5, 7, 3])
        self.assertEqual(checker.board.lcd_lines, ["Insert card 4", "value 3"])
        checker.check([2, 3, 5, 7])      # 3 을 빼서 2 다음에 끼움
        self.assertTrue(checker.done)
        self.assertEqual(checker.wrongs, 0)

    def test_inserted_in_the_wrong_place(self):
        checker = make_checker([2, 5, 7, 3], "insertion")
        checker.check([2, 5, 7, 3])
        checker.check([2, 5, 7, 3])
        checker.check([2, 5, 3, 7])      # 한 칸만 옮김
        self.assertIn("틀렸어요", checker.view.messages)
        self.assertEqual(checker.prev, [2, 5, 7, 3])

    def test_mixed_up_cards_are_wrong_and_the_order_to_restore_is_shown(self):
        checker = make_checker([2, 5, 7, 3], "insertion")
        checker.check([2, 5, 7, 3])
        checker.check([2, 5, 7, 3])
        checker.check([5, 3, 2, 7])      # 옮기다가 다른 카드까지 섞어 버림
        self.assertIn("틀렸어요", checker.view.messages)
        self.assertIn("카드를 원래대로 돌려놓고 다시 해 보세요\n2   5   7   3", checker.view.messages)
        checker.check([2, 3, 5, 7])      # 원래대로 돌려놓지 않고 바로 맞게 넣어도 정답
        self.assertTrue(checker.done)

    def test_left_alone_when_it_should_move(self):
        checker = make_checker([5, 2], "insertion")
        checker.check([5, 2])
        self.assertIn("더 앞으로 가야 해요!", checker.view.messages)

    def test_equal_cards(self):
        steps = insertion_sort([3, 1, 3, 2])
        arr = [3, 1, 3, 2]
        for step in steps:
            arr = apply(arr, step)
        self.assertEqual(arr, [1, 2, 3, 3])

    def test_fits_on_the_lcd(self):
        for step in insertion_sort([300, 299, 1, 250, 9, 8, 7, 6, 5, 4, 3, 2, 1, 100, 200, 150]):
            self.assertTrue(all(len(line) <= 16 for line in step.lcd))


class HighlightTest(unittest.TestCase):
    def test_bubble_marks_the_two_cards_to_compare(self):
        checker = make_checker([5, 2, 8, 1])
        self.assertEqual((checker.view.focus, checker.view.area), ([5, 2], []))
        checker.check([2, 5, 8, 1])
        self.assertEqual((checker.view.focus, checker.view.area), ([5, 8], []))

    def test_selection_marks_the_place_and_the_search_range_not_the_answer(self):
        checker = make_checker([5, 2, 8, 1], "selection")
        self.assertEqual((checker.view.focus, checker.view.area), ([5], [5, 2, 8, 1]))
        checker.check([1, 2, 8, 5])
        self.assertEqual((checker.view.focus, checker.view.area), ([2], [2, 8, 5]))

    def test_insertion_marks_the_card_and_the_sorted_part_not_the_place(self):
        checker = make_checker([2, 5, 7, 3], "insertion")
        checker.check([2, 5, 7, 3])
        checker.check([2, 5, 7, 3])
        self.assertEqual((checker.view.focus, checker.view.area), ([3], [2, 5, 7]))

    def test_cleared_when_finished(self):
        checker = SortChecker(FakeView(), FakeBoard(), queue.Queue(), threading.Event(), SORTS, sort="bubble")
        checker._sleep = lambda secs: None
        checker.view.highlight([1], [2])
        threading.Timer(0.2, lambda: checker.triggers.put(("key", " "))).start()
        checker.celebrate()
        self.assertEqual((checker.view.focus, checker.view.area), ([], []))


class HintTest(unittest.TestCase):
    RULE = "왼쪽 카드가 오른쪽 카드보다 크면 두 카드를 바꿔요"

    def hints_shown(self, checker):
        return [m for m in checker.view.messages if "힌트:" in m]

    def test_no_hint_on_the_first_mistake(self):
        checker = make_checker([3, 1, 2])
        checker.check([3, 1, 2])
        self.assertEqual(self.hints_shown(checker), [])

    def test_rule_shown_from_the_second_mistake_on_the_same_step(self):
        checker = make_checker([3, 1, 2])
        checker.check([3, 1, 2])
        checker.check([3, 1, 2])
        self.assertEqual(self.hints_shown(checker), ["다시 생각해 보세요\n힌트: " + self.RULE])

    def test_hint_never_names_the_cards(self):
        checker = make_checker([3, 1, 2], "selection")
        for _ in range(3):
            checker.check([3, 1, 2])
        for hint in self.hints_shown(checker):
            self.assertNotIn("1", hint.split("힌트:")[1])

    def test_hint_added_below_the_put_back_order(self):
        checker = make_checker([3, 1, 2])
        checker.check([2, 3, 1])
        checker.check([2, 1, 3])
        self.assertEqual(self.hints_shown(checker)[-1],
                         "카드를 원래대로 돌려놓고 다시 해 보세요\n3   1   2\n힌트: " + self.RULE)

    def test_count_starts_over_on_the_next_step(self):
        checker = make_checker([3, 1, 2])
        checker.check([3, 1, 2])
        checker.check([1, 3, 2])     # 정답, 다음 단계
        checker.check([1, 3, 2])     # 다음 단계에서 처음 틀림
        self.assertEqual(self.hints_shown(checker), [])

    def test_hints_can_be_turned_off(self):
        checker = SortChecker(FakeView(), FakeBoard(), queue.Queue(), threading.Event(),
                              SORTS, sort="bubble", num_cards=3, hints=False)
        checker._sleep = lambda secs: None
        checker.start([3, 1, 2])
        for _ in range(3):
            checker.check([3, 1, 2])
        self.assertEqual(self.hints_shown(checker), [])
        self.assertEqual(checker.wrongs, 3)


class RestartTest(unittest.TestCase):
    def make(self, sort=None):
        checker = SortChecker(FakeView(), FakeBoard(), queue.Queue(), threading.Event(), SORTS, sort=sort)
        checker._sleep = lambda secs: None
        return checker

    def test_celebrate_waits_for_restart(self):
        for event in [("key", " "), ("word", "다시"), ("word", "확인")]:
            checker = self.make()
            checker.index, checker.wrongs = 7, 1
            threading.Timer(0.2, lambda: checker.triggers.put(event)).start()
            checker.celebrate()
            self.assertEqual(checker.board.leds[-1], (0, 0, 0), event)
            self.assertIn("처음부터 다시 해요!", checker.view.messages)

    def test_other_words_do_not_restart(self):
        checker = self.make()
        checker.triggers.put(("word", "버블"))
        threading.Timer(0.3, checker.stop_event.set).start()
        with self.assertRaises(Stopped):
            checker.celebrate()

    def test_run_goes_back_to_choosing_a_sort(self):
        checker = self.make()
        calls = []
        checker.choose_sort = lambda: calls.append(("choose", checker.method))
        checker.register_cards = lambda: setattr(checker, "done", True)

        def celebrate():
            calls.append("celebrate")
            if len(calls) == 4:
                raise Stopped
        checker.celebrate = celebrate
        checker.run()
        self.assertEqual(calls, [("choose", None), "celebrate", ("choose", None), "celebrate"])

    def test_preset_sort_is_kept_when_starting_over(self):
        checker = self.make(sort="selection")
        chosen = []
        checker.choose_sort = lambda: chosen.append(checker.method)
        checker.register_cards = lambda: setattr(checker, "done", True)

        def celebrate():
            if len(chosen) == 2:
                raise Stopped
        checker.celebrate = celebrate
        checker.run()
        self.assertEqual(chosen, [SORTS["selection"], SORTS["selection"]])

    def test_new_cards_can_be_registered(self):
        checker = make_checker([3, 1, 2])
        checker.view.read_text = lambda expected: [("9", 0), ("8", 10), ("7", 20)]
        checker.wait_trigger = lambda: None
        checker.register_cards()
        self.assertEqual(checker.card_list, [9, 8, 7])


class RegisterTest(unittest.TestCase):
    def test_register_retries_until_all_cards_seen(self):
        checker = SortChecker(FakeView(), FakeBoard(), queue.Queue(), threading.Event(),
                              SORTS, sort="bubble", num_cards=3)
        checker._sleep = lambda secs: None
        reads = iter([[("3", 0), ("1", 10)], [("3", 0), ("1", 10), ("2", 20)]])
        checker.view.read_text = lambda expected: next(reads)
        checker.wait_trigger = lambda: None
        checker.register_cards()
        self.assertEqual(checker.card_list, [3, 1, 2])
        self.assertEqual(checker.board.lcd_lines, ["Pos 1 <-> 2", "3 ? 1"])

    def test_confirm_by_space_or_voice(self):
        checker = make_checker([2, 1])
        checker.triggers.get_nowait = self._raise_empty
        for event in [("key", " "), ("word", "확인")]:
            checker.triggers.put(event)
            checker.wait_trigger()

    @staticmethod
    def _raise_empty():
        raise queue.Empty

    def test_stop(self):
        checker = make_checker([2, 1])
        checker.stop_event.set()
        with self.assertRaises(Stopped):
            checker.wait_trigger()


class ChooseSortTest(unittest.TestCase):
    def make(self):
        checker = SortChecker(FakeView(), FakeBoard(), queue.Queue(), threading.Event(), SORTS)
        checker._sleep = lambda secs: None
        return checker

    def choose(self, checker, events):
        """wait_for 가 큐를 비우기 전에 넣은 신호가 사라지지 않도록, 신호를 차례로 흘려보낸다."""
        events = iter(events)
        checker.wait_for = lambda accept: next(r for r in map(accept, events) if r is not None)
        checker.choose_sort()

    def test_choose_by_number_key(self):
        checker = self.make()
        self.choose(checker, [("key", " "), ("key", "9"), ("key", "1")])
        self.assertIs(checker.method, SORTS["bubble"])
        self.assertEqual(checker.board.lcd_lines[0], "Choose sort")

    def test_choose_by_voice(self):
        checker = self.make()
        self.choose(checker, [("word", "확인"), ("word", "버블")])
        self.assertIs(checker.method, SORTS["bubble"])
        self.assertIn("버블 정렬을 시작해요!", checker.view.messages)

    def test_choose_by_saying_number(self):
        checker = self.make()
        self.choose(checker, [("word", "확인"), ("word", "1번")])
        self.assertIs(checker.method, SORTS["bubble"])

    def test_choose_insertion_by_key_or_voice(self):
        for event in [("key", "3"), ("word", "삽입"), ("word", "3번")]:
            checker = self.make()
            self.choose(checker, [event])
            self.assertIs(checker.method, SORTS["insertion"], event)

    def test_choose_selection_by_key_or_voice(self):
        for event in [("key", "2"), ("word", "선택"), ("word", "2번")]:
            checker = self.make()
            self.choose(checker, [event])
            self.assertIs(checker.method, SORTS["selection"], event)

    def test_preset_sort_skips_question(self):
        checker = make_checker([2, 1])
        checker.choose_sort()
        self.assertFalse(any("골라주세요" in m for m in checker.view.messages))


if __name__ == "__main__":
    unittest.main()
