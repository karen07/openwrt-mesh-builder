# OpenWrt Spine-Leaf Mesh Builder - RepoContext

Development entry point: [AGENTS.md](../../AGENTS.md). Local workflow:
[RepoContext skill](../../.agents/skills/repocontext/SKILL.md).
Read [CONTEXT](CONTEXT.md) first, then the owners for the task below. Public
human-facing documentation and examples: [README](../../README.md).

| Task / keywords | Owner | Related owners |
| --- | --- | --- |
| Graph, link, address, AWG, MTU, Babel | [topology](components/topology.md) | [exit](components/exit.md), [materials](components/materials.md), [operations](components/operations.md) |
| AUTO, DIRECT, devices, LuCI, policy routing | [exit](components/exit.md) | [firewall](components/firewall.md), [DNS](components/dns.md), [provisioning](components/provisioning.md) |
| ACL, VPN, trusted/transit, DHCP, Wi-Fi, PPPoE | [access](components/access.md) | [topology](components/topology.md), [firewall](components/firewall.md), [DNS](components/dns.md), [materials](components/materials.md) |
| fw4, iptables, ipset, NAT, nDPI, guard | [firewall](components/firewall.md) | [exit](components/exit.md), [deployment](components/server-deployment.md), [monitoring](components/monitoring.md) |
| DNS, DoH, dnsmasq, national domains | [DNS](components/dns.md) | [exit](components/exit.md), [provisioning](components/provisioning.md) |
| JSON, schema, generation, clean, APK, firmware | [provisioning](components/provisioning.md) | all generated consumers |
| VPS, preflight, networkd, systemd, deploy | [deployment](components/server-deployment.md) | [firewall](components/firewall.md), [topology](components/topology.md), [materials](components/materials.md) |
| Encryption, private material, SSH identity | [materials](components/materials.md) | [provisioning](components/provisioning.md), [deployment](components/server-deployment.md), [access](components/access.md) |
| EXIT counters, SQLite, Grafana | [monitoring](components/monitoring.md) | [firewall](components/firewall.md), [deployment](components/server-deployment.md), [operations](components/operations.md) |
| Logs, watchdog, SSH commands, iperf, diagrams | [operations](components/operations.md) | [topology](components/topology.md), [exit](components/exit.md), [DNS](components/dns.md), [deployment](components/server-deployment.md) |

Check [COVERAGE](COVERAGE.md) and [MANIFEST](MANIFEST.json) for review status,
source ownership, dependencies and snapshot hashes. Partial review is not
verification of all implementation behavior. Load relevant source at point
of use. For behavioral changes update intended contract and acceptance checks,
implement the smallest sufficient change, verify, then sync owners and hashes.
Do not treat undocumented implementation behavior as approved intent.
