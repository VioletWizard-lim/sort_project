"""학생이 카드를 정렬하는 과정을 한 단계씩 확인한다.

Scratch 프로젝트 '35(final)'의 Ani 스프라이트 스크립트를 옮기고,
어떤 정렬 방법이든 쓸 수 있도록 단계 확인 부분을 일반화했다.
정렬 방법별 단계는 sorts.py 에서 만든다.
"""
import queue
import re

from sorts import apply

NUM_CARDS = 8
HINT_AFTER = 2  # 같은 단계에서 이만큼 틀리면 정렬 규칙을 힌트로 보여 준다
CONFIRM_WORD = "확인"
RESTART_WORD = "다시"


def number_words(number):
    """'1번'처럼 번호로 고를 때 알아들을 말. 구글은 '일번'을 보통 '1번'으로 받아 적는다.
    ('이번'은 평소에 자주 쓰는 말이라 한글 숫자는 쓰지 않는다)"""
    return [f"{number}번"]

OFF = (0, 0, 0)
BLUE = (0, 0, 255)
RED = (255, 0, 0)
YELLOW = (255, 255, 0)

_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


class Stopped(Exception):
    """창을 닫거나 q/ESC를 눌러 끝낼 때 사용한다."""


def parse_card(text):
    """OCR로 읽은 한 줄에서 공백을 지우고 숫자로 바꾼다. 숫자가 아니면 None. (공백제거)"""
    cleaned = text.replace(" ", "")
    if not _NUMBER.match(cleaned):
        return None
    value = float(cleaned)
    return int(value) if value.is_integer() else value


