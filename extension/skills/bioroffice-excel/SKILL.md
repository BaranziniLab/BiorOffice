---
name: bioroffice-excel
description: Create and edit Excel (.xlsx) workbooks with the BiorOffice officecli tool — cells, complex formulas (150+ functions with auto-evaluation), charts, pivot tables, conditional formatting, named ranges, data validation, sorting, and tables.
metadata:
  version: 1.1.3
  engine: OfficeCLI v1.0.163
---

# BiorOffice — Excel (.xlsx)

Use the `officecli` MCP tool (bioroffice extension). Its one argument, `command`,
is an officecli command line; read the `bioroffice-office-suite` skill for the
convention. For substantive workbooks, first run `load_skill excel` (or
`financial-model` / `data-dashboard` when those fit) and follow its rules.

## Cells and values

Cell paths are `/SheetName/A1`. Set values, formatting and formulas with `set`:

```json
{"command": "create /abs/data.xlsx"}
{"command": ["set", "/abs/data.xlsx", "/Sheet1/A1", "--prop", "value=Region", "--prop", "bold=true", "--prop", "fill=1A1A2E", "--prop", "color=FFFFFF"]}
{"command": ["set", "/abs/data.xlsx", "/Sheet1/B1", "--prop", "value=Units"]}
{"command": ["set", "/abs/data.xlsx", "/Sheet1/A2", "--prop", "value=North"]}
{"command": ["set", "/abs/data.xlsx", "/Sheet1/B2", "--prop", "value=1250.75", "--prop", "format=#,##0.00"]}
```

Common cell props: `value`, `formula`, `format` (number format code), `bold`,
`italic`, `color`, `fill`, `align`, `wrap`. Check names with `help xlsx cell`.

## Formulas: evaluated without Excel

A formula is stored and its value computed when the file is saved, so `get`
returns the result. Cross-sheet references, absolute references, lookups
(`VLOOKUP`, `XLOOKUP`), conditional aggregates (`SUMIFS`, `AVERAGEIF`),
`SUMPRODUCT` and the statistical and date functions are supported.

```json
{"command": ["add", "/abs/data.xlsx", "/", "--type", "sheet", "--prop", "name=Rates"]}
{"command": ["set", "/abs/data.xlsx", "/Rates/A1", "--prop", "value=North"]}
{"command": ["set", "/abs/data.xlsx", "/Rates/B1", "--prop", "value=0.08"]}
{"command": ["set", "/abs/data.xlsx", "/Sheet1/C2", "--prop", "formula==ROUND(B2*VLOOKUP(A2,Rates!$A$1:$B$4,2,FALSE),2)"]}
{"command": ["set", "/abs/data.xlsx", "/Sheet1/D2", "--prop", "formula==IF(B2>=1000,\"Gold\",\"Silver\")"]}
{"command": ["get", "/abs/data.xlsx", "/Sheet1/C2"]}
```

Read back the **computed value** of every key formula with `get` before
delivering.

## Many edits at once: batch

Each item names the bare verb in `command`, with its arguments as sibling fields
and `props` as a key-to-value map. One batch is one open and save cycle:

```json
{"command": ["batch", "/abs/data.xlsx", "--commands", "[{\"command\":\"set\",\"path\":\"/Sheet1/A3\",\"props\":{\"value\":\"South\"}},{\"command\":\"set\",\"path\":\"/Sheet1/B3\",\"props\":{\"value\":\"80\"}},{\"command\":\"set\",\"path\":\"/Sheet1/E1\",\"props\":{\"formula\":\"=SUM(B2:B3)\"}}]"]}
```

## Named ranges, conditional formatting, charts

```json
{"command": ["add", "/abs/data.xlsx", "/", "--type", "namedrange", "--prop", "name=TotalUnits", "--prop", "refersTo=Sheet1!$E$1"]}
{"command": ["add", "/abs/data.xlsx", "/Sheet1", "--type", "cf", "--prop", "range=B2:B3", "--prop", "type=colorscale"]}
{"command": ["add", "/abs/data.xlsx", "/Sheet1", "--type", "chart", "--prop", "type=bar", "--prop", "dataRange=Sheet1!A1:B3", "--prop", "title=Units by Region", "--prop", "anchor=G2:N16"]}
```

Pivot tables, data validation, tables, sparklines and sorting each have their own
element: see `help xlsx`, then `help xlsx pivottable` (or the element you need)
for its properties, and `load_skill excel` for when to use them.

## Verify before delivering

```json
{"command": "view /abs/data.xlsx stats"}
{"command": "validate /abs/data.xlsx"}
{"command": "view /abs/data.xlsx issues"}
{"command": "save /abs/data.xlsx"}
```
