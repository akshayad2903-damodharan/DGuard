"""One in-memory registry per consistent schema/policy session."""
from collections import defaultdict


class Registry:
    def __init__(self):
        self.groups = defaultdict(list)
        self.trusted = {}

    def register(self, outcome, trust=False):
        if "KEY" in outcome.rule_ids:
            if trust:
                raise ValueError("Cannot trust an invalid key")
            return
        key = outcome.scope
        versions = self.groups[key]
        if trust:
            if outcome.critical or versions or key in self.trusted:
                raise ValueError("Seed an independently reviewed reference before incoming rows")
            self.trusted[key] = (outcome.signature, outcome.record_id)
            return
        versions.append(outcome)
        if key in self.trusted:
            signature, ref = self.trusted[key]
            outcome.duplicate("REPLAY" if signature == outcome.signature else "CONFLICT", ref)
        elif len(versions) > 1:
            first = versions[0]
            if first.status == "conflict":
                outcome.duplicate("CONFLICT", first.record_id)
            elif outcome.signature == first.signature:
                outcome.duplicate("REPLAY", first.record_id)
            else:
                # Previously returned outcomes stay live while the session is open.
                for item in versions:
                    item.duplicate("CONFLICT", outcome.record_id if item is first else first.record_id)
