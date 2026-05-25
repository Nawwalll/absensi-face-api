# Cara menjalankan:
# 1) pip install -r requirements.txt
# 2) python main.py

from datetime import datetime

from kivy.app import App
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.widget import Widget

from config import COHORT_CLASSES, SCHOOL_TITLE, format_date, get_weekday_dates
from data_store import (
    get_class_attendance,
    get_classes_for_cohort,
    get_students_for_class,
    get_today_str,
    is_absen_allowed_for_date,
    load_db,
    mark_attendance,
)
from face_scan import ensure_dataset_structure, scan_wajah

COLOR_BG = (0.95, 0.96, 0.98, 1)
COLOR_CARD = (1, 1, 1, 1)
COLOR_PRIMARY = (0.12, 0.35, 0.72, 1)
COLOR_ACCENT = (0.00, 0.68, 0.28, 1)
COLOR_MUTED = (0.52, 0.52, 0.52, 1)
COLOR_DANGER = (0.80, 0.18, 0.18, 1)
COLOR_TEXT_DARK = (0.12, 0.12, 0.12, 1)

DAY_LABELS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"]


def set_bg(widget, color):
    widget.canvas.before.clear()
    with widget.canvas.before:
        Color(*color)
        rect = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda _w, r=rect: setattr(r, "pos", _w.pos))
    widget.bind(size=lambda _w, r=rect: setattr(r, "size", _w.size))


def make_btn(text, width=None, color=COLOR_PRIMARY, font_size=14):
    return Button(
        text=text,
        size_hint_x=None if width else 1,
        width=width if width else 1,
        background_normal="",
        background_down="",
        background_color=color,
        color=(1, 1, 1, 1),
        bold=True,
        font_size=font_size,
    )


class HomeScreen(Screen):
    def on_enter(self):
        self.build_ui()

    def build_ui(self):
        self.clear_widgets()
        app = App.get_running_app()

        root = BoxLayout(orientation="vertical", padding=12, spacing=12)

        header = BoxLayout(size_hint_y=None, height=90, spacing=10, padding=10)
        set_bg(header, COLOR_CARD)

        left = BoxLayout(orientation="vertical")
        title = Label(text=SCHOOL_TITLE, color=COLOR_TEXT_DARK, bold=True, font_size=23)
        sub = Label(text="Sistem absensi wajah per siswa", color=COLOR_MUTED, font_size=12)
        left.add_widget(title)
        left.add_widget(sub)

        right = BoxLayout(orientation="vertical", size_hint_x=None, width=180)
        date_small = Label(
            text=datetime.now().strftime("%A, %d %b %Y"),
            color=COLOR_TEXT_DARK,
            font_size=13,
            halign="right",
            valign="middle",
        )
        date_small.bind(size=lambda instance, _v: setattr(instance, "text_size", instance.size))
        right.add_widget(date_small)

        header.add_widget(left)
        header.add_widget(right)
        root.add_widget(header)

        day_card = BoxLayout(orientation="vertical", size_hint_y=None, height=150, padding=10, spacing=8)
        set_bg(day_card, COLOR_CARD)
        day_title = Label(
            text="Tanggal Absensi (Senin - Jumat)",
            color=COLOR_TEXT_DARK,
            bold=True,
            size_hint_y=None,
            height=24,
        )
        day_card.add_widget(day_title)

        day_buttons = BoxLayout(spacing=6)
        week_dates = get_weekday_dates(datetime.now().date())

        for idx, day_date in enumerate(week_dates):
            day_str = format_date(day_date)
            is_selected = day_str == app.selected_date
            button_color = COLOR_PRIMARY if is_selected else (0.60, 0.64, 0.70, 1)
            label_text = f"{DAY_LABELS[idx]}\n{day_date.strftime('%d/%m')}"
            btn = make_btn(label_text, color=button_color, font_size=12)
            btn.bind(on_release=lambda _btn, d=day_str: self.select_date(d))
            day_buttons.add_widget(btn)

        day_card.add_widget(day_buttons)

        note = Label(
            text="Tombol hari hanya untuk cek data. Absensi hanya bisa dilakukan di hari ini.",
            color=COLOR_MUTED,
            font_size=11,
            size_hint_y=None,
            height=22,
        )
        day_card.add_widget(note)
        root.add_widget(day_card)

        cohort_card = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=215,
            padding=10,
            spacing=8,
        )
        cohort_title = Label(text="Data Perangkatan", color=COLOR_TEXT_DARK, bold=True, size_hint_y=None, height=24)
        cohort_card.add_widget(cohort_title)

        cohort_buttons = BoxLayout(orientation="vertical", spacing=8, size_hint_y=None)
        cohort_buttons.bind(minimum_height=cohort_buttons.setter("height"))
        for cohort_name in COHORT_CLASSES.keys():
            btn = make_btn(cohort_name)
            btn.size_hint_y = None
            btn.height = 52
            btn.bind(on_release=lambda _btn, c=cohort_name: self.open_cohort(c))
            cohort_buttons.add_widget(btn)
        cohort_card.add_widget(cohort_buttons)
        root.add_widget(cohort_card)
        root.add_widget(Widget())

        self.add_widget(root)

    def select_date(self, date_str):
        app = App.get_running_app()
        app.selected_date = date_str
        self.build_ui()

    def open_cohort(self, cohort_name):
        app = App.get_running_app()
        app.selected_cohort = cohort_name
        app.flash_message = ""
        self.manager.current = "class_list"


