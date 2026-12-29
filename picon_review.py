# -*- coding: utf-8 -*-
"""Review individual picons without invoking the full-set installer."""
import os
import queue
import tempfile
import threading
import time

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Pixmap import Pixmap
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from enigma import eTimer, getDesktop, loadPNG

from . import picon_match as pm


def _skin():
    width = min(1020, max(640, getDesktop(0).size().width() - 50))
    height = min(596, max(478, getDesktop(0).size().height() - 50))
    left = width - 260
    size = 17 if width < 800 else 20
    key = (width - 30) // 4
    return """
    <screen name="AIOPiconReview" position="center,center" size="{w},{h}" title="PiconUpdater • AIO" backgroundColor="#0B0F14">
      <widget name="summary" position="15,8" size="{full},32" font="Regular;{size}" foregroundColor="#00C2FF" transparent="1"/>
      <widget name="list" position="15,48" size="{lw},{lh}" itemHeight="32" font="Regular;{size}" scrollbarMode="showOnDemand" backgroundColor="#121824" backgroundColorSelected="#155681" foregroundColor="#E4ECF5" foregroundColorSelected="#FFFFFF"/>
      <widget name="before" position="{left},42" size="240,25" font="Regular;18" halign="center" transparent="1" foregroundColor="#B3C4D0"/>
      <widget name="old" position="{image},70" size="220,132" alphatest="blend"/>
      <widget name="after" position="{left},207" size="240,25" font="Regular;18" halign="center" transparent="1" foregroundColor="#00C2FF"/>
      <widget name="new" position="{image},234" size="220,132" alphatest="blend"/>
      <widget name="detail" position="15,{dy}" size="{full},50" font="Regular;17" foregroundColor="#D7DEE9" transparent="1"/>
      <widget name="red" position="15,{ky}" size="{k},34" font="Regular;{ks}" halign="center" valign="center" foregroundColor="#FFFFFF" backgroundColor="#9F2828"/>
      <widget name="green" position="{x1},{ky}" size="{k},34" font="Regular;{ks}" halign="center" valign="center" foregroundColor="#FFFFFF" backgroundColor="#187442"/>
      <widget name="yellow" position="{x2},{ky}" size="{k},34" font="Regular;{ks}" halign="center" valign="center" foregroundColor="#FFFFFF" backgroundColor="#896405"/>
      <widget name="blue" position="{x3},{ky}" size="{k},34" font="Regular;{ks}" halign="center" valign="center" foregroundColor="#FFFFFF" backgroundColor="#1556A8"/>
    </screen>""".format(w=width, h=height, full=width-30, size=size, left=left, image=left+10,
                        lw=left-25, lh=height-156, dy=height-104, ky=height-45,
                        k=key-4, x1=15+key, x2=15+key*2, x3=15+key*3, ks=size-1)


def _worker(out, task, args, ticket):
    try:
        out.put((ticket, task(*args), None))
    except Exception as exc:
        out.put((ticket, None, str(exc)))


def _images(row, variant, already):
    old = None
    if row["stamp"]:
        try:
            with open(row["path"], "rb") as f:
                old = pm.render(f.read(4 * 1024 * 1024 + 1), allow_mono=True)
        except Exception:
            pass
    if already:
        return old, already, None
    try:
        return old, pm.preview(row, variant), None
    except Exception as exc:
        return old, None, str(exc)


