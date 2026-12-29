# Strokes

The data shows how to write a character: which stroke comes first, where it starts and where it goes. The strokes of a character are not always the same in Japan and in China, so each language has its own source.

| Folder | For | Characters | Licence file |
| --- | --- | --- | --- |
| `kanjivg` | Japanese | All kana of KanjiVG, `々`, and the kanji of the sample unit, the plan of level A1 and the examples of the sounds | `COPYING` (CC BY-SA 3.0) |
| `makemeahanzi` | Chinese, simplified and traditional | The characters of the sample unit, the plan of level A1 and the examples of the sounds | `ARPHICPL.TXT` (Arphic Public License) |

`makemeahanzi` follows the order of the mainland of China. Schools in Taiwan teach another order, or another number of strokes, for some traditional characters.

## The form of a file

`strokes.jsonl` has one JSON object on each line. The first line tells about the file, and each other line is one character. The characters are in the order of Unicode.

| Field of the first line | Meaning |
| --- | --- |
| `notice` | What we changed, and when |
| `source`, `version`, `licence`, `credit` | Where the strokes come from. Show the text of `credit` to the user |
| `draw` | `stroke`: draw the path `d` as a line with a width. `fill`: the path `d` is the outline of the stroke, so fill it |
| `box` | The `viewBox` of an SVG for one character. The y axis goes down |

| Field of a character | Meaning |
| --- | --- |
| `char` | The character |
| `strokes` | The strokes in the order of writing |
| `strokes[].d` | An SVG path that draws the stroke |
| `strokes[].line` | Points `[x, y]` in the middle of the stroke, from the start of the pen to its end. Use them to show the movement and to check what a learner writes |

A stroke of KanjiVG has the width 3 in its own drawings. A program can draw both sources with the same code:

```html
<svg viewBox="0 0 109 109"><path d="M50.75,19.5c0.1,1.3" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" /></svg>
<svg viewBox="0 0 1024 1024"><path d="M323 194Q325 201 328 206Z" fill="currentColor" /></svg>
```

## Add characters

Give the files of a unit to the script. It reads the Chinese and Japanese signs in them, gets the original, checks its hash, and adds the strokes that are missing:

```sh
python3 -I scripts/sources.py add strokes/kanjivg ../language3-courses/languages/ja/units
python3 -I scripts/sources.py add strokes/makemeahanzi ../language3-courses/languages/zh/units
```

The repository has only the characters that the courses use, because all characters together are 44 MB and each new version adds to the history of Git. The two files here have 0.6 MB. If you need all characters, make the file on your computer:

```sh
mkdir -p build
python3 -I scripts/sources.py all strokes/makemeahanzi --out build/hanzi.jsonl
```

## The file source.json

| Field | Meaning |
| --- | --- |
| `name`, `author`, `home`, `version` | The source and its fixed version |
| `licence`, `licence_file`, `credit` | The licence, its text in this folder, and the credit to show |
| `retrieved` | The day when we got the original |
| `changed`, `changed_on` | What we changed, and the day of the last change |
| `languages` | The codes of the languages that take their strokes from this folder. `lhb pack --strokes` uses the list |
| `reader` | The part of `scripts/sources.py` that reads the original |
| `downloads` | The address, the size and the SHA-256 of each original. A file with `keep` goes into the folder with no change |
| `files` | The SHA-256 of each file in the folder |

For a new version, change `version`, `retrieved` and `downloads`, remove `strokes.jsonl`, and run `add` again with the files of all units.

## When you use the strokes

This is a summary and not legal advice. Read the licence files.

- Show the credit of each source, with its link, at a place that a user can find.
- Keep the licence file and the first line of `strokes.jsonl` together with the data.
- When you change the data, say so, and pass it on under the same licence.
- Do not lock the data. A user must be able to get it and to copy it.
- Keep the two sources in two files. The licences do not permit one mixed file.
