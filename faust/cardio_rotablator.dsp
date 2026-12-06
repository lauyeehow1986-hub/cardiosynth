// CardioSynth v7.0 — Faust Rotablator 140k-180k RPM Burr + Plaque Droop (for @grame/faustwasm)
import("stdfaust.lib");
rpm = hslider("burr_rpm", 165000, 140000, 180000, 500) : si.smoo;
plaque = hslider("plaque_contact", 0.0, 0.0, 1.0, 0.01) : si.smoo;
gain = hslider("gain", 0.35, 0.0, 0.8, 0.01) : si.smoo;
f0 = (rpm / 60.0) * (1.0 - 0.11 * plaque);
whine = 0.55 * os.osc(f0) + 0.25 * os.osc(f0 * 2.0);
scrape = no.noise : fi.resonbp(f0 * 1.4, 4.0, 1.0) * plaque * 1.4;
process = (whine + scrape) * gain : fi.highpass(2, 400) <: _, _;
