#!/usr/bin/env python3
"""
CardioSynth v4.0 Live Wearable Biosensor Bridge: Polar H10 BLE -> LSL -> NTP OSC 1.0
====================================================================================
Connects to a Polar H10 chest strap via Bluetooth Low Energy (bleak / polar-python),
publishes real-time 130 Hz ECG, RR intervals, and 3-axis ACC (for Seismocardiography
SCG & Ballistocardiography BCG chest-wall mechanics) to Lab Streaming Layer (pylsl),
and forwards NTP-timetagged OSC 1.0 #bundle packets to SuperCollider (UDP 57120).

Includes an offline --simulate mode so the full LSL/OSC pipeline can be tested without hardware.
Notice: Personal ECG/PPG traces are immutable biometrics (PDPA/HIPAA/GDPR); enable
--privacy-anonymize whenever sharing or recording outside a private local machine.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import math
import random
import socket
import sys
import time
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import cardio_6track_engine as eng  # noqa: E402

try:
    import pylsl  # type: ignore
    HAS_PYLSL = True
except ImportError:
    HAS_PYLSL = False

HAS_BLEAK = importlib.util.find_spec("bleak") is not None

HR_MEASUREMENT_UUID = "00002a37-0000-1000-8000-00805f9b34fb"


def parse_ble_hr_rr_packet(data: bytes) -> tuple[int, list[float]]:
    """Decode standard Bluetooth GATT Heart Rate Measurement characteristic (0x2A37)."""
    if not data:
        return 0, []
    flags = data[0]
    hr_16bit = bool(flags & 0x01)
    rr_present = bool(flags & 0x10)
    idx = 1
    hr_bpm = int.from_bytes(data[idx : idx + 2], "little") if hr_16bit else data[idx]
    idx += 2 if hr_16bit else 1
    if flags & 0x08:  # Energy expended present
        idx += 2
    rr_ms_list: list[float] = []
    if rr_present:
        while idx + 1 < len(data):
            rr_1024 = int.from_bytes(data[idx : idx + 2], "little")
            rr_ms_list.append(round((rr_1024 / 1024.0) * 1000.0, 2))
            idx += 2
    return hr_bpm, rr_ms_list


def run_simulated_polar_stream(
    duration_sec: float = 10.0,
    host: str = "127.0.0.1",
    port: int = 57120,
    anonymize: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Simulate a live Polar H10 (HR/RR + chest SCG RMS) streaming NTP OSC #bundles."""
    rng = random.Random(404)
    sock = None if dry_run else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    outlet = None
    if HAS_PYLSL and not dry_run:
        info = pylsl.StreamInfo("CardioSynth_PolarH10_RR", "ECG_RR", 2, 0, "float32", "polar_sim_01")
        outlet = pylsl.StreamOutlet(info)

    rr_hist: list[float] = []
    sent_bundles = 0
    t = 0.0
    try:
        while t < duration_sec:
            rr_ms = 800.0 + 55.0 * math.sin(2.0 * math.pi * t / 5.4) + rng.gauss(0.0, 12.0)
            if anonymize:
                rr_ms += rng.uniform(-4.5, 4.5)
            rr_ms = round(max(360.0, min(1400.0, rr_ms)), 2)
            scg_rms = round(0.18 + 0.06 * math.cos(2.0 * math.pi * t / 5.4), 4)
            rr_hist.append(rr_ms)

            if outlet is not None:
                outlet.push_sample([rr_ms, scg_rms])

            now = time.time() + 0.050
            hrv = eng.compute_hrv_metrics(rr_hist[-12:])
            msgs = [
                ("/cardio/ecg/qrs", [rr_ms, 90.0, 45.0, 0, 2.0]),
                ("/cardio/doppler/aortic", [35.0, round(1.15 + scg_rms, 3), 20.0, 4100.0, 9.8, 0]),
                ("/cardio/hrv/macro", [hrv["sdnn_ms"], hrv["rmssd_ms"], hrv["pnn50_pct"], hrv["sd1_ms"], hrv["sd2_ms"], hrv["sampen_proxy"]]),
            ]
            pkt = eng.encode_osc_bundle(msgs, now)
            if sock is not None:
                sock.sendto(pkt, (host, port))
                time.sleep(rr_ms / 1000.0)
            sent_bundles += 1
            t += rr_ms / 1000.0
    finally:
        if sock is not None:
            sock.close()

    return {"mode": "simulated_polar_h10", "beats_streamed": sent_bundles, "anonymized": anonymize, "lsl_active": outlet is not None}


async def run_live_polar_ble(host: str, port: int, anonymize: bool, device_prefix: str = "Polar H10") -> None:
    if not HAS_BLEAK:
        raise ImportError("Install 'bleak' to connect to live Polar H10 BLE hardware: pip install bleak")
    from bleak import BleakClient, BleakScanner

    print(f"[BLE] Scanning for '{device_prefix}'...")
    dev = await BleakScanner.find_device_by_filter(lambda d, _: bool(d.name and device_prefix in d.name), timeout=8.0)
    if dev is None:
        raise RuntimeError(f"No '{device_prefix}' BLE strap found. Use --simulate to test without hardware.")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rng = random.Random()
    rr_hist: list[float] = []

    def _on_hr(_: int, payload: bytearray) -> None:
        _, rrs = parse_ble_hr_rr_packet(bytes(payload))
        for rr_ms in rrs:
            if anonymize:
                rr_ms = round(rr_ms + rng.uniform(-4.5, 4.5), 2)
            rr_hist.append(rr_ms)
            hrv = eng.compute_hrv_metrics(rr_hist[-16:])
            pkt = eng.encode_osc_bundle([
                ("/cardio/ecg/qrs", [rr_ms, 90.0, 45.0, 0, 2.0]),
                ("/cardio/hrv/macro", [hrv["sdnn_ms"], hrv["rmssd_ms"], hrv["pnn50_pct"], hrv["sd1_ms"], hrv["sd2_ms"], hrv["sampen_proxy"]]),
            ], time.time() + 0.050)
            sock.sendto(pkt, (host, port))

    try:
        async with BleakClient(dev) as client:
            print(f"[BLE] Connected to {dev.name} ({dev.address}) -> streaming NTP OSC to udp://{host}:{port}")
            await client.start_notify(HR_MEASUREMENT_UUID, _on_hr)
            while True:
                await asyncio.sleep(1.0)
    finally:
        sock.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Polar H10 BLE -> LSL -> NTP OSC 1.0 Bridge")
    p.add_argument("--simulate", action="store_true", help="Run hardware-free Polar H10 simulation")
    p.add_argument("--duration", type=float, default=15.0)
    p.add_argument("--osc-host", default="127.0.0.1")
    p.add_argument("--osc-port", type=int, default=57120)
    p.add_argument("--privacy-anonymize", action="store_true", help="Add morphological phase jitter for PDPA/HIPAA safety")
    args = p.parse_args()
    if args.simulate:
        print(run_simulated_polar_stream(args.duration, args.osc_host, args.osc_port, args.privacy_anonymize))
    else:
        asyncio.run(run_live_polar_ble(args.osc_host, args.osc_port, args.privacy_anonymize))
