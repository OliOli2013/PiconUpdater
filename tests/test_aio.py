# -*- coding: utf-8 -*-
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import picon_match as pm

SAT = "1:0:19:123:1:13E:820000:0:0:0:"
IPTV = "4097:0:1:CE69:B310:A10:0:0:0:0:"
MONO = (ROOT / 'previews/Discovery.png').read_bytes()
COLOUR = (ROOT / 'previews/TVP1.png').read_bytes()


class AIOTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dst = self.root / "picon"
        self.dst.mkdir()
        self.target = {"id":"flash", "path": str(self.dst)}
        self.sat = self.dst / pm._reference(SAT)
        self.iptv = self.dst / pm._reference(IPTV)
        self.b = self.root / "userbouquet.aio.tv"
        self.b.write_text("#NAME AIO\n#SERVICE " + SAT + "\n#DESCRIPTION TVP 1 HD\n"
                          "#SERVICE " + IPTV + "https%3a//example.org/test\n#DESCRIPTION Test [DE]\n")
        self.index = pm.aio_channels.Index()
        self.add("TVP1.pl", "TVP 1")
        self.add("Test.de", "Test")
        self.add("Test.us", "Test")
        m = patch.object(pm.aio_channels, "load_index", return_value=self.index)
        self.load = m.start()
        self.addCleanup(m.stop)

    def add(self, aid, title, **args):
        row = dict(name=title, id=aid, country=aid[-2:].upper(), aliases=[],
                   logos=["https://example.org/a.png"], feeds={"HD":["https://example.org/b.png"]})
        row.update(args)
        self.index.add(row)

    def scan(self, country=""):
        return pm.scan(self.target, str(self.b), str(self.root), country)

    def test_numeric_fields_only_and_country_tag(self):
        rows, skipped = self.scan()
        self.assertEqual(skipped, 0)
        self.assertEqual({r["id"] for r in rows}, {"Test.de","TVP1.pl"})
        self.assertEqual(str(self.iptv.name), "4097_0_1_CE69_B310_A10_0_0_0_0.png")
        self.assertNotIn("example.org", repr(self.load.call_args))
        self.assertEqual(len(self.scan("PL")[0]), 1)
        for ref in ("1:64:1:2:0:0:0:0:0:0:", "4097:0:1:0:0:0:0:0:0:0:", SAT.replace('123','../A')):
            self.assertIsNone(pm._reference(ref))

    def test_lamedb_and_lamedb5(self):
        self.b.write_text("#SERVICE " + SAT + "\n")
        (self.root / "lamedb").write_text("eDVB services /4/\nservices\n0123:00820000:0001:013e:25:0\nTVP 1 HD\np:test\nend\n")
        self.assertEqual(self.scan()[0][0]["id"], "TVP1.pl")
        (self.root / "lamedb").unlink()
        (self.root / "lamedb5").write_text('eDVB services /5/\ns:0123:00820000:0001:013e:25:0,"TVP 1",p:test\n')
        self.assertEqual(self.scan()[0][0]["key"], self.sat.name)

    def test_sidecar_ambiguity_and_conflict(self):
        self.b.write_text(self.b.read_text().replace("Test [DE]", "Test"))
        self.assertEqual(self.scan()[1], 1)
        side = dict(version=1, bouquet=self.b.name, sha256=hashlib.sha256(self.b.read_bytes()).hexdigest(),
                    channels=[dict(ref=IPTV, id="Test.de@HD")])
        Path(str(self.b)+'.aio.json').write_text(json.dumps(side))
        rows, skipped = self.scan()
        self.assertEqual(skipped, 0)
        self.assertEqual(next(r for r in rows if r["key"] == self.iptv.name)["urls"][0],
                         "https://example.org/b.png")
        self.b.write_text(self.b.read_text()+'\n')
        self.assertEqual(self.scan()[1], 1)
        (self.root / 'userbouquet.other.tv').write_text('#SERVICE ' + SAT + '\n#DESCRIPTION Test [US]\n')
        self.assertEqual(self.scan(), ([], 2))

    def test_image_preview_and_filtering(self):
        with patch.object(pm.aio_channels, 'fetch_logo', side_effect=[MONO,COLOUR]):
            data, idx = pm.preview({"urls": ["a","b"]})
        self.assertEqual(idx, 1)
        with pm.require_image().open(io.BytesIO(data)) as im:
            self.assertEqual((im.size, im.mode, im.format), ((220,132), "RGBA", "PNG"))
            self.assertEqual(im.getpixel((0,0))[3], 0)
        for data in (b"<html>", b"\x00"*10, MONO):
            with self.assertRaises(ValueError):
                pm.render(data)

    def test_selected_only_backup_and_recheck(self):
        self.sat.write_bytes(MONO)
        untouched = self.dst / "own.png"
        untouched.write_bytes(b"belongs to viewer")
        rows, _ = self.scan()
        data = pm.render(COLOUR)
        self.assertEqual(self.sat.read_bytes(), MONO)
        self.assertFalse(self.iptv.exists())
        backup = pm.apply(self.target, [(r,data) for r in rows])
        self.assertEqual((Path(backup) / self.sat.name).read_bytes(), MONO)
        self.assertEqual(self.sat.read_bytes(), data)
        self.assertEqual(self.iptv.read_bytes(), data)
        self.assertEqual(untouched.read_bytes(), b"belongs to viewer")
        with self.assertRaises(OSError):
            pm.apply(self.target, [(r,data) for r in rows])

    def test_no_overwrite_after_preview_no_external_links(self):
        self.sat.symlink_to(self.b)
        rows, skipped = self.scan()
        self.assertEqual(skipped, 1)
        self.iptv.write_bytes(MONO)
        with self.assertRaises(OSError):
            pm.apply(self.target, [(rows[0], pm.render(COLOUR))])
        self.assertEqual(self.iptv.read_bytes(), MONO)

    def test_rollback(self):
        self.sat.write_bytes(MONO)
        rows, _ = self.scan()
        original = os.replace
        def fail_second(src,dst):
            if dst == str(self.sat):
                raise OSError("simulated write error")
            original(src,dst)
        with patch.object(os, "replace", side_effect=fail_second), self.assertRaises(OSError):
            pm.apply(self.target, [(r,pm.render(COLOUR)) for r in rows])
        self.assertEqual(self.sat.read_bytes(), MONO)
        self.assertFalse(self.iptv.exists())
