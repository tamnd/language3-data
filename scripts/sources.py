#!/usr/bin/env python3
"""The guard of this repository: each data file has a source, a licence and a hash, and comes from a script.

usage:
  python3 -I scripts/sources.py check [--rebuild]
  python3 -I scripts/sources.py add FOLDER PATH...
  python3 -I scripts/sources.py all FOLDER --out FILE

`check` needs no network. It fails when a file has no source, when a hash differs, or when a file is not in its form.
With --rebuild it also gets the originals again and makes each file again. The result must have the same bytes.
`add` reads the characters in some files, for example a unit of a course, and adds their strokes to a folder.
`all` writes the strokes of all characters of a source into one file outside git.

A folder with data has a file source.json. strokes/README.md explains its fields and the form of the data.
The originals come from outside. Each one must have the exact size and SHA-256 of source.json before we read it.
"""

import argparse
import datetime
import gzip
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
RECORD = "source.json"
# The files that are our own work. All other files are data and need a source.
OWN_FOLDERS = {".github", "changes", "scripts", "tests"}
OWN_FILES = {".editorconfig", ".gitattributes", ".gitignore", "CHANGELOG.md", "CONTRIBUTING.md", "LICENSE",
             "LICENSE-CODE", "README.md", "SECURITY.md", "strokes/README.md"}
FIELDS = {"name", "author", "home", "licence", "licence_file", "credit", "version", "retrieved", "changed",
          "changed_on", "languages", "reader", "downloads", "files"}
LICENCES = {"CC0-1.0", "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-3.0", "CC-BY-SA-4.0", "Arphic-1999"}
LIMIT = 100_000_000     # bytes of one original, and of its content when it is packed
SIGNS = ("CJK UNIFIED", "HIRAGANA", "KATAKANA", "IDEOGRAPHIC ITERATION")


