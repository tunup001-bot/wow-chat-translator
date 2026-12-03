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

 v3.2: 외국어 원문 즉시 표시 → 번역 도착 시 교체 / 느리면 구글 임시번역 먼저(⚡) / 단계별 시간 표시(디버그)
 v3.1 추가 기능 (우클릭 메뉴):
  * 번역 설정: 번역 캐시 / 용어집 / 번역 톤 / 주변 대화 문맥 / 중복 도배 병합 / 닉네임 오탈자 보정
  * 채팅창 영역 → 영역별 OCR 전처리·미리보기 (확대 배율, 이진화, 반전, 자동 배율 찾기)
  * 프로그램: 업데이트 확인(GitHub), 버전 관리/되돌리기(versions/ 폴더), 설정 백업 내보내기/가져오기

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
import html
import unicodedata
import requests
from collections import deque, OrderedDict
from concurrent.futures import ThreadPoolExecutor, Future, TimeoutError as FuturesTimeoutError
import queue

try:
    from deep_translator import GoogleTranslator, MyMemoryTranslator
except Exception:
    GoogleTranslator = None
    MyMemoryTranslator = None

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QFileDialog, QMenu, QSizeGrip, QInputDialog,
    QPushButton, QLineEdit, QStyledItemDelegate, QColorDialog, QFontDialog, QComboBox,
    QDialog, QDoubleSpinBox, QCheckBox, QMessageBox, QPlainTextEdit
)
from PySide6.QtCore import Qt, QThread, QObject, Signal, QSettings, QPoint, QSize, QRect, QTimer
from PySide6.QtGui import (
    QColor, QAction, QActionGroup, QPainter, QPen, QTextDocument,
    QAbstractTextDocumentLayout, QFont, QFontDatabase, QImage, QPixmap,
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
        import ctypes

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

APP_ORG = "WoWChatTranslator"
APP_NAME = "OverlayOCR"

# 오버레이 색상 테마 (막대바 배경 / 목록 배경 / 기본 글자색 / 강조색)
OVERLAY_THEMES = {
    "dark_purple": {"label": "다크 퍼플 (기본)", "bar": (28, 18, 38), "list": (18, 11, 26), "text": "#f0f0f0"},
    "dark_black":  {"label": "다크 블랙", "bar": (20, 20, 20), "list": (15, 15, 15), "text": "#f0f0f0"},
    "dark_blue":   {"label": "다크 블루", "bar": (14, 20, 34), "list": (9, 13, 24), "text": "#e8f0ff"},
    "light":       {"label": "라이트", "bar": (232, 232, 232), "list": (245, 245, 245), "text": "#111111"},
}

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

# ==================================================================
# 버전 / 자동 업데이트 / 롤백 / 설정 백업 / 용어집 / 전처리 공통 helper
# ==================================================================
APP_VERSION = "3.2.0"
GITHUB_REPO = "tunup001-bot/wow-chat-translator"
GITHUB_BRANCH = "main"
GITHUB_FILE = "wow_chat_translator_ocr.pyw"
GITHUB_RAW_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/{GITHUB_FILE}"
# 저장소의 versions/ 폴더에 올려둔 과거 버전 목록 (롤백용, 파일명: wow_chat_translator_ocr_v3.0.0.pyw)
GITHUB_VERSIONS_API = f"https://api.github.com/repos/{GITHUB_REPO}/contents/versions?ref={GITHUB_BRANCH}"
SCRIPT_PATH = os.path.abspath(__file__)
SCRIPT_DIR = os.path.dirname(SCRIPT_PATH)
VERSIONS_DIR = os.path.join(SCRIPT_DIR, "versions")        # 로컬 버전 보관함 (업데이트/롤백 직전 자동 백업)
GLOSSARY_PATH = os.path.join(SETTINGS_DIR, "glossary.txt")
BACKUP_DIR = os.path.join(SETTINGS_DIR, "backups")
VERSION_FILE_RE = re.compile(r'^wow_chat_translator_ocr_v(\d+(?:\.\d+)*)(?:_(.+))?\.pyw$')
_APP_VERSION_RE = re.compile(r'^APP_VERSION\s*=\s*["\']([0-9][0-9.]*)["\']', re.M)


def parse_version(v: str):
    try:
        return tuple(int(p) for p in str(v).strip().lstrip("vV").split("."))
    except Exception:
        return (0,)


def extract_version_from_source(src: str):
    m = _APP_VERSION_RE.search(src or "")
    return m.group(1) if m else None


def validate_python_source(src: str, require_version: bool = True):
    """내려받은 코드가 문법적으로 온전한지 확인. (ok, 버전 또는 사유)
    require_version=False: APP_VERSION 이 없던 옛 버전으로 되돌릴 때 사용."""
    try:
        compile(src, "update.pyw", "exec")
    except Exception as e:
        return False, f"문법 오류: {e}"
    ver = extract_version_from_source(src)
    if not ver and require_version:
        return False, "APP_VERSION을 찾을 수 없음 (올바른 파일이 아님)"
    ver = ver or "0.0.0"
    if "class ChatOverlayWidget" not in src or "def main" not in src:
        return False, "프로그램 본체가 아닌 파일"
    return True, ver


def fetch_text(url: str, timeout: float = 15.0) -> str:
    sep = "&" if "?" in url else "?"
    resp = requests.get(f"{url}{sep}_={int(time.time())}", timeout=timeout,
                        headers={"Cache-Control": "no-cache", "User-Agent": "wow-chat-translator-updater"})
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.text


def list_local_versions():
    """versions/ 폴더의 보관 버전: [(버전문자열, 경로, 수정시각)] 최신순."""
    out = []
    try:
        for fn in os.listdir(VERSIONS_DIR):
            m = VERSION_FILE_RE.match(fn)
            if m:
                p = os.path.join(VERSIONS_DIR, fn)
                out.append((m.group(1), p, os.path.getmtime(p)))
    except FileNotFoundError:
        pass
    out.sort(key=lambda t: (parse_version(t[0]), t[2]), reverse=True)
    return out


def backup_current_version(tag: str = ""):
    """현재 실행 중인 파일을 versions/ 에 버전명으로 복사. 같은 버전이 이미 있으면 덮어쓰지 않고 _2, _3 ... 로 보관."""
    os.makedirs(VERSIONS_DIR, exist_ok=True)
    base = f"wow_chat_translator_ocr_v{APP_VERSION}"
    if tag:
        base += f"_{tag}"
    dst = os.path.join(VERSIONS_DIR, base + ".pyw")
    n = 2
    with open(SCRIPT_PATH, "rb") as f:
        cur = f.read()
    while os.path.exists(dst):
        with open(dst, "rb") as f:
            if f.read() == cur:
                return dst  # 내용이 같은 백업이 이미 있음
        dst = os.path.join(VERSIONS_DIR, f"{base}_{n}.pyw")
        n += 1
    with open(dst, "wb") as f:
        f.write(cur)
    return dst


def install_source_over_self(src: str, backup_tag: str = "", require_version: bool = True,
                             known_version: str = ""):
    """현재 파일을 versions/에 백업한 뒤 src로 교체. 교체 도중 끊겨도 원본이 안 깨지게 임시파일→replace."""
    ok, info = validate_python_source(src, require_version)
    if not ok:
        raise RuntimeError(info)
    if info == "0.0.0" and known_version:
        info = known_version
    backup_current_version(backup_tag)
    tmp = SCRIPT_PATH + ".new"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    os.replace(tmp, SCRIPT_PATH)
    # 이 버전도 보관함에 남겨 둔다 (나중에 롤백 후보가 되도록)
    try:
        os.makedirs(VERSIONS_DIR, exist_ok=True)
        keep = os.path.join(VERSIONS_DIR, f"wow_chat_translator_ocr_v{info}.pyw")
        if not os.path.exists(keep):
            with open(keep, "w", encoding="utf-8", newline="\n") as f:
                f.write(src)
    except Exception:
        pass
    return info


def restart_self():
    """새 프로세스로 자기 자신을 다시 실행하고 현재 프로세스는 종료."""
    import subprocess
    exe = sys.executable
    if sys.platform == "win32" and exe.lower().endswith("python.exe"):
        pw = exe[:-10] + "pythonw.exe"
        if os.path.exists(pw):
            exe = pw
    try:
        subprocess.Popen([exe, SCRIPT_PATH], cwd=SCRIPT_DIR, close_fds=True)
    except Exception:
        return False
    return True


# ---- 설정 백업(JSON) ----
def _qt_to_jsonable(v):
    if isinstance(v, QPoint):
        return {"__t": "QPoint", "x": v.x(), "y": v.y()}
    if isinstance(v, QSize):
        return {"__t": "QSize", "w": v.width(), "h": v.height()}
    if isinstance(v, QColor):
        return {"__t": "QColor", "v": v.name()}
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if isinstance(v, (list, tuple)):
        return {"__t": "list", "v": [_qt_to_jsonable(i) for i in v]}
    return {"__t": "str", "v": str(v)}


def _jsonable_to_qt(v):
    if isinstance(v, dict) and "__t" in v:
        t = v["__t"]
        if t == "QPoint":
            return QPoint(int(v["x"]), int(v["y"]))
        if t == "QSize":
            return QSize(int(v["w"]), int(v["h"]))
        if t == "QColor":
            return QColor(v["v"])
        if t == "list":
            return [_jsonable_to_qt(i) for i in v["v"]]
        return v.get("v", "")
    return v


SECRET_SETTING_KEYS = {"gemini_api_key"}


def export_settings_json(settings: QSettings, path: str, include_secrets: bool = False):
    import json
    settings.sync()
    data = {}
    for k in settings.allKeys():
        if k in SECRET_SETTING_KEYS and not include_secrets:
            continue
        data[k] = _qt_to_jsonable(settings.value(k))
    payload = {"app": "wow_chat_translator_ocr", "version": APP_VERSION,
               "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"), "settings": data}
    glossary = ""
    try:
        with open(GLOSSARY_PATH, "r", encoding="utf-8") as f:
            glossary = f.read()
    except Exception:
        pass
    payload["glossary"] = glossary
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return len(data)


def import_settings_json(settings: QSettings, path: str):
    import json
    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)
    if payload.get("app") != "wow_chat_translator_ocr":
        raise ValueError("이 프로그램의 설정 백업 파일이 아닙니다")
    data = payload.get("settings", {})
    for k, v in data.items():
        settings.setValue(k, _jsonable_to_qt(v))
    settings.sync()
    if payload.get("glossary"):
        os.makedirs(os.path.dirname(GLOSSARY_PATH), exist_ok=True)
        with open(GLOSSARY_PATH, "w", encoding="utf-8") as f:
            f.write(payload["glossary"])
    return len(data)


