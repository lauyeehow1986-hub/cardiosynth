/*
  CardioSynth v3.0 Device Addon — Tracks 7 (Cath-Lab / EP) & 8 (MCS / Valves)
  Evaluate AFTER supercollider/cardio_6track_receiver.scd is running on UDP 57120.
  Notice: For creative composition and educational auditory display, not clinical diagnosis.
*/
(
~busT7 = Bus.audio(s, 2);
~busT8 = Bus.audio(s, 2);

SynthDef(\cardioT7_Rotablator, {
    arg out = 0, rpm = 165000, droop = 0.11, dur = 2.2, amp = 0.42, pan = 0.35;
    var f0 = (rpm / 60.0).clip(1800, 3400);
    var env = EnvGen.ar(Env.linen(0.12, (dur - 0.30).max(0.2), 0.18), doneAction: Done.freeSelf);
    var plaque = EnvGen.kr(Env([0, 1, 0], [dur * 0.5, dur * 0.5], \sine)) * droop.clip(0.0, 0.25);
    var freq = f0 * (1.0 - plaque);
    var whine = (SinOsc.ar(freq) * 0.55) + (SinOsc.ar(freq * 2.0) * 0.25);
    var scrape = BPF.ar(WhiteNoise.ar, (freq * 1.4).clip(1200, 7500), 0.25) * plaque * 3.5;
    Out.ar(out, Pan2.ar(HPF.ar((whine + scrape) * env * amp, 400), pan));
}).add;

SynthDef(\cardioT7_ShockwaveIVL, {
    arg out = 0, freq = 2650, amp = 0.65, pan = -0.25;
    var snap = WhiteNoise.ar * EnvGen.ar(Env.perc(0.0005, 0.008));
    var ring = SinOsc.ar(freq.clip(1200, 5200)) * EnvGen.ar(Env.perc(0.001, 0.055));
    var sub  = SinOsc.ar(105) * EnvGen.ar(Env.perc(0.001, 0.075), doneAction: Done.freeSelf);
    Out.ar(out, Pan2.ar(((snap * 0.7) + (ring * 0.45) + (sub * 0.45)) * amp, pan));
}).add;

SynthDef(\cardioT7_ICDShock, {
    arg out = 0, chargeDur = 2.4, amp = 0.62;
    var sweep = XLine.kr(420, 3200, chargeDur);
    var whine = SinOsc.ar(sweep) * EnvGen.kr(Env([0, 0.35, 0.45, 0], [0.1, chargeDur - 0.15, 0.05]));
    var trig  = DelayN.ar(Impulse.ar(0), 4.0, chargeDur + 0.18);
    var boom  = (SinOsc.ar(64) * 0.8 + PinkNoise.ar * 0.6) * EnvGen.ar(Env.perc(0.002, 0.42), trig, doneAction: Done.freeSelf);
    Out.ar(out, Pan2.ar(Limiter.ar((whine + boom) * amp, 0.89), 0.0));
}).add;

SynthDef(\cardioT8_LVAD, {
    arg out = 0, rpm = 5400, amp = 0.24, gate = 1;
    var f0 = (rpm / 60.0).clip(60, 140);
    var pulse = 1.0 - (0.07 * EnvGen.kr(Env.perc(0.08, 0.22), Impulse.kr(0.5)));
    var freq = f0 * pulse;
    var sig = (SinOsc.ar(freq) * 0.6) + (SinOsc.ar(freq * 2) * 0.25) + (SinOsc.ar(freq * 3) * 0.08);
    var env = EnvGen.kr(Env.asr(0.8, 1.0, 1.0), gate, doneAction: Done.freeSelf);
    Out.ar(out, Pan2.ar(HPF.ar(sig, 30) * env * amp, 0.0));
}).add;

SynthDef(\cardioT8_MechValve, {
    arg out = 0, freq = 3400, amp = 0.55, pan = 0.0;
    var sig = (SinOsc.ar(freq) + (SinOsc.ar(freq * 1.414) * 0.55)) * EnvGen.ar(Env.perc(0.0005, 0.018), doneAction: Done.freeSelf);
    Out.ar(out, Pan2.ar(HPF.ar(sig, 1200) * amp, pan));
}).add;

SynthDef(\cardioV3DeviceBusSum, {
    arg b7 = 0, b8 = 0, g7 = 0.65, g8 = 0.50;
    var sum = (In.ar(b7, 2) * g7) + (In.ar(b8, 2) * g8);
    Out.ar(0, Limiter.ar(HPF.ar(LeakDC.ar(sum), 20.0), 0.891, 0.01));
}).add;

s.sync;
~v3SumSynth = Synth(\cardioV3DeviceBusSum, [\b7, ~busT7, \b8, ~busT8], ~grpFx, \addToTail);

OSCdef(\cardioDevRotablator, { |msg| Synth(\cardioT7_Rotablator, [\out, ~busT7, \rpm, msg[1].asFloat, \droop, msg[2].asFloat, \dur, msg[3].asFloat], ~grpSources) }, '/cardio/device/rotablator', recvPort: ~cardioPort);
OSCdef(\cardioDevShockwave,  { |msg| Synth(\cardioT7_ShockwaveIVL, [\out, ~busT7, \freq, msg[1].asFloat, \amp, msg[2].asFloat], ~grpSources) }, '/cardio/device/shockwave_ivl', recvPort: ~cardioPort);
OSCdef(\cardioDevICD,        { |msg| Synth(\cardioT7_ICDShock, [\out, ~busT7, \chargeDur, msg[1].asFloat], ~grpSources) }, '/cardio/device/icd_shock', recvPort: ~cardioPort);
OSCdef(\cardioDevMechValve,  { |msg| Synth(\cardioT8_MechValve, [\out, ~busT8, \freq, msg[1].asFloat, \amp, msg[2].asFloat], ~grpSources) }, '/cardio/device/mechanical_valve', recvPort: ~cardioPort);

~cardioDeviceSelfTest = {
    var local = NetAddr("127.0.0.1", ~cardioPort);
    Routine({
        var lvad = Synth(\cardioT8_LVAD, [\out, ~busT8, \rpm, 5400], ~grpSources);
        local.sendMsg('/cardio/device/rotablator', 168000.0, 0.14, 2.5);
        0.5.wait;
        4.do({ local.sendMsg('/cardio/device/shockwave_ivl', 2800.0, 0.65); 1.0.wait });
        local.sendMsg('/cardio/device/icd_shock', 2.0);
        2.6.wait;
        lvad.set(\gate, 0);
        "CardioSynth v3.0 Device Self-Test complete.".postln;
    }).play;
};

"=== CardioSynth v3.0 Tracks 7 & 8 Device Addon READY on UDP :% ===".format(~cardioPort).postln;
)
