---
name: bioroffice-word
description: Create and edit rich-formatted Word (.docx) documents with the BiorOffice officecli tool — headings, styles, runs, tables, images, headers/footers, TOC, footnotes, hyperlinks, tracked changes, and find/replace.
metadata:
  version: 1.1.1
  engine: OfficeCLI v1.0.163
---

# BiorOffice — Word (.docx)

Use the `officecli` MCP tool (bioroffice extension). Its one argument, `command`,
is an officecli command line; read the `bioroffice-office-suite` skill for the
convention. For substantive documents, first run `load_skill word` (or
`academic-paper` for scholarly work, `word-form` for forms) and follow its rules.

## Create and structure

```json
{"command": "create /abs/report.docx"}
{"command": ["add", "/abs/report.docx", "/body", "--type", "paragraph", "--prop", "text=Annual Report 2026", "--prop", "style=Title"]}
{"command": ["add", "/abs/report.docx", "/body", "--type", "paragraph", "--prop", "text=Executive Summary", "--prop", "style=Heading1"]}
{"command": ["add", "/abs/report.docx", "/body", "--type", "paragraph", "--prop", "text=Revenue increased by 25% year-over-year."]}
```

Built-in styles: `Title`, `Subtitle`, `Heading1`..`Heading9`, `Normal`, `Quote`,
`ListParagraph`. List every docx element with `help docx`; one element's
properties with `help docx paragraph`.

## Rich run formatting

Format matched text inside a paragraph (runs split automatically) with `set` and
a `find` prop:

```json
{"command": ["set", "/abs/report.docx", "/body/p[3]", "--prop", "find=25%", "--prop", "bold=true", "--prop", "color=C00000"]}
```

Whole-paragraph props include `align=center`, `font=Georgia`, `size=14pt`,
`spaceBefore=12pt`, `lineSpacing=1.5x`, `indent=1cm`. Run-level: `bold`,
`italic`, `underline`, `strike`, `color`, `highlight`, `font`, `size`.
Check exact names with `help docx paragraph` and `help docx run`.

## Tables

```json
{"command": ["add", "/abs/report.docx", "/body", "--type", "table", "--prop", "rows=3", "--prop", "cols=3", "--prop", "style=TableGrid"]}
{"command": ["set", "/abs/report.docx", "/body/tbl[1]/tr[1]/tc[1]", "--prop", "text=Metric", "--prop", "bold=true"]}
{"command": ["set", "/abs/report.docx", "/body/tbl[1]/tr[2]/tc[1]", "--prop", "text=Revenue ($M)"]}
```

## Document furniture

```json
{"command": ["add", "/abs/report.docx", "/", "--type", "header", "--prop", "text=Confidential"]}
{"command": ["add", "/abs/report.docx", "/", "--type", "footer", "--prop", "text=Annual Report 2026"]}
{"command": ["add", "/abs/report.docx", "/body", "--type", "toc", "--index", "0"]}
{"command": ["add", "/abs/report.docx", "/body/p[4]", "--type", "footnote", "--prop", "text=Source: internal data."]}
{"command": ["add", "/abs/report.docx", "/body/p[4]", "--type", "hyperlink", "--prop", "text=our website", "--prop", "url=https://example.com"]}
{"command": ["add", "/abs/report.docx", "/body", "--type", "picture", "--prop", "src=/abs/figure.png", "--prop", "width=12cm"]}
{"command": ["add", "/abs/report.docx", "/", "--type", "watermark", "--prop", "text=DRAFT"]}
```

## Find and replace (whole document)

```json
{"command": ["set", "/abs/report.docx", "/", "--prop", "find=Confidential", "--prop", "replace=Internal"]}
```

Add `--prop regex=true` for a regular expression. For tracked changes and
comments, see `load_skill word` and `help docx`.

## Verify before delivering

```json
{"command": "view /abs/report.docx outline"}
{"command": "view /abs/report.docx annotated"}
{"command": "validate /abs/report.docx"}
{"command": "view /abs/report.docx issues"}
{"command": "save /abs/report.docx"}
```
