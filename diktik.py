# -*- coding: utf-8 -*-
# Диктик (Diktik)
# © 2026 Мамонов Евгений Геннадьевич. Все права защищены.
# Автор программы и исходного кода. Создано личным творческим трудом.
# Контакт: info@evgeniymamonov.com | https://evgeniymamonov.com
"""
Речь → текст (Speech to Text)
- Слушает микрофон, язык речи определяется автоматически (любой язык)
- Клик мышкой по тексту = копирование в буфер обмена
- Кнопки: Старт/Стоп и Очистить
- Окно поверх всех окон
- Интерфейс: русский на русской Windows, иначе английский
- Пишет подробный лог в файл log.txt рядом с программой
"""

import os
import sys
import queue
import threading
import locale
import logging
import traceback
import tkinter as tk
from tkinter import ttk


# ---------------------------------------------------------------------------
# ЛОГ — пишется в файл log.txt рядом с программой
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "log.txt")

logging.basicConfig(
    filename=LOG_FILE,
    filemode="w",
    level=logging.DEBUG,
    format="%(asctime)s  %(levelname)s  %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("stt")
log.info("=== Запуск программы ===")
log.info("Python: %s", sys.version)
log.info("Папка: %s", BASE_DIR)

# Импорты тяжёлых библиотек — с логированием ошибок
try:
    import numpy as np
    log.info("numpy OK")
    import sounddevice as sd
    log.info("sounddevice OK")
    from faster_whisper import WhisperModel
    log.info("faster_whisper OK")
except Exception:
    log.error("Ошибка импорта библиотек:\n%s", traceback.format_exc())
    raise

# Если рядом с программой лежит встроенная Java (папка jre) — используем её,
# чтобы умная грамматика работала без установки Java в систему.
_bundled_jre = os.path.join(BASE_DIR, "jre")
if os.path.isdir(_bundled_jre):
    os.environ["JAVA_HOME"] = _bundled_jre
    _jre_bin = os.path.join(_bundled_jre, "bin")
    os.environ["PATH"] = _jre_bin + os.pathsep + os.environ.get("PATH", "")
    log.info("Встроенная Java: %s", _bundled_jre)

# Умная грамматика (LanguageTool) — работает по умолчанию, если есть Java и language_tool_python
try:
    import language_tool_python
    GRAMMAR_AVAILABLE = True
    log.info("language_tool_python OK")
except Exception:
    GRAMMAR_AVAILABLE = False
    log.info("language_tool_python не установлен — умная грамматика отключена")

# наш код языка → код LanguageTool
GRAMMAR_LANGS = {
    "ru": "ru-RU", "en": "en-US", "es": "es", "fr": "fr",
    "de": "de-DE", "it": "it", "pt": "pt-PT", "nl": "nl",
    "pl": "pl-PL", "uk": "uk-UA",
}
_grammar_cache = {}


def smart_grammar(text, code):
    """Умное исправление грамматики/пунктуации через LanguageTool."""
    if not GRAMMAR_AVAILABLE or not code:
        return text
    lt_code = GRAMMAR_LANGS.get(code)
    if not lt_code:
        return text
    try:
        tool = _grammar_cache.get(lt_code)
        if tool is None:
            tool = language_tool_python.LanguageTool(lt_code)
            _grammar_cache[lt_code] = tool
        return tool.correct(text)
    except Exception:
        log.error("Ошибка умной грамматики:\n%s", traceback.format_exc())
        return text


# ---------------------------------------------------------------------------
# Язык интерфейса (по языку Windows)
# ---------------------------------------------------------------------------
def detect_ui_language():
    try:
        if sys.platform.startswith("win"):
            import ctypes
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if (lang_id & 0xFF) == 0x19:  # 0x419 = русский
                return "ru"
            return "en"
        lang = (locale.getdefaultlocale()[0] or "").lower()
        return "ru" if lang.startswith("ru") else "en"
    except Exception:
        log.error("detect_ui_language:\n%s", traceback.format_exc())
        return "en"


UI = detect_ui_language()
log.info("Язык интерфейса: %s", UI)

# ---------------------------------------------------------------------------
# Название и демо-режим
# ---------------------------------------------------------------------------
APP_NAME = "Диктик" if UI == "ru" else "VoiceNote"
SITE_URL = "https://evgeniymamonov.com"
# Вариант теста показа предложения в демо: "immediate" | "after_action".
DEMO_OFFER_VARIANT = "immediate"

# Лицензия / демо (модель как у Экранника и Кадрика: демо бессрочное,
# копирование в демо отключено; полная версия — отдельная сборка DEMO_EDITION=False)
try:
    import license as lic
    HAS_LIC = True
    log.info("license OK")
except Exception:
    HAS_LIC = False
    log.info("license не найден — демо отключено (полная версия)")

# Признак демо-редакции (demo_mark.py)
try:
    import demo_mark
    DEMO_EDITION = bool(getattr(demo_mark, "DEMO_EDITION", True))
except Exception:
    demo_mark = None
    DEMO_EDITION = False

TEXTS = {
    "ru": {
        "title": "Диктик — речь в текст",
        "start": "Старт",
        "stop": "Стоп",
        "clear": "Очистить",
        "hint": "Кликните по тексту, чтобы скопировать",
        "copied": "Скопировано!",
        "loading": "Загрузка модели… (подождите)",
        "listening": "Слушаю… говорите",
        "stopped": "Остановлено",
        "mic_error": "Ошибка",
        "ready": "Модель готова",
        "lang": "Язык:",
        "demo_wm": "Демо: копирование отключено",
        "copy_blocked": "Скопировать и вставить в демо-версии отключено",
        "trial_left": "Демо: осталось {n} дн.",
        "demo_over": "Демо закончилось",
        "buy_at": "Полная версия за 499 рублей",
    },
    "en": {
        "title": "VoiceNote — speech to text",
        "start": "Start",
        "stop": "Stop",
        "clear": "Clear",
        "hint": "Click the text to copy",
        "copied": "Copied!",
        "loading": "Loading model… (please wait)",
        "listening": "Listening… speak now",
        "stopped": "Stopped",
        "mic_error": "Error",
        "ready": "Model ready",
        "lang": "Language:",
        "demo_wm": "Demo: copying is disabled",
        "copy_blocked": "Copy and paste is disabled in the demo version",
        "trial_left": "Demo: {n} days left",
        "demo_over": "Demo expired",
        "buy_at": "Full version for $9.99",
    },
}
T = TEXTS[UI]

# Список языков для выбора (название → код Whisper).
# "Авто" = None (определяет сам), остальные — точный язык.
LANGUAGES = [
    ("Авто / Auto", None),
    ("Русский", "ru"),
    ("English", "en"),
    ("Español", "es"),
    ("Français", "fr"),
    ("Deutsch", "de"),
    ("Italiano", "it"),
    ("Português", "pt"),
    ("中文", "zh"),
    ("日本語", "ja"),
    ("한국어", "ko"),
    ("العربية", "ar"),
    ("Türkçe", "tr"),
    ("Polski", "pl"),
    ("Українська", "uk"),
    ("Nederlands", "nl"),
    ("हिन्दी", "hi"),
    ("Čeština", "cs"),
    ("Svenska", "sv"),
    ("Suomi", "fi"),
    ("Еспаньол", "es"),
]
# Убираем дубликаты, сохраняя порядок
_seen = set()
_tmp = []
for _name, _code in LANGUAGES:
    if _code not in _seen:
        _seen.add(_code)
        _tmp.append((_name, _code))
LANGUAGES = _tmp


# ---------------------------------------------------------------------------
# Распознавание речи
# ---------------------------------------------------------------------------
SAMPLE_RATE = 16000
BLOCK_SAMPLES = 4000          # маленький кусок = 0.25 сек (быстрая реакция)
MODEL_SIZE = "small"         # точнее base (для проверки точности)
# Порог тишины: если громкость ниже — это тишина
SILENCE_LEVEL = 0.0010
# Сколько тишины (сек) означает конец фразы → сразу пишем.
# 0.9 с: короткие паузы внутри предложения (вдох, подбор слова) фразу
# не рвут. Тест на записях с эталонным текстом: ошибок слов 23% → 9%.
END_SILENCE = 0.9
# Макс. длина фразы (сек) — чтобы не копить бесконечно. Модели нужен
# контекст (лучше 10–20 с), но и ждать текст слишком долго неудобно.
MAX_PHRASE = 15.0
# Сколько вариантов сравнивает модель (1 = первый попавшийся)
BEAM_SIZE = 5
# Сколько последних символов уже распознанного текста подсказывать модели
CONTEXT_CHARS = 200

# Типичные «галлюцинации» модели (титры из субтитров и т.п.) — выкидываем
HALLUCINATIONS = [
    "редактор субтитров",
    "субтитры создавал",
    "субтитры сделал",
    "корректор",
    "продолжение следует",
    "спасибо за просмотр",
    "подписывайтесь на канал",
    "subtitles by",
    "subscribe",
    "thanks for watching",
    "amara.org",
    "транскрибация",
]


class Recognizer:
    def __init__(self, on_text, on_status, on_volume=None):
        self.on_text = on_text
        self.on_status = on_status
        self.on_volume = on_volume
        self.model = None
        self.audio_q = queue.Queue()
        self.running = False
        self._starting = False      # защита от двойного «Старт»
        self.worker = None
        self.stream = None
        self.phrase = []            # накапливаемая текущая фраза
        self.language = None        # выбранный язык (None = авто)
        self.context = ""           # недавний распознанный текст (подсказка модели)
        # Умная грамматика работает по умолчанию (если доступна)
        self.smart = GRAMMAR_AVAILABLE

    def load_model(self):
        if self.model is None:
            # Модель встроена в папку программы (models/small) — работает сразу
            # и без интернета. Если её нет (запуск из исходников) — скачиваем.
            local = os.path.join(BASE_DIR, "models", MODEL_SIZE)
            source = local if os.path.isfile(os.path.join(local, "model.bin")) else MODEL_SIZE
            log.info("Загрузка модели '%s' (%s)…", MODEL_SIZE,
                     "встроенная" if source == local else "из интернета")
            self.on_status(T["loading"])
            self.model = WhisperModel(
                source,
                device="cpu",
                compute_type="int8",
                cpu_threads=os.cpu_count() or 4,
            )
            log.info("Модель загружена")
            self.on_status(T["ready"])

    def _audio_callback(self, indata, frames, time_info, status):
        if status:
            log.warning("Статус аудио-потока: %s", status)
        if self.running:
            self.audio_q.put(indata.copy())
            # показываем текущую громкость в окне (шкала)
            if self.on_volume is not None:
                try:
                    level = float(np.abs(indata).mean())
                    self.on_volume(level)
                except Exception:
                    pass

    def start(self):
        if self.running or self._starting:
            return
        self._starting = True
        try:
            # покажем список микрофонов в лог
            log.info("Устройства ввода:\n%s", sd.query_devices())
            default_in = sd.default.device
            log.info("Устройство по умолчанию: %s", default_in)
        except Exception:
            log.error("Не удалось получить список микрофонов:\n%s", traceback.format_exc())

        try:
            self.load_model()
        except Exception:
            log.error("Ошибка загрузки модели:\n%s", traceback.format_exc())
            self.on_status(T["mic_error"] + ": model")
            self._starting = False
            return

        self.running = True
        self._starting = False
        self.worker = threading.Thread(target=self._process_loop, daemon=True)
        self.worker.start()
        try:
            self.stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="float32",
                blocksize=BLOCK_SAMPLES,
                callback=self._audio_callback,
            )
            self.stream.start()
            log.info("Микрофон запущен, слушаю")
            self.on_status(T["listening"])
        except Exception:
            log.error("Ошибка открытия микрофона:\n%s", traceback.format_exc())
            self.running = False
            self.on_status(T["mic_error"] + ": mic")

    def stop(self):
        self.running = False
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                log.error("Ошибка остановки микрофона:\n%s", traceback.format_exc())
            self.stream = None
        with self.audio_q.mutex:
            self.audio_q.queue.clear()
        log.info("Остановлено")
        self.on_status(T["stopped"])

    def _process_loop(self):
        log.info("Цикл обработки запущен")
        self.phrase = []
        silence_samples = 0
        speaking = False
        end_need = int(SAMPLE_RATE * END_SILENCE)
        max_need = int(SAMPLE_RATE * MAX_PHRASE)

        while self.running:
            try:
                chunk = self.audio_q.get(timeout=0.3)
            except queue.Empty:
                # тишина в очереди: если была речь — закрываем фразу
                if speaking and self.phrase:
                    self._flush_phrase()
                    self.phrase = []
                    speaking = False
                    silence_samples = 0
                continue

            data = chunk[:, 0]
            level = float(np.abs(data).mean())

            if level >= SILENCE_LEVEL:
                # есть речь
                speaking = True
                silence_samples = 0
                self.phrase.append(data)
            elif speaking:
                # пауза после речи
                self.phrase.append(data)
                silence_samples += len(data)
                if silence_samples >= end_need:
                    # конец фразы → пишем СРАЗУ
                    self._flush_phrase()
                    self.phrase = []
                    speaking = False
                    silence_samples = 0

            # фраза слишком длинная — сбрасываем, не ждём паузы
            if sum(len(p) for p in self.phrase) >= max_need:
                self._flush_phrase()
                self.phrase = []
                speaking = False
                silence_samples = 0

        # при остановке дописываем остаток
        if self.phrase:
            self._flush_phrase()
            self.phrase = []
        log.info("Цикл обработки остановлен")

    def _flush_phrase(self):
        if not self.phrase:
            return
        audio = np.concatenate(self.phrase)
        vol = float(np.abs(audio).mean())
        dur = len(audio) / SAMPLE_RATE
        log.info("Фраза %.1fс, громкость=%.5f", dur, vol)
        if vol < SILENCE_LEVEL or dur < 0.3:
            return
        # Автоусиление: тихий микрофон делаем громче
        peak = float(np.max(np.abs(audio)))
        if peak > 0:
            gain = min(0.95 / peak, 40.0)   # усиливаем, но не бесконечно
            audio = (audio * gain).astype(np.float32)
            log.info("Автоусиление x%.1f", gain)
        self._transcribe(audio)

    def _transcribe(self, audio):
        try:
            # vad_filter=True — отрезаем тишину/шум (звук уже усилен)
            # Подсказка — конец уже распознанного текста: модель лучше
            # понимает продолжение фразы, окончания и пунктуацию.
            prompt = self.context[-CONTEXT_CHARS:].strip() or None
            segments, info = self.model.transcribe(
                audio,
                language=self.language,
                beam_size=BEAM_SIZE,
                temperature=0.0,
                vad_filter=True,
                no_speech_threshold=0.6,
                compression_ratio_threshold=10.0,
                condition_on_previous_text=False,
                initial_prompt=prompt,
            )
            parts = []
            for seg in segments:
                # пропускаем неразборчивые/пустые куски
                if getattr(seg, "no_speech_prob", 0.0) > 0.6:
                    continue
                if getattr(seg, "avg_logprob", 0.0) < -1.5:
                    continue
                s = seg.text.strip()
                low = s.lower()
                # пропускаем «галлюцинации» (титры и пр.)
                if any(h in low for h in HALLUCINATIONS):
                    log.info("Пропущена галлюцинация: %r", s)
                    continue
                if s:
                    parts.append(s)
            text = " ".join(parts).strip()
            # умная грамматика (по умолчанию, если доступна)
            if self.smart and text:
                text = smart_grammar(text, self.language)
            log.info("Распознано (язык=%s): %r", getattr(info, "language", "?"), text)
            if text:
                self.context = (self.context + " " + text)[-(CONTEXT_CHARS * 2):]
                self.on_text(text)
        except Exception:
            log.error("Ошибка распознавания:\n%s", traceback.format_exc())
            self.on_status(T["mic_error"] + ": asr")


