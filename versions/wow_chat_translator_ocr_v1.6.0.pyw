# -*- coding: utf-8 -*-
"""
WoW 채팅 실시간 번역 오버레이 (OCR 캡처판, v3-ocr)
------------------------------------------------
* WoWChatLog.txt 파일은 게임이 /reload 또는 로그아웃 시점에만 디스크에 flush하기
  때문에, 파일을 tail 하는 방식으로는 진짜 실시간 번역이 불가능합니다.
* 이 버전은 파일 대신, 지정한 화면 영역(게임 채팅창)을 주기적으로 스크린샷 →
  OCR로 텍스트를 추출 → 새로 나타난 줄만 번역해서 오버레이에 표시합니다.

사용법:
  1) pip install PySide6 langdetect mss pillow pytesseract requests pynput deep-translator
     (deep-translator는 선택: Gemini 한도 초과 시 구글/마이메모리로 자동 대체하는 데 사용)
  2) Tesseract-OCR 설치 (Windows용 설치 파일):
       https://github.com/UB-Mannheim/tesseract/wiki
     설치 시 "Additional language data" 에서 Korean(kor) 꼭 체크할 것.
     설치 경로를 PATH에 안 넣었다면, 위젯 우클릭 → "Tesseract 경로 설정..." 에서
     tesseract.exe 위치를 직접 지정.
  3) 이 파일을 더블클릭 실행 (.pyw 라서 콘솔 창 안 뜸)
  4) 위젯 우클릭 → "채팅창 영역 추가..." → 게임 채팅 프레임을 드래그로 선택
     (이 오버레이 위젯 자체와 겹치지 않게, 게임의 순수 채팅창 텍스트 부분만 선택할 것)
     채팅창이 여러 개(예: 일반 채팅 + 길드/파티 별도 창)라면 "채팅창 영역 추가..."를
     원하는 만큼 반복해서 영역을 계속 추가하면 됩니다. 각 영역이 독립적으로 캡처됩니다.
  5) 번역 설정 (필수): 번역은 Gemini API만 사용합니다.
       https://aistudio.google.com 에서 구글 계정으로 로그인 → "Get API key" 클릭,
       카드 등록 없이 즉시 발급 (무료, 하루 요청 제한 있음) → 우클릭 → 번역 설정 →
       "Gemini API 키 설정..." 에서 입력
  6) 우클릭 → "감시 시작"
  7) (선택) 우클릭 → "M4 누르고 있으면 H키 자동입력" 체크하면, 마우스 M4(사이드/
     뒤로가기 버튼)를 누르고 있는 동안 게임에 H키가 계속 자동 입력됩니다.
     설정은 저장되어 다음 실행 시에도 켜져있던 상태 그대로 자동 시작됩니다.
  8) (선택) 우클릭 → "클릭 통과 모드" 체크(또는 Ctrl+Alt+L 단축키)하면 오버레이가
     마우스 클릭을 그대로 게임으로 통과시켜 조작을 방해하지 않습니다. 같은
     단축키로 언제든 다시 끌 수 있고, 재시작 시 항상 꺼진 상태로 시작합니다.
  9) (선택) 자동 클릭(연타): Ctrl+5 로 시작/중지합니다. 상단 표시줄의 ⌨ 아이콘이
     녹색이면 켜진 상태, 회색이면 꺼진 상태입니다. 연타 키/속도는 우클릭 →
     "자동 클릭(연타)" 메뉴에서 바꿀 수 있고, 재시작 시 항상 꺼진 상태로
     시작합니다 (오작동 방지).

주의:
  * OCR 인식률은 게임 폰트/배경/글자색에 따라 편차가 있습니다. 오탈자가 섞여
    들어올 수 있고, 이 경우 문장 파싱에 실패한 줄은 그냥 무시됩니다.
  * 채팅창 위치/크기를 바꾸면 "채팅창 영역 전체 초기화" 후 다시 추가해야 합니다.
  * 영역이 많을수록 캡처+OCR 부하가 늘어나니, 꼭 필요한 채팅창만 추가하세요.
  * Gemini 무료 키는 분당/일일 요청 제한이 있어, 한도를 넘으면 잠시 동안 구글 →
    마이메모리 순으로 자동 대체됩니다 (하단에 안내 문구가 뜹니다).
"""

import sys
import os
import re
import time
import random
import ctypes
import itertools
import difflib
import threading
import shutil
import subprocess
import html
import unicodedata
import faulthandler
import traceback
# ------------------------------------------------------------------
# 실행 환경 부트스트랩
#  .pyw 를 더블클릭하면 Windows 가 "기본 연결 프로그램"의 파이썬으로 실행하는데, PC 에 파이썬이
#  여러 개(또는 새 버전)가 깔려 있으면 PySide6 등이 없는 파이썬이 잡혀서 아무 반응 없이 꺼진다.
#  (바로가기는 특정 pythonw.exe 를 직접 지정하므로 멀쩡히 실행됨)
#  → 필수 패키지가 없으면: ① 패키지가 설치된 다른 파이썬을 찾아 그걸로 다시 실행
#                           ② 없으면 현재 파이썬에 자동 설치(확인 후) 한 뒤 다시 실행
#                           ③ 그래도 안 되면 원인을 메시지 상자로 알려줌
# ------------------------------------------------------------------
_BOOT_PKGS = [("PySide6", "PySide6"), ("langdetect", "langdetect"), ("requests", "requests"),
              ("mss", "mss"), ("PIL", "pillow"), ("pytesseract", "pytesseract"), ("pynput", "pynput")]
_BOOT_CRITICAL = {"PySide6", "langdetect", "requests"}
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def _boot_missing(mods=_BOOT_PKGS):
    import importlib.util
    out = []
    for mod, pkg in mods:
        try:
            if importlib.util.find_spec(mod) is None:
                out.append((mod, pkg))
        except Exception:
            out.append((mod, pkg))
    return out


def _boot_msgbox(text, title="WoW 채팅 번역기", flags=0x40):
    try:
        return ctypes.windll.user32.MessageBoxW(0, text, title, flags | 0x40000)  # TOPMOST
    except Exception:
        return 0


def _boot_candidates():
    import glob
    cands = []
    pf = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")]
    local = os.environ.get("LOCALAPPDATA", "")
    pats = [os.path.join(local, "Programs", "Python", "Python3*", "pythonw.exe")] if local else []
    pats += [os.path.join(p, "Python3*", "pythonw.exe") for p in pf if p]
    pats += [r"C:\Python3*\pythonw.exe"]
    for pat in pats:
        cands += sorted(glob.glob(pat), reverse=True)
    for name in ("pythonw", "python"):
        p = shutil.which(name)
        if p:
            cands.append(p)
    try:  # py 런처에 등록된 파이썬 목록
        r = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=10, creationflags=_NO_WINDOW,
                           stdin=subprocess.DEVNULL)
        for line in (r.stdout or "").splitlines():
            m = re.search(r"([A-Za-z]:\\.*?python[w]?\.exe)", line, re.I)
            if m:
                cands.append(m.group(1))
    except Exception:
        pass
    seen, out = set(), []
    cur = os.path.normcase(os.path.abspath(sys.executable))
    for c in cands:
        w = os.path.join(os.path.dirname(c), "pythonw.exe")
        exe = w if os.path.isfile(w) else c      # 창 안 뜨는 pythonw 우선
        key = os.path.normcase(os.path.abspath(exe))
        if key in seen or key == cur or not os.path.isfile(exe):
            continue
        seen.add(key)
        out.append(exe)
    return out


def _boot_relaunch(exe):
    env = dict(os.environ, WCT_BOOT="1")
    subprocess.Popen([exe, os.path.abspath(__file__)] + sys.argv[1:],
                     cwd=os.path.dirname(os.path.abspath(__file__)), env=env, creationflags=_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _bootstrap_environment():
    if sys.platform != "win32":
        return
    missing = _boot_missing()
    if not missing:
        return
    critical = [m for m in missing if m[0] in _BOOT_CRITICAL]
    try:
        if not os.environ.get("WCT_BOOT"):
            probe = "import " + ",".join(m for m, _ in _BOOT_PKGS)
            for exe in _boot_candidates():
                try:
                    if subprocess.run([exe, "-c", probe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, timeout=30,
                                      creationflags=_NO_WINDOW).returncode == 0:
                        _boot_relaunch(exe)
                        sys.exit(0)
                except subprocess.TimeoutExpired:
                    continue
                except OSError:
                    continue
    except SystemExit:
        raise
    except Exception:
        pass
    if not critical:
        return  # 선택 패키지(OCR 등)만 없으면 프로그램 안에서 안내하므로 그대로 진행
    pkgs = [p for _, p in missing]
    if os.environ.get("WCT_BOOT") == "pip":
        _boot_msgbox("필수 패키지 설치 후에도 실행에 실패했습니다.\n\n사용 중인 파이썬:\n" + sys.executable +
                     "\n\n없는 패키지: " + ", ".join(pkgs) + "\n\n명령 프롬프트에서 아래를 실행해 보세요:\n"
                     "\"" + sys.executable.replace("pythonw.exe", "python.exe") + "\" -m pip install " + " ".join(pkgs),
                     flags=0x10)
        sys.exit(1)
    ans = _boot_msgbox("이 파이썬에는 필요한 패키지가 없습니다.\n\n" + sys.executable + "\n\n없는 패키지: " +
                       ", ".join(pkgs) + "\n\n지금 자동으로 설치할까요? (수 분 걸릴 수 있고, 끝나면 자동으로 다시 실행됩니다)",
                       flags=0x24)  # YES/NO + 물음표
    if ans != 6:
        sys.exit(1)
    py = os.path.join(os.path.dirname(sys.executable), "python.exe")
    py = py if os.path.isfile(py) else sys.executable
    try:
        r = subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check"] + pkgs,
                           capture_output=True, text=True, timeout=1800, creationflags=_NO_WINDOW,
                           stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            _boot_msgbox("패키지 설치에 실패했습니다.\n\n" + (r.stderr or r.stdout or "")[-600:], flags=0x10)
            sys.exit(1)
    except Exception as e:
        _boot_msgbox(f"패키지 설치 중 오류: {e}", flags=0x10)
        sys.exit(1)
    env = dict(os.environ, WCT_BOOT="pip")
    subprocess.Popen([sys.executable, os.path.abspath(__file__)] + sys.argv[1:],
                     cwd=os.path.dirname(os.path.abspath(__file__)), env=env, creationflags=_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sys.exit(0)


def _boot_log(text):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "launch.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + text + "\n")
    except Exception:
        pass


try:
    _boot_log(f"launch  exe={sys.executable}  py={sys.version.split()[0]}  boot={os.environ.get('WCT_BOOT', '')}")
    _bootstrap_environment()
except SystemExit:
    raise
except BaseException:
    import traceback as _tb
    _boot_log("부트스트랩 오류\n" + _tb.format_exc())
    _boot_msgbox("시작 준비 중 오류가 났습니다. 같은 폴더의 launch.log 를 확인해 주세요.\n\n" + _tb.format_exc()[-500:], flags=0x10)
    sys.exit(1)

import requests
from collections import deque
from concurrent.futures import ThreadPoolExecutor, Future
from functools import lru_cache
import queue

try:
    from deep_translator import GoogleTranslator, MyMemoryTranslator
except Exception:
    GoogleTranslator = None
    MyMemoryTranslator = None

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QFileDialog, QMenu, QSizeGrip, QInputDialog,
    QPushButton, QLineEdit, QStyledItemDelegate, QColorDialog, QFontDialog, QComboBox, QMessageBox,
    QDialog, QDialogButtonBox, QFormLayout, QSlider, QCheckBox, QGridLayout
)
from PySide6.QtCore import Qt, QThread, QObject, Signal, QSettings, QPoint, QSize, QRect, QTimer
from PySide6.QtGui import (
    QColor, QAction, QActionGroup, QPainter, QPen, QTextDocument,
    QAbstractTextDocumentLayout, QFont, QFontDatabase, QRegion, QPainterPath,
)

from langdetect import detect_langs, DetectorFactory

DetectorFactory.seed = 0

try:
    import mss
    from PIL import Image, ImageOps, ImageChops
    import pytesseract
    OCR_LIBS_OK = True
    OCR_IMPORT_ERROR = ""
except Exception as _e:
    OCR_LIBS_OK = False
    OCR_IMPORT_ERROR = str(_e)

# OpenCV 적응형 이진화는 "실험적 전처리" 옵션으로만 제공 (기본 꺼짐). 없어도
# 프로그램은 정상 동작 — 있으면 메뉴에 옵션이 나타남. 설치: pip install
# opencv-python numpy
try:
    import cv2
    import numpy as np
    CV2_OK = True
except Exception:
    CV2_OK = False

try:
    from pynput import mouse as pynput_mouse
    from pynput import keyboard as pynput_keyboard
    from pynput.keyboard import Controller as KeyboardController
    PYNPUT_OK = True
    PYNPUT_IMPORT_ERROR = ""
except Exception as _e:
    PYNPUT_OK = False
    PYNPUT_IMPORT_ERROR = str(_e)

# --- WoW 등 게임용 하드웨어 스캔코드 기반 키 입력 ---
# pynput(및 대부분의 SendInput 래퍼)은 기본적으로 가상 키코드(VK) 방식으로 키를 보내는데,
# WoW는 타겟팅(마우스오버 타겟팅, 근처 적 타겟팅 등) 같은 일부 동작에서 이 방식의 입력을
# 물리 키 입력과 다르게 취급해 무시하는 경우가 있음. 실제 키보드가 보내는 것과 동일한
# 하드웨어 스캔코드(KEYEVENTF_SCANCODE)로 SendInput을 호출하면 물리 키 입력과 동일하게
# 인식된다. Windows 전용이며, 지원하지 않는 키는 None을 반환해 호출부에서 pynput으로
# 폴백하도록 함.
SCANCODE_INPUT_OK = False
if sys.platform == "win32":
    try:
        _PUL = ctypes.POINTER(ctypes.c_ulong)

        class _KeyBdInput(ctypes.Structure):
            _fields_ = [("wVk", ctypes.c_ushort),
                        ("wScan", ctypes.c_ushort),
                        ("dwFlags", ctypes.c_ulong),
                        ("time", ctypes.c_ulong),
                        ("dwExtraInfo", _PUL)]

        class _HardwareInput(ctypes.Structure):
            _fields_ = [("uMsg", ctypes.c_ulong),
                        ("wParamL", ctypes.c_short),
                        ("wParamH", ctypes.c_ushort)]

        class _MouseInput(ctypes.Structure):
            _fields_ = [("dx", ctypes.c_long),
                        ("dy", ctypes.c_long),
                        ("mouseData", ctypes.c_ulong),
                        ("dwFlags", ctypes.c_ulong),
                        ("time", ctypes.c_ulong),
                        ("dwExtraInfo", _PUL)]

        class _InputUnion(ctypes.Union):
            _fields_ = [("ki", _KeyBdInput),
                        ("mi", _MouseInput),
                        ("hi", _HardwareInput)]

        class _Input(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong),
                        ("ii", _InputUnion)]

        _INPUT_KEYBOARD = 1
        _KEYEVENTF_SCANCODE = 0x0008
        _KEYEVENTF_KEYUP = 0x0002
        _KEYEVENTF_UNICODE = 0x0004
        _user32 = ctypes.windll.user32

        # 미국식 QWERTY 배열 기준 하드웨어 스캔코드(세트 1)
        _SCANCODE_TABLE = {
            'a': 0x1E, 'b': 0x30, 'c': 0x2E, 'd': 0x20, 'e': 0x12, 'f': 0x21,
            'g': 0x22, 'h': 0x23, 'i': 0x17, 'j': 0x24, 'k': 0x25, 'l': 0x26,
            'm': 0x32, 'n': 0x31, 'o': 0x18, 'p': 0x19, 'q': 0x10, 'r': 0x13,
            's': 0x1F, 't': 0x14, 'u': 0x16, 'v': 0x2F, 'w': 0x11, 'x': 0x2D,
            'y': 0x15, 'z': 0x2C,
            '0': 0x0B, '1': 0x02, '2': 0x03, '3': 0x04, '4': 0x05, '5': 0x06,
            '6': 0x07, '7': 0x08, '8': 0x09, '9': 0x0A,
            ' ': 0x39, 'space': 0x39, 'enter': 0x1C, 'tab': 0x0F, 'esc': 0x01,
            'shift': 0x2A, 'ctrl': 0x1D, 'alt': 0x38,
        }

        def _scancode_for(key_str):
            k = key_str.lower() if isinstance(key_str, str) else key_str
            return _SCANCODE_TABLE.get(k)

        def send_scancode_key(key_str, hold_sec: float = 0.02):
            """물리 키보드와 동일한 하드웨어 스캔코드로 키를 눌렀다 뗌.
            지원하지 않는 키(테이블에 없는 문자 등)면 False를 반환하여
            호출부가 pynput 등 다른 방식으로 폴백할 수 있게 함."""
            scan = _scancode_for(key_str)
            if scan is None:
                return False
            extra = ctypes.c_ulong(0)
            down_ii = _InputUnion()
            down_ii.ki = _KeyBdInput(0, scan, _KEYEVENTF_SCANCODE, 0, ctypes.pointer(extra))
            down = _Input(_INPUT_KEYBOARD, down_ii)
            _user32.SendInput(1, ctypes.pointer(down), ctypes.sizeof(down))

            if hold_sec > 0:
                time.sleep(hold_sec)

            up_ii = _InputUnion()
            up_ii.ki = _KeyBdInput(0, scan, _KEYEVENTF_SCANCODE | _KEYEVENTF_KEYUP, 0, ctypes.pointer(extra))
            up = _Input(_INPUT_KEYBOARD, up_ii)
            _user32.SendInput(1, ctypes.pointer(up), ctypes.sizeof(up))
            return True

        def send_unicode_char(ch: str) -> bool:
            """문자 하나를 '유니코드 문자 입력'(VK_PACKET)으로 보냄.
            가상키/스캔코드 방식은 한/영 IME가 한글 모드면 영문자가 자모(ㅗㄷㅣㅣㅐ)로 조합돼 깨지지만,
            유니코드 입력은 IME를 거치지 않고 글자 그대로 들어간다 (한영 전환 불필요, 다국어도 동일)."""
            units = ch.encode("utf-16-le")
            codes = [units[i] | (units[i + 1] << 8) for i in range(0, len(units), 2)]
            extra = ctypes.c_ulong(0)
            events = []
            for code in codes:  # 서로게이트 페어(이모지 등)는 두 코드 단위를 차례로
                for flags in (_KEYEVENTF_UNICODE, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP):
                    ii = _InputUnion()
                    ii.ki = _KeyBdInput(0, code, flags, 0, ctypes.pointer(extra))
                    events.append(_Input(_INPUT_KEYBOARD, ii))
            arr = (_Input * len(events))(*events)
            return _user32.SendInput(len(events), arr, ctypes.sizeof(_Input)) == len(events)

        def get_foreground_window_title():
            """현재 전경(포커스)에 있는 창의 제목을 반환. 실패 시 빈 문자열."""
            try:
                hwnd = _user32.GetForegroundWindow()
                if not hwnd:
                    return ""
                length = _user32.GetWindowTextLengthW(hwnd)
                buff = ctypes.create_unicode_buffer(length + 1)
                _user32.GetWindowTextW(hwnd, buff, length + 1)
                return buff.value
            except Exception:
                return ""

        FOCUS_CHECK_OK = True
        SCANCODE_INPUT_OK = True
    except Exception:
        SCANCODE_INPUT_OK = False
        FOCUS_CHECK_OK = False
else:
    FOCUS_CHECK_OK = False

# --- 게임 쪽 프레임/입력 끊김 줄이기 ---
# 1) Tesseract(OpenMP)가 모든 코어를 한꺼번에 잡아먹지 않게 프로세스당 1스레드로 제한
# 2) tesseract.exe 자식 프로세스만 '보통 이하' 우선순위로 실행 (프로그램 자체 UI/입력 스레드는
#    보통 우선순위 그대로라 창/다이얼로그가 굼떠지지 않음. CPU가 모자랄 때만 게임이 우선)
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
if sys.platform == "win32" and "pytesseract" in globals():
    try:
        _orig_subprocess_args = pytesseract.pytesseract.subprocess_args

        def _low_priority_subprocess_args(include_stdout=True):
            kwargs = _orig_subprocess_args(include_stdout)
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | 0x00004000  # BELOW_NORMAL_PRIORITY_CLASS
            return kwargs

        pytesseract.pytesseract.subprocess_args = _low_priority_subprocess_args
    except Exception:
        pass

# 오버레이 고정 색 (막대바 배경 / 목록 배경 / 기본 글자색) - 색상 테마 기능은 제거됨
OVERLAY_BAR_RGB = (28, 18, 38)
OVERLAY_LIST_RGB = (18, 11, 26)
OVERLAY_TEXT_COLOR = "#f0f0f0"

# 채널별 글자색 (블리자드 기본 채팅 색상 참고: 길드=녹색, 파티=하늘색,
# 공격대=주황, 귓속말=분홍/보라, 외침=빨강, 그 외(채팅/일반)는 무난한 회백색)
CHANNEL_COLORS = [
    (("길드",), "#40e070"),
    (("파티",), "#9fd3ff"),
    (("공격대", "공대", "레이드"), "#ff8c30"),
    (("귓속말", "속삭임", "whisper", "uaha", "속닥"), "#ff8cff"),
    (("외침", "yell"), "#ff5c5c"),
    (("거래", "trade"), "#ffe066"),
]


def channel_color(channel: str) -> str:
    """채널 이름 문자열을 보고 색상(hex)을 골라줌. 못 찾으면 기본 회백색."""
    ch = (channel or "").lower()
    for keywords, color in CHANNEL_COLORS:
        if any(kw.lower() in ch for kw in keywords):
            return color
    return "#d0d0d0"

# 와우 표준 직업 색상(블리자드 공식 직업 색상 코드). 여러 이름/영문 표기를
# 같은 직업으로 인식하도록 별칭을 넉넉하게 넣어둠.
WOW_CLASS_COLORS = {
    "전사": "#C69B6D", "warrior": "#C69B6D",
    "성기사": "#F48CBA", "paladin": "#F48CBA",
    "사냥꾼": "#AAD372", "hunter": "#AAD372",
    "도적": "#FFF468", "rogue": "#FFF468",
    "사제": "#FFFFFF", "priest": "#FFFFFF",
    "죽음의기사": "#C41E3B", "죽기": "#C41E3B", "deathknight": "#C41E3B", "dk": "#C41E3B",
    "주술사": "#0070DE", "shaman": "#0070DE",
    "마법사": "#69CCF0", "mage": "#69CCF0",
    "흑마법사": "#9482C9", "warlock": "#9482C9",
    "수도사": "#00FF96", "monk": "#00FF96",
    "드루이드": "#FF7D0A", "druid": "#FF7D0A",
    "악마사냥꾼": "#A330C9", "demonhunter": "#A330C9", "dh": "#A330C9",
    "기원사": "#33937F", "evoker": "#33937F",
}


def normalize_class_name(name: str):
    """사용자가 입력한 직업 이름(한글/영문/약어, 공백 무시)을
    WOW_CLASS_COLORS의 표준 키로 정규화."""
    key = (name or "").strip().lower().replace(" ", "")
    return key if key in WOW_CLASS_COLORS else None

# 자동 감지된 픽셀색은 화면 배경/압축 등으로 살짝 탁해지거나 튈 수 있어서,
# 정확한 원본 hex를 그대로 쓰는 대신 13개 직업 고유색 중 가장 가까운 색으로
# "스냅"시켜서 사용한다. 그러면 조금 washed-out 되거나 튀어도 항상 깨끗한
# 정식 직업색으로 표시됨.
_UNIQUE_CLASS_COLORS = sorted(set(WOW_CLASS_COLORS.values()))


# 직업색 hex -> 한글 대표 직업명 (파일에는 항상 한글 직업명으로 기록)
CLASS_HEX_TO_KO = {}
for _k, _v in WOW_CLASS_COLORS.items():
    if not _k.isascii() and _v not in CLASS_HEX_TO_KO:
        CLASS_HEX_TO_KO[_v] = _k


def class_key_to_ko(key: str) -> str:
    """직업 키(한글/영문 별칭 아무거나)를 한글 대표명으로. 모르면 그대로."""
    return CLASS_HEX_TO_KO.get(WOW_CLASS_COLORS.get(key), key)


NICKNAME_FILE_NAME = "닉네임_직업.txt"
NICKNAME_FILE_HEADER = (
    "# 닉네임=직업 (한 줄에 하나)\n"
    "# 채팅에서 처음 보는 닉네임의 직업(이름 색)을 프로그램이 자동으로 기록합니다.\n"
    "# 이미 적혀 있는 닉네임은 덮어쓰지 않으니, 틀린 건 직접 고쳐두면 그대로 유지돼요.\n"
    "# 지우면 다음에 그 닉네임을 볼 때 다시 자동으로 기록됩니다.\n"
)


def nickname_file_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), NICKNAME_FILE_NAME)


def load_nickname_file(path: str):
    """파일을 읽어 {소문자 닉네임: 직업키} 반환. 파일이 없으면 None."""
    result = {}
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                name, cls = line.split("=", 1)
                name = name.strip().lower()
                key = normalize_class_name(cls)
                if name and key:
                    result[name] = key
    except FileNotFoundError:
        return None
    except Exception:
        return result
    return result


def snap_to_nearest_class_color(hexcolor: str) -> str:
    """hexcolor(#rrggbb)를 13개 직업 고유색 중 가장 가까운 것으로 스냅.
    사람 눈의 인지 특성을 살짝 반영한 redmean 공식으로 거리 계산."""
    try:
        r = int(hexcolor[1:3], 16)
        g = int(hexcolor[3:5], 16)
        b = int(hexcolor[5:7], 16)
    except (ValueError, IndexError):
        return hexcolor
    best_color = hexcolor
    best_dist = None
    for cand in _UNIQUE_CLASS_COLORS:
        cr = int(cand[1:3], 16)
        cg = int(cand[3:5], 16)
        cb = int(cand[5:7], 16)
        rmean = (r + cr) / 2
        dr, dg, db = r - cr, g - cg, b - cb
        dist = (2 + rmean / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rmean) / 256) * db * db
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_color = cand
    return best_color

SENDER_HILITE_ROLE = Qt.UserRole + 1  # 리스트 항목에 저장하는 (start, end, color_hex) 또는 None

SETTINGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".wow_chat_translator")
os.makedirs(SETTINGS_DIR, exist_ok=True)
SETTINGS_PATH = os.path.join(SETTINGS_DIR, "settings_ocr.ini")


def get_settings() -> QSettings:
    return QSettings(SETTINGS_PATH, QSettings.IniFormat)


# ------------------------------------------------------------------
# 버전 관리 / 자동 업데이트 / 롤백
#  - 새 버전을 올릴 때: 이 파일의 APP_VERSION 만 올려서 GitHub main 에 푸시.
#  - 실행 후 8초 뒤 백그라운드에서 GitHub 파일을 1회 확인(ETag → 바뀐 게 없으면 304, 본문 0바이트).
#    새 버전이면 받아서 검증만 해두고, "다음 실행 때" 교체 (게임 중에 갑자기 바뀌지 않음).
#  - 버전별 파일은 GitHub 저장소의 versions/ 폴더에 둠 (wow_chat_translator_ocr_v1.0.0.pyw 형식).
#    우클릭 메뉴에서 그 목록을 받아 원하는 버전으로 되돌릴 수 있음 (PC에는 따로 보관하지 않음).
# ------------------------------------------------------------------
APP_VERSION = "1.6.0"
UPDATE_RAW_URL = ("https://raw.githubusercontent.com/tunup001-bot/wow-chat-translator/"
                  "main/wow_chat_translator_ocr.pyw")
SELF_PATH = os.path.abspath(__file__)
VERSIONS_API_URL = ("https://api.github.com/repos/tunup001-bot/wow-chat-translator/"
                    "contents/versions")
PENDING_UPDATE_PATH = os.path.join(SETTINGS_DIR, "update_pending.pyw")
VERSION_FILE_PREFIX = "wow_chat_translator_ocr_v"
_VERSION_RE = re.compile(r'^APP_VERSION\s*=\s*["\']([0-9][0-9A-Za-z.\-]*)["\']', re.M)


def version_key(ver: str):
    parts = [int(p) if p.isdigit() else 0 for p in re.split(r'[.\-]', ver or "")]
    return tuple((parts + [0, 0, 0, 0])[:4])


def validate_update_source(text: str):
    """받은 소스가 정상으로 보이면 그 버전 문자열, 아니면 None.
    (크기/핵심 클래스/버전 표기/문법 검사 - 깨진 파일로 덮어쓰는 사고 방지)"""
    try:
        if len(text) < 50000 or "class ChatOverlayWidget" not in text:
            return None
        m = _VERSION_RE.search(text)
        if not m:
            return None
        compile(text, "update", "exec")
        return m.group(1)
    except Exception:
        return None


def install_file_over_self(src_path: str):
    tmp = SELF_PATH + ".new"
    shutil.copyfile(src_path, tmp)
    os.replace(tmp, SELF_PATH)  # 같은 폴더 내 원자적 교체


def install_text_over_self(text: str):
    tmp = SELF_PATH + ".new"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, SELF_PATH)


_HTTP_HEADERS = {"User-Agent": "wow-chat-translator-updater"}


