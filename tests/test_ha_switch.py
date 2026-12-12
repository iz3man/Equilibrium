import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from HaManager.HaManager import HaManager  # noqa: E402


class FakeDomain:
    def __init__(self, calls):
        self.calls = calls
        self.services = {"turn_on": None, "turn_off": None, "toggle": None}

    def __getattr__(self, name):
        if name in ("turn_on", "turn_off", "toggle"):
            return lambda **kw: self.calls.append((name, kw))
        raise AttributeError(name)


class FakeClient:
    def __init__(self):
        self.calls = []
        self.domains = []

    def get_domain(self, name):
        self.domains.append(name)
        return FakeDomain(self.calls)


def make():
    m = HaManager.__new__(HaManager)
    m.client = FakeClient()
    m.homeassistant_domain = None
    return m


def test_switch_actions_use_homeassistant_domain():
    m = make()
    m.turn_on("switch.hyperion_switch")
    m.turn_off("switch.hyperion_switch")
    m.toggle("light.x")
    assert m.client.domains == ["homeassistant"]  # fetched once, then cached
    assert m.client.calls == [("turn_on", {"entity_id": "switch.hyperion_switch"}),
                              ("turn_off", {"entity_id": "switch.hyperion_switch"}),
                              ("toggle", {"entity_id": "light.x"})]
