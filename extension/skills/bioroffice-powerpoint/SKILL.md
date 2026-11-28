---
name: bioroffice-powerpoint
description: Create and edit PowerPoint (.pptx) presentations with the BiorOffice officecli tool — slides, shapes, text styling, images, tables, charts, transitions, animations, and speaker notes.
metadata:
  version: 1.1.1
  engine: OfficeCLI v1.0.163
---

# BiorOffice — PowerPoint (.pptx)

Use the `officecli` MCP tool (bioroffice extension). Its one argument, `command`,
is an officecli command line; read the `bioroffice-office-suite` skill for the
convention. For substantive decks, first run `load_skill pptx` (or `pitch-deck` /
`morph-ppt` when those fit) and follow its design rules and delivery gate.

## Slides

```json
{"command": "create /abs/deck.pptx"}
{"command": ["add", "/abs/deck.pptx", "/", "--type", "slide", "--prop", "title=Q4 Report", "--prop", "background=1A1A2E"]}
{"command": ["add", "/abs/deck.pptx", "/", "--type", "slide", "--prop", "title=Revenue"]}
{"command": ["add", "/abs/deck.pptx", "/slide[1]", "--type", "notes", "--prop", "text=Open with the headline number."]}
```

Default canvas is 16:9. Clone a styled slide with `add <file> / --from /slide[1]`;
reorder with `move` or `swap`.

## Shapes and text

`shape[1]` is usually the title placeholder; content shapes start at `shape[2]`.

```json
{"command": ["add", "/abs/deck.pptx", "/slide[2]", "--type", "shape", "--prop", "text=Revenue grew 25%", "--prop", "x=2cm", "--prop", "y=5cm", "--prop", "w=20cm", "--prop", "h=3cm", "--prop", "size=24", "--prop", "color=1A1A2E", "--prop", "bold=true", "--prop", "align=center"]}
{"command": ["set", "/abs/deck.pptx", "/slide[2]/shape[2]", "--prop", "find=25%", "--prop", "color=C00000"]}
```

Useful shape props: `shapeType` (rect, roundRect, ellipse, rightArrow, ...),
`fill`, `line.color`, `line.width`, `rotation`. In a text value `\n` starts a new
paragraph. List them all with `help pptx shape`.

## Pictures, tables, charts

```json
{"command": ["add", "/abs/deck.pptx", "/slide[2]", "--type", "picture", "--prop", "src=/abs/figure.png", "--prop", "x=1cm", "--prop", "y=9cm", "--prop", "w=6cm"]}
{"command": ["add", "/abs/deck.pptx", "/slide[2]", "--type", "table", "--prop", "rows=3", "--prop", "cols=4", "--prop", "x=9cm", "--prop", "y=9cm", "--prop", "w=14cm"]}
{"command": ["add", "/abs/deck.pptx", "/", "--type", "slide", "--prop", "title=By quarter"]}
{"command": ["add", "/abs/deck.pptx", "/slide[3]", "--type", "chart", "--prop", "type=bar", "--prop", "categories=Q1,Q2,Q3,Q4", "--prop", "data=Revenue:10,14,18,25", "--prop", "title=Revenue by Quarter"]}
```

Inspect what a slide holds, with positions and stable ids, before editing it:

```json
{"command": ["get", "/abs/deck.pptx", "/slide[2]", "--depth", "1"]}
```

## Transitions and animations

```json
{"command": ["set", "/abs/deck.pptx", "/slide[2]", "--prop", "transition=fade"]}
```

A transition is a slide property, set on the slide. Entrance and emphasis
effects are `animation` elements under a shape; see `help pptx animation` for
the presets and triggers.

## Verify before delivering

```json
{"command": "view /abs/deck.pptx outline"}
{"command": "validate /abs/deck.pptx"}
{"command": "view /abs/deck.pptx issues"}
{"command": ["view", "/abs/deck.pptx", "screenshot", "--page", "2"]}
{"command": "save /abs/deck.pptx"}
```

The screenshot comes back as an image: check it for overlapping or overflowing
text and off-slide shapes, fix positions with `set ... --prop x=.. --prop y=..`,
and look again. If it cannot render, say the deck was not visually verified.
