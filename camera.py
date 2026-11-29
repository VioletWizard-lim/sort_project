"""카메라 창과 글자 인식(OCR).

Scratch의 카메라 인식 화면 대신 OpenCV 창에 카메라 영상을 띄운다.
창에는 인식한 숫자 상자, 말풍선, LCD/LED 상태, 마이크 소리 크기가 함께 표시된다.
    스페이스바  : 확인 (카드 읽기)
    숫자키      : 정렬 방법 고르기
    ESC         : 종료 ('종료'라고 말해도 된다)
"""
import os
import threading

import cv2
import numpy as np

WINDOW = "Sort Cards"
ESC = 27  # 종료 키. 학생이 실수로 누르기 쉬운 글자 키는 쓰지 않는다

FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgun.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/Library/Fonts/AppleGothic.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
]


class CardReader:
    """EasyOCR로 화면 전체에서 숫자를 읽는다.

    EasyOCR 기본값(min_size=20)은 작은 글자 영역을 버려서, 한 자리 숫자 카드를 자주 놓친다.
    그래서 작은 글자도 받고, 그래도 카드 장수가 모자라면 2배로 확대해서 한 번 더 읽는다.
    (확대해서 읽으면 더 정확하지만 3~4배 느리다)
    """
    DIGITS = "0123456789"
    MIN_CONFIDENCE = 0.3  # 이보다 자신 없는 결과는 배경 잡동사니로 보고 버린다

    def __init__(self, gpu=False):
        import easyocr
        print("[OCR] 글자 인식 모델을 불러오는 중... (처음에는 내려받느라 오래 걸려요)")
        self._reader = easyocr.Reader(["en"], gpu=gpu)

    def _read(self, frame, **options):
        results = self._reader.readtext(frame, allowlist=self.DIGITS, min_size=5, **options)
        return [r for r in results if r[1].isdigit() and r[2] >= self.MIN_CONFIDENCE]

    def read(self, frame, expected=None):
        """[(상자 꼭짓점 4개, 글자, 정확도), ...]  expected: 보여야 할 카드 장수"""
        results = self._read(frame)
        if expected is not None and len(results) != expected:
            results = self._read(frame, mag_ratio=2, text_threshold=0.5, low_text=0.3)
        return results


def _load_font(path, size):
    from PIL import ImageFont
    for candidate in [path] + FONT_CANDIDATES:
        if candidate and os.path.exists(candidate):
            return ImageFont.truetype(candidate, size)
    print("[화면] 한글 글꼴을 찾지 못해 말풍선은 콘솔에만 보여요. (--font 로 지정 가능)")
    return None


def _wrap(draw, message, font, max_width):
    """말풍선이 창 밖으로 나가지 않게 줄을 바꾼다. 메시지 안의 줄바꿈은 그대로 지키고,
    너무 긴 줄은 띄어쓰기 단위로 나눈다. [(줄, 몇 번째 문단인지), ...]"""
    lines = []
    for number, paragraph in enumerate(message.split("\n")):
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}" if line else word
            if line and draw.textlength(candidate, font=font) > max_width:
                lines.append((line, number))
                line = word
            else:
                line = candidate
        lines.append((line, number))
    return lines


def screen_size():
    """모니터 해상도 (가로, 세로). 알 수 없으면 None."""
    try:  # 윈도우
        import ctypes
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    except Exception:
        pass
    try:  # 그 밖의 운영체제
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        size = root.winfo_screenwidth(), root.winfo_screenheight()
        root.destroy()
        return size
    except Exception:
        return None


def window_rect(screen, frame, fraction):
    """화면 가로·세로의 fraction 만큼 되는 칸 안에 영상 비율을 지켜 넣고, 정중앙에 둔다. (x, y, 가로, 세로)"""
    (screen_w, screen_h), (frame_w, frame_h) = screen, frame
    scale = min(screen_w * fraction / frame_w, screen_h * fraction / frame_h)
    width, height = int(frame_w * scale), int(frame_h * scale)
    return (screen_w - width) // 2, (screen_h - height) // 2, width, height


