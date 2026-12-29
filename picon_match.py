# -*- coding: utf-8 -*-
"""Opt-in SRP additions and individually approved replacements for AIO bouquets."""
import fcntl
import glob
import hashlib
import io
import json
import os
import re
import shutil
import stat
import tempfile
import time
from collections import defaultdict

if __package__:
    from . import aio_channels, storage
else:  # standalone tests
    import aio_channels
    import storage


def _reference(ref):
    # Only the ten numeric Enigma2 fields may become a file name. Never use a URL.
    p = ref.split(":", 10)[:10]
    if (len(p) != 10 or p[0] not in ("1", "4097", "5001", "5002", "8193", "8739")
            or p[1] != "0" or not all(re.fullmatch(r"[a-fA-F0-9]{1,8}", x) for x in p)
            or not int(p[2], 16) or not int(p[3], 16)):
        return None
    return "_".join("%X" % int(x, 16) for x in p) + ".png"


def _local_ids(path, raw):
    try:
        with open(path + ".aio.json", "rb") as src:
            data = json.loads(src.read(4 * 1024 * 1024 + 1).decode("utf-8"))
        if (data.get("version") != 1 or data.get("bouquet") != os.path.basename(path)
                or data.get("sha256") != hashlib.sha256(raw).hexdigest()):
            return {}
        ids = {}
        for record in data["channels"]:
            key = _reference(record["ref"])
            if key and record.get("id"):
                if key in ids and ids[key] != record["id"]:
                    return {}
                ids[key] = record["id"]
        return ids
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def _service_names(root):
    # lamedb and lamedb5 use decimal service types and a different field order.
    result = {}
    for filename in ("lamedb", "lamedb5"):
        try:
            src = open(os.path.join(root, filename), encoding="utf-8", errors="replace")
        except OSError:
            continue
        with src:
            v5 = "/5/" in src.readline()
            in_services = v5
            for line in src:
                if not in_services:
                    in_services = line.strip() == "services"
                    continue
                if v5:
                    if not line.startswith("s:"):
                        continue
                    header, sep, title = line[2:].partition(',"')
                    if not sep:
                        continue
                    title = title.split('"', 1)[0]
                else:
                    if line.strip() == "end":
                        break
                    header = line
                    title = next(src, "")
                    next(src, "")
                fields = header.strip().split(":")
                if len(fields) >= 5 and re.fullmatch(r"[0-9]{1,5}", fields[4]):
                    key = _reference("1:0:%X:%s:%s:%s:%s:0:0:0:" % (
                        int(fields[4]), fields[0], fields[2], fields[3], fields[1]))
                    if key:
                        result[key] = title.strip()
    return result


def bouquets(root="/etc/enigma2"):
    items = []
    for path in sorted(glob.glob(os.path.join(root, "userbouquet.*.tv"))):
        if not os.path.isfile(path) or os.path.islink(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as src:
                line = src.readline(1024).strip()
            title = line[6:].strip() if line.startswith("#NAME ") else os.path.basename(path)
            items.append((title, path))
        except OSError:
            continue
    return sorted(items, key=lambda x: x[0].lower())


def _services(path, names):
    with open(path, "rb") as src:
        raw = src.read(12 * 1024 * 1024 + 1)
    if len(raw) > 12 * 1024 * 1024:
        raise IOError("Bukiet przekracza 12 MiB")
    ids = _local_ids(path, raw)
    lines = raw.decode("utf-8", "replace").splitlines()
    for i, line in enumerate(lines):
        if not line.startswith("#SERVICE "):
            continue
        key = _reference(line[9:].strip())
        if not key:
            continue
        title = names.get(key, "")
        if i + 1 < len(lines) and lines[i + 1].startswith("#DESCRIPTION "):
            title = lines[i + 1][13:].strip() or title
        if title and len(title) < 201 and "://" not in title and "%3a//" not in title.lower():
            yield key, title, ids.get(key, "")


def _directory(target):
    path = target["path"]
    if target.get("id", "").startswith("ext:") and target["id"][4:] not in storage._mount_points():
        raise IOError("Odłączono nośnik")
    if os.path.islink(path) or (os.path.lexists(path) and not os.path.isdir(path)):
        raise IOError("Wybierz bezpośrednio katalog piconów na właściwym nośniku.")
    return os.path.realpath(path)


def _stamp(path):
    if not os.path.lexists(path):
        return None
    # Do not follow external links or replace an entire group of linked picons.
    if os.path.islink(path) and not os.path.realpath(path).startswith(os.path.dirname(path) + os.sep):
        raise IOError("Dowiązanie poza katalogiem")
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_size > 4 * 1024 * 1024:
        raise IOError("Nieobsługiwany plik")
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns,
            os.readlink(path) if os.path.islink(path) else "")


