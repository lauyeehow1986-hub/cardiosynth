// CardioSynth v7.0 — Faust Physical-Modeling Mechanical Prosthetic Valve (for @grame/faustwasm)
import("stdfaust.lib");
trig = button("valve_click");
freq = hslider("click_freq_hz", 3400, 1800, 5600, 1);
decay = hslider("decay_s", 0.018, 0.005, 0.08, 0.001);
exc = no.noise * en.ar(0.0004, 0.003, trig);
body = exc : fi.resonbp(freq, 18, 1.0) + 0.55 * (exc : fi.resonbp(freq * 1.414, 14, 1.0));
process = body * en.ar(0.0005, decay, trig) <: _, _;