def fetch_remote_versions():
    """GitHub 저장소 versions/ 폴더의 [(버전, 다운로드URL)] 최신순."""
    resp = requests.get(VERSIONS_API_URL, headers=dict(_HTTP_HEADERS, Accept="application/vnd.github+json"),
                        timeout=10)
    if resp.status_code == 404:
        return []
    resp.raise_for_status()
    out = []
    for item in resp.json():
        name = item.get("name", "")
        if (item.get("type") == "file" and name.startswith(VERSION_FILE_PREFIX)
                and name.endswith(".pyw") and item.get("download_url")):
            out.append((name[len(VERSION_FILE_PREFIX):-4], item["download_url"]))
    out.sort(key=lambda t: version_key(t[0]), reverse=True)
    return out


def download_version_source(url: str) -> str:
    """되돌릴 버전 소스 다운로드 + 검증 (옛 버전은 APP_VERSION 이 없을 수 있어 버전 표기는 요구하지 않음)."""
    resp = requests.get(url, headers=_HTTP_HEADERS, timeout=20)
    resp.raise_for_status()
    text = resp.content.decode("utf-8-sig")
    if len(text) < 50000 or "class ChatOverlayWidget" not in text:
        raise ValueError("받은 파일 검증 실패")
    compile(text, "rollback", "exec")
    return text


class BackgroundCall(QThread):
    """함수를 백그라운드에서 한 번 실행하고 done(결과, 오류문자열) 로 알림."""
    done = Signal(object, str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def run(self):
        try:
            self.done.emit(self._fn(), "")
        except Exception as e:
            self.done.emit(None, str(e)[:80])


_BG_KEEP = set()  # 실행 중인 스레드가 (대화상자가 먼저 닫혀도) 파괴되지 않게 참조 유지


def start_background(fn, on_done):
    th = BackgroundCall(fn)
    th.done.connect(on_done)
    _BG_KEEP.add(th)
    th.finished.connect(lambda t=th: _BG_KEEP.discard(t))
    th.start()
    return th


# ------------------------------------------------------------------
# 다이얼로그 헬퍼: 투명/프레임 없는 오버레이 창을 부모로 삼지 않고(부모가 반투명 Tool 창이면
# 일부 환경에서 클릭/이동이 먹통이 되거나 네이티브 파일창이 튕김) 항상 위에 뜨는 독립 창으로 띄움.
# ------------------------------------------------------------------
def _on_top(dlg):
    dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    return dlg


def _input_dialog(title, label):
    dlg = _on_top(QInputDialog(None))
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    return dlg


def ask_text(title, label, text=""):
    dlg = _input_dialog(title, label)
    dlg.setInputMode(QInputDialog.TextInput)
    dlg.setTextValue(text)
    dlg.resize(460, dlg.sizeHint().height())
    ok = bool(dlg.exec())
    return dlg.textValue(), ok


def ask_multiline(title, label, text=""):
    dlg = _input_dialog(title, label)
    dlg.setOption(QInputDialog.UsePlainTextEditForTextInput, True)
    dlg.setTextValue(text)
    dlg.resize(560, 380)
    ok = bool(dlg.exec())
    return dlg.textValue(), ok


def ask_int(title, label, value=0, minimum=-2147483647, maximum=2147483647, step=1):
    dlg = _input_dialog(title, label)
    dlg.setInputMode(QInputDialog.IntInput)
    dlg.setIntRange(minimum, maximum)
    dlg.setIntStep(step)
    dlg.setIntValue(value)
    ok = bool(dlg.exec())
    return dlg.intValue(), ok


def ask_double(title, label, value=0.0, minimum=-2147483647.0, maximum=2147483647.0, decimals=1):
    dlg = _input_dialog(title, label)
    dlg.setInputMode(QInputDialog.DoubleInput)
    dlg.setDoubleDecimals(decimals)
    dlg.setDoubleRange(minimum, maximum)
    dlg.setDoubleValue(value)
    ok = bool(dlg.exec())
    return dlg.doubleValue(), ok


def ask_item(title, label, items, current=0, editable=False):
    dlg = _input_dialog(title, label)
    dlg.setComboBoxItems(list(items))
    dlg.setComboBoxEditable(editable)
    if 0 <= current < len(items):
        dlg.setTextValue(items[current])
    ok = bool(dlg.exec())
    return dlg.textValue(), ok


def ask_yes_no(title, text) -> bool:
    box = _on_top(QMessageBox(QMessageBox.Question, title, text, QMessageBox.Yes | QMessageBox.No, None))
    return box.exec() == QMessageBox.Yes


def ask_color(initial, title):
    dlg = _on_top(QColorDialog(initial, None))
    dlg.setWindowTitle(title)
    return dlg.selectedColor() if dlg.exec() else QColor()


def ask_font(initial, title):
    dlg = _on_top(QFontDialog(initial, None))
    dlg.setWindowTitle(title)
    ok = bool(dlg.exec())
    return dlg.selectedFont(), ok


def ask_open_file(title, start_dir, name_filter) -> str:
    """Qt 자체 파일 선택창 사용 (Windows 네이티브 창은 셸 확장 DLL 때문에 튕기는 경우가 있음)."""
    dlg = _on_top(QFileDialog(None, title, start_dir or "", name_filter))
    dlg.setFileMode(QFileDialog.ExistingFile)
    dlg.setOption(QFileDialog.DontUseNativeDialog, True)
    dlg.resize(760, 480)
    if dlg.exec():
        files = dlg.selectedFiles()
        return files[0] if files else ""
    return ""


GEMINI_MODEL_PAID = "gemini-2.5-flash"
# 목록 새로고침 전에 보여줄 기본 후보 (그 외 모델은 직접 입력하거나 '목록 불러오기'로 확인)
GEMINI_PRESETS = {
    "free": ["gemini-2.5-flash-lite", "gemini-2.5-flash"],
    "paid": ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"],
}


def fetch_gemini_model_ids(api_key: str):
    """내 API 키로 generateContent 가 가능한 gemini 모델 ID 목록."""
    resp = requests.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        params={"pageSize": 200},
        headers=dict(_HTTP_HEADERS, **{"x-goog-api-key": api_key}),
        timeout=10,
    )
    resp.raise_for_status()
    ids = set()
    for m in resp.json().get("models", []):
        name = (m.get("name") or "").replace("models/", "")
        if name.startswith("gemini") and "generateContent" in (m.get("supportedGenerationMethods") or []):
            ids.add(name)
    return sorted(ids)


class GeminiModelDialog(QDialog):
    """무료 키용 / 유료 키용 Gemini 모델을 각각 고르는 창.
    현재 요금제(메뉴 > Gemini 요금제)에 해당하는 모델이 실제로 사용된다."""

    def __init__(self, models: dict, api_key: str, current_tier: str):
        super().__init__(None)
        self.setWindowTitle("Gemini 모델 설정")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self._api_key = api_key
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "요금제별로 쓸 모델을 고르세요. 목록에 없으면 직접 입력해도 됩니다.\n"
            "실제 사용되는 모델은 현재 선택된 요금제(우클릭 → 번역 설정 → Gemini 요금제) 기준입니다."
        ))
        form = QFormLayout()
        self.combos = {}
        for tier, label in (("free", "무료 키 모델"), ("paid", "유료 키 모델")):
            cb = QComboBox()
            cb.setEditable(True)
            cb.setMinimumWidth(300)
            self._fill(cb, tier, models[tier])
            self.combos[tier] = cb
            form.addRow(label + (" (사용 중)" if tier == current_tier else ""), cb)
        lay.addLayout(form)
        self.refresh_btn = QPushButton("내 API 키로 사용 가능한 모델 목록 불러오기")
        self.refresh_btn.clicked.connect(self._refresh)
        lay.addWidget(self.refresh_btn)
        self.status = QLabel("")
        lay.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _fill(self, cb, tier, current, extra=()):
        seen, items = set(), []
        for m in list(GEMINI_PRESETS[tier]) + list(extra) + [current]:
            if m and m not in seen:
                seen.add(m)
                items.append(m)
        cb.clear()
        cb.addItems(items)
        cb.setCurrentText(current)

    def _refresh(self):
        if not self._api_key:
            self.status.setText("먼저 Gemini API 키를 설정하세요.")
            return
        self.refresh_btn.setEnabled(False)
        self.status.setText("불러오는 중...")
        start_background(lambda: fetch_gemini_model_ids(self._api_key), self._on_models)

    def _on_models(self, ids, err):
        self.refresh_btn.setEnabled(True)
        if err or not ids:
            self.status.setText(f"목록 불러오기 실패: {err or '결과 없음'}")
            return
        for tier, cb in self.combos.items():
            self._fill(cb, tier, cb.currentText().strip(), extra=ids)
        self.status.setText(f"{len(ids)}개 모델을 불러왔어요. 드롭다운에서 고르세요.")

    def selected_models(self) -> dict:
        defaults = {"free": GEMINI_MODEL, "paid": GEMINI_MODEL_PAID}
        return {t: (cb.currentText().strip() or defaults[t]) for t, cb in self.combos.items()}


def read_pending_version():
    try:
        with open(PENDING_UPDATE_PATH, "r", encoding="utf-8") as f:
            ver = validate_update_source(f.read())
        if ver and version_key(ver) > version_key(APP_VERSION):
            return ver
    except Exception:
        pass
    return None


def apply_pending_update(force: bool = False) -> bool:
    """받아둔 업데이트가 있으면 교체. 교체했으면 True."""
    if not os.path.isfile(PENDING_UPDATE_PATH):
        return False
    if not force and not get_settings().value("auto_update_enabled", True, bool):
        return False  # 자동 업데이트를 꺼둔 경우 '지금 적용'을 누를 때만
    applied = False
    try:
        if read_pending_version():
            install_file_over_self(PENDING_UPDATE_PATH)
            applied = True
    except Exception:
        applied = False
    try:
        os.remove(PENDING_UPDATE_PATH)
    except OSError:
        pass
    return applied


def restart_app():
    subprocess.Popen([sys.executable, SELF_PATH], cwd=os.path.dirname(SELF_PATH))


class UpdateCheckThread(QThread):
    """GitHub 의 최신 파일을 1회 확인하는 일회성 스레드 (폴링 없음).
    result(status, info): status = 'new'(info=새 버전) / 'latest' / 'error'(info=사유)"""
    result = Signal(str, str)

    def __init__(self, etag: str = "", force: bool = False):
        super().__init__()
        self.etag = etag
        self.force = force
        self.etag_out = ""

    def run(self):
        try:
            headers = {"User-Agent": "wow-chat-translator-updater"}
            if self.etag and not self.force:
                headers["If-None-Match"] = self.etag
            resp = requests.get(UPDATE_RAW_URL, headers=headers, timeout=10)
            if resp.status_code == 304:
                self.result.emit("latest", APP_VERSION)
                return
            resp.raise_for_status()
            text = resp.content.decode("utf-8-sig")
            ver = validate_update_source(text)
            if not ver:
                self.result.emit("error", "GitHub 파일에 APP_VERSION이 없거나 검증 실패")
                return
            if version_key(ver) > version_key(APP_VERSION):
                os.makedirs(SETTINGS_DIR, exist_ok=True)
                with open(PENDING_UPDATE_PATH, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                self.result.emit("new", ver)
            else:
                self.etag_out = resp.headers.get("ETag", "")
                self.result.emit("latest", ver)
        except Exception as e:
            self.result.emit("error", str(e)[:60])


# ------------------------------------------------------------------
# OCR로 뽑은 텍스트 한 줄 파싱
# 채팅창은 보통 타임스탬프 없이 다음 중 하나의 형태로 나타남:
#   1) "[채널] 이름: 메시지"
#   2) "[채널] [이름]: 메시지"  (채널+이름 모두 대괄호, 예: 파티/공대 채널)
#   3) "[이름]: 메시지"        (채널 없이, 자기 자신의 메시지 등)
#   4) "이름: 메시지"          (채널/대괄호 없음)
# 이름에는 영어/한글뿐 아니라 키릴 문자 등 어떤 언어든 올 수 있으므로,
# 공백/대괄호/콜론만 아니면 이름으로 허용 (OCR 오인식 감안해 느슨하게 매칭)
# NPC 대사("이름의 말:")는 "무대 책임자 후베르타", "장군 스틸스트라이크"처럼
# 띄어쓰기 있는 여러 단어 직함이 흔해서 이름 안에 공백을 허용해야 함
# ------------------------------------------------------------------
_NAME = r"[^\s\[\]:]{2,20}"
_NPC_NAME = r"[^\[\]:]{2,30}?"  # 공백 포함 허용, 비탐욕적으로 "의 말:" 직전까지만 매칭

# (패턴, NPC 대사 여부) — "이름의 말:"/"이름의 외침:"/"이름의 속삭임:" 형태를
# NPC/퀘스트 대사로 취급 (WoW에서 NPC가 소리내어 말하거나 외치거나 속삭일 때 쓰는 표현들)
CHAT_LINE_PATTERNS = [
    # [채널] [이름]: 메시지  (파티/공대 채널처럼 이름도 대괄호로 감싸는 경우)
    (re.compile(rf'^\[(?P<channel>[^\]:]{{1,15}})\]\s*\[(?P<sender>{_NAME})\]\s*:\s*(?P<msg>.+)$'), False),
    # [채널] 이름: 메시지
    (re.compile(rf'^\[(?P<channel>[^\]:]{{1,15}})\]\s*(?P<sender>{_NAME})\s*:\s*(?P<msg>.+)$'), False),
    # [이름]: 메시지  (채널 없이 이름만 대괄호 안에)
    (re.compile(rf'^\[(?P<sender>{_NAME})\]\s*:\s*(?P<msg>.+)$'), False),
    # 이름의 말/외침/속삭임: 메시지  (퀘스트 NPC 대사, 이름에 공백/직함 허용)
    (re.compile(rf'^(?P<sender>{_NPC_NAME})의\s*(?:말|외침|속삭임)\s*:\s*(?P<msg>.+)$'), True),
    # 이름: 메시지
    (re.compile(rf'^(?P<sender>{_NAME})\s*:\s*(?P<msg>.+)$'), False),
]


_SPACED_HANGUL_RE = re.compile(r'(?<![가-힣])((?:[가-힣] ){2,}[가-힣])(?![가-힣])')


def collapse_spaced_hangul(text: str) -> str:
    """OCR이 한글 이름/단어를 음절 하나하나마다 띄어 읽은 경우
    ('브 란 브 론 즈 비 어 드' -> '브란브론즈비어드')를 복구.
    한글 한 글자짜리 '단어'가 공백을 사이에 두고 3개 이상 연속되면
    (정상적인 한국어 문장에서는 드문 패턴이라) OCR 과다 띄어쓰기로 보고
    그 구간의 공백만 제거. 영어/숫자 등 다른 문자와 섞인 부분은 손대지 않음."""
    return _SPACED_HANGUL_RE.sub(lambda m: m.group(1).replace(' ', ''), text)


@lru_cache(maxsize=2048)
def clean_ocr_text(line: str) -> str:
    """OCR 특유의 중복 공백/잡음을 가볍게 정리해서 파싱·번역 정확도를 높임."""
    line = line.strip()
    # 탭/전각공백 등을 일반 공백으로, 연속 공백은 하나로
    line = re.sub(r'[\t\u3000]+', ' ', line)
    line = re.sub(r' {2,}', ' ', line)

    # 한글 이름/단어가 음절 단위로 다 띄어 읽힌 경우 복구 (예: NPC 이름)
    line = collapse_spaced_hangul(line)

    # 채팅창 오른쪽 끝 스크롤바나 프레임 테두리가 문장 맨 끝에 세로선(|)이나
    # 못 닫힌 괄호 하나로 잘못 인식되어 붙는 경우가 흔함
    # (예: "gg sir |" -> "gg sir — I", "ok now will die (" ). 문장이 이런
    # 기호 하나만으로 끝나는 경우는 실제 채팅에서 거의 없으므로, 줄 끝에
    # 홀로 남은 이런 기호는 내용이 아니라 UI 잡음으로 보고 제거한다.
    # (반드시 아래 "|" -> "I" 치환보다 먼저 해야 끝에 붙은 "|"가 "I"로
    # 둔갑하기 전에 제거됨)
    line = re.sub(r'\s*[|([]\s*$', '', line)
    # 마찬가지로 "gg sir - I", "gg sir | I"처럼 문장 끝에 대시/파이프 뒤
    # 알파벳 한 글자(주로 세로획 하나로 오독되는 I/i/l/L)만 덩그러니 붙는
    # 경우도 같은 종류의 테두리 잡음이라 제거.
    line = re.sub(r'(?<=\S)\s*[-|]\s*[IilL]\s*$', '', line)

    # WoW 채팅에는 실제로 파이프(|) 문자가 화면에 보일 일이 없어서(아이템 링크 코드는
    # 렌더링만 되고 텍스트로는 안 보임), OCR이 영문 대문자 "I"를 세로획 하나짜리
    # "|"로 잘못 읽는 경우가 흔함. 문맥상 |가 단독 단어("|"만 있거나 앞뒤가
    # 공백/구두점인 경우, 특히 대문자로 시작해야 하는 문장 첫머리나 "can/am/will/
    # 've/'ll/'m" 같은 1인칭 조동사 앞)로 나오면 "I"로 교정.
    line = re.sub(r'(?<![A-Za-z0-9])\|(?![A-Za-z0-9])', 'I', line)
    # 위 치환으로 문장 중간 "I can", "I'll" 등은 살아나지만, 원래 아이템/색상
    # 코드가 살아남은 극히 드문 경우까지 덮어쓸 순 없으므로 최소한의 범위로만 적용

    return line


@lru_cache(maxsize=2048)
def looks_like_wrapped_continuation(line: str) -> bool:
    """콜론 기반 헤더("이름:")가 없는 줄이, 채팅창에서 길어서 줄바꿈된 직전
    메시지의 나머지 부분일 가능성이 있는지 판별. 시스템 로그/잡음으로 보이면
    False (섣불리 이어붙이지 않음).

    이전에는 글자 2개 이상이면 무조건 이어붙였는데, 그러다 보니 화면 다른
    부분의 짧은 OCR 잡음("a IESs" 같은)까지 직전 메시지 뒤에 붙어서
    "r u ok? a IESs"처럼 원문 자체가 오염되고 번역도 엉뚱하게 나오는 문제가
    있었음. 진짜 줄바꿈된 문장은 보통 단어 여러 개짜리 정상적인 길이를
    가지므로, 너무 짧거나 평균 단어 길이가 비정상적으로 짧은 줄은 잡음으로
    보고 이어붙이지 않음."""
    if ':' in line:
        return False  # 헤더를 놓쳤을 가능성 -> 이어붙이지 말고 그냥 미인식 처리
    if is_system_message(line):
        return False
    stripped = line.strip()
    letters = sum(1 for c in stripped if c.isalpha())
    if letters < 4:
        return False
    if len(stripped) < 6:
        return False
    words = stripped.split()
    if words:
        avg_word_len = sum(len(w) for w in words) / len(words)
        if avg_word_len < 3:
            return False
    # 와우 감정표현/시스템 로그 한 줄("Darkromance가 Bepcace를 껴안습니다.")은
    # 콜론이 없어서 위 검사들은 통과하지만, 실제로는 직전의 외국어 채팅과
    # 무관한 별도의 줄임. 이런 줄은 거의 항상 한국어 격식체 종결어미
    # (~습니다/~합니다 등)로 끝나므로 그 신호로 걸러냄. 진짜 줄바꿈된 채팅은
    # 이런 문어체 종결어미로 끝나는 경우가 드물어 오탐 위험이 낮음.
    tail_check = stripped.rstrip('.!?,·… ')
    if len(tail_check) >= 6 and tail_check[-1] == '다':
        tail = tail_check[-5:]
        for ending in ("습니다", "였습니다", "했습니다", "됐습니다", "입니다", "합니다"):
            cmp_len = min(5, len(ending))
            if difflib.SequenceMatcher(None, tail[-cmp_len:], ending[-cmp_len:]).ratio() >= 0.55:
                return False
    return True


@lru_cache(maxsize=2048)
def parse_line(line: str):
    line = line.strip()
    if not line:
        return None
    for pattern, is_npc in CHAT_LINE_PATTERNS:
        m = pattern.match(line)
        if not m:
            continue
        groups = m.groupdict()
        sender = groups.get('sender', '').strip()
        msg = groups.get('msg', '').strip()
        channel = (groups.get('channel') or '채팅').strip()
        if not msg or not sender:
            continue
        return channel, sender, msg, is_npc
    return None


# ------------------------------------------------------------------
# WoW 클라이언트가 채팅창에 함께 찍는 "시스템 로그" 문구들
# (버프/디버프 획득·소멸, 퀘스트, 화폐/전리품, 명성/평판, 칭호, 레벨업 등)
# 이런 줄은 "이름: 메시지" 정규식에 우연히 걸려서 채팅으로 오인식되기 쉽고,
# 이미 클라이언트 언어(한국어)라 번역도 안 되니 OCR 오탈자만 화면에 그대로
# 노출되는 문제가 있음 -> parse는 성공하더라도 아래 패턴과 유사하면 통째로 무시.
# ------------------------------------------------------------------
SYSTEM_MESSAGE_PATTERNS = [
    "새로운 지속효과를 익혔습니다",
    "새로운 부정적 효과를 얻었습니다",
    "지속효과가 사라졌습니다",
    "부정적 효과가 사라졌습니다",
    "퀘스트를 완료했습니다",
    "퀘스트를 수락했습니다",
    "퀘스트 목표를 완료했습니다",
    "화폐를 받았습니다",
    "명성이 상승했습니다",
    "평판이 상승했습니다",
    "전투부대의 평판이",
    "칭호를 얻었습니다",
    "레벨이 상승했습니다",
    "경험치를 얻었습니다",
    "아이템을 얻었습니다",
    "골드를 얻었습니다",
    "업적을 달성했습니다",
]
_SYSTEM_MESSAGE_COMPACT = [re.sub(r'\s+', '', p) for p in SYSTEM_MESSAGE_PATTERNS]
SYSTEM_MESSAGE_FUZZY_THRESHOLD = 0.72


@lru_cache(maxsize=2048)
def is_system_message(sender: str) -> bool:
    compact_sender = re.sub(r'\s+', '', sender)
    if not compact_sender:
        return False
    # 1) 알려진 고정 문구와 대략 일치 (짧은 문구도 잡아냄)
    for compact_pat in _SYSTEM_MESSAGE_COMPACT:
        if compact_pat in compact_sender or compact_sender in compact_pat:
            return True
        ratio = difflib.SequenceMatcher(None, compact_sender, compact_pat).ratio()
        if ratio >= SYSTEM_MESSAGE_FUZZY_THRESHOLD:
            return True
    # 2) 일반화된 규칙: "이름:" 자리에 온 문자열이 실제로는 서술형 문장
    #    (...습니다/였습니다/했습니다/됐습니다 로 끝남, OCR오독 포함)인 경우.
    #    실제 플레이어/캐릭터 이름은 이런 식의 긴 한국어 종결어미로 끝나지 않으므로,
    #    앞부분(아이템명 등)이 OCR로 얼마나 깨졌든 상관없이 걸러낼 수 있는 안전한 신호.
    #    문장 끝의 마침표/느낌표 등 구두점 때문에 끝글자 검사가 실패하지 않도록
    #    먼저 트레일링 구두점을 제거하고 검사.
    tail_check = compact_sender.rstrip('.!?,·…')
    if len(tail_check) >= 6 and tail_check[-1] == '다':
        tail = tail_check[-5:]
        for ending in ("습니다", "였습니다", "했습니다", "됐습니다", "입니다"):
            cmp_len = min(5, len(ending))
            if difflib.SequenceMatcher(None, tail[-cmp_len:], ending[-cmp_len:]).ratio() >= 0.55:
                return True
    # 3) "N 골드, N 실버, N 코퍼를 획득했습니다" 같은 전리품 분배(그룹 루팅) 메시지.
    #    숫자+통화단위가 섞여 있어 OCR 오독이 심한 편이라 위 규칙들을 보강하는 차원의
    #    전용 패턴을 하나 더 둠.
    if re.search(r'(골드|실버|코퍼)', compact_sender) and re.search(r'\d', compact_sender):
        if re.search(r'(획득|얻었|받았)', compact_sender):
            return True
    return False


# "이름: 메시지" 정규식에는 걸리지만 실제 유저가 친 채팅이 아닌 것들:
#  - GSE(매크로 시퀀서) 같은 애드온이 채팅창에 뿌리는 상태 문구
#  - 애드온 업데이트 알림 등에 섞여 나오는 URL 한 줄
#  - "message:" 처럼 OCR이 UI 라벨을 이름으로 잘못 읽은 경우
_NON_CHAT_SENDER_WORDS = {
    "https", "http", "www", "gse", "message", "system", "info", "공지", "system message",
}
_URL_PATTERN = re.compile(r'(https?://|www\.[a-z0-9-]+\.[a-z]{2,}|\.(com|net|org|gg)\b)', re.IGNORECASE)


@lru_cache(maxsize=2048)
def is_addon_or_url_noise(channel: str, sender: str, msg: str) -> bool:
    """채널 대괄호가 없는 "이름: 메시지" 라인 중, 실제 대화가 아니라 애드온
    상태 문구/URL/시스템 안내문일 가능성이 높은 것을 걸러냄."""
    sender_key = sender.strip().lower()
    if sender_key in _NON_CHAT_SENDER_WORDS:
        return True
    if _URL_PATTERN.search(sender) or _URL_PATTERN.search(msg):
        return True
    # 채널 대괄호가 없는 경우("채팅" = 기본값)에만 아래 추가 검사를 적용.
    # 실제 유저 채팅은 보통 [파티]/[길드]/[전체] 등 채널 표시가 붙어 있고,
    # 채널 표시 없이 "이름: 메시지" 형태로만 잡히는 줄은 퀘스트/아이템 툴팁,
    # 대사 등 시스템 텍스트일 확률이 높음 -> 문장이 한국어 격식체 종결어미로
    # 끝나면(설명문 특유의 문체) 유저 채팅이 아닌 것으로 판단.
    if channel == '채팅':
        compact_msg = re.sub(r'\s+', '', msg)
        if len(compact_msg) >= 8 and compact_msg[-1] in '다.':
            tail = compact_msg.rstrip('.')[-5:]
            for ending in ("습니다", "했습니다", "됩니다", "입니다"):
                cmp_len = min(5, len(ending))
                if difflib.SequenceMatcher(None, tail[-cmp_len:], ending[-cmp_len:]).ratio() >= 0.6:
                    return True
    return False


# ------------------------------------------------------------------
# 유니코드 문자 블록 기준 1차 언어 판별.
# 짧고 OCR 노이즈가 섞인 채팅 한 줄에 대해 langdetect(통계 기반) 단독으로는
# 오판이 잦음 (특히 자모가 몇 개 안 되는 문장). 반면 한글/키릴/한자 문자는
# 유니코드 블록만 봐도 확실하게 구분되므로 여기서 즉시/정확하게 판별하고,
# 라틴 알파벳 계열(영어/스페인어/포르투갈어)만 langdetect의 통계 판별에 맡긴다.
# 지원 언어를 한국어/영어/러시아어/스페인어/포르투갈어/중국어(간체) 6개로
# 한정했으므로, 그 외 스크립트(일본어 가나/아랍/히브리/그리스/태국 등)는
# 아예 판별 대상에서 뺐다 - 엉뚱한 언어로 오인식되는 것을 막기 위함.
# ------------------------------------------------------------------
_SCRIPT_RANGES = [
    ('ko', ((0xAC00, 0xD7A3), (0x1100, 0x11FF), (0x3130, 0x318F))),
    ('zh', ((0x4E00, 0x9FFF), (0x3400, 0x4DBF))),  # 한자 -> 중국어(간체)로 취급
    ('cyr', ((0x0400, 0x04FF),)),                  # 키릴 -> 러시아어로 취급
]


def _script_lang_guess(text: str):
    """문자 블록 개수를 세어 가장 많이 나온 스크립트를 반환. 판별 불가하면 None."""
    counts = {}
    for ch in text:
        cp = ord(ch)
        for code, ranges in _SCRIPT_RANGES:
            if any(lo <= cp <= hi for lo, hi in ranges):
                counts[code] = counts.get(code, 0) + 1
                break
    if not counts:
        return None
    best = max(counts, key=counts.get)
    if counts[best] < 2:  # 노이즈 문자 하나 정도는 무시
        return None
    return best


def is_korean(text: str) -> bool:
    # 한글이 2글자 이상 섞여 있으면 한국어 채팅임. 한국어 채팅을 OCR이 반쯤 알파벳/
    # 키릴로 잘못 읽은 줄("이따뭐생 기면 3OЮНЕ EC")은 글자 수 다수결로는 외국어로
    # 오판되어 번역까지 돼버렸음 - 진짜 외국어 채팅에는 한글이 섞일 일이 거의 없음.
    if sum(1 for c in text if '\uAC00' <= c <= '\uD7A3') >= 2:
        return True
    guess = _script_lang_guess(text)
    if guess is not None:
        return guess == 'ko'
    # 한글/한자/키릴 등 뚜렷한 스크립트가 없는 라틴 계열 텍스트 -> 한국어 아님
    letters = sum(1 for c in text if c.isalpha())
    if letters == 0:
        return True  # 기호/숫자뿐이면 번역할 게 없으니 그대로 표시
    return False


def count_real_words(msg: str) -> int:
    """글자(문자)가 2개 이상이고 토큰의 70% 이상이 글자인 덩어리만 "단어"로 센다.
    숫자/기호/글자 한두 개짜리 조각("O,,O", "92", "S212)0f")은 단어가 아님."""
    n = 0
    for tok in msg.split():
        core = tok.strip('.,!?;:()[]{}"\'~-_*<>/\\|')
        letters = sum(1 for c in core if c.isalpha())
        if letters >= 2 and letters / max(1, len(core)) >= 0.7:
            n += 1
    return n


def looks_like_symbol_garbage(msg: str) -> bool:
    """회화가 아니라 기호/숫자 덩어리(애드온 출력, 잘린 링크, OCR 잡음)로 보이는지.
    예: "9430] CHA]... [452 SpecGearSwap", "ES 92 S212)0f Bo]"
    - 숫자+특수기호(. , ! ? ' " : ; - 제외)가 공백 제외 글자의 35% 초과
    - 대괄호/중괄호 짝이 안 맞음 (링크가 잘렸거나 OCR이 괄호를 놓침)
    - 알 수 없는 기호(□ 같은 두부 글자, 사용자 정의 영역 문자)가 2개 이상"""
    chars = [c for c in msg if not c.isspace()]
    if not chars:
        return True
    syms = sum(1 for c in chars if c.isdigit() or c in "[]{}<>|\\/@#$%^&*_=+~`")
    if syms / len(chars) > 0.35:
        return True
    if msg.count("[") != msg.count("]") or msg.count("{") != msg.count("}"):
        return True
    if sum(1 for c in chars if unicodedata.category(c) in ("So", "Co", "Cn", "Cs")) >= 2:
        return True
    return False


def looks_like_real_foreign_text(msg: str) -> bool:
    """번역할 가치가 있는 외국어 문장처럼 보이는지. OCR이 한국어 채팅/배경을 엉뚱한
    글자로 읽은 잡음("SAS BOL", "ES 92 S212)0f Bo]", "O O", "As")을 번역기에 안 보내려는 용도.
    - 단어가 2개 이상이어야 함 (한자는 3글자 이상이면 문장으로 인정)
    - 3글자 이상 단어가 하나는 있어야 함
    - 대문자뿐인 짧은 토막(7글자 미만)은 잡음으로 봄"""
    if looks_like_symbol_garbage(msg):
        return False
    if sum(1 for c in msg if '\u4e00' <= c <= '\u9fff') >= 3:
        return True
    if count_real_words(msg) < 2:
        return False
    if not any(sum(1 for c in t if c.isalpha()) >= 3 for t in msg.split()):
        return False
    letters = [c for c in msg if c.isalpha()]
    if len(letters) < 14 and msg.upper() == msg:
        return False  # 전부 대문자인 짧은 토막("SRE AW HE AS")은 잡음일 확률이 높음
    return True


_SCRIPT_TO_TRANSLATE_CODE = {'ko': 'ko', 'zh': 'zh-CN', 'cyr': 'ru'}
_SCRIPT_TO_NAME = {'ko': '한국어', 'zh': '중국어', 'cyr': '러시아어'}

# 라틴 알파벳 계열 답장 대상 언어는 영어/스페인어/포르투갈어 3개로 한정.
# "영어 최우선" 요청에 따라, en 후보가 조금이라도 유의미하면 그걸 우선 채택하고,
# 그렇지 않을 때만 스페인어/포르투갈어를 확신도 높을 때만 채택. 셋 다 아니면
# "이해 못함"(None, '외국어')으로 처리해서 엉뚱한 언어(에스토니아어 등)로
# 잘못 단정하지 않도록 한다.
_LATIN_TARGET_LANGS = {'en': '영어', 'es': '스페인어', 'pt': '포르투갈어'}


def detect_lang_code_and_name(text: str):
    """번역 대상 언어의 (번역기용 언어코드, 한글 표시이름) 튜플을 반환.
    코드를 확실히 못 정하면 (None, '외국어') - 지원 6개 언어(한국어/영어/
    러시아어/스페인어/포르투갈어/중국어) 중 하나로 확신 있게 판별될 때만 값을 준다."""
    guess = _script_lang_guess(text)
    if guess is not None:
        return _SCRIPT_TO_TRANSLATE_CODE.get(guess), _SCRIPT_TO_NAME.get(guess, '외국어')
    # 라틴 알파벳 계열(영/스페인/포르투갈)은 문자 블록만으로 구분이 안 되므로
    # 통계 기반 판별기(langdetect) 사용. 짧은 문장은 신뢰도가 낮아지므로
    # 최소 길이를 두고, 결과도 위 3개 언어로만 한정해서 받아들인다.
    stripped = text.strip()
    if len(stripped) < 6:
        # 라틴 알파벳 계열은 아주 짧은 단어(예: "log")일수록 langdetect가
        # 통계적으로 엉뚱한 언어를 확신도 높게 잘못 찍는 경우가 많아, 최소
        # 길이를 넉넉히 둬서 이런 오탐을 줄인다.
        return None, '외국어'
    try:
        candidates = detect_langs(stripped)
    except Exception:
        return None, '외국어'
    if not candidates:
        return None, '외국어'
    # 영어 최우선: en 후보가 있고 확률이 너무 낮지 않으면(다른 언어가 더 높게
    # 나오더라도) 영어로 채택 - 게임 채팅에서 가장 흔한 언어라 오탐 시 영어로
    # 넘어가는 편이 안전함
    en_cand = next((c for c in candidates if c.lang == 'en'), None)
    if en_cand and en_cand.prob >= 0.25:
        return 'en', '영어'
    for c in candidates:
        if c.lang in _LATIN_TARGET_LANGS and c.prob >= 0.6:
            return c.lang, _LATIN_TARGET_LANGS[c.lang]
    return None, '외국어'  # 6개 언어 중 확신 있게 못 고르면 "이해 못함" 취급


# ------------------------------------------------------------------
# 화면 영역 드래그 선택 오버레이
# ------------------------------------------------------------------
class RegionSelectOverlay(QWidget):
    region_selected = Signal(QRect)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)

        # 모든 모니터를 합친 가상 화면 전체를 덮음
        virtual_geo = QRect()
        for screen in QApplication.screens():
            virtual_geo = virtual_geo.united(screen.geometry())
        self.setGeometry(virtual_geo)
        self._virtual_origin = virtual_geo.topLeft()

        self._start = None
        self._end = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 90))
        if self._start and self._end:
            rect = QRect(self._start, self._end).normalized()
            painter.setPen(QPen(QColor("#4CAF50"), 2))
            painter.setBrush(QColor(76, 175, 80, 40))
            painter.drawRect(rect)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start = event.position().toPoint()
            self._end = self._start

    def mouseMoveEvent(self, event):
        if self._start is not None:
            self._end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._start is not None:
            rect = QRect(self._start, self._end).normalized()
            # 위젯 로컬 좌표 -> 가상 화면(전역) 좌표로 변환
            global_rect = rect.translated(self._virtual_origin)
            self.close()
            if global_rect.width() > 20 and global_rect.height() > 20:
                self.region_selected.emit(global_rect)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()


