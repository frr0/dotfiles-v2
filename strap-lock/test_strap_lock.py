import sys
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
loader = SourceFileLoader("strap_lock", str(Path(__file__).with_name("strap-lock")))
sl = module_from_spec(spec_from_loader("strap_lock", loader))
sys.modules["strap_lock"] = sl
loader.exec_module(sl)

CFG = sl.Config(address="AA:BB:CC:DD:EE:FF")


class PolicyTest(unittest.TestCase):
    def policy(self, locked=False):
        return sl.Policy(CFG, locked, 0)

    def feed(self, p, *states, offset=0):
        return [p.result(s, p.generation, offset)[0] for s in states]

    def auto_locked(self):
        p = self.policy()
        p.set_idle(True)
        self.assertEqual(self.feed(p, sl.AWAY, sl.AWAY), [None, "lock"])
        p.set_locked(True, 0)
        return p

    def test_no_probe_while_in_use(self):
        self.assertFalse(self.policy().wants_probe(0))

    def test_present_wearable_prevents_lock(self):
        p = self.policy()
        p.set_idle(True)
        self.assertEqual(self.feed(p, sl.AWAY, sl.NEAR, sl.AWAY, sl.WEAK, sl.AWAY), [None] * 5)

    def test_errors_lock_when_idle(self):
        p = self.policy()
        p.set_idle(True)
        self.assertEqual(self.feed(p, sl.ERROR, sl.ERROR), [None, "lock"])

    def test_failed_lock_is_retried(self):
        p = self.policy()
        p.set_idle(True)
        self.assertEqual(self.feed(p, *[sl.AWAY] * 3), [None, "lock", "lock"])

    def test_manual_lock_after_failed_auto_lock_is_not_armed(self):
        for state in (sl.NEAR, sl.WEAK):
            p = self.policy()
            p.set_idle(True)
            self.assertEqual(self.feed(p, sl.AWAY, sl.AWAY, state), [None, "lock", None])
            p.set_locked(True, 0)
            self.assertEqual(self.feed(p, sl.NEAR), [None])

    def test_errors_back_off_while_waiting_to_unlock(self):
        p = self.auto_locked()
        self.assertGreaterEqual(p.result(sl.ERROR, p.generation, 0)[1], 30)

    def test_auto_lock_unlocks_only_when_near(self):
        p = self.auto_locked()
        self.assertEqual(
            self.feed(p, sl.AWAY, sl.ERROR, sl.WEAK, sl.NEAR), [None, None, None, "unlock"])

    def test_manual_lock_needs_departure(self):
        p = self.policy()
        p.set_locked(True, 0)
        self.assertEqual(self.feed(p, *[sl.NEAR] * 5), [None] * 5)
        self.assertEqual(self.feed(p, *[sl.AWAY] * 3, sl.NEAR), [None] * 3 + ["unlock"])

    def test_errors_and_weak_signal_do_not_prove_departure(self):
        for state in (sl.ERROR, sl.WEAK):
            p = self.policy()
            p.set_locked(True, 0)
            self.assertEqual(self.feed(p, *[state] * 9, sl.NEAR), [None] * 10)

    def test_lock_state_unknown_at_start_is_not_armed(self):
        self.assertEqual(self.feed(self.policy(locked=True), sl.NEAR), [None])

    def test_suspend_requires_password(self):
        p = self.auto_locked()
        self.assertFalse(p.wants_probe(60))
        self.assertEqual(self.feed(p, sl.NEAR, offset=60), [None])

    def test_auto_unlock_works_again_after_password(self):
        p = self.auto_locked()
        p.set_locked(False, 60)
        self.assertEqual(self.feed(p, sl.AWAY, sl.AWAY, offset=60), [None, "lock"])
        p.set_locked(True, 60)
        self.assertEqual(self.feed(p, sl.NEAR, offset=60), ["unlock"])

    def test_stale_probe_is_ignored(self):
        p = self.auto_locked()
        old = p.generation
        p.set_locked(False, 0)
        p.set_locked(True, 0)
        self.assertEqual(p.result(sl.NEAR, old, 0)[0], None)
        self.assertEqual(self.feed(p, sl.NEAR), [None])

    def test_activity_cancels_pending_lock(self):
        p = self.policy()
        p.set_idle(True)
        old = p.generation
        self.feed(p, sl.AWAY)
        p.set_idle(False)
        self.assertEqual(p.result(sl.AWAY, old, 0)[0], None)

    def test_classify(self):
        self.assertEqual([sl.classify(r, CFG) for r in (-50, -72, -80, -90)],
                         [sl.NEAR, sl.NEAR, sl.WEAK, sl.AWAY])


class ProbeTest(unittest.TestCase):
    def test_unbonded_device_is_an_error(self):
        props = {"Address": "00:00:00:00:00:00", "Bonded": False, "AddressType": "public"}
        with (
            mock.patch.object(sl, "dbus_get", lambda _n, _p, _i, prop: props[prop]),
            mock.patch.object(sl.socket, "socket") as sock,
            self.assertLogs("strap-lock", "WARNING"),
        ):
            self.assertEqual(sl.probe(CFG), (sl.ERROR, None))
            sock.return_value.__enter__.return_value.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
