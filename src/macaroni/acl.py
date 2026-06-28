"""Access control for Macaroni — who may command the agent, and what they may do.

Safe by default: anyone not explicitly whitelisted is **blocked**. The owner
(you) always has full capability. Tiers map to capability sets so you can grant
graduated trust.

Config lives at ``~/.macaroni/permissions.json``:

    {
      "owner": "you@icloud.com",
      "default_role": "blocked",
      "roles": {
        "owner":   {"capabilities": ["*"]},
        "trusted": {"capabilities": ["command", "read", "tools", "send_self"]},
        "limited": {"capabilities": ["command", "send_self"]},
        "blocked": {"capabilities": []}
      },
      "people": {
        "+14255550123": "trusted",
        "mom@icloud.com": "limited"
      }
    }
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

HOME = os.path.expanduser(os.environ.get("MACARONI_HOME", "~/.macaroni"))
CONFIG_PATH = os.path.join(HOME, "permissions.json")

# Canonical capabilities.
CMD = "command"        # may issue commands at all (gates whether we even respond)
READ = "read"          # may trigger reads of the owner's data (messages, etc.)
TOOLS = "tools"        # may run tools / take actions
SEND_SELF = "send_self"      # replies may be sent back to this person
SEND_OTHERS = "send_others"  # may cause sends to third parties (dangerous)
ADMIN = "admin"        # may change settings / permissions
WILDCARD = "*"

ALL_CAPS = [CMD, READ, TOOLS, SEND_SELF, SEND_OTHERS, ADMIN]

DEFAULT_ROLES: dict[str, list[str]] = {
    "owner": [WILDCARD],
    "trusted": [CMD, READ, TOOLS, SEND_SELF],
    "limited": [CMD, SEND_SELF],
    "blocked": [],
}


@dataclass
class Permissions:
    owner: str
    roles: dict[str, list[str]] = field(default_factory=lambda: dict(DEFAULT_ROLES))
    people: dict[str, str] = field(default_factory=dict)
    default_role: str = "blocked"

    # -- role / capability resolution ------------------------------------- #
    def role_for(self, handle: str | None) -> str:
        if handle and handle == self.owner:
            return "owner"
        if handle and handle in self.people:
            return self.people[handle]
        return self.default_role

    def caps_for(self, handle: str | None) -> set[str]:
        caps = self.roles.get(self.role_for(handle), [])
        if WILDCARD in caps:
            return set(ALL_CAPS)
        return set(caps)

    def can(self, handle: str | None, capability: str) -> bool:
        return capability in self.caps_for(handle)

    def command_handles(self) -> set[str]:
        """Handles allowed to issue commands (always includes the owner). This is
        the privacy gate: the listener only reads messages from these senders."""
        allowed = {self.owner}
        for handle, role in self.people.items():
            caps = self.roles.get(role, [])
            if WILDCARD in caps or CMD in caps:
                allowed.add(handle)
        return allowed

    # -- persistence ------------------------------------------------------- #
    def to_dict(self) -> dict:
        return {
            "owner": self.owner,
            "default_role": self.default_role,
            "roles": {k: {"capabilities": list(v)} for k, v in self.roles.items()},
            "people": dict(self.people),
        }

    def save(self, path: str = CONFIG_PATH) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump(self.to_dict(), fh, indent=2)
            fh.write("\n")

    @classmethod
    def from_dict(cls, data: dict, owner_fallback: str) -> "Permissions":
        roles = {k: list(v.get("capabilities", [])) for k, v in data.get("roles", {}).items()}
        for k, v in DEFAULT_ROLES.items():
            roles.setdefault(k, list(v))
        return cls(
            owner=data.get("owner") or owner_fallback,
            roles=roles,
            people=dict(data.get("people", {})),
            default_role=data.get("default_role", "blocked"),
        )

    @classmethod
    def load_or_default(cls, owner: str, path: str = CONFIG_PATH) -> "Permissions":
        """Load the config if present; otherwise an owner-only default (everyone
        else blocked) — i.e. exactly today's behavior until you whitelist people."""
        if os.path.exists(path):
            try:
                with open(path) as fh:
                    return cls.from_dict(json.load(fh), owner_fallback=owner)
            except (ValueError, OSError):
                pass
        return cls(owner=owner)
