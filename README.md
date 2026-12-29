# language3-data

Open language data of other projects that is under share-alike terms, with its sources, its licences and the scripts that fetch it.

Language 3.0 is a free and open way to learn a language. It has a path of small units, a handbook that explains the grammar, stories with the same people in each unit, and data that other projects can use. The first languages are Vietnamese, English, Chinese, Japanese, Esperanto, Latin and Sindarin, for people who speak English, Vietnamese or Chinese.

## State

| Folder | Content | Source | Licence |
| --- | --- | --- | --- |
| [strokes/kanjivg](strokes/kanjivg) | How to write kana and the kanji of the first Japanese units | [KanjiVG](https://kanjivg.tagaini.net) by Ulrich Apel | CC BY-SA 3.0 |
| [strokes/makemeahanzi](strokes/makemeahanzi) | How to write the characters of the first Chinese units | [Make Me a Hanzi](https://github.com/skishore/makemeahanzi), from fonts of Arphic Technology | Arphic Public License |

[strokes/README.md](strokes/README.md) explains the form of the data and how to add characters. There is no dictionary here yet.

## Rules for data

- Each folder with data has a file `source.json` with the address, the version, the licence and the SHA-256 of the original.
- No person changes a data file by hand. `scripts/sources.py` makes each file from the original.
- Data from two sources is never in one file.
- CI makes all files again from the originals. It fails when a file has no source or when one byte is different.

## The repositories

| Repository | Content |
| --- | --- |
| [language3](https://github.com/tamnd/language3) | The website of Language 3.0, and the place where the work is planned |
| [language3-courses](https://github.com/tamnd/language3-courses) | The courses of Language 3.0 as data |
| [language3-handbook](https://github.com/tamnd/language3-handbook) | The books of Language 3.0 |
| [language3-data](https://github.com/tamnd/language3-data) | Open language data of other projects that is under share-alike terms, with its sources, its licences and the scripts that fetch it |
| [language3-agent](https://github.com/tamnd/language3-agent) | The tools of Language 3.0 |
| [language3-app](https://github.com/tamnd/language3-app) | The app of Language 3.0 and its engine |

The plan of the work is in the [milestone issues of tamnd/language3](https://github.com/tamnd/language3/issues?q=is%3Aissue+label%3Akind%2Ftracking).

## Help

You can help without code. A person who grew up with a language can read one unit in one or two hours. Look at the issues with the label [no-code](https://github.com/tamnd/language3-data/labels/no-code), and read [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

The data is under CC BY-SA 4.0 ([LICENSE](LICENSE)), except a folder that has its own licence file. The two folders in `strokes` have their own licences. The scripts are under the MIT licence ([LICENSE-CODE](LICENSE-CODE)).