# ---- 용어집 ----
def load_glossary_text() -> str:
    try:
        with open(GLOSSARY_PATH, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""
    except Exception:
        return ""


def save_glossary_text(text: str):
    os.makedirs(os.path.dirname(GLOSSARY_PATH), exist_ok=True)
    with open(GLOSSARY_PATH, "w", encoding="utf-8") as f:
        f.write(text)


def parse_glossary(text: str):
    """'원문약어 = 한국어 뜻' 줄들을 [(원문, 뜻)] 로. '#'으로 시작하는 줄은 주석."""
    pairs = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if k and v:
            pairs.append((k, v))
    return pairs


def norm_for_cache(msg: str) -> str:
    return re.sub(r"\s+", " ", (msg or "").strip().lower())


# ---- OCR 전처리 (영역별 프로필 공통) ----
OCR_MODES = [("default", "기본(전역 설정 따름)"), ("gray", "흑백+대비"),
             ("otsu", "Otsu 이진화"), ("adaptive", "적응형 이진화(OpenCV)")]


def _otsu_from_hist(histogram):
    total = sum(histogram)
    if total == 0:
        return 127
    sum_total = sum(i * h for i, h in enumerate(histogram))
    sum_b = w_b = 0.0
    max_var, thr = -1.0, 127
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
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > max_var:
            max_var, thr = var, i
    return thr


def preprocess_for_ocr(img, scale: float = 2.0, mode: str = "default",
                       invert: bool = False, use_cv2_default: bool = False):
    """(색 보존용 확대 이미지, OCR용 가공 이미지) 반환. scale=2.0/mode=default/invert=False면 기존 동작과 동일."""
    w, h = img.size
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    color_img = img.resize((nw, nh), Image.LANCZOS)
    gray = ImageOps.autocontrast(ImageOps.grayscale(color_img))
    m = mode
    if m == "default":
        m = "adaptive" if (use_cv2_default and CV2_OK) else "gray"
    out = gray
    if m == "adaptive" and CV2_OK:
        try:
            out = Image.fromarray(cv2.adaptiveThreshold(
                np.array(gray), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2))
        except Exception:
            out = gray
    elif m == "otsu":
        t = _otsu_from_hist(gray.histogram())
        out = gray.point(lambda p, t=t: 255 if p > t else 0)
    if invert:
        out = ImageOps.invert(out)
    return color_img, out


# ---- 닉네임 오탈자 보정 ----
_OCR_CONFUSE = str.maketrans({"0": "o", "1": "l", "i": "l", "I": "l", "|": "l", "!": "l",
                              "5": "s", "8": "b", "6": "g", "2": "z"})


def _name_skeleton(name: str) -> str:
    s = (name or "").lower().translate(_OCR_CONFUSE)
    return s.replace("rn", "m").replace("vv", "w")


class NicknameCorrector:
    """자주 본 닉네임을 기억해 두고, OCR이 한두 글자 틀리게 읽은 이름을 원래 이름으로 되돌림."""
    MIN_COUNT_FOR_TARGET = 2
    FUZZY_THRESHOLD = 0.88

    def __init__(self):
        self.count = {}      # lower -> 횟수
        self.display = {}    # lower -> 표시용 원형(대소문자 유지)
        self.skel = {}       # skeleton -> lower
        self.corrected = 0

    def seed(self, names):
        for n in names:
            k = n.lower()
            if k not in self.count:
                self.count[k] = 5
                self.display[k] = n
                self.skel.setdefault(_name_skeleton(k), k)

    def correct(self, name: str) -> str:
        if not name or len(name) < 3:
            return name
        k = name.lower()
        if k in self.count:
            self.count[k] += 1
            if self.count[k] >= 3 and k not in self.display:
                self.display[k] = name
            self.display.setdefault(k, name)
            return name
        sk = _name_skeleton(k)
        tgt = self.skel.get(sk)
        if tgt and self.count.get(tgt, 0) >= self.MIN_COUNT_FOR_TARGET:
            self.corrected += 1
            return self.display.get(tgt, tgt)
        if len(k) >= 5:
            best, best_r = None, 0.0
            sm = difflib.SequenceMatcher(None)
            sm.set_seq2(k)
            for cand, cnt in self.count.items():
                if cnt < 3 or abs(len(cand) - len(k)) > 1:
                    continue
                sm.set_seq1(cand)
                if sm.real_quick_ratio() < self.FUZZY_THRESHOLD or sm.quick_ratio() < self.FUZZY_THRESHOLD:
                    continue
                r = sm.ratio()
                if r > best_r:
                    best, best_r = cand, r
            if best and best_r >= self.FUZZY_THRESHOLD:
                self.corrected += 1
                return self.display.get(best, best)
        self.count[k] = 1
        self.display[k] = name
        self.skel.setdefault(sk, k)
        if len(self.count) > 1500:
            for kk in [x for x, c in self.count.items() if c <= 1][:500]:
                self.count.pop(kk, None)
                self.display.pop(kk, None)
        return name



def get_settings() -> QSettings:
    return QSettings(SETTINGS_PATH, QSettings.IniFormat)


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
            for ending in ("습니다", "했습니다", "됩니다", "입니다", "됩니다"):
                cmp_len = min(5, len(ending))
                if difflib.SequenceMatcher(None, tail[-cmp_len:], ending[-cmp_len:]).ratio() >= 0.6:
                    return True
    return False


# 와우 파이어스톰 등 국제 서버에서 흔히 보이는 언어들 위주로 매핑
LANG_NAMES = {
    'en': '영어', 'ru': '러시아어', 'es': '스페인어', 'pt': '포르투갈어', 'de': '독일어',
    'fr': '프랑스어', 'it': '이탈리아어', 'pl': '폴란드어', 'tr': '터키어',
    'zh-cn': '중국어(간체)', 'zh-tw': '중국어(번체)', 'ja': '일본어', 'ko': '한국어',
    'nl': '네덜란드어', 'sv': '스웨덴어', 'cs': '체코어', 'uk': '우크라이나어',
    'ro': '루마니아어', 'hu': '헝가리어', 'el': '그리스어', 'ar': '아랍어', 'th': '태국어',
    'vi': '베트남어', 'id': '인도네시아어', 'fi': '핀란드어', 'da': '덴마크어', 'no': '노르웨이어',
    'bg': '불가리아어', 'hr': '크로아티아어', 'sk': '슬로바키아어', 'sr': '세르비아어',
    'lt': '리투아니아어', 'lv': '라트비아어', 'et': '에스토니아어', 'he': '히브리어',
    'ca': '카탈루냐어', 'gl': '갈리시아어', 'af': '아프리칸스어', 'sw': '스와힐리어',
    'tl': '타갈로그어', 'cy': '웨일스어', 'is': '아이슬란드어', 'sq': '알바니아어',
    'mk': '마케도니아어', 'sl': '슬로베니아어',
}


# ------------------------------------------------------------------
# 유니코드 문자 블록 기준 1차 언어 판별.
# 짧고 OCR 노이즈가 섞인 채팅 한 줄에 대해 langdetect(통계 기반) 단독으로는
# 오판이 잦음 (특히 자모가 몇 개 안 되는 문장). 반면 한글/키릴/한자/가나/
# 아랍/히브리/그리스/태국 문자는 유니코드 블록만 봐도 확실하게 구분되므로,
# 이런 스크립트는 여기서 즉시/정확하게 판별하고, 라틴 알파벳 계열(영어/스페인어/
# 프랑스어 등 서로 겹치는 문자를 쓰는 언어)만 langdetect의 통계 판별에 맡긴다.
# ------------------------------------------------------------------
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


def detect_lang_name(text: str) -> str:
    return detect_lang_code_and_name(text)[1]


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
    """OCR 채팅창 감시 영역을 화면에 항상 표시해주는 테두리 오버레이.
    클릭/입력을 그대로 통과시켜(클릭스루) 게임 조작을 방해하지 않고,
    영역 번호만 테두리 왼쪽 위에 작게 표시한다."""

    def __init__(self, left: int, top: int, width: int, height: int, index: int):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)  # 클릭이 아래 창으로 그대로 통과
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.index = index
        self.setGeometry(left, top, width, height)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#FFC107"), 2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(1, 1, self.width() - 2, self.height() - 2)

        label = f"OCR {self.index}"
        painter.setPen(QPen(QColor("#000000")))
        painter.setBrush(QColor(255, 193, 7, 220))
        text_w = 8 * len(label) + 10
        painter.drawRect(0, 0, text_w, 16)
        painter.setPen(QPen(QColor("#000000")))
        painter.drawText(5, 12, label)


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


def get_installed_tesseract_langs() -> set:
    """설치된 Tesseract 언어팩 목록 조회. 실패 시 빈 set (걸러내지 않고 그대로 시도)."""
    try:
        return set(pytesseract.get_languages(config=''))
    except Exception:
        return set()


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
                 min_msg_conf: float = None, profile=None):
        super().__init__()
        self.min_msg_conf = self.MIN_MSG_CONFIDENCE if min_msg_conf is None else min_msg_conf
        # 영역 dict에는 전처리 프로필(scale/mode/invert)이 같이 들어있으므로 캡처 좌표만 추림
        self.region = {k: region[k] for k in ("left", "top", "width", "height")}
        prof = profile or {}
        self.scale = float(prof.get("scale", 2.0) or 2.0)
        self.mode = str(prof.get("mode", "default") or "default")
        self.invert = bool(prof.get("invert", False))
        self.last_ocr_ms = 0
        self.interval = interval
        self._running = True
        self.ocr_langs = list(ocr_langs) if ocr_langs else list(TESSERACT_LANG_REQUIRED)
        self.use_cv2_threshold = use_cv2_threshold and CV2_OK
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

        while self._running:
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
                    # 영역별 프로필(확대 배율/이진화/반전) 적용. 기본값(2.0/default/False)이면 예전과 동일.
                    _t_ocr0 = time.monotonic()
                    color_img, ocr_img = preprocess_for_ocr(
                        img, self.scale, self.mode, self.invert, self.use_cv2_threshold)
                    text, sender_colors = self._extract_confident_text(ocr_img, color_img, lang_string)
                    last_ocr_ts = time.monotonic()
                    self.last_ocr_ms = int((last_ocr_ts - _t_ocr0) * 1000)
                    if text.strip():
                        self.text_captured.emit(text)
                    if sender_colors:
                        self.sender_colors_captured.emit(sender_colors)
            except Exception as e:
                self.error.emit(f"OCR 오류: {e}")
            time.sleep(self.interval)

    # 채팅창 테두리/스크롤바 같은 세로선을 Tesseract가 이 글자들로 잘못 읽는
    # 경우가 흔함. 줄 전체 평균 신뢰도는 멀쩡해도(진짜 내용이 대부분이라)
    # 이런 잡음 토큰 하나가 뒤에 그대로 묻어 나오는 걸 막기 위해, 이 목록에 든
    # 토큰은 신뢰도가 낮으면(_JUNK_TOKEN_MAX_CONF 미만) 그 토큰만 따로 제거함.
    _JUNK_TOKENS = {"|", "¦", "︱", "ǀ", "‖", "`", "´", "_", "~"}
    _JUNK_TOKEN_MAX_CONF = 85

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
                bracket_only_re = re.compile(r'^\[[^\[\]:]*\]$')
                idx = 0
                while (idx < len(kept) - 1 and idx < 3
                       and bracket_only_re.match(kept[idx][0])):
                    idx += 1
                if idx < len(kept):
                    cand_word, cand_conf, cand_bbox = kept[idx]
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
                        if name:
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
# ------------------------------------------------------------------
# 마우스 사이드 버튼(M4/M5 등) 누르고 있는 동안 지정한 키 자동 반복 입력
# ------------------------------------------------------------------
class MouseButtonRepeaterThread(QThread):
    """마우스 버튼을 누르고 있는 동안 지정한 키를 반복 입력.
    AutoClickerThread와 마찬가지로 Windows에서는 하드웨어 스캔코드로 보내
    물리 키 입력과 동일하게 인식되도록 하고(WoW 타겟팅/스킬 등에 필요),
    안 되는 환경에서는 pynput으로 폴백한다."""
    error = Signal(str)

    def __init__(self, button, key: str, repeat_interval: float = 0.1, label: str = ""):
        super().__init__()
        self._running = True
        self._held = False
        self.button = button
        self.key = key
        self.repeat_interval = repeat_interval
        self.label = label or key
        self._listener = None

    def _on_click(self, x, y, button, pressed):
        if button == self.button:
            self._held = pressed

    def run(self):
        kb = None
        pynput_key = _resolve_autoclick_key(self.key)
        try:
            if not SCANCODE_INPUT_OK:
                kb = KeyboardController()
            self._listener = pynput_mouse.Listener(on_click=self._on_click)
            self._listener.start()
        except Exception as e:
            self.error.emit(f"{self.label} 자동 키 초기화 실패: {e}")
            return

        while self._running:
            if self._held:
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


class ClickThroughHotkeyThread(QThread):
    """Ctrl+Alt+L 전역 단축키로 클릭 통과 모드를 토글. 오버레이가 마우스 입력을
    통과시키는 중에도 이 단축키만으로 다시 꺼낼 수 있어야 하므로, 클릭 통과
    여부와 무관하게 앱 실행 중 항상 백그라운드에서 동작함."""
    toggle_requested = Signal()
    error = Signal(str)

    def __init__(self):
        super().__init__()
        self._hotkey = None

    def run(self):
        try:
            self._hotkey = pynput_keyboard.GlobalHotKeys({
                '<ctrl>+<alt>+l': self.toggle_requested.emit,
            })
            self._hotkey.start()
            self._hotkey.join()
        except Exception as e:
            self.error.emit(f"클릭 통과 단축키 초기화 실패: {e}")

    def stop(self):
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


class AutoClickerHotkeyThread(QThread):
    """지정한 전역 단축키(기본 Ctrl+5)로 자동 클릭(연타) 시작/중지를 토글.
    hotkey_str에 pynput 형식의 조합키 문자열(예: '<ctrl>+5', '<ctrl>+4')을 넘기면
    여러 개의 자동 클릭 슬롯을 서로 다른 단축키로 독립 운용할 수 있음."""
    toggle_requested = Signal()
    error = Signal(str)

    def __init__(self, hotkey_str: str = '<ctrl>+5'):
        super().__init__()
        self._hotkey = None
        self.hotkey_str = hotkey_str

    def run(self):
        try:
            self._hotkey = pynput_keyboard.GlobalHotKeys({
                self.hotkey_str: self.toggle_requested.emit,
            })
            self._hotkey.start()
            self._hotkey.join()
        except Exception as e:
            self.error.emit(f"자동 클릭 단축키 초기화 실패: {e}")

    def stop(self):
        if self._hotkey:
            self._hotkey.stop()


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
    for ch in text:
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
    "다른 사람의 말과는 절대 섞지 마.\n\n"
    "단, 입력이 사람이 실제로 한 회화 문장이 아니면 번역하지 말고 정확히 `[무시]` 네 글자만 "
    "출력해. 해당하는 경우: OCR 잡음이나 의미 없는 글자·기호·숫자 조합(예: `SRE AW HE AS`, "
    "`9430] CHA]... [452`), 애드온/시스템이 내는 코드나 수치, 이름이나 아이템 이름만 나열한 것, "
    "hi/hello/gg/bye/ty 같은 단순 인사·감탄·한 단어. 뜻이 통하는 문장일 때만 번역해."
)

