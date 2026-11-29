"""시작 화면과 설정 창.

프로그램을 켜면 시작 화면이 먼저 뜬다: [카메라 실행] [설정] [종료]
[설정]에서 정렬 방법, 보드 연결, 마이크 민감도 등을 고르고 [저장]하면 settings.json 에 저장되어
다음에 켤 때 그대로 나온다.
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


def summary(settings, sorts):
    """시작 화면에 보여 줄 지금 설정 두 줄"""
    sort = sorts[settings["sort"]].name if settings["sort"] in sorts else ASK_SORT
    port = PORT_CHOICES.get(settings["port"], str(settings["port"])).split(" (")[0]
    sensitivity = SENSITIVITY_CHOICES.get(settings["mic_sensitivity"], "").split(" (")[0]
    return (f"정렬: {sort} · 카드 {settings['cards']}장 · 카메라 {settings['camera']}\n"
            f"보드: {port} · 마이크: {sensitivity} · 힌트: {'켜짐' if settings['hints'] else '꺼짐'}")


def _use_korean_font(root):
    from tkinter import font as tkfont
    from tkinter import ttk
    for font_name in ("Malgun Gothic", "Apple SD Gothic Neo", "NanumGothic", "WenQuanYi Zen Hei"):
        if font_name in tkfont.families(root):
            root.option_add("*Font", (font_name, 11))
            ttk.Style(root).configure(".", font=(font_name, 11))
            return


def _center(window, parent=None):
    """창을 화면(또는 parent 창) 가운데에 둔다."""
    window.update_idletasks()
    if parent is None:
        x = (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2
        y = (window.winfo_screenheight() - window.winfo_reqheight()) // 3
    else:
        x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + 20
    window.geometry(f"+{max(0, x)}+{max(0, y)}")


def _form(window, settings, sorts, ports, on_save):
    """window 안에 설정 항목들을 만든다. [저장]을 누르면 on_save(고른 설정)을 부르고 창을 닫는다."""
    import tkinter as tk
    from tkinter import ttk

    window.title("설정")
    window.resizable(False, False)
    frame = ttk.Frame(window, padding=20)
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

    def save_and_close(*_):
        try:
            cards = max(2, min(12, int(cards_var.get())))
        except ValueError:
            cards = DEFAULTS["cards"]
        on_save({
            "sort": sort_keys[sort_names.index(sort_var.get())],
            "cards": cards,
            "camera": camera_var.get().strip() or "0",
            "port": port_values[list(port_labels.values()).index(port_var.get())],
            "board_name": board_name_var.get().strip() or DEFAULTS["board_name"],
            "mic_sensitivity": sensitivity_var.get(),
            "hints": hints_var.get(),
            "window_size": round(size_var.get(), 2),
        })
        window.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=row, column=0, columnspan=2, pady=(18, 0))
    save_button = ttk.Button(buttons, text="저장", command=save_and_close, width=12)
    save_button.pack(side="left", padx=6)
    ttk.Button(buttons, text="취소", command=window.destroy, width=12).pack(side="left", padx=6)
    save_button.focus_set()
    window.bind("<Return>", save_and_close)
    window.bind("<Escape>", lambda _: window.destroy())


def launcher(settings, sorts, ports=()):
    """시작 화면: [카메라 실행] [설정] [종료].
    [설정]에서 저장하면 settings.json 에 저장하고 시작 화면으로 돌아온다.
    [카메라 실행]을 누르면 그때의 설정을, [종료]를 누르거나 창을 닫으면 None 을 돌려준다.
    sorts: {"bubble": SortMethod, ...}, ports: [(포트 이름, 설명), ...]"""
    import tkinter as tk
    from tkinter import ttk

    current = dict(settings)
    root = tk.Tk()
    root.title("카드 정렬 확인")
    root.resizable(False, False)
    _use_korean_font(root)

    frame = ttk.Frame(root, padding=24)
    frame.grid()
    ttk.Label(frame, text="카드 정렬 확인", font=(None, 18, "bold")).grid(row=0, column=0, columnspan=3, pady=(0, 10))
    summary_var = tk.StringVar(value=summary(current, sorts))
    ttk.Label(frame, textvariable=summary_var, foreground="#444", justify="center") \
        .grid(row=1, column=0, columnspan=3, pady=(0, 18))

    result = {}

    def run_camera(*_):
        result.update(current)
        root.destroy()

    def saved(chosen):
        current.update(chosen)
        save(current)
        summary_var.set(summary(current, sorts))

    def open_settings():
        window = tk.Toplevel(root)
        window.transient(root)
        _form(window, current, sorts, ports, saved)
        _center(window, root)
        window.grab_set()  # 설정 창이 열려 있는 동안 시작 화면은 누르지 못하게 한다

    start_button = ttk.Button(frame, text="카메라 실행", command=run_camera, width=14)
    start_button.grid(row=2, column=0, padx=6, ipady=6)
    ttk.Button(frame, text="설정", command=open_settings, width=10).grid(row=2, column=1, padx=6, ipady=6)
    ttk.Button(frame, text="종료", command=root.destroy, width=10).grid(row=2, column=2, padx=6, ipady=6)
    start_button.focus_set()
    root.bind("<Return>", run_camera)
    root.bind("<Escape>", lambda _: root.destroy())

    _center(root)
    root.mainloop()
    return result or None
