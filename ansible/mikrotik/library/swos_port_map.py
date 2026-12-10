#!/usr/bin/python
# -*- coding: utf-8 -*-
# Read-only port map of a MikroTik SwOS switch over SNMP v2c.
# Pure Python (no pysnmp / net-snmp), so it runs in the Semaphore container
# without installing anything.

from __future__ import annotations

DOCUMENTATION = r"""
module: swos_port_map
short_description: Read port names and learned MAC addresses from a SwOS switch over SNMP v2c
description:
  - Walks IF-MIB ifName (the port names set in SwOS), BRIDGE-MIB
    dot1dBasePortIfIndex and dot1dTpFdbPort (the MAC address table), and
    returns one entry per port with its name and the MACs learned on it.
  - Read-only. Uses only the Python standard library.
options:
  host:
    description: Switch address.
    type: str
    required: true
  community:
    description: SNMP v2c read community.
    type: str
    required: true
  port:
    description: SNMP UDP port.
    type: int
    default: 161
  timeout:
    description: Seconds to wait for each response.
    type: float
    default: 3
  retries:
    description: Extra attempts per request.
    type: int
    default: 2
"""

RETURN = r"""
sys_name:
  description: sysName.0 (the SwOS identity).
  type: str
sys_location:
  description: sysLocation.0.
  type: str
ports:
  description: One entry per bridge port, in port order.
  type: list
  elements: dict
  contains:
    port: {description: Port number, type: int}
    name: {description: Port name set in SwOS (ifName), type: str}
    macs: {description: MACs learned on the port, upper-case colon form, type: list}
"""

import os
import socket

from ansible.module_utils.basic import AnsibleModule

OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"
OID_SYS_LOCATION = "1.3.6.1.2.1.1.6.0"
OID_IF_NAME = "1.3.6.1.2.1.31.1.1.1.1"
OID_BASE_PORT_IFINDEX = "1.3.6.1.2.1.17.1.4.1.2"
OID_FDB_PORT = "1.3.6.1.2.1.17.4.3.1.2"

# --- minimal BER ----------------------------------------------------------


def _len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, value):
    return bytes([tag]) + _len(len(value)) + value


