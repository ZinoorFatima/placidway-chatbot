"""A small robots.txt matcher with RFC 9309 semantics.

Why not urllib.robotparser: it applies rules in file order (first match
wins). PlacidWay's robots.txt starts its group with ``Allow: /``, so the
standard library would allow every path, including ``/rfi/`` and
``/ajax/`` which the file clearly disallows. RFC 9309 (and Google) use the
*longest* matching rule, with Allow winning ties. That is what this does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class _Group:
    agents: list[str] = field(default_factory=list)
    rules: list[tuple[bool, str]] = field(default_factory=list)  # (allow, pattern)


def _pattern_to_regex(pattern: str) -> re.Pattern[str]:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
    return re.compile("^" + regex + ("$" if anchored else ""))


class RobotsRules:
    def __init__(self, text: str):
        self.groups: list[_Group] = []
        current: _Group | None = None
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (part.strip() for part in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                # Consecutive User-agent lines share one group.
                if current is None or not last_was_agent:
                    current = _Group()
                    self.groups.append(current)
                current.agents.append(value.lower())
                last_was_agent = True
            elif key in ("allow", "disallow") and current is not None:
                if value:  # an empty Disallow means "allow everything"
                    current.rules.append((key == "allow", value))
                last_was_agent = False
            else:
                last_was_agent = False

    def _group_for(self, user_agent: str) -> _Group | None:
        token = user_agent.split("/", 1)[0].strip().lower()
        specific = [g for g in self.groups if any(a != "*" and a in token for a in g.agents)]
        if specific:
            return specific[0]
        return next((g for g in self.groups if "*" in g.agents), None)

    def can_fetch(self, user_agent: str, path: str) -> bool:
        group = self._group_for(user_agent)
        if group is None:
            return True
        best_len, allowed = -1, True
        for allow, pattern in group.rules:
            if _pattern_to_regex(pattern).match(path):
                length = len(pattern)
                if length > best_len or (length == best_len and allow):
                    best_len, allowed = length, allow
        return allowed