class SourceError(ValueError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


# The originals

def fetch(item, cache, get=urllib.request.urlopen, wait=2):
    """The bytes of one original, from the cache or from the network. A wrong size or hash is an error."""
    if not item["url"].startswith("https://") or not 0 < item["bytes"] <= LIMIT:
        raise SourceError(f"{item['url']}: the address must start with https://, and the size must be below {LIMIT}")
    place = cache / item["sha256"] / "original"     # each original has a folder of its own
    if place.exists() and sha256(data := place.read_bytes()) == item["sha256"]:
        return data
    for left in (2, 1, 0):
        try:
            with get(item["url"], timeout=60) as answer:
                if not answer.geturl().startswith("https://"):
                    raise SourceError(f"{item['url']}: the server sent us to an address without https")
                data = answer.read(item["bytes"] + 1)
            break
        except OSError as e:
            if not left:
                raise SourceError(f"{item['url']}: {e}") from None
            time.sleep(wait)
    if len(data) != item["bytes"] or sha256(data) != item["sha256"]:
        raise SourceError(f"{item['url']}: the size or the SHA-256 is not the one in {RECORD}")
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_bytes(data)
    return data


# The strokes. A reader gives a dictionary: character -> list of strokes (path to draw, points of the pen).

NUMBER = r"-?(?:\d+\.?\d*|\.\d+)"


def short(value, places=1):
    value = round(value, places)
    return int(value) if value == int(value) else value


def curve(p, out, depth=0):
    """Add the points of a Bezier curve, more of them where it bends. The start is already there."""
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = p
    # How far the two control points are from their places on a straight line.
    far = max(abs(3 * bx - 2 * ax - dx), abs(3 * by - 2 * ay - dy), abs(3 * cx - ax - 2 * dx), abs(3 * cy - ay - 2 * dy))
    if far <= 2 or depth == 8:
        out.append((dx, dy))
        return
    mid = lambda a, b: ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    ab, bc, cd = mid(p[0], p[1]), mid(p[1], p[2]), mid(p[2], p[3])
    abc, bcd = mid(ab, bc), mid(bc, cd)
    m = mid(abc, bcd)
    curve((p[0], ab, abc, m), out, depth + 1)
    curve((m, bcd, cd, p[3]), out, depth + 1)


def pen(path):
    """The points of an SVG path with the commands M, C and S. This is all that KanjiVG uses."""
    if not re.fullmatch(r"\s*[Mm][MmCcSs0-9\s,.-]*", path):
        raise SourceError(f"a path has an unknown command: {path[:60]}")
    x, y, points, control = 0.0, 0.0, [], None
    for command, rest in re.findall(r"([MmCcSs])([^MmCcSs]*)", path):
        v, size = [float(n) for n in re.findall(NUMBER, rest)], {"m": 2, "c": 6, "s": 4}[command.lower()]
        if not v or len(v) % size or (command in "Mm" and points):
            raise SourceError(f"a path has a wrong number of values, or more than one part: {path[:60]}")
        for i in range(0, len(v), size):
            near = [(a + x, b + y) if command.islower() else (a, b) for a, b in zip(v[i:i + size:2], v[i + 1:i + size:2])]
            if size == 2:
                points.append(near[0])
            else:
                if size == 4:
                    near.insert(0, control or (x, y))
                curve(((x, y), *near), points)
                control = (2 * near[2][0] - near[1][0], 2 * near[2][1] - near[1][1])
            x, y = near[-1]
    return tidy(points)


def tidy(points):
    """Short numbers, and no point two times in sequence."""
    out = []
    for a, b in points:
        p = [short(a), short(b)]
        if not out or out[-1] != p:
            out.append(p)
    return out


def read_kanjivg(data):
    """KanjiVG: one line for each stroke, in a box of 109 x 109. We keep the path as it is and add the points."""
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
        text = f.read(LIMIT + 1)
    if len(text) > LIMIT or b"<!DOCTYPE" in text or b"<!ENTITY" in text:
        raise SourceError("the file is too large, or it has a DOCTYPE")
    for kanji in ET.fromstring(text).iter("kanji"):
        sign = chr(int(kanji.get("id").removeprefix("kvg:kanji_"), 16))
        yield sign, [p.get("d") for p in kanji.iter("path")]


def read_makemeahanzi(data):
    """Make Me a Hanzi: the outline of each stroke and the points in its middle, in a box of 1024 x 1024."""
    for line in data.decode("utf-8").splitlines():
        found = json.loads(line)
        yield found["character"], list(zip(found["strokes"], found["medians"], strict=True))


def flip(path):
    """The y axis of Make Me a Hanzi goes up from -124 to 900. In SVG it goes down from 0 to 1024."""
    if not re.fullmatch(r"M[MLQCZ0-9\s.-]*", path):
        raise SourceError(f"a path has an unknown command: {path[:60]}")
    out = []
    for command, rest in re.findall(r"([MLQCZ])([^MLQCZ]*)", path):
        v = [float(n) for n in rest.split()]
        out.append(command + " ".join(str(short(900 - n if i % 2 else n)) for i, n in enumerate(v)))
    return "".join(out)


# name -> how to read the original, how to make one stroke, how to draw it, the box
READERS = {
    "kanjivg": (read_kanjivg, lambda d: (d, pen(d)), "stroke", [0, 0, 109, 109]),
    "makemeahanzi": (read_makemeahanzi, lambda s: (flip(s[0]), tidy([(x, 900 - y) for x, y in s[1]])), "fill",
                     [0, 0, 1024, 1024]),
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def strokes_file(record, original, wanted):
    """The text of strokes.jsonl. `wanted` is a set of characters, or None for all."""
    read, make, draw, box = READERS[record["reader"]]
    head = {"notice": f"Changed by Language 3.0 on {record['changed_on']}. {record['changed']}",
            "source": record["name"], "version": record["version"], "licence": record["licence"],
            "credit": record["credit"], "draw": draw, "box": box}
    signs = {}
    for sign, strokes in read(original):
        if wanted is None or sign in wanted:
            signs[sign] = [dict(zip(("d", "line"), make(s))) for s in strokes]
    if lost := sorted((wanted or set()) - set(signs)):
        raise SourceError(f"{record['name']} does not have: {' '.join(lost)}")
    lines = [compact({"char": s, "strokes": signs[s]}) for s in sorted(signs)]
    return "\n".join([compact(head), *lines]) + "\n"


def faults_of_strokes(text):
    """What is wrong in the form of a file strokes.jsonl."""
    try:
        head, *rows = [json.loads(x) for x in text.splitlines()]
        low, _, high, _ = head["box"]
        before = ""
        for row in rows:
            sign = row["char"]
            if len(sign) != 1 or sign <= before:
                yield f"the characters are not in the order of Unicode at `{sign}`"
            before = sign
            if set(row) != {"char", "strokes"} or not row["strokes"]:
                yield f"`{sign}` has no strokes, or an unknown field"
            for i, stroke in enumerate(row["strokes"], 1):
                margin = high * 0.05
                if set(stroke) != {"d", "line"} or not re.fullmatch(r"[MmLQCcSsZ0-9 ,.-]+", stroke["d"]):
                    yield f"`{sign}`, stroke {i}: the path is not a path"
                if len(stroke["line"]) < 2 or not all(
                        len(p) == 2 and all(low - margin <= n <= high + margin for n in p) for p in stroke["line"]):
                    yield f"`{sign}`, stroke {i}: the line has less than two points, or a point outside the box"
        if not rows:
            yield "there is no character"
    except (ValueError, KeyError, TypeError) as e:
        yield f"the file is not in the form of strokes/README.md: {type(e).__name__} {e}"


# The checks

def tracked(root):
    out = subprocess.run(["git", "ls-files", "-coz", "--exclude-standard"], cwd=root, check=True, capture_output=True)
    return sorted(p for p in out.stdout.decode().split("\0") if p and (root / p).exists())


def load(root, folder):
    try:
        record = json.loads((root / folder / RECORD).read_text(encoding="utf-8"))
        items = record["downloads"]
        good = (set(record) == FIELDS and items and all(record.values()) and record["reader"] in READERS
                and isinstance(record["languages"], list)
                and all(re.fullmatch(r"[a-z]{2,3}", x) for x in record["languages"])
                and all({"url", "bytes", "sha256"} <= set(x) <= {"url", "bytes", "sha256", "keep"} for x in items)
                and sum("keep" not in x for x in items) == 1)
    except (ValueError, KeyError, TypeError, OSError) as e:
        raise SourceError(f"{folder}/{RECORD}: {type(e).__name__} {e}") from None
    if not good:
        raise SourceError(f"{folder}/{RECORD}: a field is empty, missing or unknown: it needs {', '.join(sorted(FIELDS))}")
    if record["licence"] not in LICENCES:
        raise SourceError(f"{folder}/{RECORD}: the licence `{record['licence']}` is not in the list of this repository")
    if record["licence_file"] not in record["files"]:
        raise SourceError(f"{folder}/{RECORD}: the licence file is not in `files`")
    return record


def check(root):
    """The problems of the repository. This needs no network."""
    problems, listed = [], set()
    paths = tracked(root)
    folders = [str(pathlib.PurePath(p).parent) for p in paths if pathlib.PurePath(p).name == RECORD]
    for folder in folders:
        listed.add(f"{folder}/{RECORD}")
        try:
            record = load(root, folder)
        except SourceError as e:
            problems.append(str(e))
            continue
        for name, expected in record["files"].items():
            path = root / folder / name
            listed.add(f"{folder}/{name}")
            if "/" in name or not path.is_file() or path.is_symlink():
                problems.append(f"{folder}/{name}: the file is in {RECORD} and not in the folder")
                continue
            data = path.read_bytes()
            if sha256(data) != expected:
                problems.append(f"{folder}/{name}: the SHA-256 differs from {RECORD}. Do not change this file by hand")
            if name == "strokes.jsonl":
                problems += [f"{folder}/{name}: {x}" for x in faults_of_strokes(data.decode("utf-8", "replace"))]
        for item in record["downloads"]:
            if "keep" in item and record["files"].get(item["keep"]) != item["sha256"]:
                problems.append(f"{folder}/{item['keep']}: this is not the original of {item['url']}")
    for path in paths:
        if path not in listed and path not in OWN_FILES and path.split("/")[0] not in OWN_FOLDERS:
            problems.append(f"{path}: this file has no source. Put it in a folder with a {RECORD} that lists it")
    return problems


def make(root, folder, record, wanted, cache, get=urllib.request.urlopen):
    """All files of a folder as name -> bytes, from the originals only."""
    files = {}
    for item in record["downloads"]:
        data = fetch(item, cache, get)
        if "keep" in item:
            files[item["keep"]] = data
        else:
            files["strokes.jsonl"] = strokes_file(record, data, wanted).encode("utf-8")
    return files


def present(root, folder):
    path = root / folder / "strokes.jsonl"
    return {json.loads(x)["char"] for x in path.read_text(encoding="utf-8").splitlines()[1:]} if path.exists() else set()


def rebuild(root, cache, get=urllib.request.urlopen):
    """The files that are not the same when a program makes them again from the originals."""
    for path in tracked(root):
        if pathlib.PurePath(path).name != RECORD:
            continue
        folder = str(pathlib.PurePath(path).parent)
        record = load(root, folder)
        files = make(root, folder, record, present(root, folder), cache, get)
        for name in sorted(set(files) | set(record["files"])):
            if name not in files or (root / folder / name).read_bytes() != files[name]:
                yield f"{folder}/{name}: the file differs from the one that the program makes from the original"


def signs_in(paths):
    """The Chinese and Japanese signs in some files."""
    files = [f for p in paths for f in (sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p])]
    text = set("".join(f.read_text(encoding="utf-8") for f in files))
    return {c for c in text if unicodedata.name(c, "").startswith(SIGNS)}


def add(root, folder, paths, cache, today, get=urllib.request.urlopen):
    """Add the signs of some files. The signs that the source does not have come back as a list."""
    record = load(root, folder)
    old, found = present(root, folder), signs_in(paths)
    original = next(x for x in record["downloads"] if "keep" not in x)
    known = {sign for sign, _ in READERS[record["reader"]][0](fetch(original, cache, get))}
    new = (found & known) - old
    if new:
        record["changed_on"] = today
        for name, data in make(root, folder, record, old | new, cache, get).items():
            (root / folder / name).write_bytes(data)
            record["files"][name] = sha256(data)
        text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
        (root / folder / RECORD).write_text(text, encoding="utf-8")
    return new, found - known


def main(argv):
    ap = argparse.ArgumentParser(description="Check and make the data of this repository.")
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="check the sources, the hashes and the form of all data")
    c.add_argument("--rebuild", action="store_true", help="also make each file again from the originals (network)")
    a = sub.add_parser("add", help="add the strokes of the characters in some files")
    a.add_argument("folder", help="as strokes/kanjivg")
    a.add_argument("paths", nargs="+", type=pathlib.Path)
    w = sub.add_parser("all", help="write the strokes of all characters of a source")
    w.add_argument("folder")
    w.add_argument("--out", required=True, type=pathlib.Path)
    args = ap.parse_args(argv)
    cache = ROOT / ".cache"
    try:
        if args.command == "check":
            problems = check(ROOT)
            if args.rebuild and not problems:
                problems = list(rebuild(ROOT, cache))
            print("\n".join(problems) or f"sources: no problem{', and all files are made again' if args.rebuild else ''}")
            return 1 if problems else 0
        folder = args.folder.rstrip("/")
        if args.command == "add":
            new, lost = add(ROOT, folder, args.paths, cache, datetime.date.today().isoformat())
            print(f"{folder}: {len(new)} new characters: {' '.join(sorted(new))}")
            if lost:
                print(f"the source does not have: {' '.join(sorted(lost))}")
            return 0
        record = load(ROOT, folder)
        original = next(x for x in record["downloads"] if "keep" not in x)
        args.out.write_text(strokes_file(record, fetch(original, cache), None), encoding="utf-8")
        print(f"{args.out}: written. Pass it on only with {folder}/{record['licence_file']}")
        return 0
    except SourceError as e:
        print(f"sources: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
