"""설정 창: 프로그램을 켜면 먼저 떠서 정렬 방법, 보드 연결, 마이크 민감도 등을 고른다.

고른 값은 settings.json 에 저장되어 다음에 켤 때 그대로 나온다.
(컴퓨터마다 따로 저장하며 git 에는 올리지 않는다. 코드를 업데이트해도 지워지지 않는다)
명령창에서 붙인 옵션(--port ble 등)은 저장된 값보다 먼저 적용되어 설정 창에 미리 채워진다.
"""
import json
import os

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")

DEFAULTS = {
    "sort": None,             # None 이면 시작할 때 말이나 숫자키로 고른다
    "cards": 8,
    "camera": "0",
    "port": "auto",           # auto / ble / none / COM3 같은 포트 이름
    "board_name": "sort_board",
    "mic_sensitivity": 2,     # 1 낮음 / 2 보통 / 3 높음
    "hints": True,
    "window_size": 0.5,       # 화면 가로·세로의 몇 배인지
}

ASK_SORT = "시작할 때 고르기"
PORT_CHOICES = {"auto": "자동 (USB 먼저, 없으면 블루투스)", "ble": "블루투스만", "none": "보드 없이"}
SENSITIVITY_CHOICES = {1: "낮음 (시끄러운 교실)", 2: "보통", 3: "높음 (목소리가 작을 때)"}


def load(path=SETTINGS_FILE):
    """저장된 설정. 파일이 없거나 망가졌으면 기본값."""
    settings = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        settings.update({key: value for key, value in saved.items() if key in DEFAULTS})
    except (OSError, ValueError, AttributeError):
        pass
    return settings


def save(settings, path=SETTINGS_FILE):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print(f"[설정] 설정을 저장하지 못했습니다 ({e})")


def available_ports():
    """연결된 COM 포트들 [(포트 이름, 설명), ...]"""
    try:
        from serial.tools import list_ports
        return [(p.device, p.description or "") for p in list_ports.comports()]
    except ImportError:
        return []