class CameraView:
    def __init__(self, source, reader, board, triggers, stop_event, font_path=None, window_size=0.5):
        self.cap = cv2.VideoCapture(source)
        if not self.cap.isOpened():
            raise RuntimeError(f"카메라를 열 수 없습니다: {source}")
        self.reader = reader
        self.board = board
        self.triggers = triggers
        self.stop_event = stop_event
        self.font = _load_font(font_path, 20)

        self._lock = threading.Lock()
        self._frame = None
        self._boxes = []
        self._focus = []   # 노란 상자로 표시할 카드 숫자
        self._area = []    # 하늘색 테두리로 묶을 카드 숫자
        self._message = ""
        self._reading = False
        self.listener = None  # 음성 인식 (마이크 소리 크기를 그릴 때 쓴다)
        self.window_size = window_size  # 창 크기: 화면 가로·세로의 몇 배인지 (0 이면 그대로)

    def say(self, message):
        self._message = message

    def highlight(self, focus, area):
        """카메라 창에 표시할 카드 숫자들. focus: 노란 굵은 상자, area: 하늘색 테두리로 묶을 카드들"""
        self._focus = [str(value) for value in focus]
        self._area = [str(value) for value in area]

    def read_text(self, expected=None):
        """지금 화면의 글자를 읽어 [(글자, 왼쪽 x 좌표), ...] 로 돌려준다. expected: 보여야 할 카드 장수"""
        with self._lock:
            frame = None if self._frame is None else self._frame.copy()
        if frame is None:
            return []
        self._reading = True
        try:
            results = self.reader.read(frame, expected)
        finally:
            self._reading = False
        self._boxes = results
        return [(text, min(point[0] for point in box)) for box, text, _ in results]

    # ---------- 화면 그리기 ----------

    def _draw(self, image):
        for box, text, _ in self._boxes:
            pts = np.array(box, dtype=np.int32)
            cv2.polylines(image, [pts], True, (0, 255, 0), 2)
            x, y = pts[0]
            cv2.putText(image, text, (int(x), int(y) - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
        self._draw_highlight(image)

        h, w = image.shape[:2]
        # LCD
        cv2.rectangle(image, (10, h - 75), (290, h - 10), (40, 80, 20), -1)
        for row, line in enumerate(self.board.lcd_lines):
            cv2.putText(image, line, (20, h - 50 + row * 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (180, 255, 180), 2)
        # LED (OpenCV는 BGR 순서)
        r, g, b = self.board.led
        cv2.circle(image, (320, h - 42), 22, (b, g, r), -1)
        cv2.circle(image, (320, h - 42), 22, (255, 255, 255), 2)

        self._draw_mic(image)

        cv2.putText(image, "ESC: quit", (w - 110, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3)
        cv2.putText(image, "ESC: quit", (w - 110, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        if self._reading:
            cv2.putText(image, "Reading...", (w - 170, 55),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 200, 255), 2)
        if self._message and self.font is not None:
            image = self._draw_bubble(image, self._message)
        return image

    def _card_rects(self, values):
        """마지막으로 읽은 글자 상자 중 values 숫자인 것들의 (x0, y0, x1, y1)"""
        rects = []
        for box, text, _ in self._boxes:
            if text in values:
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                rects.append((int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))))
        return rects

    def _draw_highlight(self, image):
        """비교할 카드는 노란 굵은 상자, 살펴볼 범위는 하늘색 테두리로 표시한다. (BGR 색)"""
        area = self._card_rects(self._area)
        if area:
            pad = 14
            x0, y0 = min(r[0] for r in area) - pad, min(r[1] for r in area) - pad
            x1, y1 = max(r[2] for r in area) + pad, max(r[3] for r in area) + pad
            cv2.rectangle(image, (x0, y0), (x1, y1), (255, 200, 80), 2)
        for x0, y0, x1, y1 in self._card_rects(self._focus):
            pad = 8
            cv2.rectangle(image, (x0 - pad, y0 - pad), (x1 + pad, y1 + pad), (0, 220, 255), 4)

    def _draw_mic(self, image):
        """마이크 소리 크기 막대. 흰 선(말소리 기준)을 넘으면 초록색이 되고 말소리로 받아들인다."""
        if self.listener is None or not self.listener.active:
            return
        detector = self.listener.detector
        h, w = image.shape[:2]
        x0, y0, width, height = w - 230, h - 40, 200, 20
        scale = width / max(detector.threshold * 3, 1)  # 기준이 막대의 1/3 지점에 오게
        fill = int(min(detector.level * scale, width))
        color = (0, 220, 0) if detector.hearing else (180, 180, 180)
        cv2.putText(image, "MIC", (x0 - 50, y0 + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.rectangle(image, (x0, y0), (x0 + width, y0 + height), (60, 60, 60), -1)
        cv2.rectangle(image, (x0, y0), (x0 + fill, y0 + height), color, -1)
        mark = x0 + int(detector.threshold * scale)
        cv2.line(image, (mark, y0 - 4), (mark, y0 + height + 4), (255, 255, 255), 2)

    def _draw_bubble(self, image, message):
        from PIL import Image, ImageDraw
        pil = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        overlay = Image.new("RGBA", pil.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        margin, padding, gap = 10, 10, 6
        lines = _wrap(draw, message, self.font, pil.width - 2 * (margin + padding))
        line_height = self.font.getbbox("가Ay")[3] + gap
        width = max(draw.textlength(line, font=self.font) for line, _ in lines)
        box = (margin, margin, margin + width + 2 * padding,
               margin + line_height * len(lines) - gap + 2 * padding)
        # 살짝 비치는 흰 말풍선, 첫 문단(제목)은 파란색, 나머지는 진한 회색
        draw.rounded_rectangle(box, radius=12, fill=(255, 255, 255, 235), outline=(90, 90, 90, 255), width=2)
        y = margin + padding
        for line, number in lines:
            color = (25, 90, 200, 255) if number == 0 else (40, 40, 40, 255)
            draw.text((margin + padding, y), line, font=self.font, fill=color)
            y += line_height
        pil = Image.alpha_composite(pil.convert("RGBA"), overlay).convert("RGB")
        return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)

    # ---------- 메인 반복 (메인 스레드에서 실행) ----------

    def _place_window(self, frame):
        """창을 화면 크기에 맞춰 키우고 정중앙에 둔다."""
        screen = screen_size() if self.window_size else None
        if not screen:
            return
        x, y, width, height = window_rect(screen, frame.shape[1::-1], self.window_size)
        cv2.resizeWindow(WINDOW, width, height)
        cv2.moveWindow(WINDOW, x, y)

    def run(self):
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        placed = False
        try:
            while not self.stop_event.is_set():
                ok, frame = self.cap.read()
                if not ok:
                    if cv2.waitKey(30) & 0xFF == ESC:
                        self.stop_event.set()
                    continue
                with self._lock:
                    self._frame = frame
                cv2.imshow(WINDOW, self._draw(frame.copy()))
                if not placed:  # 첫 화면의 크기를 보고 한 번만 정한다
                    self._place_window(frame)
                    placed = True

                key = cv2.waitKey(1) & 0xFF
                if key == ESC:
                    self.stop_event.set()
                elif 32 <= key < 127:
                    self.triggers.put(("key", chr(key)))
                if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    self.stop_event.set()
        finally:
            self.cap.release()
            cv2.destroyAllWindows()
