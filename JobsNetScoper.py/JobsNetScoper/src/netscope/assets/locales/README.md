# JobsNetScoper offline interface catalogs

## 🔥 <span id="前言">前言</span>

> 当前总行数：34（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

JobsNetScoper ships its interface translations as offline resources.

## Format and editing rules

These UTF-8 JSON files provide the ten desktop interface languages shipped with JobsNetScoper 2.0.2. They are application resources and must be included in source distributions, portable PYZ files, and native builds. Loading or switching a language does not contact a translation service.

| File | Native language name |
| --- | --- |
| `zh_CN.json` | 简体中文 |
| `zh_TW.json` | 繁體中文 |
| `bo.json` | བོད་ཡིག |
| `en.json` | English |
| `ja.json` | 日本語 |
| `fr.json` | Français |
| `es.json` | Español |
| `de.json` | Deutsch |
| `ru.json` | Русский |
| `ko.json` | 한국어 |

The additional `system` choice resolves the operating system's interface language; it has no separate catalog. If no supported system language is found, the interface uses English. Native language names remain recognizable in the upper-right selector.

Each file is a plain JSON object mapping an original, application-owned Chinese string to its translated display text. `zh_CN.json` retains the original text as its value and supplies the canonical key inventory. Do not add a schema wrapper, metadata keys, or network-specific data.

```json
{
  "选择一个设备": "Select a device",
  "设备清单  {count}": "Device list  {count}"
}
```

When adding or revising an interface message:

1. Keep all ten catalogs on the same exact key set, with nonempty translations. Add complete translations to every supported locale, including the longer descriptions and dialog messages.
2. Preserve named placeholders exactly, including their spelling, multiplicity, conversion flags, and format specifications. Localized word order may change; names such as `{count}`, `{address}`, `{path}`, and `{error}` must not change.
3. Preserve deliberate newlines and meaningful leading / trailing join spaces. Some messages are prefixes followed by an unchanged path or system error. Keep punctuation and spacing natural for the target language.
4. Preserve Qt file-filter syntax, extensions and separators, including `*.json`, `*.pcap`, `*.pcapng`, `*.cap`, `*.log`, `*.txt`, `(*)`, and `;;`. Translate only the human-readable filter labels.
5. Keep product names, protocol names, identifiers and example addresses intact where they identify the same item: JobsNetScoper, IP, MAC, LLDP, TCP, Qt, Python, PySide6, Scapy and Npcap.
6. Use concise, natural desktop labels and complete explanatory sentences. Do not use English text as a substitute for a missing translation in another catalog.

Before delivery, parse every JSON file, compare its keys with `zh_CN.json`, compare placeholder multisets, and check newline / file-filter preservation. Inspect the corresponding GUI controls, including long descriptions and Tibetan text, because correct JSON alone does not establish that the layout is readable.

## Runtime boundaries

`gui.i18n` loads catalogs through `importlib.resources`, so the same files work from a source tree or PYZ. The defensive lookup order for a missing non-Chinese entry is the selected language, then English, then the original source string. This protects the interface from damaged resources; it does not replace complete shipped translations. Simplified Chinese displays the source text.

The upper-right selector updates the existing window and persists `language` in the user configuration. GUI owners retranslate controls, models and graph labels in place, preserving running tasks, loaded reports, node positions, layout, selection, edits and the log buffer. `gui --language CODE` selects the same preference at startup.

Only application-owned text may enter the translation helpers. Actual hostnames, neighbor names, user labels, IP / MAC values, paths and raw discovery evidence must remain unchanged. Generated roles and demo labels may be translated. Visible numbers and timestamps can use locale formatting without altering numeric values or original timestamps in the model.

PNG / SVG topology exports use the selected interface language for their visible application text. JSON reports preserve their original structure and observations. The log panel may display a translated application message while retaining its original record; saving logs writes the retained source messages. CLI, bootstrap and third-party diagnostic output retain their own source text.

## Tibetan font

`../fonts/NotoSerifTibetan-Regular.ttf` is the unmodified Noto Serif Tibetan Regular 2.001, copyright 2018 Google LLC, under SIL Open Font License 1.1. Its license is in `../fonts/OFL-NotoSerifTibetan.txt`, with a second copy at the delivery root's `LICENSES/OFL-NotoSerifTibetan.txt`. Preserve the font and its license in packages; do not treat the font as MIT-licensed application code.