def ask(settings, sorts, ports=()):
    """설정 창을 띄운다. [시작]을 누르면 고른 설정을, 창을 닫거나 [취소]를 누르면 None 을 돌려준다.
    sorts: {"bubble": SortMethod, ...}, ports: [(포트 이름, 설명), ...]"""
    import tkinter as tk
    from tkinter import font as tkfont
    from tkinter import ttk

    root = tk.Tk()
    root.title("카드 정렬 확인 - 설정")
    root.resizable(False, False)
    style = ttk.Style(root)
    for font_name in ("Malgun Gothic", "Apple SD Gothic Neo", "NanumGothic", "WenQuanYi Zen Hei"):
        if font_name in tkfont.families(root):
            root.option_add("*Font", (font_name, 11))
            style.configure(".", font=(font_name, 11))
            break

    frame = ttk.Frame(root, padding=20)
    frame.grid()
    row = 0

    def label(text):
        ttk.Label(frame, text=text).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=6)

    # 정렬 방법
    sort_names = [ASK_SORT] + [method.name for method in sorts.values()]
    sort_keys = [None] + list(sorts)
    sort_var = tk.StringVar(value=sort_names[sort_keys.index(settings["sort"])]
                            if settings["sort"] in sort_keys else ASK_SORT)
    label("정렬 방법")
    ttk.Combobox(frame, textvariable=sort_var, values=sort_names, state="readonly", width=32) \
        .grid(row=row, column=1, sticky="w")
    row += 1

    # 카드 장수
    cards_var = tk.StringVar(value=str(settings["cards"]))
    label("카드 장수")
    ttk.Spinbox(frame, from_=2, to=12, textvariable=cards_var, width=6).grid(row=row, column=1, sticky="w")
    row += 1

    # 카메라
    camera_var = tk.StringVar(value=str(settings["camera"]))
    label("카메라 번호")
    ttk.Combobox(frame, textvariable=camera_var, values=["0", "1", "2"], width=32) \
        .grid(row=row, column=1, sticky="w")
    row += 1
    ttk.Label(frame, text="휴대폰 카메라 앱은 http://...:8080/video 처럼 주소를 적어요", foreground="gray") \
        .grid(row=row, column=1, sticky="w")
    row += 1

    # 보드 연결
    port_labels = dict(PORT_CHOICES)
    port_labels.update({device: f"{device} - {description}" for device, description in ports})
    if settings["port"] not in port_labels:  # 저장해 둔 포트가 지금은 연결되어 있지 않을 때
        port_labels[settings["port"]] = str(settings["port"])
    port_values = list(port_labels)
    port_var = tk.StringVar(value=port_labels[settings["port"]])
    label("보드 연결")
    ttk.Combobox(frame, textvariable=port_var, values=list(port_labels.values()), state="readonly", width=32) \
        .grid(row=row, column=1, sticky="w")
    row += 1

    board_name_var = tk.StringVar(value=settings["board_name"])
    label("블루투스 보드 이름")
    ttk.Entry(frame, textvariable=board_name_var, width=20).grid(row=row, column=1, sticky="w")
    row += 1

    # 마이크 민감도
    sensitivity_var = tk.IntVar(value=settings["mic_sensitivity"])
    label("마이크 민감도")
    radios = ttk.Frame(frame)
    radios.grid(row=row, column=1, sticky="w")
    for value, text in SENSITIVITY_CHOICES.items():
        ttk.Radiobutton(radios, text=text, value=value, variable=sensitivity_var).pack(anchor="w")
    row += 1

    # 힌트
    hints_var = tk.BooleanVar(value=settings["hints"])
    label("힌트")
    ttk.Checkbutton(frame, text="같은 단계에서 두 번 틀리면 정렬 규칙 보여 주기", variable=hints_var) \
        .grid(row=row, column=1, sticky="w")
    row += 1

    # 카메라 창 크기
    size_var = tk.DoubleVar(value=max(0.3, min(1.0, settings["window_size"] or 0.5)))
    size_text = tk.StringVar()
    label("카메라 창 크기")
    size_row = ttk.Frame(frame)
    size_row.grid(row=row, column=1, sticky="w")

    def show_size(*_):
        size_text.set(f"화면의 {round(size_var.get() * 100)}%")
    ttk.Scale(size_row, from_=0.3, to=1.0, variable=size_var, length=200, command=show_size).pack(side="left")
    ttk.Label(size_row, textvariable=size_text, width=12).pack(side="left", padx=8)
    show_size()
    row += 1

    result = {}

    def start(*_):
        try:
            cards = max(2, min(12, int(cards_var.get())))
        except ValueError:
            cards = DEFAULTS["cards"]
        result.update({
            "sort": sort_keys[sort_names.index(sort_var.get())],
            "cards": cards,
            "camera": camera_var.get().strip() or "0",
            "port": port_values[list(port_labels.values()).index(port_var.get())],
            "board_name": board_name_var.get().strip() or DEFAULTS["board_name"],
            "mic_sensitivity": sensitivity_var.get(),
            "hints": hints_var.get(),
            "window_size": round(size_var.get(), 2),
        })
        root.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=row, column=0, columnspan=2, pady=(18, 0))
    start_button = ttk.Button(buttons, text="시작", command=start, width=12)
    start_button.pack(side="left", padx=6)
    ttk.Button(buttons, text="취소", command=root.destroy, width=12).pack(side="left", padx=6)
    start_button.focus_set()
    root.bind("<Return>", start)
    root.bind("<Escape>", lambda _: root.destroy())

    # 화면 가운데에 띄운다
    root.update_idletasks()
    x = (root.winfo_screenwidth() - root.winfo_reqwidth()) // 2
    y = (root.winfo_screenheight() - root.winfo_reqheight()) // 3
    root.geometry(f"+{x}+{y}")
    root.mainloop()
    return result or None