GEMINI_MODEL = "gemini-2.5-flash-lite"  # 기본 모델. 메뉴 > 번역 설정 > Gemini 모델 변경 에서 바꿀 수 있음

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
    draft_ready = Signal(int, str, str, str, str, str, str)  # 임시(구글) 번역 - 나중에 result_ready로 교체됨
    reverse_ready = Signal(str, str, bool, str)  # ko_text, translated_text(실패시 빈 문자열), auto_sent, 채널 접두어
    engine_error = Signal(str)

    def __init__(self, max_workers: int = 4, gemini_api_key: str = "",
                 gemini_tier: str = "free", gemini_model: str = "",
                 tone: str = "game", glossary_text: str = "", neighbor_ctx: int = 3,
                 use_cache: bool = True, quick_draft_delay: float = 0.9):
        super().__init__()
        self.quick_draft_delay = quick_draft_delay   # Gemini가 이 시간(초) 안에 못 답하면 구글 임시번역을 먼저 표시 (0=끔)
        self._race_executor = ThreadPoolExecutor(max_workers=12)
        self.tone = tone if tone in ("game", "neutral") else "game"
        self.neighbor_ctx_n = max(0, min(5, int(neighbor_ctx)))
        self.use_cache = use_cache
        self._cache = OrderedDict()
        self._cache_lock = threading.Lock()
        self.cache_hits = 0
        self.CACHE_MAX = 3000
        self._recent_lines = deque(maxlen=12)   # (시각, 닉네임, 문장) - 채널 전체 최근 대화
        self._recent_lock = threading.Lock()
        self._glossary_pairs = []
        self._glossary_prompt = ""
        self.set_glossary(glossary_text)
        self.gemini_model = (gemini_model or "").strip() or GEMINI_MODEL
        self.gemini_tier = "free"
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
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

    def set_gemini_tier(self, tier: str):
        """free: 무료 키 한도에 맞춰 천천히(버스트 5, 초당 0.5건).
        paid: 유료 결제 키라 한도 여유가 커서 거의 대기 없이(버스트 20, 초당 5건)."""
        self.gemini_tier = "paid" if tier == "paid" else "free"
        if self.gemini_tier == "paid":
            self._gemini_bucket = TokenBucket(capacity=20, refill_rate=5.0)
        else:
            self._gemini_bucket = TokenBucket(capacity=5, refill_rate=0.5)
        self._gemini_cooldown_until = 0.0

    # ---- 용어집 / 톤 / 캐시 / 주변 대화 ----
    NEIGHBOR_CTX_TTL = 60.0
    NEIGHBOR_CTX_CHARS = 100

    def set_glossary(self, text: str):
        self._glossary_pairs = parse_glossary(text)
        if self._glossary_pairs:
            lines = "\n".join(f"{k} = {v}" for k, v in self._glossary_pairs[:300])
            self._glossary_prompt = (
                "\n\n[사용자 용어집] 아래 표기가 문장에 나오면 반드시 이 뜻으로 번역해 "
                "(대소문자 무시):\n" + lines)
        else:
            self._glossary_prompt = ""
        self.clear_cache()

    def set_tone(self, tone: str):
        self.tone = tone if tone in ("game", "neutral") else "game"
        self.clear_cache()

    def clear_cache(self):
        with self._cache_lock:
            self._cache.clear()

    def cache_stats(self):
        with self._cache_lock:
            return self.cache_hits, len(self._cache)

    def _sys_prompt(self, batch: bool) -> str:
        base = GEMINI_BATCH_SYSTEM_PROMPT if batch else GEMINI_SYSTEM_PROMPT
        extra = ""
        if self.tone == "neutral":
            extra += ("\n\n[말투 지정] 게이머 은어·반말체 대신 담백하고 중립적인 표준 한국어(해요체)로 번역해. "
                      "과한 구어체/유행어는 쓰지 마.")
        extra += ("\n\n입력 문장 뒤에 `<<주변대화: 닉네임: 말 / ...>>`가 붙어 있으면 같은 채팅창에서 "
                  "방금 오간 다른 사람들의 말이야. 짧은 대답(예: ya, no thx)의 뜻을 파악하는 문맥으로만 쓰고 "
                  "절대 번역해서 출력하지 마.")
        return base + self._glossary_prompt + extra

    def _glossary_lookup(self, msg: str):
        key = norm_for_cache(msg)
        for k, v in self._glossary_pairs:
            if norm_for_cache(k) == key:
                return v
        return None

    def _cache_key(self, msg: str, nctx):
        norm = norm_for_cache(msg)
        sig = ""
        if nctx and len(norm.split()) <= 3:
            sig = "|".join(norm_for_cache(c) for c in nctx[-2:])   # 짧은 답변은 앞뒤 대화에 따라 뜻이 달라짐
        return (self.tone, norm, sig)

    def _cache_get(self, key):
        if not self.use_cache:
            return None
        with self._cache_lock:
            v = self._cache.get(key)
            if v is not None:
                self._cache.move_to_end(key)
                self.cache_hits += 1
            return v

    def _cache_put(self, key, value):
        if not self.use_cache:
            return
        with self._cache_lock:
            self._cache[key] = value
            self._cache.move_to_end(key)
            while len(self._cache) > self.CACHE_MAX:
                self._cache.popitem(last=False)

    def _take_neighbor_context(self, sender: str, msg: str):
        """같은 채팅창에서 최근 60초 안에 오간 '다른 사람'의 말 N개를 돌려주고 이번 줄을 기록."""
        now = time.monotonic()
        me = (sender or "").strip().lower()
        with self._recent_lock:
            ctx = [f"{s}: {m}"[: self.NEIGHBOR_CTX_CHARS]
                   for t, s, m in self._recent_lines
                   if now - t <= self.NEIGHBOR_CTX_TTL and (s or "").strip().lower() != me]
            self._recent_lines.append((now, sender, msg))
        n = self.neighbor_ctx_n
        return ctx[-n:] if n > 0 else []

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
        nctx = self._take_neighbor_context(sender, msg)
        self._executor.submit(self._translate_job, msg_id, channel, sender, msg, ctx, nctx)

    def submit_reverse(self, ko_text: str, target_code: str, target_name: str, prefix: str = ""):
        if self._stopped:
            return
        self._executor.submit(self._reverse_job, ko_text, target_code, target_name, prefix)

    # ---- 폴백: Gemini가 한도/오류로 못 쓸 때만 쓰는 구글 → 마이메모리 ----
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

    def _google_throttle_wait(self):
        """레이드처럼 채팅이 몰릴 때는 버스트로 빠르게 통과시키고, 그 이후엔
        완만하게 속도를 늦추는 토큰버킷 방식."""
        self._google_bucket.wait_for_token()

    def _translate_google(self, msg: str, _attempt: int = 0):
        if GoogleTranslator is None:
            return None
        now0 = time.monotonic()
        if now0 < self._google_circuit_open_until:
            return None  # 최근에 계속 막혀서 쿨다운 중 - 바로 포기하고 다음 엔진으로
        self._google_throttle_wait()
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

    def _gemini_throttle_wait(self):
        """레이드처럼 채팅이 몰릴 때는 버스트로 빠르게 통과시키고, 그 이후엔
        완만하게 속도를 늦추는 토큰버킷 방식."""
        self._gemini_bucket.wait_for_token()

    def _translate_gemini(self, msg: str, _retry: bool = True, system_prompt: str = None,
                           _rate_limit_attempt: int = 0, _skip_throttle: bool = False):
        if not self.gemini_api_key:
            self.engine_error.emit("Gemini 키가 설정 안 됨")
            return None
        if time.monotonic() < self._gemini_cooldown_until:
            return None  # 한도 초과 쿨다운 중 - 바로 폴백으로
        if not _skip_throttle:
            self._gemini_throttle_wait()
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent",
                params={"key": self.gemini_api_key},
                json={
                    "system_instruction": {"parts": [{"text": system_prompt or self._sys_prompt(False)}]},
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

    def _gemini_batched(self, msg: str, ctx=None, nctx=None):
        """메시지를 일괄 큐에 넣고 결과를 기다림. 동시에 몰린 메시지들은 한
        번의 API 요청으로 같이 번역됨. 실패하면 None(→ 기존 폴백 체인)."""
        if not self.gemini_api_key:
            self.engine_error.emit("Gemini 키가 설정 안 됨")
            return None
        if time.monotonic() < self._gemini_cooldown_until:
            return None  # 쿨다운 중이면 큐에 넣지 않고 즉시 폴백
        self._ensure_gem_batcher()
        fut = Future()
        text = msg
        if ctx:
            # 같은 닉네임의 앞선 말은 문맥 참고용으로만 붙임 (번역 대상은 msg 하나)
            prev = " / ".join(c.replace("\n", " ")[: self.SENDER_CTX_CHARS] for c in ctx)
            text = f"{msg} <<앞선말: {prev}>>"
        if nctx:
            near = " / ".join(c.replace("\n", " ") for c in nctx)
            text = f"{text} <<주변대화: {near}>>"
        self._gem_batch_queue.put((text, fut))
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
                time.sleep(0.04)  # 거의 동시에 도착한 메시지들을 같이 담기 위한 짧은 대기 (지연을 줄이려고 0.12→0.04)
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
                    numbered, system_prompt=self._sys_prompt(True), _skip_throttle=True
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

    def _race_translate(self, msg_id, channel, sender, msg, ctx, nctx, lang_code_raw, lang_name, lang_code):
        """Gemini(고품질)를 기본으로 쓰되, quick_draft_delay 초 안에 답이 없으면 구글 번역을 먼저 화면에
        임시 표시(draft_ready)하고, Gemini 답이 오면 그걸로 교체한다. Gemini가 실패하면 임시 번역이 최종이 된다."""
        import concurrent.futures as _cf
        delay = self.quick_draft_delay
        if delay <= 0 or not self.gemini_api_key:
            return (self._gemini_batched(msg, ctx, nctx) or self._translate_google(msg)
                    or self._translate_mymemory(msg, lang_code_raw))
        fut = self._race_executor.submit(self._gemini_batched, msg, ctx, nctx)
        try:
            res = fut.result(timeout=delay)
            return res or self._translate_google(msg) or self._translate_mymemory(msg, lang_code_raw)
        except _cf.TimeoutError:
            pass
        draft = self._translate_google(msg) or self._translate_mymemory(msg, lang_code_raw)
        if draft and not is_ignore_marker(draft) and not self._stopped:
            self.draft_ready.emit(msg_id, channel, sender, msg, draft, lang_name, lang_code)
        try:
            res = fut.result(timeout=27)
        except Exception:
            res = None
        return res or draft

    def _translate_job(self, msg_id, channel, sender, msg, ctx=None, nctx=None):
        translated = msg
        lang_name = ""
        lang_code = ""
        try:
            if not is_korean(msg):
                lang_code_raw, lang_name = detect_lang_code_and_name(msg)
                lang_code = lang_code_raw or ""
                gl = self._glossary_lookup(msg)
                slang = None if gl else local_slang_translate(msg)
                if gl:
                    translated = gl  # 사용자 용어집과 문장이 통째로 일치 -> API 호출 없이 즉시
                elif slang:
                    translated = slang  # API 호출 없이 즉시 번역
                else:
                    ckey = self._cache_key(msg, nctx)
                    cached = self._cache_get(ckey)
                    if cached is not None:
                        translated = cached   # 같은 문장(도배 등)은 API 재호출 없이 재사용
                    else:
                        result = self._race_translate(msg_id, channel, sender, msg, ctx, nctx,
                                                      lang_code_raw, lang_name, lang_code)
                        if not result:
                            translated = TRANSLATE_FAILED   # 번역 못 함 -> 원문(잡음일 수 있음)도 안 보여줌
                        elif is_ignore_marker(result):
                            translated = TRANSLATE_IGNORE   # 회화가 아님
                            self._cache_put(ckey, translated)
                        else:
                            translated = result
                            self._cache_put(ckey, translated)
        except Exception:
            translated = TRANSLATE_FAILED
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
                self._google_throttle_wait()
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
        self._race_executor.shutdown(wait=False, cancel_futures=True)


# ------------------------------------------------------------------
# 통합 오버레이 위젯
# ------------------------------------------------------------------
# ==================================================================
# 백그라운드 작업 / 전처리 프로필 대화상자 / 버전 관리 대화상자
# ==================================================================
class FuncWorker(QThread):
    """함수를 별도 스레드에서 실행하고 (결과, 오류문자열)을 done 시그널로 돌려줌."""
    done = Signal(object, str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            self.done.emit(self._fn(), "")
        except Exception as e:
            self.done.emit(None, str(e) or e.__class__.__name__)


_LIVE_WORKERS = []


def start_worker(fn, slot):
    """대화상자가 먼저 닫혀도 스레드가 같이 파괴되지 않도록, 전역 목록에 붙들어 두고 끝나면 정리."""
    w = FuncWorker(fn)
    _LIVE_WORKERS.append(w)

    def _safe(res, err, slot=slot):
        try:
            slot(res, err)
        except RuntimeError:
            pass   # 결과가 도착하기 전에 창이 닫힌 경우
    w.done.connect(_safe)
    w.finished.connect(lambda w=w: _LIVE_WORKERS.remove(w) if w in _LIVE_WORKERS else None)
    w.start()
    return w


def region_profile(r: dict):
    return (float(r.get("scale", 2.0) or 2.0), str(r.get("mode", "default") or "default"),
            bool(r.get("invert", False)))


def _pil_to_qpixmap(img, max_w=420, max_h=260):
    rgb = img.convert("RGB")
    w, h = rgb.size
    qimg = QImage(rgb.tobytes("raw", "RGB"), w, h, 3 * w, QImage.Format_RGB888).copy()
    pm = QPixmap.fromImage(qimg)
    if pm.width() > max_w or pm.height() > max_h:
        pm = pm.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pm


class RegionProfileDialog(QDialog):
    """영역별 OCR 전처리 프로필(확대 배율/이진화/반전) 설정 + 자동 배율 찾기 + 전처리/인식 결과 미리보기."""
    AUTO_SCALES = [1.5, 2.0, 2.5, 3.0, 4.0]

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("영역별 OCR 전처리 / 미리보기")
        self._workers = []
        self._loading = False
        lay = QVBoxLayout(self)

        row = QHBoxLayout()
        row.addWidget(QLabel("영역:"))
        self.region_combo = QComboBox()
        for i, r in enumerate(owner.regions):
            self.region_combo.addItem(f"{i + 1}번 ({r['width']}x{r['height']} @ {r['left']},{r['top']})")
        self.region_combo.currentIndexChanged.connect(self._load_profile)
        row.addWidget(self.region_combo, 1)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("확대 배율:"))
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(1.0, 5.0)
        self.scale_spin.setSingleStep(0.25)
        self.scale_spin.setDecimals(2)
        row.addWidget(self.scale_spin)
        row.addWidget(QLabel("방식:"))
        self.mode_combo = QComboBox()
        for code, label in OCR_MODES:
            if code == "adaptive" and not CV2_OK:
                label += " (opencv 미설치)"
            self.mode_combo.addItem(label, code)
        row.addWidget(self.mode_combo, 1)
        self.invert_check = QCheckBox("색 반전")
        row.addWidget(self.invert_check)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.preview_btn = QPushButton("미리보기 갱신")
        self.preview_btn.clicked.connect(self._do_preview)
        self.auto_btn = QPushButton("자동 배율 찾기")
        self.auto_btn.clicked.connect(self._do_auto_scale)
        row.addWidget(self.preview_btn)
        row.addWidget(self.auto_btn)
        lay.addLayout(row)

        self.image_label = QLabel("(미리보기 갱신을 누르면 해당 영역을 캡처해서 전처리 결과를 보여줍니다)")
        self.image_label.setMinimumSize(420, 120)
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("background:#222;color:#aaa;border:1px solid #555;")
        lay.addWidget(self.image_label)
        self.text_edit = QPlainTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setMinimumHeight(110)
        self.text_edit.setPlaceholderText("OCR 인식 결과 텍스트")
        lay.addWidget(self.text_edit)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        lay.addWidget(self.status_label)

        row = QHBoxLayout()
        apply_btn = QPushButton("이 영역에 적용(저장)")
        apply_btn.clicked.connect(self._apply)
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)
        row.addStretch(1)
        row.addWidget(apply_btn)
        row.addWidget(close_btn)
        lay.addLayout(row)
        self.resize(520, 560)
        self._load_profile()

    def _idx(self):
        return self.region_combo.currentIndex()

    def _load_profile(self, *_):
        i = self._idx()
        if not (0 <= i < len(self.owner.regions)):
            return
        scale, mode, invert = region_profile(self.owner.regions[i])
        self.scale_spin.setValue(scale)
        j = self.mode_combo.findData(mode)
        self.mode_combo.setCurrentIndex(j if j >= 0 else 0)
        self.invert_check.setChecked(invert)

    def _current_profile(self):
        return (self.scale_spin.value(), self.mode_combo.currentData(), self.invert_check.isChecked())

    def _geom(self):
        r = self.owner.regions[self._idx()]
        return {k: int(r[k]) for k in ("left", "top", "width", "height")}

    def _grab(self):
        """대화상자가 캡처 영역을 가리지 않도록 잠깐 숨기고 한 장 캡처."""
        self.hide()
        QApplication.processEvents()
        time.sleep(0.2)
        try:
            with mss.mss() as sct:
                shot = sct.grab(self._geom())
                return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        finally:
            self.show()
            self.raise_()

    def _lang_string(self):
        t = OcrCaptureThread(self._geom(), tesseract_cmd=self.owner.tesseract_cmd,
                             ocr_langs=self.owner.ocr_langs)
        return t._resolve_lang_string()

    def _busy(self, busy: bool, msg: str = ""):
        self.preview_btn.setEnabled(not busy)
        self.auto_btn.setEnabled(not busy)
        if msg:
            self.status_label.setText(msg)

    def _start_worker(self, fn, slot):
        start_worker(fn, slot)

    def _do_preview(self):
        if not self.owner.regions or not OCR_LIBS_OK:
            return
        try:
            img = self._grab()
            lang = self._lang_string()
        except Exception as e:
            self.status_label.setText(f"캡처 실패: {e}")
            return
        scale, mode, invert = self._current_profile()
        use_cv2 = self.owner.use_cv2_threshold

        def work():
            _, proc = preprocess_for_ocr(img, scale, mode, invert, use_cv2)
            t0 = time.time()
            data = pytesseract.image_to_data(proc, lang=lang, config='--psm 6',
                                             output_type=pytesseract.Output.DICT)
            lines = {}
            for k, wd in enumerate(data["text"]):
                if not wd.strip():
                    continue
                key = (data["block_num"][k], data["par_num"][k], data["line_num"][k])
                try:
                    cf = float(data["conf"][k])
                except (TypeError, ValueError):
                    cf = -1
                lines.setdefault(key, []).append((wd, cf))
            out, confs = [], []
            for key in sorted(lines):
                ws = lines[key]
                cs = [c for _, c in ws if c >= 0]
                avg = sum(cs) / len(cs) if cs else 0
                confs += cs
                out.append(f"[{avg:3.0f}] " + " ".join(w for w, _ in ws))
            avg_all = sum(confs) / len(confs) if confs else 0
            return proc, "\n".join(out), avg_all, time.time() - t0

        self._busy(True, "OCR 실행 중...")
        self._start_worker(work, self._on_preview)

    def _on_preview(self, res, err):
        self._busy(False)
        if err or res is None:
            self.status_label.setText(f"미리보기 실패: {err}")
            return
        proc, text, avg, secs = res
        self.image_label.setPixmap(_pil_to_qpixmap(proc))
        self.text_edit.setPlainText(text or "(인식된 글자 없음)")
        self.status_label.setText(f"평균 신뢰도 {avg:.0f} / 소요 {secs:.2f}초   (줄 앞 [숫자]는 그 줄의 평균 신뢰도, 60 미만 줄은 실제로 버려짐)")

    def _do_auto_scale(self):
        if not self.owner.regions or not OCR_LIBS_OK:
            return
        try:
            img = self._grab()
            lang = self._lang_string()
        except Exception as e:
            self.status_label.setText(f"캡처 실패: {e}")
            return
        _, mode, invert = self._current_profile()
        use_cv2 = self.owner.use_cv2_threshold
        scales = self.AUTO_SCALES

        def work():
            results = []
            for sc in scales:
                _, proc = preprocess_for_ocr(img, sc, mode, invert, use_cv2)
                data = pytesseract.image_to_data(proc, lang=lang, config='--psm 6',
                                                 output_type=pytesseract.Output.DICT)
                score, words = 0.0, 0
                for wd, cf in zip(data["text"], data["conf"]):
                    wd = wd.strip()
                    try:
                        cf = float(cf)
                    except (TypeError, ValueError):
                        continue
                    if len(wd) >= 2 and cf >= 50:
                        score += cf / 100.0   # 잘 읽은 단어가 많을수록 높은 점수
                        words += 1
                results.append((sc, score, words))
            return results

        self._busy(True, "배율 " + ", ".join(str(s) for s in scales) + " 시험 중... (몇 초 걸려요)")
        self._start_worker(work, self._on_auto_scale)

    def _on_auto_scale(self, res, err):
        self._busy(False)
        if err or not res:
            self.status_label.setText(f"자동 배율 실패: {err}")
            return
        best = max(res, key=lambda t: (t[1], -t[0]))
        if best[2] == 0:
            self.status_label.setText("어떤 배율에서도 글자를 못 읽었어요. 채팅창에 글이 보이는 상태에서 다시 시도하세요.")
            return
        self.scale_spin.setValue(best[0])
        detail = " / ".join(f"{s}x:{sc:.1f}({w}단어)" for s, sc, w in res)
        self.status_label.setText(f"추천 배율 {best[0]}x 로 설정했어요 → [미리보기 갱신]으로 확인 후 [적용]. 점수: {detail}")

    def _apply(self):
        i = self._idx()
        if not (0 <= i < len(self.owner.regions)):
            return
        scale, mode, invert = self._current_profile()
        r = self.owner.regions[i]
        r["scale"], r["mode"], r["invert"] = round(scale, 2), mode, invert
        self.owner._save_regions()
        if self.owner.watching:
            self.owner._stop_watch()
            self.owner._start_watch()
        self.status_label.setText(f"{i + 1}번 영역 프로필 저장됨 (배율 {scale}x / {mode} / 반전 {'O' if invert else 'X'})")


