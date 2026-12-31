#!/usr/bin/env python3
"""Fix pack for Final Fantasy Tactics Recompiled v0.1.0.

  python3 install_fixes.py [GAME FOLDER]          install
  python3 install_fixes.py [GAME FOLDER] --undo   put everything back

Needs Python 3.8 or newer and a copy of the game that is already set up.
It changes three text files, rebuilds the game with the kit's own tools, and
never touches saves or the disc. The originals go to "fix-pack-backup" inside
the game folder.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parent
GAME_VERSION = "0.1.0"
EXE = "Final_Fantasy_Tactics_Recompiled" + (".exe" if os.name == "nt" else "")
BUILD = "build-release"
BACKUP = "fix-pack-backup"
SETTINGS = BUILD + "/settings.toml"
MODS = BUILD + "/mods/state.toml"
FIXES = [
    ("Save freeze", "1-save-freeze.patch"),
    ("Keyboard settings on Mac and Linux", "2-keyboard-mac-linux.patch"),
    ("Widescreen in story scenes", "3-widescreen-scenes.patch"),
]
SHARP = {"renderer": '"opengl"', "supersampling": "4"}
UNSET = {"renderer": '"software"', "supersampling": "1"}  # v0.1.0's own values
WIDE = ("fft.presentation.widescreen", "widescreen")
CD = ("psx.enhancement.cd-speed", "cd-speed")


class Stop(Exception):
    """A problem to show the player, with nothing half done."""


def write(path, data):
    """Replace a file in one step, so an interruption cannot leave half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".fixpack-tmp")
    tmp.write_bytes(data)
    if path.exists():
        os.chmod(tmp, path.stat().st_mode & 0o777)
    os.replace(tmp, path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


# ---- the three fixes -------------------------------------------------------

def read_patch(name):
    """Return (file, [(old text, new text)]) from a one-file patch."""
    target, hunks = None, []
    for line in (PACK / "patches" / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("--- "):
            continue
        if line.startswith("+++ "):
            target = line[4:].split("/", 1)[1]
        elif line.startswith("@@"):
            hunks.append(([], []))
        elif hunks:
            if line[:1] != "+":
                hunks[-1][0].append(line[1:])
            if line[:1] != "-":
                hunks[-1][1].append(line[1:])
    return target, [("\n".join(o) + "\n", "\n".join(n) + "\n") for o, n in hunks]


def patched(raw, hunks, name):
    """The fixed file, or None when it already has the fix."""
    text = raw.decode("utf-8")
    windows = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if all(text.count(new) == 1 for _, new in hunks):
        return None
    for old, new in hunks:
        if text.count(old) != 1:
            raise Stop("%s does not look like the v%s original, so nothing was changed."
                       % (name, GAME_VERSION))
        text = text.replace(old, new)
    return (text.replace("\n", "\r\n") if windows else text).encode("utf-8")


# ---- settings --------------------------------------------------------------

def set_video(text, values):
    """Set keys in the [video] section of settings.toml, keeping the rest."""
    lines = text.splitlines()
    at = next((i for i, l in enumerate(lines) if l.strip() == "[video]"), None)
    if at is None:
        lines += ["", "[video]"] if lines else ["[video]"]
        at = len(lines) - 1
    for key, value in values.items():
        end = next((i for i in range(at + 1, len(lines))
                    if lines[i].lstrip().startswith("[")), len(lines))
        hit = next((i for i in range(at + 1, end)
                    if re.match(r"\s*%s\s*=" % key, lines[i])), None)
        if hit is None:
            lines.insert(at + 1, "%s = %s" % (key, value))
        else:
            lines[hit] = re.sub(r"=.*", lambda m: "= " + value, lines[hit], count=1)
    return "\n".join(lines) + "\n"


def get_video(text, key):
    """The value of a key in [video], or None."""
    section = re.search(r"(?ms)^\s*\[video\]\s*$(.*?)(?=^\s*\[|\Z)", text)
    hit = section and re.search(r"(?m)^\s*%s\s*=\s*(.*?)\s*$" % key, section.group(1))
    return hit.group(1) if hit else None


def mod_parts(text):
    return re.split(r"(?m)^(?=\[\[)", text or "format_version = 2\n\n")


def belongs(part, table, package):
    key = "id" if table == "package" else "package_id"
    return part.startswith("[[%s]]" % table) and \
        re.search(r'(?m)^%s\s*=\s*"%s"' % (key, re.escape(package)), part)


def turn_on(text, mod, values=None):
    """Switch a mod on in mods/state.toml, keeping every other mod as it is."""
    package, feature = mod
    parts = mod_parts(text)
    if not any(belongs(p, "package", package) for p in parts):
        parts.insert(1, '[[package]]\nid = "%s"\nversion = "1.0.0"\n\n' % package)
    parts = [p for p in parts if not belongs(p, "feature", package)]
    block = '[[feature]]\npackage_id = "%s"\nid = "%s"\nenabled = true\n' % (package, feature)
    if values:
        block += "[feature.values]\n" + "".join('%s = "%s"\n' % v for v in values.items())
    if not parts[-1].endswith("\n\n"):
        parts[-1] = parts[-1].rstrip("\n") + "\n\n"
    return "".join(parts) + block


def restore_mods(text, before):
    """Put our two mods back to how they were, keeping every other mod."""
    ours = (WIDE[0], CD[0])
    parts = [p.rstrip("\n") + "\n\n" for p in mod_parts(text)
             if not any(belongs(p, t, o) for t in ("package", "feature") for o in ours)]
    old = [p.rstrip("\n") + "\n\n" for p in mod_parts(before)]
    for table in ("package", "feature"):
        parts += [p for p in old if any(belongs(p, table, o) for o in ours)]
    return "".join(parts)


# ---- the game folder -------------------------------------------------------

def is_game(folder):
    return (folder / "psxrecomp" / "psxrecomp_cli.py").is_file() and \
        (folder / "codegen_setup.c").is_file() and (folder / "game.toml").is_file()


def find_game(given):
    if given:
        places = [Path(given).expanduser()]
    else:
        places = [Path.cwd(), PACK, PACK.parent]
    for place in places:
        if is_game(place):
            return place.resolve()
    if given or not sys.stdin.isatty():
        raise Stop("That is not a Final Fantasy Tactics Recompiled folder. "
                   "Give the folder you extracted the setup kit to.")
    answer = input("Where is the game? Drag its folder here and press Enter: ")
    answer = answer.strip().strip("\"'")
    if os.name != "nt":
        answer = re.sub(r"\\(.)", r"\1", answer)
    return find_game(answer or "?")


def check_game(game):
    version = (game / "VERSION").read_text(encoding="utf-8").strip() \
        if (game / "VERSION").is_file() else "unknown"
    if version != GAME_VERSION:
        raise Stop("This pack is only for v%s. This copy is version %s."
                   % (GAME_VERSION, version))
    if not (game / BUILD / EXE).is_file():
        raise Stop("Set the game up first: open it, pick your disc and choose "
                   "Generate and Rebuild. Then run this again.")
    try:
        with open(game / BUILD / EXE, "r+b"):
            pass
    except OSError:
        raise Stop("Close the game first, then run this again.")


def clear_old_paths(game):
    """Drop build notes written before the game folder was moved or copied."""
    build = game / BUILD
    for cache in [build / "CMakeCache.txt"] + list(build.glob("_deps/*-subbuild/CMakeCache.txt")):
        if not cache.is_file():
            continue
        made_in = re.search(r"(?m)^CMAKE_CACHEFILE_DIR:INTERNAL=(.*)$",
                            cache.read_text(encoding="utf-8", errors="replace"))
        if made_in and Path(made_in.group(1).strip()).resolve() == cache.parent.resolve():
            continue
        if cache.parent == build:
            cache.unlink()
            shutil.rmtree(build / "CMakeFiles", ignore_errors=True)
        else:
            shutil.rmtree(cache.parent)


def rebuild(game):
    """The same command the kit's own setup wizard runs."""
    clear_old_paths(game)
    log = game / "fix-pack-build.log"
    command = [
        sys.executable, str(game / "psxrecomp" / "psxrecomp_cli.py"), "rebuild",
        "--project-root", str(game), "--config", str(game / "game.toml"),
        "--build-dir", str(game / BUILD), "--target", "psx-runtime",
        "--exe-basename", "Final_Fantasy_Tactics_Recompiled",
        "--no-pgo", "--prune-after", "build-intermediates",
        # Without this the kit may download build tools and edit the PATH.
        "--no-toolchain-download",
    ]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    with open(log, "wb") as out:
        code = subprocess.call(command, cwd=str(game), stdout=out,
                               stderr=subprocess.STDOUT, env=env)
    if code != 0 or not (game / BUILD / EXE).is_file():
        raise Stop("The rebuild failed. Details are in %s" % log)


def ask(question, choice):
    if choice is not None:
        return choice
    if not sys.stdin.isatty():
        return True
    return input(question + " [Y/n] ").strip().lower() not in ("n", "no")


# ---- install and undo ------------------------------------------------------

def save_record(backup, record):
    write(backup / "record.json", json.dumps(record, indent=2).encode("utf-8"))


def put_back(game, backup, names):
    for name in names:
        write(game / name, (backup / name).read_bytes())


def install(game, args):
    check_game(game)
    changes = {}
    for title, patch in FIXES:
        name, hunks = read_patch(patch)
        if not (game / name).is_file():
            raise Stop("%s is missing from the game folder." % name)
        new = patched((game / name).read_bytes(), hunks, name)
        print("%-36s %s" % (title, "already there" if new is None else "to install"))
        if new is not None:
            changes[name] = new

    print("\nThree optional settings. You can change them later in the launcher.")
    wide = ask("  Widescreen (16:9) in battles and story scenes?", args.widescreen)
    fast = ask("  Faster loading (4x disc drive, game speed unchanged)?", args.faster)
    sharp = ask("  Sharper picture (4x, needs a fair graphics card)?", args.sharper)

    backup = game / BACKUP
    record_file = backup / "record.json"
    record = json.loads(record_file.read_text(encoding="utf-8")) \
        if record_file.is_file() else {"files": {}, "settings": {}}

    if changes:
        names = list(changes) + [BUILD + "/" + EXE, BUILD + "/game.toml"]
        for name in names:
            write(backup / name, (game / name).read_bytes())
        print("\nRebuilding the game. This can take several minutes...", flush=True)
        try:
            for name, data in changes.items():
                write(game / name, data)
            rebuild(game)
        except BaseException:
            put_back(game, backup, names)
            print("The original files were put back.")
            raise
        record["files"].update({name: digest(game / name) for name in names})
        save_record(backup, record)

    new = {}
    if sharp:
        path = game / SETTINGS
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        new[SETTINGS] = set_video(text, SHARP)
    if wide or fast:
        path = game / MODS
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        if wide:
            text = turn_on(text, WIDE)
        if fast:
            text = turn_on(text, CD, {"multiplier": "4"})
        new[MODS] = text
    for name, text in new.items():
        old = record["settings"].get(name)
        if old is None:
            existed = (game / name).is_file()
            if existed:
                write(backup / name, (game / name).read_bytes())
            old = record["settings"][name] = {"existed": existed}
        write(game / name, text.encode("utf-8"))
        old["now"] = digest(game / name)
    if new:
        save_record(backup, record)
    print("\nDone. Open the game the way you always do.")


def undo(game):
    backup = game / BACKUP
    if not (backup / "record.json").is_file():
        raise Stop("There is nothing to undo in this copy.")
    check_game(game)
    record = json.loads((backup / "record.json").read_text(encoding="utf-8"))
    changed = [n for n, d in record["files"].items() if digest(game / n) != d]
    if changed:
        raise Stop("These files changed after the pack was installed, so nothing was "
                   "undone: %s" % ", ".join(changed))
    put_back(game, backup, record["files"])
    for name, old in record["settings"].items():
        if not (game / name).is_file():
            continue
        if digest(game / name) == old["now"]:
            if old["existed"]:
                put_back(game, backup, [name])
            else:
                (game / name).unlink()
            continue
        # The game rewrites these files, so take back only what the pack set.
        before = (backup / name).read_text(encoding="utf-8") if old["existed"] else ""
        text = (game / name).read_text(encoding="utf-8")
        if name == SETTINGS:
            text = set_video(text, {k: get_video(before, k) or UNSET[k]
                                    for k, v in SHARP.items() if get_video(text, k) == v})
        else:
            text = restore_mods(text, before)
        write(game / name, text.encode("utf-8"))
    (backup / "record.json").unlink()
    print("Done. The fixes are out and your saves were not touched.")


def main():
    parser = argparse.ArgumentParser(description="Fix pack for Final Fantasy Tactics "
                                                 "Recompiled v" + GAME_VERSION)
    parser.add_argument("game", nargs="?", help="the game's folder")
    parser.add_argument("--undo", action="store_true", help="put everything back")
    for name, what in (("widescreen", "widescreen"), ("faster", "faster loading"),
                       ("sharper", "the sharper picture")):
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--" + name, dest=name, action="store_true", default=None,
                           help="turn on %s without asking" % what)
        group.add_argument("--no-" + name, dest=name, action="store_false",
                           help="leave %s as it is" % what)
    args = parser.parse_args()
    try:
        game = find_game(args.game)
        print("Game: %s\n" % game)
        undo(game) if args.undo else install(game, args)
    except Stop as problem:
        print("\n%s" % problem)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
