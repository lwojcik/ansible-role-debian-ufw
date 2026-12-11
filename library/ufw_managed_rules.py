#!/usr/bin/python
# SPDX-License-Identifier: MIT
"""Keeps one named list of ufw rules in step with what was asked for."""

from __future__ import annotations

import ipaddress
import re

from ansible.module_utils.basic import AnsibleModule

DOCUMENTATION = r"""
---
module: ufw_managed_rules
short_description: Keep a named list of ufw rules in step with a wanted list
description:
  - Every rule it adds carries the comment C(<prefix>:<owner>:...), which is how it finds its own rules
    again. Rules without such a comment, and those of other owners, are never touched.
  - Rules that are wanted and missing are added first, then rules that are no longer wanted are deleted,
    so a rule that stays is never absent for a moment.
options:
  prefix:
    description: Starts the comment of every rule; letters, digits, C(_) and C(-).
    type: str
    required: true
  owner:
    description: Names the list; letters, digits, C(_) and C(-).
    type: str
    required: true
  rules:
    description: The wanted rules, in order.
    type: list
    elements: dict
    required: true
    suboptions:
      rule:
        description: C(allow) or C(limit).
        type: str
        default: allow
      direction:
        description: C(in) or C(out).
        type: str
        default: in
      port:
        description: A port or a range such as C(8000:8100).
        type: str
      proto:
        description: C(tcp) or C(udp).
        type: str
      from_ip:
        description: An address or network the rule is for.
        type: str
      first:
        description: Put the rule before all others, so it is matched before a C(limit) rule.
        type: bool
        default: false
"""

COMMENT = re.compile(r" comment '([^']*)'$")
ADDRESS = re.compile(r"\b(?:from|to) (\S+)")
NAME = re.compile(r"^[A-Za-z0-9_-]+$")
PORT = re.compile(r"^[0-9]{1,5}(:[0-9]{1,5})?$")


class Rule:
    def __init__(self, spec: dict, prefix: str, owner: str):
        self.rule = spec.get("rule") or "allow"
        self.direction = spec.get("direction") or "in"
        self.port = str(spec["port"]) if spec.get("port") not in (None, "") else ""
        self.proto = spec.get("proto") or ""
        self.from_ip = spec.get("from_ip") or ""
        self.first = bool(spec.get("first"))
        self.prefix = prefix
        self.owner = owner
        self.check()

    def check(self):
        if self.rule not in ("allow", "limit"):
            raise ValueError(f"rule must be allow or limit, not {self.rule!r}")
        if self.direction not in ("in", "out"):
            raise ValueError(f"direction must be in or out, not {self.direction!r}")
        if self.proto not in ("", "tcp", "udp"):
            raise ValueError(f"proto must be tcp or udp, not {self.proto!r}")
        if self.port:
            if not PORT.match(self.port):
                raise ValueError(f"{self.port!r} is not a port or a port range")
            for part in self.port.split(":"):
                if not 1 <= int(part) <= 65535:
                    raise ValueError(f"{self.port!r} is outside 1-65535")
        if self.proto and not self.port:
            raise ValueError("proto needs a port")
        if self.from_ip:
            try:
                ipaddress.ip_network(self.from_ip, strict=False)
            except ValueError as error:
                raise ValueError(f"{self.from_ip!r} is not an address or a network") from error
        if not self.port and not self.from_ip:
            raise ValueError("a rule needs a port or from_ip")
        if self.rule == "limit" and (self.direction == "out" or self.proto == "udp"):
            raise ValueError("limit is for incoming TCP")

    @property
    def key(self) -> str:
        parts = [self.rule, self.direction, self.proto or "-", self.port or "-", self.from_ip or "-"]
        return f"{self.prefix}:{self.owner}:" + ":".join(parts)

    def arguments(self) -> list[str]:
        args = [self.rule]
        if self.direction == "out":
            args.append("out")
        port = f"{self.port}/{self.proto}" if self.proto else self.port
        if self.from_ip and self.port:
            args += ["from", self.from_ip, "to", "any", "port", self.port]
            if self.proto:
                args += ["proto", self.proto]
        elif self.from_ip:
            args += ["from", self.from_ip]
        else:
            args.append(port)
        return args


