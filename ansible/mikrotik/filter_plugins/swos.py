# -*- coding: utf-8 -*-
# Analysis for swos_port_map.yml: compare what each SwOS port sees with the
# port names set in SwOS and the expected device MACs in host_vars.

from __future__ import annotations

import re


def _norm(mac):
    return str(mac).upper().replace("-", ":")


def swos_findings(hosts, results, expected, uplinks, uplink_min_macs=8,
                  default_name_re=r"^(Port\d+|SFP\+?\d+)?$"):
    """Turn per-switch port data into report rows and findings.

    hosts    -- inventory hostnames
    results  -- registered swos_port_map results, same order
    expected -- swos_expected_macs per host ({port: mac})
    uplinks  -- swos_uplink_ports per host (extra port numbers that are uplinks)
    Returns {rows: {host: [str]}, findings: [{level, host, port, msg}]}.
    """
    switches = [
        dict(host=h, ports=(r or {}).get("ports"), expected=e or {}, uplinks=[int(x) for x in (u or [])],
             error=None if (r or {}).get("ports") is not None else ((r or {}).get("msg") or "no data"))
        for h, r, e, u in zip(hosts, results, expected, uplinks)
    ]
    default_re = re.compile(default_name_re)
    seen = {}  # mac -> [(host, port, name)] on non-uplink ports
    for sw in switches:
        for p in sw.get("ports") or []:
            if len(p["macs"]) < uplink_min_macs and p["port"] not in (sw.get("uplinks") or []):
                for m in p["macs"]:
                    seen.setdefault(m, []).append((sw["host"], p["port"], p["name"]))

    rows, findings = {}, []

    def add(level, host, port, msg):
        findings.append(dict(level=level, host=host, port=port, msg=msg))

    for sw in switches:
        host = sw["host"]
        if sw.get("error"):
            add("error", host, None, sw["error"])
            continue
        expected = {int(k): _norm(v) for k, v in (sw.get("expected") or {}).items()}
        out = []
        for p in sw["ports"]:
            n, name, macs = p["port"], p["name"], p["macs"]
            named = not default_re.match(name or "")
            label = name if named else "(unnamed)"
            uplink = len(macs) >= uplink_min_macs or n in (sw.get("uplinks") or [])
            exp = expected.get(n)
            if uplink:
                status = "%d MACs, not checked" % len(macs)
            elif exp and exp in macs:
                status = "ok"
            elif exp:
                elsewhere = [s for s in seen.get(exp, []) if (s[0], s[1]) != (host, n)]
                if elsewhere:
                    h2, p2, n2 = elsewhere[0]
                    status = "MOVED"
                    add("moved", host, n, "%s (%s) expected here, now seen on %s port %s (%s)"
                        % (label, exp, h2, p2, n2 if not default_re.match(n2 or "") else "unnamed"))
                else:
                    status = "expected device absent"
                    add("absent", host, n, "%s: %s not seen (off or unplugged?)" % (label, exp))
            elif macs and not named:
                status = "unlabelled"
                add("unlabelled", host, n, "device(s) on an unnamed port: %s" % ", ".join(macs))
            elif not macs:
                status = "nothing seen" if named else "empty"
            else:
                status = "no expected MAC set"
            shown = "" if uplink else ", ".join(macs)
            out.append("%2s  %-16s %-22s %s" % (n, label[:16], status, shown))
        rows[host] = out
    order = {"error": 0, "moved": 1, "unlabelled": 2, "absent": 3}
    findings.sort(key=lambda f: (order.get(f["level"], 9), f["host"], f["port"] or 0))
    return dict(rows=rows, findings=findings)


class FilterModule:
    def filters(self):
        return {"swos_findings": swos_findings}