class VersionManagerDialog(QDialog):
    """업데이트 확인 + 보관된 버전(로컬 versions/ 폴더, GitHub versions/ 폴더)으로 되돌리기."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self._workers = []
        self._remote = []   # [(ver, name, url)]
        self.setWindowTitle("버전 관리 / 되돌리기")
        lay = QVBoxLayout(self)
        self.cur_label = QLabel(f"현재 버전: v{APP_VERSION}")
        lay.addWidget(self.cur_label)
        lay.addWidget(QLabel("전환할 버전을 고르세요 (전환 직전의 현재 버전은 versions/ 폴더에 자동 백업됩니다):"))
        self.list_widget = QListWidget()
        lay.addWidget(self.list_widget, 1)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        lay.addWidget(self.status_label)
        row = QHBoxLayout()
        self.refresh_btn = QPushButton("GitHub 목록 새로고침")
        self.refresh_btn.clicked.connect(self._refresh_remote)
        self.switch_btn = QPushButton("선택한 버전으로 전환")
        self.switch_btn.clicked.connect(self._switch)
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)
        row.addWidget(self.refresh_btn)
        row.addStretch(1)
        row.addWidget(self.switch_btn)
        row.addWidget(close_btn)
        lay.addLayout(row)
        self.resize(480, 420)
        self._populate()
        self._refresh_remote()

    def _populate(self):
        self.list_widget.clear()
        it = QListWidgetItem("★ GitHub 최신 (main)")
        it.setData(Qt.UserRole, ("remote", "최신", GITHUB_RAW_URL))
        self.list_widget.addItem(it)
        for ver, name, url in self._remote:
            it = QListWidgetItem(f"[GitHub] v{ver}")
            it.setData(Qt.UserRole, ("remote", ver, url))
            self.list_widget.addItem(it)
        for ver, path, mtime in list_local_versions():
            tag = os.path.basename(path)[len("wow_chat_translator_ocr_v" + ver):-4].lstrip("_")
            label = f"[로컬] v{ver}" + (f" ({tag})" if tag else "") + "  " + time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, ("local", ver, path))
            self.list_widget.addItem(it)

    def _start_worker(self, fn, slot):
        start_worker(fn, slot)

    def _refresh_remote(self):
        self.status_label.setText("GitHub 버전 목록 확인 중...")

        def work():
            r = requests.get(GITHUB_VERSIONS_API, timeout=15,
                             headers={"User-Agent": "wow-chat-translator-updater"})
            if r.status_code == 404:
                return []   # versions/ 폴더가 아직 저장소에 없음
            r.raise_for_status()
            out = []
            for f in r.json():
                m = VERSION_FILE_RE.match(f.get("name", ""))
                if m and f.get("download_url"):
                    out.append((m.group(1), f["name"], f["download_url"]))
            out.sort(key=lambda t: parse_version(t[0]), reverse=True)
            return out

        self._start_worker(work, self._on_remote)

    def _on_remote(self, res, err):
        if err:
            self.status_label.setText(f"GitHub 목록을 못 가져왔어요 (로컬 목록만 표시): {err[:80]}")
            return
        self._remote = res or []
        self._populate()
        self.status_label.setText(f"GitHub 보관 버전 {len(self._remote)}개 + 최신(main). 로컬 보관 버전은 아래에 표시됩니다.")

    def _switch(self):
        it = self.list_widget.currentItem()
        if not it:
            return
        kind, ver, ref = it.data(Qt.UserRole)
        ans = QMessageBox.question(
            self, "버전 전환",
            f"v{APP_VERSION} → {'GitHub 최신' if ver == '최신' else 'v' + ver} 로 전환합니다.\n"
            f"현재 버전은 versions/ 폴더에 자동 백업됩니다. 계속할까요?")
        if ans != QMessageBox.Yes:
            return
        self.switch_btn.setEnabled(False)
        self.status_label.setText("파일을 가져오는 중...")

        def work():
            if kind == "local":
                with open(ref, "r", encoding="utf-8") as f:
                    return f.read()
            return fetch_text(ref)

        def done(src, err):
            self.switch_btn.setEnabled(True)
            if err or src is None:
                self.status_label.setText(f"가져오기 실패: {err}")
                return
            try:
                known = "" if ver == "최신" else ver
                new_ver = install_source_over_self(src, backup_tag="before-switch",
                                                   require_version=(ver == "최신"), known_version=known)
            except Exception as e:
                self.status_label.setText(f"전환 실패(현재 파일은 그대로): {e}")
                return
            self.owner._ask_restart(f"v{new_ver} 로 전환했습니다.")
            self._populate()

        self._start_worker(work, done)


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
        doc = self._build_doc(text, option.font, width, QColor("#ffffff"))
        h = int(doc.size().height()) + 8  # 상하 여백
        return QSize(width, max(h, option.fontMetrics.height() + 8))


class ChatOverlayWidget(QWidget):
    MAX_SEEN = 400

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"WoW 채팅 번역 (OCR) v{APP_VERSION}")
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
        self.gemini_tier = self.settings.value("gemini_tier", "free", str)  # free / paid
        if self.gemini_tier not in ("free", "paid"):
            self.gemini_tier = "free"
        self.gemini_model = self.settings.value("gemini_model", GEMINI_MODEL, str) or GEMINI_MODEL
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

        # 화면 표시(외형) 설정: 글자 크기 / 배경 투명도 / 색상 테마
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
        self.overlay_theme = self.settings.value("overlay_theme", "dark_purple", str)
        if self.overlay_theme not in OVERLAY_THEMES:
            self.overlay_theme = "dark_purple"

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

        self.m4_repeater_thread = None
        self.m4_repeater_enabled = self.settings.value("m4_repeater_enabled", False, bool)
        self.m5_repeater_thread = None
        self.m5_repeater_enabled = self.settings.value("m5_repeater_enabled", False, bool)
        self.click_through_enabled = False  # 재시작마다 항상 꺼진 상태로 시작 (락아웃 방지)
        self.last_foreign_lang_code = None
        self._last_engine_error = ""
        self.last_foreign_lang_name = ""
        self.hide_korean_chat = self.settings.value("hide_korean_chat", True, bool)
        self.min_words_filter_enabled = self.settings.value("min_words_filter_enabled", True, bool)
        self.ocr_min_msg_conf = int(self.settings.value("ocr_min_msg_conf", 65))
        self.hotkey_thread = None

        self.auto_clicker_thread = None
        self.auto_clicker_enabled = False  # 재시작마다 항상 꺼진 상태로 시작 (오작동 방지)
        self.auto_clicker_key = self.settings.value("auto_clicker_key", "h", str)
        self.auto_clicker_speed = float(self.settings.value("auto_clicker_speed", 10.0))
        self.auto_clicker_hotkey_thread = None

        self.auto_clicker2_thread = None
        self.auto_clicker2_enabled = False  # 재시작마다 항상 꺼진 상태로 시작 (오작동 방지)
        self.auto_clicker2_key = self.settings.value("auto_clicker2_key", self.auto_clicker_key, str)
        self.auto_clicker2_speed = float(self.settings.value("auto_clicker2_speed", 10.0))
        self.auto_clicker2_hotkey_thread = None

        # 연타1/연타2 공통: 지정한 창(기본 WoW)이 포커스일 때만 실제로 키 전송
        val = self.settings.value("autoclick_focus_only", True)
        self.autoclick_focus_only = str(val).lower() not in ("false", "0", "")
        self.autoclick_focus_keywords_str = self.settings.value(
            "autoclick_focus_keywords", "World of Warcraft;Warcraft", str
        )
        # 백그라운드 전송: 와우가 포커스가 아니어도(다른 모니터에서 작업 중이어도) 와우 창에만 키 전송
        self.autoclick_background = self.settings.value("autoclick_background", False, bool)

        # ---- v3.1 신규 설정 ----
        self.translate_tone = self.settings.value("translate_tone", "game", str)
        self.neighbor_ctx_n = int(self.settings.value("neighbor_ctx_n", 3))
        self.cache_enabled = self.settings.value("cache_enabled", True, bool)
        self.spam_merge_enabled = self.settings.value("spam_merge_enabled", True, bool)
        self.nick_correct_enabled = self.settings.value("nick_correct_enabled", True, bool)
        self.auto_update_check = self.settings.value("auto_update_check", True, bool)
        self.show_original_first = self.settings.value("show_original_first", True, bool)
        self.quick_draft_enabled = self.settings.value("quick_draft_enabled", True, bool)
        self._msg_t0 = {}
        self.nick_corrector = NicknameCorrector()
        self.nick_corrector.seed(list(self.sender_class_map.keys()))
        self._spam_map = {}        # (닉네임, 정규화 문장) -> {"item","count","ts","text"}
        self._spam_msg_key = {}    # msg_id -> 위 key
        self._skip_geometry_save = False
        self._update_workers = []

        self._build_ui()
        self._restore_geometry()
        self._refresh_region_borders()

        if not OCR_LIBS_OK:
            self.hint_label.setText(f"OCR 라이브러리 로드 실패: {OCR_IMPORT_ERROR}")

        if self.m4_repeater_enabled and PYNPUT_OK:
            self._start_m4_repeater()

        if self.m5_repeater_enabled and PYNPUT_OK:
            self._start_m5_repeater()

        if PYNPUT_OK:
            self.hotkey_thread = ClickThroughHotkeyThread()
            self.hotkey_thread.toggle_requested.connect(self._toggle_click_through)
            self.hotkey_thread.error.connect(lambda e: self.hint_label.setText(e))
            self.hotkey_thread.start()

            self.auto_clicker_hotkey_thread = AutoClickerHotkeyThread('<ctrl>+5')
            self.auto_clicker_hotkey_thread.toggle_requested.connect(self._toggle_auto_clicker)
            self.auto_clicker_hotkey_thread.error.connect(lambda e: self.hint_label.setText(e))
            self.auto_clicker_hotkey_thread.start()

            self.auto_clicker2_hotkey_thread = AutoClickerHotkeyThread('<ctrl>+4')
            self.auto_clicker2_hotkey_thread.toggle_requested.connect(self._toggle_auto_clicker2)
            self.auto_clicker2_hotkey_thread.error.connect(lambda e: self.hint_label.setText(e))
            self.auto_clicker2_hotkey_thread.start()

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
                reg = {"left": int(x), "top": int(y), "width": int(w), "height": int(h)}
                try:
                    reg["scale"] = float(self.settings.value(f"region_{i}_scale", 2.0))
                except (TypeError, ValueError):
                    reg["scale"] = 2.0
                reg["mode"] = str(self.settings.value(f"region_{i}_mode", "default"))
                inv = self.settings.value(f"region_{i}_invert", False)
                reg["invert"] = str(inv).lower() in ("true", "1")
                regions.append(reg)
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
            self.settings.setValue(f"region_{i}_scale", r.get("scale", 2.0))
            self.settings.setValue(f"region_{i}_mode", r.get("mode", "default"))
            self.settings.setValue(f"region_{i}_invert", bool(r.get("invert", False)))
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
            widget.show()
            self.region_border_widgets.append(widget)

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

        self.autoclick_dot = QLabel("연타1 ●")
        self.autoclick_dot.setStyleSheet("color: #888; font-size: 12px;")
        self.autoclick_dot.setToolTip("자동 클릭(연타1): 꺼짐 (Ctrl+5로 시작)")
        bar_layout.addWidget(self.autoclick_dot)

        self.autoclick2_dot = QLabel("연타2 ●")
        self.autoclick2_dot.setStyleSheet("color: #888; font-size: 12px;")
        self.autoclick2_dot.setToolTip("자동 클릭(연타2): 꺼짐 (Ctrl+4로 시작)")
        bar_layout.addWidget(self.autoclick2_dot)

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
        """글자 크기 / 배경 투명도 / 색상 테마를 현재 설정값대로 위젯에 반영."""
        theme = OVERLAY_THEMES.get(self.overlay_theme, OVERLAY_THEMES["dark_purple"])
        bar_r, bar_g, bar_b = theme["bar"]
        list_r, list_g, list_b = theme["list"]
        text_color = theme["text"]
        alpha = max(0, min(255, round(self.overlay_bg_opacity / 100 * 255)))
        bar_alpha = min(255, alpha + 10)

        self.bar_widget.setStyleSheet(
            f"background-color: rgba({bar_r},{bar_g},{bar_b},{bar_alpha}); border-radius: 6px;"
        )
        self.title_label.setStyleSheet(f"color: {text_color}; font-weight: bold; font-size: 12px;")

        hint_color = "#555555" if self.overlay_theme == "light" else "#999999"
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
        border_color = "#aaaaaa" if self.overlay_theme == "light" else "#555555"
        self.reply_input.setStyleSheet(
            f"QLineEdit {{ background-color: rgba({min(255,list_r+15)},{min(255,list_g+15)},"
            f"{min(255,list_b+15)},{input_alpha}); color: {text_color}; "
            f"border: 1px solid {border_color}; border-radius: 4px; padding: 3px 6px; font-size: 12px; }}"
        )

    def _choose_font_size(self):
        val, ok = QInputDialog.getInt(
            self, "글자 크기 설정", "채팅 목록 글자 크기 (10~24px)",
            self.overlay_font_size, 10, 24, 1,
        )
        if not ok:
            return
        self.overlay_font_size = val
        self.settings.setValue("overlay_font_size", val)
        self._apply_appearance()

    def _choose_font_family(self):
        current = QFont(self.overlay_font_family or QFont().family(), self.overlay_font_size)
        font, ok = QFontDialog.getFont(current, self, "글꼴 선택")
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
        path, _ = QFileDialog.getOpenFileName(
            self, "TTF/OTF 글꼴 파일 선택", "",
            "글꼴 파일 (*.ttf *.otf *.ttc);;모든 파일 (*)",
        )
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

    def _choose_bg_opacity(self):
        val, ok = QInputDialog.getInt(
            self, "배경 투명도 설정", "배경 불투명도 % (0=완전 투명, 100=완전 불투명)",
            self.overlay_bg_opacity, 0, 100, 1,
        )
        if not ok:
            return
        self.overlay_bg_opacity = val
        self.settings.setValue("overlay_bg_opacity", val)
        self._apply_appearance()

    def _set_theme(self, theme_key: str):
        self.overlay_theme = theme_key
        self.settings.setValue("overlay_theme", theme_key)
        self._apply_appearance()

    def _toggle_custom_text_color(self):
        self.custom_text_color_enabled = not self.custom_text_color_enabled
        self.settings.setValue("custom_text_color_enabled", self.custom_text_color_enabled)
        self.list_widget.viewport().update()

    def _choose_text_color(self):
        color = QColorDialog.getColor(QColor(self.custom_text_color), self, "글자 색상 선택")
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
        color = QColorDialog.getColor(QColor(self.text_outline_color), self, "외곽선 색상 선택")
        if not color.isValid():
            return
        self.text_outline_color = color.name()
        self.settings.setValue("text_outline_color", self.text_outline_color)
        self.text_outline_enabled = True
        self.settings.setValue("text_outline_enabled", True)
        self.list_widget.viewport().update()

    def _choose_outline_width(self):
        val, ok = QInputDialog.getInt(
            self, "외곽선 두께 설정", "외곽선 두께 (1~5px)",
            self.text_outline_width, 1, 5, 1,
        )
        if not ok:
            return
        self.text_outline_width = val
        self.settings.setValue("text_outline_width", val)
        self.list_widget.viewport().update()

    def _choose_line_spacing(self):
        val, ok = QInputDialog.getInt(
            self, "줄 간격 설정", "줄 간격 (50~200%, 100=기본)",
            self.line_spacing_percent, 50, 200, 5,
        )
        if not ok:
            return
        self.line_spacing_percent = val
        self.settings.setValue("line_spacing_percent", val)
        # 줄 간격이 바뀌면 항목 높이(sizeHint)도 다시 계산해야 함
        self.list_widget.doItemsLayout()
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
        text, ok = QInputDialog.getMultiLineText(
            self, "발신자 직업 색상 설정",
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
        val, ok = QInputDialog.getInt(
            self, "OCR 최소 신뢰도", "메시지 글자 인식 신뢰도 최소값 (30~95)\n"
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

        profile_action = QAction("영역별 OCR 전처리 / 미리보기 / 자동 배율...", self)
        profile_action.setEnabled(bool(self.regions) and OCR_LIBS_OK)
        profile_action.triggered.connect(self._open_region_profile)
        region_menu.addAction(profile_action)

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
        for _tier, _label in (("free", "무료 키 (천천히, 한도 보호)"),
                              ("paid", "유료 키 (빠르게, 대기 최소)")):
            _a = QAction(_label, self)
            _a.setCheckable(True)
            _a.setChecked(self.gemini_tier == _tier)
            _a.triggered.connect(lambda checked=False, t=_tier: self._set_gemini_tier(t))
            tier_group.addAction(_a)
            tier_menu.addAction(_a)

        model_action = QAction(f"Gemini 모델 변경... (현재: {self.gemini_model})", self)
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

        translate_menu.addSeparator()

        tone_menu = translate_menu.addMenu("번역 톤")
        tone_group = QActionGroup(self)
        for key, label in (("game", "게임체 (반말/은어, 기본)"), ("neutral", "중립 (해요체)")):
            a = QAction(label, self)
            a.setCheckable(True)
            a.setChecked(self.translate_tone == key)
            a.triggered.connect(lambda _=False, k=key: self._set_tone(k))
            tone_group.addAction(a)
            tone_menu.addAction(a)

        glossary_action = QAction("용어집 편집... (약어=뜻)", self)
        glossary_action.triggered.connect(self._edit_glossary)
        translate_menu.addAction(glossary_action)

        nctx_action = QAction(f"주변 대화 문맥 개수... (현재 {self.neighbor_ctx_n}줄)", self)
        nctx_action.triggered.connect(self._choose_neighbor_ctx)
        translate_menu.addAction(nctx_action)

        first_action = QAction("외국어 원문을 먼저 바로 표시 (번역 오면 교체)", self)
        first_action.setCheckable(True)
        first_action.setChecked(self.show_original_first)
        first_action.triggered.connect(self._toggle_show_original_first)
        translate_menu.addAction(first_action)

        draft_action = QAction("번역이 느리면 구글 임시번역 먼저 표시 (⚡)", self)
        draft_action.setCheckable(True)
        draft_action.setChecked(self.quick_draft_enabled)
        draft_action.triggered.connect(self._toggle_quick_draft)
        translate_menu.addAction(draft_action)

        hits, size = self.translate_manager.cache_stats() if self.translate_manager else (0, 0)
        cache_action = QAction(f"번역 캐시 사용 (이번 실행 재사용 {hits}회 / 보관 {size}건)", self)
        cache_action.setCheckable(True)
        cache_action.setChecked(self.cache_enabled)
        cache_action.triggered.connect(self._toggle_cache)
        translate_menu.addAction(cache_action)

        spam_action = QAction("같은 사람의 같은 말 도배는 ×N 으로 합치기", self)
        spam_action.setCheckable(True)
        spam_action.setChecked(self.spam_merge_enabled)
        spam_action.triggered.connect(self._toggle_spam_merge)
        translate_menu.addAction(spam_action)

        nick_action = QAction(f"닉네임 OCR 오탈자 자동 보정 (지금까지 {self.nick_corrector.corrected}회)", self)
        nick_action.setCheckable(True)
        nick_action.setChecked(self.nick_correct_enabled)
        nick_action.triggered.connect(self._toggle_nick_correct)
        translate_menu.addAction(nick_action)

        # --- 자동 클릭 ---
        autoclick_root_menu = menu.addMenu("자동 클릭")

        autoclick_menu = autoclick_root_menu.addMenu(
            f"연타1 [{autoclick_key_display(self.auto_clicker_key)}, "
            f"{self.auto_clicker_speed:.1f}회/초]"
        )
        autoclick_toggle_action = QAction(
            "자동 클릭 중지 (Ctrl+5)" if self.auto_clicker_enabled else "자동 클릭 시작 (Ctrl+5)", self
        )
        autoclick_toggle_action.setCheckable(True)
        autoclick_toggle_action.setChecked(self.auto_clicker_enabled)
        autoclick_toggle_action.setEnabled(PYNPUT_OK)
        if not PYNPUT_OK:
            autoclick_toggle_action.setText("자동 클릭 (pynput 필요)")
        autoclick_toggle_action.triggered.connect(self._toggle_auto_clicker)
        autoclick_menu.addAction(autoclick_toggle_action)

        autoclick_key_action = QAction("연타 키 변경...", self)
        autoclick_key_action.triggered.connect(self._choose_autoclick_key)
        autoclick_menu.addAction(autoclick_key_action)

        autoclick_speed_action = QAction("연타 속도 변경...", self)
        autoclick_speed_action.triggered.connect(self._choose_autoclick_speed)
        autoclick_menu.addAction(autoclick_speed_action)

        autoclick2_menu = autoclick_root_menu.addMenu(
            f"연타2 [{autoclick_key_display(self.auto_clicker2_key)}, "
            f"{self.auto_clicker2_speed:.1f}회/초]"
        )
        autoclick2_toggle_action = QAction(
            "자동 클릭 중지 (Ctrl+4)" if self.auto_clicker2_enabled else "자동 클릭 시작 (Ctrl+4)", self
        )
        autoclick2_toggle_action.setCheckable(True)
        autoclick2_toggle_action.setChecked(self.auto_clicker2_enabled)
        autoclick2_toggle_action.setEnabled(PYNPUT_OK)
        if not PYNPUT_OK:
            autoclick2_toggle_action.setText("자동 클릭 (pynput 필요)")
        autoclick2_toggle_action.triggered.connect(self._toggle_auto_clicker2)
        autoclick2_menu.addAction(autoclick2_toggle_action)

        autoclick2_key_action = QAction("연타 키 변경...", self)
        autoclick2_key_action.triggered.connect(self._choose_autoclick2_key)
        autoclick2_menu.addAction(autoclick2_key_action)

        autoclick2_speed_action = QAction("연타 속도 변경...", self)
        autoclick2_speed_action.triggered.connect(self._choose_autoclick2_speed)
        autoclick2_menu.addAction(autoclick2_speed_action)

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

        m4_action = QAction("M4 누르고 있으면 H키 자동입력", self)
        m4_action.setCheckable(True)
        m4_action.setChecked(self.m4_repeater_enabled)
        m4_action.setEnabled(PYNPUT_OK)
        m4_action.triggered.connect(self._toggle_m4_repeater)
        input_menu.addAction(m4_action)

        m5_action = QAction("M5 누르고 있으면 8키 자동입력", self)
        m5_action.setCheckable(True)
        m5_action.setChecked(self.m5_repeater_enabled)
        m5_action.setEnabled(PYNPUT_OK)
        m5_action.triggered.connect(self._toggle_m5_repeater)
        input_menu.addAction(m5_action)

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

        font_size_action = QAction(f"글자 크기 조절... ({self.overlay_font_size}px)", self)
        font_size_action.triggered.connect(self._choose_font_size)
        display_menu.addAction(font_size_action)

        font_family_label = self.overlay_font_family or "기본 글꼴"
        font_family_action = QAction(f"설치된 글꼴에서 선택... ({font_family_label})", self)
        font_family_action.triggered.connect(self._choose_font_family)
        display_menu.addAction(font_family_action)

        ttf_label = os.path.basename(self.overlay_custom_ttf_path) if self.overlay_custom_ttf_path else "미지정"
        ttf_action = QAction(f"TTF/OTF 파일에서 글꼴 선택... ({ttf_label})", self)
        ttf_action.triggered.connect(self._choose_custom_ttf)
        display_menu.addAction(ttf_action)

        if self.overlay_font_family:
            font_family_reset_action = QAction("글꼴 기본값으로 초기화", self)
            font_family_reset_action.triggered.connect(self._reset_font_family)
            display_menu.addAction(font_family_reset_action)

        bg_opacity_action = QAction(f"배경 투명도 조절... ({self.overlay_bg_opacity}%)", self)
        bg_opacity_action.triggered.connect(self._choose_bg_opacity)
        display_menu.addAction(bg_opacity_action)

        theme_menu = display_menu.addMenu("색상 테마")
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        for key, info in OVERLAY_THEMES.items():
            act = QAction(info["label"], self)
            act.setCheckable(True)
            act.setChecked(self.overlay_theme == key)
            act.triggered.connect(lambda checked, k=key: self._set_theme(k))
            theme_group.addAction(act)
            theme_menu.addAction(act)

        display_menu.addSeparator()

        text_color_menu = display_menu.addMenu("글자 색상")
        custom_color_action = QAction("직접 지정한 색상 사용", self)
        custom_color_action.setCheckable(True)
        custom_color_action.setChecked(self.custom_text_color_enabled)
        custom_color_action.triggered.connect(self._toggle_custom_text_color)
        text_color_menu.addAction(custom_color_action)
        pick_color_action = QAction(f"색상 선택... ({self.custom_text_color})", self)
        pick_color_action.triggered.connect(self._choose_text_color)
        text_color_menu.addAction(pick_color_action)

        outline_menu = display_menu.addMenu("글자 외곽선")
        outline_toggle_action = QAction("외곽선 사용", self)
        outline_toggle_action.setCheckable(True)
        outline_toggle_action.setChecked(self.text_outline_enabled)
        outline_toggle_action.triggered.connect(self._toggle_text_outline)
        outline_menu.addAction(outline_toggle_action)
        outline_color_action = QAction(f"외곽선 색상 선택... ({self.text_outline_color})", self)
        outline_color_action.triggered.connect(self._choose_outline_color)
        outline_menu.addAction(outline_color_action)
        outline_width_action = QAction(f"외곽선 두께 조절... ({self.text_outline_width}px)", self)
        outline_width_action.triggered.connect(self._choose_outline_width)
        outline_menu.addAction(outline_width_action)

        line_spacing_action = QAction(f"줄 간격 조절... ({self.line_spacing_percent}%)", self)
        line_spacing_action.triggered.connect(self._choose_line_spacing)
        display_menu.addAction(line_spacing_action)

        class_color_action = QAction("발신자 직업 색상 설정...", self)
        class_color_action.triggered.connect(self._edit_class_colors)
        display_menu.addAction(class_color_action)

        nick_file_action = QAction(f"{NICKNAME_FILE_NAME} 열기 (자동 기록된 닉네임/직업)", self)
        nick_file_action.triggered.connect(self._open_nickname_file)
        display_menu.addAction(nick_file_action)

        auto_color_toggle = QAction("닉네임 색상 자동 감지 (게임 채팅창과 동일)", self)
        auto_color_toggle.setCheckable(True)
        auto_color_toggle.setChecked(self.auto_sender_colors_enabled)
        auto_color_toggle.triggered.connect(self._toggle_auto_sender_colors)
        display_menu.addAction(auto_color_toggle)

        auto_color_reset = QAction("자동 감지 색상 초기화", self)
        auto_color_reset.triggered.connect(self._clear_auto_sender_colors)
        display_menu.addAction(auto_color_reset)

        menu.addSeparator()
        app_menu = menu.addMenu(f"프로그램 (v{APP_VERSION})")
        upd_action = QAction("업데이트 확인 (GitHub)", self)
        upd_action.triggered.connect(lambda: self._check_update(silent=False))
        app_menu.addAction(upd_action)
        ver_action = QAction("버전 관리 / 이전 버전으로 되돌리기...", self)
        ver_action.triggered.connect(self._open_version_manager)
        app_menu.addAction(ver_action)
        autoupd_action = QAction("시작할 때 업데이트 자동 확인", self)
        autoupd_action.setCheckable(True)
        autoupd_action.setChecked(self.auto_update_check)
        autoupd_action.triggered.connect(self._toggle_auto_update)
        app_menu.addAction(autoupd_action)
        app_menu.addSeparator()
        exp_action = QAction("설정 백업 내보내기 (JSON)...", self)
        exp_action.triggered.connect(self._export_settings)
        app_menu.addAction(exp_action)
        imp_action = QAction("설정 백업 가져오기 (JSON)...", self)
        imp_action.triggered.connect(self._import_settings)
        app_menu.addAction(imp_action)

        menu.addSeparator()
        quit_action = QAction("종료", self)
        quit_action.triggered.connect(self.close)
        menu.addAction(quit_action)

        menu.exec(event.globalPos())

    # ---------------- v3.1 신규 기능 핸들러 ----------------
    def _open_region_profile(self):
        if not self.regions:
            return
        RegionProfileDialog(self).exec()

    def _set_tone(self, key: str):
        self.translate_tone = key
        self.settings.setValue("translate_tone", key)
        if self.translate_manager:
            self.translate_manager.set_tone(key)
        self.hint_label.setText("번역 톤: " + ("중립(해요체)" if key == "neutral" else "게임체"))

    def _edit_glossary(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "용어집",
            "한 줄에 하나씩  원문 = 한국어 뜻   (# 로 시작하면 주석)\n"
            "예)  LFM ICC25 = ICC25 파티 구함\n문장이 통째로 일치하면 API 없이 바로 번역됩니다.",
            load_glossary_text())
        if not ok:
            return
        try:
            save_glossary_text(text)
        except Exception as e:
            self.hint_label.setText(f"용어집 저장 실패: {e}"[:60])
            return
        if self.translate_manager:
            self.translate_manager.set_glossary(text)
        self.hint_label.setText(f"용어집 {len(parse_glossary(text))}개 적용됨")

    def _choose_neighbor_ctx(self):
        n, ok = QInputDialog.getInt(self, "주변 대화 문맥", "번역할 때 같이 보낼 직전 대화 줄 수 (0=끔, 최대 5):",
                                    self.neighbor_ctx_n, 0, 5)
        if not ok:
            return
        self.neighbor_ctx_n = n
        self.settings.setValue("neighbor_ctx_n", n)
        if self.translate_manager:
            self.translate_manager.neighbor_ctx_n = n
            self.translate_manager.clear_cache()

    def _toggle_cache(self):
        self.cache_enabled = not self.cache_enabled
        self.settings.setValue("cache_enabled", self.cache_enabled)
        if self.translate_manager:
            self.translate_manager.use_cache = self.cache_enabled

    def _toggle_show_original_first(self):
        self.show_original_first = not self.show_original_first
        self.settings.setValue("show_original_first", self.show_original_first)

    def _toggle_quick_draft(self):
        self.quick_draft_enabled = not self.quick_draft_enabled
        self.settings.setValue("quick_draft_enabled", self.quick_draft_enabled)
        if self.translate_manager:
            self.translate_manager.quick_draft_delay = 0.9 if self.quick_draft_enabled else 0.0

    def _toggle_spam_merge(self):
        self.spam_merge_enabled = not self.spam_merge_enabled
        self.settings.setValue("spam_merge_enabled", self.spam_merge_enabled)

    def _toggle_nick_correct(self):
        self.nick_correct_enabled = not self.nick_correct_enabled
        self.settings.setValue("nick_correct_enabled", self.nick_correct_enabled)

    def _toggle_auto_update(self):
        self.auto_update_check = not self.auto_update_check
        self.settings.setValue("auto_update_check", self.auto_update_check)

    # ---- 업데이트 / 버전 / 백업 ----
    def _auto_check_update(self):
        if self.auto_update_check:
            self._check_update(silent=True)

    def _check_update(self, silent: bool = False):
        if not silent:
            self.hint_label.setText("업데이트 확인 중...")

        def work():
            src = fetch_text(GITHUB_RAW_URL)
            ok, info = validate_python_source(src)
            if not ok:
                raise RuntimeError(info)
            return info, src

        start_worker(work, lambda res, err: self._on_update_checked(res, err, silent))

    def _on_update_checked(self, res, err, silent):
        if err or not res:
            if not silent:
                self.hint_label.setText(f"업데이트 확인 실패: {err}"[:70])
            return
        latest, src = res
        if parse_version(latest) <= parse_version(APP_VERSION):
            if not silent:
                self.hint_label.setText(f"최신 버전입니다 (v{APP_VERSION})")
            return
        ans = QMessageBox.question(
            self, "새 버전",
            f"새 버전 v{latest} 이(가) GitHub에 있습니다. (현재 v{APP_VERSION})\n"
            f"지금 업데이트할까요?\n\n현재 버전은 versions/ 폴더에 자동 백업되어 언제든 되돌릴 수 있습니다.")
        if ans != QMessageBox.Yes:
            self.hint_label.setText(f"새 버전 v{latest} 있음 (우클릭 → 프로그램 → 업데이트 확인)")
            return
        try:
            new_ver = install_source_over_self(src, backup_tag="before-update")
        except Exception as e:
            QMessageBox.warning(self, "업데이트 실패", f"현재 파일은 그대로입니다.\n{e}")
            return
        self._ask_restart(f"v{new_ver} 로 업데이트했습니다.")

    def _ask_restart(self, msg: str):
        ans = QMessageBox.question(self, "다시 시작", msg + "\n지금 프로그램을 다시 시작할까요?")
        if ans == QMessageBox.Yes:
            self._skip_geometry_save = False
            if restart_self():
                self.close()
                QApplication.quit()
            else:
                QMessageBox.warning(self, "재시작 실패", "직접 프로그램을 다시 실행해 주세요.")
        else:
            self.hint_label.setText(msg + " 다음 실행부터 적용됩니다.")

    def _open_version_manager(self):
        VersionManagerDialog(self).exec()

    def _export_settings(self):
        default = os.path.join(SCRIPT_DIR, f"wow_translator_settings_{time.strftime('%Y%m%d')}.json")
        path, _ = QFileDialog.getSaveFileName(self, "설정 백업 저장", default, "JSON (*.json)")
        if not path:
            return
        inc = QMessageBox.question(
            self, "API 키 포함?",
            "Gemini API 키도 백업 파일에 포함할까요?\n(포함하면 파일을 남에게 주면 안 됩니다)") == QMessageBox.Yes
        try:
            n = export_settings_json(self.settings, path, include_secrets=inc)
            self.hint_label.setText(f"설정 {n}개 + 용어집 백업 완료")
        except Exception as e:
            self.hint_label.setText(f"백업 실패: {e}"[:70])

    def _import_settings(self):
        path, _ = QFileDialog.getOpenFileName(self, "설정 백업 불러오기", SCRIPT_DIR, "JSON (*.json)")
        if not path:
            return
        if QMessageBox.question(self, "설정 가져오기",
                                "현재 설정을 백업 파일 내용으로 덮어씁니다. 계속할까요?\n"
                                "(적용하려면 프로그램이 다시 시작됩니다)") != QMessageBox.Yes:
            return
        try:
            self._skip_geometry_save = True    # 닫을 때 현재 위치가 방금 가져온 값을 덮어쓰지 않게
            n = import_settings_json(self.settings, path)
        except Exception as e:
            self._skip_geometry_save = False
            self.hint_label.setText(f"가져오기 실패: {e}"[:70])
            return
        self._ask_restart(f"설정 {n}개를 가져왔습니다.")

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
        path, _ = QFileDialog.getOpenFileName(
            self, "tesseract.exe 선택", "", "Executable (tesseract.exe)"
        )
        if path:
            self.tesseract_cmd = path
            self.settings.setValue("tesseract_cmd", path)

    def _set_gemini_tier(self, tier: str):
        self.gemini_tier = "paid" if tier == "paid" else "free"
        self.settings.setValue("gemini_tier", self.gemini_tier)
        if self.translate_manager:
            self.translate_manager.set_gemini_tier(self.gemini_tier)

    def _choose_gemini_model(self):
        text, ok = QInputDialog.getText(
            self, "Gemini 모델",
            f"모델 ID 입력 (AI Studio 모델 목록에서 복사)\n기본값: {GEMINI_MODEL}\n비워두면 기본값 사용:",
            text=self.gemini_model
        )
        if ok:
            self.gemini_model = text.strip() or GEMINI_MODEL
            self.settings.setValue("gemini_model", self.gemini_model)
            if self.translate_manager:
                self.translate_manager.gemini_model = self.gemini_model

    def _choose_gemini_key(self):
        text, ok = QInputDialog.getText(
            self, "Gemini API 키", "Gemini API 키 입력 (Google AI Studio / 비워두고 확인 시 해제):",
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
            tone=self.translate_tone,
            glossary_text=load_glossary_text(),
            neighbor_ctx=self.neighbor_ctx_n,
            use_cache=self.cache_enabled,
            quick_draft_delay=0.9 if self.quick_draft_enabled else 0.0,
        )
        self.translate_manager.result_ready.connect(self._on_translated)
        self.translate_manager.draft_ready.connect(self._on_draft)
        self.translate_manager.reverse_ready.connect(self._on_reverse_translated)
        # 번역 엔진 오류는 게임 플레이 중 화면을 가리지 않도록 하단 힌트에 짧게만 표시
        self.translate_manager.engine_error.connect(self._on_engine_error)

        self.ocr_threads = []
        for region in self.regions:
            thread = OcrCaptureThread(
                region, interval=0.3, tesseract_cmd=self.tesseract_cmd, ocr_langs=self.ocr_langs,
                use_cv2_threshold=self.use_cv2_threshold,
                min_msg_conf=self.ocr_min_msg_conf,
                profile={"scale": region.get("scale", 2.0), "mode": region.get("mode", "default"),
                         "invert": region.get("invert", False)},
            )
            thread.text_captured.connect(self._on_ocr_text)
            thread.sender_colors_captured.connect(self._on_sender_colors_captured)
            thread.error.connect(lambda e: self.hint_label.setText(e))
            thread.missing_langs.connect(self._on_missing_langs)
            thread.start()
            self.ocr_threads.append(thread)

        self.watching = True
        self.status_dot.setStyleSheet("color: #4CAF50; font-size: 12px;")
        self._refresh_hint()

    def _stop_watch(self):
        for thread in self.ocr_threads:
            thread.stop()
        for thread in self.ocr_threads:
            thread.wait(1500)
        self.ocr_threads = []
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

    def _toggle_m4_repeater(self):
        if not PYNPUT_OK:
            self.hint_label.setText(f"pynput 라이브러리가 없습니다: {PYNPUT_IMPORT_ERROR}")
            return
        if self.m4_repeater_thread:
            self._stop_m4_repeater()
        else:
            self._start_m4_repeater()

    def _start_m4_repeater(self):
        self.m4_repeater_thread = MouseButtonRepeaterThread(
            button=pynput_mouse.Button.x1, key='h', repeat_interval=0.1, label="M4"
        )
        self.m4_repeater_thread.error.connect(lambda e: self.hint_label.setText(e))
        self.m4_repeater_thread.start()
        self.m4_repeater_enabled = True
        self.settings.setValue("m4_repeater_enabled", True)

    def _stop_m4_repeater(self):
        if self.m4_repeater_thread:
            self.m4_repeater_thread.stop()
            self.m4_repeater_thread.wait(1000)
            self.m4_repeater_thread = None
        self.m4_repeater_enabled = False
        self.settings.setValue("m4_repeater_enabled", False)

    def _toggle_m5_repeater(self):
        if not PYNPUT_OK:
            self.hint_label.setText(f"pynput 라이브러리가 없습니다: {PYNPUT_IMPORT_ERROR}")
            return
        if self.m5_repeater_thread:
            self._stop_m5_repeater()
        else:
            self._start_m5_repeater()

    def _start_m5_repeater(self):
        # 8키는 스킬(액션바) 키라 GCD 안에서 놓치는 타이밍을 잡으려면 H보다
        # 좀 더 빠르게 반복하는 게 유리 (연타2 설정 때와 동일한 이유)
        self.m5_repeater_thread = MouseButtonRepeaterThread(
            button=pynput_mouse.Button.x2, key='8', repeat_interval=0.04, label="M5"
        )
        self.m5_repeater_thread.error.connect(lambda e: self.hint_label.setText(e))
        self.m5_repeater_thread.start()
        self.m5_repeater_enabled = True
        self.settings.setValue("m5_repeater_enabled", True)

    def _stop_m5_repeater(self):
        if self.m5_repeater_thread:
            self.m5_repeater_thread.stop()
            self.m5_repeater_thread.wait(1000)
            self.m5_repeater_thread = None
        self.m5_repeater_enabled = False
        self.settings.setValue("m5_repeater_enabled", False)

    # --- 클릭 통과 모드 (Ctrl+Alt+L 로 켜고 끔) ---
    #
    # setWindowFlags(Qt.WindowTransparentForInput) + show() 방식은 토글할 때마다
    # 네이티브 창(HWND)을 파괴하고 새로 만드는데, 이 오버레이는 반투명 배경이라
    # 이미 계층형 창(WS_EX_LAYERED)이라서 몇 번 토글하다 보면 Windows에서 확장
    # 스타일이 꼬여 꺼도 우클릭이 안 먹는 문제가 있었음.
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

    # --- 자동 클릭(연타1) - Ctrl+5로 켜고 끔 ---
    def _toggle_auto_clicker(self):
        if not PYNPUT_OK:
            self.hint_label.setText(f"pynput 라이브러리가 없습니다: {PYNPUT_IMPORT_ERROR}")
            return
        if self.auto_clicker_thread:
            self._stop_auto_clicker()
        else:
            self._start_auto_clicker()

    def _start_auto_clicker(self):
        self.auto_clicker_thread = AutoClickerThread(
            key=self.auto_clicker_key, speed=self.auto_clicker_speed,
            focus_check_enabled=self.autoclick_focus_only,
            focus_keywords=self.autoclick_focus_keywords_str.split(';'),
            background_mode=self.autoclick_background,
        )
        self.auto_clicker_thread.error.connect(lambda e: self.hint_label.setText(e))
        self.auto_clicker_thread.start()
        self.auto_clicker_enabled = True
        disp = autoclick_key_display(self.auto_clicker_key)
        self.autoclick_dot.setStyleSheet("color: #4CAF50; font-size: 12px;")
        self.autoclick_dot.setToolTip(
            f"자동 클릭(연타1): 켜짐 [{disp}, {self.auto_clicker_speed:.1f}회/초] (Ctrl+5로 중지)"
        )
        self.hint_label.setText(
            f"자동 클릭(연타1) 시작: [{disp}] {self.auto_clicker_speed:.1f}회/초 (Ctrl+5로 중지)"
        )

    def _stop_auto_clicker(self):
        if self.auto_clicker_thread:
            self.auto_clicker_thread.stop()
            self.auto_clicker_thread.wait(1000)
            self.auto_clicker_thread = None
        self.auto_clicker_enabled = False
        self.autoclick_dot.setStyleSheet("color: #888; font-size: 12px;")
        self.autoclick_dot.setToolTip("자동 클릭(연타1): 꺼짐 (Ctrl+5로 시작)")
        self.hint_label.setText("자동 클릭(연타1) 중지 (Ctrl+5로 다시 시작)")

    def _choose_autoclick_key(self):
        current = 'space' if self.auto_clicker_key == ' ' else self.auto_clicker_key
        text, ok = QInputDialog.getText(
            self, "연타1 키 설정",
            "누를 키 입력 (예: h, space, enter, tab, shift, ctrl, alt, esc)",
            text=current,
        )
        if not ok or not text.strip():
            return
        key = text.strip().lower()
        special_names = {'space', 'enter', 'shift', 'ctrl', 'alt', 'tab', 'esc'}
        if key == 'space':
            self.auto_clicker_key = ' '
        elif key in special_names:
            self.auto_clicker_key = key
        elif len(key) == 1:
            self.auto_clicker_key = key
        else:
            self.hint_label.setText(
                "키는 한 글자거나 space/enter/tab/shift/ctrl/alt/esc 중 하나여야 합니다"
            )
            return
        self.settings.setValue("auto_clicker_key", self.auto_clicker_key)
        disp = autoclick_key_display(self.auto_clicker_key)
        if self.auto_clicker_thread:
            self._stop_auto_clicker()
            self._start_auto_clicker()
        else:
            self.hint_label.setText(f"연타1 키를 [{disp}]로 설정했습니다")

    def _choose_autoclick_speed(self):
        val, ok = QInputDialog.getDouble(
            self, "연타1 속도 설정", "초당 반복 횟수 (1.0 ~ 50.0)",
            self.auto_clicker_speed, 1.0, 50.0, 1,
        )
        if not ok:
            return
        self.auto_clicker_speed = val
        self.settings.setValue("auto_clicker_speed", self.auto_clicker_speed)
        if self.auto_clicker_thread:
            self.auto_clicker_thread.speed = max(0.1, val)
        if val > 15:
            self.hint_label.setText(
                f"연타1 속도를 {val:.1f}회/초로 설정 (너무 빠르면 오래 켜뒀을 때 "
                "게임이 입력을 무시하기 시작할 수 있어요, 10 이하 권장)"
            )
        else:
            self.hint_label.setText(f"연타1 속도를 {val:.1f}회/초로 설정했습니다")

    # --- 자동 클릭(연타2) - Ctrl+4로 켜고 끔 ---
    def _toggle_auto_clicker2(self):
        if not PYNPUT_OK:
            self.hint_label.setText(f"pynput 라이브러리가 없습니다: {PYNPUT_IMPORT_ERROR}")
            return
        if self.auto_clicker2_thread:
            self._stop_auto_clicker2()
        else:
            self._start_auto_clicker2()

    def _start_auto_clicker2(self):
        self.auto_clicker2_thread = AutoClickerThread(
            key=self.auto_clicker2_key, speed=self.auto_clicker2_speed,
            focus_check_enabled=self.autoclick_focus_only,
            focus_keywords=self.autoclick_focus_keywords_str.split(';'),
            background_mode=self.autoclick_background,
        )
        self.auto_clicker2_thread.error.connect(lambda e: self.hint_label.setText(e))
        self.auto_clicker2_thread.start()
        self.auto_clicker2_enabled = True
        disp = autoclick_key_display(self.auto_clicker2_key)
        self.autoclick2_dot.setStyleSheet("color: #4CAF50; font-size: 12px;")
        self.autoclick2_dot.setToolTip(
            f"자동 클릭(연타2): 켜짐 [{disp}, {self.auto_clicker2_speed:.1f}회/초] (Ctrl+4로 중지)"
        )
        self.hint_label.setText(
            f"자동 클릭(연타2) 시작: [{disp}] {self.auto_clicker2_speed:.1f}회/초 (Ctrl+4로 중지)"
        )

    def _stop_auto_clicker2(self):
        if self.auto_clicker2_thread:
            self.auto_clicker2_thread.stop()
            self.auto_clicker2_thread.wait(1000)
            self.auto_clicker2_thread = None
        self.auto_clicker2_enabled = False
        self.autoclick2_dot.setStyleSheet("color: #888; font-size: 12px;")
        self.autoclick2_dot.setToolTip("자동 클릭(연타2): 꺼짐 (Ctrl+4로 시작)")
        self.hint_label.setText("자동 클릭(연타2) 중지 (Ctrl+4로 다시 시작)")

    def _choose_autoclick2_key(self):
        current = 'space' if self.auto_clicker2_key == ' ' else self.auto_clicker2_key
        text, ok = QInputDialog.getText(
            self, "연타2 키 설정",
            "누를 키 입력 (예: h, space, enter, tab, shift, ctrl, alt, esc)",
            text=current,
        )
        if not ok or not text.strip():
            return
        key = text.strip().lower()
        special_names = {'space', 'enter', 'shift', 'ctrl', 'alt', 'tab', 'esc'}
        if key == 'space':
            self.auto_clicker2_key = ' '
        elif key in special_names:
            self.auto_clicker2_key = key
        elif len(key) == 1:
            self.auto_clicker2_key = key
        else:
            self.hint_label.setText(
                "키는 한 글자거나 space/enter/tab/shift/ctrl/alt/esc 중 하나여야 합니다"
            )
            return
        self.settings.setValue("auto_clicker2_key", self.auto_clicker2_key)
        disp = autoclick_key_display(self.auto_clicker2_key)
        if self.auto_clicker2_thread:
            self._stop_auto_clicker2()
            self._start_auto_clicker2()
        else:
            self.hint_label.setText(f"연타2 키를 [{disp}]로 설정했습니다")

    def _choose_autoclick2_speed(self):
        val, ok = QInputDialog.getDouble(
            self, "연타2 속도 설정", "초당 반복 횟수 (1.0 ~ 50.0)",
            self.auto_clicker2_speed, 1.0, 50.0, 1,
        )
        if not ok:
            return
        self.auto_clicker2_speed = val
        self.settings.setValue("auto_clicker2_speed", self.auto_clicker2_speed)
        if self.auto_clicker2_thread:
            self.auto_clicker2_thread.speed = max(0.1, val)
        if val > 15:
            self.hint_label.setText(
                f"연타2 속도를 {val:.1f}회/초로 설정 (너무 빠르면 오래 켜뒀을 때 "
                "게임이 입력을 무시하기 시작할 수 있어요, 10 이하 권장)"
            )
        else:
            self.hint_label.setText(f"연타2 속도를 {val:.1f}회/초로 설정했습니다")

    # --- 연타1/연타2 공통: 포커스(활성 창) 체크 ---
    def _toggle_autoclick_focus_only(self):
        self.autoclick_focus_only = not self.autoclick_focus_only
        self.settings.setValue("autoclick_focus_only", self.autoclick_focus_only)
        if self.auto_clicker_thread:
            self.auto_clicker_thread.focus_check_enabled = self.autoclick_focus_only and FOCUS_CHECK_OK
        if self.auto_clicker2_thread:
            self.auto_clicker2_thread.focus_check_enabled = self.autoclick_focus_only and FOCUS_CHECK_OK
        if self.autoclick_focus_only:
            self.hint_label.setText("연타: WoW 창이 활성화됐을 때만 작동하도록 설정했습니다")
        else:
            self.hint_label.setText("연타: 어느 창이든 상관없이 항상 작동하도록 설정했습니다 (주의)")

    def _toggle_autoclick_background(self):
        self.autoclick_background = not self.autoclick_background
        self.settings.setValue("autoclick_background", self.autoclick_background)
        for th in (self.auto_clicker_thread, self.auto_clicker2_thread):
            if th:
                th.background_mode = self.autoclick_background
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
        text, ok = QInputDialog.getText(
            self, "포커스 체크 창 이름 설정",
            "WoW 창 제목에 포함될 키워드 (세미콜론으로 여러 개 구분)\n"
            "예: World of Warcraft;Warcraft;Firestorm",
            text=self.autoclick_focus_keywords_str,
        )
        if not ok or not text.strip():
            return
        self.autoclick_focus_keywords_str = text.strip()
        self.settings.setValue("autoclick_focus_keywords", self.autoclick_focus_keywords_str)
        keywords = self.autoclick_focus_keywords_str.split(';')
        if self.auto_clicker_thread:
            self.auto_clicker_thread.focus_keywords = keywords
        if self.auto_clicker2_thread:
            self.auto_clicker2_thread.focus_keywords = keywords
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
            if self.nick_correct_enabled and not is_npc:
                sender = self.nick_corrector.correct(sender)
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

    SPAM_WINDOW = 90.0   # 초: 이 안에 같은 사람이 같은 말을 또 하면 한 줄로 합침

    def _spam_apply_count(self, ent):
        if ent.get("text") is None:
            return
        first, sep, rest = ent["text"].partition("\n")
        ent["item"].setText(f"{first}  ×{ent['count']}" + (sep + rest if sep else ""))

    def _handle_new_message(self, channel, sender, msg):
        spam_key = None
        if self.spam_merge_enabled:
            spam_key = ((sender or "").strip().lower(), norm_for_cache(msg))
            ent = self._spam_map.get(spam_key)
            now = time.monotonic()
            if ent and now - ent["ts"] <= self.SPAM_WINDOW and self.list_widget.row(ent["item"]) >= 0:
                ent["count"] += 1
                ent["ts"] = now
                self._spam_apply_count(ent)
                return
        msg_id = next(self._msg_counter)
        item = QListWidgetItem(f"[{channel}] {sender}: {msg}")
        item.setForeground(QColor(channel_color(channel)))
        item.setData(SENDER_HILITE_ROLE, self._sender_hilite_data(channel, sender))
        # 번역이 끝나서 "의미 있는 회화"로 확인될 때까지 숨겨둔다 (순서는 그대로 유지).
        # 예전엔 원문부터 보여주고 나중에 번역으로 바꿔서, 잡음이나 번역 실패한 원문이
        # 그대로 화면에 남았음.
        # v3.2: 기본은 원문을 바로 보여주고(회색, ⏳) 번역이 오면 교체. 회화가 아닌 걸로 판정되면 그때 지움.
        self._msg_t0[msg_id] = time.monotonic()
        if self.show_original_first and self.translate_manager:
            item.setText(f"[{channel}] {sender}: {msg}  ⏳")
            item.setForeground(QColor("#9a9a9a"))
            item.setHidden(False)
            self.list_widget.addItem(item)
            self.list_widget.scrollToBottom()
        else:
            self.list_widget.addItem(item)
            item.setHidden(True)   # 목록에 넣은 뒤에 숨겨야 실제로 적용됨 (넣기 전 호출은 무시됨)
        self._pending_items[msg_id] = item
        if spam_key is not None:
            self._spam_map[spam_key] = {"item": item, "count": 1, "ts": time.monotonic(), "text": None}
            self._spam_msg_key[msg_id] = spam_key
            if len(self._spam_map) > 300:
                cutoff = time.monotonic() - self.SPAM_WINDOW
                for k in [k for k, e in self._spam_map.items() if e["ts"] < cutoff]:
                    self._spam_map.pop(k, None)
        self._trim_list()

        if self.translate_manager:
            self.translate_manager.submit(msg_id, channel, sender, msg)
        else:
            item.setHidden(False)  # 번역 엔진이 없으면(감시 전) 원문이라도 보이게

    def _on_draft(self, msg_id, channel, sender, original, translated, lang_name, lang_code):
        """Gemini가 늦을 때 먼저 보여주는 임시(구글) 번역. 최종 번역이 오면 _on_translated가 덮어씀."""
        item = self._pending_items.get(msg_id)
        if item is None or self.list_widget.row(item) < 0:
            return
        item.setText(f"[{channel}] {sender}: {translated}  ⚡\n   (원문: {original})")
        item.setForeground(QColor(channel_color(channel)))
        item.setData(SENDER_HILITE_ROLE, self._sender_hilite_data(channel, sender))
        item.setHidden(False)
        self.list_widget.scrollToBottom()

    def _on_translated(self, msg_id, channel, sender, original, translated, lang_name, lang_code):
        item = self._pending_items.pop(msg_id, None)
        t0 = self._msg_t0.pop(msg_id, None)
        spam_key = self._spam_msg_key.pop(msg_id, None)
        if translated in (TRANSLATE_IGNORE, TRANSLATE_FAILED):
            if spam_key is not None:
                self._spam_map.pop(spam_key, None)
            # 회화가 아니거나 번역 실패: 표시하지 않고 숨겨둔 항목을 지움
            if item is not None:
                row = self.list_widget.row(item)
                if row >= 0:
                    self.list_widget.takeItem(row)
            return
        text = f"[{channel}] {sender}: {translated}"
        if translated != original:
            text += f"\n   (원문: {original})"
        if self.debug_show_unparsed and t0 is not None:
            ocr_ms = max((getattr(t, "last_ocr_ms", 0) for t in self.ocr_threads), default=0)
            text += f"\n   ⏱ 표시→번역완료 {time.monotonic() - t0:.1f}s / OCR 1회 {ocr_ms}ms"
        if item is not None:
            item.setText(text)
            item.setForeground(QColor(channel_color(channel)))
            item.setData(SENDER_HILITE_ROLE, self._sender_hilite_data(channel, sender))
            item.setHidden(False)
            self.list_widget.scrollToBottom()
            ent = self._spam_map.get(spam_key) if spam_key is not None else None
            if ent is not None and ent["item"] is item:
                ent["text"] = text
                if ent["count"] > 1:
                    self._spam_apply_count(ent)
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
        if self._skip_geometry_save:
            return
        self.settings.setValue("pos", self.pos())
        self.settings.setValue("size", self.size())
        self.settings.sync()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._save_geometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._save_geometry()

    def closeEvent(self, event):
        self._save_geometry()
        self._stop_watch()
        for w in self.region_border_widgets:
            w.close()
        self.region_border_widgets = []
        if self.m4_repeater_thread:
            self.m4_repeater_thread.stop()
            self.m4_repeater_thread.wait(1000)
            self.m4_repeater_thread = None
        if self.m5_repeater_thread:
            self.m5_repeater_thread.stop()
            self.m5_repeater_thread.wait(1000)
            self.m5_repeater_thread = None
        if self.hotkey_thread:
            self.hotkey_thread.stop()
            self.hotkey_thread.wait(1000)
            self.hotkey_thread = None
        if self.auto_clicker_thread:
            self.auto_clicker_thread.stop()
            self.auto_clicker_thread.wait(1000)
            self.auto_clicker_thread = None
        if self.auto_clicker_hotkey_thread:
            self.auto_clicker_hotkey_thread.stop()
            self.auto_clicker_hotkey_thread.wait(1000)
            self.auto_clicker_hotkey_thread = None
        if self.auto_clicker2_thread:
            self.auto_clicker2_thread.stop()
            self.auto_clicker2_thread.wait(1000)
            self.auto_clicker2_thread = None
        if self.auto_clicker2_hotkey_thread:
            self.auto_clicker2_hotkey_thread.stop()
            self.auto_clicker2_hotkey_thread.wait(1000)
            self.auto_clicker2_hotkey_thread = None
        for _w in list(_LIVE_WORKERS):   # 업데이트 확인/미리보기 등 진행 중 작업이 있으면 잠깐 기다림
            _w.wait(1500)
        event.accept()


def main():
    app = QApplication(sys.argv)
    widget = ChatOverlayWidget()
    widget.show()
    QTimer.singleShot(4000, widget._auto_check_update)   # 시작 4초 뒤 백그라운드로 새 버전 확인

    if widget.regions and OCR_LIBS_OK:
        widget._start_watch()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
