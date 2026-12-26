# strap-lock

Keeps the session unlocked while a paired Bluetooth LE wearable is nearby, locks
when it leaves and unlocks when it returns. Requires Python 3.14, PyGObject,
logind and Noctalia. No root and no PAM changes.

- **Idle and present:** not locked. **Idle and absent:** locked.
- **Locked by hand:** auto-unlock only after the wearable has left and come back.
- **After suspend, or on any error:** the password is required.

Presence requires a link encrypted with the stored bonding key, so a cloned
address is not enough. A radio relay could still extend the range, and signal
strength is only a rough distance: this is meant for a home machine.

## Setup

1. Pair the wearable with `bluetoothctl`.
2. Copy `config.toml.example` to `~/.config/strap-lock/config.toml` and set `address`.
3. Check it with `strap-lock probe`.
4. Run `systemctl --user enable --now strap-lock.service`.
5. In `swayidle/config`, replace only the plain lock timeout with the line below and
   keep the separate monitor power lines. It still locks if the daemon is not running.

```
timeout 300 '$HOME/.local/bin/strap-lock idle || noctalia msg session lock' resume '$HOME/.local/bin/strap-lock active'
```

Logs: `journalctl --user -u strap-lock`. Tests: `python3 strap-lock/test_strap_lock.py`.