# ---------------------------------------------------------------------------
# Интерфейс (тёмная тема)
# ---------------------------------------------------------------------------
BG = "#1e1e1e"        # фон
BG2 = "#2b2b2b"       # панели/текст
FG = "#e0e0e0"        # текст
ACCENT = "#0a84ff"    # кнопки
MUTED = "#888888"     # подсказки


class App:
    def __init__(self, root):
        self.root = root
        root.title(T["title"])
        root.geometry("460x400")
        root.attributes("-topmost", True)
        root.configure(bg=BG)

        self.is_running = False
        self.lic_state = "activated"   # activated / trial / expired
        self.lic_left = 0
        self.rec = Recognizer(
            self._add_text_safe, self._set_status_safe, self._set_volume_safe
        )

        # — панель кнопок —
        btn_frame = tk.Frame(root, bg=BG)
        btn_frame.pack(fill="x", padx=8, pady=6)

        self.start_btn = tk.Button(
            btn_frame, text=T["start"], width=12, command=self.toggle,
            bg=ACCENT, fg="white", activebackground="#0060df",
            activeforeground="white", relief="flat", bd=0, cursor="hand2",
        )
        self.start_btn.pack(side="left", padx=4)

        self.clear_btn = tk.Button(
            btn_frame, text=T["clear"], width=12, command=self.clear,
            bg=BG2, fg=FG, activebackground="#3a3a3a",
            activeforeground=FG, relief="flat", bd=0, cursor="hand2",
        )
        self.clear_btn.pack(side="left", padx=4)

        # — выбор языка —
        lang_frame = tk.Frame(root, bg=BG)
        lang_frame.pack(fill="x", padx=10, pady=(0, 4))
        tk.Label(lang_frame, text=T["lang"], bg=BG, fg=FG).pack(side="left")

        self.lang_names = [name for name, _ in LANGUAGES]
        self.lang_var = tk.StringVar()
        # по умолчанию — язык системы (не Авто)
        default_name = next((n for n, c in LANGUAGES if c == UI), self.lang_names[0])
        self.lang_var.set(default_name)
        self._apply_language(default_name)

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        # Чёрный текст на светлом фоне — чтобы язык был хорошо виден
        style.configure(
            "Dark.TCombobox", fieldbackground="#ffffff", background="#ffffff",
            foreground="#000000", arrowcolor="#000000", bordercolor="#3a3a3a",
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", "#ffffff")],
            foreground=[("readonly", "#000000")],
            selectbackground=[("readonly", "#ffffff")],
            selectforeground=[("readonly", "#000000")],
        )
        # выпадающий список — тоже чёрный текст на белом
        self.root.option_add("*TCombobox*Listbox.background", "#ffffff")
        self.root.option_add("*TCombobox*Listbox.foreground", "#000000")
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.lang_box = ttk.Combobox(
            lang_frame, textvariable=self.lang_var, values=self.lang_names,
            state="readonly", style="Dark.TCombobox", width=18,
        )
        self.lang_box.pack(side="left", padx=6)
        self.lang_box.bind("<<ComboboxSelected>>", self._on_lang_change)

        # — строка состояния демо (3 дня) —
        self.demo_lbl = tk.Label(root, text="", fg="#e5c07b", bg=BG,
                                 font=("Segoe UI", 8, "bold"))
        self.demo_lbl.pack(anchor="w", padx=10)
        # — ссылка «Разблокировать» (видна, когда демо кончилось) —
        self.buy_lbl = tk.Label(root, text="", fg="#9fbfdf", bg=BG,
                                font=("Segoe UI", 9, "underline"), cursor="hand2")
        self.buy_lbl.bind("<Button-1>", lambda e: self._open_site())

        # — шкала громкости микрофона —
        vol_frame = tk.Frame(root, bg=BG)
        vol_frame.pack(fill="x", padx=10, pady=(0, 4))
        tk.Label(vol_frame, text="🎙", bg=BG, fg=FG).pack(side="left")
        self.vol_canvas = tk.Canvas(vol_frame, height=14, bg=BG2,
                                    highlightthickness=1, highlightbackground="#3a3a3a")
        self.vol_canvas.pack(side="left", fill="x", expand=True, padx=6)
        self.vol_bar = self.vol_canvas.create_rectangle(0, 0, 0, 14, fill="#4caf50", width=0)

        # — текстовое поле —
        self.text = tk.Text(
            root, wrap="word", font=("Segoe UI", 11),
            bg=BG2, fg=FG, insertbackground=FG, relief="flat",
            selectbackground=ACCENT, bd=0,
        )
        self.text.pack(fill="both", expand=True, padx=8, pady=6)
        self.text.bind("<Button-1>", self.copy_text)
        self.text.bind("<Control-c>", self._on_copy_key)
        self.text.bind("<Control-C>", self._on_copy_key)

        # — контекстное меню (правая кнопка мыши) —
        self.menu = tk.Menu(root, tearoff=0, bg=BG2, fg=FG,
                            activebackground=ACCENT, activeforeground="white")
        self.menu.add_command(label=("Копировать" if UI == "ru" else "Copy"),
                              command=self._menu_copy)
        self.menu.add_command(label=("Выделить всё" if UI == "ru" else "Select all"),
                              command=self._menu_select_all)
        self.menu.add_separator()
        self.menu.add_command(label=T["clear"], command=self.clear)
        self.text.bind("<Button-3>", self._show_menu)

        # — статус —
        self.status = tk.Label(root, text=T["ready"], anchor="w", bg=BG, fg=MUTED)
        self.status.pack(fill="x", side="bottom")

        # — проверка демо (3 дня, решает сервер) —
        self._check_license()

    def _apply_language(self, name):
        code = dict(LANGUAGES).get(name, None)
        self.rec.language = code
        self.rec.context = ""   # подсказка на старом языке только мешает
        log.info("Выбран язык: %s (%s)", name, code)

    def _on_lang_change(self, event=None):
        self._apply_language(self.lang_var.get())

    def _show_menu(self, event):
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _menu_copy(self):
        if DEMO_EDITION:
            self._block_copy()
            return
        try:
            sel = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            sel = self.text.get("1.0", "end").strip()
        if sel:
            self.root.clipboard_clear()
            self.root.clipboard_append(sel)
            self._set_status_safe(T["copied"])

    def _menu_select_all(self):
        self.text.tag_add("sel", "1.0", "end")

    def toggle(self):
        if not self.is_running:
            if self.lic_state == "expired":
                self._set_status_safe(T["demo_over"])
                self._set_demo_label()
                return
            self.is_running = True
            self.start_btn.config(text=T["stop"])
            log.info("Нажат Старт")
            threading.Thread(target=self.rec.start, daemon=True).start()
        else:
            self.is_running = False
            self.start_btn.config(text=T["start"])
            log.info("Нажат Стоп")
            self.rec.stop()

    # -------- Демо / лицензия (3 дня, решает сервер) --------
    def _check_license(self):
        """Определяет состояние демо. Пока нет ответа — не мешаем работать."""
        if not HAS_LIC:
            self.lic_state = "activated"
            self._set_demo_label()
            return
        self.lic_state = "activated"
        self.lic_left = 0
        self._set_demo_label()
        threading.Thread(target=self._license_worker, daemon=True).start()

    def _license_worker(self):
        try:
            state, left = lic.status_msstore_aware()
        except Exception:
            try:
                state, left = lic.status()
            except Exception:
                state, left = "activated", 0
        self.lic_state = state
        self.lic_left = left
        try:
            lic.write_status("demo" if state in ("demo", "trial") else state, left)
            if state in ("demo", "trial", "expired"):
                lic.demo_ping("demo" if state in ("demo", "trial") else "expired",
                              left if state == "trial" else 0)
        except Exception:
            pass
        try:
            self.root.after(0, self._set_demo_label)
            if state == "expired":
                # Демо закончилось — открываем страницу оплаты при каждом запуске
                self.root.after(1500, self._open_site)
        except Exception:
            pass

    def _set_demo_label(self):
        """Обновляет строку демо и ссылку покупки."""
        try:
            if self.lic_state == "demo":
                self.demo_lbl.config(text=T["demo_wm"], fg="#e5c07b")
                self._show_buy_link()
            elif self.lic_state == "trial":
                self.demo_lbl.config(text=T["trial_left"].format(n=self.lic_left),
                                     fg="#e5c07b")
                self._hide_buy_link()
            elif self.lic_state == "expired":
                self.demo_lbl.config(text=T["demo_over"], fg="#e06c75")
                self._show_buy_link()
            else:
                self.demo_lbl.config(text="")
                self._hide_buy_link()
        except Exception:
            pass

    def _show_buy_link(self):
        try:
            self.buy_lbl.config(text=T["buy_at"])
            if not self.buy_lbl.winfo_ismapped():
                self.buy_lbl.pack(after=self.demo_lbl, anchor="w", padx=10, pady=(0, 2))
        except Exception:
            pass

    def _hide_buy_link(self):
        try:
            self.buy_lbl.config(text="")
            if self.buy_lbl.winfo_ismapped():
                self.buy_lbl.pack_forget()
        except Exception:
            pass

    def _open_site(self):
        """Открывает страницу оплаты именно этого компьютера (с его отпечатком),
        чтобы после оплаты демо снялось автоматически."""
        from urllib.parse import urlencode
        params = {"lang": "en" if UI == "en" else "ru", "offer": DEMO_OFFER_VARIANT}
        try:
            if HAS_LIC:
                params.update(lic.buy_params())
        except Exception:
            pass
        try:
            url = SITE_URL + "/buy.php?" + urlencode(params)
        except Exception:
            url = SITE_URL + "/buy.php"
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            self._set_status_safe(T["buy_at"])

    def clear(self):
        self.text.delete("1.0", "end")
        self.rec.context = ""   # новый текст — без подсказки от старого

    def _block_copy(self):
        """Демо: вместо текста кладём в буфер надпись — она и вставится."""
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(T["copy_blocked"])
        except Exception:
            pass
        self._set_status_safe(T["copy_blocked"])

    def _on_copy_key(self, event=None):
        if DEMO_EDITION:
            self._block_copy()
            return "break"

    def copy_text(self, event=None):
        if DEMO_EDITION:
            self._block_copy()
            return
        content = self.text.get("1.0", "end").strip()
        if content:
            self.root.clipboard_clear()
            self.root.clipboard_append(content)
            self._set_status_safe(T["copied"])

    def _add_text_safe(self, text):
        self.root.after(0, lambda: self._add_text(text))

    def _add_text(self, text):
        self.text.insert("end", text + " ")
        self.text.see("end")

    def _set_status_safe(self, msg):
        self.root.after(0, lambda: self.status.config(text=msg))

    def _set_volume_safe(self, level):
        self.root.after(0, lambda: self._draw_volume(level))

    def _draw_volume(self, level):
        # масштабируем: 0.02 и выше = полная шкала (чувствительнее)
        w = self.vol_canvas.winfo_width()
        frac = min(level / 0.02, 1.0)
        color = "#f44336" if level < SILENCE_LEVEL else "#4caf50"
        self.vol_canvas.coords(self.vol_bar, 0, 0, int(w * frac), 14)
        self.vol_canvas.itemconfig(self.vol_bar, fill=color)

