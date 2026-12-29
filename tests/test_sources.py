"""Tests of scripts/sources.py. No test uses the network. Run: python3 -m unittest discover tests"""

import gzip
import importlib.util
import io
import json
import pathlib
import shutil
import subprocess
import tempfile
import unicodedata
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("sources", ROOT / "scripts/sources.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)

# The number of strokes as schools in Japan teach it. We typed this table, and it does not come from KanjiVG.
KANA = """
あ3い2う2え2お3か3き4く1け3こ2さ3し1す2せ3そ1た4ち2つ1て1と2な4に3ぬ2ね2の1は3ひ1ふ4へ1ほ4ま3み2む3め2も3や3ゆ2よ2ら2り2る1れ2ろ1わ2を3ん1
ア2イ2ウ3エ3オ3カ2キ3ク2ケ3コ2サ3シ3ス2セ2ソ2タ3チ3ツ3テ3ト2ナ2ニ2ヌ2ネ4ノ1ハ2ヒ2フ1ヘ1ホ4マ2ミ3ム2メ2モ3ヤ2ユ2ヨ3ラ2リ2ル2レ1ロ3ワ2ヲ3ン2
"""
KANJI = {"水": 4, "茶": 9, "円": 4, "食": 9, "飲": 12, "物": 8, "紅": 9, "店": 8, "願": 19, "何": 7, "百": 6, "々": 3}
# Simplified and traditional characters, with the count of the mainland of China.
HANZI = {"我": 7, "水": 4, "茶": 9, "面": 9, "麵": 20, "牛": 4, "肉": 6, "碗": 13, "两": 7, "这": 7, "還": 16, "请": 10,
         "請": 15, "钱": 10, "多": 6, "少": 4}


def strokes(folder):
    rows = [json.loads(x) for x in (ROOT / folder / "strokes.jsonl").read_text(encoding="utf-8").splitlines()]
    return rows[0], {r["char"]: r["strokes"] for r in rows[1:]}


class Data(unittest.TestCase):
    def test_kana(self):
        table = "".join(KANA.split())
        counts = {table[i]: int(table[i + 1]) for i in range(0, len(table), 2)}
        self.assertEqual(len(counts), 92)
        _, found = strokes("strokes/kanjivg")
        marks = {"\u3099": 2, "\u309a": 1}      # the two short lines, and the small circle
        checked = 0
        for sign in found:
            base, *mark = unicodedata.normalize("NFD", sign)
            if base in counts:
                expected = counts[base] + sum(marks[m] for m in mark)
                self.assertEqual(len(found[sign]), expected, sign)
                checked += 1
        self.assertGreaterEqual(checked, 142)

    def test_kanji_and_hanzi(self):
        for folder, table in (("strokes/kanjivg", KANJI), ("strokes/makemeahanzi", HANZI)):
            _, found = strokes(folder)
            self.assertEqual({c: len(found[c]) for c in table}, table)

    def test_first_stroke_of_water(self):
        """Both sources start with the line in the middle, and it goes down."""
        for folder in ("strokes/kanjivg", "strokes/makemeahanzi"):
            head, found = strokes(folder)
            size, line = head["box"][2], found["水"][0]["line"]
            self.assertLess(line[0][1], 0.25 * size)
            self.assertGreater(line[-1][1], 0.75 * size)
            self.assertAlmostEqual(line[0][0] / size, 0.5, delta=0.1)

    def test_notice(self):
        for folder in ("strokes/kanjivg", "strokes/makemeahanzi"):
            head, _ = strokes(folder)
            for field in ("notice", "source", "version", "licence", "credit", "draw", "box"):
                self.assertTrue(head[field], field)


class Faults(unittest.TestCase):
    """Put a fault into a copy of the repository. The check must find it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name) / "copy"
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns(".git", ".cache", "__pycache__", "build", "dist"))
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.folder = self.root / "strokes/kanjivg"

    def finds(self, text):
        problems = s.check(self.root)
        self.assertTrue(any(text in p for p in problems), problems)

    def record(self, **change):
        path = self.folder / "source.json"
        record = json.loads(path.read_text(encoding="utf-8")) | change
        path.write_text(json.dumps({k: v for k, v in record.items() if v is not None}), encoding="utf-8")
        return record

    def test_no_fault(self):
        self.assertEqual(s.check(self.root), [])

    def test_file_with_no_source(self):
        (self.root / "words").mkdir()
        (self.root / "words/list.csv").write_text("a,b\n")
        self.finds("words/list.csv: this file has no source")

    def test_file_that_the_record_does_not_list(self):
        (self.folder / "more.txt").write_text("text\n")
        self.finds("strokes/kanjivg/more.txt: this file has no source")

    def test_no_record(self):
        (self.folder / "source.json").unlink()
        self.finds("strokes/kanjivg/strokes.jsonl: this file has no source")

    def test_change_by_hand(self):
        path = self.folder / "strokes.jsonl"
        path.write_text(path.read_text(encoding="utf-8").replace("M50.75", "M50.76", 1), encoding="utf-8")
        self.finds("strokes/kanjivg/strokes.jsonl: the SHA-256 differs")

    def test_changed_licence(self):
        path = self.folder / "COPYING"
        path.write_text(path.read_text() + "x")
        self.record(files=json.loads((self.folder / "source.json").read_text())["files"]
                    | {"COPYING": s.sha256(path.read_bytes())})
        self.finds("strokes/kanjivg/COPYING: this is not the original")

    def test_no_licence(self):
        (self.folder / "COPYING").unlink()
        self.finds("strokes/kanjivg/COPYING: the file is in source.json and not in the folder")
        self.record(licence=None)
        self.finds("a field is empty, missing or unknown")

    def test_languages(self):
        for wrong in ([], "ja", ["Japanese"], [["ja"]]):
            self.record(languages=wrong)
            self.finds("strokes/kanjivg/source.json: ")

    def test_licence_that_we_do_not_take(self):
        self.record(licence="CC-BY-NC-4.0")
        self.finds("the licence `CC-BY-NC-4.0` is not in the list")

    def test_form(self):
        text = (self.folder / "strokes.jsonl").read_text(encoding="utf-8")
        for old, new, message in (('"d":"M50.75', '"d":"<b>M50.75', "the path is not a path"),
                                  ('"line":[[50.8,19.5]', '"line":[[508,19.5]', "a point outside the box"),
                                  ('{"char":"ぁ"', '{"char":"々"', "not in the order"), ('"box"', '"bax"', "KeyError")):
            self.assertIn(old, text)
            self.assertTrue(any(message in x for x in s.faults_of_strokes(text.replace(old, new, 1))), message)
        self.assertEqual(list(s.faults_of_strokes(text)), [])


class Answer(io.BytesIO):
    def __init__(self, data, url="https://example.org/a"):
        super().__init__(data)
        self.url = url

    def geturl(self):
        return self.url


XML = """<kanjivg xmlns:kvg='http://kanjivg.tagaini.net'><kanji id="kvg:kanji_04e00"><g id="kvg:04e00">
<path id="kvg:04e00-s1" d="M11,54.25c3.19,0.62,6.25,0.75,9.73,0.5C41,53.5,72,51,88,50.5"/></g></kanji></kanjivg>"""


class Originals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.data = gzip.compress(XML.encode(), mtime=0)
        self.item = {"url": "https://example.org/a", "bytes": len(self.data), "sha256": s.sha256(self.data)}

    def fetch(self, data, item=None, **more):
        return s.fetch(item or self.item, self.root / "cache", lambda url, timeout: Answer(data, **more), wait=0)

    def test_fetch(self):
        self.assertEqual(self.fetch(self.data), self.data)
        self.assertEqual(self.fetch(b"the network is not used again"), self.data)
        next((self.root / "cache").rglob("original")).write_bytes(b"changed")
        with self.assertRaisesRegex(s.SourceError, "SHA-256"):
            self.fetch(b"x" * len(self.data))

    def test_fetch_refuses(self):
        for data, more in ((self.data + b"x", {}), (self.data[:-1], {}), (self.data, {"url": "http://example.org/a"})):
            with self.assertRaises(s.SourceError):
                self.fetch(data, **more)
        for change in ({"url": "http://example.org/a"}, {"url": "file:///etc/hosts"}, {"bytes": s.LIMIT + 1}):
            with self.assertRaisesRegex(s.SourceError, "https"):
                self.fetch(self.data, self.item | change)
        self.assertFalse((self.root / "cache").exists())

    def test_network_error(self):
        calls = []

        def get(url, timeout):
            calls.append(url)
            raise OSError("no network")
        with self.assertRaisesRegex(s.SourceError, "no network"):
            s.fetch(self.item, self.root / "cache", get, wait=0)
        self.assertEqual(len(calls), 3)

    def test_doctype(self):
        bad = gzip.compress(b'<!DOCTYPE a [<!ENTITY b "c">]>' + XML.encode())
        with self.assertRaisesRegex(s.SourceError, "DOCTYPE"):
            list(s.read_kanjivg(bad))

    def test_add_and_rebuild(self):
        """A changed file with a new hash passes `check`, and the rebuild finds it."""
        subprocess.run(["git", "init", "-q", self.root], check=True)
        (self.root / ".gitignore").write_text("cache/\n")
        folder, licence = self.root / "strokes/kanjivg", b"the licence\n"
        folder.mkdir(parents=True)
        items = [self.item, {"url": "https://example.org/l", "bytes": len(licence), "sha256": s.sha256(licence),
                             "keep": "COPYING"}]
        record = json.loads((ROOT / "strokes/kanjivg/source.json").read_text(encoding="utf-8"))
        path = folder / "source.json"
        path.write_text(json.dumps(record | {"downloads": items}), encoding="utf-8")
        text = self.root / "changes/unit.md"
        text.parent.mkdir()
        text.write_text("一 abc 1 二\n", encoding="utf-8")
        get = lambda url, timeout: Answer(licence if url.endswith("l") else self.data)

        new, lost = s.add(self.root, "strokes/kanjivg", [text], self.root / "cache", "2026-12-30", get)
        self.assertEqual((new, lost), ({"一"}, {"二"}))
        self.assertEqual(s.check(self.root), [])
        self.assertEqual(list(s.rebuild(self.root, self.root / "cache", get)), [])
        self.assertIn("on 2026-12-30.", (folder / "strokes.jsonl").read_text(encoding="utf-8"))

        data = (folder / "strokes.jsonl").read_bytes().replace(b"M11,", b"M12,", 1)
        (folder / "strokes.jsonl").write_bytes(data)
        record = json.loads(path.read_text(encoding="utf-8"))
        record["files"]["strokes.jsonl"] = s.sha256(data)
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(s.check(self.root), [])
        self.assertIn("strokes/kanjivg/strokes.jsonl: the file differs",
                      "".join(s.rebuild(self.root, self.root / "cache", get)))


class Paths(unittest.TestCase):
    def test_pen(self):
        self.assertEqual(s.pen("M1,2C2,3,3,4,4,5"), [[1, 2], [4, 5]])
        self.assertEqual(s.pen("m 1.5.5 c 1-1 2-2 3-3"), [[1.5, 0.5], [4.5, -2.5]])
        half = s.pen("M0,0c0,20,40,20,40,0")      # the middle of this curve is (20, 15)
        self.assertIn([20, 15], half)
        self.assertEqual(s.pen("M0,0c0,20,40,20,40,0s40-20,40,0")[len(half):][-1], [80, 0])

    def test_unknown_paths(self):
        for path in ("", "L1,2", "M1,2A1,2", "M1,2c1,2", "M1,2M3,4", "M1,2C2,3,3,4,4,5 url(x)"):
            with self.assertRaises(s.SourceError, msg=path):
                s.pen(path)
        with self.assertRaises(s.SourceError):
            s.flip("M 1 2 " + "11111111" * 40 + " x")     # and this must not take long

    def test_flip(self):
        self.assertEqual(s.flip("M 0 900 Q 512 -124 1024 100.5 Z"), "M0 0Q512 1024 1024 799.5Z")


if __name__ == "__main__":
    unittest.main()
