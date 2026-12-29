#!/bin/sh
# PiconUpdater – safe GitHub installer/updater
# Public installation command remains unchanged:
# wget -qO - https://raw.githubusercontent.com/OliOli2013/PiconUpdater/main/installer.sh | /bin/sh

set -e

PLUGIN_PATH="/usr/lib/enigma2/python/Plugins/Extensions/PiconUpdater"
PLUGIN_PARENT="${PLUGIN_PATH%/PiconUpdater}"
REPO_URL="https://github.com/OliOli2013/PiconUpdater/archive/refs/heads/main.zip"
TMP_BASE=""
WORK=""
LOCK="/tmp/piconupdater-install.lock"
LOCKED=0
COMMITTED=0

say() { echo "[PiconUpdater] $*"; }

cleanup() {
    trap '' HUP INT TERM
    if [ "$COMMITTED" != 1 ] && [ -n "$WORK" ] && [ -d "$WORK/old" ]; then
        say "Przywracanie poprzedniej wersji..."
        if [ -e "$PLUGIN_PATH" ]; then
            mv "$PLUGIN_PATH" "$WORK/failed" || WORK=""
        fi
        if [ -n "$WORK" ]; then
            mv "$WORK/old" "$PLUGIN_PATH" || WORK=""
        fi
        if [ -z "$WORK" ]; then
            say "Przywróć ręcznie poprzednią wersję z $BACKUP."
        fi
    fi
    [ -z "$WORK" ] || rm -rf "$WORK"
    [ -z "$TMP_BASE" ] || rm -rf "$TMP_BASE"
    [ "$LOCKED" != 1 ] || rmdir "$LOCK"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

say "Instalator PiconUpdater by Paweł Pawełek"
mkdir "$LOCK" || { say "Nie można założyć blokady. Sprawdź, czy instalator już działa."; exit 1; }
LOCKED=1
TMP_BASE=$(mktemp -d /tmp/piconupdater-install.XXXXXX)
TMP_ZIP="$TMP_BASE/main.zip"
TMP_EXTRACT="$TMP_BASE/extract"
mkdir -p "$TMP_EXTRACT" "$PLUGIN_PARENT"
if [ -L "$PLUGIN_PATH" ] || { [ -e "$PLUGIN_PATH" ] && [ ! -d "$PLUGIN_PATH" ]; }; then
    say "Katalog wtyczki jest dowiązaniem lub plikiem. Instalacja przerwana."
    exit 1
fi
WORK=$(mktemp -d "$PLUGIN_PARENT/.PiconUpdater.XXXXXX")
STAGE="$WORK/new"
BACKUP="$WORK/old"

say "Pobieranie najnowszej wersji z GitHub..."
if command -v wget >/dev/null 2>&1; then
    wget -q -O "$TMP_ZIP" "$REPO_URL" || {
        say "Błąd pobierania HTTPS. Sprawdź połączenie, zegar tunera i certyfikaty CA."
        exit 1
    }
elif command -v curl >/dev/null 2>&1; then
    curl -fL --proto '=https' --proto-redir '=https' --connect-timeout 20 --max-time 120 -o "$TMP_ZIP" "$REPO_URL"
else
    say "BŁĄD: brak wget i curl."
    exit 1
fi

[ -s "$TMP_ZIP" ] || { say "BŁĄD: pobrany plik jest pusty."; exit 1; }
command -v python3 >/dev/null 2>&1 || { say "BŁĄD: wymagany Python 3."; exit 1; }

say "Walidacja i bezpieczne rozpakowanie..."
python3 - "$TMP_ZIP" "$TMP_EXTRACT" <<'PY'
import os, sys, zipfile
archive, out = sys.argv[1], sys.argv[2]
root = "PiconUpdater-main/"
required = {"__init__.py", "plugin.py", "ui.py", "catalog.py", "storage.py", "picon_match.py", "picon_review.py", "aio_channels.py", "version", "installer.sh"}
seen = set()
with zipfile.ZipFile(archive, "r") as zf:
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if not name.startswith(root):
            continue
        rel = name[len(root):].lstrip("/")
        if not rel or rel.endswith("/"):
            continue
        norm = os.path.normpath(rel)
        if norm.startswith("..") or os.path.isabs(norm):
            raise SystemExit("unsafe ZIP path: %s" % rel)
        dst = os.path.join(out, norm)
        parent = os.path.dirname(dst)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        with zf.open(info, "r") as src, open(dst, "wb") as f:
            while True:
                chunk = src.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
        seen.add(norm)
missing = required - seen
if missing:
    raise SystemExit("missing required files: %s" % ", ".join(sorted(missing)))
# Validate syntax without compileall/py_compile – some stripped images do not ship them.
for name in ("__init__.py", "plugin.py", "ui.py", "catalog.py", "storage.py", "picon_match.py", "picon_review.py", "aio_channels.py"):
    path = os.path.join(out, name)
    if os.path.exists(path):
        with open(path, "rb") as f:
            compile(f.read(), path, "exec")
print("validated")
PY

say "Przygotowanie nowej wersji..."
mkdir -p "$STAGE"
for name in __init__.py plugin.py ui.py catalog.py storage.py picon_match.py picon_review.py aio_channels.py version icon.png catalog_fallback.json custom_sources.json LICENSE changelog README.md THIRD_PARTY.md installer.sh; do
    if [ -e "$TMP_EXTRACT/$name" ]; then
        cp -a "$TMP_EXTRACT/$name" "$STAGE/"
    fi
done
for name in assets previews_local; do
    if [ -d "$TMP_EXTRACT/$name" ]; then
        cp -a "$TMP_EXTRACT/$name" "$STAGE/"
    fi
done

for required in __init__.py plugin.py ui.py catalog.py storage.py picon_match.py picon_review.py aio_channels.py version; do
    [ -f "$STAGE/$required" ] || { say "BŁĄD: brak $required w stagingu."; exit 1; }
done
[ -s "$STAGE/version" ] || { say "Brak numeru wersji."; exit 1; }
chmod 755 "$STAGE"
find "$STAGE" -type f -exec chmod 644 {} \; 2>/dev/null || true
chmod 755 "$STAGE/installer.sh" 2>/dev/null || true

say "Podmiana wtyczki z możliwością rollback..."
if [ -d "$PLUGIN_PATH" ]; then
    mv "$PLUGIN_PATH" "$BACKUP"
fi
mv "$STAGE" "$PLUGIN_PATH"
COMMITTED=1
sync 2>/dev/null || true

say "Instalacja zakończona: $(cat "$PLUGIN_PATH/version" 2>/dev/null || echo 'nowa wersja')"
say "Uruchom ponownie GUI Enigma2, aby użyć nowej wersji."
exit 0