class ClassListScreen(Screen):
    def on_enter(self):
        self.build_ui()

    def build_ui(self):
        self.clear_widgets()
        app = App.get_running_app()

        root = BoxLayout(orientation="vertical", padding=12, spacing=12)

        header = BoxLayout(orientation="vertical", size_hint_y=None, height=85, padding=10)
        set_bg(header, COLOR_CARD)
        title = Label(text=f"{app.selected_cohort}", color=COLOR_TEXT_DARK, bold=True, font_size=22)
        sub = Label(text="Pilih kelas", color=COLOR_MUTED, font_size=12)
        header.add_widget(title)
        header.add_widget(sub)
        root.add_widget(header)

        scroll = ScrollView(bar_width=0, scroll_type=["content"])
        list_box = BoxLayout(orientation="vertical", spacing=10, padding=5, size_hint_y=None)
        list_box.bind(minimum_height=list_box.setter("height"))

        for class_name in get_classes_for_cohort(app.selected_cohort):
            row = BoxLayout(size_hint_y=None, height=58, spacing=10, padding=8)
            set_bg(row, COLOR_CARD)
            row.add_widget(Label(text=class_name, color=COLOR_TEXT_DARK, bold=True))
            open_btn = make_btn("Buka", width=110)
            open_btn.bind(on_release=lambda _btn, k=class_name: self.open_class(k))
            row.add_widget(open_btn)
            list_box.add_widget(row)

        scroll.add_widget(list_box)
        root.add_widget(scroll)

        back_btn = make_btn("Back", color=(0.25, 0.25, 0.25, 1))
        back_btn.size_hint_y = None
        back_btn.height = 50
        back_btn.bind(on_release=lambda _btn: self.go_back())
        root.add_widget(back_btn)

        self.add_widget(root)

    def open_class(self, class_name):
        app = App.get_running_app()
        app.selected_class = class_name
        app.flash_message = ""
        self.manager.current = "students"

    def go_back(self):
        self.manager.current = "home"