class AIOPiconReview(Screen):
    skin = _skin()

    def __init__(self, session, target, bouquet, lang, country=""):
        Screen.__init__(self, session)
        self.pl = lang == "pl"
        self.target, self.bouquet, self.country = target, bouquet, country
        self.rows, self.visible, self.chosen = [], [], {}
        self.mode = self.skipped = self.serial = 0
        self.task = self.ready = self.due = None
        self.jobs = queue.Queue()
        self.temp = tempfile.TemporaryDirectory(prefix="aio-picons-")
        self["list"] = MenuList([])
        self["summary"] = Label(self.tr("Sprawdzam bukiety…", "Checking bouquets…"))
        self["before"] = Label("")
        self["after"] = Label("AIO • 220 × 132")
        self["detail"] = Label(target["path"])
        self["old"], self["new"] = Pixmap(), Pixmap()
        self["red"] = Label(self.tr("Wróć", "Back"))
        self["green"] = Label(self.tr("Zapisz wybór", "Save selected"))
        self["yellow"] = Label(self.tr("Inny wariant", "Next variant"))
        self["blue"] = Label(self.tr("Filtr", "Filter"))
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
            "cancel": self.leave, "red": self.leave, "green": self.confirm, "ok": self.toggle,
            "yellow": self.variant, "blue": self.filter_rows,
            "up": self["list"].up, "down": self["list"].down,
            "left": self["list"].pageUp, "right": self["list"].pageDown,
        }, -1)
        self["list"].onSelectionChanged.append(self.changed)
        self.timer = eTimer()
        self.timer.callback.append(self.poll)
        self.onLayoutFinish.append(self.begin)
        self.onClose.append(self.stop)

    def tr(self, pl, en):
        return pl if self.pl else en

    def begin(self):
        self.timer.start(100, False)
        self.run("scan", pm.scan, self.target, self.bouquet, "/etc/enigma2", self.country)

    def stop(self):
        self.timer.stop()
        self.temp.cleanup()

    def leave(self):
        if self.task == "save":
            return
        if self.chosen:
            self.session.openWithCallback(lambda answer=None: self.close() if answer else None,
                                          MessageBox, self.tr("Porzucić wybór?", "Discard selection?"),
                                          MessageBox.TYPE_YESNO, default=False)
        else:
            self.close()

    def run(self, task, fn, *args):
        self.task = task
        t = threading.Thread(target=_worker, args=(self.jobs, fn, args, self.serial))
        t.daemon = True
        t.start()

    def current(self):
        i = self["list"].getSelectionIndex()
        return self.visible[i] if 0 <= i < len(self.visible) else None

    def refresh(self):
        self.visible = [row for row in self.rows
                        if self.mode == 0 or bool(row["stamp"]) == (self.mode == 2)]
        labels = []
        for row in self.visible:
            flag = "[✓]" if row["key"] in self.chosen else "[  ]"
            kind = self.tr("zmiana", "replace") if row["stamp"] else self.tr("brak", "add")
            labels.append("%s  %s  •  %s" % (flag, row["name"], kind))
        self["list"].setList(labels)
        self.update_summary()

    def update_summary(self):
        mode = (self.tr("Wszystkie", "All"), self.tr("Braki", "Missing"),
                self.tr("Istniejące", "Existing"))[self.mode]
        self["summary"].setText((self.country + " " if self.country else "") + self.tr("%s %d   •   Wybrano %d   •   Pominięto %d   •   OK = wybierz",
                                          "%s %d   •   Selected %d   •   Skipped %d   •   OK = select")
                                % (mode, len(self.visible), len(self.chosen), self.skipped))

    def filter_rows(self):
        if self.task in ("save", "scan"):
            return
        self.mode = (self.mode + 1) % 3
        self.refresh()
        self.changed()

    def changed(self, variant=0):
        if self.task in ("save", "scan"):
            return
        self.serial += 1
        self.ready = self.due = None
        for key in ("old", "new"):
            self[key].hide()
        row = self.current()
        if not row:
            self["before"].setText("")
            self["detail"].setText(self.tr("Brak pasujących piconów. Zmień filtr lub bukiet.",
                                            "No matching picons. Change filter or bouquet."))
            return
        self["before"].setText(self.tr("Obecny", "Current") if row["stamp"]
                               else self.tr("Brak piconu", "No picon"))
        self["detail"].setText(self.tr("Pobieram podgląd…", "Fetching preview…"))
        self.next_variant = variant + 1
        self.due = time.monotonic() + 0.3, row, variant

    def variant(self):
        row = self.current()
        if row and row["key"] not in self.chosen and len(row["urls"]) > 1:
            self.changed(getattr(self, "next_variant", 1) % len(row["urls"]))

    def show_image(self, name, data):
        if not data:
            return False
        path = os.path.join(self.temp.name, name + ".png")
        with open(path, "wb") as dst:
            dst.write(data)
        pix = loadPNG(path)
        if pix is None:
            return False
        self[name].instance.setPixmap(pix)
        self[name].show()
        return True

    def poll(self):
        try:
            if self.task:
                ticket, result, error = self.jobs.get_nowait()
                task, self.task = self.task, None
                if task == "preview" and ticket != self.serial:
                    return
                if error is not None:
                    self["detail"].setText(error)
                    if task != "preview":
                        self.session.openWithCallback(lambda *a: self.close(), MessageBox, error, MessageBox.TYPE_ERROR)
                    return
                if task == "scan":
                    self.rows, self.skipped = result
                    self.refresh()
                    self.changed()
                elif task == "save":
                    text = self.tr("Zapisano %d piconów.", "Saved %d picons.") % len(self.chosen)
                    if result:
                        text += self.tr("\nKopia poprzednich plików\n", "\nBackup of previous files\n") + result
                    self.session.openWithCallback(lambda *a: self.close(), MessageBox, text, MessageBox.TYPE_INFO)
                else:
                    old, pair, error = result
                    row = self.current()
                    if row["stamp"] and not self.show_image("old", old):
                        self["detail"].setText(self.tr("Nie można pokazać oryginału. Plik chroniony.",
                                                        "Cannot preview original. File protected."))
                        return
                    if not pair or not self.show_image("new", pair[0]):
                        self["detail"].setText(error or self.tr("Błąd obrazu", "Image error"))
                        return
                    self.ready = pair
                    self.next_variant = pair[1] + 1
                    self["detail"].setText("%s  •  %s  •  %d/%d\n%s" % (
                        row["name"][:36], row["id"], pair[1]+1, len(row["urls"]), row["key"]))
            elif self.due and time.monotonic() >= self.due[0]:
                _, row, variant = self.due
                self.due = None
                self.next_variant = variant + 3
                self.run("preview", _images, row, variant, self.chosen.get(row["key"]))
        except queue.Empty:
            return
        except Exception as exc:
            self.ready = None
            self["detail"].setText(str(exc))

    def toggle(self):
        row = self.current()
        if not self.ready or not row or self.task:
            return
        key = row["key"]
        if key in self.chosen:
            del self.chosen[key]
        else:
            self.chosen[key] = self.ready
        idx = self["list"].getSelectionIndex()
        self.refresh()
        self["list"].moveToIndex(idx)
        self.changed()

    def confirm(self):
        if self.task == "save":
            return
        if not self.chosen:
            self["detail"].setText(self.tr("Po podglądzie zaznacz picon przyciskiem OK.",
                                            "After preview, press OK to select a picon."))
            return
        items = [(row, self.chosen[row["key"]][0]) for row in self.rows if row["key"] in self.chosen]
        replace = sum(bool(row["stamp"]) for row, _ in items)
        msg = self.tr("Dodać %d i zastąpić %d piconów?\n%s\nZastępowane pliki otrzymają kopię.",
                      "Add %d and replace %d picons?\n%s\nReplaced files will be backed up.")
        # Do not let a pending preview job overlap the write queue.
        if self.task:
            self["detail"].setText(self.tr("Poczekaj na podgląd.", "Please wait for the preview."))
            return
        self.due = None
        self.session.openWithCallback(lambda ok=None: self.save(items) if ok else self.changed(),
                                      MessageBox, msg % (len(items)-replace, replace, self.target["path"]),
                                      MessageBox.TYPE_YESNO, default=False)

    def save(self, items):
        self.ready = self.due = None
        self["detail"].setText(self.tr("Zapisuję picony…", "Saving picons…"))
        self.run("save", pm.apply, self.target, items)
