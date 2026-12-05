# BiorOffice provenance

BiorOffice 1.2.2 release source is in `BaranziniLab/biorouter-office`. The
extension ID, Python entry point and stable bundle name use `bioroffice`.

The Python launcher, MCP proxy, suite guide and test harness are in-house
Apache-2.0 work. Made by the Baranzini Lab (Wanjun Gu, UCSF).

OfficeCLI v1.0.163 by OfficeCLI (iOfficeAI) is licensed under Apache-2.0.
The upstream NOTICE credits goworm. The repository vendors OfficeCLI source
at commit `fecece3ee6054f419d2e8ecca899d7498142d417`. The four document guides
adapt the `officecli-docx`, `officecli-xlsx`, `officecli-pptx` and
`officecli-word-form` skills from that commit under Apache-2.0.
[Pinned OfficeCLI source](https://github.com/iOfficeAI/OfficeCLI/tree/fecece3ee6054f419d2e8ecca899d7498142d417)

The extension bundles the macOS arm64 asset. The launcher retrieves the other
supported assets from the same release and checks SHA-256 before use.
The checksum file also records two Alpine assets outside the launcher's
platform selection. The upstream OfficeCLI LICENSE, NOTICE and
THIRD-PARTY-NOTICES.txt are preserved in
`officecli/` and `extension/licenses/OfficeCLI/`.
[OfficeCLI build record](https://github.com/iOfficeAI/OfficeCLI/actions/runs/44686201114)

The root NOTICE records the .NET 10.0.15 distribution terms, the package and
assembly references for DocumentFormat.OpenXml and its framework package,
System.CommandLine and System.IO.Packaging, and the remaining native component
and package verification gaps. [NOTICE](NOTICE)

Curated and organized by Wanjun Gu, Baranzini Lab, UCSF.