def _query(title):
    # AIO international bouquets mark a country after the channel name, e.g. [DE].
    match = re.search(r"\s+\[([A-Z]{2})\]$", title)
    return (title[:match.start()], match.group(1)) if match else (title, "")


def scan(target, selected="", root="/etc/enigma2", country=""):
    live = _directory(target)
    names = _service_names(root)
    groups = defaultdict(set)
    wanted = set()
    for _, path in bouquets(root):
        for key, title, aid in _services(path, names):
            groups[key].add((title, aid))
            if not selected or path == selected:
                wanted.add(key)
    if not wanted:
        return [], 0
    # Even for one bouquet, catch conflicting uses of its SRP in other bouquets.
    entries = [item for key in wanted for item in groups[key]]
    index = aio_channels.load_index(list(set(_query(t)[0] for t, _ in entries)),
                                    ids=list(set(i for _, i in entries if i)))
    records = []
    for key in sorted(wanted):
        versions = sorted(groups[key])
        hits = []
        for title, aid in versions:
            base, tag = _query(title)
            if tag and country and tag != country:
                break
            hits.append(index.find(base, channel_id=aid, country=tag or country))
        if len(hits) != len(versions):
            continue
        if any(not hit or hit.get("closed") or hit.get("replaced_by") for hit in hits):
            continue
        if len(set(hit["id"] for hit in hits)) != 1 or len(set(i for t, i in versions if i)) > 1:
            continue
        # Prefer an exact, checksum-bound feed ID over a descriptive title.
        i = next((i for i, item in enumerate(versions) if item[1]), 0)
        title, aid = versions[i]
        urls = list(dict.fromkeys(u for u in hits[i].get("logos", [])
                                  if isinstance(u, str) and u.startswith("https://")))
        if not urls:
            continue
        path = os.path.join(live, key)
        try:
            stamp = _stamp(path)
        except OSError:
            continue
        records.append(dict(name=title, id=aid or hits[i]["id"], key=key, path=path,
                            stamp=stamp, urls=urls))
    records.sort(key=lambda r: (bool(r["stamp"]), r["name"].casefold(), r["key"]))
    return records, len(wanted) - len(records)


def require_image():
    try:
        from PIL import Image
        return Image
    except ImportError:
        raise IOError("Ta opcja wymaga Pillow (python3-pillow lub python3-pil).")


