# OpenWrt Spine-Leaf Mesh Builder

Start with [CONTEXT](CONTEXT.md), then load only the owners and dependencies
needed for the task. [AGENTS.md](../../AGENTS.md) defines project conventions;
[local RepoContext](../../.agents/skills/repocontext/SKILL.md) defines the
workflow. [README](../../README.md) is the human-facing Russian guide.

| Task | Primary contract | Check related contracts |
| --- | --- | --- |
| Graph, link, address, AWG, MTU, Babel | [Topology](components/topology.md) | exit, materials, access, operations |
| AUTO, DIRECT, SPLIT, devices, LuCI | [EXIT](components/exit.md) | topology, firewall, dns, provisioning |
| VPN users, ACL, DHCP, Wi-Fi, PPPoE | [Access](components/access.md) | topology, firewall, materials, dns, monitoring |
| fw4, iptables, ipset, NAT, nDPI | [Firewall](components/firewall.md) | exit, deployment, monitoring |
| Local names, upstream, DoH recovery, national domains | [DNS](components/dns.md) | access, exit, provisioning |
| JSON, layout, migrate, firstboot, APK, firmware, validation | [Provisioning](components/provisioning.md) | all generated consumers |
| VPS, preflight, networkd, systemd, deploy | [Deployment](components/server-deployment.md) | firewall, topology, materials, monitoring |
| Encryption, permanent material, PKI, SSH identity | [Materials](components/materials.md) | provisioning, deployment, access |
| Counters, snapshots, SQLite, Grafana start | [Monitoring](components/monitoring.md) | firewall, deployment, operations |
| Logs, watchdog, SSH, iperf, graph rendering | [Operations](components/operations.md) | topology, exit, dns, deployment |

Use [MANIFEST](MANIFEST.json) for exact source ownership/dependencies and
snapshot hashes; [COVERAGE](COVERAGE.md) for semantic review and executed
checks. Revalidate source at point of use. For significant changes design
contract and acceptance criteria first, implement, verify and sync. Do not
promote undocumented observations to approved requirements.
