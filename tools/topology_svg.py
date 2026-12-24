#!/usr/bin/env python3

from .topology_metrics import SpeedIndex, TopologyRoles, node_id
from .topology_svg_geometry import (
    add_overview_directed_link,
    add_overview_ring_links,
    build_overview_layout,
)
from .topology_svg_theme import (
    add_node,
    add_topology_link_legend,
    finish_svg,
    start_svg,
    topology_link_color,
)


def render_topology_overview_svg(
    roles: TopologyRoles,
    speeds: SpeedIndex,
    title: str,
    generated_text: str,
    topology_only_data: bool,
) -> str:
    spines = list(roles.spines)
    public_exits = list(roles.public_exits)
    reverse_exits = list(roles.reverse_exits)
    leafs = roles.leafs
    layout = build_overview_layout(
        spines,
        public_exits,
        reverse_exits,
        leafs,
    )
    width = layout.width
    height = layout.height
    exit_y = layout.exit_y
    spine_y = layout.spine_y
    leaf_y = layout.leaf_y
    direct_exit_y = layout.direct_exit_y
    exit_pos = layout.exit_pos
    spine_pos = layout.spine_pos
    leaf_pos = layout.leaf_pos
    direct_exit_pos = layout.direct_exit_pos
    spine_ring_envelope = layout.spine_ring_envelope

    if topology_only_data:
        origin = "Topology from generated AWG/UCI topology"
        direction_text = "configured links"
    else:
        origin = "Measured topology overview"
        direction_text = "measured links with topology colors"

    subtitle = (
        f"{origin} at {generated_text}; {direction_text}; "
        "real/generated links; spine ring, exit ring, leaf-spine, "
        "spine-exit / exit-spine lanes, leaf-exit direct, mirrored exit ring; "
        "wrap stubs shown"
    )
    out = start_svg(width, height, f"{title}: topology", subtitle)

    out.append(f'<text x="35" y="{exit_y + 4}" class="row-label">exit</text>')
    out.append(f'<text x="35" y="{spine_y + 4}" class="row-label">spine</text>')
    out.append(f'<text x="35" y="{leaf_y + 4}" class="row-label">leaf</text>')
    if public_exits:
        out.append(
            f'<text x="35" y="{direct_exit_y + 4}" class="row-label">exit</text>'
        )

    # Light background links first.
    for leaf, leaf_xy in leaf_pos.items():
        leaf_id = node_id("router", leaf)
        for spine, spine_xy in spine_pos.items():
            spine_id = node_id("router", spine)
            metric = speeds.directed("mesh", leaf_id, spine_id)
            add_overview_directed_link(
                out,
                leaf_xy,
                spine_xy,
                leaf_id,
                spine_id,
                "mesh",
                metric,
                "topology-link",
                topology_link_color("leaf-spine"),
            )

        for exit_name, exit_xy in direct_exit_pos.items():
            exit_id = node_id("server", exit_name)
            metric = speeds.directed("exit", leaf_id, exit_id)
            add_overview_directed_link(
                out,
                leaf_xy,
                exit_xy,
                leaf_id,
                exit_id,
                "exit",
                metric,
                "topology-primary-link",
                topology_link_color("leaf-exit"),
            )

    for spine, spine_xy in spine_pos.items():
        spine_id = node_id("router", spine)
        for exit_name, exit_xy in exit_pos.items():
            exit_id = node_id("server", exit_name)
            out_metric = speeds.directed("exit", spine_id, exit_id)
            add_overview_directed_link(
                out,
                spine_xy,
                exit_xy,
                spine_id,
                exit_id,
                "exit",
                out_metric,
                "topology-primary-link",
                topology_link_color("spine-exit"),
                offset=-4.0,
            )

            in_metric = speeds.directed("exit-in", exit_id, spine_id)
            # Draw ExitIn on the same visual segment as ExitOut, but on the
            # other side of it.  This keeps the two logical tunnels visible
            # without fixed red/blue colors.
            add_overview_directed_link(
                out,
                exit_xy,
                spine_xy,
                exit_id,
                spine_id,
                "exit-in",
                in_metric,
                "topology-primary-link topology-reverse-link",
                topology_link_color("exit-spine"),
                offset=-4.0,
            )

    # Ring links are drawn above the full-mesh background.
    add_overview_ring_links(
        out,
        spines,
        "router",
        "mesh",
        spine_pos,
        speeds,
        outer_wrap=spine_ring_envelope,
        stroke_override=topology_link_color("spine-spine"),
    )
    add_overview_ring_links(
        out,
        public_exits,
        "server",
        "exit-exit",
        exit_pos,
        speeds,
        stroke_override=topology_link_color("exit-exit"),
    )
    # The bottom exit row is a direct leaf->public-exit view.  Do not draw
    # the exit-exit ring there; the public-exit ring is shown only on the top
    # exit row, where reverse exits are also visible as non-ring nodes.

    for name, (x, y) in exit_pos.items():
        add_node(out, x, y, name, "exit-node", title=node_id("server", name))
    for name, (x, y) in spine_pos.items():
        add_node(out, x, y, name, "spine-node", title=node_id("router", name))
    for name, (x, y) in leaf_pos.items():
        add_node(out, x, y, name, "leaf-node", title=node_id("router", name))
    for name, (x, y) in direct_exit_pos.items():
        add_node(
            out,
            x,
            y,
            name,
            "exit-node",
            title=f"{node_id('server', name)} (direct view)",
        )

    add_topology_link_legend(out, 35, height - 55)

    return finish_svg(out)