def render(data, allow_mono=False):
    """Produce a bounded, transparent PNG. No tint, stretch or background removal."""
    Image = require_image()
    if not 0 < len(data) <= 4 * 1024 * 1024:
        raise ValueError("Rozmiar logo")
    if not data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF")):
        raise ValueError("Format logo")
    with Image.open(io.BytesIO(data)) as original:
        w, h = original.size
        if original.format not in ("PNG", "JPEG", "WEBP") or not 0 < w * h <= 3000000:
            raise ValueError("Format lub wymiary logo")
        pic = original.convert("RGBA")
    rect = pic.getchannel("A").getbbox()
    if not rect:
        raise ValueError("Puste logo")
    pic = pic.crop(rect)
    scale = min(210.0 / pic.width, 122.0 / pic.height)
    pic = pic.resize((max(1, round(pic.width * scale)), max(1, round(pic.height * scale))),
                     getattr(Image, "Resampling", Image).LANCZOS)
    if not allow_mono:
        pixels = pic.get_flattened_data() if hasattr(pic, "get_flattened_data") else pic.getdata()
        chroma = sum(1 for r, g, b, a in pixels if a > 80 and max(r, g, b) - min(r, g, b) >= 22)
        if chroma < 8:
            raise ValueError("Logo monochromatyczne")
    canvas = Image.new("RGBA", (220, 132))
    canvas.paste(pic, ((220 - pic.width) // 2, (132 - pic.height) // 2))
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def preview(row, start=0):
    # Fetch only on demand. Ignore broken or purely monochrome alternatives.
    urls = row["urls"]
    for step in range(min(3, len(urls))):
        n = (start + step) % len(urls)
        try:
            return render(aio_channels.fetch_logo(urls[n])), n
        except (OSError, ValueError, SyntaxError):
            continue
    raise IOError("Brak dostępnej kolorowej wersji PNG, JPEG lub WebP.")


def _backup_root(live):
    return os.path.join(os.path.dirname(live), "." + os.path.basename(live) + ".aio-backups")


def apply(target, chosen):
    """Commit only the exact PNGs viewed and selected, rollback if a write fails."""
    live = _directory(target)
    if not chosen or len(set(row["key"] for row, _ in chosen)) != len(chosen):
        raise ValueError("Pusty lub powielony wybór.")
    for row, image in chosen:
        key = row["key"]
        if (not re.fullmatch(r"[0-9A-F]{1,8}(?:_[0-9A-F]{1,8}){9}\.png", key)
                or os.path.join(live, key) != row["path"]):
            raise ValueError("Nieprawidłowa ścieżka piconu")
        if not image.startswith(b"\x89PNG\r\n\x1a\n") or len(image) > 256 * 1024:
            raise ValueError("Nieprawidłowy podgląd")
    parent, name = os.path.split(live)
    lock = os.path.join(parent, "." + name + ".piconupdater.lock")
    with open(lock, "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if _directory(target) != live:
            raise IOError("Zmiana nośnika")
        need = sum(len(data) + (row["stamp"][2] if row["stamp"] else 0) + 16384
                   for row, data in chosen)
        if storage.free_space(parent) < need:
            raise IOError("Za mało miejsca na picony i kopię.")
        os.makedirs(live, exist_ok=True)
        for row, _ in chosen:
            if _stamp(row["path"]) != row["stamp"]:
                raise IOError("Plik zmienił się po podglądzie. Ponów skanowanie.")
        backup = ""
        if any(row["stamp"] for row, _ in chosen):
            root = _backup_root(live)
            if os.path.islink(root):
                raise IOError("Nieprawidłowy katalog kopii")
            os.makedirs(root, mode=0o700, exist_ok=True)
            backup = tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=root)
        with tempfile.TemporaryDirectory(prefix=".aio-new-", dir=live) as stage:
            for row, data in chosen:
                if row["stamp"]:
                    shutil.copy2(row["path"], os.path.join(backup, row["key"]))
                with open(os.path.join(stage, row["key"]), "xb") as dst:
                    dst.write(data)
                    dst.flush()
                    os.fsync(dst.fileno())
            written = []
            try:
                for row, _ in chosen:
                    if _stamp(row["path"]) != row["stamp"] or _directory(target) != live:
                        raise IOError("Zmiana pliku lub nośnika. Ponów skanowanie.")
                    os.replace(os.path.join(stage, row["key"]), row["path"])
                    written.append(row)
            except Exception:
                for row in reversed(written):
                    if not row["stamp"]:
                        os.unlink(row["path"])
                    else:
                        tmp = os.path.join(stage, row["key"])
                        if row["stamp"][-1]:
                            os.symlink(row["stamp"][-1], tmp)
                        else:
                            shutil.copy2(os.path.join(backup, row["key"]), tmp)
                        os.replace(tmp, row["path"])
                raise
        return backup
