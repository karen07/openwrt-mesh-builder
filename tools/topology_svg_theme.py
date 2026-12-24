#!/usr/bin/env python3
import html
import textwrap

from .default import TOPOLOGY_NODE_R as NODE_R
from .topology_svg_colors import LINK_GROUP_COLORS


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def topology_link_color(group: str) -> str:
    return LINK_GROUP_COLORS[group]


def add_style(out: list[str]) -> None:
    # Escape the style tag to avoid a false HTML classification by file(1).
    out.append("""
\x3cstyle>
  text {
    font-family: Arial, sans-serif;
    fill: #111827;
  }
  .title {
    font-size: 22px;
    font-weight: 700;
    text-anchor: middle;
  }
  .subtitle {
    font-size: 12px;
    fill: #4b5563;
    text-anchor: middle;
  }
  .node {
    fill: #f8fafc;
    stroke: #111827;
    stroke-width: 1.6;
  }
  .spine-node {
    fill: #dbeafe;
    stroke: #2563eb;
  }
  .leaf-node {
    fill: #dcfce7;
    stroke: #16a34a;
  }
  .exit-node {
    fill: #ffedd5;
    stroke: #ea580c;
  }
  .node-label {
    font-size: 11px;
    font-weight: 700;
    fill: #0f172a;
    text-anchor: middle;
    dominant-baseline: middle;
  }
  .row-label {
    font-size: 12px;
    fill: #374151;
    font-weight: 700;
    text-anchor: start;
  }
  .topology-link {
    fill: none;
    stroke-linecap: round;
    stroke-width: 1.9;
    opacity: 0.78;
  }
  .topology-primary-link {
    fill: none;
    stroke-linecap: round;
    stroke-width: 1.9;
    opacity: 0.78;
  }
  .topology-ring-link {
    fill: none;
    stroke-linecap: round;
    stroke-width: 1.9;
    opacity: 0.78;
  }
  .legend {
    font-size: 11px;
    fill: #4b5563;
  }
\x3c/style>
""")


def wrap_svg_subtitle(text: str, width: int) -> list[str]:
    # Keep long subtitles inside the SVG viewport.  SVG text does not wrap by
    # itself, so use a conservative character-width estimate for 12px Arial.
    max_chars = max(70, (width - 120) // 7)
    return textwrap.wrap(
        text,
        width=max_chars,
        break_long_words=False,
        break_on_hyphens=False,
    )


def start_svg(width: int, height: int, title: str, subtitle: str) -> list[str]:
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
    ]
    add_style(out)
    out.append(f'<text x="{width // 2}" y="30" class="title">{esc(title)}</text>')

    subtitle_lines = wrap_svg_subtitle(subtitle, width)
    if subtitle_lines:
        out.append(f'<text x="{width // 2}" y="52" class="subtitle">')
        for idx, line in enumerate(subtitle_lines):
            dy = 0 if idx == 0 else 14
            out.append(f'<tspan x="{width // 2}" dy="{dy}">{esc(line)}</tspan>')
        out.append("</text>")

    return out


def add_node(
    out: list[str], x: int, y: int, label: str, class_name: str, title: str = ""
) -> None:
    out.append(f'<g>{f"<title>{esc(title)}</title>" if title else ""}')
    out.append(f'<circle class="node {class_name}" cx="{x}" cy="{y}" r="{NODE_R}"/>')
    out.append(f'<text class="node-label" x="{x}" y="{y}">{esc(label)}</text>')
    out.append("</g>")


def add_topology_link_legend(out: list[str], x: int, y: int) -> None:
    items = [
        ("spine-spine", "spine-spine"),
        ("leaf-spine", "leaf-spine"),
        ("exit-exit", "exit-exit"),
        ("spine-exit", "spine-exit"),
        ("exit-spine", "exit-spine"),
        ("leaf-exit", "leaf-exit"),
    ]
    col_w = 145
    row_h = 18
    for idx, (group, text) in enumerate(items):
        col = idx % 3
        row = idx // 3
        xx = x + col * col_w
        yy = y + row * row_h
        color = LINK_GROUP_COLORS[group]
        out.append(
            f'<line x1="{xx}" y1="{yy}" x2="{xx + 26}" y2="{yy}" '
            f'stroke="{color}" stroke-width="3"/>'
        )
        out.append(
            f'<text x="{xx + 34}" y="{yy + 4}" class="legend">' f"{esc(text)}</text>"
        )


def finish_svg(out: list[str]) -> str:
    out.append("</svg>")
    out.append("")
    return "\n".join(out)