def _int(n):
    b = n.to_bytes(max(1, (n.bit_length() + 8) // 8), "big", signed=True)
    return _tlv(0x02, b)


def _oid(dotted):
    parts = [int(x) for x in dotted.split(".")]
    out = bytearray([parts[0] * 40 + parts[1]])
    for p in parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.append(0x80 | (p & 0x7F))
            p >>= 7
        out += bytes(reversed(chunk))
    return _tlv(0x06, bytes(out))


def _read(buf, i):
    tag = buf[i]
    n = buf[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(buf[i:i + k], "big")
        i += k
    return tag, buf[i:i + n], i + n


def _decode_oid(v):
    parts = [v[0] // 40, v[0] % 40]
    acc = 0
    for b in v[1:]:
        acc = (acc << 7) | (b & 0x7F)
        if not b & 0x80:
            parts.append(acc)
            acc = 0
    return ".".join(str(p) for p in parts)


def _decode_value(tag, v):
    if tag in (0x02, 0x41, 0x42, 0x43, 0x46):  # INTEGER, Counter32, Gauge32, TimeTicks, Counter64
        return int.from_bytes(v, "big", signed=(tag == 0x02))
    if tag == 0x04:
        return v
    if tag == 0x06:
        return _decode_oid(v)
    return None  # NULL, noSuchObject, noSuchInstance, endOfMibView


class Snmp:
    def __init__(self, host, community, port, timeout, retries):
        self.addr = (host, port)
        self.community = community.encode()
        self.timeout = timeout
        self.retries = retries

    def _request(self, pdu_tag, oid, non_repeaters=0, max_rep=0):
        req_id = int.from_bytes(os.urandom(3), "big")
        varbind = _tlv(0x30, _tlv(0x30, _oid(oid) + _tlv(0x05, b"")))
        pdu = _tlv(pdu_tag, _int(req_id) + _int(non_repeaters) + _int(max_rep) + varbind)
        msg = _tlv(0x30, _int(1) + _tlv(0x04, self.community) + pdu)  # version 1 = v2c
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(self.timeout)
        try:
            for _ in range(self.retries + 1):
                sock.sendto(msg, self.addr)
                try:
                    while True:
                        data, _addr = sock.recvfrom(65535)
                        result = self._parse(data, req_id)
                        if result is not None:
                            return result
                except socket.timeout:
                    continue
        finally:
            sock.close()
        raise TimeoutError(
            "no SNMP response from %s (wrong community, SNMP off, or not allowed from here)" % self.addr[0])

    @staticmethod
    def _parse(data, req_id):
        _t, msg, _ = _read(data, 0)
        i = 0
        _t, _ver, i = _read(msg, i)
        _t, _comm, i = _read(msg, i)
        _t, pdu, i = _read(msg, i)
        j = 0
        _t, rid, j = _read(pdu, j)
        if int.from_bytes(rid, "big") != req_id:
            return None
        _t, err, j = _read(pdu, j)
        _t, _idx, j = _read(pdu, j)
        if int.from_bytes(err, "big"):
            raise RuntimeError("SNMP error-status %d" % int.from_bytes(err, "big"))
        _t, vbl, j = _read(pdu, j)
        out = []
        k = 0
        while k < len(vbl):
            _t, vb, k = _read(vbl, k)
            _t, oidv, m = _read(vb, 0)
            vtag, val, _m = _read(vb, m)
            out.append((_decode_oid(oidv), vtag, _decode_value(vtag, val)))
        return out

    def get(self, oid):
        res = self._request(0xA0, oid)
        return res[0][2] if res else None

    def walk(self, base):
        """{suffix: value} for every OID under base (GETBULK)."""
        out = {}
        cur = base
        prefix = base + "."
        while True:
            rows = self._request(0xA5, cur, 0, 25)
            if not rows:
                return out
            for oid, vtag, val in rows:
                if vtag == 0x82 or not oid.startswith(prefix):
                    return out
                out[oid[len(prefix):]] = val
                cur = oid


def _text(v):
    return v.decode("utf-8", "replace").strip() if isinstance(v, bytes) else ("" if v is None else str(v))


def main():
    module = AnsibleModule(
        argument_spec=dict(
            host=dict(type="str", required=True),
            community=dict(type="str", required=True, no_log=True),
            port=dict(type="int", default=161),
            timeout=dict(type="float", default=3),
            retries=dict(type="int", default=2),
        ),
        supports_check_mode=True,
    )
    p = module.params
    snmp = Snmp(p["host"], p["community"], p["port"], p["timeout"], p["retries"])
    try:
        sys_name = _text(snmp.get(OID_SYS_NAME))
        sys_location = _text(snmp.get(OID_SYS_LOCATION))
        if_names = {int(k): _text(v) for k, v in snmp.walk(OID_IF_NAME).items()}
        port_ifindex = {int(k): v for k, v in snmp.walk(OID_BASE_PORT_IFINDEX).items()}
        fdb = snmp.walk(OID_FDB_PORT)
    except (TimeoutError, RuntimeError, OSError, IndexError) as e:
        module.fail_json(msg="%s: %s" % (p["host"], e))

    macs = {}
    for suffix, bport in fdb.items():
        octets = suffix.split(".")
        if len(octets) != 6:
            continue
        macs.setdefault(bport, []).append(":".join("%02X" % int(o) for o in octets))

    ports = [
        dict(port=bp, name=if_names.get(ifidx, ""), macs=sorted(macs.get(bp, [])))
        for bp, ifidx in sorted(port_ifindex.items())
    ]
    module.exit_json(changed=False, sys_name=sys_name, sys_location=sys_location, ports=ports)


if __name__ == "__main__":
    main()
