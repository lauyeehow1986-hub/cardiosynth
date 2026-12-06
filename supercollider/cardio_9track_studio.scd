/*
===============================================================================
  CardioSynth v4.0 — Unified 9-Track Qt Studio, Pharmacology FX & 10-Stem DiskOut
  SuperCollider 3.13 / 3.14 | UDP Port 57120 (supports NTP-timetagged #bundles)
===============================================================================
  TRACKS (Strict 4-Stage Execution Order: ~grpSources -> ~grpPad -> ~grpFx -> ~grpRec):
    T1 Ventricular FM   (80-450 Hz, L15)  | T6 Autonomic Pad    (0.18-1.8k, W85, SC)
    T2 Atrial KS+pNN50  (1.2-5.5k, R30)   | T7 Cath-Lab/OR/EP   (Rotablator/IVL/Saw/ICD)
    T3 Systolic Doppler (0.6-3.2k, R60)   | T8 MCS/CPB/Valves   (LVAD/CPB/MechValve)
    T4 Diastolic Mitral (0.35-2k, L60)    | T9 Vent / Capno     (4-Phase ETCO2 + PPV LFO)
    T5 PCG S1 / S2      (30-140 Hz, C)    | Master Bus          (DC 20Hz + -1 dBFS Limiter)

  DISKOUT: Records 10 sample-locked stereo WAVs (01..09 pre-fader + 10_master_mix.wav)
  inside one atomic s.makeBundle frame with CmdPeriod WAV-header finalization.

  Notice: Synthesized cardiac waveforms and audio are for creative composition
  and educational auditory display, not clinical diagnosis or patient monitoring.
===============================================================================
*/