# ---------------------------------------------------------------------------
# Защита от повторного запуска (один экземпляр программы)
# ---------------------------------------------------------------------------
_MUTEX_HANDLE = None  # держим ссылку всю жизнь процесса


def already_running():
    """True, если программа уже запущена (Windows, imennoj mutex)."""
    global _MUTEX_HANDLE
    if sys.platform != "win32":
        return False
    ERROR_ALREADY_EXISTS = 183
    try:
        import ctypes
        _MUTEX_HANDLE = ctypes.windll.kernel32.CreateMutexW(
            None, False, "MamonovDiktikVoiceNote_SingleInstance"
        )
        return ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS
    except Exception:
        log.error("Проверка повторного запуска:\n%s", traceback.format_exc())
        return False


def main():
    if already_running():
        log.info("Программа уже запущена — второй экземпляр закрыт")
        try:
            from tkinter import messagebox
            r = tk.Tk()
            r.withdraw()
            messagebox.showinfo(
                APP_NAME,
                "Программа уже запущена." if UI == "ru"
                else "The program is already running.",
            )
            r.destroy()
        except Exception:
            pass
        return
    try:
        if HAS_LIC:
            if DEMO_EDITION:
                lic.demo_ping("demo", 0)
            lic.metrika_launch_page()
    except Exception:
        pass
    try:
        root = tk.Tk()
        App(root)
        try:
            root.after(1200, root.lift)
        except Exception:
            pass
        root.mainloop()
    except Exception:
        log.error("Критическая ошибка:\n%s", traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
