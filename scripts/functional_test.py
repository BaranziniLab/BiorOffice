#!/usr/bin/env python3
"""
BiorOffice functional test.

Drives the extension over MCP stdio using its manifest entry point
and verifies the three core
capabilities:

  1. PowerPoint — multi-slide deck with title, styled text shapes, a table
  2. Word      — rich formatting: headings, styled runs, table, header,
                 footer, hyperlink, find-format
  3. Excel     — complex formulas (IF chains, VLOOKUP, SUMIFS, cross-sheet),
                 number formats, conditional formatting, a chart, named range

Every document is verified by reading content back (computed formula values,
outlines) and running OpenXML validation. Exits non-zero on any failure.

OfficeCLI 1.0.163's single MCP tool takes one argument, `command`: an officecli
command line, here always sent as a pre-split argv array.

Usage:  python3 scripts/functional_test.py <extension-dir> [output-dir]
"""

import base64
import binascii
import json
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path

FAILURES = []

# Bound both the PNG container and inflated scanlines in the release check.
_MAX_SCREENSHOT_BYTES = 64 * 1024 * 1024
_PNG_COLOR_FORMATS = {
    0: (1, (1, 2, 4, 8, 16)),  # grayscale
    2: (3, (8, 16)),           # RGB
    3: (1, (1, 2, 4, 8)),      # indexed
    4: (2, (8, 16)),           # grayscale with alpha
    6: (4, (8, 16)),           # RGBA
}
_ADAM7_PASSES = (
    (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
    (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2),
)


def _valid_png_scanlines(compressed, width, height, bits_per_pixel, interlace):
    passes = _ADAM7_PASSES if interlace else ((0, 0, 1, 1),)
    layout = []
    for left, top, step_x, step_y in passes:
        if width <= left or height <= top:
            continue
        columns = (width - left + step_x - 1) // step_x
        rows = (height - top + step_y - 1) // step_y
        row_bytes = 1 + (columns * bits_per_pixel + 7) // 8
        layout.append((row_bytes, rows))

    expected = sum(row_bytes * rows for row_bytes, rows in layout)
    if expected > _MAX_SCREENSHOT_BYTES:
        return False
    try:
        stream = zlib.decompressobj()
        data = stream.decompress(compressed, expected + 1)
    except zlib.error:
        return False
    if len(data) != expected or not stream.eof or stream.unused_data or stream.unconsumed_tail:
        return False

    # Each scanline starts with a filter byte in the range 0 through 4.
    scanlines = memoryview(data)
    offset = 0
    for row_bytes, rows in layout:
        end = offset + row_bytes * rows
        if any(filter_byte > 4 for filter_byte in scanlines[offset:end:row_bytes]):
            return False
        offset = end
    return True


def _is_png_image(item):
    if item.get("type") != "image" or item.get("mimeType") != "image/png":
        return False
    encoded = item.get("data")
    if not isinstance(encoded, str) or len(encoded) > 4 * ((_MAX_SCREENSHOT_BYTES + 2) // 3):
        return False
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        return False
    if len(data) > _MAX_SCREENSHOT_BYTES or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False

    # Walk complete chunks so a PNG cut off after a valid header fails too.
    chunks = memoryview(data)
    compressed = bytearray()
    offset = 8
    previous_kind = None
    has_palette = False
    seen_idat = False
    while len(data) - offset >= 12:
        length, kind = struct.unpack_from(">I4s", data, offset)
        start = offset + 8
        end = start + length
        if end + 4 > len(data):
            return False
        checksum, = struct.unpack_from(">I", data, end)
        if binascii.crc32(chunks[offset + 4:end]) != checksum:
            return False
        if offset == 8:
            if kind != b"IHDR" or length != 13:
                return False
            width, height, depth, color, compression, filter_method, interlace = struct.unpack_from(
                ">IIBBBBB", data, start
            )
            channels, allowed_depths = _PNG_COLOR_FORMATS.get(color, (0, ()))
            if (not (0 < width < 2**31 and 0 < height < 2**31) or depth not in allowed_depths
                    or compression != 0 or filter_method != 0 or interlace not in (0, 1)):
                return False
        elif kind == b"PLTE":
            palette_limit = 1 << depth if color == 3 else 256
            if (has_palette or seen_idat or color in (0, 4) or length % 3
                    or not 1 <= length // 3 <= palette_limit):
                return False
            has_palette = True
        elif kind == b"IDAT":
            if seen_idat and previous_kind != b"IDAT":
                return False
            compressed.extend(chunks[start:end])
            seen_idat = True
        elif kind == b"IEND":
            return (length == 0 and end + 4 == len(data) and bool(compressed)
                    and (color != 3 or has_palette)
                    and _valid_png_scanlines(compressed, width, height, depth * channels, interlace))
        elif kind[0] & 0x20 == 0:  # unknown critical chunk, including a second IHDR
            return False
        previous_kind = kind
        offset = end + 4
    return False


class MCP:
    def __init__(self, ext_dir):
        manifest = json.loads((Path(ext_dir) / "manifest.json").read_text())
        self.p = subprocess.Popen(
            ["uv", "run", "--directory", ext_dir, manifest["entry_point"]],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        self._id = 0
        self.lines = queue.Queue()
        threading.Thread(target=self._read_lines, daemon=True).start()
        try:
            response = self._rpc("initialize", {
                "protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "bioroffice-functional-test", "version": "1.0"},
            })
            if "result" not in response:
                raise RuntimeError("MCP initialization failed")
            self._notify("notifications/initialized")
        except Exception:
            self.close()
            raise

    def _read_lines(self):
        try:
            for line in self.p.stdout:
                self.lines.put(line)
        finally:
            self.lines.put(None)

    def _send(self, obj):
        self.p.stdin.write((json.dumps(obj) + "\n").encode())
        self.p.stdin.flush()

    def _notify(self, method):
        self._send({"jsonrpc": "2.0", "method": method})

    def _rpc(self, method, params):
        self._id += 1
        self._send({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})
        deadline = time.monotonic() + 180
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(f"MCP {method} timed out")
            try:
                line = self.lines.get(timeout=remaining)
            except queue.Empty:
                raise RuntimeError(f"MCP {method} timed out") from None
            if not line:
                raise RuntimeError("MCP server closed the pipe")
            msg = json.loads(line)
            if msg.get("id") == self._id:
                return msg

    def cli(self, *argv):
        arguments = {"command": [str(a) for a in argv]}
        msg = self._rpc("tools/call", {"name": "officecli", "arguments": arguments})
        if "error" in msg:
            raise RuntimeError(f"RPC error: {msg['error']}")
        result = msg["result"]
        content = result.get("content", [])
        text = "".join(c.get("text", "") for c in content)
        if result.get("isError"):
            raise RuntimeError(text)
        if argv[:1] == ("view",) and "screenshot" in argv and not any(
            _is_png_image(item) for item in content
        ):
            raise RuntimeError("The screenshot response contained no valid PNG image.")
        return text

    def tools(self):
        return self._rpc("tools/list", {})["result"]["tools"]

    def close(self):
        try:
            self.p.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.p.stdout.close()


def P(*pairs):
    """--prop key=value pairs as argv."""
    out = []
    for pair in pairs:
        out += ["--prop", pair]
    return out


def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"  [{status}] {label}" + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        FAILURES.append(f"{label}: {detail}")


def validate(mcp, path):
    result = json.loads(mcp.cli("validate", path, "--json"))
    return isinstance(result, dict) and result.get("success") is True


def test_powerpoint(mcp, out_dir):
    print("\n=== PowerPoint ===")
    f = str(out_dir / "quarterly-review.pptx")
    mcp.cli("create", f)
    mcp.cli("add", f, "/", "--type", "slide", *P("title=Q4 2026 Business Review", "background=1A1A2E"))
    mcp.cli("add", f, "/slide[1]", "--type", "shape",
            *P("text=Prepared by BiorOffice", "x=2cm", "y=10cm", "w=20cm", "h=2cm",
               "size=18", "color=AAAAEE", "align=center"))
    mcp.cli("add", f, "/", "--type", "slide", *P("title=Revenue Highlights", "background=1A1A2E"))
    mcp.cli("add", f, "/slide[2]", "--type", "shape",
            *P("text=Revenue grew 25% year-over-year\\nGross margin improved to 62%",
               "x=2cm", "y=4cm", "w=21cm", "h=5cm", "size=22", "color=FFFFFF"))
    mcp.cli("add", f, "/slide[2]", "--type", "table", *P("rows=3", "cols=3", "x=2cm", "y=10cm", "w=20cm"))
    mcp.cli("add", f, "/", "--type", "slide", *P("title=Outlook"))
    mcp.cli("add", f, "/slide[3]", "--type", "notes", *P("text=Close with the 2027 expansion plan."))
    mcp.cli("save", f)

    outline = mcp.cli("view", f, "outline")
    check("3 slides present", "Slide 3" in outline, outline[:200])
    check("title on slide 1", "Q4 2026 Business Review" in outline, outline[:200])
    slide_text = mcp.cli("view", f, "text")
    check("content text on slide 2", "Revenue grew 25%" in slide_text, slide_text[:300])
    shapes = mcp.cli("get", f, "/slide[2]", "--depth", "1")
    check("table added to slide 2", "table" in shapes.lower(), shapes[:300])
    check("pptx OpenXML valid", validate(mcp, f))
    check("pptx file exists on disk", Path(f).stat().st_size > 5000)


def test_word(mcp, out_dir):
    print("\n=== Word ===")
    f = str(out_dir / "annual-report.docx")
    mcp.cli("create", f)
    mcp.cli("add", f, "/body", "--type", "paragraph", *P("text=Annual Report 2026", "style=Title"))
    mcp.cli("add", f, "/body", "--type", "paragraph", *P("text=Executive Summary", "style=Heading1"))
    mcp.cli("add", f, "/body", "--type", "paragraph",
            *P("text=Revenue increased by 25% year-over-year, driven by strong product adoption."))
    # Rich run formatting: bold + color the matched text
    mcp.cli("set", f, "/body/p[3]", *P("find=25%", "bold=true", "color=C00000"))
    mcp.cli("add", f, "/body", "--type", "paragraph", *P("text=Financial Results", "style=Heading1"))
    mcp.cli("add", f, "/body", "--type", "table", *P("rows=3", "cols=3", "style=TableGrid"))
    mcp.cli("set", f, "/body/tbl[1]/tr[1]/tc[1]", *P("text=Metric", "bold=true"))
    mcp.cli("set", f, "/body/tbl[1]/tr[1]/tc[2]", *P("text=2025", "bold=true"))
    mcp.cli("set", f, "/body/tbl[1]/tr[2]/tc[1]", *P("text=Revenue ($M)"))
    mcp.cli("set", f, "/body/tbl[1]/tr[2]/tc[2]", *P("text=128.4"))
    mcp.cli("add", f, "/", "--type", "header", *P("text=BiorOffice Inc. — Confidential"))
    mcp.cli("add", f, "/", "--type", "footer", *P("text=Annual Report 2026"))
    mcp.cli("add", f, "/body", "--type", "paragraph", *P("text=For more information visit "))
    mcp.cli("add", f, "/body/p[5]", "--type", "hyperlink",
            *P("text=our investor site", "url=https://example.com/investors"))
    mcp.cli("save", f)

    text = mcp.cli("view", f, "text")
    check("title text present", "Annual Report 2026" in text, text[:200])
    check("body paragraph present", "25% year-over-year" in text, text[:300])
    cell = mcp.cli("get", f, "/body/tbl[1]/tr[2]/tc[1]")
    check("table cell content present", "Revenue ($M)" in cell, cell[:300])
    annotated = mcp.cli("view", f, "annotated")
    heading = mcp.cli("get", f, "/body/p[2]")
    check("heading style applied", "styleId=Heading1" in heading, heading[:400])
    check("bold find-format applied", "bold" in annotated.lower(), annotated[:400])
    check("docx OpenXML valid", validate(mcp, f))
    check("docx file exists on disk", Path(f).stat().st_size > 3000)


def test_excel(mcp, out_dir):
    print("\n=== Excel ===")
    f = str(out_dir / "sales-model.xlsx")
    mcp.cli("create", f)
    # Lookup sheet
    mcp.cli("add", f, "/", "--type", "sheet", *P("name=Rates"))
    mcp.cli("set", f, "/Rates/A1", *P("value=Region"))
    mcp.cli("set", f, "/Rates/B1", *P("value=Commission"))
    for i, (region, rate) in enumerate([("North", 0.08), ("South", 0.10), ("East", 0.07), ("West", 0.12)], start=2):
        mcp.cli("set", f, f"/Rates/A{i}", *P(f"value={region}"))
        mcp.cli("set", f, f"/Rates/B{i}", *P(f"value={rate}"))
    # Data sheet via batch (one save cycle)
    header = [
        {"command": "set", "path": "/Sheet1/A1", "props": {"value": "Region", "bold": "true", "fill": "1A1A2E", "color": "FFFFFF"}},
        {"command": "set", "path": "/Sheet1/B1", "props": {"value": "Units", "bold": "true", "fill": "1A1A2E", "color": "FFFFFF"}},
        {"command": "set", "path": "/Sheet1/C1", "props": {"value": "UnitPrice", "bold": "true", "fill": "1A1A2E", "color": "FFFFFF"}},
        {"command": "set", "path": "/Sheet1/D1", "props": {"value": "Revenue", "bold": "true", "fill": "1A1A2E", "color": "FFFFFF"}},
        {"command": "set", "path": "/Sheet1/E1", "props": {"value": "Commission", "bold": "true", "fill": "1A1A2E", "color": "FFFFFF"}},
        {"command": "set", "path": "/Sheet1/F1", "props": {"value": "Tier", "bold": "true", "fill": "1A1A2E", "color": "FFFFFF"}},
    ]
    rows = [("North", 120, 49.5), ("South", 80, 75.0), ("East", 200, 19.99), ("West", 45, 320.0), ("North", 60, 49.5)]
    data = []
    for r, (region, units, price) in enumerate(rows, start=2):
        data += [
            {"command": "set", "path": f"/Sheet1/A{r}", "props": {"value": region}},
            {"command": "set", "path": f"/Sheet1/B{r}", "props": {"value": str(units)}},
            {"command": "set", "path": f"/Sheet1/C{r}", "props": {"value": str(price), "format": "#,##0.00"}},
            # Revenue = Units * UnitPrice
            {"command": "set", "path": f"/Sheet1/D{r}", "props": {"formula": f"=B{r}*C{r}", "format": "$#,##0.00"}},
            # Commission via cross-sheet VLOOKUP
            {"command": "set", "path": f"/Sheet1/E{r}", "props": {"formula": f"=ROUND(D{r}*VLOOKUP(A{r},Rates!$A$2:$B$5,2,FALSE),2)", "format": "$#,##0.00"}},
            # Tier via nested IF
            {"command": "set", "path": f"/Sheet1/F{r}", "props": {"formula": f"=IF(D{r}>=10000,\"Gold\",IF(D{r}>=5000,\"Silver\",\"Bronze\"))"}},
        ]
    summary = [
        {"command": "set", "path": "/Sheet1/H1", "props": {"value": "TotalRevenue", "bold": "true"}},
        {"command": "set", "path": "/Sheet1/H2", "props": {"formula": "=SUM(D2:D6)", "format": "$#,##0.00"}},
        {"command": "set", "path": "/Sheet1/I1", "props": {"value": "NorthRevenue", "bold": "true"}},
        {"command": "set", "path": "/Sheet1/I2", "props": {"formula": "=SUMIFS(D2:D6,A2:A6,\"North\")", "format": "$#,##0.00"}},
        {"command": "set", "path": "/Sheet1/J1", "props": {"value": "AvgBigDeals", "bold": "true"}},
        {"command": "set", "path": "/Sheet1/J2", "props": {"formula": "=AVERAGEIF(D2:D6,\">5000\")"}},
        {"command": "set", "path": "/Sheet1/K1", "props": {"value": "WeightedPrice", "bold": "true"}},
        {"command": "set", "path": "/Sheet1/K2", "props": {"formula": "=SUMPRODUCT(B2:B6,C2:C6)/SUM(B2:B6)", "format": "0.00"}},
    ]
    mcp.cli("batch", f, "--commands", json.dumps(header + data + summary))
    # Named range, conditional formatting, chart
    mcp.cli("add", f, "/", "--type", "namedrange", *P("name=TotalRevenue", "refersTo=Sheet1!$H$2"))
    mcp.cli("add", f, "/Sheet1", "--type", "cf", *P("range=D2:D6", "type=colorscale"))
    mcp.cli("add", f, "/Sheet1", "--type", "chart",
            *P("type=bar", "dataRange=Sheet1!A1:B6", "title=Units by Region", "anchor=H4:P20"))
    mcp.cli("save", f)

    # Verify computed formula values
    def cell_value(path):
        return mcp.cli("get", f, path)

    d2 = cell_value("/Sheet1/D2")            # 120*49.5 = 5940
    check("Revenue formula computed (D2=5940)", "5940" in d2, d2)
    e2 = cell_value("/Sheet1/E2")            # 5940*0.08 = 475.2
    check("VLOOKUP commission computed (E2=475.2)", "475.2" in e2, e2)
    f2 = cell_value("/Sheet1/F2")            # 5940 -> Silver
    check("nested IF tier computed (F2=Silver)", "Silver" in f2, f2)
    h2 = cell_value("/Sheet1/H2")            # total 5940+6000+3998+14400+2970 = 33308
    check("SUM total computed (H2=33308)", "33308" in h2, h2)
    i2 = cell_value("/Sheet1/I2")            # north 5940+2970 = 8910
    check("SUMIFS computed (I2=8910)", "8910" in i2, i2)
    chart = mcp.cli("get", f, "/Sheet1", "--depth", "1")
    check("chart present on Sheet1", "chart" in chart.lower(), chart[:300])
    check("xlsx OpenXML valid", validate(mcp, f))
    check("xlsx file exists on disk", Path(f).stat().st_size > 5000)


def test_dynamic_skills(mcp):
    print("\n=== Dynamic skill loading (load_skill) ===")
    catalog = mcp.cli("load_skill")
    for name, marker in [("pptx", "slide"), ("word", "docx"), ("excel", "xlsx")]:
        body = mcp.cli("load_skill", name)
        check(f"load_skill {name} returns its own guidance",
              len(body) > 2000 and body != catalog and marker in body.lower(), f"{len(body)} chars")


def test_tool_surface(mcp):
    print("\n=== Tool surface ===")
    tools = mcp.tools()
    check("exactly one tool, officecli", [t["name"] for t in tools] == ["officecli"], str([t["name"] for t in tools]))
    schema = tools[0]["inputSchema"] if tools else {}
    check("officecli takes a command line (string or argv array)",
          schema.get("required") == ["command"] and "anyOf" in schema.get("properties", {}).get("command", {}),
          json.dumps(schema)[:300])


def main():
    ext_dir = sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / ".config/biorouter/extensions/bioroffice")
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp(prefix="bioroffice-test-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Extension dir: {ext_dir}")
    print(f"Output dir:    {out_dir}")
    # The launcher must stop OfficeCLI's self-update and its rewrite of skill
    # files installed for other agents under the home folder.
    officecli_home = Path.home() / ".officecli"
    home_state_before = officecli_home.exists()
    mcp = MCP(ext_dir)
    try:
        test_tool_surface(mcp)
        test_dynamic_skills(mcp)
        test_powerpoint(mcp, out_dir)
        test_word(mcp, out_dir)
        test_excel(mcp, out_dir)
    finally:
        mcp.close()
    if not home_state_before:
        check("engine wrote no ~/.officecli state", not officecli_home.exists(), str(officecli_home))
    print("\n" + "=" * 50)
    if FAILURES:
        print(f"RESULT: {len(FAILURES)} FAILURE(S)")
        for f in FAILURES:
            print(" -", f)
        sys.exit(1)
    print("RESULT: ALL CHECKS PASSED")
    print(f"Artifacts: {out_dir}")


if __name__ == "__main__":
    main()
