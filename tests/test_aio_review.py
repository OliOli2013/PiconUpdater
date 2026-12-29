"""Remote control paths and actual preview bytes, with a stub Enigma2 session."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))


class Widget:
    def __init__(self, value=None, *args):
        self.text = value
        self.onSelectionChanged = []
        self.instance = self
        self.idx = 0

    def setText(self, text):
        self.text = text

    def setPixmap(self, image):
        self.image = image

    def setList(self, labels):
        self.idx = 0
        self.labels = labels

    def getSelectionIndex(self):
        return self.idx

    def moveToIndex(self, idx):
        self.idx = idx

    def nothing(self):
        pass
    show = hide = up = down = pageUp = pageDown = nothing


class Timer:
    def __init__(self):
        self.callback = []

    def stop(self):
        pass


class Screen(dict):
    def __init__(self, session):
        self.session = session
        self.onLayoutFinish = []
        self.onClose = []

    def close(self):
        for callback in self.onClose:
            callback()


class Review(unittest.TestCase):
    def openWithCallback(self, fn, box, msg, *args, **kwargs):
        self.answer = fn
        self.message = msg
        self.options = kwargs

    def test_require_preview_then_confirm(self):
        mods = {}
        for category, names in (("Screens", ("MessageBox", "Screen")),
                                ("Components", ("ActionMap", "Label", "MenuList", "Pixmap"))):
            mods[category] = types.ModuleType(category)
            for name in names:
                mod = mods[category+"."+name] = types.ModuleType(name)
                setattr(mod, name, Widget if name != "Screen" else Screen)
        Widget.TYPE_INFO, Widget.TYPE_YESNO, Widget.TYPE_ERROR = range(3)
        mods['enigma'] = types.SimpleNamespace(eTimer=Timer, loadPNG=lambda p: Path(p).read_bytes(),
            getDesktop=lambda screen: types.SimpleNamespace(size=lambda: types.SimpleNamespace(width=lambda:1280, height=lambda:720)))
        mods["PiconUpdater"] = types.ModuleType("PiconUpdater")
        mods["PiconUpdater"].__path__ = [str(ROOT)]
        with patch.dict(sys.modules, mods):
            from PiconUpdater.picon_review import AIOPiconReview
            ElementTree.fromstring(AIOPiconReview.skin)
            view = AIOPiconReview(self, {"path": "/picon"}, "", "pl")
            self.addCleanup(view.close)
            row = dict(name="TVP", id="TVP.pl", stamp=None, key="1_0_1_test.png", urls=["a","b"])
            view.rows = [row]
            view.refresh()
            view.changed()
            view.toggle()
            self.assertFalse(view.chosen)
            view.task = "preview"
            view.jobs.put((view.serial-1,(None,(b"stale",0),None),None))
            view.poll()
            self.assertIsNone(view.ready)
            view.task = "preview"
            image = (ROOT / 'previews/TVP1.png').read_bytes()
            view.jobs.put((view.serial,(None,(image,1),None),None))
            view.poll()
            self.assertEqual(view["new"].image, image)
            view.toggle()
            view.confirm()
            self.assertFalse(self.options["default"])
            self.answer(False)
            self.assertIsNone(view.task)
            view.confirm()
            with patch.object(view, "run") as run:
                self.answer(True)
                self.assertEqual(run.call_args.args[0], "save")
                self.assertEqual(run.call_args.args[-1], [(row, image)])