def family(spec: str) -> str:
    """Which of ufw's two lists (IPv4 and IPv6) a rule is in: 4, 6 or both."""
    found = ADDRESS.search(spec)
    if not found or found.group(1) == "any":
        return "both"
    return "6" if ":" in found.group(1) else "4"


def main():
    module = AnsibleModule(
        argument_spec={
            "prefix": {"type": "str", "required": True},
            "owner": {"type": "str", "required": True},
            "rules": {"type": "list", "elements": "dict", "required": True},
        },
        supports_check_mode=True,
    )
    prefix = module.params["prefix"]
    owner = module.params["owner"]
    if not NAME.match(prefix):
        module.fail_json(msg="prefix may hold only letters, digits, '_' and '-'")
    if not NAME.match(owner):
        module.fail_json(msg="owner may hold only letters, digits, '_' and '-'")
    try:
        wanted = [Rule(spec, prefix, owner) for spec in module.params["rules"]]
    except (ValueError, KeyError) as error:
        module.fail_json(msg=f"Bad rule: {error}")
    keys = [rule.key for rule in wanted]
    if len(set(keys)) != len(keys):
        module.fail_json(msg="The same rule is listed twice")

    def added() -> list[str]:
        code, out, err = module.run_command(["ufw", "show", "added"])
        if code != 0:
            module.fail_json(msg=f"ufw show added failed: {err or out}")
        return [line for line in out.splitlines() if line.startswith("ufw ")]

    def ufw(*args: str):
        # --force only stops "delete" from asking; ufw rejects it in front of other commands.
        force = ["--force"] if args[0] == "delete" else []
        code, out, err = module.run_command(["ufw", *force, *args])
        if code != 0:
            module.fail_json(msg=f"ufw {' '.join(args)} failed: {(err or out).strip()}")

    def owned(lines: list[str]) -> dict[str, str]:
        mine = {}
        for line in lines:
            found = COMMENT.search(line)
            if found and found.group(1).startswith(f"{prefix}:{owner}:"):
                mine[found.group(1)] = line
        return mine

    present = owned(added())
    missing = [rule for rule in wanted if rule.key not in present]
    stale = [key for key in present if key not in keys]

    if module.check_mode or not (missing or stale):
        module.exit_json(changed=bool(missing or stale), added=[r.key for r in missing], removed=stale)

    for rule in (r for r in missing if not r.first):
        ufw(*rule.arguments(), "comment", rule.key)

    # ufw lists every IPv4 rule before every IPv6 rule and only inserts into the list the rule belongs
    # to, and it cannot insert into an empty list. Insert where the list starts, or append.
    for rule in (r for r in missing if r.first):
        lines = added()
        # "insert" skips a rule that exists and leaves its comment, so it would be added again on every
        # run. Adding it the plain way updates the comment where the rule stands.
        spec = "ufw " + " ".join(rule.arguments())
        if any(COMMENT.sub("", line) == spec for line in lines):
            ufw(*rule.arguments(), "comment", rule.key)
            continue
        mine = family(" ".join(rule.arguments()))
        v4 = sum(1 for line in lines if family(line) in ("4", "both"))
        v6 = sum(1 for line in lines if family(line) in ("6", "both"))
        if mine == "6":
            position = v4 + 1 if v6 else 0
        else:
            position = 1 if v4 else 0
        if position:
            ufw("insert", str(position), *rule.arguments(), "comment", rule.key)
        else:
            ufw(*rule.arguments(), "comment", rule.key)

    for key in stale:
        spec = COMMENT.sub("", present[key])[len("ufw "):]
        ufw("delete", *spec.split())

    module.exit_json(changed=True, added=[r.key for r in missing], removed=stale)


if __name__ == "__main__":
    main()