class RegionBorderOverlay(QWidget):
    """OCR 채팅창 감시 영역을 화면에 항상 표시하는 노란 테두리 - 이 테두리를 직접 조절한다.
      - 테두리/모서리에 마우스를 올리면 크기 조절 화살표 커서 → 드래그로 크기 조절
      - 왼쪽 위 'OCR n' 라벨 드래그: 영역 이동 / 라벨 우클릭: 영역 삭제
    창에 마스크를 씌워 '테두리 띠 + 라벨'만 마우스를 받고, 안쪽은 클릭이 게임으로
    그대로 통과한다 (게임 조작을 방해하지 않음). 포커스도 가져가지 않는다."""
    changed = Signal(int, QRect)        # (0부터 시작하는 영역 번호, 새 전역 좌표 사각형) - 놓을 때 1회
    delete_requested = Signal(int)

    T = 6        # 마우스로 잡을 수 있는 테두리 두께
    CORNER = 14  # 모서리로 인식하는 길이
    MIN = 40

    _CURSORS = {
        "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
        "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
        "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
        "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
        "move": Qt.SizeAllCursor,
    }

    def __init__(self, left: int, top: int, width: int, height: int, index: int):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setToolTip("테두리 드래그: 크기 조절  |  'OCR' 라벨 드래그: 이동  |  라벨 우클릭: 삭제")
        self.index = index
        self._label = f"OCR {index}"
        self._drag = None  # (mode, 시작 전역좌표, 시작 geometry)
        self.setGeometry(left, top, width, height)
        self._update_mask()

    def _tag_rect(self) -> QRect:
        return QRect(self.CORNER, 0, 8 * len(self._label) + 10, 16)

    def _update_mask(self):
        inner = QRegion(self.rect().adjusted(self.T, self.T, -self.T, -self.T))
        self.setMask(QRegion(self.rect()).subtracted(inner).united(QRegion(self._tag_rect())))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_mask()

    # ---- 히트 테스트 ----
    def _mode_at(self, p):
        if self._tag_rect().contains(p):
            return "move"
        w, h, T, C = self.width(), self.height(), self.T, self.CORNER
        l, r, t, b = p.x() < T, p.x() >= w - T, p.y() < T, p.y() >= h - T
        if not (l or r or t or b):
            return None
        h_edge, v_edge = (t or b), (l or r)
        top = t or (v_edge and p.y() < C)
        bottom = (not top) and (b or (v_edge and p.y() >= h - C))
        left = l or (h_edge and p.x() < C)
        right = (not left) and (r or (h_edge and p.x() >= w - C))
        mode = ("t" if top else "b" if bottom else "") + ("l" if left else "r" if right else "")
        return mode or None

    # ---- 마우스 ----
    def mousePressEvent(self, event):
        mode = self._mode_at(event.position().toPoint())
        if mode is None:
            return
        if event.button() == Qt.RightButton:
            if mode == "move":
                menu = QMenu(self)
                act = menu.addAction(f"영역 {self.index} 삭제")
                if menu.exec(event.globalPosition().toPoint()) is act:
                    self.delete_requested.emit(self.index - 1)
            return
        if event.button() == Qt.LeftButton:
            self._drag = (mode, event.globalPosition().toPoint(), self.geometry())

    def mouseMoveEvent(self, event):
        if self._drag is None:
            self.setCursor(self._CURSORS.get(self._mode_at(event.position().toPoint()), Qt.ArrowCursor))
            return
        mode, start, orig = self._drag
        d = event.globalPosition().toPoint() - start
        if mode == "move":
            self.setGeometry(orig.translated(d))
            return
        x1, y1, x2, y2 = orig.x(), orig.y(), orig.x() + orig.width(), orig.y() + orig.height()
        if "l" in mode: x1 = min(x1 + d.x(), x2 - self.MIN)
        if "r" in mode: x2 = max(x2 + d.x(), x1 + self.MIN)
        if "t" in mode: y1 = min(y1 + d.y(), y2 - self.MIN)
        if "b" in mode: y2 = max(y2 + d.y(), y1 + self.MIN)
        self.setGeometry(x1, y1, x2 - x1, y2 - y1)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag is not None:
            self._drag = None
            self.changed.emit(self.index - 1, self.geometry())

    # ---- 그리기 ----
    def paintEvent(self, event):
        painter = QPainter(self)
        # 잡을 수 있는 띠(반투명) + 바깥 2px 실선
        band = QPainterPath()
        band.addRect(self.rect())
        band.addRect(self.rect().adjusted(self.T, self.T, -self.T, -self.T))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 193, 7, 90))
        painter.drawPath(band)
        painter.setPen(QPen(QColor("#FFC107"), 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(1, 1, self.width() - 2, self.height() - 2)
        tag = self._tag_rect()
        painter.setPen(QPen(QColor("#000000")))
        painter.setBrush(QColor(255, 193, 7, 235))
        painter.drawRect(tag)
        painter.drawText(tag.x() + 5, tag.y() + 12, self._label)


# ------------------------------------------------------------------
# OCR(Tesseract) 인식 언어팩 설정
# 기존에는 'kor+eng' 로 고정되어 있어서, 러시아어/중국어/스페인어 등 다른
# 문자로 쓰인 채팅은 테서랙트가 억지로 한글/영어 글자로 잘못 읽어들여
# 완전히 깨진 텍스트가 나오는 문제가 있었음. 채팅에 실제로 자주 보이는
# 언어들을 기본값으로 폭넓게 잡고, 우클릭 메뉴에서 켜고 끌 수 있게 함.
# (각 언어는 Tesseract에 해당 traineddata가 설치돼 있어야 인식 가능)
# ------------------------------------------------------------------
TESSERACT_LANG_OPTIONS = [
    ("kor", "한국어"), ("eng", "영어"), ("rus", "러시아어"),
    ("spa", "스페인어"), ("por", "포르투갈어"), ("chi_sim", "중국어(간체)"),
]
# 필수(항상 켜짐): 한국어+영어. 나머지는 요청에 따라 러시아어/스페인어/
# 포르투갈어/중국어(간체)만 남기고 그 외 언어는 목록에서 아예 제거함
# (엉뚱한 문자를 억지로 이 언어들로 잘못 읽는 오탐을 줄이기 위함).
TESSERACT_LANG_REQUIRED = ["kor", "eng"]
DEFAULT_OCR_LANGS = ["kor", "eng", "rus", "spa", "por"]


_INSTALLED_LANGS_CACHE = None


def get_installed_tesseract_langs() -> set:
    """설치된 Tesseract 언어팩 목록 조회. 실패 시 빈 set (걸러내지 않고 그대로 시도).
    성공한 결과는 캐시 (영역마다 tesseract --list-langs 를 또 띄우지 않도록)."""
    global _INSTALLED_LANGS_CACHE
    if _INSTALLED_LANGS_CACHE:
        return _INSTALLED_LANGS_CACHE
    try:
        langs = set(pytesseract.get_languages(config=''))
    except Exception:
        return set()
    if langs:
        _INSTALLED_LANGS_CACHE = langs
    return langs


# ------------------------------------------------------------------
# 화면 캡처 + OCR 스레드
# ------------------------------------------------------------------
class OcrCaptureThread(QThread):
    text_captured = Signal(str)
    error = Signal(str)
    missing_langs = Signal(list)
    # 채팅창에 실제로 표시되는 이름 색상(직업색 등)을 그대로 뽑아서
    # {이름(소문자): '#rrggbb'} 형태로 방출. 사용자가 일일이 "닉네임=직업"을
    # 입력하지 않아도, 게임 화면에 이미 칠해진 색을 그대로 읽어와 재사용.
    sender_colors_captured = Signal(dict)

    def __init__(self, region: dict, interval: float = 0.5, tesseract_cmd: str = "",
                 ocr_langs=None, use_cv2_threshold: bool = False,
                 min_msg_conf: float = None):
        super().__init__()
        self.min_msg_conf = self.MIN_MSG_CONFIDENCE if min_msg_conf is None else min_msg_conf
        self.region = region
        self.interval = interval
        self._running = True
        self.ocr_langs = list(ocr_langs) if ocr_langs else list(TESSERACT_LANG_REQUIRED)
        self.use_cv2_threshold = use_cv2_threshold and CV2_OK
        self.color_skip_fn = None  # name -> bool: True면 이름 색 샘플링 생략 (GUI가 지정)
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    def _resolve_lang_string(self) -> str:
        installed = get_installed_tesseract_langs()
        wanted = self.ocr_langs or list(TESSERACT_LANG_REQUIRED)
        if installed:
            usable = [l for l in wanted if l in installed]
            missing = [l for l in wanted if l not in installed]
            if missing:
                self.missing_langs.emit(missing)
            if not usable:
                usable = ["eng"] if "eng" in installed else list(installed)[:1]
        else:
            # 설치 목록 조회 자체가 실패하면(구버전 tesseract 등) 필터링 없이 그대로 시도
            usable = wanted
        return "+".join(usable) if usable else "eng"

    # 이 신뢰도(0~100) 미만인 줄은 통째로 버림. 채팅창 배경 잡음/반투명 텍스처를
    # Tesseract가 그럴듯한 글자로 잘못 읽어내는 "자기 혼자 떠드는" 현상은, 대부분
    # 이렇게 억지로 지어낸 글자의 신뢰도가 낮게 나오는 것에서 시작됨 -> 문장 전체가
    # 아니라 "이름: 메시지" 정규식에 우연히 맞아떨어지는 형태로 잡음이 파싱되던 것을
    # 원천 차단.
    MIN_LINE_CONFIDENCE = 60
    MIN_MSG_CONFIDENCE = 65  # 이름/채널 뒤 "메시지 부분"만의 평균 신뢰도 기본 문턱
    FORCE_OCR_INTERVAL = 3.0  # 변화 감지를 놓쳐도 최소 이 간격(초)마다는 OCR 강제 수행(안전장치)

    def run(self):
        try:
            sct = mss.mss()
        except Exception as e:
            self.error.emit(f"화면 캡처 초기화 실패: {e}")
            return

        lang_string = self._resolve_lang_string()
        prev_small = None
        last_ocr_ts = 0.0
        last_text = None
        same_count = 0

        while self._running:
            ran_ocr = False
            try:
                shot = sct.grab(self.region)
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                w, h = img.size

                # 화면이 안 바뀌었으면 OCR(가장 무거운 작업)을 통째로 건너뜀.
                # 예전엔 채팅에 변화가 없어도 매 프레임 다국어 Tesseract를 돌려서
                # CPU를 계속 잡아먹었고, 새 메시지가 떴을 때도 이미 돌고 있던 OCR이
                # 끝나길 기다려야 해서 반응이 늦었음. 축소한 흑백 이미지끼리 비교해서
                # "글자 한 줄이 새로 생기거나 스크롤된" 수준의 변화만 감지한다.
                small = img.convert("L").resize((max(1, w // 4), max(1, h // 4)), Image.BOX)
                changed = True
                if prev_small is not None and prev_small.size == small.size:
                    hist = ImageChops.difference(small, prev_small).histogram()
                    strong = sum(hist[40:])
                    changed = strong >= max(6, small.size[0] * small.size[1] * 0.002)
                prev_small = small

                if changed or (time.monotonic() - last_ocr_ts) >= self.FORCE_OCR_INTERVAL:
                    color_img = img.resize((w * 2, h * 2), Image.LANCZOS)  # OCR과 동일한 좌표계(2배 업스케일), 색 보존용
                    ocr_img = self._preprocess(color_img)
                    text, sender_colors = self._extract_confident_text(ocr_img, color_img, lang_string)
                    last_ocr_ts = time.monotonic()
                    ran_ocr = True
                    # 지난번과 똑같은 결과면 GUI로 다시 보내지 않음 (GUI가 같은 줄을 매번 재파싱/재비교하던 낭비 제거)
                    if text != last_text:
                        last_text = text
                        same_count = 0
                        if text.strip():
                            self.text_captured.emit(text)
                    else:
                        same_count += 1
                    if sender_colors:
                        self.sender_colors_captured.emit(sender_colors)
            except Exception as e:
                self.error.emit(f"OCR 오류: {e}")
            # 채팅은 그대로인데 뒤 배경만 움직여서 OCR이 계속 도는 경우: 주기를 늘려 CPU 절약
            if ran_ocr and same_count >= 3:
                time.sleep(min(0.9, self.interval * 3))
            else:
                time.sleep(self.interval)

    # 채팅창 테두리/스크롤바 같은 세로선을 Tesseract가 이 글자들로 잘못 읽는
    # 경우가 흔함. 줄 전체 평균 신뢰도는 멀쩡해도(진짜 내용이 대부분이라)
    # 이런 잡음 토큰 하나가 뒤에 그대로 묻어 나오는 걸 막기 위해, 이 목록에 든
    # 토큰은 신뢰도가 낮으면(_JUNK_TOKEN_MAX_CONF 미만) 그 토큰만 따로 제거함.
    _JUNK_TOKENS = {"|", "¦", "︱", "ǀ", "‖", "`", "´", "_", "~"}
    _JUNK_TOKEN_MAX_CONF = 85

    _BRACKET_ONLY_RE = re.compile(r'^\[[^\[\]:]*\]$')
    _NAME_TOKEN_RE = re.compile(r'^\[?([A-Za-z가-힣][A-Za-z가-힣0-9_\-]{1,19}?)\]?:$')
    _BARE_NAME_TOKEN_RE = re.compile(r'^\[?([A-Za-z가-힣][A-Za-z가-힣0-9_\-]{1,19}?)\]?$')

    @staticmethod
    def _otsu_threshold(histogram):
        """256-bin 그레이스케일 히스토그램에서 Otsu 이진화 임계값을 계산.
        표준 Otsu 알고리즘(클래스 간 분산 최대화)."""
        total = sum(histogram)
        if total == 0:
            return 127
        sum_total = sum(i * h for i, h in enumerate(histogram))
        sum_b = 0.0
        w_b = 0.0
        max_var = -1.0
        threshold = 127
        for i, h in enumerate(histogram):
            w_b += h
            if w_b == 0:
                continue
            w_f = total - w_b
            if w_f == 0:
                break
            sum_b += i * h
            m_b = sum_b / w_b
            m_f = (sum_total - sum_b) / w_f
            var_between = w_b * w_f * (m_b - m_f) ** 2
            if var_between > max_var:
                max_var = var_between
                threshold = i
        return threshold

    def _sample_name_rgb(self, color_img: "Image.Image", gray_img: "Image.Image", bbox):
        """이름 토큰 영역에서 배경(반투명 채팅창 뒤로 비치는 게임 화면,
        검은 외곽선/그림자, 심지어 배경 지형이 글자색과 비슷하게 밝고
        채도 있는 경우까지)을 뺀 "글자 색"만 뽑아낸다. (r, g, b) 튜플 반환.

        밝기/채도만으로 배경을 거르면(예전 방식) 배경 지형이 우연히 밝고
        채도 있는 색(갈색 바위, 보라 수정 등)일 때 글자색으로 오인되는
        문제가 있었음(예: 성기사 분홍 글자가 전사 황토색으로 오검출). 대신
        Tesseract가 이 토큰을 글자로 인식할 때 이미 사용한 것과 같은
        그레이스케일 영역에 Otsu 이진화를 적용해 "글자 획" 픽셀과 "배경"
        픽셀을 국소적으로 분리한다 — 글자 획은 그 작은 영역 안에서 배경과
        뚜렷이 대비되는 고유 톤 뭉치를 이루므로(밝든 어둡든 상관없이) 이
        방식이 색 자체보다 훨씬 안정적으로 글자 부분만 골라낸다. 두 클래스
        중 픽셀 수가 더 적은 쪽을 글자 획으로 간주(가는 글씨가 배경보다
        면적이 작다는 가정). 그 글자 획 픽셀들의 색 중 가장 많이 겹치는
        색 뭉치를 최종색으로 삼는다(같은 원리, 잡음에 덜 흔들림).

        그래도 한 프레임만 놓고 보면 가끔 엉뚱한 색이 나올 수 있어서, 이
        함수는 그 프레임 하나의 추정치만 반환하고, 실제 최종 색은 호출
        쪽에서 여러 프레임에 걸쳐 누적한 뒤 다수결로 정한다
        (_on_sender_colors_captured 참고)."""
        left, top, width, height = bbox
        pad_x = max(1, int(width * 0.08))
        pad_y = max(1, int(height * 0.10))
        box = (left + pad_x, top + pad_y, left + width - pad_x, top + height - pad_y)
        if box[2] <= box[0] or box[3] <= box[1]:
            box = (left, top, left + width, top + height)
        crop = color_img.crop(box).convert("RGB")
        gray_crop = gray_img.crop(box).convert("L")

        pixels = list(crop.getdata())
        if not pixels:
            return (255, 255, 255)

        gray_pixels = list(gray_crop.getdata())
        candidates = pixels
        if len(gray_pixels) == len(pixels) and len(gray_pixels) >= 8:
            thresh = self._otsu_threshold(gray_crop.histogram())
            below = [pixels[i] for i, v in enumerate(gray_pixels) if v <= thresh]
            above = [pixels[i] for i, v in enumerate(gray_pixels) if v > thresh]
            # 더 적은 쪽 = 가는 글자 획일 가능성이 높음 (너무 한쪽으로
            # 쏠려서(예: 5%미만) 사실상 노이즈만 걸린 경우엔 포기하고 전체 사용)
            minority = below if len(below) <= len(above) else above
            if len(minority) >= max(4, len(pixels) * 0.05):
                candidates = minority

        buckets = {}
        for r, g, b in candidates:
            key = (r // 24, g // 24, b // 24)
            acc = buckets.setdefault(key, [0, 0, 0, 0])
            acc[0] += r
            acc[1] += g
            acc[2] += b
            acc[3] += 1
        best = max(buckets.values(), key=lambda acc: acc[3])
        r = best[0] // best[3]
        g = best[1] // best[3]
        b = best[2] // best[3]
        return (r, g, b)

    def _extract_confident_text(self, img: "Image.Image", color_img: "Image.Image",
                                 lang_string: str):
        """image_to_string 대신 image_to_data로 단어별 신뢰도를 받아, 신뢰도가
        낮은 줄(=배경 잡음/글꼴 번짐을 억지로 글자로 추측한 결과일 가능성이 높음)은
        아예 결과에서 제외한다. 줄 자체는 신뢰도가 괜찮아도, 그 안에 섞인 개별
        잡음 토큰(세로선 등)은 따로 한 번 더 걸러낸다. 동시에 "[채널] 이름:"
        형태에서 이름 토큰의 화면 색상을 샘플링해 함께 돌려준다."""
        data = pytesseract.image_to_data(
            img, lang=lang_string, config='--psm 6',
            output_type=pytesseract.Output.DICT
        )
        n = len(data.get('text', []))
        lines = {}
        for i in range(n):
            word = data['text'][i].strip()
            if not word:
                continue
            try:
                conf = float(data['conf'][i])
            except (ValueError, TypeError):
                conf = -1.0
            key = (data.get('block_num', [0] * n)[i],
                   data.get('par_num', [0] * n)[i],
                   data.get('line_num', [0] * n)[i])
            bbox = (data['left'][i], data['top'][i], data['width'][i], data['height'][i])
            lines.setdefault(key, []).append((word, conf, bbox))

        out_lines = []
        sender_colors = {}
        for key in sorted(lines.keys()):
            words = lines[key]
            confs = [c for _, c, _ in words if c >= 0]
            avg_conf = sum(confs) / len(confs) if confs else 0.0
            if avg_conf < self.MIN_LINE_CONFIDENCE:
                continue
            kept = [
                (w, c, bbox) for w, c, bbox in words
                if not (w in self._JUNK_TOKENS and c < self._JUNK_TOKEN_MAX_CONF)
            ]
            if not kept:
                continue
            drop_line = False

            # 이름 색 샘플링: "[채널]"처럼 콜론 없이 대괄호로만 된 토큰은
            # (채널 태그로 보고) 건너뛰고, 콜론이 붙은 첫 토큰("[Name]:" /
            # "Name:" 한 토큰, 또는 "[Name]"/"Name" 다음에 ":" 토큰이 따로
            # 오는 경우)을 이름으로 보고 그 색을 뽑는다. 채널 태그는
            # "MI"/"ZE"/"213"처럼 형태가 다양해서 특정 단어 목록으로 걸러내는
            # 대신, "콜론이 없는 대괄호 토큰"이라는 구조적 특징만으로 판단.
            try:
                idx = 0
                while (idx < len(kept) - 1 and idx < 3
                       and self._BRACKET_ONLY_RE.match(kept[idx][0])):
                    idx += 1
                if idx < len(kept):
                    cand_word, _, cand_bbox = kept[idx]
                    m = self._NAME_TOKEN_RE.match(cand_word)
                    if not m:
                        bare = self._BARE_NAME_TOKEN_RE.match(cand_word)
                        nxt = kept[idx + 1] if idx + 1 < len(kept) else None
                        if bare and nxt and nxt[0] == ':':
                            m = bare
                    # 이름 토큰 자체는 대괄호/콜론 같은 짧은 기호가 섞여 있어서
                    # 단어 하나만 놓고 보면 신뢰도가 줄 전체 평균보다 낮게
                    # 나오는 경우가 흔함(예: "[Saklani]:"). 줄 자체는 이미 위에서
                    # MIN_LINE_CONFIDENCE로 걸렀으니, 후보 토큰에는 별도의
                    # 신뢰도 문턱을 두지 않는다(너무 엄격하면 색이 거의 안 뽑힘).
                    if m:
                        name = m.group(1).strip().lower()
                        if name and not (self.color_skip_fn and self.color_skip_fn(name)):
                            sender_colors[name] = self._sample_name_rgb(color_img, img, cand_bbox)
                        # 줄 평균은 멀쩡한 채널/이름 토큰이 끌어올려서, 메시지 부분이
                        # 전부 잡음(한국어 글자를 엉뚱하게 읽은 것)이어도 통과해버림.
                        # 이름 뒤 "메시지 부분"만의 평균 신뢰도로 한 번 더 거른다.
                        msg_tokens = kept[idx + 1:]
                        if msg_tokens and msg_tokens[0][0] == ':':
                            msg_tokens = msg_tokens[1:]
                        mc = [c for _, c, _ in msg_tokens if c >= 0]
                        if mc and (sum(mc) / len(mc)) < self.min_msg_conf:
                            drop_line = True
            except Exception:
                pass  # 색상 샘플링은 부가 기능이므로 실패해도 본문 인식에 영향 없음

            if not drop_line:
                out_lines.append(" ".join(w for w, _, _ in kept))

        return "\n".join(out_lines), sender_colors

    def _preprocess(self, img: "Image.Image") -> "Image.Image":
        # 그레이스케일 + 대비 보정으로 인식률 개선 (업스케일은 run()에서 먼저 처리)
        gray = ImageOps.grayscale(img)
        gray = ImageOps.autocontrast(gray)
        if not self.use_cv2_threshold:
            return gray
        # ---- 실험적 전처리: OpenCV 적응형 이진화 ----
        # 흑백+대비보정만으로 충분한 경우가 대부분이라 기본은 꺼둠. 채팅창
        # 배경이 유난히 복잡하고 반투명해서 인식이 자주 튀는 경우에만 켜서
        # 비교해볼 것 — 게임 폰트 크기/배경에 따라 오히려 더 나빠질 수도
        # 있어서 항상 더 낫다고 보장은 못 함.
        try:
            arr = np.array(gray)
            thresh = cv2.adaptiveThreshold(
                arr, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY, 11, 2,
            )
            return Image.fromarray(thresh)
        except Exception:
            return gray  # 실패하면 조용히 기존 방식으로 폴백

    def stop(self):
        self._running = False


# ------------------------------------------------------------------
# 마우스 사이드 버튼(M4/M5 등) 누르고 있는 동안 지정한 키 자동 반복 입력
# ------------------------------------------------------------------
# 마우스 사이드 버튼 반복 입력 설정 (이름 -> 설정)
REPEATER_SPECS = {
    "m4": {"label": "M4", "key": "h", "interval": 0.1, "vk": 0x05, "button": "x1"},
    # 8키는 스킬(액션바) 키라 GCD 안에서 놓치는 타이밍을 잡으려면 H보다 좀 더 빠르게 반복하는 게 유리
    "m5": {"label": "M5", "key": "8", "interval": 0.04, "vk": 0x06, "button": "x2"},
}


class MouseButtonRepeaterThread(QThread):
    """마우스 버튼을 누르고 있는 동안 지정한 키를 반복 입력.
    Windows에서는 하드웨어 스캔코드로 키를 보내고(WoW 타겟팅/스킬 등에 필요),
    버튼 상태도 전역 마우스 훅 대신 GetAsyncKeyState 로 직접 읽는다
    (파이썬 훅은 GIL 경합 때 시스템 전체 마우스를 끊기게 만들 수 있음).
    Windows가 아니면 pynput 리스너/컨트롤러로 폴백."""
    error = Signal(str)

    def __init__(self, button, key: str, repeat_interval: float = 0.1, label: str = "", vk=None):
        super().__init__()
        self._running = True
        self._held = False
        self.button = button
        self.key = key
        self.vk = vk
        self.repeat_interval = repeat_interval
        self.label = label or key
        self._listener = None

    def _on_click(self, x, y, button, pressed):
        if button == self.button:
            self._held = pressed

    def run(self):
        kb = None
        pynput_key = _resolve_autoclick_key(self.key)
        poll_vk = self.vk if (SCANCODE_INPUT_OK and self.vk) else None
        try:
            if not SCANCODE_INPUT_OK:
                kb = KeyboardController()
            if poll_vk is None:
                self._listener = pynput_mouse.Listener(on_click=self._on_click)
                self._listener.start()
        except Exception as e:
            self.error.emit(f"{self.label} 자동 키 초기화 실패: {e}")
            return

        while self._running:
            held = bool(_user32.GetAsyncKeyState(poll_vk) & 0x8000) if poll_vk else self._held
            if held:
                try:
                    sent = False
                    if SCANCODE_INPUT_OK:
                        sent = send_scancode_key(self.key, hold_sec=0.02)
                    if not sent:
                        if kb is None:
                            kb = KeyboardController()
                        kb.press(pynput_key)
                        kb.release(pynput_key)
                except Exception as e:
                    self.error.emit(f"{self.label} 키 입력 실패: {e}")
                time.sleep(self.repeat_interval)
            else:
                time.sleep(0.03)

        if self._listener:
            self._listener.stop()

    def stop(self):
        self._running = False


class GlobalHotkeyThread(QThread):
    """전역 단축키 감시 (한 스레드로 통합):
      Ctrl+Alt+L -> 'click_through' / Ctrl+5 -> 'clicker1' / Ctrl+4 -> 'clicker2'
    예전엔 단축키마다 pynput 전역 키보드 훅을 따로 3개 걸어서, 키 입력 하나마다
    파이썬 콜백이 3번 돌았음. Windows에서는 훅 없이 GetAsyncKeyState 폴링으로 처리하고,
    그 외 환경에서만 pynput GlobalHotKeys(훅 1개)로 폴백. 클릭 통과 모드 중에도
    항상 동작해야 하므로 앱 실행 내내 돌아간다."""
    triggered = Signal(str)
    error = Signal(str)

    # 이름 -> 동시에 눌려 있어야 하는 가상키코드들 (0x11=Ctrl, 0x12=Alt)
    COMBOS = {
        "click_through": (0x11, 0x12, 0x4C),
        "clicker1": (0x11, 0x35),
        "clicker2": (0x11, 0x34),
    }

    def __init__(self):
        super().__init__()
        self._running = True
        self._hotkey = None

    def run(self):
        try:
            if SCANCODE_INPUT_OK:
                self._run_polling()
            else:
                self._run_pynput()
        except Exception as e:
            self.error.emit(f"단축키 초기화 실패: {e}")

    def _run_polling(self):
        get_state = _user32.GetAsyncKeyState
        was_down = {name: False for name in self.COMBOS}
        while self._running:
            for name, vks in self.COMBOS.items():
                down = all(get_state(vk) & 0x8000 for vk in vks)
                if down and not was_down[name]:
                    self.triggered.emit(name)
                was_down[name] = down
            time.sleep(0.02)

    def _run_pynput(self):
        self._hotkey = pynput_keyboard.GlobalHotKeys({
            '<ctrl>+<alt>+l': lambda: self.triggered.emit("click_through"),
            '<ctrl>+5': lambda: self.triggered.emit("clicker1"),
            '<ctrl>+4': lambda: self.triggered.emit("clicker2"),
        })
        self._hotkey.start()
        self._hotkey.join()

    def stop(self):
        self._running = False
        if self._hotkey:
            self._hotkey.stop()


_AUTOCLICK_SPECIAL_DISPLAY = {
    ' ': 'Space', 'enter': 'Enter', 'shift': 'Shift',
    'ctrl': 'Ctrl', 'alt': 'Alt', 'tab': 'Tab', 'esc': 'Esc',
}


def _resolve_autoclick_key(key_str: str):
    """설정에 저장된 키 문자열을 pynput 키 객체(또는 한 글자 문자)로 변환."""
    if not PYNPUT_OK:
        return key_str
    name_to_key = {
        'enter': pynput_keyboard.Key.enter, 'shift': pynput_keyboard.Key.shift,
        'ctrl': pynput_keyboard.Key.ctrl, 'alt': pynput_keyboard.Key.alt,
        'tab': pynput_keyboard.Key.tab, 'esc': pynput_keyboard.Key.esc,
    }
    if key_str in name_to_key:
        return name_to_key[key_str]
    return key_str  # ' ' 이거나 한 글자 문자 (예: 'h')


def autoclick_key_display(key_str: str) -> str:
    return _AUTOCLICK_SPECIAL_DISPLAY.get(key_str, key_str.upper())


class AutoClickerThread(QThread):
    """지정한 키를 정해진 속도로 계속 눌러주는 자동 클릭(연타) 스레드.
    Ctrl+5/Ctrl+4 단축키(또는 메뉴)로 시작/중지하며, 시작될 때마다 새로 만들고
    중지되면 스레드 자체가 끝나는 방식(항상 대기하지 않음).
    Windows에서는 가능하면 하드웨어 스캔코드 방식(send_scancode_key)으로 보내
    물리 키 입력과 동일하게 인식되도록 하고(WoW 타겟팅 등에 필요), 지원하지
    않는 키거나 스캔코드 입력을 쓸 수 없는 환경에서는 pynput으로 폴백한다.
    focus_check_enabled가 True면 현재 전경(포커스) 창 제목에 focus_keywords 중
    하나라도 포함될 때만 실제로 키를 전송하고, 아니면(딴 창 보고 있을 때) 건너뛴다."""
    error = Signal(str)

    def __init__(self, key, speed: float = 10.0, focus_check_enabled: bool = True,
                 focus_keywords=None, background_mode: bool = False):
        super().__init__()
        self.background_mode = background_mode
        self._bg_hwnd = None
        self._bg_hwnd_ts = 0.0
        self._last_reported = ""
        self._running = True
        self.key = key  # 원본 키 문자열(예: 'h', 'space', 'enter') - 아직 pynput용으로 변환 전
        self.speed = max(0.1, speed)
        self.focus_check_enabled = focus_check_enabled and FOCUS_CHECK_OK
        self.focus_keywords = focus_keywords or ["World of Warcraft", "Warcraft"]

    def _is_target_window_active(self) -> bool:
        if not self.focus_check_enabled:
            return True
        title = get_foreground_window_title()
        title_lower = title.lower()
        return any(kw.strip().lower() in title_lower for kw in self.focus_keywords if kw.strip())

    def _report_once(self, msg: str):
        if msg != self._last_reported:
            self._last_reported = msg
            self.error.emit(msg)

    def _get_bg_hwnd(self):
        """와우 게임 창 핸들(캐시). 창이 사라졌거나 1.5초 지나면 다시 찾는다."""
        now = time.monotonic()
        if self._bg_hwnd and (now - self._bg_hwnd_ts) < 1.5:
            return self._bg_hwnd
        hwnd = find_wow_game_hwnd(self.focus_keywords)
        if hwnd and hwnd != self._bg_hwnd:
            self.error.emit(f"백그라운드 연타 대상 창: {LAST_WOW_FIND_INFO}")  # 새 창을 잡았을 때만 안내
        self._bg_hwnd = hwnd
        self._bg_hwnd_ts = now
        return self._bg_hwnd

    def run(self):
        kb = None
        pynput_key = _resolve_autoclick_key(self.key)  # 폴백용 (스캔코드 실패 시에만 사용)
        if not SCANCODE_INPUT_OK and not self.background_mode:
            try:
                kb = KeyboardController()
            except Exception as e:
                self.error.emit(f"자동 클릭 초기화 실패: {e}")
                return
        while self._running:
            interval = 1.0 / self.speed
            # 고속(짧은 간격)일수록 press-hold 시간을 비례해서 줄여, hold+대기가
            # 다음 입력과 겹치거나 눌림 상태가 이어지는 것을 방지
            hold_sec = min(0.02, interval * 0.3)
            try:
                if self.background_mode:
                    # 백그라운드: 와우 창 하나에만 직접 전송. 창을 못 찾으면 그냥
                    # 건너뜀(포커스된 다른 창으로 새어 나가지 않게 폴백 없음).
                    hwnd = self._get_bg_hwnd()
                    if not hwnd:
                        self._report_once("백그라운드 연타: 와우 게임 창을 못 찾아 대기 중 (우클릭 자동 클릭에서 백그라운드 전송을 껐다 켜면 진단 파일이 저장돼요)")
                    elif not post_key_to_window(hwnd, self.key, hold_sec):
                        self._report_once(f"백그라운드 연타: '{self.key}' 키는 이 방식으로 보낼 수 없어요 (영문/숫자/space/enter/tab/esc만 지원)")
                    else:
                        self._last_reported = ""
                elif self._is_target_window_active():
                    sent = False
                    if SCANCODE_INPUT_OK:
                        sent = send_scancode_key(self.key, hold_sec=hold_sec)
                    if not sent:
                        if kb is None:
                            kb = KeyboardController()
                        kb.press(pynput_key)
                        kb.release(pynput_key)
            except Exception as e:
                self.error.emit(f"자동 클릭 키 입력 실패: {e}")
            # 완전히 균일한 간격은 일부 서버의 매크로/이상 입력 탐지에 걸리기 쉬워
            # ±15% 정도 무작위 흔들림을 줌
            jitter = interval * random.uniform(-0.15, 0.15)
            time.sleep(max(0.005, interval + jitter - hold_sec))

    def stop(self):
        self._running = False


def find_wow_window_hwnd():
    """제목에 '워크래프트' 또는 'warcraft'가 들어간 창을 찾아 HWND를 반환.
    못 찾으면 None. (Windows 전용)"""
    if sys.platform != "win32":
        return None
    result = []

    def _cb(hwnd, _lparam):
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        if "워크래프트" in title or "warcraft" in title.lower():
            result.append(hwnd)
            return False
        return True

    try:
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
        ctypes.windll.user32.EnumWindows(EnumWindowsProc(_cb), 0)
    except Exception:
        return None
    return result[0] if result else None


_BG_VK_SPECIAL = {
    ' ': 0x20, 'space': 0x20, 'enter': 0x0D, 'tab': 0x09, 'esc': 0x1B,
    'shift': 0x10, 'ctrl': 0x11, 'alt': 0x12,
}
_bg_post_message = None


def _vk_for_key(key_str: str):
    k = (key_str or "").lower()
    if k in _BG_VK_SPECIAL:
        return _BG_VK_SPECIAL[k]
    if len(k) == 1 and k.isascii() and (k.isalpha() or k.isdigit()):
        return ord(k.upper())
    return None


LAST_WOW_FIND_INFO = ""  # 마지막으로 찾은 와우 창 정보(화면 안내용)
# 제목에 워크래프트가 들어 있어도 와우가 아닌 창(브라우저/탐색기/이 프로그램 자신 등)
_NON_GAME_CLASS_PREFIXES = (
    "Chrome_", "Mozilla", "ApplicationFrame", "CabinetWClass", "Notepad",
    "Qt", "SunAwt", "IEFrame", "Shell_", "Progman", "WorkerW",
)


def _window_exe_name(hwnd, user32, k32, wintypes) -> str:
    """창을 만든 프로그램의 실행 파일 이름(소문자). 못 알아내면 빈 문자열."""
    try:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(520)
            size = wintypes.DWORD(520)
            if k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
        finally:
            k32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def _enum_visible_windows():
    """제목이 있는 보이는 최상위 창 목록: [{hwnd, title, cls, exe}]. (Windows 전용)
    창 하나에서 예외가 나도 열거가 중간에 끊기지 않게 창마다 따로 감싼다."""
    if sys.platform != "win32":
        return []
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        wins = []

        def _cb(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                n = user32.GetWindowTextLengthW(hwnd)
                if n == 0:
                    return True
                tbuf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, tbuf, n + 1)
                cbuf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cbuf, 256)
                wins.append({
                    "hwnd": hwnd, "title": tbuf.value, "cls": cbuf.value,
                    "exe": _window_exe_name(hwnd, user32, k32, wintypes),
                })
            except Exception:
                pass
            return True

        proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows(proc(_cb), 0)
        return wins
    except Exception:
        return []


def pick_wow_window(wins, keywords=None):
    """창 목록에서 와우 게임 창을 고른다. 확실한 순서대로:
    A) 창 클래스 GxWindowClass* + 제목 일치  B) 창 클래스 GxWindowClass*
    C) 실행 파일이 wow*.exe  D) 제목 일치(브라우저 등 제외).
    반환: (창 dict 또는 None, 설명 문자열)"""
    kws = [k.strip().lower() for k in (keywords or []) if k and k.strip()]
    kws = list(dict.fromkeys(kws + ["워크래프트", "warcraft"]))

    def title_hit(w):
        t = w["title"].lower()
        return any(k in t for k in kws)

    gx = [w for w in wins if w["cls"].startswith("GxWindowClass")]
    tiers = [
        ("클래스+제목", [w for w in gx if title_hit(w)]),
        ("클래스", gx),
        ("실행파일", [w for w in wins if re.match(r"^wow.*\.exe$", w["exe"] or "", re.I)]),
        ("제목", [w for w in wins
                  if title_hit(w) and not w["cls"].startswith(_NON_GAME_CLASS_PREFIXES)]),
    ]
    for how, cand in tiers:
        if cand:
            w = cand[0]
            return w, f"{how} 일치 | 클래스 {w['cls']} | {w['exe'] or '?'} | {w['title'][:24]}"
    return None, "후보 없음"


def find_wow_game_hwnd(keywords=None):
    """진짜 와우 게임 창의 핸들(없으면 None). 결과 설명은 LAST_WOW_FIND_INFO에 남김."""
    global LAST_WOW_FIND_INFO
    w, info = pick_wow_window(_enum_visible_windows(), keywords)
    LAST_WOW_FIND_INFO = info
    return w["hwnd"] if w else None


def dump_visible_windows(path: str) -> int:
    """못 찾았을 때 원인 파악용: 지금 보이는 창 목록(클래스 | 프로그램 | 제목)을 파일로 저장."""
    wins = _enum_visible_windows()
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("# 보이는 창 목록: 창클래스 | 프로그램 | 제목\n")
            for w in wins:
                f.write(f"{w['cls']} | {w['exe']} | {w['title']}\n")
    except Exception:
        return -1
    return len(wins)


def post_key_to_window(hwnd, key_str: str, hold_sec: float = 0.02) -> bool:
    """포커스와 상관없이 지정한 창(hwnd)의 메시지 큐로 키 누름/뗌을 직접 보낸다.
    SendInput과 달리 '지금 포커스된 창'이 아니라 hwnd 창으로만 가므로, 다른 모니터에서
    딴 작업을 해도 거기에는 키가 들어가지 않는다. 지원 안 하는 키/실패면 False
    (절대 SendInput으로 폴백하지 않음 - 폴백하면 사용자가 작업 중인 창에 입력됨)."""
    global _bg_post_message
    if sys.platform != "win32":
        return False
    vk = _vk_for_key(key_str)
    scan = _SCANCODE_TABLE.get((key_str or "").lower()) if SCANCODE_INPUT_OK else None
    if vk is None or scan is None:
        return False
    try:
        if _bg_post_message is None:
            from ctypes import wintypes
            fn = ctypes.windll.user32.PostMessageW
            fn.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            fn.restype = wintypes.BOOL
            _bg_post_message = fn
        down_lparam = 1 | (scan << 16)
        up_lparam = 1 | (scan << 16) | (1 << 30) | (1 << 31)
        ok1 = _bg_post_message(hwnd, 0x0100, vk, down_lparam)   # WM_KEYDOWN
        if hold_sec > 0:
            time.sleep(hold_sec)
        ok2 = _bg_post_message(hwnd, 0x0101, vk, up_lparam)     # WM_KEYUP
        return bool(ok1 and ok2)
    except Exception:
        return False


def _type_slowly(kb, text: str, delay: float = 0.012):
    """한꺼번에 몰아 치면 게임이 글자를 놓치는 경우가 있어서(특히 맨 앞 "/p" 같은
    채널 명령어가 깨지면 "알 수 없는 명령어" 메시지가 뜸) 글자마다 아주 짧게 쉰다."""
    text = text.replace("\r", " ").replace("\n", " ")  # 줄바꿈이 섞이면 중간에 전송돼 버림
    for ch in text:
        # pynput의 kb.type 은 영문 소문자를 가상키로 보내서 한/영 IME가 한글이면 자모로 깨짐
        # -> 유니코드 입력을 우선 사용하고, 실패할 때만 기존 방식으로 폴백
        if not (SCANCODE_INPUT_OK and send_unicode_char(ch)):
            kb.type(ch)
        time.sleep(delay)


def auto_send_to_game(text: str) -> bool:
    """와우 창을 찾아 포그라운드로 올리고, 채팅 입력창을 열어 text를 치고 엔터로
    전송을 시도한다. 창을 못 찾거나 어떤 이유로든 실패하면 예외 없이 False만
    반환 (클립보드 복사는 별도로 항상 되어 있으니, 실패해도 사용자가 직접
    Ctrl+V로 붙여넣기만 하면 됨). 게임/키보드 API 특성상 100% 보장은 못함."""
    if sys.platform != "win32" or not PYNPUT_OK:
        return False
    try:
        hwnd = find_wow_window_hwnd()
        if not hwnd:
            return False
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        time.sleep(0.15)
        kb = KeyboardController()
        kb.press(pynput_keyboard.Key.enter)
        kb.release(pynput_keyboard.Key.enter)
        time.sleep(0.15)
        if text.startswith("/") and " " in text:
            # 슬래시 명령어는 먼저 치고 채널이 바뀔 시간을 준 뒤 나머지를 입력
            cmd, rest = text.split(" ", 1)
            _type_slowly(kb, cmd)
            kb.press(pynput_keyboard.Key.space)
            kb.release(pynput_keyboard.Key.space)
            time.sleep(0.12)
            _type_slowly(kb, rest)
        else:
            _type_slowly(kb, text)
        time.sleep(0.08)
        kb.press(pynput_keyboard.Key.enter)
        kb.release(pynput_keyboard.Key.enter)
        return True
    except Exception:
        return False


GEMINI_SYSTEM_PROMPT = (
    "너는 MMORPG 월드 오브 워크래프트(WoW) 게임 채팅을 실시간으로 번역하는 "
    "전문 번역가야. 입력 문장은 게임 화면을 OCR로 캡처한 것이라 띄어쓰기가 "
    "틀리거나 글자가 일부 깨져 있을 수 있어. 그런 오탈자/노이즈는 문맥으로 "
    "자연스럽게 추측해서 매끄러운 한국어 게이머 말투로 번역해.\n\n"
    "가장 중요한 원칙: 절대 사전적/축자적으로 직역하지 마. 모든 표현을 "
    "'와우를 플레이하는 게이머가 지금 이 순간 파티/공격대 채팅에서 그 뜻으로 "
    "썼을 가능성'을 기준으로 해석해. 일상 대화에서의 뜻이 아니라 게임 맥락의 "
    "관용적 의미를 우선해.\n\n"
    "자주 쓰이는 와우/게임 은어·줄임말 예시(이 목록에 없는 것도 같은 방식으로 "
    "유추해서 게임 맥락으로 옮겨):\n"
    "ty/thx=고마워, np=문제없어/괜찮아, gg=수고했어/잘했다, gz/grats=축하해, "
    "brb=잠깐만/금방올게, afk=자리비움, oom=마나없음, cd=재사용대기시간, "
    "res/rez=부활, ress=부활시켜줘, pst=귓속말해줘, inc=온다/몹온다, "
    "lfg=파티구함, lfm=사람구함, wtb=삽니다, wts=팝니다, wtt=교환합니다, "
    "pull=몹끌어오기, wipe=전멸, add=쫄몹/추가몹, cc=군중제어기, "
    "kite=거리유지하며공격, agro/aggro=어그로, dc=접속끊김, rdy=준비됐어, "
    "1/2/3(숫자만)=파티원 순번 지정, sry/soz=미안, nvm=신경쓰지마, "
    "wtf/wut=뭐야/이게뭐지, lol/lel=ㅋㅋ, ez=쉽네, gl/gl hf=행운을빌어, "
    "rip=죽었다/망했다, ss=사망(디아블로식 표현일 수도 있음, 문맥상 죽음/스크린샷 "
    "둘 다 가능하니 문맥으로 판단), inv=초대해줘, hs=귀환석/사냥꾼 야수길들이기 "
    "문맥에 따라 판단.\n"
    "탱힐딜=탱커·힐러·딜러(파티 구성), tank=탱커, heal/healer=힐러, dps=딜러, "
    "m+/mythic+=쐐기(쐐기돌 던전), key=쐐기돌, ilvl=아이템레벨, bis=최고급장비, "
    "bl/lust/hero=블러드러스트(영웅심), sum/summon=소환해줘, port=차원문, "
    "boost/carry=대리/버스, run=한 판 돌기, need/greed=필요/탐욕, ninja=아이템 먹튀, "
    "lfm/lfg/wts/wtb/wtt는 문장 맨 앞에 오면 모집·판매·구매·교환 공지임. "
    "이런 약어가 섞인 문장은 게임 뜻으로 번역해.\n\n"
    "문장을 그대로 옮기지 말고 뜻만 살려서 자연스럽게 재구성해도 돼. 실제 한국 "
    "게이머가 파티/길드 채팅에 치듯 짧고 캐주얼한 구어체로 써. 아이템명·스킬명 "
    "등 대괄호 [ ] 안의 고유명사나 숫자는 번역하지 말고 원문 그대로 유지해. "
    "출력은 번역된 한국어 문장 한 줄만, 설명이나 따옴표, 원문 반복 없이 출력해.\n\n"
    "입력 문장 뒤에 `<<앞선말: ...>>`가 붙어 있으면, 그건 같은 사람이 방금 전에 한 말이야. "
    "문맥 파악용으로만 쓰고 절대 번역해서 출력하지 마. 앞선 말과 이어지는 말이면 그 "
    "흐름(예: 모집 공지의 이어지는 조건, 앞 질문에 대한 답)에 맞춰 뜻을 살려 번역해. "
    "앞선말은 같은 화자의 직전 발언이야. 현재 문장의 생략된 주어·대상·응답 의도를 "
    "해석하는 데만 써. 앞선말을 현재 번역에 합치거나 반복하지 말고, 다른 사람 말과도 섞지 마.\n\n"
    "단, 입력이 사람이 실제로 한 회화 문장이 아니면 번역하지 말고 정확히 `[무시]` 네 글자만 "
    "출력해. 해당하는 경우: OCR 잡음이나 의미 없는 글자·기호·숫자 조합(예: `SRE AW HE AS`, "
    "`9430] CHA]... [452`), 애드온/시스템이 내는 코드나 수치, 이름이나 아이템 이름만 나열한 것, "
    "hi/hello/gg/bye/ty 같은 단순 인사·감탄·한 단어. 뜻이 통하는 문장일 때만 번역해."
)

GEMINI_MODEL = "gemini-2.5-flash-lite"  # 무료 키 기본 모델. 메뉴 > 번역 설정 > Gemini 모델 설정 에서 요금제별로 바꿀 수 있음

# 채팅이 몰릴 때 메시지마다 API를 한 번씩 부르면 무료 한도/지연 때문에 줄이 밀림.
# 몰려 있는 메시지들을 한 번의 요청으로 묶어서 번역한다.
GEMINI_BATCH_SYSTEM_PROMPT = (
    GEMINI_SYSTEM_PROMPT
    + "\n\n[일괄 번역 모드] 입력은 `번호|문장` 형식의 여러 줄이야. 각 줄을 서로 "
    "독립적으로 번역하고, 반드시 같은 번호를 붙여 `번호|번역` 형식으로 입력 줄 수와 "
    "똑같이 한 줄씩만 출력해. 설명, 빈 줄, 따옴표, 원문 반복은 금지. 위에서 말한 "
    "'한 줄만 출력' 규칙은 각 번호 줄에 적용돼. 회화가 아닌 줄은 `번호|[무시]`로 출력해."
)
GEMINI_BATCH_MAX = 12

# 번역 결과 대신 UI로 보내는 표식 (일반 번역문과 절대 겹치지 않는 값)
TRANSLATE_IGNORE = "\x00IGNORE"  # Gemini가 "회화가 아님"으로 판단 -> 표시하지 않음
TRANSLATE_FAILED = "\x00FAILED"  # 모든 엔진이 실패 -> 표시하지 않음(하단에 오류 사유가 뜸)


def is_ignore_marker(text) -> bool:
    t = (text or "").strip().strip('`"\'.[]() ')
    return t == "무시"


_NUMBERED_LINE_RE = re.compile(r'^\s*(\d+)\s*[|.):：]\s*(.*\S)\s*$')


def parse_numbered_translations(raw: str, n: int) -> dict:
    """`1|번역` 형식의 일괄 응답을 {번호: 번역}로 파싱. 형식이 어긋난 줄/범위를
    벗어난 번호/중복 번호는 버린다(그 항목은 호출 쪽에서 폴백 처리)."""
    out = {}
    if not raw:
        return out
    for line in raw.splitlines():
        m = _NUMBERED_LINE_RE.match(line)
        if not m:
            continue
        idx = int(m.group(1))
        txt = m.group(2).strip().strip('"\'“”')
        if 1 <= idx <= n and txt and idx not in out:
            out[idx] = txt
    return out


# API를 아예 안 부르고 즉시 번역하는 흔한 게임 채팅 줄임말(통째로 일치할 때만).
_LOCAL_SLANG = {
    "gg": "수고했어", "ggs": "수고했어", "ggwp": "수고했어", "wp": "잘했어", "gj": "잘했어",
    "ty": "고마워", "thx": "고마워", "tx": "고마워", "thanks": "고마워", "thankyou": "고마워",
    "tyvm": "정말 고마워", "tysm": "정말 고마워",
    "np": "괜찮아", "nt": "아깝다", "gl": "행운을 빌어", "glhf": "행운을 빌어",
    "gz": "축하해", "grats": "축하해", "congrats": "축하해",
    "lol": "ㅋㅋ", "lmao": "ㅋㅋㅋ", "haha": "ㅋㅋ", "hehe": "ㅋㅋ", "xd": "ㅋㅋ",
    "brb": "금방 올게", "afk": "자리비움", "rdy": "준비됐어", "ready": "준비됐어",
    "ok": "오케이", "okay": "오케이", "k": "ㅇㅋ", "kk": "ㅇㅋ",
    "yes": "응", "yep": "응", "yea": "응", "yeah": "응", "ya": "응", "y": "응", "ye": "응",
    "no": "아니", "nope": "아니", "nah": "아니", "n": "아니",
    "nice": "좋네", "ez": "쉽네", "rip": "사망", "inc": "온다", "omg": "헐", "wtf": "뭐야 이게",
    "sry": "미안", "sorry": "미안", "soz": "미안", "pls": "제발", "plz": "제발", "idk": "몰라",
    "hi": "안녕", "hello": "안녕", "hey": "안녕", "yo": "안녕", "wb": "어서와",
    "bye": "잘가", "bb": "잘가", "cya": "나중에 봐", "gn": "잘 자", "gm": "좋은 아침",
    "oom": "마나 없음",
    # 스페인어/러시아어 인사·줄임말
    "hola": "안녕", "buenas": "안녕", "chao": "잘가", "adios": "잘가", "gracias": "고마워",
    "vale": "오케이", "si": "응", "привет": "안녕", "здарова": "안녕", "хай": "안녕",
    "ку": "안녕", "пока": "잘가", "спасибо": "고마워", "спс": "고마워", "ок": "오케이",
    "да": "응", "нет": "아니", "лол": "ㅋㅋ", "кек": "ㅋㅋ", "ага": "응", "хаха": "ㅋㅋ",
}

# 인사/줄임말 뒤에 붙는 호칭: "hi all", "gg guys", "ty everyone" 같은 건 인사로 본다
_ADDRESS_WORDS = {
    "all", "guys", "guy", "everyone", "everybody", "team", "ppl", "people", "bro", "mate",
    "dude", "man", "sir", "folks", "fam", "boys", "girls", "gang", "chat", "there", "again",
    "so", "much", "very", "a", "lot", "u", "you", "too", "both", "now",
    "todos", "amigos", "chicos", "equipo", "gente",
    "всем", "ребята", "народ", "парни", "друзья", "все",
}


def _slang_lookup(token: str):
    """토큰이 알려진 줄임말이면 한국어 뜻, 아니면 None. (gggg, tyyy 같은 늘임도 처리)"""
    cand = (token, re.sub(r'(.)\1{2,}', r'\1\1', token), re.sub(r'(.)\1+', r'\1', token))
    for k, c in enumerate(cand):
        if c in _LOCAL_SLANG and (k < 2 or len(c) >= 2):
            return _LOCAL_SLANG[c]
    return None


def is_pleasantry_only(msg: str) -> bool:
    """인사/줄임말(+호칭)로만 이뤄진 메시지인지: hi, hello, gg, bye, ty all, gg wp guys ...
    이런 건 번역해줄 필요가 없다(사용자가 이미 아는 말)."""
    tokens = re.sub(r"[^\w\s]", " ", (msg or "").lower()).split()
    if not tokens or len(tokens) > 5:
        return False
    hits = 0
    for t in tokens:
        if _slang_lookup(t) is not None:
            hits += 1
        elif t in _ADDRESS_WORDS or re.sub(r'(.)\1+', r'\1', t) in _ADDRESS_WORDS:
            continue
        else:
            return False
    return hits >= 1


def local_slang_translate(msg: str):
    """메시지 전체가 알려진 줄임말(들)로만 이뤄져 있으면 한국어로 즉시 변환, 아니면 None."""
    tokens = re.sub(r"[^\w\s]", " ", (msg or "").lower()).split()
    if not tokens or len(tokens) > 4:
        return None
    out = []
    for t in tokens:
        hit = _slang_lookup(t)
        if hit is None:
            return None
        out.append(hit)
    return " ".join(out)


def build_reverse_system_prompt(target_lang_name: str) -> str:
    """한국어 -> 외국어 답장 번역용 프롬프트 (받은 메시지의 언어로 자동 매칭)."""
    return (
        f"너는 온라인 게임 채팅에서 한국어를 {target_lang_name}로 번역하는 번역가야. "
        f"입력은 한국어 문장이고, 실제 게이머가 채팅으로 답장하듯 짧고 자연스럽고 "
        f"캐주얼한 구어체 {target_lang_name}로 번역해. 직역하지 말고 뜻을 살려서 "
        "자연스럽게 재구성해도 돼. 설명이나 따옴표, 원문 반복 없이 번역 결과 한 줄만 "
        "출력해."
    )



# 답장 전송 채널: (표시 이름, 앞에 붙일 슬래시 명령어). 영문 명령어는 한국어 클라이언트
# 에서도 그대로 동작함. 첫 항목은 접두어 없이 지금 열린 채팅창 채널로 전송.
REPLY_CHANNELS = [
    ("현재 채널", ""),
    ("파티", "/p "),
    ("일반", "/s "),
    ("공격대", "/raid "),
    ("길드", "/g "),
    ("외침", "/y "),
    ("인스턴스", "/i "),
    ("귓속말 답장", "/r "),
]

# 답장 번역 언어. 자동은 마지막으로 감지한 외국어를 사용한다.
REPLY_LANGUAGES = [
    ("자동(최근 감지)", ""), ("영어", "en"), ("러시아어", "ru"),
    ("스페인어", "es"), ("포르투갈어", "pt"), ("중국어(간체)", "zh-CN"),
]


class TokenBucket:
    """레이드처럼 메시지가 순간적으로 몰릴 때는 빠르게 여러 건을 통과시키고,
    그 여유분(버스트)을 다 쓰면 그때부터 완만하게 속도를 늦추는 방식의
    스로틀. 고정 간격(예: "무조건 2초에 한 번")보다 실제 채팅 패턴(평소엔
    뜸하다가 전투 중에 몰림)에 훨씬 잘 맞음.
    capacity: 한번에 몰아 쓸 수 있는 최대 버스트 개수
    refill_rate: 초당 채워지는 토큰 개수(=평균적으로 허용하는 초당 요청 수)
    """

    def __init__(self, capacity: float, refill_rate: float):
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.tokens = capacity
        self.last_refill = time.monotonic()
        self.lock = threading.Lock()

    def wait_for_token(self):
        while True:
            with self.lock:
                now = time.monotonic()
                elapsed = now - self.last_refill
                self.last_refill = now
                self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
                if self.tokens >= 1:
                    self.tokens -= 1
                    return
                wait_needed = (1 - self.tokens) / self.refill_rate
            time.sleep(wait_needed)


class TranslateManager(QObject):
    # msg_id, channel, sender, original, translated, lang_name, lang_code
    result_ready = Signal(int, str, str, str, str, str, str)
    reverse_ready = Signal(str, str, bool, str)  # ko_text, translated_text(실패시 빈 문자열), auto_sent, 채널 접두어
    engine_error = Signal(str)

    def __init__(self, max_workers: int = 4, gemini_api_key: str = "",
                 gemini_tier: str = "free", gemini_model: str = ""):
        super().__init__()
        self.gemini_model = (gemini_model or "").strip() or GEMINI_MODEL
        self.gemini_tier = "free"
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        # 요청마다 TLS 연결을 새로 맺지 않도록 세션(커넥션 풀) 재사용
        self._http = requests.Session()
        self._stopped = False
        self.gemini_api_key = gemini_api_key
        # 폴백용 구글: 몰릴 때 순간 차단을 피하려고 토큰버킷(버스트 6건, 이후 초당 3건)
        self._google_bucket = TokenBucket(capacity=6, refill_rate=3.0)
        # 구글이 완전히 막혔을 때 매번 3번씩 재시도하며 시간 낭비하지 않도록 연속 2회
        # 실패하면 45초간 구글을 건너뛰고 바로 마이메모리로 넘어가는 회로차단기
        self._google_circuit_open_until = 0.0
        self._google_consecutive_failures = 0
        self._GOOGLE_CIRCUIT_COOLDOWN = 45.0  # 초
        self._GOOGLE_CIRCUIT_THRESHOLD = 2  # 연속 실패 횟수
        # deep_translator는 내부 요청에 timeout이 없어 멈출 수 있으므로, 별도 풀에서
        # 돌리고 결과를 기다리는 시간을 제한한다.
        self._blocking_call_executor = ThreadPoolExecutor(max_workers=8)
        # Gemini가 한도(429)에 걸리면 이 시각까지는 Gemini를 건너뛰고 바로 폴백으로
        self._gemini_cooldown_until = 0.0

        # Gemini 무료 티어 RPM 한도는 모델/시점마다 달라서 정확히 알 수 없지만,
        # flash-lite 계열은 보통 flash 본판보다 한도가 넉넉한 편. 레이드처럼
        # 채팅이 몰릴 때 첫 여러 건은 빠르게 통과시키고(버스트), 그 이후부터
        # 초당 0.5건(=평균 2초에 한 번) 페이스로 완만하게 늦추는 토큰버킷.
        self._gemini_bucket = TokenBucket(capacity=5, refill_rate=0.5)
        self.set_gemini_tier(gemini_tier)
        # 같은 닉네임이 연달아 한 말을 문맥으로 이어주기 위한 기록 (닉네임별, 최근 N개)
        self._sender_hist = {}
        self._sender_hist_lock = threading.Lock()
        self._gem_batch_queue = queue.Queue()
        self._gem_batch_thread = None
        self._gem_batch_lock = threading.Lock()
        # Worker threads may finish language detection out of order. Tickets preserve
        # the original OCR submission order at the Gemini FIFO queue boundary.
        self._submit_order = itertools.count()
        self._submit_order_cv = threading.Condition()
        self._next_submit_order = 0

    def set_gemini_tier(self, tier: str):
        """free: 무료 키 한도에 맞춰 천천히(버스트 5, 초당 0.5건).
        paid: 유료 결제 키라 한도 여유가 커서 거의 대기 없이(버스트 20, 초당 5건)."""
        self.gemini_tier = "paid" if tier == "paid" else "free"
        if self.gemini_tier == "paid":
            self._gemini_bucket = TokenBucket(capacity=20, refill_rate=5.0)
        else:
            self._gemini_bucket = TokenBucket(capacity=5, refill_rate=0.5)
        self._gemini_cooldown_until = 0.0

    SENDER_CTX_MAX = 3      # 문맥으로 붙일 같은 사람의 직전 발언 최대 개수
    SENDER_CTX_TTL = 90.0   # 이 시간(초)이 지난 발언은 문맥에서 제외
    SENDER_CTX_CHARS = 160  # 문맥 한 줄당 최대 글자 수

    def _take_sender_context(self, sender: str, msg: str):
        """같은 닉네임의 최근 발언을 돌려주고, 이번 발언을 기록한다.
        (submit은 화면에 나온 순서대로 호출되므로 여기서 해야 순서가 정확함)"""
        key = (sender or "").strip().lower()
        if not key:
            return []
        now = time.monotonic()
        with self._sender_hist_lock:
            hist = self._sender_hist.get(key)
            if hist is None:
                hist = deque(maxlen=self.SENDER_CTX_MAX)
                self._sender_hist[key] = hist
            ctx = [m for t, m in hist if now - t <= self.SENDER_CTX_TTL]
            hist.append((now, msg))
            if len(self._sender_hist) > 300:  # 오래된 닉네임 정리
                for k in [k for k, h in self._sender_hist.items()
                          if not h or now - h[-1][0] > self.SENDER_CTX_TTL]:
                    self._sender_hist.pop(k, None)
        return ctx

    def submit(self, msg_id, channel, sender, msg):
        if self._stopped:
            return
        ctx = self._take_sender_context(sender, msg)
        order = next(self._submit_order)
        self._executor.submit(self._translate_job, msg_id, channel, sender, msg, ctx, order)

    def submit_reverse(self, ko_text: str, target_code: str, target_name: str, prefix: str = ""):
        if self._stopped:
            return
        self._executor.submit(self._reverse_job, ko_text, target_code, target_name, prefix)

    def _wait_submit_turn(self, order):
        if order is None:
            return not self._stopped
        with self._submit_order_cv:
            while order != self._next_submit_order and not self._stopped:
                self._submit_order_cv.wait(timeout=0.2)
            return not self._stopped

    def _advance_submit_turn(self):
        with self._submit_order_cv:
            self._next_submit_order += 1
            self._submit_order_cv.notify_all()

    # ---- 개별 엔진 호출 ----
    _GOOGLE_ERROR_SIGNS = (
        "server error", "that's an error", "that's all we know",
        "error 500", "error 503",
    )

    def _is_google_error_page(self, text: str) -> bool:
        if not text:
            return False
        low = text.lower()
        return any(sign in low for sign in self._GOOGLE_ERROR_SIGNS)

    def _translate_google(self, msg: str, _attempt: int = 0):
        if GoogleTranslator is None:
            return None
        now0 = time.monotonic()
        if now0 < self._google_circuit_open_until:
            return None  # 최근에 계속 막혀서 쿨다운 중 - 바로 포기하고 다음 엔진으로
        self._google_bucket.wait_for_token()
        max_attempts = 3
        try:
            result = GoogleTranslator(source='auto', target='ko').translate(msg)
            if not result or self._is_google_error_page(result):
                if _attempt < max_attempts - 1:
                    time.sleep(0.6 * (_attempt + 1))
                    return self._translate_google(msg, _attempt=_attempt + 1)
                self._google_consecutive_failures += 1
                if self._google_consecutive_failures >= self._GOOGLE_CIRCUIT_THRESHOLD:
                    self._google_circuit_open_until = time.monotonic() + self._GOOGLE_CIRCUIT_COOLDOWN
                    self.engine_error.emit(
                        f"구글 번역 연속 실패 - {int(self._GOOGLE_CIRCUIT_COOLDOWN)}초간 구글 건너뛰고 마이메모리 사용"
                    )
                else:
                    self.engine_error.emit("구글 번역 실패 (일시 차단 또는 빈 응답, 3회 재시도 후 포기) - 마이메모리로 대체")
                return None
            self._google_consecutive_failures = 0
            self._google_circuit_open_until = 0.0
            return result
        except Exception as e:
            if _attempt < max_attempts - 1:
                time.sleep(0.6 * (_attempt + 1))
                return self._translate_google(msg, _attempt=_attempt + 1)
            self._google_consecutive_failures += 1
            if self._google_consecutive_failures >= self._GOOGLE_CIRCUIT_THRESHOLD:
                self._google_circuit_open_until = time.monotonic() + self._GOOGLE_CIRCUIT_COOLDOWN
                self.engine_error.emit(
                    f"구글 번역 연속 실패 - {int(self._GOOGLE_CIRCUIT_COOLDOWN)}초간 구글 건너뛰고 마이메모리 사용"
                )
            else:
                self.engine_error.emit(f"구글 번역 오류: {str(e)[:40]} - 마이메모리로 대체")
            return None

    # MyMemory는 구글/DeepL과 달리 'auto'(자동감지)나 짧은 코드('ko','ru' 등)를
    # 지원하지 않고, 국가 코드까지 붙은 자기만의 코드 체계를 씀(예: 'ko-KR',
    # 'ru-RU'). 예전에 source='auto', target='ko'로 호출했던 건 사실 매번
    # "No support for the provided language" 예외를 내며 조용히 실패하고
    # 있었음 — 지금은 감지된 원문 언어를 실제 지원 코드로 매핑해서 넘긴다.
    _MYMEMORY_LANG_MAP = {
        'ko': 'ko-KR', 'en': 'en-US', 'ru': 'ru-RU', 'es': 'es-ES',
        'pt': 'pt-PT', 'zh-CN': 'zh-CN',
    }

    _MYMEMORY_TARGET_KO = 'ko-KR'

    def _translate_mymemory(self, msg: str, source_lang_code: str = None):
        """구글/DeepL이 둘 다 막혔을 때의 최후 보루. 무료라 품질은 구글보다
        떨어지지만 별개의 서비스라 구글 IP 차단과는 무관하게 동작함."""
        if MyMemoryTranslator is None:
            return None
        src = self._MYMEMORY_LANG_MAP.get(source_lang_code)
        if not src:
            # 원문 언어를 못 받았으면(예: 답장 번역 경로) 가장 흔한 영어로 시도.
            # MyMemory는 진짜 자동감지가 없어서 뭐라도 구체적인 코드가 필요함.
            src = 'en-US'
        try:
            future = self._blocking_call_executor.submit(
                lambda: MyMemoryTranslator(source=src, target=self._MYMEMORY_TARGET_KO).translate(msg)
            )
            return future.result(timeout=6) or None
        except Exception as e:
            self.engine_error.emit(f"마이메모리 번역도 실패: {str(e)[:40]}")
            return None

    def _translate_gemini(self, msg: str, _retry: bool = True, system_prompt: str = None,
                           _rate_limit_attempt: int = 0, _skip_throttle: bool = False):
        if not self.gemini_api_key:
            self.engine_error.emit("Gemini 키가 설정 안 됨")
            return None
        if time.monotonic() < self._gemini_cooldown_until:
            return None  # 한도 초과 쿨다운 중 - 바로 폴백으로
        if not _skip_throttle:
            self._gemini_bucket.wait_for_token()
        try:
            resp = self._http.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent",
                params={"key": self.gemini_api_key},
                json={
                    "system_instruction": {"parts": [{"text": system_prompt or GEMINI_SYSTEM_PROMPT}]},
                    "contents": [{"parts": [{"text": msg}]}],
                },
                timeout=15,
            )
            if resp.status_code == 429:
                # 한도 초과. 여기서 sleep으로 기다리면 뒤에 줄 선 메시지들이 전부 같이
                # 밀리므로, 일정 시간(서버가 준 Retry-After, 없으면 20초) Gemini를
                # 건너뛰고 그동안 오는 메시지는 바로 구글→마이메모리 폴백으로 처리한다.
                retry_after = resp.headers.get("Retry-After")
                try:
                    wait_s = float(retry_after) if retry_after else 20.0
                except ValueError:
                    wait_s = 20.0
                wait_s = max(5.0, min(wait_s, 60.0))
                self._gemini_cooldown_until = time.monotonic() + wait_s
                if self.gemini_tier == "paid":
                    self.engine_error.emit(f"Gemini 429(크레딧 잔액/한도 확인) - {int(wait_s)}초간 구글 번역으로 대체")
                else:
                    self.engine_error.emit(f"Gemini 한도 초과(429) - {int(wait_s)}초간 구글 번역으로 대체")
                return None
            if not resp.ok:
                self.engine_error.emit(f"Gemini 오류 {resp.status_code}: {resp.text[:40]}")
                return None
            data = resp.json()
            candidates = data.get("candidates", [])
            if not candidates:
                self.engine_error.emit("Gemini 응답에 candidates 없음")
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            if not text:
                self.engine_error.emit("Gemini 응답 텍스트 비어있음")
                return None
            return text
        except requests.exceptions.Timeout:
            if _retry:
                # 첫 타임아웃은 네트워크 순간 지연일 수 있으니 조용히 한 번 더 시도
                return self._translate_gemini(msg, _retry=False, system_prompt=system_prompt,
                                              _skip_throttle=_skip_throttle)
            self.engine_error.emit("Gemini 응답 지연 - 구글 번역으로 대체")
            return None
        except Exception as e:
            self.engine_error.emit(f"Gemini 오류: {e}")
            return None

    # ---- Gemini 일괄(batch) 번역 ----
    def _ensure_gem_batcher(self):
        with self._gem_batch_lock:
            if self._gem_batch_thread is None or not self._gem_batch_thread.is_alive():
                self._gem_batch_thread = threading.Thread(
                    target=self._gem_batch_loop, daemon=True
                )
                self._gem_batch_thread.start()

    def _gemini_batched(self, msg: str, ctx=None, order=None):
        """메시지를 일괄 큐에 넣고 결과를 기다림. 동시에 몰린 메시지들은 한
        번의 API 요청으로 같이 번역됨. 실패하면 None(→ 기존 폴백 체인)."""
        if not self.gemini_api_key or time.monotonic() < self._gemini_cooldown_until:
            if not self._wait_submit_turn(order):
                return None
            self._advance_submit_turn()
            if not self.gemini_api_key:
                self.engine_error.emit("Gemini 키가 설정 안 됨")
            return None  # 키가 없거나 쿨다운이면 순서만 넘기고 폴백
        self._ensure_gem_batcher()
        fut = Future()
        text = msg
        if ctx:
            # 같은 닉네임의 앞선 말은 문맥 참고용으로만 붙임 (번역 대상은 msg 하나)
            prev = " / ".join(c.replace("\n", " ")[: self.SENDER_CTX_CHARS] for c in ctx)
            text = f"{msg} <<앞선말: {prev}>>"
        if not self._wait_submit_turn(order):
            return None
        self._gem_batch_queue.put((text, fut))
        self._advance_submit_turn()
        try:
            return fut.result(timeout=25)
        except Exception:
            self.engine_error.emit("Gemini 응답 대기 시간 초과(25초) - 구글 번역으로 대체")
            return None

    def _gem_batch_loop(self):
        while not self._stopped:
            try:
                first = self._gem_batch_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                # 요청 한도에 걸려 기다리는 동안 새 메시지는 큐에 계속 쌓이고,
                # 풀리는 순간 한꺼번에 묶여 나감(많이 밀릴수록 한 번에 더 많이 처리).
                self._gemini_bucket.wait_for_token()
                time.sleep(0.04 if self.gemini_tier == "paid" else 0.12)  # 유료 설정은 대기 최소화, 무료 설정은 동시 메시지를 더 모음
                batch = [first]
                while len(batch) < GEMINI_BATCH_MAX:
                    try:
                        batch.append(self._gem_batch_queue.get_nowait())
                    except queue.Empty:
                        break
                self._run_gemini_batch(batch)
            except Exception:
                for _, fut in [first]:
                    if not fut.done():
                        fut.set_result(None)

    def _run_gemini_batch(self, batch):
        msgs = [m for m, _ in batch]
        try:
            if len(batch) == 1:
                results = {1: self._translate_gemini(msgs[0], _skip_throttle=True)}
            else:
                numbered = "\n".join(
                    f"{i + 1}|{m.replace(chr(10), ' ')}" for i, m in enumerate(msgs)
                )
                raw = self._translate_gemini(
                    numbered, system_prompt=GEMINI_BATCH_SYSTEM_PROMPT, _skip_throttle=True
                )
                results = parse_numbered_translations(raw, len(msgs))
        except Exception:
            results = {}
        missing = sum(1 for i in range(len(batch)) if not results.get(i + 1))
        if 0 < missing < len(batch):
            self.engine_error.emit(f"Gemini 일괄 응답에서 {missing}줄 누락 - 해당 줄은 구글 번역으로 대체")
        for i, (_, fut) in enumerate(batch):
            if not fut.done():
                fut.set_result(results.get(i + 1))

    def _translate_job(self, msg_id, channel, sender, msg, ctx=None, order=None):
        translated = msg
        lang_name = ""
        lang_code = ""
        try:
            if is_korean(msg):
                if self._wait_submit_turn(order):
                    self._advance_submit_turn()
            else:
                lang_code_raw, lang_name = detect_lang_code_and_name(msg)
                lang_code = lang_code_raw or ""
                slang = local_slang_translate(msg)
                if slang:
                    if self._wait_submit_turn(order):
                        self._advance_submit_turn()
                    translated = slang  # API 호출 없이 즉시 번역
                else:
                    result = (self._gemini_batched(msg, ctx, order) or self._translate_google(msg)
                              or self._translate_mymemory(msg, lang_code_raw))
                    if not result:
                        translated = TRANSLATE_FAILED
                    elif is_ignore_marker(result):
                        translated = TRANSLATE_IGNORE
                    else:
                        translated = result
        except Exception:
            translated = TRANSLATE_FAILED
        finally:
            # Exceptions must not strand later OCR tickets; a Gemini timeout can happen
            # after this ticket was already advanced at FIFO enqueue time.
            if order is not None:
                with self._submit_order_cv:
                    already_advanced = order < self._next_submit_order
                if not already_advanced and self._wait_submit_turn(order):
                    self._advance_submit_turn()
        if not self._stopped:
            self.result_ready.emit(msg_id, channel, sender, msg, translated, lang_name, lang_code)

    # ---- 답장 번역 (한국어 -> 상대방 언어) ----
    def _call_with_timeout(self, fn, timeout: float = 8.0):
        """deep_translator는 내부 요청에 timeout이 없어 멈출 수 있으므로 별도 풀에서 실행."""
        return self._blocking_call_executor.submit(fn).result(timeout=timeout)

    def translate_reverse(self, text: str, target_code: str, target_name: str):
        """한국어 → 상대 언어. Gemini → 구글 → 마이메모리 순으로 시도하고, 전부
        실패하면 None을 돌려준다(예전엔 한국어 원문을 그대로 돌려줘서 번역이 안 된
        한국어가 게임 채팅으로 그대로 전송되는 문제가 있었음)."""
        # 1) Gemini
        try:
            r = self._translate_gemini(text, system_prompt=build_reverse_system_prompt(target_name))
            if r:
                return r
        except Exception:
            pass
        # 2) 구글 (회로차단기로 막혀 있으면 건너뜀)
        if GoogleTranslator is not None and time.monotonic() >= self._google_circuit_open_until:
            try:
                self._google_bucket.wait_for_token()
                r = self._call_with_timeout(
                    lambda: GoogleTranslator(source='ko', target=target_code).translate(text)
                )
                if r and not self._is_google_error_page(r):
                    return r
            except Exception:
                pass
        # 3) 마이메모리 (국가코드 체계가 달라 매핑이 있는 언어만)
        mm_target = self._MYMEMORY_LANG_MAP.get(target_code)
        if MyMemoryTranslator is not None and mm_target:
            try:
                r = self._call_with_timeout(
                    lambda: MyMemoryTranslator(source='ko-KR', target=mm_target).translate(text)
                )
                if r:
                    return r
            except Exception:
                pass
        return None

    def _reverse_job(self, ko_text: str, target_code: str, target_name: str, prefix: str = ""):
        translated = self.translate_reverse(ko_text, target_code, target_name)
        if not translated:
            # 번역 실패: 아무것도 전송하지 않고 실패만 알림
            if not self._stopped:
                self.reverse_ready.emit(ko_text, "", False, prefix)
            return
        # 게임 창 자동 포커스+타이핑은 Qt와 무관한 OS 레벨 호출이라 여기 백그라운드
        # 스레드에서 바로 시도해도 안전함 (클립보드 복사는 Qt 자원이라 메인
        # 스레드의 신호 핸들러 쪽에서 처리). 채널 접두어(/p 등)를 앞에 붙여 전송.
        auto_sent = auto_send_to_game(prefix + translated)
        if not self._stopped:
            self.reverse_ready.emit(ko_text, translated, auto_sent, prefix)

    def stop(self):
        self._stopped = True
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._blocking_call_executor.shutdown(wait=False, cancel_futures=True)
        try:
            self._http.close()
        except Exception:
            pass


# ------------------------------------------------------------------
# 통합 오버레이 위젯
# ------------------------------------------------------------------
class OutlinedTextDelegate(QStyledItemDelegate):
    """리스트 항목 텍스트를 항상 QTextDocument로 그리는 델리게이트.
    - 줄 간격(line_spacing_percent)을 CSS line-height로 제어 (항상 이 경로를
      타야 외곽선/글자색 켜고 끌 때 줄 간격이 달라지지 않음 — 예전엔 옵션이
      꺼져 있을 때만 기본 렌더러를 써서 켰을 때와 높이가 달라 보였음).
    - 외곽선은 8방향으로 살짝 오프셋해서 먼저 그리고, 그 위에 본문을 덧그림.
    overlay_widget에서 text_outline_enabled / text_outline_color /
    text_outline_width / custom_text_color_enabled / custom_text_color /
    line_spacing_percent 값을 읽어와 반영."""

    def __init__(self, overlay_widget, parent=None):
        super().__init__(parent)
        self.overlay_widget = overlay_widget
        # 항목마다 매 paint/sizeHint 때 HTML을 다시 파싱하던 것을 캐시 (200줄 x 스크롤/리사이즈/추가마다 반복됨)
        self._doc_cache = {}
        self._size_cache = {}

    def _resolve_fg(self, index):
        w = self.overlay_widget
        if getattr(w, "custom_text_color_enabled", False):
            return QColor(getattr(w, "custom_text_color", "#FFFFFF"))
        fg_data = index.data(Qt.ForegroundRole)
        if fg_data is None:
            return QColor("#FFFFFF")
        if hasattr(fg_data, "color"):
            return fg_data.color()  # QBrush -> QColor
        return QColor(fg_data)

    def _build_doc(self, text, font, width, color, hilite=None):
        line_h = getattr(self.overlay_widget, "line_spacing_percent", 100)
        key = (text, font.key(), int(width), color.name(),
               tuple(hilite) if hilite else None, line_h)
        doc = self._doc_cache.get(key)
        if doc is None:
            if len(self._doc_cache) > 500:
                self._doc_cache.clear()
            doc = self._make_doc(text, font, width, color, hilite)
            self._doc_cache[key] = doc
        return doc

    def _make_doc(self, text, font, width, color, hilite=None):
        """hilite = (start, end, color_hex) 이면 그 구간(닉네임)만 다른
        색으로 칠함. 전역 "글자 색상 직접 지정"을 켜둬도 닉네임 강조는
        그대로 보여야 의미가 있으므로, 여기서는 무시하지 않고 항상 적용한다
        (base color만 전역 커스텀 색을 따름)."""
        w = self.overlay_widget
        line_h = getattr(w, "line_spacing_percent", 100)
        doc = QTextDocument()
        doc.setDefaultFont(font)
        if width > 0:
            doc.setTextWidth(width)

        if hilite:
            start, end, hcolor = hilite
            start = max(0, min(start, len(text)))
            end = max(start, min(end, len(text)))
            before = html.escape(text[:start]).replace("\n", "<br>")
            mid = html.escape(text[start:end]).replace("\n", "<br>")
            after = html.escape(text[end:]).replace("\n", "<br>")
            body = (
                f"<span style='color:{color.name()};'>{before}</span>"
                f"<span style='color:{hcolor};'>{mid}</span>"
                f"<span style='color:{color.name()};'>{after}</span>"
            )
        else:
            body = html.escape(text).replace("\n", "<br>")

        doc.setHtml(
            f"<div style='line-height:{line_h}%; color:{color.name()}; "
            f"margin:0; padding:0; white-space:pre-wrap;'>{body}</div>"
        )
        return doc

    def paint(self, painter, option, index):
        text = index.data(Qt.DisplayRole) or ""
        fg = self._resolve_fg(index)
        hilite = index.data(SENDER_HILITE_ROLE)
        rect = option.rect
        doc = self._build_doc(text, option.font, rect.width(), fg, hilite=hilite)

        painter.save()
        painter.setClipRect(rect)
        doc_h = doc.size().height()
        y_offset = max(0, int((rect.height() - doc_h) / 2))
        origin = rect.topLeft() + QPoint(0, y_offset)
        ctx = QAbstractTextDocumentLayout.PaintContext()

        w = self.overlay_widget
        if getattr(w, "text_outline_enabled", False):
            ow = max(1, int(getattr(w, "text_outline_width", 2)))
            outline_color = QColor(getattr(w, "text_outline_color", "#000000"))
            # 외곽선은 강조색 구분 없이 전체를 외곽선색 한 가지로 통일해서
            # 8방향으로 먼저 깔아준다 (강조는 본문 색에서만 의미가 있음).
            outline_doc = self._build_doc(text, option.font, rect.width(), outline_color)
            for dx, dy in ((-ow, 0), (ow, 0), (0, -ow), (0, ow),
                           (-ow, -ow), (-ow, ow), (ow, -ow), (ow, ow)):
                painter.save()
                painter.translate(origin + QPoint(dx, dy))
                outline_doc.documentLayout().draw(painter, ctx)
                painter.restore()

        painter.save()
        painter.translate(origin)
        doc.documentLayout().draw(painter, ctx)
        painter.restore()
        painter.restore()

    def sizeHint(self, option, index):
        text = index.data(Qt.DisplayRole) or ""
        width = option.rect.width()
        if width <= 0:
            return super().sizeHint(option, index)
        line_h = getattr(self.overlay_widget, "line_spacing_percent", 100)
        key = (text, option.font.key(), width, line_h)
        h = self._size_cache.get(key)
        if h is None:
            if len(self._size_cache) > 1000:
                self._size_cache.clear()
            doc = self._make_doc(text, option.font, width, QColor("#ffffff"))
            h = int(doc.size().height()) + 8  # 상하 여백
            self._size_cache[key] = h
        return QSize(width, max(h, option.fontMetrics.height() + 8))


class AppearanceDialog(QDialog):
    """화면 표시 설정을 한 창에 모은 대화상자. 슬라이더/체크를 바꾸는 즉시 오버레이에 반영·저장된다."""

    def __init__(self, w):
        super().__init__(None)
        self.w = w
        self.setWindowTitle("외형 설정")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setMinimumWidth(400)
        self.grid = QGridLayout(self)
        self.grid.setColumnStretch(1, 1)
        self._row = 0

        self.opacity_sl = self._slider("배경 투명도", 0, 100, w.overlay_bg_opacity, "%", self._on_opacity)
        self.size_sl = self._slider("글자 크기", 10, 24, w.overlay_font_size, "px", self._on_size)
        self.spacing_sl = self._slider("줄 간격", 50, 200, w.line_spacing_percent, "%", self._on_spacing, step=5)

        # 글꼴
        self.font_lbl = QLabel()
        self.grid.addWidget(QLabel("글꼴"), self._row, 0)
        self.grid.addWidget(self.font_lbl, self._row, 1, 1, 2)
        self._row += 1
        fb = QHBoxLayout()
        for text, fn in (("설치된 글꼴...", w._choose_font_family), ("글꼴 파일...", w._choose_custom_ttf),
                         ("기본값", w._reset_font_family)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=fn: (f(), self._refresh()))
            fb.addWidget(b)
        self.grid.addLayout(fb, self._row, 1, 1, 2)
        self._row += 1

        # 글자 색
        self.color_chk = QCheckBox("글자색 직접 지정")
        self.color_chk.toggled.connect(self._on_color_toggle)
        self.color_btn = QPushButton()
        self.color_btn.clicked.connect(lambda: (w._choose_text_color(), self._refresh()))
        self.grid.addWidget(self.color_chk, self._row, 0, 1, 2)
        self.grid.addWidget(self.color_btn, self._row, 2)
        self._row += 1

        # 외곽선
        self.outline_chk = QCheckBox("글자 외곽선")
        self.outline_chk.toggled.connect(self._on_outline_toggle)
        self.outline_btn = QPushButton()
        self.outline_btn.clicked.connect(lambda: (w._choose_outline_color(), self._refresh()))
        self.grid.addWidget(self.outline_chk, self._row, 0, 1, 2)
        self.grid.addWidget(self.outline_btn, self._row, 2)
        self._row += 1
        self.outline_sl = self._slider("  외곽선 두께", 1, 5, w.text_outline_width, "px", self._on_outline_width)

        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.close)
        self.grid.addWidget(bb, self._row, 0, 1, 3)
        self._refresh()

    def _slider(self, text, lo, hi, val, unit, cb, step=1):
        self.grid.addWidget(QLabel(text), self._row, 0)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        sl.setSingleStep(step)
        sl.setPageStep(max(step, (hi - lo) // 10))
        sl.setValue(max(lo, min(hi, val)))
        lab = QLabel(f"{sl.value()}{unit}")
        lab.setMinimumWidth(52)
        lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        def changed(v):
            if step > 1:
                snapped = round(v / step) * step
                if snapped != v:
                    sl.blockSignals(True)
                    sl.setValue(snapped)
                    sl.blockSignals(False)
                    v = snapped
            lab.setText(f"{v}{unit}")
            cb(v)

        sl.valueChanged.connect(changed)
        self.grid.addWidget(sl, self._row, 1)
        self.grid.addWidget(lab, self._row, 2)
        self._row += 1
        return sl

    @staticmethod
    def _swatch(btn, color):
        c = QColor(color)
        fg = "#000000" if c.lightness() > 128 else "#ffffff"
        btn.setText(c.name().upper())
        btn.setStyleSheet(f"background-color: {c.name()}; color: {fg}; padding: 3px 10px;")

    def _refresh(self):
        w = self.w
        self.font_lbl.setText((w.overlay_font_family or "기본 글꼴")
                              + (f"  ({os.path.basename(w.overlay_custom_ttf_path)})" if w.overlay_custom_ttf_path else ""))
        if self.size_sl.value() != w.overlay_font_size:
            self.size_sl.setValue(w.overlay_font_size)  # 글꼴 대화상자에서 크기가 바뀐 경우 동기화
        for chk, val in ((self.color_chk, w.custom_text_color_enabled), (self.outline_chk, w.text_outline_enabled)):
            chk.blockSignals(True)
            chk.setChecked(val)
            chk.blockSignals(False)
        self._swatch(self.color_btn, w.custom_text_color)
        self._swatch(self.outline_btn, w.text_outline_color)
        self.outline_sl.setEnabled(w.text_outline_enabled)

    def _save(self, key, val):
        self.w.settings.setValue(key, val)

    def _on_opacity(self, v):
        self.w.overlay_bg_opacity = v
        self._save("overlay_bg_opacity", v)
        self.w._apply_appearance()

    def _on_size(self, v):
        self.w.overlay_font_size = v
        self._save("overlay_font_size", v)
        self.w._apply_appearance()
        self.w.list_widget.doItemsLayout()

    def _on_spacing(self, v):
        self.w.line_spacing_percent = v
        self._save("line_spacing_percent", v)
        self.w.list_widget.doItemsLayout()
        self.w.list_widget.viewport().update()

    def _on_color_toggle(self, on):
        self.w.custom_text_color_enabled = bool(on)
        self._save("custom_text_color_enabled", bool(on))
        self.w.list_widget.viewport().update()

    def _on_outline_toggle(self, on):
        self.w.text_outline_enabled = bool(on)
        self._save("text_outline_enabled", bool(on))
        self.outline_sl.setEnabled(bool(on))
        self.w.list_widget.viewport().update()

    def _on_outline_width(self, v):
        self.w.text_outline_width = v
        self._save("text_outline_width", v)
        self.w.list_widget.viewport().update()


class ChatOverlayWidget(QWidget):
    MAX_SEEN = 600

    def __init__(self):
        super().__init__()
        # 이동/리사이즈 중 매 픽셀마다 설정 파일을 쓰던 것을 멈춘 뒤 한 번만 저장하도록 지연
        self._geom_timer = QTimer(self)
        self._geom_timer.setSingleShot(True)
        self._geom_timer.setInterval(400)
        self._geom_timer.timeout.connect(self._save_geometry)
        self.setWindowTitle("WoW 채팅 번역 (OCR)")
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(280, 160)

        self._drag_pos = None
        self.ocr_threads = []
        self.translate_manager = None
        self.watching = False
        self._msg_counter = itertools.count()
        self._pending_items = {}

        # 중복(이미 처리한 줄) 판별용
        self._seen_keys = set()
        self._seen_order = deque()

        self.settings = get_settings()
        self.regions = self._load_regions()
        self.region_border_widgets = []
        self.show_region_borders = self.settings.value("show_region_borders", True, bool)
        self.tesseract_cmd = self.settings.value("tesseract_cmd", "", str)
        self.gemini_api_key = self.settings.value("gemini_api_key", "", str)
        self.gemini_tier = self.settings.value("gemini_tier", "paid", str)  # free / paid
        if self.gemini_tier not in ("free", "paid"):
            self.gemini_tier = "free"
        # 요금제별 모델 (예전 단일 설정값은 무료 모델로 이어받음)
        self.gemini_models = {
            "free": (self.settings.value("gemini_model_free",
                                         self.settings.value("gemini_model", GEMINI_MODEL, str), str)
                     or GEMINI_MODEL),
            "paid": self.settings.value("gemini_model_paid", GEMINI_MODEL_PAID, str) or GEMINI_MODEL_PAID,
        }
        self.gemini_model = self.gemini_models[self.gemini_tier]
        # 파파고 연동은 제거함 - 혹시 예전에 저장된 키가 남아있으면 폐기
        self.settings.remove("papago_client_id")
        self.settings.remove("papago_client_secret")
        self.npc_translate_enabled = self.settings.value("npc_translate_enabled", False, bool)
        self.system_filter_enabled = self.settings.value("system_filter_enabled", True, bool)
        saved_ocr_langs = self.settings.value("ocr_langs", ",".join(DEFAULT_OCR_LANGS), str)
        _allowed_lang_codes = {c for c, _ in TESSERACT_LANG_OPTIONS}
        self.ocr_langs = [l for l in saved_ocr_langs.split(",") if l and l in _allowed_lang_codes]
        if not self.ocr_langs:
            self.ocr_langs = list(DEFAULT_OCR_LANGS)
        for req in TESSERACT_LANG_REQUIRED:
            if req not in self.ocr_langs:
                self.ocr_langs.append(req)
        self._warned_missing_langs = set()
        self.debug_show_unparsed = False

        # 화면 표시(외형) 설정: 글자 크기 / 배경 투명도 (색상 테마 없음)
        self.overlay_font_size = int(self.settings.value("overlay_font_size", 13))
        self.overlay_font_family = self.settings.value("overlay_font_family", "", str)
        # 사용자가 지정한 TTF/OTF 파일 경로. QFontDatabase 등록은 프로그램을
        # 새로 켤 때마다 다시 해줘야 해서, 경로를 저장해뒀다가 시작할 때
        # 한 번 더 등록한다.
        self.overlay_custom_ttf_path = self.settings.value("overlay_custom_ttf_path", "", str)
        if self.overlay_custom_ttf_path and os.path.isfile(self.overlay_custom_ttf_path):
            font_id = QFontDatabase.addApplicationFont(self.overlay_custom_ttf_path)
            families = QFontDatabase.applicationFontFamilies(font_id) if font_id != -1 else []
            if families:
                self.overlay_font_family = families[0]
            else:
                # 파일이 사라졌거나 깨졌으면 조용히 포기하고 기본 글꼴로
                self.overlay_custom_ttf_path = ""
        self.overlay_bg_opacity = int(self.settings.value("overlay_bg_opacity", 70))  # 0~100(%)
        self.use_cv2_threshold = self.settings.value("use_cv2_threshold", False, bool) and CV2_OK

        # 글자 색상 커스텀 / 외곽선 설정
        self.custom_text_color_enabled = self.settings.value("custom_text_color_enabled", False, bool)
        self.custom_text_color = self.settings.value("custom_text_color", "#FFFFFF", str)
        self.text_outline_enabled = self.settings.value("text_outline_enabled", False, bool)
        self.text_outline_color = self.settings.value("text_outline_color", "#000000", str)
        self.text_outline_width = int(self.settings.value("text_outline_width", 2))
        self.line_spacing_percent = int(self.settings.value("line_spacing_percent", 100))

        # 발신자별 직업 색상 지정 (닉네임 -> 직업 키). "이름=직업" 줄바꿈
        # 텍스트로 저장/편집.
        # 이제 닉네임/직업은 설정이 아니라 별도 텍스트 파일(닉네임_직업.txt)에 기록한다.
        self.nickname_file = nickname_file_path()
        self._nickname_file_warned = False
        loaded = load_nickname_file(self.nickname_file)
        if loaded is None:
            # 파일이 아직 없음 -> 예전 설정에 있던 수동 매핑을 옮겨 담아 파일 생성
            legacy = {}
            raw_map = self.settings.value("sender_class_map", "", str)
            for line in (raw_map or "").split(";"):
                if "=" not in line:
                    continue
                name, cls = line.split("=", 1)
                name = name.strip().lower()
                cls_key = normalize_class_name(cls)
                if name and cls_key:
                    legacy[name] = cls_key
            self.sender_class_map = legacy
            self._write_nickname_file()
        else:
            self.sender_class_map = loaded

        # 발신자별로 게임 채팅창에 실제로 표시되는 이름 색(직업색 등)을 OCR로
        # 자동 감지해서 캐싱해둔 것. 수동 매핑(sender_class_map)이 없는
        # 발신자에게 자동 적용됨. 재시작해도 유지.
        self.auto_sender_colors_enabled = self.settings.value(
            "auto_sender_colors_enabled", True, bool
        )
        self.auto_sender_colors = {}  # 아직 파일에 기록 전인 임시(세션 한정) 감지 색
        # 프레임별 색 추정치 임시 이력(세션 한정, 저장 안 함) — 다수결로
        # 최종 색을 안정시키기 위한 용도.
        self._auto_color_history = {}

        self.repeater_threads = {}
        self.repeater_enabled = {
            name: self.settings.value(f"{name}_repeater_enabled", False, bool)
            for name in REPEATER_SPECS
        }
        self.click_through_enabled = False  # 재시작마다 항상 꺼진 상태로 시작 (락아웃 방지)
        self.last_foreign_lang_code = None
        self._last_engine_error = ""
        self.last_foreign_lang_name = ""
        self.hide_korean_chat = self.settings.value("hide_korean_chat", True, bool)
        self.min_words_filter_enabled = self.settings.value("min_words_filter_enabled", True, bool)
        self.ocr_min_msg_conf = int(self.settings.value("ocr_min_msg_conf", 65))
        self.hotkey_thread = None

        # 연타 슬롯 (1: Ctrl+5, 2: Ctrl+4). 재시작마다 항상 꺼진 상태로 시작 (오작동 방지)
        _key1 = self.settings.value("auto_clicker_key", "h", str)
        self.clickers = {
            1: {"label": "연타1", "hotkey": "Ctrl+5", "thread": None, "enabled": False, "dot": None,
                "key": _key1, "key_setting": "auto_clicker_key",
                "speed": float(self.settings.value("auto_clicker_speed", 10.0)),
                "speed_setting": "auto_clicker_speed"},
            2: {"label": "연타2", "hotkey": "Ctrl+4", "thread": None, "enabled": False, "dot": None,
                "key": self.settings.value("auto_clicker2_key", _key1, str), "key_setting": "auto_clicker2_key",
                "speed": float(self.settings.value("auto_clicker2_speed", 10.0)),
                "speed_setting": "auto_clicker2_speed"},
        }

        # 연타1/연타2 공통: 지정한 창(기본 WoW)이 포커스일 때만 실제로 키 전송
        val = self.settings.value("autoclick_focus_only", True)
        self.autoclick_focus_only = str(val).lower() not in ("false", "0", "")
        self.autoclick_focus_keywords_str = self.settings.value(
            "autoclick_focus_keywords", "World of Warcraft;Warcraft", str
        )
        # 백그라운드 전송: 와우가 포커스가 아니어도(다른 모니터에서 작업 중이어도) 와우 창에만 키 전송
        self.autoclick_background = self.settings.value("autoclick_background", False, bool)

        self.auto_update_enabled = self.settings.value("auto_update_enabled", True, bool)
        self._update_thread = None
        self._bg_thread = None
        self._pending_version = read_pending_version()
        self._build_ui()
        self._restore_geometry()
        self._refresh_region_borders()

        if not OCR_LIBS_OK:
            self.hint_label.setText(f"OCR 라이브러리 로드 실패: {OCR_IMPORT_ERROR}")

        if PYNPUT_OK:
            for name, on in self.repeater_enabled.items():
                if on:
                    self._start_repeater(name)

            self.hotkey_thread = GlobalHotkeyThread()
            self.hotkey_thread.triggered.connect(self._on_global_hotkey)
            self.hotkey_thread.error.connect(self._show_hint)
            self.hotkey_thread.start()

        # 실행이 안정된 뒤(8초 후) 한 번만 업데이트 확인 - 시작 시 CPU/네트워크 경합 방지
        if self.auto_update_enabled:
            QTimer.singleShot(8000, lambda: self._check_update(False))

    # ---------------- 버전 관리 / 업데이트 / 롤백 ----------------
    def _check_update(self, manual: bool = False):
        if self._update_thread and self._update_thread.isRunning():
            return
        etag = "" if manual else self.settings.value("update_etag", "", str)
        th = UpdateCheckThread(etag, force=manual)
        th.result.connect(lambda status, info, m=manual: self._on_update_result(status, info, m))
        self._update_thread = th
        if manual:
            self.hint_label.setText("업데이트 확인 중...")
        th.start()

    def _on_update_result(self, status: str, info: str, manual: bool):
        if status == "new":
            self._pending_version = info
            if self.auto_update_enabled:
                self.hint_label.setText(f"새 버전 v{info} 받음 - 다음 실행 때 자동 적용 (우클릭 → 버전 관리 → 지금 적용)")
            else:
                self.hint_label.setText(f"새 버전 v{info} 받음 - 우클릭 → 버전 관리 → 지금 적용")
        elif status == "latest":
            th = self._update_thread
            if th and th.etag_out:
                self.settings.setValue("update_etag", th.etag_out)
            if manual:
                self.hint_label.setText(f"최신 버전입니다 (v{APP_VERSION})")
        elif manual:
            self.hint_label.setText(f"업데이트 확인 실패: {info}")

    def _toggle_auto_update(self):
        self.auto_update_enabled = not self.auto_update_enabled
        self.settings.setValue("auto_update_enabled", self.auto_update_enabled)

    def _restart_app(self):
        self.close()          # closeEvent 에서 위치/설정 저장 + 스레드 정리
        restart_app()
        QApplication.quit()

    def _apply_pending_now(self):
        if not self._pending_version:
            return
        try:
            ok = apply_pending_update(force=True)
        except Exception as e:
            self.hint_label.setText(f"업데이트 적용 실패: {str(e)[:50]}")
            return
        if ok:
            self._restart_app()
        else:
            self.hint_label.setText("업데이트 적용 실패 - 받아둔 파일이 유효하지 않습니다")

    def _rollback_from_github(self):
        if self._bg_thread and self._bg_thread.isRunning():
            return
        self.hint_label.setText("GitHub에서 버전 목록 불러오는 중...")
        th = BackgroundCall(fetch_remote_versions)
        th.done.connect(self._on_versions_listed)
        self._bg_thread = th
        th.start()

    def _on_versions_listed(self, versions, err: str):
        if err:
            self.hint_label.setText(f"버전 목록 실패: {err}")
            return
        versions = [(v, u) for v, u in (versions or []) if v != APP_VERSION]
        if not versions:
            self.hint_label.setText("GitHub versions 폴더에 되돌릴 버전이 없습니다")
            return
        self.hint_label.setText("")
        labels = [f"v{v}" for v, _ in versions]
        label, ok = ask_item("이전 버전으로 되돌리기", f"되돌릴 버전 선택 (현재 v{APP_VERSION})", labels, 0, False
        )
        if not ok:
            return
        ver, url = versions[labels.index(label)]
        if not ask_yes_no("이전 버전으로 되돌리기",
                          f"v{ver} 으로 되돌리고 재시작할까요?\n(되돌린 뒤에는 자동 업데이트가 꺼집니다)"):
            return
        self.hint_label.setText(f"v{ver} 다운로드 중...")
        th = BackgroundCall(lambda u=url: download_version_source(u))
        th.done.connect(lambda text, e, v=ver: self._on_version_downloaded(text, e, v))
        self._bg_thread = th
        th.start()

    def _on_version_downloaded(self, text, err: str, ver: str):
        if err or not text:
            self.hint_label.setText(f"되돌리기 실패: {err or '빈 파일'}")
            return
        try:
            install_text_over_self(text)
        except Exception as e:
            self.hint_label.setText(f"되돌리기 실패: {str(e)[:50]}")
            return
        # 되돌린 직후 자동 업데이트가 다시 최신으로 덮어쓰지 않도록 끔
        self.auto_update_enabled = False
        self.settings.setValue("auto_update_enabled", False)
        try:
            os.remove(PENDING_UPDATE_PATH)
        except OSError:
            pass
        self._restart_app()

    def _show_hint(self, msg: str):
        self.hint_label.setText(msg)

    def _on_global_hotkey(self, name: str):
        if name == "click_through":
            self._toggle_click_through()
        elif name == "clicker1":
            self._toggle_clicker(1)
        elif name == "clicker2":
            self._toggle_clicker(2)

    @staticmethod
    def _stop_thread(th):
        if th:
            th.stop()
            th.wait(1000)

    def _load_regions(self):
        count = self.settings.value("region_count", 0)
        try:
            count = int(count)
        except (TypeError, ValueError):
            count = 0
        regions = []
        for i in range(count):
            x = self.settings.value(f"region_{i}_x", None)
            y = self.settings.value(f"region_{i}_y", None)
            w = self.settings.value(f"region_{i}_w", None)
            h = self.settings.value(f"region_{i}_h", None)
            if None in (x, y, w, h):
                continue
            try:
                regions.append({"left": int(x), "top": int(y), "width": int(w), "height": int(h)})
            except (TypeError, ValueError):
                continue
        return regions

    def _save_regions(self):
        self.settings.setValue("region_count", len(self.regions))
        for i, r in enumerate(self.regions):
            self.settings.setValue(f"region_{i}_x", r["left"])
            self.settings.setValue(f"region_{i}_y", r["top"])
            self.settings.setValue(f"region_{i}_w", r["width"])
            self.settings.setValue(f"region_{i}_h", r["height"])
        self.settings.sync()

    def _add_region(self, rect: QRect):
        self.regions.append({
            "left": rect.x(), "top": rect.y(),
            "width": rect.width(), "height": rect.height(),
        })
        self._save_regions()
        self._refresh_region_borders()

    def _clear_regions(self):
        self.regions = []
        self._save_regions()
        self._refresh_region_borders()

    def _refresh_region_borders(self):
        """현재 등록된 채팅 감시 영역들 위에 테두리 오버레이를 다시 그림."""
        for w in self.region_border_widgets:
            w.close()
        self.region_border_widgets = []
        if not self.show_region_borders:
            return
        for i, r in enumerate(self.regions):
            widget = RegionBorderOverlay(r["left"], r["top"], r["width"], r["height"], i + 1)
            widget.changed.connect(self._on_region_border_changed)
            # 삭제는 테두리 위젯 자신의 이벤트 안에서 그 위젯을 없애게 되므로 한 박자 늦춰서 처리
            widget.delete_requested.connect(lambda idx: QTimer.singleShot(0, lambda: self._delete_region(idx)))
            widget.show()
            self.region_border_widgets.append(widget)

    def _on_region_border_changed(self, idx: int, rect: QRect):
        """노란 테두리를 끌어서 위치/크기를 바꿨을 때: 저장하고 OCR 스레드만 새 영역으로 재시작
        (번역 엔진/이미 본 채팅 기록은 그대로 유지)."""
        if not (0 <= idx < len(self.regions)):
            return
        self.regions[idx] = {"left": rect.x(), "top": rect.y(),
                             "width": rect.width(), "height": rect.height()}
        self._save_regions()
        if self.watching:
            self._restart_ocr_threads()

    def _delete_region(self, idx: int):
        if not (0 <= idx < len(self.regions)):
            return
        del self.regions[idx]
        self._save_regions()
        self._refresh_region_borders()
        if self.watching:
            self._restart_ocr_threads()
        self._refresh_hint()

    def _toggle_region_borders(self):
        self.show_region_borders = not self.show_region_borders
        self.settings.setValue("show_region_borders", self.show_region_borders)
        self._refresh_region_borders()

    # ---------------- UI ----------------
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        bar = QWidget()
        self.bar_widget = bar
        bar.setStyleSheet("background-color: rgba(20,20,20,190); border-radius: 6px;")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(8, 3, 4, 3)

        self.title_label = QLabel("WoW 채팅 번역 OCR판  (우클릭: 메뉴)")
        self.title_label.setStyleSheet("color: white; font-weight: bold; font-size: 12px;")
        bar_layout.addWidget(self.title_label)
        bar_layout.addStretch()

        for c in self.clickers.values():
            dot = QLabel(f"{c['label']} ●")
            dot.setStyleSheet("color: #888; font-size: 12px;")
            dot.setToolTip(f"자동 클릭({c['label']}): 꺼짐 ({c['hotkey']}로 시작)")
            bar_layout.addWidget(dot)
            c["dot"] = dot

        self.status_dot = QLabel("●")
        self.status_dot.setStyleSheet("color: #888; font-size: 12px;")
        bar_layout.addWidget(self.status_dot)

        bar.mousePressEvent = self._bar_mouse_press
        bar.mouseMoveEvent = self._bar_mouse_move
        bar.contextMenuEvent = self._show_context_menu
        layout.addWidget(bar)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget {
                background-color: rgba(15,15,15,180);
                border-radius: 6px;
                border: none;
                color: white;
                font-size: 13px;
            }
            QListWidget::item { padding: 4px; }
        """)
        self.list_widget.setWordWrap(True)
        self.list_widget.setItemDelegate(OutlinedTextDelegate(self, self.list_widget))
        self.list_widget.contextMenuEvent = self._show_context_menu
        layout.addWidget(self.list_widget)

        reply_row = QHBoxLayout()
        self.reply_target_label = QLabel("")
        self.reply_target_label.setStyleSheet("color: #7ec8ff; font-size: 10px;")
        layout.addWidget(self.reply_target_label)
        self.reply_input = QLineEdit()
        self.reply_input.setPlaceholderText("한글로 답장 입력 후 Enter (상대방 언어로 번역해서 전송)")
        self.reply_input.setStyleSheet(
            "QLineEdit { background-color: rgba(30,30,30,200); color: white; "
            "border: 1px solid #555; border-radius: 4px; padding: 3px 6px; font-size: 12px; }"
        )
        self.reply_input.returnPressed.connect(self._send_translated_reply)
        # 전송할 채팅 채널 선택 (선택한 채널의 슬래시 명령어가 번역문 앞에 붙어서 전송됨)
        self.reply_channel_combo = QComboBox()
        for label, prefix in REPLY_CHANNELS:
            self.reply_channel_combo.addItem(label, prefix)
        self.reply_channel_combo.setFixedWidth(88)
        self.reply_channel_combo.setToolTip("답장을 보낼 채팅 채널")
        self.reply_channel_combo.setStyleSheet(
            "QComboBox { background-color: rgba(30,30,30,200); color: white; "
            "border: 1px solid #555; border-radius: 4px; padding: 2px 4px; font-size: 11px; }"
            "QComboBox QAbstractItemView { background-color: #222; color: white; "
            "selection-background-color: #444; }"
        )
        saved_idx = int(self.settings.value("reply_channel_idx", 0))
        if 0 <= saved_idx < self.reply_channel_combo.count():
            self.reply_channel_combo.setCurrentIndex(saved_idx)
        self.reply_channel_combo.currentIndexChanged.connect(
            lambda i: self.settings.setValue("reply_channel_idx", i)
        )
        reply_row.addWidget(self.reply_channel_combo)
        self.reply_language_combo = QComboBox()
        for label, code in REPLY_LANGUAGES:
            self.reply_language_combo.addItem(label, code)
        self.reply_language_combo.setFixedWidth(112)
        self.reply_language_combo.setToolTip("답장 번역 언어 (자동 또는 직접 선택)")
        self.reply_language_combo.setStyleSheet(
            "QComboBox { background-color: rgba(30,30,30,200); color: white; "
            "border: 1px solid #555; border-radius: 4px; padding: 2px 4px; font-size: 11px; }"
            "QComboBox QAbstractItemView { background-color: #222; color: white; "
            "selection-background-color: #444; }"
        )
        saved_lang_idx = int(self.settings.value("reply_language_idx", 0))
        if 0 <= saved_lang_idx < self.reply_language_combo.count():
            self.reply_language_combo.setCurrentIndex(saved_lang_idx)
        self.reply_language_combo.currentIndexChanged.connect(
            lambda i: self.settings.setValue("reply_language_idx", i)
        )
        self.reply_language_combo.currentIndexChanged.connect(lambda _i: self._update_reply_target_label())
        reply_row.addWidget(self.reply_language_combo)
        reply_row.addWidget(self.reply_input)
        self.reply_send_btn = QPushButton("전송")
        self.reply_send_btn.setFixedWidth(40)
        self.reply_send_btn.clicked.connect(self._send_translated_reply)
        reply_row.addWidget(self.reply_send_btn)
        layout.addLayout(reply_row)
        self._update_reply_target_label()

        bottom_row = QHBoxLayout()
        self.hint_label = QLabel("")
        self.hint_label.setStyleSheet("color: #aaa; font-size: 11px;")
        bottom_row.addWidget(self.hint_label)
        bottom_row.addStretch()
        self.hint_toggle_btn = QPushButton("▾")
        self.hint_toggle_btn.setFixedSize(16, 16)
        self.hint_toggle_btn.setStyleSheet(
            "QPushButton { color: #aaa; background: transparent; border: none; font-size: 10px; }"
            "QPushButton:hover { color: #fff; }"
        )
        self.hint_toggle_btn.setToolTip("하단 상태 문구 접기/펼치기")
        self.hint_toggle_btn.clicked.connect(self._toggle_hint_visibility)
        bottom_row.addWidget(self.hint_toggle_btn)
        grip = QSizeGrip(self)
        bottom_row.addWidget(grip)
        layout.addLayout(bottom_row)

        self.hint_visible = self.settings.value("hint_visible", True, bool)
        self._apply_hint_visibility()

        self._apply_appearance()
        self._refresh_hint()

    def _apply_appearance(self):
        """글자 크기 / 배경 투명도를 현재 설정값대로 위젯에 반영."""
        bar_r, bar_g, bar_b = OVERLAY_BAR_RGB
        list_r, list_g, list_b = OVERLAY_LIST_RGB
        text_color = OVERLAY_TEXT_COLOR
        alpha = max(0, min(255, round(self.overlay_bg_opacity / 100 * 255)))
        bar_alpha = min(255, alpha + 10)

        self.bar_widget.setStyleSheet(
            f"background-color: rgba({bar_r},{bar_g},{bar_b},{bar_alpha}); border-radius: 6px;"
        )
        self.title_label.setStyleSheet(f"color: {text_color}; font-weight: bold; font-size: 12px;")

        hint_color = "#999999"
        self.hint_label.setStyleSheet(f"color: {hint_color}; font-size: 11px;")
        self.hint_toggle_btn.setStyleSheet(
            f"QPushButton {{ color: {hint_color}; background: transparent; border: none; font-size: 10px; }}"
            f"QPushButton:hover {{ color: {text_color}; }}"
        )

        font_family_css = f'font-family: "{self.overlay_font_family}";' if self.overlay_font_family else ""

        self.list_widget.setStyleSheet(f"""
            QListWidget {{
                background-color: rgba({list_r},{list_g},{list_b},{alpha});
                border-radius: 6px;
                border: none;
                color: {text_color};
                font-size: {self.overlay_font_size}px;
                {font_family_css}
            }}
            QListWidget::item {{ padding: 4px; }}
        """)

        input_alpha = min(255, alpha + 20)
        self.reply_input.setStyleSheet(
            f"QLineEdit {{ background-color: rgba({min(255,list_r+15)},{min(255,list_g+15)},"
            f"{min(255,list_b+15)},{input_alpha}); color: {text_color}; "
            f"border: 1px solid #555555; border-radius: 4px; padding: 3px 6px; font-size: 12px; }}"
        )

    def _open_appearance_dialog(self):
        dlg = getattr(self, "_appearance_dlg", None)
        if dlg is not None:
            try:
                dlg.show()
                dlg.raise_()
                dlg.activateWindow()
                return
            except RuntimeError:
                pass  # 이미 닫혀서 삭제됨 → 새로 만든다
        dlg = AppearanceDialog(self)
        dlg.destroyed.connect(lambda *_: setattr(self, "_appearance_dlg", None))
        self._appearance_dlg = dlg
        dlg.show()

    def _choose_font_family(self):
        current = QFont(self.overlay_font_family or QFont().family(), self.overlay_font_size)
        font, ok = ask_font(current, "글꼴 선택")
        if not ok:
            return
        self.overlay_font_family = font.family()
        self.overlay_font_size = font.pointSize() if font.pointSize() > 0 else self.overlay_font_size
        self.overlay_custom_ttf_path = ""
        self.settings.setValue("overlay_font_family", self.overlay_font_family)
        self.settings.setValue("overlay_font_size", self.overlay_font_size)
        self.settings.setValue("overlay_custom_ttf_path", "")
        self._apply_appearance()
        self.list_widget.doItemsLayout()

    def _choose_custom_ttf(self):
        path = ask_open_file("TTF/OTF 글꼴 파일 선택", "", "글꼴 파일 (*.ttf *.otf *.ttc);;모든 파일 (*)")
        if not path:
            return
        font_id = QFontDatabase.addApplicationFont(path)
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id != -1 else []
        if not families:
            self.hint_label.setText(f"글꼴 파일을 읽지 못했습니다: {path}")
            return
        self.overlay_font_family = families[0]
        self.overlay_custom_ttf_path = path
        self.settings.setValue("overlay_font_family", self.overlay_font_family)
        self.settings.setValue("overlay_custom_ttf_path", path)
        self._apply_appearance()
        self.list_widget.doItemsLayout()

    def _reset_font_family(self):
        self.overlay_font_family = ""
        self.overlay_custom_ttf_path = ""
        self.settings.setValue("overlay_font_family", "")
        self.settings.setValue("overlay_custom_ttf_path", "")
        self._apply_appearance()
        self.list_widget.doItemsLayout()

    def _toggle_custom_text_color(self):
        self.custom_text_color_enabled = not self.custom_text_color_enabled
        self.settings.setValue("custom_text_color_enabled", self.custom_text_color_enabled)
        self.list_widget.viewport().update()

    def _choose_text_color(self):
        color = ask_color(QColor(self.custom_text_color), "글자 색상 선택")
        if not color.isValid():
            return
        self.custom_text_color = color.name()
        self.settings.setValue("custom_text_color", self.custom_text_color)
        self.custom_text_color_enabled = True
        self.settings.setValue("custom_text_color_enabled", True)
        self.list_widget.viewport().update()

    def _toggle_text_outline(self):
        self.text_outline_enabled = not self.text_outline_enabled
        self.settings.setValue("text_outline_enabled", self.text_outline_enabled)
        self.list_widget.viewport().update()

    def _choose_outline_color(self):
        color = ask_color(QColor(self.text_outline_color), "외곽선 색상 선택")
        if not color.isValid():
            return
        self.text_outline_color = color.name()
        self.settings.setValue("text_outline_color", self.text_outline_color)
        self.text_outline_enabled = True
        self.settings.setValue("text_outline_enabled", True)
        self.list_widget.viewport().update()

    def _write_nickname_file(self) -> bool:
        """현재 닉네임/직업 매핑 전체를 파일에 다시 쓴다(헤더 포함)."""
        try:
            with open(self.nickname_file, "w", encoding="utf-8") as f:
                f.write(NICKNAME_FILE_HEADER)
                for name, key in self.sender_class_map.items():
                    f.write(f"{name}={class_key_to_ko(key)}\n")
            return True
        except Exception:
            if not self._nickname_file_warned:
                self._nickname_file_warned = True
                if hasattr(self, "hint_label"):  # 시작 중에는 아직 UI가 없을 수 있음
                    self.hint_label.setText(f"닉네임 파일을 저장할 수 없음: {self.nickname_file}")
            return False

    def _record_nickname_class(self, name: str, class_hex: str):
        """처음 보는 닉네임만 파일 끝에 추가. 이미 있으면(직접 적은 것 포함) 건드리지 않음."""
        if name in self.sender_class_map:
            return
        ko = CLASS_HEX_TO_KO.get(class_hex)
        if not ko:
            return
        self.sender_class_map[name] = ko
        try:
            exists = os.path.exists(self.nickname_file)
            if exists:
                with open(self.nickname_file, "rb") as f:
                    f.seek(0, 2)
                    if f.tell() > 0:
                        f.seek(-1, 2)
                        needs_newline = f.read(1) not in (b"\n", b"\r")
                    else:
                        needs_newline = False
            else:
                needs_newline = False
            with open(self.nickname_file, "a", encoding="utf-8") as f:
                if not exists:
                    f.write(NICKNAME_FILE_HEADER)
                elif needs_newline:
                    f.write("\n")
                f.write(f"{name}={ko}\n")
        except Exception:
            if not self._nickname_file_warned:
                self._nickname_file_warned = True
                self.hint_label.setText(f"닉네임 파일에 기록할 수 없음: {self.nickname_file}")

    def _open_nickname_file(self):
        try:
            if not os.path.exists(self.nickname_file):
                self._write_nickname_file()
            if sys.platform == "win32":
                os.startfile(self.nickname_file)
            else:
                self.hint_label.setText(f"파일 위치: {self.nickname_file}")
        except Exception:
            self.hint_label.setText(f"파일을 열 수 없음: {self.nickname_file}")

    def _edit_class_colors(self):
        current_lines = "\n".join(
            f"{name}={class_key_to_ko(key)}" for name, key in self.sender_class_map.items()
        )
        class_list = "전사, 성기사, 사냥꾼, 도적, 사제, 죽음의기사, 주술사, 마법사, 흑마법사, 수도사, 드루이드, 악마사냥꾼, 기원사"
        text, ok = ask_multiline("발신자 직업 색상 설정",
            "한 줄에 하나씩 \"닉네임=직업\" 형식 (닉네임 부분만 직업 색으로 표시)\n"
            "채팅에서 처음 보는 닉네임은 자동으로 기록돼요. 틀린 건 여기서 고치면\n"
            "그대로 유지되고, 지우면 다음에 다시 자동 기록됩니다.\n"
            f"직업: {class_list} (영문 표기도 가능)\n"
            f"저장 파일: {NICKNAME_FILE_NAME}",
            current_lines,
        )
        if not ok:
            return
        new_map = {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, cls = line.split("=", 1)
            name = name.strip().lower()
            cls_key = normalize_class_name(cls)
            if name and cls_key:
                new_map[name] = cls_key
        self.sender_class_map = new_map
        self._write_nickname_file()
        self.list_widget.viewport().update()

    def _refresh_hint(self):
        if not self.regions:
            self.hint_label.setText("채팅창 영역 미지정 (우클릭 → 채팅창 영역 추가)")
        elif not self.watching:
            self.hint_label.setText(f"정지됨 (영역 {len(self.regions)}개, 우클릭 → 감시 시작)")
        else:
            self.hint_label.setText(f"감시 중 (영역 {len(self.regions)}개)")

    def _toggle_hint_visibility(self):
        self.hint_visible = not self.hint_visible
        self.settings.setValue("hint_visible", self.hint_visible)
        self._apply_hint_visibility()

    def _apply_hint_visibility(self):
        self.hint_label.setVisible(self.hint_visible)
        self.hint_toggle_btn.setText("▾" if self.hint_visible else "▸")
        if hasattr(self, "hint_visible_action"):
            self.hint_visible_action.setChecked(self.hint_visible)

    def _toggle_min_words_filter(self):
        self.min_words_filter_enabled = not self.min_words_filter_enabled
        self.settings.setValue("min_words_filter_enabled", self.min_words_filter_enabled)

    def _choose_ocr_min_msg_conf(self):
        val, ok = ask_int("OCR 최소 신뢰도", "메시지 글자 인식 신뢰도 최소값 (30~95)\n"
            "높일수록 잡음은 줄지만 흐릿한 진짜 채팅도 빠질 수 있어요",
            self.ocr_min_msg_conf, 30, 95, 1,
        )
        if not ok:
            return
        self.ocr_min_msg_conf = val
        self.settings.setValue("ocr_min_msg_conf", val)
        if self.watching:
            self.hint_label.setText("신뢰도 변경 - 감시를 재시작해야 적용됩니다 (우클릭 → 감시 중지 후 시작)")

    def _toggle_hide_korean_chat(self):
        self.hide_korean_chat = not self.hide_korean_chat
        self.settings.setValue("hide_korean_chat", self.hide_korean_chat)

    # ---------------- 드래그 이동 ----------------
    def _bar_mouse_press(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def _bar_mouse_move(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    # ---------------- 우클릭 메뉴 ----------------
    def _show_context_menu(self, event):
        menu = QMenu(self)

        # --- 자주 쓰는 것들은 최상위에 ---
        toggle_text = "감시 중지" if self.watching else "감시 시작"
        toggle_action = QAction(toggle_text, self)
        toggle_action.triggered.connect(self._toggle_watch)
        toggle_action.setEnabled(bool(self.regions) and OCR_LIBS_OK)
        menu.addAction(toggle_action)

        clear_action = QAction("내용 지우기", self)
        clear_action.triggered.connect(self.list_widget.clear)
        menu.addAction(clear_action)

        menu.addSeparator()

        # --- 채팅창 영역 ---
        region_menu = menu.addMenu(f"채팅창 영역 ({len(self.regions)}개)")

        region_action = QAction("영역 추가...", self)
        region_action.triggered.connect(self._choose_region)
        region_menu.addAction(region_action)

        clear_region_action = QAction("영역 전체 초기화", self)
        clear_region_action.triggered.connect(self._on_clear_regions_clicked)
        clear_region_action.setEnabled(bool(self.regions))
        region_menu.addAction(clear_region_action)

        show_borders_action = QAction("영역 테두리 표시", self)
        show_borders_action.setCheckable(True)
        show_borders_action.setChecked(self.show_region_borders)
        show_borders_action.triggered.connect(self._toggle_region_borders)
        region_menu.addAction(show_borders_action)

        lang_menu = region_menu.addMenu(f"OCR 인식 언어 설정 ({len(self.ocr_langs)}개 선택됨)")
        for code, label in TESSERACT_LANG_OPTIONS:
            act = QAction(label, self)
            act.setCheckable(True)
            act.setChecked(code in self.ocr_langs)
            if code in TESSERACT_LANG_REQUIRED:
                act.setEnabled(False)  # 한국어/영어는 항상 필수
            act.triggered.connect(lambda checked, c=code: self._toggle_ocr_lang(c))
            lang_menu.addAction(act)

        conf_action = QAction(f"OCR 최소 신뢰도 설정... ({self.ocr_min_msg_conf})", self)
        conf_action.triggered.connect(self._choose_ocr_min_msg_conf)
        region_menu.addAction(conf_action)

        if CV2_OK:
            cv2_action = QAction("실험적 전처리 사용 (OpenCV 적응형 이진화)", self)
            cv2_action.setCheckable(True)
            cv2_action.setChecked(self.use_cv2_threshold)
            cv2_action.triggered.connect(self._toggle_cv2_threshold)
            region_menu.addAction(cv2_action)

        # --- 번역 설정 ---
        translate_menu = menu.addMenu("번역 설정")

        tess_action = QAction("Tesseract 경로 설정...", self)
        tess_action.triggered.connect(self._choose_tesseract_path)
        translate_menu.addAction(tess_action)

        translate_menu.addSeparator()

        gemini_label = "Gemini API 키 설정..." if not self.gemini_api_key else "Gemini API 키 변경/해제..."
        gemini_action = QAction(gemini_label, self)
        gemini_action.triggered.connect(self._choose_gemini_key)
        translate_menu.addAction(gemini_action)

        tier_menu = translate_menu.addMenu("Gemini 요금제")
        tier_group = QActionGroup(self)
        tier_group.setExclusive(True)
        for _tier, _label in (("free", f"무료 키 · {self.gemini_models['free']} (천천히, 한도 보호)"),
                              ("paid", f"유료 키 · {self.gemini_models['paid']} (빠르게, 대기 최소)")):
            _a = QAction(_label, self)
            _a.setCheckable(True)
            _a.setChecked(self.gemini_tier == _tier)
            _a.triggered.connect(lambda checked=False, t=_tier: self._set_gemini_tier(t))
            tier_group.addAction(_a)
            tier_menu.addAction(_a)

        model_action = QAction("Gemini 모델 설정 (무료용 / 유료용)...", self)
        model_action.triggered.connect(self._choose_gemini_model)
        translate_menu.addAction(model_action)

        translate_menu.addSeparator()

        npc_action = QAction("NPC 대화 해석", self)
        npc_action.setCheckable(True)
        npc_action.setChecked(self.npc_translate_enabled)
        npc_action.triggered.connect(self._toggle_npc_translate)
        translate_menu.addAction(npc_action)

        sysfilter_action = QAction("시스템 로그(버프/퀘스트/전리품 등) 숨기기", self)
        sysfilter_action.setCheckable(True)
        sysfilter_action.setChecked(self.system_filter_enabled)
        sysfilter_action.triggered.connect(self._toggle_system_filter)
        translate_menu.addAction(sysfilter_action)

        hide_korean_action = QAction("한국어 채팅 숨기기 (번역할 거 없는 것)", self)
        hide_korean_action.setCheckable(True)
        hide_korean_action.setChecked(self.hide_korean_chat)
        hide_korean_action.triggered.connect(self._toggle_hide_korean_chat)
        translate_menu.addAction(hide_korean_action)

        min_words_action = QAction("인사·줄임말(hi, gg, bye…)/한 단어/기호 잡음 메시지는 번역 안 함", self)
        min_words_action.setCheckable(True)
        min_words_action.setChecked(self.min_words_filter_enabled)
        min_words_action.triggered.connect(self._toggle_min_words_filter)
        translate_menu.addAction(min_words_action)

        # --- 버전 관리 ---
        ver_menu = menu.addMenu(f"버전 관리 (v{APP_VERSION})")

        check_action = QAction("업데이트 확인", self)
        check_action.triggered.connect(lambda checked=False: self._check_update(True))
        ver_menu.addAction(check_action)

        auto_update_action = QAction("자동 업데이트 (실행 시 확인, 다음 실행 때 적용)", self)
        auto_update_action.setCheckable(True)
        auto_update_action.setChecked(self.auto_update_enabled)
        auto_update_action.triggered.connect(self._toggle_auto_update)
        ver_menu.addAction(auto_update_action)

        if self._pending_version:
            apply_action = QAction(f"v{self._pending_version} 지금 적용하고 재시작", self)
            apply_action.triggered.connect(self._apply_pending_now)
            ver_menu.addAction(apply_action)

        rollback_action = QAction("이전 버전으로 되돌리기 (GitHub 목록)...", self)
        rollback_action.triggered.connect(lambda checked=False: self._rollback_from_github())
        ver_menu.addAction(rollback_action)

        # --- 자동 클릭 ---
        autoclick_root_menu = menu.addMenu("자동 클릭")

        for slot, c in self.clickers.items():
            sub = autoclick_root_menu.addMenu(
                f"{c['label']} [{autoclick_key_display(c['key'])}, {c['speed']:.1f}회/초]"
            )
            toggle = QAction(
                f"자동 클릭 중지 ({c['hotkey']})" if c["enabled"] else f"자동 클릭 시작 ({c['hotkey']})", self
            )
            toggle.setCheckable(True)
            toggle.setChecked(c["enabled"])
            toggle.setEnabled(PYNPUT_OK)
            if not PYNPUT_OK:
                toggle.setText("자동 클릭 (pynput 필요)")
            toggle.triggered.connect(lambda checked=False, s=slot: self._toggle_clicker(s))
            sub.addAction(toggle)

            key_action = QAction("연타 키 변경...", self)
            key_action.triggered.connect(lambda checked=False, s=slot: self._choose_clicker_key(s))
            sub.addAction(key_action)

            speed_action = QAction("연타 속도 변경...", self)
            speed_action.triggered.connect(lambda checked=False, s=slot: self._choose_clicker_speed(s))
            sub.addAction(speed_action)

        autoclick_root_menu.addSeparator()

        autoclick_focus_action = QAction("WoW 창 활성화됐을 때만 연타 작동", self)
        autoclick_focus_action.setCheckable(True)
        autoclick_focus_action.setChecked(self.autoclick_focus_only)
        autoclick_focus_action.setEnabled(FOCUS_CHECK_OK and not self.autoclick_background)
        if not FOCUS_CHECK_OK:
            autoclick_focus_action.setText("WoW 창 활성화됐을 때만 연타 작동 (Windows 전용)")
        elif self.autoclick_background:
            autoclick_focus_action.setText("WoW 창 활성화됐을 때만 연타 작동 (백그라운드 전송 켜짐 - 적용 안 됨)")
        autoclick_focus_action.triggered.connect(self._toggle_autoclick_focus_only)
        autoclick_root_menu.addAction(autoclick_focus_action)

        autoclick_bg_action = QAction("백그라운드 전송 (와우가 포커스 아니어도 와우 창으로만 키 전송)", self)
        autoclick_bg_action.setCheckable(True)
        autoclick_bg_action.setChecked(self.autoclick_background)
        autoclick_bg_action.setEnabled(sys.platform == "win32")
        autoclick_bg_action.triggered.connect(self._toggle_autoclick_background)
        autoclick_root_menu.addAction(autoclick_bg_action)

        autoclick_focus_kw_action = QAction("포커스 체크 창 이름 변경...", self)
        autoclick_focus_kw_action.setEnabled(FOCUS_CHECK_OK)
        autoclick_focus_kw_action.triggered.connect(self._choose_autoclick_focus_keywords)
        autoclick_root_menu.addAction(autoclick_focus_kw_action)

        # --- 입력/매크로 ---
        input_menu = menu.addMenu("입력/매크로")

        for name, spec in REPEATER_SPECS.items():
            act = QAction(f"{spec['label']} 누르고 있으면 {spec['key'].upper()}키 자동입력", self)
            act.setCheckable(True)
            act.setChecked(self.repeater_enabled[name])
            act.setEnabled(PYNPUT_OK)
            act.triggered.connect(lambda checked=False, n=name: self._toggle_repeater(n))
            input_menu.addAction(act)

        click_through_action = QAction("클릭 통과 모드 (Ctrl+Alt+L로 켜고 끔)", self)
        click_through_action.setCheckable(True)
        click_through_action.setChecked(self.click_through_enabled)
        click_through_action.setEnabled(PYNPUT_OK)
        if not PYNPUT_OK:
            click_through_action.setText("클릭 통과 모드 (pynput 필요)")
        click_through_action.triggered.connect(self._toggle_click_through)
        input_menu.addAction(click_through_action)

        # --- 화면 표시 ---
        display_menu = menu.addMenu("화면 표시")

        self.hint_visible_action = QAction("하단 상태 문구 표시", self)
        self.hint_visible_action.setCheckable(True)
        self.hint_visible_action.setChecked(self.hint_visible)
        self.hint_visible_action.triggered.connect(self._toggle_hint_visibility)
        display_menu.addAction(self.hint_visible_action)

        debug_action = QAction("디버그: 미인식 줄도 표시", self)
        debug_action.setCheckable(True)
        debug_action.setChecked(self.debug_show_unparsed)
        debug_action.triggered.connect(self._toggle_debug_mode)
        display_menu.addAction(debug_action)

        display_menu.addSeparator()

        appearance_action = QAction("외형 설정...  (투명도 · 글자 · 글꼴 · 외곽선 · 줄간격)", self)
        appearance_action.triggered.connect(self._open_appearance_dialog)
        display_menu.addAction(appearance_action)

        nick_menu = display_menu.addMenu("닉네임 / 직업 색상")

        class_color_action = QAction("발신자 직업 색상 설정...", self)
        class_color_action.triggered.connect(self._edit_class_colors)
        nick_menu.addAction(class_color_action)

        nick_file_action = QAction(f"{NICKNAME_FILE_NAME} 열기 (자동 기록된 닉네임/직업)", self)
        nick_file_action.triggered.connect(self._open_nickname_file)
        nick_menu.addAction(nick_file_action)

        auto_color_toggle = QAction("닉네임 색상 자동 감지 (게임 채팅창과 동일)", self)
        auto_color_toggle.setCheckable(True)
        auto_color_toggle.setChecked(self.auto_sender_colors_enabled)
        auto_color_toggle.triggered.connect(self._toggle_auto_sender_colors)
        nick_menu.addAction(auto_color_toggle)

        auto_color_reset = QAction("자동 감지 색상 초기화", self)
        auto_color_reset.triggered.connect(self._clear_auto_sender_colors)
        nick_menu.addAction(auto_color_reset)

        menu.addSeparator()
        quit_action = QAction("종료", self)
        quit_action.triggered.connect(self.close)
        menu.addAction(quit_action)

        menu.exec(event.globalPos())

    def _choose_region(self):
        was_watching = self.watching
        if was_watching:
            self._stop_watch()
        self._region_overlay = RegionSelectOverlay()
        self._region_overlay.region_selected.connect(self._on_region_added)
        self._region_overlay.show()
        self._region_was_watching = was_watching

    def _on_region_added(self, rect: QRect):
        self._add_region(rect)
        self._refresh_hint()
        if getattr(self, "_region_was_watching", False):
            self._start_watch()

    def _on_clear_regions_clicked(self):
        if self.watching:
            self._stop_watch()
        self._clear_regions()
        self._refresh_hint()

    def _choose_tesseract_path(self):
        cur_dir = os.path.dirname(self.tesseract_cmd) if self.tesseract_cmd else ""
        if not os.path.isdir(cur_dir):
            cur_dir = r"C:\Program Files\Tesseract-OCR"
        if not os.path.isdir(cur_dir):
            cur_dir = ""
        path = ask_open_file("tesseract.exe 선택", cur_dir, "tesseract (tesseract.exe);;모든 파일 (*)")
        if path:
            self.tesseract_cmd = path
            self.settings.setValue("tesseract_cmd", path)
            self.hint_label.setText(f"Tesseract 경로 설정: {path} (감시를 다시 시작하면 적용)")

    def _set_gemini_tier(self, tier: str):
        self.gemini_tier = "paid" if tier == "paid" else "free"
        self.settings.setValue("gemini_tier", self.gemini_tier)
        self.gemini_model = self.gemini_models[self.gemini_tier]  # 요금제를 바꾸면 그 요금제용 모델로 전환
        self.settings.setValue("gemini_model", self.gemini_model)
        if self.translate_manager:
            self.translate_manager.set_gemini_tier(self.gemini_tier)
            self.translate_manager.gemini_model = self.gemini_model
        label = "유료" if self.gemini_tier == "paid" else "무료"
        self.hint_label.setText(f"Gemini {label} 키 · 모델: {self.gemini_model}")

    def _choose_gemini_model(self):
        dlg = GeminiModelDialog(self.gemini_models, self.gemini_api_key, self.gemini_tier)
        if not dlg.exec():
            return
        self.gemini_models = dlg.selected_models()
        self.settings.setValue("gemini_model_free", self.gemini_models["free"])
        self.settings.setValue("gemini_model_paid", self.gemini_models["paid"])
        self.gemini_model = self.gemini_models[self.gemini_tier]
        self.settings.setValue("gemini_model", self.gemini_model)
        if self.translate_manager:
            self.translate_manager.gemini_model = self.gemini_model
        label = "유료" if self.gemini_tier == "paid" else "무료"
        self.hint_label.setText(
            f"Gemini 모델 - 무료: {self.gemini_models['free']} / 유료: {self.gemini_models['paid']} "
            f"(지금 {label} 키 사용 중)"
        )

    def _choose_gemini_key(self):
        text, ok = ask_text("Gemini API 키", "Gemini API 키 입력 (Google AI Studio / 비워두고 확인 시 해제):",
            text=self.gemini_api_key
        )
        if ok:
            self.gemini_api_key = text.strip()
            self.settings.setValue("gemini_api_key", self.gemini_api_key)
            if self.translate_manager:
                self.translate_manager.gemini_api_key = self.gemini_api_key

    # ---------------- 감시 시작/중지 ----------------
    def _toggle_watch(self):
        if self.watching:
            self._stop_watch()
        else:
            self._start_watch()

    def _start_watch(self):
        if not OCR_LIBS_OK:
            self.hint_label.setText("OCR 라이브러리가 없습니다. pip install mss pillow pytesseract")
            return
        if not self.regions:
            self.hint_label.setText("먼저 채팅창 영역을 추가하세요.")
            return

        self.translate_manager = TranslateManager(
            max_workers=10,
            gemini_api_key=self.gemini_api_key,
            gemini_tier=self.gemini_tier,
            gemini_model=self.gemini_model,
        )
        self.translate_manager.result_ready.connect(self._on_translated)
        self.translate_manager.reverse_ready.connect(self._on_reverse_translated)
        # 번역 엔진 오류는 게임 플레이 중 화면을 가리지 않도록 하단 힌트에 짧게만 표시
        self.translate_manager.engine_error.connect(self._on_engine_error)

        self._spawn_ocr_threads()

        self.watching = True
        self.status_dot.setStyleSheet("color: #4CAF50; font-size: 12px;")
        self._refresh_hint()

    def _spawn_ocr_threads(self):
        self.ocr_threads = []
        for region in self.regions:
            thread = OcrCaptureThread(
                region, interval=0.3, tesseract_cmd=self.tesseract_cmd, ocr_langs=self.ocr_langs,
                use_cv2_threshold=self.use_cv2_threshold,
                min_msg_conf=self.ocr_min_msg_conf,
            )
            thread.text_captured.connect(self._on_ocr_text)
            thread.sender_colors_captured.connect(self._on_sender_colors_captured)
            thread.error.connect(lambda e: self.hint_label.setText(e))
            thread.missing_langs.connect(self._on_missing_langs)
            thread.color_skip_fn = self._should_skip_color_sampling
            thread.start()
            self.ocr_threads.append(thread)

    def _stop_ocr_threads(self):
        for thread in self.ocr_threads:
            thread.stop()
        for thread in self.ocr_threads:
            thread.wait(1500)
        self.ocr_threads = []

    def _restart_ocr_threads(self):
        self._stop_ocr_threads()
        if self.regions:
            self._spawn_ocr_threads()
        else:
            self._stop_watch()

    def _should_skip_color_sampling(self, name: str) -> bool:
        """OCR 스레드에서 호출(읽기만 함). 자동 색 감지를 껐거나 이미 직업이 확정된
        닉네임은 매 프레임 이름 색을 다시 뽑을 필요가 없음 (수동/기록값이 항상 우선)."""
        return (not self.auto_sender_colors_enabled) or (name in self.sender_class_map)

    def _stop_watch(self):
        self._stop_ocr_threads()
        if self.translate_manager:
            self.translate_manager.stop()
            self.translate_manager = None
        self._pending_items.clear()
        self.watching = False
        self.status_dot.setStyleSheet("color: #888; font-size: 12px;")
        self._refresh_hint()

    # ---------------- 채팅 처리 ----------------
    DEDUP_SIMILARITY_THRESHOLD = 0.82

    def _toggle_debug_mode(self):
        self.debug_show_unparsed = not self.debug_show_unparsed

    def _toggle_npc_translate(self):
        self.npc_translate_enabled = not self.npc_translate_enabled
        self.settings.setValue("npc_translate_enabled", self.npc_translate_enabled)

    def _toggle_system_filter(self):
        self.system_filter_enabled = not self.system_filter_enabled
        self.settings.setValue("system_filter_enabled", self.system_filter_enabled)

    def _toggle_ocr_lang(self, code: str):
        if code in TESSERACT_LANG_REQUIRED:
            return  # 한국어/영어는 항상 필수
        if code in self.ocr_langs:
            self.ocr_langs.remove(code)
        else:
            self.ocr_langs.append(code)
        self.settings.setValue("ocr_langs", ",".join(self.ocr_langs))
        if self.watching:
            self.hint_label.setText("언어 설정 변경 - 감시를 재시작해야 적용됩니다 (우클릭 → 감시 중지 후 시작)")

    def _toggle_cv2_threshold(self):
        self.use_cv2_threshold = not self.use_cv2_threshold
        self.settings.setValue("use_cv2_threshold", self.use_cv2_threshold)
        if self.watching:
            self.hint_label.setText("전처리 방식 변경 - 감시를 재시작해야 적용됩니다 (우클릭 → 감시 중지 후 시작)")

    def _on_sender_colors_captured(self, colors: dict):
        """OCR 스레드가 이번 프레임에서 뽑아낸 (이름 -> (r,g,b)) 추정치를
        받아서, 이름별 최근 기록에 누적하고 그 누적본 중 가장 자주 나온
        색으로 최종 색을 정한다 (한 프레임의 우연한 오차에 덜 흔들리도록)."""
        if not self.auto_sender_colors_enabled or not colors:
            return
        changed = False
        for name, rgb in colors.items():
            hist = self._auto_color_history.setdefault(name, [])
            hist.append(rgb)
            if len(hist) > 12:
                del hist[0]

            buckets = {}
            for r, g, b in hist:
                key = (r // 20, g // 20, b // 20)
                acc = buckets.setdefault(key, [0, 0, 0, 0])
                acc[0] += r
                acc[1] += g
                acc[2] += b
                acc[3] += 1
            best = max(buckets.values(), key=lambda acc: acc[3])
            r = best[0] // best[3]
            g = best[1] // best[3]
            b = best[2] // best[3]
            raw_hex = f"#{r:02x}{g:02x}{b:02x}"
            # 원본 픽셀색을 그대로 쓰지 않고, 13개 직업 고유색 중 가장 가까운
            # 것으로 스냅해서 항상 깨끗한 정식 직업색으로 표시되게 함.
            hexc = snap_to_nearest_class_color(raw_hex)

            if self.auto_sender_colors.get(name) != hexc:
                self.auto_sender_colors[name] = hexc
                changed = True

            # 파일 기록은 "확정"된 것만: 최근 감지가 4번 이상 쌓이고, 그 중 60% 이상·
            # 3번 이상이 같은 직업으로 나왔을 때. 이미 파일에 있는 닉네임은 건너뜀.
            # (이름이 OCR로 한 번 깨져 읽힌 것 같은 일회성 쓰레기는 기록되지 않게 함)
            if name not in self.sender_class_map and len(hist) >= 4:
                snapped = [
                    snap_to_nearest_class_color(f"#{r:02x}{g:02x}{b:02x}") for r, g, b in hist
                ]
                top = max(set(snapped), key=snapped.count)
                cnt = snapped.count(top)
                if cnt >= 3 and cnt / len(snapped) >= 0.6:
                    self._record_nickname_class(name, top)
                    changed = True
        if changed:
            self.list_widget.viewport().update()

    def _toggle_auto_sender_colors(self):
        self.auto_sender_colors_enabled = not self.auto_sender_colors_enabled
        self.settings.setValue("auto_sender_colors_enabled", self.auto_sender_colors_enabled)

    def _clear_auto_sender_colors(self):
        self.auto_sender_colors = {}
        self._auto_color_history = {}
        self.settings.setValue("auto_sender_colors", "")  # 예전 버전이 저장해둔 값 정리
        self.list_widget.viewport().update()

    def _on_missing_langs(self, missing: list):
        new_missing = [m for m in missing if m not in self._warned_missing_langs]
        if not new_missing:
            return
        self._warned_missing_langs.update(new_missing)
        names = ", ".join(
            dict(TESSERACT_LANG_OPTIONS).get(m, m) for m in new_missing
        )
        self.hint_label.setText(
            f"Tesseract에 설치 안 된 언어팩: {names} (UB-Mannheim 설치 시 '추가 언어 데이터'에서 체크 필요)"
        )

    def _toggle_repeater(self, name: str):
        if not PYNPUT_OK:
            self.hint_label.setText(f"pynput 라이브러리가 없습니다: {PYNPUT_IMPORT_ERROR}")
            return
        if self.repeater_threads.get(name):
            self._stop_repeater(name)
        else:
            self._start_repeater(name)

    def _start_repeater(self, name: str):
        spec = REPEATER_SPECS[name]
        th = MouseButtonRepeaterThread(
            button=getattr(pynput_mouse.Button, spec["button"]), key=spec["key"],
            repeat_interval=spec["interval"], label=spec["label"], vk=spec["vk"],
        )
        th.error.connect(self._show_hint)
        th.start()
        self.repeater_threads[name] = th
        self.repeater_enabled[name] = True
        self.settings.setValue(f"{name}_repeater_enabled", True)

    def _stop_repeater(self, name: str):
        self._stop_thread(self.repeater_threads.pop(name, None))
        self.repeater_enabled[name] = False
        self.settings.setValue(f"{name}_repeater_enabled", False)

    # --- 클릭 통과 모드 (Ctrl+Alt+L 로 켜고 끔) ---
    #
    # Qt의 WA_TransparentForMouseEvents "위젯 속성"은 같은 창 안의 다른 위젯으로만
    # 클릭을 넘겨주는 것이라, 이 오버레이처럼 진짜 "다른 창(게임/데스크탑)으로
    # 클릭을 통과시키는" 용도로는 아무 효과가 없었음 (실제 테스트로 확인됨).
    # 진짜 통과를 시키려면 Windows OS 레벨의 확장 창 스타일(WS_EX_TRANSPARENT)을
    # 켜야 함. 예전에 이 스타일을 setWindowFlags(Qt.WindowTransparentForInput) +
    # show()로 건드렸을 때는 토글할 때마다 네이티브 창(HWND)이 재생성되면서
    # 반투명 배경용 WS_EX_LAYERED와 얽혀 스타일이 꼬이는 문제가 있었으므로,
    # 이번엔 창을 재생성하지 않고 이미 떠 있는 같은 HWND의 WS_EX_TRANSPARENT
    # 비트만 직접 SetWindowLongW로 켜고 끔 (WS_EX_LAYERED 등 다른 비트는 절대
    # 건드리지 않음).
    _GWL_EXSTYLE = -20
    _WS_EX_TRANSPARENT = 0x00000020

    def _toggle_click_through(self):
        self.click_through_enabled = not self.click_through_enabled
        self._apply_click_through(self.click_through_enabled)
        state = "켜짐 (Ctrl+Alt+L로 해제)" if self.click_through_enabled else "꺼짐"
        self.hint_label.setText(f"클릭 통과 모드: {state}")

    def _apply_click_through(self, enable: bool):
        if sys.platform == "win32":
            try:
                hwnd = int(self.winId())
                style = ctypes.windll.user32.GetWindowLongW(hwnd, self._GWL_EXSTYLE)
                if enable:
                    style |= self._WS_EX_TRANSPARENT
                else:
                    style &= ~self._WS_EX_TRANSPARENT
                ctypes.windll.user32.SetWindowLongW(hwnd, self._GWL_EXSTYLE, style)
                SWP_NOSIZE = 0x0001
                SWP_NOMOVE = 0x0002
                SWP_NOZORDER = 0x0004
                SWP_FRAMECHANGED = 0x0020
                ctypes.windll.user32.SetWindowPos(
                    hwnd, 0, 0, 0, 0, 0,
                    SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED
                )
            except Exception as e:
                self.hint_label.setText(f"클릭 통과 모드 적용 실패: {str(e)[:50]}")
        else:
            # win32가 아닌 환경(참고용) - Qt 위젯 속성 방식 (완전한 통과는 아님)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, enable)

    # --- 자동 클릭(연타) 슬롯 공통 처리: 연타1(Ctrl+5) / 연타2(Ctrl+4) ---
    def _toggle_clicker(self, slot: int):
        if not PYNPUT_OK:
            self.hint_label.setText(f"pynput 라이브러리가 없습니다: {PYNPUT_IMPORT_ERROR}")
            return
        if self.clickers[slot]["thread"]:
            self._stop_clicker(slot)
        else:
            self._start_clicker(slot)

    def _start_clicker(self, slot: int):
        c = self.clickers[slot]
        th = AutoClickerThread(
            key=c["key"], speed=c["speed"],
            focus_check_enabled=self.autoclick_focus_only,
            focus_keywords=self.autoclick_focus_keywords_str.split(';'),
            background_mode=self.autoclick_background,
        )
        th.error.connect(self._show_hint)
        th.start()
        c["thread"] = th
        c["enabled"] = True
        disp = autoclick_key_display(c["key"])
        c["dot"].setStyleSheet("color: #4CAF50; font-size: 12px;")
        c["dot"].setToolTip(
            f"자동 클릭({c['label']}): 켜짐 [{disp}, {c['speed']:.1f}회/초] ({c['hotkey']}로 중지)"
        )
        self.hint_label.setText(
            f"자동 클릭({c['label']}) 시작: [{disp}] {c['speed']:.1f}회/초 ({c['hotkey']}로 중지)"
        )

    def _stop_clicker(self, slot: int):
        c = self.clickers[slot]
        self._stop_thread(c["thread"])
        c["thread"] = None
        c["enabled"] = False
        c["dot"].setStyleSheet("color: #888; font-size: 12px;")
        c["dot"].setToolTip(f"자동 클릭({c['label']}): 꺼짐 ({c['hotkey']}로 시작)")
        self.hint_label.setText(f"자동 클릭({c['label']}) 중지 ({c['hotkey']}로 다시 시작)")

    def _choose_clicker_key(self, slot: int):
        c = self.clickers[slot]
        current = 'space' if c["key"] == ' ' else c["key"]
        text, ok = ask_text(f"{c['label']} 키 설정",
            "누를 키 입력 (예: h, space, enter, tab, shift, ctrl, alt, esc)",
            text=current,
        )
        if not ok or not text.strip():
            return
        key = text.strip().lower()
        special_names = {'space', 'enter', 'shift', 'ctrl', 'alt', 'tab', 'esc'}
        if key == 'space':
            c["key"] = ' '
        elif key in special_names or len(key) == 1:
            c["key"] = key
        else:
            self.hint_label.setText(
                "키는 한 글자거나 space/enter/tab/shift/ctrl/alt/esc 중 하나여야 합니다"
            )
            return
        self.settings.setValue(c["key_setting"], c["key"])
        if c["thread"]:
            self._stop_clicker(slot)
            self._start_clicker(slot)
        else:
            self.hint_label.setText(f"{c['label']} 키를 [{autoclick_key_display(c['key'])}]로 설정했습니다")

    def _choose_clicker_speed(self, slot: int):
        c = self.clickers[slot]
        val, ok = ask_double(f"{c['label']} 속도 설정", "초당 반복 횟수 (1.0 ~ 50.0)",
            c["speed"], 1.0, 50.0, 1,
        )
        if not ok:
            return
        c["speed"] = val
        self.settings.setValue(c["speed_setting"], val)
        if c["thread"]:
            c["thread"].speed = max(0.1, val)
        if val > 15:
            self.hint_label.setText(
                f"{c['label']} 속도를 {val:.1f}회/초로 설정 (너무 빠르면 오래 켜뒀을 때 "
                "게임이 입력을 무시하기 시작할 수 있어요, 10 이하 권장)"
            )
        else:
            self.hint_label.setText(f"{c['label']} 속도를 {val:.1f}회/초로 설정했습니다")

    # --- 연타1/연타2 공통: 포커스(활성 창) 체크 ---
    def _toggle_autoclick_focus_only(self):
        self.autoclick_focus_only = not self.autoclick_focus_only
        self.settings.setValue("autoclick_focus_only", self.autoclick_focus_only)
        for c in self.clickers.values():
            if c["thread"]:
                c["thread"].focus_check_enabled = self.autoclick_focus_only and FOCUS_CHECK_OK
        if self.autoclick_focus_only:
            self.hint_label.setText("연타: WoW 창이 활성화됐을 때만 작동하도록 설정했습니다")
        else:
            self.hint_label.setText("연타: 어느 창이든 상관없이 항상 작동하도록 설정했습니다 (주의)")

    def _toggle_autoclick_background(self):
        self.autoclick_background = not self.autoclick_background
        self.settings.setValue("autoclick_background", self.autoclick_background)
        for c in self.clickers.values():
            if c["thread"]:
                c["thread"].background_mode = self.autoclick_background
        if self.autoclick_background:
            hwnd = find_wow_game_hwnd(self.autoclick_focus_keywords_str.split(';'))
            if hwnd:
                self.hint_label.setText(f"백그라운드 연타 켬 - 대상: {LAST_WOW_FIND_INFO}")
            else:
                dump_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "와우창_진단.txt")
                n = dump_visible_windows(dump_path)
                if n >= 0:
                    self.hint_label.setText(
                        f"와우 창을 못 찾음 - 보이는 창 {n}개를 와우창_진단.txt에 저장했어요 (파일 내용을 알려주세요)")
                else:
                    self.hint_label.setText("와우 창을 못 찾았어요 (와우를 켜면 자동으로 시작)")
        else:
            self.hint_label.setText("백그라운드 연타 끔: 다시 포커스 기준(SendInput) 방식으로 동작합니다")

    def _choose_autoclick_focus_keywords(self):
        text, ok = ask_text("포커스 체크 창 이름 설정",
            "WoW 창 제목에 포함될 키워드 (세미콜론으로 여러 개 구분)\n"
            "예: World of Warcraft;Warcraft;Firestorm",
            text=self.autoclick_focus_keywords_str,
        )
        if not ok or not text.strip():
            return
        self.autoclick_focus_keywords_str = text.strip()
        self.settings.setValue("autoclick_focus_keywords", self.autoclick_focus_keywords_str)
        keywords = self.autoclick_focus_keywords_str.split(';')
        for c in self.clickers.values():
            if c["thread"]:
                c["thread"].focus_keywords = keywords
        self.hint_label.setText(f"포커스 체크 창 이름을 [{self.autoclick_focus_keywords_str}]로 설정했습니다")

    MAX_CONTINUATION_LINES = 6  # 한 메시지에 이어붙일 수 있는 줄바꿈 줄 수 상한(안전장치)

    def _on_ocr_text(self, raw_text: str):
        pending = None  # {"channel","sender","msg","is_npc","raw_lines"} 또는 None

        def flush():
            nonlocal pending
            if pending is None:
                return
            key = "\n".join(pending["raw_lines"])
            if key in self._seen_keys or self._is_fuzzy_duplicate(key):
                self._mark_seen(key)
                pending = None
                return
            self._mark_seen(key)
            channel, sender, msg, is_npc = (
                pending["channel"], pending["sender"], pending["msg"], pending["is_npc"]
            )
            if self.system_filter_enabled and is_system_message(sender):
                # 버프/퀘스트/화폐 등 게임 시스템 로그가 "이름: 메시지" 형태로
                # 오인식된 경우 -> 채팅이 아니므로 표시하지 않음
                if self.debug_show_unparsed:
                    self._show_unparsed_line(f"[시스템 제외] {key}")
                pending = None
                return
            if self.system_filter_enabled and is_addon_or_url_noise(channel, sender, msg):
                # GSE 같은 애드온 상태 문구/URL/채널 없는 시스템 안내문 -> 유저가
                # 직접 친 채팅이 아니므로 표시하지 않음
                if self.debug_show_unparsed:
                    self._show_unparsed_line(f"[애드온/시스템 제외] {key}")
                pending = None
                return
            if is_npc and not self.npc_translate_enabled:
                pending = None
                return
            if self.hide_korean_chat and is_korean(msg):
                # 번역할 게 없는 한국어 채팅은 오버레이에 아예 안 띄움 (사용자 요청)
                if self.debug_show_unparsed:
                    self._show_unparsed_line(f"[한국어 제외] {key}")
                pending = None
                return
            if (self.min_words_filter_enabled
                    and (is_pleasantry_only(msg) or not looks_like_real_foreign_text(msg))):
                # 인사/줄임말(hi, hello, gg, bye, ty...)만 있는 메시지, 한 단어, 기호/잡음
                # 덩어리는 번역하지 않음 (사용자 요청: 회화가 들어간 것만 번역).
                if self.debug_show_unparsed:
                    self._show_unparsed_line(f"[인사/한 단어/잡음 제외] {key}")
                pending = None
                return
            self._handle_new_message(channel, sender, msg)
            pending = None

        for raw_line in raw_text.splitlines():
            line = clean_ocr_text(raw_line)
            if not line:
                continue

            parsed = parse_line(line)
            if parsed:
                # 새 메시지의 시작 줄 -> 이전에 모으고 있던 메시지를 먼저 확정
                flush()
                channel, sender, msg, is_npc = parsed
                pending = {
                    "channel": channel, "sender": sender, "msg": msg,
                    "is_npc": is_npc, "raw_lines": [line],
                }
                continue

            # "이름:" 헤더가 없는 줄 -> 직전 메시지가 채팅창에서 길어서
            # 줄바꿈된 나머지 내용일 수 있으므로 이어붙임 (특히 NPC 퀘스트 대사에 흔함)
            if (pending is not None
                    and len(pending["raw_lines"]) < self.MAX_CONTINUATION_LINES
                    and looks_like_wrapped_continuation(line)):
                pending["msg"] = f'{pending["msg"]} {line}'.strip()
                pending["raw_lines"].append(line)
                continue

            # 이어붙일 곳도 없는 진짜 미인식 줄
            if line in self._seen_keys or self._is_fuzzy_duplicate(line):
                self._mark_seen(line)
                continue
            self._mark_seen(line)
            if self.debug_show_unparsed:
                self._show_unparsed_line(line)

        flush()

    def _show_unparsed_line(self, line: str):
        item = QListWidgetItem(f"[미인식] {line}")
        item.setForeground(QColor("#777777"))
        self.list_widget.addItem(item)
        self.list_widget.scrollToBottom()
        self._trim_list()

    def _is_fuzzy_duplicate(self, line: str) -> bool:
        # 최대 400개 과거 줄과 매번 ratio()를 전부 계산하면 GUI 스레드가 한참
        # 막혀서(OCR이 줄을 읽을 때마다 반복) 화면 반응이 느려졌음. 같은 줄(seq2)
        # 정보를 재사용하고, 길이/글자구성만으로 계산되는 싼 상한값(real_quick_ratio,
        # quick_ratio)이 기준에 못 미치면 비싼 ratio()는 건너뛴다. 결과는 동일.
        thr = self.DEDUP_SIMILARITY_THRESHOLD
        sm = difflib.SequenceMatcher(None)
        sm.set_seq2(line)
        for prev in self._seen_order:
            sm.set_seq1(prev)
            if (sm.real_quick_ratio() >= thr and sm.quick_ratio() >= thr
                    and sm.ratio() >= thr):
                return True
        return False

    def _mark_seen(self, key: str):
        if key in self._seen_keys:
            return  # 이미 있는 줄을 또 넣으면 deque가 중복으로 차서 비교 대상만 늘고 정작 오래된 줄이 밀려남
        self._seen_keys.add(key)
        self._seen_order.append(key)
        while len(self._seen_order) > self.MAX_SEEN:
            old = self._seen_order.popleft()
            self._seen_keys.discard(old)

    def _sender_hilite_data(self, channel: str, sender: str):
        """닉네임 부분만 물들일 (시작offset, 끝offset, 색상)을 돌려줌. 없으면
        None. 우선순위: 수동 지정(sender_class_map) > 게임 화면에서 자동
        감지한 색(auto_sender_colors) > 없음(기존 채널색 그대로)."""
        key = (sender or "").strip().lower()
        color = None
        cls_key = self.sender_class_map.get(key)
        if cls_key and cls_key in WOW_CLASS_COLORS:
            color = WOW_CLASS_COLORS[cls_key]
        elif self.auto_sender_colors_enabled:
            color = self.auto_sender_colors.get(key)
        if not color:
            return None
        prefix = f"[{channel}] "
        start = len(prefix)
        end = start + len(sender)
        return (start, end, color)

    def _handle_new_message(self, channel, sender, msg):
        msg_id = next(self._msg_counter)
        item = QListWidgetItem(f"[{channel}] {sender}: {msg}")
        item.setForeground(QColor(channel_color(channel)))
        item.setData(SENDER_HILITE_ROLE, self._sender_hilite_data(channel, sender))
        # 번역이 끝나서 "의미 있는 회화"로 확인될 때까지 숨겨둔다 (순서는 그대로 유지).
        # 예전엔 원문부터 보여주고 나중에 번역으로 바꿔서, 잡음이나 번역 실패한 원문이
        # 그대로 화면에 남았음.
        item.setHidden(True)
        self.list_widget.addItem(item)
        self._pending_items[msg_id] = item
        self._trim_list()

        if self.translate_manager:
            self.translate_manager.submit(msg_id, channel, sender, msg)
        else:
            item.setHidden(False)  # 번역 엔진이 없으면(감시 전) 원문이라도 보이게

    def _on_translated(self, msg_id, channel, sender, original, translated, lang_name, lang_code):
        item = self._pending_items.pop(msg_id, None)
        if translated in (TRANSLATE_IGNORE, TRANSLATE_FAILED):
            # 회화가 아니거나 번역 실패: 표시하지 않고 숨겨둔 항목을 지움
            if item is not None:
                row = self.list_widget.row(item)
                if row >= 0:
                    self.list_widget.takeItem(row)
            return
        text = f"[{channel}] {sender}: {translated}"
        if translated != original:
            text += f"\n   (원문: {original})"
        if item is not None:
            item.setText(text)
            item.setForeground(QColor(channel_color(channel)))
            item.setData(SENDER_HILITE_ROLE, self._sender_hilite_data(channel, sender))
            item.setHidden(False)
            self.list_widget.scrollToBottom()
        if lang_code:
            self.last_foreign_lang_code = lang_code
            self.last_foreign_lang_name = lang_name
            self._update_reply_target_label()

    def _update_reply_target_label(self):
        manual_code = self.reply_language_combo.currentData() if hasattr(self, "reply_language_combo") else ""
        if manual_code:
            lang_name = next((name for name, code in REPLY_LANGUAGES if code == manual_code), manual_code)
            self.reply_target_label.setText(f"→ {lang_name}(으)로 번역해서 전송")
        elif self.last_foreign_lang_code:
            self.reply_target_label.setText(f"→ {self.last_foreign_lang_name}로 번역해서 전송")
        else:
            self.reply_target_label.setText("외국어 채팅을 받거나 답장 언어를 직접 선택하세요")

    def _on_engine_error(self, msg: str):
        self._last_engine_error = msg
        self.hint_label.setText(msg[:50])

    def _current_reply_channel(self):
        idx = self.reply_channel_combo.currentIndex()
        label, prefix = REPLY_CHANNELS[idx] if 0 <= idx < len(REPLY_CHANNELS) else REPLY_CHANNELS[0]
        return label, prefix

    def _send_translated_reply(self):
        text = self.reply_input.text().strip()
        if not text:
            return
        manual_code = self.reply_language_combo.currentData()
        if manual_code:
            target_code = manual_code
            target_name = next((name for name, code in REPLY_LANGUAGES if code == manual_code), manual_code)
        elif self.last_foreign_lang_code:
            target_code = self.last_foreign_lang_code
            target_name = self.last_foreign_lang_name
        else:
            self.hint_label.setText("아직 외국어 채팅을 받은 적이 없어서 번역할 언어를 몰라요")
            return
        if not self.translate_manager:
            self.hint_label.setText("먼저 우클릭 → 감시 시작을 눌러주세요 (번역 엔진 준비 안 됨)")
            return
        _, prefix = self._current_reply_channel()
        self._last_engine_error = ""
        self.reply_input.setEnabled(False)
        self.reply_send_btn.setEnabled(False)
        self.hint_label.setText(f"{target_name}로 번역 중...")
        self.translate_manager.submit_reverse(
            text, target_code, target_name, prefix
        )

    def _on_reverse_translated(self, ko_text, translated, auto_sent, prefix=""):
        self.reply_input.setEnabled(True)
        self.reply_send_btn.setEnabled(True)
        if not translated:
            # 번역 실패: 게임으로 아무것도 보내지 않고, 입력한 내용은 그대로 남겨둠
            self.reply_input.setText(ko_text)
            self.reply_input.setFocus()
            reason = self._last_engine_error or "원인 불명 (우클릭 → 번역 설정 → Gemini 키 확인)"
            self.hint_label.setText(f"답장 번역 실패 - 전송 안 함: {reason}"[:80])
            return
        self.reply_input.clear()
        QApplication.clipboard().setText(prefix + translated)
        ch_label = next((l for l, p in REPLY_CHANNELS if p == prefix), "")
        tag = f"[답장·{ch_label}]" if prefix and ch_label else "[답장]"
        item = QListWidgetItem(f"{tag} {translated}\n   (원문: {ko_text})")
        item.setForeground(QColor("#a0e0a0"))
        self.list_widget.addItem(item)
        self.list_widget.scrollToBottom()
        self._trim_list()
        if auto_sent:
            self.hint_label.setText("답장을 게임 채팅창에 자동으로 보냈습니다 (클립보드에도 복사됨)")
        else:
            self.hint_label.setText("번역 완료 - 클립보드에 복사됨 (게임에서 Ctrl+V로 붙여넣기)")

    def _trim_list(self):
        while self.list_widget.count() > 200:
            removed = self.list_widget.takeItem(0)
            stale_ids = [mid for mid, it in self._pending_items.items() if it is removed]
            for mid in stale_ids:
                del self._pending_items[mid]
            del removed

    # ---------------- 창 크기/위치 저장 및 복원 ----------------
    def _restore_geometry(self):
        pos = self.settings.value("pos", None)
        size = self.settings.value("size", None)
        if isinstance(pos, QPoint) and isinstance(size, QSize):
            self.move(pos)
            self.resize(size)
        else:
            self.resize(480, 260)
            self.move(80, 80)

    def _save_geometry(self):
        self.settings.setValue("pos", self.pos())
        self.settings.setValue("size", self.size())
        self.settings.sync()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._geom_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._geom_timer.start()

    def closeEvent(self, event):
        dlg = getattr(self, "_appearance_dlg", None)
        if dlg is not None:
            try:
                dlg.close()
            except RuntimeError:
                pass
        self._geom_timer.stop()
        self._save_geometry()
        self._stop_watch()
        for w in self.region_border_widgets:
            w.close()
        self.region_border_widgets = []
        for th in list(self.repeater_threads.values()):
            self._stop_thread(th)
        self.repeater_threads = {}
        for c in self.clickers.values():
            self._stop_thread(c["thread"])
            c["thread"] = None
        self._stop_thread(self.hotkey_thread)
        self.hotkey_thread = None
        for th in (self._update_thread, self._bg_thread):
            if th:
                th.wait(1500)
        event.accept()


_CRASH_LOG = None


def install_crash_log():
    """예외/치명적 오류를 .wow_chat_translator/crash.log 에 남김 (튕길 때 원인 확인용)."""
    global _CRASH_LOG
    try:
        os.makedirs(SETTINGS_DIR, exist_ok=True)
        path = os.path.join(SETTINGS_DIR, "crash.log")
        mode = "w" if (os.path.exists(path) and os.path.getsize(path) > 1_000_000) else "a"
        _CRASH_LOG = open(path, mode, buffering=1, encoding="utf-8")
        _CRASH_LOG.write(time.strftime("[%Y-%m-%d %H:%M:%S] start v") + APP_VERSION + "  " + sys.executable + "\n")
        faulthandler.enable(_CRASH_LOG, all_threads=True)

        def log_exc(exc_type, exc, tb):
            _CRASH_LOG.write(time.strftime("[%Y-%m-%d %H:%M:%S] v") + APP_VERSION + "\n"
                             + "".join(traceback.format_exception(exc_type, exc, tb)) + "\n")

        sys.excepthook = log_exc
        threading.excepthook = lambda a: log_exc(a.exc_type, a.exc_value, a.exc_traceback)
    except Exception:
        pass


def main():
    install_crash_log()
    # 받아둔 업데이트가 있으면 (UI 뜨기 전에) 교체하고 새 버전으로 다시 실행
    if apply_pending_update():
        restart_app()
        return
    app = QApplication(sys.argv)
    widget = ChatOverlayWidget()
    widget.show()

    if widget.regions and OCR_LIBS_OK:
        widget._start_watch()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