class SortChecker:
    def __init__(self, view, board, triggers, stop_event, sorts, sort=None, num_cards=NUM_CARDS, hints=True):
        self.view = view            # 카메라 창 (say, read_text)
        self.board = board          # 아두이노 (rgb, lcd)
        self.triggers = triggers    # ("key", 글자) / ("word", 알아들은 말) 이 들어오는 큐
        self.stop_event = stop_event
        self.sorts = list(sorts.values())  # 고를 수 있는 정렬 방법 (숫자키 1부터)
        self.preset = sorts[sort] if sort else None  # --sort 로 미리 정한 정렬 (다시 할 때도 그대로)
        self.method = self.preset    # 고른 정렬 방법
        self.num_cards = num_cards
        self.hints = hints          # 평가할 때는 꺼서 힌트를 보여 주지 않는다

        self.card_list = []   # 카드목록: 처음 등록한 카드들
        self.prev = []        # 이전 배열: 마지막으로 맞다고 확인된 배열
        self.steps = []       # 학생이 따라야 할 단계들
        self.index = 0        # 지금 단계 번호 (= 비교횟수)
        self.wrongs = 0       # 오답횟수
        self.step_wrongs = 0  # 지금 단계에서 틀린 횟수 (힌트용)
        self.done = False     # 완료

    @property
    def step(self):
        return self.steps[self.index]

    # ---------- 기본 동작 ----------

    def _sleep(self, secs):
        if self.stop_event.wait(secs):
            raise Stopped

    def say(self, message, secs=None):
        """말하기 / ~초 동안 말하기"""
        print("[말풍선] " + message.replace("\n", " / "))
        self.view.say(message)
        if secs is not None:
            self._sleep(secs)
            self.view.say("")

    def flash(self, color, message):
        """LED를 켜고 2초 동안 말한 뒤 LED를 끈다."""
        self.board.rgb(color)
        self.say(message, 2)
        self.board.rgb(OFF)

    def wait_for(self, accept):
        """accept(신호)가 None 이 아닌 값을 돌려줄 때까지 기다리고 그 값을 돌려준다."""
        while True:  # 이전에 쌓인 신호는 버린다
            try:
                self.triggers.get_nowait()
            except queue.Empty:
                break
        while True:
            if self.stop_event.is_set():
                raise Stopped
            try:
                result = accept(self.triggers.get(timeout=0.1))
            except queue.Empty:
                continue
            if result is not None:
                return result

    def wait_trigger(self):
        """스페이스바를 누르거나 '확인'이라고 말할 때까지 기다린다."""
        self.wait_for(lambda event: True if event in (("key", " "), ("word", CONFIRM_WORD)) else None)

    def _method_for(self, event):
        kind, value = event
        for number, method in enumerate(self.sorts, start=1):
            if (kind == "key" and value == str(number)) or \
                    (kind == "word" and (value in method.words or value in number_words(number))):
                return method
        return None

    def choose_sort(self):
        """정렬 방법 고르기: 숫자키를 누르거나 정렬 이름을 말한다."""
        if self.method is None:
            self.board.lcd("Choose sort",
                           " ".join(f"{n}{m.lcd_name[:3]}" for n, m in enumerate(self.sorts, start=1)))
            choices = "\n".join(f"{n}번   {m.name}" for n, m in enumerate(self.sorts, start=1))
            self.say("정렬 방법을 골라주세요\n" + choices + "\n숫자키를 누르거나 '1번'처럼 말해 주세요")
            self.method = self.wait_for(self._method_for)
        self.say(f"{self.method.name}을 시작해요!", 2)

    # ---------- 카드 읽기 / 등록 ----------

    def read_cards(self):
        """카드 읽기: 카메라로 숫자를 읽고 왼쪽부터 순서대로 정렬한 리스트를 돌려준다."""
        cards = []
        expected = len(self.card_list) or self.num_cards
        for text, x in self.view.read_text(expected):
            value = parse_card(text)
            if value is None:
                continue
            # 처음 등록할 때는 숫자면 모두, 그 다음부터는 등록된 카드만 받는다
            if self.card_list and value not in self.card_list:
                continue
            cards.append((x, value))
        cards.sort(key=lambda card: card[0])  # x 좌표 순
        return [value for _, value in cards]

    def register_cards(self):
        """처음 카드 등록"""
        self.card_list = []  # 다시 할 때 예전 카드만 받아들이지 않도록 비운다
        self.view.highlight([], [])
        self.board.lcd("Set Cards", "SPACE or VOICE")
        while True:
            self.say("카드를 놓아 주세요\n다 놓았으면 스페이스바를 누르거나 '확인'이라고 말해 주세요")
            self.wait_trigger()
            current = self.read_cards()
            if len(current) == self.num_cards:
                break
            self.say("카드가 제대로 안 보여요! 다시 눌러주세요!", 2)
        self.say("카드 인식 완료!", 2)
        self.start(current)

    def start(self, cards):
        self.card_list = list(cards)
        self.prev = list(cards)
        self.steps = self.method.make_steps(cards)
        self.index = 0
        self.wrongs = 0
        self.step_wrongs = 0
        self.done = False
        if self.steps:
            self.show_guide()
        else:  # 처음부터 정렬되어 있어서 할 일이 없음
            self.done = True

    # ---------- 단계 확인 ----------

    def show_guide(self):
        """LCD 안내: 지금 비교할 두 카드를 보여준다. (정렬이 따로 정한 안내가 있으면 그것을)
        카메라 창에도 그 카드들을 표시한다. 위치 대신 숫자로 넘겨서, 카드가 섞여 있어도 그 카드를 찾아 표시한다."""
        step = self.step
        focus = step.focus if step.focus is not None else (step.a, step.b)
        self.view.highlight([self.prev[k] for k in focus], [self.prev[k] for k in step.area])
        if self.step.lcd:
            self.board.lcd(*self.step.lcd)
            return
        a, b = self.step.a, self.step.b
        self.board.lcd(f"Pos {a + 1} <-> {b + 1}",
                       f"{self.prev[a]} ? {self.prev[b]}")

    def handle_wrong(self, moved=False):
        """오답처리. moved: 카드를 잘못 옮겨서 배열이 바뀐 경우"""
        self.wrongs += 1
        self.step_wrongs += 1
        # 일부러 틀려서 답을 얻어 가지 않도록, 힌트는 같은 단계에서 여러 번 틀렸을 때만, 규칙만 보여 준다
        hint = ""
        if self.hints and self.method.rule and self.step_wrongs >= HINT_AFTER:
            hint = "\n힌트: " + self.method.rule
        if moved:
            # 카드를 섞어 버리면 원래 순서를 기억하기 어려우므로, 돌려놓을 순서를 다음 확인 때까지 보여 준다
            self.board.lcd("Wrong! Put back")
            self.say("카드를 원래대로 돌려놓고 다시 해 보세요\n" + "   ".join(str(card) for card in self.prev) + hint)
        else:
            self.board.lcd("Wrong! Try again")
            if hint:
                self.say("다시 생각해 보세요" + hint)
        self._sleep(1)
        self.show_guide()

    def next_step(self):
        """다음 비교"""
        message = self.step.message
        self.index += 1
        self.step_wrongs = 0
        if self.index == len(self.steps):
            self.done = True
            return
        if message:
            self.say(message, 2)
        self.show_guide()

    def check(self, current):
        """스페이스바 / '확인' 한 번에 대한 처리"""
        if len(current) != len(self.card_list):
            self.say("카드가 제대로 안보여요!", 2)
            for _ in range(3):
                self.board.rgb(YELLOW)
                self._sleep(0.3)
                self.board.rgb(OFF)
                self._sleep(0.3)
            return

        step = self.step
        if current != self.prev:
            if step.swap and current == apply(self.prev, step):
                self.flash(BLUE, "정답")
                self.prev = list(current)
                self.next_step()
            else:
                self.flash(RED, "틀렸어요")
                self.handle_wrong(moved=True)
        elif not step.swap:
            self.flash(BLUE, "통과! 안 바꿔도 돼요!")
            self.next_step()
        else:
            self.flash(RED, step.hint or "바꿔야 돼요!")
            self.handle_wrong()

    def celebrate(self):
        """정렬 완료: LCD에 결과를 띄우고, 다시 하자고 할 때까지 LED를 무지개색으로 바꾼다."""
        self.view.highlight([], [])
        self.board.lcd("SORTED!!", f"C: {self.index} W: {self.wrongs}")
        self.say("정렬 완료!\n다시 하려면 스페이스바를 누르거나 '다시'라고 말해 주세요")
        restart = (("key", " "), ("word", CONFIRM_WORD), ("word", RESTART_WORD))
        while True:  # 이전에 쌓인 신호는 버린다
            try:
                self.triggers.get_nowait()
            except queue.Empty:
                break
        r = g = b = 0
        while True:
            self.board.rgb((r, g, b))
            r, g, b = r + 10, g + 20, b + 30
            r = 0 if r >= 255 else r
            g = 0 if g >= 255 else g
            b = 0 if b >= 255 else b
            if self.stop_event.is_set():
                raise Stopped
            try:
                if self.triggers.get(timeout=0.1) in restart:
                    break
            except queue.Empty:
                pass
        self.board.rgb(OFF)
        self.say("처음부터 다시 해요!", 2)

    # ---------- 초록 깃발 ----------

    def run(self):
        try:
            while True:  # 정렬이 끝나면 처음(정렬 고르기)으로 돌아간다
                self.board.rgb(OFF)
                self.method = self.preset
                self.choose_sort()
                self.register_cards()
                while not self.done:
                    self.wait_trigger()
                    self.check(self.read_cards())
                self.celebrate()
        except Stopped:
            pass
