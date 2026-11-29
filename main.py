"""카드 정렬 확인 프로그램 실행 파일.

    python main.py                     # 시작할 때 정렬 방법을 고른다
    python main.py --sort bubble --camera 1 --port COM3
    python main.py --camera http://192.168.0.10:8080/video   # 휴대폰 카메라 앱
"""
import argparse
import queue
import threading
import traceback

from board import Board
from camera import CameraView, CardReader
from checker import CONFIRM_WORD, NUM_CARDS, RESTART_WORD, SortChecker, number_words
from sorts import SORTS
from speech import KeywordListener


def parse_args():
    parser = argparse.ArgumentParser(description="카드 정렬 확인 프로그램")
    parser.add_argument("--sort", choices=list(SORTS), default=None,
                        help="정렬 방법을 미리 정하기 (안 정하면 시작할 때 말이나 숫자키로 고른다)")
    parser.add_argument("--camera", default="0",
                        help="카메라 번호 또는 영상 주소 (기본: 0)")
    parser.add_argument("--port", default="auto",
                        help="보드 연결 (auto: USB 먼저, 없으면 블루투스 / ble: 블루투스만 / COM3 / none)")
    parser.add_argument("--board-name", default="sort_board",
                        help="블루투스로 찾을 보드 이름 (esp32/main.py 의 BOARD_NAME, 기본: sort_board)")
    parser.add_argument("--cards", type=int, default=NUM_CARDS,
                        help=f"카드 장수 (기본: {NUM_CARDS})")
    parser.add_argument("--no-hints", action="store_true",
                        help="같은 단계에서 여러 번 틀려도 힌트를 보여 주지 않는다 (평가할 때)")
    parser.add_argument("--window-size", type=float, default=0.5,
                        help="카메라 창 크기: 화면 가로·세로의 몇 배인지 (기본 0.5 = 화면의 1/4, 0 이면 영상 크기 그대로)")
    parser.add_argument("--mic-sensitivity", type=int, choices=(1, 2, 3), default=2,
                        help="마이크 민감도: 1 낮음(시끄러운 교실) / 2 보통 / 3 높음(목소리가 작을 때)")
    parser.add_argument("--font", default=None, help="말풍선에 쓸 한글 글꼴 파일")
    parser.add_argument("--gpu", action="store_true", help="OCR에 GPU 사용")
    return parser.parse_args()


def main():
    args = parse_args()
    source = int(args.camera) if args.camera.isdigit() else args.camera

    stop_event = threading.Event()
    triggers = queue.Queue()

    board = Board(args.port, ble_name=args.board_name)
    reader = CardReader(gpu=args.gpu)
    view = CameraView(source, reader, board, triggers, stop_event, font_path=args.font,
                      window_size=args.window_size)
    checker = SortChecker(view, board, triggers, stop_event, SORTS,
                          sort=args.sort, num_cards=args.cards, hints=not args.no_hints)

    words = [CONFIRM_WORD, RESTART_WORD] + [word for method in SORTS.values() for word in method.words]
    words += [word for number in range(1, len(SORTS) + 1) for word in number_words(number)]
    listener = KeywordListener(words, triggers, stop_event, sensitivity=args.mic_sensitivity)
    view.listener = listener
    listener.start()

    def run_checker():
        try:
            checker.run()
        except Exception:
            traceback.print_exc()
            stop_event.set()

    checker_thread = threading.Thread(target=run_checker, daemon=True)
    checker_thread.start()

    try:
        view.run()  # 카메라 창은 메인 스레드에서 띄운다
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        checker_thread.join(timeout=2)
        board.close()


if __name__ == "__main__":
    main()
