#!/usr/bin/python3
import os
from pathlib import Path
from threading import Thread

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from configuration import Configuration, Controller, enable_panel, enable_system
from options import Options, PAGES, SCHEMES, THEMES

RESOURCES = Path(__file__).resolve().parent


class SettingsWindow(Adw.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="青柠输入法", default_width=700, default_height=745)
        self.config = Configuration()
        self.busy = False
        self.phrases = []
        error = None
        try:
            self.options = self.config.load_options()
            self.initial_phrases = self.config.load_phrases()
        except Exception as exc:
            self.options = Options()
            self.initial_phrases = []
            error = str(exc)
        self.load_error = error
        self.style_manager = Adw.StyleManager.get_default()

        self.overlay = Adw.ToastOverlay()
        self.set_content(self.overlay)
        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.overlay.set_child(layout)
        self.stack = Adw.ViewStack()
        header = Adw.HeaderBar()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)
        layout.append(header)
        layout.append(self.stack)
        self.stack.set_vexpand(True)

        footer = Gtk.Box(spacing=12)
        footer.add_css_class("footer")
        layout.append(footer)
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True)
        self.status.add_css_class("dim-label")
        footer.append(self.status)
        self.apply_button = Gtk.Button(label="应用设置", valign=Gtk.Align.CENTER)
        self.apply_button.add_css_class("suggested-action")
        self.apply_button.connect("clicked", self.apply)
        self.apply_button.set_sensitive(not error)
        footer.append(self.apply_button)

        self.input_page()
        self.appearance_page()
        self.phrases_page()
        self.style_manager.connect("notify::dark", self.update_preview)
        self.update_preview()

        try:
            running = Controller().connected()
        except GLib.Error:
            running = False
        self.status.set_text(error or ("已连接 Fcitx5" if running else "尚未连接 Fcitx5"))

    def add_page(self, name, title, icon):
        page = Adw.PreferencesPage()
        self.stack.add_titled(page, name, title).set_icon_name(icon)
        return page

    def combo(self, group, title, values, selected, subtitle=None):
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new(list(values)), selected=selected)
        if subtitle:
            row.set_subtitle(subtitle)
        group.add(row)
        return row

    def toggle(self, group, title, active, subtitle=None):
        row = Adw.ActionRow(title=title)
        if subtitle:
            row.set_subtitle(subtitle)
        switch = Gtk.Switch(active=active, valign=Gtk.Align.CENTER)
        row.add_suffix(switch)
        row.set_activatable_widget(switch)
        group.add(row)
        return switch

    def action_row(self, group, title, button_label, operation, subtitle):
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        button = Gtk.Button(label=button_label, valign=Gtk.Align.CENTER)
        button.connect("clicked", lambda *_: self.run(operation))
        row.add_suffix(button)
        row.set_activatable_widget(button)
        group.add(row)

    def input_page(self):
        page = self.add_page("typing", "输入", "input-keyboard-symbolic")
        header = Adw.PreferencesGroup()
        hero = Gtk.Box(spacing=16)
        hero.add_css_class("hero")
        hero.append(Gtk.Image.new_from_icon_name("local.keyboard.lemon"))
        hero.get_first_child().set_pixel_size(52)
        copy = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER)
        title = Gtk.Label(label="青柠输入法", xalign=0)
        title.add_css_class("title-1")
        copy.append(title)
        message = Gtk.Label(label="离线中文输入", xalign=0)
        message.add_css_class("dim-label")
        copy.append(message)
        hero.append(copy)
        header.add(hero)
        page.add(header)

        typing = Adw.PreferencesGroup(title="拼音方案")
        page.add(typing)
        self.scheme = self.combo(typing, "首选方案", SCHEMES.values(), self.options.scheme, "按 F4 切换当前方案")
        self.fuzzy = self.toggle(typing, "全拼模糊音", self.options.fuzzy, "兼容平翘舌 鼻音和前后鼻音")
        self.traditional = self.toggle(typing, "默认输出繁体", self.options.traditional)
        self.shift = self.toggle(typing, "左 Shift 切换中英文", self.options.shift)

        integration = Adw.PreferencesGroup(title="系统集成")
        page.add(integration)
        self.action_row(integration, "系统输入法框架", "选用 Fcitx5", enable_system, "首次设置后需注销并重新登录")
        if os.environ.get("XDG_SESSION_TYPE") == "wayland" and "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower():
            self.action_row(integration, "Wayland 候选窗", "启用", enable_panel, "在 GNOME 中跟随输入光标")

        tryout = Adw.PreferencesGroup(title="试打")
        page.add(tryout)
        entry = Gtk.Entry(placeholder_text="输入 nihao 或 zz", margin_top=6, margin_bottom=6)
        tryout.add(entry)
        key_hints = Adw.ActionRow(title="快捷工具", subtitle="zzdate 日期   zztime 时间   zzunit2.5km 单位换算")
        key_hints.set_title_lines(1)
        tryout.add(key_hints)

    def appearance_page(self):
        page = self.add_page("appearance", "外观", "preferences-desktop-appearance-symbolic")
        visual = Adw.PreferencesGroup(title="候选窗外观")
        page.add(visual)
        self.theme = self.combo(visual, "配色", THEMES, self.options.theme)
        self.orientation = self.combo(visual, "候选排列", ("横排", "竖排"), int(self.options.vertical))
        self.page_size = self.combo(visual, "每页候选", tuple(map(str, PAGES)), self.options.page)
        self.theme.connect("notify::selected", self.update_preview)
        self.orientation.connect("notify::selected", self.update_preview)

        sample = Adw.PreferencesGroup(title="外观预览")
        page.add(sample)
        stage = Gtk.Box()
        stage.add_css_class("preview-stage")
        self.sample_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.sample_panel.add_css_class("candidate-panel")
        self.sample_panel.set_halign(Gtk.Align.CENTER)
        self.sample_panel.set_valign(Gtk.Align.CENTER)
        self.sample_panel.set_hexpand(True)
        compose = Gtk.Label(label="qing ning", xalign=0)
        compose.add_css_class("composition")
        self.sample_panel.append(compose)
        self.sample_words = Gtk.Box(spacing=4)
        self.sample_panel.append(self.sample_words)
        for number, word in enumerate(("青柠", "清宁", "庆宁", "晴宁", "卿宁"), 1):
            label = Gtk.Label(label=f"{number}  {word}", xalign=0)
            label.add_css_class("candidate")
            if number == 1:
                label.add_css_class("active")
            self.sample_words.append(label)
        stage.append(self.sample_panel)
        sample.add(stage)

    def update_preview(self, *_):
        theme = self.theme.get_selected()
        dark = theme == 2 or (theme == 0 and self.style_manager.get_dark())
        self.sample_panel.set_css_classes(["candidate-panel", "dark" if dark else "light"])
        vertical = self.orientation.get_selected() == 1
        self.sample_words.set_orientation(Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL)

    def phrases_page(self):
        page = self.add_page("phrases", "短语", "document-edit-symbolic")
        group = Adw.PreferencesGroup(title="快捷短语", description="输入自定义编码后从候选中选择短语 三种拼音方案通用")
        page.add(group)
        add = Gtk.Button(label="新增短语", valign=Gtk.Align.CENTER)
        add.connect("clicked", lambda *_: self.add_phrase("", "", focus=True))
        group.set_header_suffix(add)
        self.phrase_group = group
        self.empty = Gtk.Label(label="还没有快捷短语", height_request=115)
        self.empty.add_css_class("dim-label")
        group.add(self.empty)
        for code, phrase in self.initial_phrases:
            self.add_phrase(code, phrase)

    def add_phrase(self, code, phrase, focus=False):
        row = Adw.ActionRow()
        content = Gtk.Box(spacing=8, hexpand=True)
        key = Gtk.Entry(placeholder_text="编码", text=code, width_chars=9, max_width_chars=12, max_length=32)
        value = Gtk.Entry(placeholder_text="短语内容", text=phrase, hexpand=True, max_length=300)
        key.update_property([Gtk.AccessibleProperty.LABEL], ["短语编码"])
        value.update_property([Gtk.AccessibleProperty.LABEL], ["短语内容"])
        remove = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="删除短语", valign=Gtk.Align.CENTER)
        remove.add_css_class("flat")
        record = (key, value)
        remove.connect("clicked", lambda *_: self.remove_phrase(row, record))
        for widget in (key, value, remove):
            content.append(widget)
        row.add_suffix(content)
        self.phrases.append(record)
        self.phrase_group.add(row)
        self.empty.set_visible(False)
        if focus:
            key.grab_focus()

    def remove_phrase(self, row, record):
        self.phrase_group.remove(row)
        self.phrases.remove(record)
        self.empty.set_visible(not self.phrases)

    def apply(self, *_):
        options = Options(
            scheme=self.scheme.get_selected(),
            theme=self.theme.get_selected(),
            vertical=self.orientation.get_selected() == 1,
            page=self.page_size.get_selected(),
            fuzzy=self.fuzzy.get_active(),
            traditional=self.traditional.get_active(),
            shift=self.shift.get_active(),
        )
        phrases = [(key.get_text().strip(), value.get_text()) for key, value in self.phrases]
        self.run(lambda: self.config.apply(options, phrases))

    def run(self, operation):
        if self.busy:
            return
        self.busy = True
        self.apply_button.set_sensitive(False)
        self.status.set_text("正在处理")

        def call():
            try:
                message = operation()
            except Exception as error:
                GLib.idle_add(self.done, str(error), True)
            else:
                GLib.idle_add(self.done, message, False)

        Thread(target=call).start()

    def done(self, message, failed):
        self.busy = False
        self.apply_button.set_sensitive(not self.load_error)
        self.status.set_text("操作未完成" if failed else message)
        if failed:
            dialog = Gtk.MessageDialog(
                transient_for=self, modal=True, text="操作未完成",
                secondary_text=message, buttons=Gtk.ButtonsType.CLOSE,
            )
            dialog.connect("response", lambda widget, _: widget.close())
            dialog.present()


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id="local.keyboard.lemon", flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        window = self.get_active_window()
        if window is None:
            provider = Gtk.CssProvider()
            provider.load_from_path(str(RESOURCES / "style.css"))
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            window = SettingsWindow(self)
        window.present()


if __name__ == "__main__":
    raise SystemExit(Application().run())