class StudentScreen(Screen):
    refresh_event = None
    flash_clear_event = None

    def on_enter(self):
        self.build_ui()
        self.refresh_event = Clock.schedule_interval(self.refresh_realtime, 3.0)

    def on_leave(self):
        if self.refresh_event is not None:
            self.refresh_event.cancel()
            self.refresh_event = None
        if self.flash_clear_event is not None:
            self.flash_clear_event.cancel()
            self.flash_clear_event = None

    def refresh_realtime(self, _dt):
        app = App.get_running_app()
        if app.flash_message:
            return
        self.build_ui()

    def _show_flash(self, message: str, ok: bool):
        app = App.get_running_app()
        app.flash_message = message
        app.flash_ok = ok
        app.flash_token += 1
        if self.flash_clear_event is not None:
            self.flash_clear_event.cancel()
        self.flash_clear_event = Clock.schedule_once(lambda _dt: self._clear_flash(), 3.0)

    def _clear_flash(self):
        app = App.get_running_app()
        app.flash_message = ""
        app.flash_ok = False
        if self.manager and self.manager.current == "students":
            self.build_ui()

    def _animate_flash_banner(self, container: FloatLayout):
        app = App.get_running_app()
        if not app.flash_message:
            return

        msg_color = COLOR_ACCENT if app.flash_ok else COLOR_DANGER
        banner = BoxLayout(
            orientation="horizontal",
            size_hint=(None, None),
            width=max(200, container.width - 24),
            height=62,
            x=12,
            y=container.height + 80,
            padding=(14, 10),
        )
        set_bg(banner, COLOR_CARD)
        text_lbl = Label(
            text=app.flash_message,
            color=msg_color,
            font_size=14,
            bold=True,
            halign="left",
            valign="middle",
        )
        text_lbl.bind(size=lambda instance, _v: setattr(instance, "text_size", instance.size))
        banner.add_widget(text_lbl)
        banner.opacity = 0
        container.add_widget(banner)

        def _run_anim(_dt):
            banner.width = max(200, container.width - 24)
            banner.x = 12
            start_y = container.height + 24
            target_y = container.height - banner.height - 8
            banner.y = start_y

            anim_in = Animation(y=target_y, opacity=1, d=0.28, t="out_cubic")
            hold = Animation(opacity=1, d=2.45)
            anim_out = Animation(y=container.height + 24, opacity=0, d=0.28, t="in_cubic")
            sequence = anim_in + hold + anim_out
            sequence.bind(on_complete=lambda *_: container.remove_widget(banner) if banner.parent else None)
            sequence.start(banner)

        Clock.schedule_once(_run_anim, 0)
        app.flash_shown_token = app.flash_token

    def build_ui(self):
        self.clear_widgets()
        app = App.get_running_app()

        date_str = app.selected_date
        class_name = app.selected_class
        today = get_today_str()
        can_absen = is_absen_allowed_for_date(date_str)

        students = get_students_for_class(class_name)
        attendance = get_class_attendance(date_str, class_name)

        container = FloatLayout()
        root = BoxLayout(
            orientation="vertical",
            padding=12,
            spacing=12,
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )

        header = BoxLayout(orientation="vertical", size_hint_y=None, height=115, padding=10, spacing=3)
        set_bg(header, COLOR_CARD)
        header.add_widget(Label(text=class_name, color=COLOR_TEXT_DARK, bold=True, font_size=20))
        header.add_widget(Label(text=f"Tanggal dipilih: {date_str}", color=COLOR_MUTED, font_size=12))
        header.add_widget(
            Label(
                text=f"Hari ini: {today}",
                color=COLOR_TEXT_DARK,
                font_size=12,
            )
        )
        root.add_widget(header)

        if not can_absen:
            warn = BoxLayout(size_hint_y=None, height=42, padding=8)
            set_bg(warn, COLOR_CARD)
            warn.add_widget(
                Label(
                    text="Mode cek data: absensi untuk hari sebelumnya tidak diizinkan.",
                    color=COLOR_DANGER,
                    font_size=12,
                )
            )
            root.add_widget(warn)

        scroll = ScrollView(bar_width=0, scroll_type=["content"])
        list_box = BoxLayout(orientation="vertical", spacing=10, padding=5, size_hint_y=None)
        list_box.bind(minimum_height=list_box.setter("height"))

        for student_name in students:
            info = attendance.get(student_name, {"status": False, "tanggal": ""})
            is_done = bool(info.get("status"))
            status_text = "Sudah absen" if is_done else "Belum absen"
            status_color = COLOR_ACCENT if is_done else COLOR_MUTED

            row = BoxLayout(size_hint_y=None, height=68, spacing=8, padding=8)
            set_bg(row, COLOR_CARD)

            row.add_widget(Label(text=student_name, color=COLOR_TEXT_DARK, bold=True))

            absen_btn = make_btn("Absen", width=95)
            absen_btn.disabled = not can_absen
            absen_btn.bind(on_release=lambda _btn, s=student_name: self.absen_student(s))
            row.add_widget(absen_btn)

            status_box = BoxLayout(orientation="vertical", size_hint_x=None, width=170)
            status_box.add_widget(Label(text=status_text, color=status_color, font_size=12))
            status_box.add_widget(Label(text=info.get("tanggal", ""), color=COLOR_MUTED, font_size=10))
            row.add_widget(status_box)

            list_box.add_widget(row)

        scroll.add_widget(list_box)
        root.add_widget(scroll)

        footer = BoxLayout(size_hint_y=None, height=50, spacing=8)
        back_btn = make_btn("Back", color=(0.25, 0.25, 0.25, 1))
        back_btn.bind(on_release=lambda _btn: self.go_back())
        footer.add_widget(back_btn)
        root.add_widget(footer)

        container.add_widget(root)
        self.add_widget(container)

        if app.flash_message and app.flash_token != app.flash_shown_token:
            self._animate_flash_banner(container)

    def absen_student(self, student_name):
        app = App.get_running_app()
        date_str = app.selected_date

        ok, message = scan_wajah(expected_student=student_name, expected_class=app.selected_class)
        if ok:
            stored, store_message = mark_attendance(app.selected_class, student_name, date_str)
            self._show_flash("Wajah teridentifikasi" if stored else store_message, stored)
        else:
            lower_message = (message or "").lower()
            if "tidak dikenali" in lower_message or "pastikan" in lower_message:
                self._show_flash(
                    "Pastikan kamu absen sesuai dengan nama kamu dan pastikan "
                    "kamu sedang tidak menggunakan aksesori wajah.",
                    False,
                )
            else:
                self._show_flash(message or "Proses scan gagal.", False)
        self.build_ui()

    def go_back(self):
        self.manager.current = "class_list"


class AbsensiApp(App):
    def build(self):
        Window.size = (520, 780)
        Window.clearcolor = COLOR_BG

        load_db()
        ensure_dataset_structure()

        self.selected_date = get_today_str()
        self.selected_cohort = "Kelas 1"
        self.selected_class = get_classes_for_cohort(self.selected_cohort)[0]
        self.flash_message = ""
        self.flash_ok = False
        self.flash_token = 0
        self.flash_shown_token = 0

        sm = ScreenManager()
        sm.add_widget(HomeScreen(name="home"))
        sm.add_widget(ClassListScreen(name="class_list"))
        sm.add_widget(StudentScreen(name="students"))
        sm.current = "home"
        return sm


if __name__ == "__main__":
    AbsensiApp().run()