(
~cardioPort = 57120;
if(~cardioStop.notNil, { ~cardioStop.value });

s.options.memSize = 131072; // 128 MB RT memory for 9-track studio + DiskOut
s.options.numAudioBusChannels = 128;

s.waitForBoot({

    // -----------------------------------------------------------------------
    // 1. 9 STEREO TRACK BUSES + SIDECHAIN + REVERB + 4-STAGE GROUPS
    // -----------------------------------------------------------------------
    ~busT = 9.collect({ Bus.audio(s, 2) }); // ~busT[0]=T1 .. ~busT[8]=T9
    ~busSC     = Bus.audio(s, 1);
    ~busRevIn  = Bus.audio(s, 2);
    ~busRevOut = Bus.audio(s, 2);

    ~kSdnn    = Bus.control(s, 1).set(45.0);
    ~kRmssd   = Bus.control(s, 1).set(42.0);
    ~kSampEn  = Bus.control(s, 1).set(0.65);
    ~kStDev   = Bus.control(s, 1).set(0.0);
    ~kQtcMs   = Bus.control(s, 1).set(420.0);
    ~kEtco2   = Bus.control(s, 1).set(38.0);
    ~kRespHz  = Bus.control(s, 1).set(14.0 / 60.0);

    ~grpSources = Group.new(s, \addToHead);
    ~grpPad     = Group.after(~grpSources);
    ~grpFx      = Group.after(~grpPad);
    ~grpRec     = Group.after(~grpFx);

    ~state = (
        scale:        Scale.dorian,
        rootMidi:     48,
        degree:       0,
        beatCount:    0,
        prevRrMs:     nil,
        rmssdMs:      42.0,
        salienceOn:   true,
        cpbStopped:   false,
        adenosineEnd: 0.0
    );

    ~telemetry = (
        sdnn: 45.0, rmssd: 42.0, pnn50: 18.0, sampen: 0.65,
        instBpm: 72.0, reynolds: 1400.0, filterQ: 11.29,
        etco2: 38.0, ppv: 14.0, aliasFlag: 0,
        lastEvent: "READY — 9-Track Cardiothoracic Studio on UDP 57120"
    );

    ~mixState = (
        defaults:   [0.80, 0.56, 0.62, 0.60, 0.66, 0.48, 0.62, 0.50, 0.44],
        gain:       [0.80, 0.56, 0.62, 0.60, 0.66, 0.48, 0.62, 0.50, 0.44],
        salience:   [1.0,  1.0,  1.0,  1.0,  1.0,  1.0,  1.0,  1.0,  1.0],
        mute:       Array.fill(9, false),
        solo:       Array.fill(9, false),
        revGain:    0.26,
        masterGain: 0.90
    );

    ~recState = (
        isRecording: false, isBusy: false, sampleFormat: "int24",
        buffers: [], synths: [], sessionDir: nil, startTime: nil, timerTask: nil
    );

    ~updateMixerGains = {
        var syms = [\g1, \g2, \g3, \g4, \g5, \g6, \g7, \g8, \g9];
        var anySolo = ~mixState[\solo].any({ |v| v == true });
        if(~masterSynth.notNil, {
            9.do({ |i|
                var audible = if(anySolo, { ~mixState[\solo][i] && (~mixState[\mute][i].not) }, { ~mixState[\mute][i].not });
                var salMult = if(~state[\salienceOn], { ~mixState[\salience][i] }, { 1.0 });
                var eff = if(audible, { ~mixState[\gain][i] * salMult }, { 0.0 });
                ~masterSynth.set(syms[i], eff);
            });
            ~masterSynth.set(\gRev, ~mixState[\revGain], \masterGain, ~mixState[\masterGain]);
        });
    };

    ~applySalienceProfile = { |mode|
        ~mixState[\salience] = switch(mode,
            \cpb,       { [0.0, 0.0, 0.0, 0.0, 0.0, 0.95, 0.85, 1.35, 0.0] },
            \adenosine, { [0.0, 0.85, 0.0, 0.0, 0.0, 1.25, 0.70, 0.50, 0.95] },
            \cath,      { [0.80, 0.55, 0.75, 0.55, 0.70, 0.48, 1.35, 0.65, 0.45] },
            \acute_vt,  { [1.20, 0.45, 0.95, 0.45, 0.85, 0.55, 0.85, 0.60, 0.40] },
            { [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0] }
        );
        ~updateMixerGains.value;
    };

    // -----------------------------------------------------------------------
    // 2. SYNTHDEFS — ALL 9 TRACKS + REVERB + MASTER + 10-STEM DISKOUT
    // -----------------------------------------------------------------------

    // T1: Ventricular FM Pluck
    SynthDef(\c4_T1_VentFM, {
        arg out = 0, scOut = 0, revOut = 0, freq = 130.81, amp = 0.72, dur = 0.42, fmRatio = 2.0, modIndex = 2.4, pan = -0.15, isPvc = 0;
        var env = EnvGen.ar(Env.perc(0.004, dur.clip(0.12, 1.2), 1.0, -4.0), doneAction: Done.freeSelf);
        var mod = SinOsc.ar((freq * fmRatio).clip(20, 14000)) * (freq * modIndex * EnvGen.ar(Env.perc(0.002, (dur * 0.45).clip(0.04, 0.5), 1.0, -6.0)));
        var sig = ((SinOsc.ar((freq + mod).clip(25, 16000)) * 0.82) + (SinOsc.ar((freq * 0.5).clip(35, 220)) * (0.28 - (isPvc * 0.12))));
        var stereo;
        sig = (HPF.ar(LPF.ar(sig, (freq * 5.0).clip(300, 4200)), 58.0) * env * amp).tanh * 0.85;
        stereo = Pan2.ar(sig, pan.clip(-1, 1));
        Out.ar(out, stereo); Out.ar(scOut, sig * 0.9); Out.ar(revOut, stereo * 0.14);
    }).add;

    // T2A & T2B: Atrial Karplus-Strong & pNN50 Bell Sparkle
    SynthDef(\c4_T2_AtrialKS, {
        arg out = 0, revOut = 0, freq = 523.25, amp = 0.42, dur = 0.24, pan = 0.30;
        var ks = Pluck.ar(WhiteNoise.ar(0.75) * EnvGen.ar(Env.perc(0.001, 0.008)), Impulse.kr(0), 0.05, freq.clip(120, 6000).reciprocal.clip(0.00018, 0.05), (dur * 3.2).clip(0.25, 2.2), 0.32);
        var sig = LPF.ar(HPF.ar(ks, 420.0), 6200.0) * EnvGen.kr(Env.linen(0.002, dur.clip(0.08, 0.8), 0.18), doneAction: Done.freeSelf) * amp;
        var stereo = Pan2.ar(sig, pan.clip(-1, 1));
        Out.ar(out, stereo); Out.ar(revOut, stereo * 0.22);
    }).add;

    SynthDef(\c4_T2_pNN50, {
        arg out = 0, revOut = 0, freq = 1567.98, amp = 0.26, dur = 0.30;
        var env = EnvGen.ar(Env.perc(0.003, dur, 1.0, -5.0), doneAction: Done.freeSelf);
        var sig = HPF.ar(PMOsc.ar(freq.clip(400, 6000), (freq * 3.01).clip(600, 12000), EnvGen.kr(Env.perc(0.002, dur * 0.5)) * 2.4), 850.0) * env * amp;
        var stereo = Pan2.ar(sig, 0.42);
        Out.ar(out, stereo); Out.ar(revOut, stereo * 0.38);
    }).add;

    // T3: Systolic Aortic Doppler (Reynolds Filter Q + Fold.ar Aliasing)
    SynthDef(\c4_T3_SysDoppler, {
        arg out = 0, revOut = 0, dopplerHz = 2400.0, filterQ = 3.5, velMs = 1.3, dur = 0.24, aliasFlag = 0, pan = 0.60;
        var fc = (dopplerHz * 0.48).clip(240.0, 6400.0), qS = filterQ.clip(0.8, 12.0), rq = (1.0 / qS).clip(0.08, 1.25);
        var env = EnvGen.ar(Env([0, 1, 0.48, 0], [dur * 0.22, dur * 0.34, dur * 0.44], [3, -2, -4]), doneAction: Done.freeSelf);
        var bp = BPF.ar(BPF.ar(WhiteNoise.ar(0.72) + PinkNoise.ar(0.45), fc, rq), (fc * 1.03).clip(250, 6800), rq) * (qS.sqrt * 1.15);
        var sig = HPF.ar(SelectX.ar(aliasFlag.clip(0, 1), [bp, Fold.ar(bp * 2.4, -0.75, 0.75).tanh * 0.85]), 380.0) * env * (velMs / 1.45).clip(0.2, 1.15) * 0.68;
        var stereo = Pan2.ar(sig, pan.clip(-1, 1));
        Out.ar(out, stereo); Out.ar(revOut, stereo * 0.16);
    }).add;

    // T4: Diastolic Mitral Inflow
    SynthDef(\c4_T4_DiaMitral, {
        arg out = 0, revOut = 0, dopplerHz = 1400.0, filterQ = 3.5, velMs = 0.85, dtMs = 190.0, pan = -0.60;
        var fc = (dopplerHz * 0.46).clip(220.0, 3600.0), qS = filterQ.clip(0.8, 12.0), rq = (1.0 / qS).clip(0.09, 1.25);
        var env = EnvGen.ar(Env([0, 1, 0], [(dtMs * 0.00032).clip(0.025, 0.11), (dtMs * 0.0014).clip(0.085, 0.58)], [2.5, -3.5]), doneAction: Done.freeSelf);
        var n = PinkNoise.ar(0.85) + WhiteNoise.ar(0.32);
        var sig = HPF.ar((BPF.ar(n, fc, rq) * qS.sqrt * 0.8) + (Resonz.ar(n, (fc * 0.68).clip(180, 2200), (rq * 0.75).clip(0.08, 0.9)) * 0.9), 240.0) * env * (velMs / 1.1).clip(0.18, 1.0) * 0.62;
        var stereo = Pan2.ar(sig, pan.clip(-1, 1));
        Out.ar(out, stereo); Out.ar(revOut, stereo * 0.22);
    }).add;

    // T5: Phonocardiogram S1/S2 Sub
    SynthDef(\c4_T5_PCG, {
        arg out = 0, scOut = 0, centerHz = 56.0, gain = 0.85, dur = 0.095;
        var fE = centerHz.clip(32, 140), pE = XLine.ar((fE * 1.48).clip(45, 260), fE, (dur * 0.55).clip(0.02, 0.12));
        var env = EnvGen.ar(Env.perc(0.003, dur.clip(0.05, 0.22), 1.0, -5.0), doneAction: Done.freeSelf);
        var sig = LPF.ar(((SinOsc.ar(pE) * 0.8) + (SinOsc.ar(pE * 1.65) * 0.22)) * env * gain, 220.0) * 0.88;
        Out.ar(out, Pan2.ar(sig, 0.0)); Out.ar(scOut, sig * 0.75);
    }).add;

    // T6: Autonomic Pad (HRV-Modulated + Sidechain Ducking)
    SynthDef(\c4_T6_Pad, {
        arg out = 0, scIn = 0, revOut = 0, kSdnn = 0, kRmssd = 0, kSampEn = 0, kStDev = 0, n1 = 48, n2 = 55, n3 = 60, n4 = 63, amp = 0.34, gate = 1;
        var sdnn = Lag.kr(In.kr(kSdnn, 1), 1.5).clip(5, 180), rmssd = Lag.kr(In.kr(kRmssd, 1), 1.5).clip(5, 140);
        var sampEn = Lag.kr(In.kr(kSampEn, 1), 2.0).clip(0.1, 2.5), stDev = Lag.kr(In.kr(kStDev, 1), 0.8).clip(-0.5, 0.5);
        var freqs = Lag.kr([n1, n2, n3, n4], 1.2).midicps * [1.0, 1.0025, 2.pow((stDev * 40)/1200), 2.pow((stDev * -32)/1200)];
        var drift = LFNoise1.kr(sampEn.linlin(0.1, 2.5, 0.08, 0.65) ! 4).range(0.996, 1.004);
        var spread = Splay.ar(freqs.collect({ |f, i| VarSaw.ar(f * drift[i], 0, 0.5, 0.32) + SinOsc.ar(f * 0.5, 0, 0.22) }), 0.85);
        var filt = BPeakEQ.ar(HPF.ar(RLPF.ar(spread, sdnn.linexp(10, 140, 480, 2400), rmssd.linlin(10, 110, 0.45, 0.85)), 155.0), 750.0, 1.2, -3.5);
        var ducked = Compander.ar(filt, In.ar(scIn, 1), 0.12, 1.0, 0.32, 0.006, 0.16) * EnvGen.kr(Env.asr(1.2, 1.0, 1.2), gate, doneAction: Done.freeSelf) * amp;
        Out.ar(out, ducked); Out.ar(revOut, ducked * 0.40);
    }).add;

    // T7: Cath-Lab / OR Devices (Rotablator, Shockwave IVL, ICD Shock, Sternal Saw)
    SynthDef(\c4_T7_Rotablator, {
        arg out = 0, rpm = 165000, droop = 0.12, dur = 2.2, amp = 0.45, pan = 0.35;
        var f0 = (rpm / 60.0).clip(1800, 3400), env = EnvGen.ar(Env.linen(0.12, (dur - 0.3).max(0.2), 0.18), doneAction: Done.freeSelf);
        var pl = EnvGen.kr(Env([0, 1, 0], [dur * 0.5, dur * 0.5], \sine)) * droop.clip(0, 0.25), f = f0 * (1.0 - pl);
        var sig = HPF.ar(((SinOsc.ar(f) * 0.55) + (SinOsc.ar(f * 2) * 0.25) + (BPF.ar(WhiteNoise.ar, (f * 1.4).clip(1200, 7500), 0.25) * pl * 3.5)) * env * amp, 400);
        Out.ar(out, Pan2.ar(sig, pan));
    }).add;

    SynthDef(\c4_T7_Shockwave, {
        arg out = 0, freq = 2650, amp = 0.68, pan = -0.25;
        var sig = ((WhiteNoise.ar * EnvGen.ar(Env.perc(0.0005, 0.008)) * 0.7)
                 + (SinOsc.ar(freq.clip(1200, 5200)) * EnvGen.ar(Env.perc(0.001, 0.055)) * 0.45)
                 + (SinOsc.ar(105) * EnvGen.ar(Env.perc(0.001, 0.075), doneAction: Done.freeSelf) * 0.45)) * amp;
        Out.ar(out, Pan2.ar(sig, pan));
    }).add;

    SynthDef(\c4_T7_ICD, {
        arg out = 0, chargeDur = 2.2, amp = 0.62;
        var whine = SinOsc.ar(XLine.kr(420, 3200, chargeDur)) * EnvGen.kr(Env([0, 0.35, 0.45, 0], [0.1, chargeDur - 0.15, 0.05]));
        var trig  = DelayN.ar(Impulse.ar(0), 4.0, chargeDur + 0.16);
        var boom  = (SinOsc.ar(64) * 0.8 + PinkNoise.ar * 0.6) * EnvGen.ar(Env.perc(0.002, 0.42), trig, doneAction: Done.freeSelf);
        Out.ar(out, Pan2.ar(Limiter.ar((whine + boom) * amp, 0.89), 0.0));
    }).add;

    // T8: Mechanical Circulatory Support (LVAD HeartMate 3 / CPB Heart-Lung Pump) & Mech Valve
    SynthDef(\c4_T8_MCSDrone, {
        arg out = 0, rpm = 5400, isCpb = 0, amp = 0.28, gate = 1;
        var f0 = Select.kr(isCpb, [(rpm / 60.0).clip(60, 140), 54.0]);
        var art = 1.0 - ((1.0 - isCpb) * 0.07 * EnvGen.kr(Env.perc(0.08, 0.22), Impulse.kr(0.5)));
        var f = f0 * art;
        var oxy = BPF.ar(PinkNoise.ar(0.35), 950.0, 0.7) * isCpb;
        var sig = (SinOsc.ar(f) * 0.58) + (SinOsc.ar(f * 2) * 0.24) + (SinOsc.ar(f * 3) * 0.08) + oxy;
        Out.ar(out, Pan2.ar(HPF.ar(sig, 28) * EnvGen.kr(Env.asr(0.8, 1.0, 1.0), gate, doneAction: Done.freeSelf) * amp, 0.0));
    }).add;

    SynthDef(\c4_T8_MechValve, {
        arg out = 0, freq = 3400, amp = 0.55;
        var sig = HPF.ar((SinOsc.ar(freq) + (SinOsc.ar(freq * 1.414) * 0.55)) * EnvGen.ar(Env.perc(0.0005, 0.018), doneAction: Done.freeSelf) * amp, 1200);
        Out.ar(out, Pan2.ar(sig, 0.0));
    }).add;

    // T9: Mechanical Ventilator & 4-Phase Capnography (ETCO2 Breath Bed)
    SynthDef(\c4_T9_VentCapno, {
        arg out = 0, revOut = 0, kEtco2 = 0, kRespHz = 0, amp = 0.28, gate = 1;
        var etco2 = Lag.kr(In.kr(kEtco2, 1), 1.0).clip(15, 65), rHz = Lag.kr(In.kr(kRespHz, 1), 1.0).clip(0.10, 0.55);
        var ph = LFSaw.kr(rHz, 1).range(0.0, 1.0);
        // Smooth 4-phase capnography plateau envelope
        var capEnv = ((ph > 0.35) * (ph < 0.88)).lag(0.14);
        var f0 = etco2.linexp(20, 55, 110, 260);
        var breath = BPF.ar(PinkNoise.ar(0.55), f0 * 3.2, 0.45) + (SinOsc.ar(f0) * 0.35) + (SinOsc.ar(f0 * 1.5) * 0.18);
        var sig = HPF.ar(breath, 80) * (0.10 + (0.90 * capEnv)) * EnvGen.kr(Env.asr(1.0, 1.0, 1.0), gate, doneAction: Done.freeSelf) * amp;
        var stereo = Pan2.ar(sig, LFNoise1.kr(0.15).range(-0.35, 0.35));
        Out.ar(out, stereo); Out.ar(revOut, stereo * 0.30);
    }).add;

    // Reverb Send, 9-Track Master Bus & 10-Stem DiskOut Recorder
    SynthDef(\c4_Reverb, {
        arg inBus = 0, outBus = 0;
        var sIn = In.ar(inBus, 2);
        Out.ar(outBus, HPF.ar(FreeVerb2.ar(sIn[0], sIn[1], 1.0, 0.72, 0.46), 165.0));
    }).add;

    SynthDef(\c4_Master9, {
        arg b1=0, b2=0, b3=0, b4=0, b5=0, b6=0, b7=0, b8=0, b9=0, bRev=0,
            g1=0.80, g2=0.56, g3=0.62, g4=0.60, g5=0.66, g6=0.48, g7=0.62, g8=0.50, g9=0.44, gRev=0.26, masterGain=0.90;
        var sum = (In.ar(b1,2)*g1) + (In.ar(b2,2)*g2) + (In.ar(b3,2)*g3) + (In.ar(b4,2)*g4) + (In.ar(b5,2)*g5)
                + (In.ar(b6,2)*g6) + (In.ar(b7,2)*g7) + (In.ar(b8,2)*g8) + (In.ar(b9,2)*g9) + (In.ar(bRev,2)*gRev);
        var clean = BPeakEQ.ar(HPF.ar(LeakDC.ar(sum), 20.0), 2800.0, 1.0, -1.8);
        Out.ar(0, Limiter.ar(clean * masterGain, 0.891, 0.01));
    }).add;

    SynthDef(\c4_StemRec, {
        arg inBus = 0, bufnum = 0;
        DiskOut.ar(bufnum, LeakDC.ar(In.ar(inBus, 2)));
    }).add;

    s.sync;

    // -----------------------------------------------------------------------
    // 3. LAUNCH PERSISTENT PAD, VENTILATOR, REVERB & 9-TRACK MASTER BUS
    // -----------------------------------------------------------------------
    ~padSynth  = Synth(\c4_T6_Pad, [\out, ~busT[5], \scIn, ~busSC, \revOut, ~busRevIn, \kSdnn, ~kSdnn, \kRmssd, ~kRmssd, \kSampEn, ~kSampEn, \kStDev, ~kStDev], ~grpPad);
    ~ventSynth = Synth(\c4_T9_VentCapno, [\out, ~busT[8], \revOut, ~busRevIn, \kEtco2, ~kEtco2, \kRespHz, ~kRespHz], ~grpSources);
    ~revSynth  = Synth(\c4_Reverb, [\inBus, ~busRevIn, \outBus, ~busRevOut], ~grpFx, \addToHead);
    ~masterSynth = Synth(\c4_Master9, [
        \b1, ~busT[0], \b2, ~busT[1], \b3, ~busT[2], \b4, ~busT[3], \b5, ~busT[4],
        \b6, ~busT[5], \b7, ~busT[6], \b8, ~busT[7], \b9, ~busT[8], \bRev, ~busRevOut
    ], ~grpFx, \addToTail);

    // -----------------------------------------------------------------------
    // 4. 10-STEM SYNCHRONIZED DISKOUT RECORDER (01..09 + 10_master_mix.wav)
    // -----------------------------------------------------------------------
    ~recStemSpecs = [
        ["01_t1_ventricular_fm.wav",   { ~busT[0].index }],
        ["02_t2_atrial_ks.wav",        { ~busT[1].index }],
        ["03_t3_systolic_doppler.wav", { ~busT[2].index }],
        ["04_t4_diastolic_mitral.wav", { ~busT[3].index }],
        ["05_t5_pcg_valvular.wav",     { ~busT[4].index }],
        ["06_t6_autonomic_pad.wav",    { ~busT[5].index }],
        ["07_t7_cathlab_or.wav",       { ~busT[6].index }],
        ["08_t8_mcs_cpb_valves.wav",   { ~busT[7].index }],
        ["09_t9_vent_capnography.wav", { ~busT[8].index }],
        ["10_master_mix.wav",          { 0 }]
    ];

    ~startStemRecording = {
        if(~recState[\isRecording] || ~recState[\isBusy], { nil }, {
            ~recState[\isBusy] = true;
            Routine({
                var fmt = ~recState[\sampleFormat];
                var recDir = (Platform.recordingsDir +/+ "CardioSynth9_" ++ Date.getDate.stamp).standardizePath;
                var bufFrames = (s.sampleRate * 2.0).asInteger.nextPowerOfTwo.max(131072);
                var bufs, synths;
                File.mkdir(recDir);
                bufs = ~recStemSpecs.collect({ Buffer.alloc(s, bufFrames, 2) });
                s.sync;
                ~recStemSpecs.do({ |sp, i| bufs[i].write(recDir +/+ sp[0], "wav", fmt, 0, 0, true) });
                s.sync;
                synths = Array.newClear(~recStemSpecs.size);
                s.makeBundle(s.latency, {
                    ~recStemSpecs.do({ |sp, i| synths[i] = Synth(\c4_StemRec, [\inBus, sp[1].value, \bufnum, bufs[i].bufnum], ~grpRec, \addToTail) });
                });
                s.sync;
                ~recState[\sessionDir] = recDir; ~recState[\buffers] = bufs; ~recState[\synths] = synths;
                ~recState[\startTime] = Main.elapsedTime; ~recState[\isRecording] = true; ~recState[\isBusy] = false;
                { if(~guiWin.notNil && { ~guiWin.isClosed.not }, { ~guiWidgets[\recBtn].value_(1); ~guiWidgets[\recStatus].string_("REC 10 WAVs -> %".format(PathName(recDir).fileName)).stringColor_(Color.new255(250, 110, 110)) }) }.defer;
            }).play(SystemClock);
        });
    };

    ~stopStemRecording = { |alreadyFreed = false|
        if(~recState[\isRecording].not && { ~recState[\buffers].isEmpty }, { nil }, {
            var sy = ~recState[\synths].copy, bf = ~recState[\buffers].copy, sDir = ~recState[\sessionDir];
            ~recState[\isRecording] = false; ~recState[\synths] = []; ~recState[\buffers] = [];
            Routine({
                if(alreadyFreed.not && { sy.notEmpty } && { s.serverRunning }, {
                    s.makeBundle(s.latency, { sy.do({ |x| if(x.notNil, { x.free }) }) }); s.sync;
                });
                if(s.serverRunning, {
                    bf.do({ |b| if(b.notNil, { b.close }) }); s.sync;
                    bf.do({ |b| if(b.notNil, { b.free }) }); s.sync;
                });
                { if(~guiWin.notNil && { ~guiWin.isClosed.not }, { ~guiWidgets[\recBtn].value_(0); ~guiWidgets[\recStatus].string_("Saved 10 synced WAVs -> %".format(sDir)).stringColor_(Color.new255(110, 230, 165)) }) }.defer;
            }).play(SystemClock);
        });
    };
    ~recCmdPeriodCleanup = { if(~recState[\isRecording] || ~recState[\buffers].notEmpty, { ~stopStemRecording.value(true) }) };
    CmdPeriod.add(~recCmdPeriodCleanup);

    // -----------------------------------------------------------------------
    // 5. LIVE PHARMACOLOGY FX & CPB STOPPED-HEART ACTIONS
    // -----------------------------------------------------------------------
    ~triggerAdenosine = {
        "Pharmacology FX: Adenosine 12s transient AV block breakdown...".postln;
        ~state[\adenosineEnd] = Main.elapsedTime + 12.0;
        ~applySalienceProfile.value(\adenosine);
        Routine({ 12.0.wait; ~applySalienceProfile.value(\normal); "Adenosine cleared — sinus restored.".postln }).play(SystemClock);
    };

    ~toggleCpbStoppedHeart = { |active|
        ~state[\cpbStopped] = active;
        if(active, {
            ~cpbDrone = Synth(\c4_T8_MCSDrone, [\out, ~busT[7], \isCpb, 1, \amp, 0.34], ~grpSources);
            ~applySalienceProfile.value(\cpb);
        }, {
            if(~cpbDrone.notNil, { ~cpbDrone.set(\gate, 0); ~cpbDrone = nil });
            ~applySalienceProfile.value(\normal);
        });
    };

    // -----------------------------------------------------------------------
    // 6. NATIVE QT STUDIO MIXER (9 TRACKS + PHARMACOLOGY + SCOPE)
    // -----------------------------------------------------------------------
    ~guiWidgets = ();

    ~buildGUI = {
        var bgDark = Color.new255(16, 20, 27), bgPanel = Color.new255(24, 30, 40), bgCard = Color.new255(32, 40, 54);
        var txtMain = Color.new255(232, 238, 246), txtDim = Color.new255(145, 160, 180), cyan = Color.new255(70, 195, 225);
        var labels = ["T1 Vent", "T2 Atrial", "T3 SysDop", "T4 DiaMit", "T5 PCG", "T6 Pad", "T7 Cath/OR", "T8 MCS/CPB", "T9 VentCap"];
        var cols, scopeContainer, topBar, pharmBar, recBar;

        ~guiWin = Window("CardioSynth v4.0 — 9-Track Cardiothoracic Qt Studio", Rect(30, 30, 1180, 740)).background_(bgDark);

        topBar = HLayout(
            StaticText().string_("CARDIOSYNTH v4.0 — 9-TRACK STUDIO").font_(Font("Helvetica", 15, true)).stringColor_(cyan),
            StaticText().string_("UDP :57120").font_(Font("Courier", 12, true)).background_(bgCard).stringColor_(Color.new255(110, 230, 165)),
            nil,
            Button().states_([["Salience: ON", Color.black, Color.new255(110, 230, 165)], ["Salience: OFF", txtMain, bgCard]])
                .action_({ |b| ~state[\salienceOn] = (b.value == 0); ~updateMixerGains.value }),
            Button().states_([["Stop & Free", Color.white, Color.new255(185, 52, 52)]]).action_({ ~cardioStop.value })
        ).spacing_(8);

        pharmBar = View().background_(bgPanel).layout_(HLayout(
            StaticText().string_("PHARMACOLOGY & OR MACROS:").font_(Font("Helvetica", 10, true)).stringColor_(txtDim),
            Button().states_([["Adenosine (12s Pause)", Color.black, Color.new255(245, 190, 70)]]).action_({ ~triggerAdenosine.value }),
            Button().states_([["CPB Stopped Heart: OFF", txtMain, bgCard], ["CPB Stopped Heart: ON", Color.white, Color.new255(215, 65, 65)]])
                .action_({ |b| ~toggleCpbStoppedHeart.value(b.value == 1) }),
            Button().states_([["Rotablator Cue", txtMain, bgCard]]).action_({ Synth(\c4_T7_Rotablator, [\out, ~busT[6]], ~grpSources) }),
            Button().states_([["Shockwave IVL", txtMain, bgCard]]).action_({ Synth(\c4_T7_Shockwave, [\out, ~busT[6]], ~grpSources) }),
            Button().states_([["ICD Shock", Color.white, Color.new255(195, 70, 55)]]).action_({ Synth(\c4_T7_ICD, [\out, ~busT[6]], ~grpSources) }),
            nil
        ).spacing_(6).margins_(6));

        ~guiWidgets[\recBtn] = Button().minWidth_(165).states_([["● Record 10 Stems", Color.white, Color.new255(175, 42, 48)], ["■ STOP REC", Color.white, Color.new255(235, 55, 55)]])
            .action_({ |b| if(b.value == 1, { ~startStemRecording.value }, { ~stopStemRecording.value(false) }) });
        ~guiWidgets[\recStatus] = StaticText().string_("Ready — records T1..T9 pre-fader stereo WAVs + Master into %".format(Platform.recordingsDir)).font_(Font("Courier", 10)).stringColor_(txtDim);
        recBar = View().background_(bgPanel).layout_(HLayout(~guiWidgets[\recBtn], ~guiWidgets[\recStatus], nil).spacing_(10).margins_(6));

        cols = 9.collect({ |i|
            var sl = Slider().orientation_(\vertical).minHeight_(165).minWidth_(30).value_(~mixState[\gain][i] / 1.25).background_(bgCard).knobColor_(cyan)
                .action_({ |s| ~mixState[\gain][i] = s.value * 1.25; ~updateMixerGains.value });
            var mb = Button().maxWidth_(28).states_([["M", txtDim, bgCard], ["M", Color.white, Color.new255(215, 62, 62)]]).action_({ |b| ~mixState[\mute][i] = (b.value == 1); ~updateMixerGains.value });
            var sb = Button().maxWidth_(28).states_([["S", txtDim, bgCard], ["S", Color.black, Color.new255(235, 185, 45)]]).action_({ |b| ~mixState[\solo][i] = (b.value == 1); ~updateMixerGains.value });
            View().background_(bgPanel).layout_(VLayout(StaticText().string_(labels[i]).font_(Font("Helvetica", 10, true)).align_(\center).stringColor_(txtMain), [sl, align: \center], HLayout(mb, sb).spacing_(3).margins_(0)).spacing_(5).margins_(5))
        });

        scopeContainer = View().minHeight_(200).background_(Color.new255(10, 14, 19));
        ~guiWidgets[\status] = StaticText().string_(~telemetry[\lastEvent]).font_(Font("Courier", 10)).stringColor_(txtDim);

        ~guiWin.layout_(VLayout(topBar, pharmBar, recBar, HLayout(*cols).spacing_(5), scopeContainer, ~guiWidgets[\status]).spacing_(8).margins_(10));
        ~guiWin.onClose_({
            if(~recState[\isRecording], { ~stopStemRecording.value(false) });
            if(~scope.notNil, { ~scope.quit; ~scope = nil });
            ~guiWin = nil;
        });
        ~guiWin.front;

        if(s.isLocal, { ~scope = Stethoscope.new(s, 2, 0, 4096, 1.5, \audio, scopeContainer); ~scope.style = 0 });
    };

    // -----------------------------------------------------------------------
    // 7. OSCDEF LISTENERS (Tracks 1-9 + NTP #bundle compatible)
    // -----------------------------------------------------------------------
    thisProcess.openUDPPort(~cardioPort);

    OSCdef(\c4_hrv, { |msg|
        ~kSdnn.set(msg[1].asFloat); ~kRmssd.set(msg[2].asFloat); ~kSampEn.set(msg[6].asFloat);
        ~state[\rmssdMs] = msg[2].asFloat;
    }, '/cardio/hrv/macro', recvPort: ~cardioPort);

    OSCdef(\c4_qrs, { |msg|
        var rr = msg[1].asFloat.clip(260, 2000), qrs = msg[2].asFloat, isPvc = msg[4].asInteger, fmR = msg[5].asFloat;
        var deg, midi;
        if(~state[\cpbStopped].not && { Main.elapsedTime > ~state[\adenosineEnd] }, {
            deg = (~state[\degree] + [-1, 0, 1, 2].choose).wrap(0, ~state[\scale].size - 1);
            ~state[\degree] = deg;
            midi = ~state[\scale].degreeToKey(deg) + ~state[\rootMidi] - (isPvc * 5);
            Synth(\c4_T1_VentFM, [\out, ~busT[0], \scOut, ~busSC, \revOut, ~busRevIn, \freq, midi.midicps, \fmRatio, fmR, \modIndex, if(qrs >= 120, { 4.2 }, { 2.2 }), \isPvc, isPvc], ~grpSources);
            if(~state[\prevRrMs].notNil && { (rr - ~state[\prevRrMs]).abs > 50.0 }, {
                Synth(\c4_T2_pNN50, [\out, ~busT[1], \revOut, ~busRevIn, \freq, (midi + 36).midicps], ~grpSources);
            });
            ~state[\prevRrMs] = rr;
        });
    }, '/cardio/ecg/qrs', recvPort: ~cardioPort);

    OSCdef(\c4_p, { |msg|
        if(~state[\cpbStopped].not, {
            Synth(\c4_T2_AtrialKS, [\out, ~busT[1], \revOut, ~busRevIn, \freq, msg[3].asFloat.midicps, \amp, msg[1].asFloat * 0.55], ~grpSources);
        });
    }, '/cardio/ecg/p_wave', recvPort: ~cardioPort);

    OSCdef(\c4_aortic, { |msg|
        if(~state[\cpbStopped].not && { Main.elapsedTime > ~state[\adenosineEnd] }, {
            Synth(\c4_T3_SysDoppler, [\out, ~busT[2], \revOut, ~busRevIn, \dopplerHz, msg[4].asFloat, \filterQ, msg[5].asFloat, \velMs, msg[2].asFloat, \aliasFlag, msg[6].asFloat], ~grpSources);
        });
    }, '/cardio/doppler/aortic', recvPort: ~cardioPort);

    OSCdef(\c4_mitral, { |msg|
        if(~state[\cpbStopped].not && { Main.elapsedTime > ~state[\adenosineEnd] }, {
            var v = msg[2].asFloat;
            Synth(\c4_T4_DiaMitral, [\out, ~busT[3], \revOut, ~busRevIn, \dopplerHz, (2*2500000*v*0.9659)/1540, \filterQ, msg[5].asFloat, \velMs, v, \dtMs, msg[3].asFloat], ~grpSources);
        });
    }, '/cardio/doppler/mitral', recvPort: ~cardioPort);

    OSCdef(\c4_pcg, { |msg|
        if(~state[\cpbStopped].not && { Main.elapsedTime > ~state[\adenosineEnd] }, {
            Synth(\c4_T5_PCG, [\out, ~busT[4], \scOut, ~busSC, \centerHz, msg[2].asFloat, \gain, msg[3].asFloat], ~grpSources);
        });
    }, '/cardio/pcg/valve', recvPort: ~cardioPort);

    OSCdef(\c4_devRot, { |msg| Synth(\c4_T7_Rotablator, [\out, ~busT[6], \rpm, msg[1].asFloat, \droop, msg[2].asFloat, \dur, msg[3].asFloat], ~grpSources) }, '/cardio/device/rotablator', recvPort: ~cardioPort);
    OSCdef(\c4_devIvl, { |msg| Synth(\c4_T7_Shockwave,  [\out, ~busT[6], \freq, msg[1].asFloat, \amp, msg[2].asFloat], ~grpSources) }, '/cardio/device/shockwave_ivl', recvPort: ~cardioPort);
    OSCdef(\c4_devIcd, { |msg| Synth(\c4_T7_ICD,        [\out, ~busT[6], \chargeDur, msg[1].asFloat], ~grpSources) }, '/cardio/device/icd_shock', recvPort: ~cardioPort);
    OSCdef(\c4_vent,   { |msg| ~kEtco2.set(msg[1].asFloat); ~kRespHz.set(msg[2].asFloat / 60.0) }, '/cardio/pulmonary/vent', recvPort: ~cardioPort);

    // v5.0 Open-Source DICOM Imaging Modulation (/cardio/dicom/hu_material & /cardio/dicom/lge_entropy)
    OSCdef(\c5_dicomHU, { |msg|
        var agatston = msg[1].asFloat, brightHz = msg[2].asFloat;
        if(agatston >= 100.0, { Synth(\c4_T7_Rotablator, [\out, ~busT[6], \rpm, 165000, \droop, 0.14, \dur, 1.8], ~grpSources) });
        ~telemetry[\lastEvent] = "/cardio/dicom/hu_material (Agatston=%, Bright=% Hz)".format(agatston.round(1), brightHz.round(0));
    }, '/cardio/dicom/hu_material', recvPort: ~cardioPort);

    OSCdef(\c5_dicomLGE, { |msg|
        var entropy = msg[1].asFloat;
        ~kSampEn.set(entropy.linlin(1.0, 5.5, 0.2, 2.4).clip(0.1, 2.5));
        ~telemetry[\lastEvent] = "/cardio/dicom/lge_entropy (% bits)".format(entropy.round(2));
    }, '/cardio/dicom/lge_entropy', recvPort: ~cardioPort);


    ~cardioStop = {
        if(~recState.notNil && { ~recState[\isRecording] || ~recState[\buffers].notEmpty }, { ~stopStemRecording.value(false) });
        if(~recCmdPeriodCleanup.notNil, { CmdPeriod.remove(~recCmdPeriodCleanup) });
        [\c4_hrv, \c4_qrs, \c4_p, \c4_aortic, \c4_mitral, \c4_pcg, \c4_devRot, \c4_devIvl, \c4_devIcd, \c4_vent, \c5_dicomHU, \c5_dicomLGE].do({ |k| OSCdef(k).free });
        { if(~scope.notNil, { ~scope.quit; ~scope = nil }); if(~guiWin.notNil && { ~guiWin.isClosed.not }, { ~guiWin.close }); ~guiWin = nil }.defer;
        [~grpSources, ~grpPad, ~grpFx, ~grpRec].do({ |g| if(g.notNil, { g.free }) });
        (~busT ++ [~busSC, ~busRevIn, ~busRevOut, ~kSdnn, ~kRmssd, ~kSampEn, ~kStDev, ~kQtcMs, ~kEtco2, ~kRespHz]).do({ |b| if(b.notNil, { b.free }) });
        "CardioSynth v4.0 9-Track Studio stopped cleanly.".postln;
    };

    { ~buildGUI.value }.defer;
    "=== CardioSynth v4.0 9-Track Qt Studio + 10-Stem DiskOut READY on UDP :% ===".format(~cardioPort).postln;
});
)
