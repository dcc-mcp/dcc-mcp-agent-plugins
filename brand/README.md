# Agent Plugins brand assets

DCC-MCP artwork, Studio `0.2.0-rc.1` (candidate, 2026-12-12, sRGB).
The source snapshot is identified by SHA-256 because the Studio files were
local at export time. No artwork checkout is required at runtime.

The README and Codex plugin use the 1200 × 560 light and dark PNGs.
The 512 × 512 composer icon also ships in the generated site's header.
The plugin manifest uses the light action token `#1559BC`. Installer
buttons show product names without vendor symbols. The centralized MCP
Registry manifest still points to its previously published immutable commit.
The release ZIP builder reads `HEAD:plugins/dcc-mcp`, so only committed
assets enter that archive.

Run `node brand/build.mjs <artwork-root>` from this repository to rebuild
the self-contained light SVG and all three PNGs. This optional export
uses `@resvg/resvg-js` 2.6.2 from the artwork checkout with system fonts
disabled. The site and package builders use the exported PNGs directly.

The refreshed family wordmarks retain their native paths and aspect ratio.
The square-and-circle Buddy speech symbol introduces the four-port branch.
The icon uses the dark family symbol, Buddy and the same four destinations.
The footer follows the Studio 32-unit capitals in `tools/identity.mjs` with
local I, L, R, X and divider strokes. The green branch and package label use
the matching theme's `success` color. The footer also uses `text`, `secondary`
and `action`. The original approved distribution concept and exact footer
are recorded below. No vendor artwork is used.

## Source and export checksums

| File | SHA-256 |
| --- | --- |
| `studio/system.json` | `4eabbf54ad9cc758b91e0524cc709a6cc261ec1eef07ad50be9ffad635d2aa5d` |
| `studio/brand/family/dcc-mcp-wordmark-light.svg` | `2723442c48e3275de73e3fcbfd59103cc1592cddebe963fe47af4d95b0ea7fd1` |
| `studio/brand/family/dcc-mcp-wordmark-dark.svg` | `d21dd3e0d2a85cd50b347a368309bffb54909a38f5a6fe6b83d1979cc473bea1` |
| `studio/brand/family/mark-dark.svg` | `3b30e9ee7103d2b6c337f8879aed3ecd065b015eb47d45044c0160e503548893` |
| `studio/brand/buddy/mark-light.svg` | `0d27409123ff1194e6601d616412249c692ea56d4eabf862db8363cae72cb409` |
| `studio/brand/buddy/mark-dark.svg` | `0ea515e9f1a548d286c1a8470994d9112e67358da87ec371dca52f972d8539bd` |
| `tools/identity.mjs` | `7d4b53a1c3a734f06787690b54cb8f9d06086fed032bf2414918ca02241564ed` |
| `brand/dcc-mcp-agent-plugins.svg` | `1a8ac8423e96b19cf30766d5bfb1eec10368e1d76668ea9e314e7c56f5e9f3e4` |
| `plugins/dcc-mcp/assets/logo.png` | `5d04563a9589ed2b29bd3b02789806c408bfe7c142ade79b523a7be39cf19630` |
| `plugins/dcc-mcp/assets/logo-dark.png` | `d212b624b8479d484d786fed2c4f15c4dee5008f49de77d5f4d0161806ba0582` |
| `plugins/dcc-mcp/assets/icon.png` | `f1d2e8f6464817fa2753e1bd10536413f2165c85dca4ceca53d619e1625639a9` |

## Archived direction from 2026-08-06

These ImageGen sources establish the approved four-port distribution motif,
label and composer concept. The current exports use Studio vectors.
One Skill bundle branches to four neutral runtime ports.

| Source | Role | SHA-256 |
| --- | --- | --- |
| `source/agent-plugins-light-imagegen.png` | Approved light lockup source | `754FCC9DD8C379514F5C6B58F800E000A3C36313AF4D0DBAE1568E2D24BDAE4D` |
| `source/agent-plugins-dark-imagegen.png` | Dark-theme derivative source | `1D1300DE4A65C892A90A74342B0C00D149B4C6861CACDD71DB7CEE903FB51AEE` |
| `source/agent-plugins-icon-imagegen.png` | Composer icon source | `ECDCCE16FE80942273E2A60B24ABCC72D50F6B5D3728F7AC6DA56DEE257521C0` |

### Original prompt record

The light lockup prompt preserved the approved DCC-MCP master and replaced the
earlier chip motif with one protocol ribbon branching into four neutral agent
runtime ports. It required the exact footer
`DIGITAL CONTENT CREATION | AGENT PLUGINS | MODEL CONTEXT PROTOCOL`, the shared
navy/blue/cyan palette, a teal project motif, a white background, and no vendor
logos, badges, cards, robots, puzzle pieces, extra labels, or watermark.

The dark lockup prompt changed only theme and contrast, using the approved dark
master treatment on `#081426` while preserving layout, four endpoints, footer,
and project colors.

The icon prompt extracted the protocol hexagon, pixel origin, and four-port
branch into a square, text-free composer icon with a strong 32 px silhouette.
