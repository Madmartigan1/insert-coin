#!/usr/bin/env python3
"""A stand-in for BlueZ's bluetoothctl in the tests (INSERT_COIN_BLUETOOTHCTL): answers like the real one, with its
colour codes and prompts, and writes every line it gets to $FAKE_BT_LOG. $FAKE_BT says what happens:
ps3 = a PS3 pad asks to be authorized after default-agent; off = Bluetooth switched off; deny = pairing needs a yes; restart = bluetoothd restarts once after default-agent."""
import os, sys

LOG = os.environ.get("FAKE_BT_LOG")
MODE = os.environ.get("FAKE_BT", "")
P = "\x1b[0;94m[bluetooth]\x1b[0m# "


def out(s, end="\n"):
    sys.stdout.write(s + end); sys.stdout.flush()


def ask(q):
    out("\x1b[0;91m[agent]\x1b[0m " + q, end="")
    a = sys.stdin.readline().strip(); note("answer " + a); return a


def note(s):
    if LOG:
        with open(LOG, "a") as f: f.write(s + "\n")


out("Waiting to connect to bluetoothd..." + P, end="")
if MODE != "old": out("\rAgent registered")                       # a terminal's bluetoothctl registers one itself
for line in sys.stdin:
    cmd = line.strip(); note(cmd)
    if cmd == "quit": break
    if cmd.startswith("agent"): out("Agent registered")             # "agent on": the older ones
    elif cmd == "default-agent":
        out("Default agent request successful")
        if MODE == "ps3":
            if ask("Authorize service 00001124-0000-1000-8000-00805f9b34fb (yes/no): ") == "yes":
                out("[\x1b[0;93mNEW\x1b[0m] Device 10:00:00:00:00:03 PLAYSTATION(R)3 Controller")
        if MODE == "restart" and not os.environ.get("FAKE_BT_RESTARTED"):    # bluetoothd restarts once
            os.environ["FAKE_BT_RESTARTED"] = "1"
            out("Waiting to connect to bluetoothd...\nAgent registered")
        if MODE == "ps3-audio":
            ask("Authorize service 0000110b-0000-1000-8000-00805f9b34fb (yes/no): ")
    elif cmd == "show":
        out("Controller 00:11:22:33:44:55 (public)\n\tPowered: " + ("no" if MODE == "off" else "yes"))
    elif cmd == "devices": out("Device 10:00:00:00:00:09 Old Pad")
    elif cmd == "scan on":
        out("Discovery started")
        out("[\x1b[0;93mNEW\x1b[0m] Device AA:00:00:00:00:02 Living Room Speaker")
        out("[\x1b[0;93mNEW\x1b[0m] Device AA:00:00:00:00:01 AA-00-00-00-00-01")
        out("[\x1b[0;93mCHG\x1b[0m] Device AA:00:00:00:00:01 Name: Wireless Controller")
        out("[\x1b[0;93mNEW\x1b[0m] Device 10:00:00:00:00:09 Old Pad")
    elif cmd == "scan off": out("Discovery stopped")
    elif cmd.startswith("remove "): out(f"[\x1b[0;91mDEL\x1b[0m] Device {cmd.split()[1]} Old Pad\nDevice has been removed")
    elif cmd.startswith("pair "):
        a = cmd.split()[1]; out(f"Attempting to pair with {a}")
        if ask("Confirm passkey 123456 (yes/no): ") == "yes": out("[CHG] Device " + a + " Paired: yes\nPairing successful")
        else: out("Failed to pair: org.bluez.Error.AuthenticationRejected")
    elif cmd.startswith("trust "): out(f"[CHG] Device {cmd.split()[1]} Trusted: yes\nChanging {cmd.split()[1]} trust succeeded")
    elif cmd.startswith("connect "): out(f"Attempting to connect to {cmd.split()[1]}\nConnection successful")
    out(P, end="")
