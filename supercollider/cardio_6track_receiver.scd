/*
===============================================================================
  CardioSynth 6-Track Studio Receiver + Qt GUI + Synchronized 6-Stem Recorder
  SuperCollider 3.13 / 3.14
  Pairs with: scripts/cardio_6track_engine.py (--mode osc --osc-port 57120)
===============================================================================
  QUICK START:
    1. Place cursor inside the outer parentheses (...) and press Cmd/Ctrl+Enter.
    2. Select WAV bit depth (24-bit / 32-bit Float / 16-bit) and click
       "Record 6 Stems" in the top bar.
    3. Click "Self-Test (8 Beats)" or stream live OSC from Python:
         python scripts/cardio_6track_engine.py --mitdb 201 --start-sec 355 --duration 40 --mode osc
         python scripts/cardio_6track_engine.py --ephnogram ECGPCG0001 --start-sec 60 --duration 45 --mode osc
         python scripts/cardio_6track_engine.py --rhythm complete_av_block --mode osc
    4. Click "STOP REC" to flush WAV headers cleanly into:
         Platform.recordingsDir +/+ "CardioSynth_<YYMMDD_HHMMSS>/"

  Notice: Synthesized cardiac waveforms and audio are for algorithmic music
  composition and educational auditory display, not clinical diagnosis.
===============================================================================
*/

(
~cardioPort = 57120;

if(~cardioStop.notNil, { ~cardioStop.value });

s.options.memSize = 65536;
s.options.numAudioBusChannels = 128;

s.waitForBoot({

    // -----------------------------------------------------------------------
    // 1. AUDIO & CONTROL BUSES + STRICT 4-STAGE ORDER-OF-EXECUTION GROUPS
    // -----------------------------------------------------------------------
    ~busT1     = Bus.audio(s, 2);   // Track 1: Ventricular FM Pluck
    ~busT2     = Bus.audio(s, 2);   // Track 2: Atrial Karplus-Strong + pNN50
    ~busT3     = Bus.audio(s, 2);   // Track 3: Systolic Aortic Doppler
    ~busT4     = Bus.audio(s, 2);   // Track 4: Diastolic Mitral E/A Doppler
    ~busT5     = Bus.audio(s, 2);   // Track 5: Valvular PCG S1/S2
    ~busT6     = Bus.audio(s, 2);   // Track 6: Autonomic Harmonic Pad
    ~busSC     = Bus.audio(s, 1);   // Sidechain key bus (Tracks 1 & 5)
    ~busRevIn  = Bus.audio(s, 2);   // Stereo reverb send input
    ~busRevOut = Bus.audio(s, 2);   // Stereo reverb wet return

    ~kSdnn    = Bus.control(s, 1).set(45.0);
    ~kRmssd   = Bus.control(s, 1).set(42.0);
    ~kPnn50   = Bus.control(s, 1).set(18.0);
    ~kSd1     = Bus.control(s, 1).set(30.0);
    ~kSd2     = Bus.control(s, 1).set(60.0);
    ~kSampEn  = Bus.control(s, 1).set(0.65);
    ~kStDev   = Bus.control(s, 1).set(0.0);
    ~kQtcMs   = Bus.control(s, 1).set(420.0);
    ~kFilterQ = Bus.control(s, 1).set(3.5);

    ~grpSources = Group.new(s, \addToHead);
    ~grpPad     = Group.after(~grpSources);
    ~grpFx      = Group.after(~grpPad);
    ~grpRec     = Group.after(~grpFx);

    ~scaleBank = [
        ["Dorian",            Scale.dorian],
        ["Lydian",            Scale.lydian],
        ["Minor Pentatonic",  Scale.minorPentatonic],
        ["Hirajoshi",         Scale.hirajoshi],
        ["Whole Tone",        Scale.new(#[0, 2, 4, 6, 8, 10], 12, name: "Whole Tone")],
        ["Phrygian Dominant", Scale.new(#[0, 1, 4, 5, 7, 8, 10], 12, name: "Phrygian Dominant")]
    ];

    ~state = (
        scale:     Scale.dorian,
        rootMidi:  48,
        degree:    0,
        beatCount: 0,
        prevRrMs:  nil,
        rmssdMs:   42.0,
        verbose:   false
    );

    ~telemetry = (
        sdnn:      45.0,
        rmssd:     42.0,
        pnn50:     18.0,
        sd1:       30.0,
        sd2:       60.0,
        sampen:    0.65,
        lastRrMs:  800.0,
        instBpm:   75.0,
        emdMs:     35.0,
        velMs:     1.30,
        dopplerHz: 4075.0,
        filterQ:   11.29,
        reynolds:  1400.0,
        aliasFlag: 0,
        stDev:     0.0,
        qtcMs:     420.0,
        lastEvent: "IDLE — waiting for OSC on UDP 57120"
    );

    ~mixState = (
        defaults:   [0.80, 0.56, 0.62, 0.60, 0.66, 0.52],
        gain:       [0.80, 0.56, 0.62, 0.60, 0.66, 0.52],
        mute:       [false, false, false, false, false, false],
        solo:       [false, false, false, false, false, false],
        revGain:    0.28,
        masterGain: 0.90
    );

    ~recState = (
        isRecording:  false,
        isBusy:       false,
        sampleFormat: "int24",
        buffers:      [],
        synths:       [],
        sessionDir:   nil,
        startTime:    nil,
        timerTask:    nil
    );

    ~updateMixerGains = {
        var anySolo, syms, audible, effGain;
        syms    = [\g1, \g2, \g3, \g4, \g5, \g6];
        anySolo = ~mixState[\solo].any({ |v| v == true });
        if(~masterSynth.notNil, {
            6.do({ |i|
                audible = if(anySolo, {
                    ~mixState[\solo][i] && (~mixState[\mute][i].not)
                }, {
                    ~mixState[\mute][i].not
                });
                effGain = if(audible, { ~mixState[\gain][i] }, { 0.0 });
                ~masterSynth.set(syms[i], effGain);
            });
            ~masterSynth.set(\gRev, ~mixState[\revGain], \masterGain, ~mixState[\masterGain]);
        });
    };

    // -----------------------------------------------------------------------
    // 2. SYNTHDEFS — ALL 6 TRACKS + REVERB + MASTER BUS + DISKOUT RECORDER
    // -----------------------------------------------------------------------

    SynthDef(\cardioT1_VentricularFM, {
        arg out = 0, scOut = 0, revOut = 0,
            freq = 130.81, amp = 0.72, dur = 0.42,
            fmRatio = 2.0, modIndex = 2.4, pan = -0.15,
            revSend = 0.14, isPvc = 0;
        var env, modEnv, mod, car, sub, sig, stereo;

        env    = EnvGen.ar(Env.perc(0.004, dur.clip(0.12, 1.2), 1.0, -4.0), doneAction: Done.freeSelf);
        modEnv = EnvGen.ar(Env.perc(0.002, (dur * 0.45).clip(0.04, 0.5), 1.0, -6.0));
        mod    = SinOsc.ar((freq * fmRatio).clip(20, 14000)) * (freq * modIndex * modEnv);
        car    = SinOsc.ar((freq + mod).clip(25, 16000));
        sub    = SinOsc.ar((freq * 0.5).clip(35, 220)) * (0.28 - (isPvc * 0.12));

        sig = (car * 0.82) + sub;
        sig = LPF.ar(sig, (freq * (4.5 + (isPvc * 2.0))).clip(280, 4200));
        sig = HPF.ar(sig, 58.0);
        sig = (sig * env * amp).tanh * 0.85;

        stereo = Pan2.ar(sig, pan.clip(-1.0, 1.0));
        Out.ar(out, stereo);
        Out.ar(scOut, sig * 0.9);
        Out.ar(revOut, stereo * revSend);
    }).add;

    SynthDef(\cardioT2_AtrialKS, {
        arg out = 0, revOut = 0,
            freq = 523.25, amp = 0.42, dur = 0.24,
            coef = 0.32, pan = 0.30, revSend = 0.24;
        var exc, delTime, ks, env, sig, stereo;

        delTime = freq.clip(120, 6000).reciprocal.clip(0.00018, 0.05);
        exc     = WhiteNoise.ar(0.75) * EnvGen.ar(Env.perc(0.001, 0.008));
        ks      = Pluck.ar(
            in: exc, trig: Impulse.kr(0), maxdelaytime: 0.05,
            delaytime: delTime, decaytime: (dur * 3.2).clip(0.25, 2.2), coef: coef.clip(-0.85, 0.85)
        );
        env = EnvGen.kr(Env.linen(0.002, dur.clip(0.08, 0.8), 0.18), doneAction: Done.freeSelf);

        sig    = LPF.ar(HPF.ar(ks, 420.0), 6200.0) * env * amp;
        stereo = Pan2.ar(sig, pan.clip(-1.0, 1.0));
        Out.ar(out, stereo);
        Out.ar(revOut, stereo * revSend);
    }).add;

    SynthDef(\cardioT2_pNN50Sparkle, {
        arg out = 0, revOut = 0, freq = 1567.98, amp = 0.26, dur = 0.32, pan = 0.42, revSend = 0.40;
        var env, idxEnv, sig, stereo;

        env    = EnvGen.ar(Env.perc(0.003, dur.clip(0.12, 0.9), 1.0, -5.0), doneAction: Done.freeSelf);
        idxEnv = EnvGen.kr(Env.perc(0.002, dur * 0.5)) * 2.4;
        sig    = HPF.ar(PMOsc.ar(freq.clip(400, 6000), (freq * 3.01).clip(600, 12000), idxEnv), 850.0) * env * amp;
        stereo = Pan2.ar(sig, pan.clip(-1.0, 1.0));
        Out.ar(out, stereo);
        Out.ar(revOut, stereo * revSend);
    }).add;

    SynthDef(\cardioT3_SystolicDoppler, {
        arg out = 0, revOut = 0,
            dopplerHz = 2400.0, filterQ = 3.5, velMs = 1.3,
            dur = 0.24, aliasFlag = 0, pan = 0.60, revSend = 0.16;
        var fc, qSafe, rq, noise, bp, folded, env, gain, sig, stereo;

        fc    = (dopplerHz * 0.48).clip(240.0, 6400.0);
        qSafe = filterQ.clip(0.8, 12.0);
        rq    = (1.0 / qSafe).clip(0.08, 1.25);

        env = EnvGen.ar(
            Env([0.0, 1.0, 0.48, 0.0], [dur * 0.22, dur * 0.34, dur * 0.44], [3.0, -2.0, -4.0]),
            doneAction: Done.freeSelf
        );

        noise  = WhiteNoise.ar(0.72) + PinkNoise.ar(0.45);
        bp     = BPF.ar(BPF.ar(noise, fc, rq), (fc * 1.03).clip(250, 6800), rq) * (qSafe.sqrt * 1.15);
        folded = Fold.ar(bp * 2.4, -0.75, 0.75).tanh * 0.85;
        sig    = SelectX.ar(aliasFlag.clip(0.0, 1.0), [bp, folded]);

        gain   = (velMs / 1.45).clip(0.20, 1.15) * 0.68;
        sig    = HPF.ar(sig, 380.0) * env * gain;
        stereo = Pan2.ar(sig, pan.clip(-1.0, 1.0));
        Out.ar(out, stereo);
        Out.ar(revOut, stereo * revSend);
    }).add;

    SynthDef(\cardioT4_DiastolicMitral, {
        arg out = 0, revOut = 0,
            dopplerHz = 1400.0, filterQ = 3.5, velMs = 0.85,
            dtMs = 190.0, eaRatio = 1.5, pan = -0.60, revSend = 0.24;
        var fc, qSafe, rq, atkS, decayS, noise, form1, form2, env, gain, sig, stereo;

        fc     = (dopplerHz * 0.46).clip(220.0, 3600.0);
        qSafe  = filterQ.clip(0.8, 12.0);
        rq     = (1.0 / qSafe).clip(0.09, 1.25);
        atkS   = (dtMs * 0.00032).clip(0.025, 0.11);
        decayS = (dtMs * 0.00140).clip(0.085, 0.58);

        env = EnvGen.ar(Env([0.0, 1.0, 0.0], [atkS, decayS], [2.5, -3.5]), doneAction: Done.freeSelf);

        noise  = PinkNoise.ar(0.85) + WhiteNoise.ar(0.32);
        form1  = BPF.ar(noise, fc, rq) * (qSafe.sqrt * 0.95);
        form2  = Resonz.ar(noise, (fc * 0.68).clip(180, 2200), (rq * 0.75).clip(0.08, 0.9)) * 1.1;
        sig    = (form1 * eaRatio.linlin(0.6, 2.5, 0.45, 0.85)) + (form2 * 0.55);
        gain   = (velMs / 1.1).clip(0.18, 1.0) * 0.62;
        sig    = HPF.ar(sig, 240.0) * env * gain;
        stereo = Pan2.ar(sig, pan.clip(-1.0, 1.0));
        Out.ar(out, stereo);
        Out.ar(revOut, stereo * revSend);
    }).add;

    SynthDef(\cardioT5_PCGValve, {
        arg out = 0, scOut = 0, centerHz = 56.0, gain = 0.85, dur = 0.095, valveId = 1;
        var fStart, fEnd, pitchEnv, body, click, env, sig, stereo;

        fEnd     = centerHz.clip(32.0, 140.0);
        fStart   = (fEnd * 1.48).clip(45.0, 260.0);
        pitchEnv = XLine.ar(fStart, fEnd, (dur * 0.55).clip(0.02, 0.12));
        env      = EnvGen.ar(Env.perc(0.003, dur.clip(0.05, 0.22), 1.0, -5.0), doneAction: Done.freeSelf);

        body   = (SinOsc.ar(pitchEnv) * 0.80) + (SinOsc.ar(pitchEnv * 1.65) * 0.22);
        click  = LPF.ar(PinkNoise.ar, (fEnd * 3.0).clip(110, 420)) * EnvGen.ar(Env.perc(0.001, 0.014)) * 0.35;
        sig    = LPF.ar((body + click) * env * gain, 220.0) * 0.88;
        stereo = Pan2.ar(sig, 0.0);
        Out.ar(out, stereo);
        Out.ar(scOut, sig * 0.75);
    }).add;

    SynthDef(\cardioT6_AutonomicPad, {
        arg out = 0, scIn = 0, revOut = 0,
            kSdnn = 0, kRmssd = 0, kSampEn = 0, kStDev = 0, kQtcMs = 0,
            n1 = 48, n2 = 55, n3 = 60, n4 = 63, amp = 0.34, revSend = 0.44, gate = 1;
        var sdnn, rmssd, sampEn, stDev, qtcS, notes, freqs, detuneRatios;
        var drift, voices, spreadSig, cutoff, rq, filtered, scKey, ducked, env;

        sdnn   = Lag.kr(In.kr(kSdnn, 1), 1.5).clip(5.0, 180.0);
        rmssd  = Lag.kr(In.kr(kRmssd, 1), 1.5).clip(5.0, 140.0);
        sampEn = Lag.kr(In.kr(kSampEn, 1), 2.0).clip(0.1, 2.5);
        stDev  = Lag.kr(In.kr(kStDev, 1), 0.8).clip(-0.5, 0.5);
        qtcS   = Lag.kr(In.kr(kQtcMs, 1), 1.2).clip(320.0, 620.0) * 0.002;

        notes        = Lag.kr([n1, n2, n3, n4], 1.2);
        detuneRatios = [1.0, 1.0025, 2.pow((stDev * 40.0) / 1200.0), 2.pow((stDev * -32.0) / 1200.0)];
        freqs        = notes.midicps * detuneRatios;

        drift = LFNoise1.kr(sampEn.linlin(0.1, 2.5, 0.08, 0.65) ! 4).range(0.996, 1.004);
        voices = freqs.collect({ |f, i|
            var w = LFNoise1.kr(0.12 + (i * 0.04)).range(0.28, 0.72);
            VarSaw.ar(f * drift[i], 0, w, 0.32) + SinOsc.ar(f * 0.5, 0, 0.24)
        });

        spreadSig = Splay.ar(voices, spread: 0.85, level: 1.0, center: 0.0, levelComp: true);
        cutoff    = sdnn.linexp(10.0, 140.0, 480.0, 2400.0);
        rq        = rmssd.linlin(10.0, 110.0, 0.45, 0.85);
        filtered  = BPeakEQ.ar(HPF.ar(RLPF.ar(spreadSig, cutoff, rq), 155.0), 750.0, 1.2, -3.5);

        scKey  = In.ar(scIn, 1);
        ducked = Compander.ar(filtered, scKey, thresh: 0.12, slopeBelow: 1.0, slopeAbove: 0.32, clampTime: 0.006, relaxTime: 0.16);
        env    = EnvGen.kr(Env.asr(1.5, 1.0, qtcS.clip(0.5, 2.5)), gate, doneAction: Done.freeSelf);
        Out.ar(out, ducked * env * amp);
        Out.ar(revOut, ducked * env * amp * revSend);
    }).add;

    SynthDef(\cardioReverbSend, {
        arg inBus = 0, outBus = 0, room = 0.72, damp = 0.46;
        var inSig, diff, wet;
        inSig = In.ar(inBus, 2);
        diff  = AllpassC.ar(inSig, 0.04, [0.017, 0.023], 0.18);
        wet   = HPF.ar(FreeVerb2.ar(diff[0], diff[1], mix: 1.0, room: room, damp: damp), 165.0);
        Out.ar(outBus, wet);
    }).add;

    SynthDef(\cardioMasterBus, {
        arg b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0, bRev = 0,
            g1 = 0.80, g2 = 0.56, g3 = 0.62, g4 = 0.60, g5 = 0.66, g6 = 0.52, gRev = 0.28, masterGain = 0.90;
        var sum, clean, eqd, limited;
        sum = (In.ar(b1, 2) * g1) + (In.ar(b2, 2) * g2) + (In.ar(b3, 2) * g3)
            + (In.ar(b4, 2) * g4) + (In.ar(b5, 2) * g5) + (In.ar(b6, 2) * g6) + (In.ar(bRev, 2) * gRev);
        clean   = HPF.ar(LeakDC.ar(sum), 20.0);
        eqd     = BPeakEQ.ar(clean, 2800.0, 1.0, -1.8);
        limited = Limiter.ar(eqd * masterGain, 0.891, 0.01);
        Out.ar(0, limited);
    }).add;

    SynthDef(\cardioStemRecorder, {
        arg inBus = 0, bufnum = 0;
        DiskOut.ar(bufnum, LeakDC.ar(In.ar(inBus, 2)));
    }).add;

    s.sync;

    // -----------------------------------------------------------------------
    // 3. LAUNCH PERSISTENT PAD, REVERB & MASTER BUS NODES
    // -----------------------------------------------------------------------
    ~padSynth = Synth(\cardioT6_AutonomicPad, [
        \out, ~busT6, \scIn, ~busSC, \revOut, ~busRevIn,
        \kSdnn, ~kSdnn, \kRmssd, ~kRmssd, \kSampEn, ~kSampEn, \kStDev, ~kStDev, \kQtcMs, ~kQtcMs
    ], ~grpPad, \addToHead);

    ~revSynth = Synth(\cardioReverbSend, [\inBus, ~busRevIn, \outBus, ~busRevOut], ~grpFx, \addToHead);

    ~masterSynth = Synth(\cardioMasterBus, [
        \b1, ~busT1, \b2, ~busT2, \b3, ~busT3, \b4, ~busT4, \b5, ~busT5, \b6, ~busT6, \bRev, ~busRevOut
    ], ~grpFx, \addToTail);

    // -----------------------------------------------------------------------
    // 4. SYNCHRONIZED 6-STEM (+ MASTER) DISKOUT RECORDER
    // -----------------------------------------------------------------------
    ~recStemSpecs = [
        ["01_track1_ventricular_fm.wav",   { ~busT1.index }],
        ["02_track2_atrial_ks.wav",        { ~busT2.index }],
        ["03_track3_systolic_doppler.wav", { ~busT3.index }],
        ["04_track4_diastolic_doppler.wav",{ ~busT4.index }],
        ["05_track5_pcg_valvular.wav",     { ~busT5.index }],
        ["06_track6_autonomic_pad.wav",    { ~busT6.index }],
        ["07_master_mix.wav",              { 0 }]
    ];

    ~fmtClock = { |secs|
        var total = secs.asInteger.max(0);
        "%:%".format((total div: 60).asString.padLeft(2, "0"), (total % 60).asString.padLeft(2, "0"));
    };

    ~startStemRecording = {
        if(~recState[\isRecording] || ~recState[\isBusy], {
            "Stem recording already active or preparing.".postln;
        }, {
            ~recState[\isBusy] = true;
            Routine({
                var recDir, bufFrames, bufs, synths, fmt;
                fmt       = ~recState[\sampleFormat];
                recDir    = (Platform.recordingsDir +/+ "CardioSynth_" ++ Date.getDate.stamp).standardizePath;
                File.mkdir(recDir);
                bufFrames = (s.sampleRate * 2.0).asInteger.nextPowerOfTwo.max(131072);

                bufs = ~recStemSpecs.collect({ Buffer.alloc(s, bufFrames, 2) });
                s.sync;

                ~recStemSpecs.do({ |spec, idx| bufs[idx].write(recDir +/+ spec[0], "wav", fmt, 0, 0, true) });
                s.sync;

                synths = Array.newClear(~recStemSpecs.size);
                s.makeBundle(s.latency, {
                    ~recStemSpecs.do({ |spec, idx|
                        synths[idx] = Synth(\cardioStemRecorder, [
                            \inBus, spec[1].value, \bufnum, bufs[idx].bufnum
                        ], ~grpRec, \addToTail);
                    });
                });
                s.sync;

                ~recState[\sessionDir]  = recDir;
                ~recState[\buffers]     = bufs;
                ~recState[\synths]      = synths;
                ~recState[\startTime]   = Main.elapsedTime;
                ~recState[\isRecording] = true;
                ~recState[\isBusy]      = false;

                ~recState[\timerTask] = Routine({
                    while({ ~recState[\isRecording] }, {
                        var elapsed = Main.elapsedTime - ~recState[\startTime];
                        if(~guiWin.notNil && { ~guiWin.isClosed.not }, {
                            ~guiWidgets[\recStatus].string_("REC % | % WAV -> %".format(
                                ~fmtClock.value(elapsed), fmt, PathName(recDir).fileName
                            )).stringColor_(Color.new255(250, 110, 110));
                        });
                        0.25.wait;
                    });
                }).play(AppClock);

                {
                    if(~guiWin.notNil && { ~guiWin.isClosed.not }, {
                        ~guiWidgets[\recBtn].value_(1);
                        ~guiWidgets[\fmtMenu].enabled_(false);
                    });
                }.defer;

                "[REC] Synchronized 6-stem (+ master) % WAV recording STARTED -> %".format(fmt, recDir).postln;
            }).play(SystemClock);
        });
    };

    ~stopStemRecording = { |nodesAlreadyFreed = false|
        if(~recState[\isRecording].not && { ~recState[\buffers].isEmpty }, {
            nil
        }, {
            var synthsToFree = ~recState[\synths].copy;
            var bufsToClose  = ~recState[\buffers].copy;
            var savedDir     = ~recState[\sessionDir];
            var elapsed      = if(~recState[\startTime].notNil, { Main.elapsedTime - ~recState[\startTime] }, { 0.0 });

            ~recState[\isRecording] = false;
            ~recState[\isBusy]      = true;
            ~recState[\synths]      = [];
            ~recState[\buffers]     = [];
            if(~recState[\timerTask].notNil, { ~recState[\timerTask].stop; ~recState[\timerTask] = nil });

            Routine({
                if(nodesAlreadyFreed.not && { synthsToFree.notEmpty } && { s.serverRunning }, {
                    s.makeBundle(s.latency, { synthsToFree.do({ |sy| if(sy.notNil, { sy.free }) }) });
                    s.sync;
                });
                if(s.serverRunning, {
                    bufsToClose.do({ |b| if(b.notNil, { b.close }) });
                    s.sync;
                    bufsToClose.do({ |b| if(b.notNil, { b.free }) });
                    s.sync;
                });
                ~recState[\isBusy] = false;

                {
                    if(~guiWin.notNil && { ~guiWin.isClosed.not }, {
                        ~guiWidgets[\recBtn].value_(0);
                        ~guiWidgets[\fmtMenu].enabled_(true);
                        ~guiWidgets[\recStatus].string_("Saved 7 synced WAVs (%) -> %".format(
                            ~fmtClock.value(elapsed), savedDir
                        )).stringColor_(Color.new255(110, 230, 165));
                    });
                }.defer;

                "[REC] Flushed & closed 6 stems + master (%) -> %".format(~fmtClock.value(elapsed), savedDir).postln;
            }).play(SystemClock);
        });
    };

    ~recCmdPeriodCleanup = {
        if(~recState[\isRecording] || ~recState[\buffers].notEmpty, {
            "[REC] Cmd-. detected — closing & finalizing active stem WAV headers...".postln;
            ~stopStemRecording.value(true);
        });
    };
    CmdPeriod.add(~recCmdPeriodCleanup);

    // -----------------------------------------------------------------------
    // 5. NATIVE QT STUDIO MIXER, HRV/REYNOLDS MONITOR & DUAL OSCILLOSCOPE
    // -----------------------------------------------------------------------
    ~guiWidgets = ();

    ~fmtDb = { |lin| if(lin <= 0.0001, { "-inf dB" }, { "% dB".format(lin.ampdb.round(0.1)) }) };

    ~guiRefreshTelemetry = {
        {
            var t, reVal, regime, regimeCol, aliasTxt, aliasCol;
            if(~guiWin.notNil && { ~guiWin.isClosed.not }, {
                t     = ~telemetry;
                reVal = t[\reynolds];
                if(reVal < 2000.0, {
                    regime = "LAMINAR (High-Q)"; regimeCol = Color.new255(46, 170, 110);
                }, {
                    if(reVal <= 3000.0, {
                        regime = "TRANSITIONAL"; regimeCol = Color.new255(224, 168, 46);
                    }, {
                        regime = "TURBULENT (Broad)"; regimeCol = Color.new255(220, 72, 72);
                    });
                });
                aliasTxt = if(t[\aliasFlag] > 0, { "WAVEFOLD ACTIVE" }, { "CLEAN" });
                aliasCol = if(t[\aliasFlag] > 0, { Color.new255(235, 92, 92) }, { Color.new255(110, 130, 150) });

                ~guiWidgets[\hrvSdnn].string_("% ms".format(t[\sdnn].round(0.1)));
                ~guiWidgets[\hrvRmssd].string_("% ms".format(t[\rmssd].round(0.1)));
                ~guiWidgets[\hrvPnn50].string_("% %".format(t[\pnn50].round(0.1)));
                ~guiWidgets[\hrvSd12].string_("% / % ms".format(t[\sd1].round(0.1), t[\sd2].round(0.1)));
                ~guiWidgets[\hrvSampEn].string_("%".format(t[\sampen].round(0.01)));
                ~guiWidgets[\hrvBpm].string_("% BPM (% ms)".format(t[\instBpm].round(0.1), t[\lastRrMs].round(0.1)));

                ~guiWidgets[\reValue].string_("%".format(reVal.round(1)));
                ~guiWidgets[\reRegime].string_(regime).background_(regimeCol);
                ~guiWidgets[\reMeter].value_(reVal.linlin(1000.0, 4500.0, 0.0, 1.0).clip(0.0, 1.0));
                ~guiWidgets[\filterQ].string_("Q = %  (rq = %)".format(t[\filterQ].round(0.01), (1.0 / t[\filterQ].max(0.8)).round(0.001)));
                ~guiWidgets[\aorticVel].string_("% m/s  (% Hz)".format(t[\velMs].round(0.01), t[\dopplerHz].round(1)));
                ~guiWidgets[\emdVal].string_("% ms".format(t[\emdMs].round(0.1)));
                ~guiWidgets[\aliasBadge].string_(aliasTxt).background_(aliasCol);
                ~guiWidgets[\stQtc].string_("ST % mV | QTc % ms".format(t[\stDev].round(0.01), t[\qtcMs].round(1)));
                ~guiWidgets[\statusLine].string_("Last OSC: %".format(t[\lastEvent]));
            });
        }.defer;
    };

    ~buildCardioGUI = {
        var bgDark, bgPanel, bgCard, txtMain, txtDim, accentCyan;
        var trackMeta, mixerCols, stripView, revSlider, revDb, mstSlider, mstDb;
        var headerBar, recBar, mixerBox, monitorBox, hrvGrid, reGrid, scopeBox, scopeCtrlBar, scopeContainer;
        var scaleMenu, traceBtn, recBtn, fmtMenu;

        if(~guiWin.notNil && { ~guiWin.isClosed.not }, { ~guiWin.close });

        bgDark     = Color.new255(16, 20, 27);
        bgPanel    = Color.new255(24, 30, 40);
        bgCard     = Color.new255(32, 40, 54);
        txtMain    = Color.new255(232, 238, 246);
        txtDim     = Color.new255(145, 160, 180);
        accentCyan = Color.new255(70, 195, 225);

        trackMeta = [
            ["T1 Ventricular", "FM Pluck\n80-450 Hz | L15",   Color.new255(78, 175, 245)],
            ["T2 Atrial KS",   "Pluck + pNN50\n1.2-5.5k | R30", Color.new255(120, 210, 175)],
            ["T3 Systolic",    "Aortic Doppler\n0.6-3.2k | R60", Color.new255(245, 145, 80)],
            ["T4 Diastolic",   "Mitral E/A\n0.35-2k | L60",    Color.new255(180, 130, 245)],
            ["T5 Valvular",    "PCG S1 / S2\n30-140 Hz | C",   Color.new255(235, 95, 125)],
            ["T6 Autonomic",   "HRV MPE Pad\n0.18-1.8k | W85", Color.new255(105, 190, 225)]
        ];

        ~guiWidgets[\faders]   = Array.newClear(6);
        ~guiWidgets[\dbLabels] = Array.newClear(6);
        ~guiWidgets[\muteBtns] = Array.newClear(6);
        ~guiWidgets[\soloBtns] = Array.newClear(6);

        ~guiWin = Window("CardioSynth 6-Track Studio Mixer, Recorder & Oscilloscope", Rect(40, 40, 1120, 740)).background_(bgDark);
        ~guiWin.view.minSize_(Size(960, 640));

        scaleMenu = PopUpMenu().items_(~scaleBank.collect({ |pair| pair[0] })).background_(bgCard).stringColor_(txtMain)
            .action_({ |menu| var chosen = ~scaleBank[menu.value]; ~state[\scale] = chosen[1]; "Scale -> %".format(chosen[0]).postln });

        traceBtn = Button().states_([["OSC Trace: OFF", txtMain, bgCard], ["OSC Trace: ON", Color.black, Color.new255(240, 190, 60)]])
            .action_({ |b| OSCFunc.trace(b.value == 1, true) });

        headerBar = HLayout(
            StaticText().string_("CARDIOSYNTH 6-TRACK STUDIO").font_(Font("Helvetica", 15, true)).stringColor_(accentCyan),
            StaticText().string_("UDP :%".format(~cardioPort)).font_(Font("Courier", 12, true)).align_(\center).minWidth_(88).background_(bgCard).stringColor_(Color.new255(110, 230, 165)),
            nil,
            StaticText().string_("Scale:").stringColor_(txtDim),
            scaleMenu.maxWidth_(150),
            Button().states_([["Self-Test (8 Beats)", Color.black, accentCyan]]).action_({ ~cardioSelfTest.value }),
            Button().states_([["Reset Mix", txtMain, bgCard]]).action_({
                6.do({ |i|
                    var d = ~mixState[\defaults][i];
                    ~mixState[\gain][i] = d; ~mixState[\mute][i] = false; ~mixState[\solo][i] = false;
                    ~guiWidgets[\faders][i].value_(d / 1.25); ~guiWidgets[\dbLabels][i].string_(~fmtDb.value(d));
                    ~guiWidgets[\muteBtns][i].value_(0); ~guiWidgets[\soloBtns][i].value_(0);
                });
                ~mixState[\revGain] = 0.28; ~mixState[\masterGain] = 0.90;
                revSlider.value_(0.28); revDb.string_(~fmtDb.value(0.28));
                mstSlider.value_(0.90 / 1.25); mstDb.string_(~fmtDb.value(0.90));
                ~updateMixerGains.value;
            }),
            traceBtn,
            Button().states_([["Stop & Free", Color.white, Color.new255(185, 52, 52)]]).action_({ ~cardioStop.value })
        ).spacing_(8);

        recBtn = Button().minWidth_(155)
            .states_([["● Record 6 Stems", Color.white, Color.new255(175, 42, 48)], ["■ STOP REC", Color.white, Color.new255(235, 55, 55)]])
            .action_({ |b| if(b.value == 1, { ~startStemRecording.value }, { ~stopStemRecording.value(false) }) });

        fmtMenu = PopUpMenu().items_(["24-bit WAV (DAW)", "32-bit Float WAV", "16-bit WAV"]).background_(bgCard).stringColor_(txtMain).maxWidth_(145)
            .action_({ |m| ~recState[\sampleFormat] = ["int24", "float", "int16"][m.value] });

        ~guiWidgets[\recBtn]    = recBtn;
        ~guiWidgets[\fmtMenu]   = fmtMenu;
        ~guiWidgets[\recStatus] = StaticText().string_("Ready — records 6 pre-fader stereo stems + master WAV into %".format(Platform.recordingsDir)).font_(Font("Courier", 10)).stringColor_(txtDim);

        recBar = View().background_(bgPanel).layout_(HLayout(recBtn, StaticText().string_("Format:").stringColor_(txtDim), fmtMenu, ~guiWidgets[\recStatus], nil).spacing_(10).margins_(8));

        mixerCols = 6.collect({ |i|
            var info = trackMeta[i], initVal = ~mixState[\gain][i], fader, dbLbl, muteB, soloB;
            dbLbl = StaticText().string_(~fmtDb.value(initVal)).font_(Font("Courier", 10)).align_(\center).stringColor_(txtMain);
            fader = Slider().orientation_(\vertical).minHeight_(165).minWidth_(34).value_(initVal / 1.25).background_(bgCard).knobColor_(info[2])
                .action_({ |sl| var g = sl.value * 1.25; ~mixState[\gain][i] = g; dbLbl.string_(~fmtDb.value(g)); ~updateMixerGains.value });
            muteB = Button().maxWidth_(34).maxHeight_(24).states_([["M", txtDim, bgCard], ["M", Color.white, Color.new255(215, 62, 62)]])
                .action_({ |b| ~mixState[\mute][i] = (b.value == 1); ~updateMixerGains.value });
            soloB = Button().maxWidth_(34).maxHeight_(24).states_([["S", txtDim, bgCard], ["S", Color.black, Color.new255(235, 185, 45)]])
                .action_({ |b| ~mixState[\solo][i] = (b.value == 1); ~updateMixerGains.value });
            ~guiWidgets[\faders][i] = fader; ~guiWidgets[\dbLabels][i] = dbLbl; ~guiWidgets[\muteBtns][i] = muteB; ~guiWidgets[\soloBtns][i] = soloB;
            View().background_(bgPanel).layout_(VLayout(
                StaticText().string_(info[0]).font_(Font("Helvetica", 11, true)).align_(\center).stringColor_(info[2]),
                StaticText().string_(info[1]).font_(Font("Helvetica", 9)).align_(\center).stringColor_(txtDim),
                [fader, align: \center], dbLbl, HLayout(muteB, soloB).spacing_(4).margins_(0)
            ).spacing_(5).margins_(6))
        });

        revDb = StaticText().string_(~fmtDb.value(~mixState[\revGain])).font_(Font("Courier", 10)).align_(\center).stringColor_(txtMain);
        revSlider = Slider().orientation_(\vertical).minHeight_(165).minWidth_(30).value_(~mixState[\revGain]).background_(bgCard).knobColor_(Color.new255(150, 175, 210))
            .action_({ |sl| ~mixState[\revGain] = sl.value; revDb.string_(~fmtDb.value(sl.value)); ~updateMixerGains.value });
        mstDb = StaticText().string_(~fmtDb.value(~mixState[\masterGain])).font_(Font("Courier", 10)).align_(\center).stringColor_(txtMain);
        mstSlider = Slider().orientation_(\vertical).minHeight_(165).minWidth_(34).value_(~mixState[\masterGain] / 1.25).background_(bgCard).knobColor_(Color.new255(235, 240, 248))
            .action_({ |sl| var g = sl.value * 1.25; ~mixState[\masterGain] = g; mstDb.string_(~fmtDb.value(g)); ~updateMixerGains.value });

        stripView = View().background_(bgPanel).layout_(HLayout(*mixerCols ++ [
            View().background_(bgCard).layout_(VLayout(StaticText().string_("Reverb").font_(Font("Helvetica", 11, true)).align_(\center).stringColor_(txtMain), StaticText().string_("FreeVerb2\nWet Return").font_(Font("Helvetica", 9)).align_(\center).stringColor_(txtDim), [revSlider, align: \center], revDb, StaticText().string_("HPF 165").font_(Font("Courier", 9)).align_(\center).stringColor_(txtDim)).spacing_(5).margins_(6)),
            View().background_(bgCard).layout_(VLayout(StaticText().string_("MASTER").font_(Font("Helvetica", 11, true)).align_(\center).stringColor_(accentCyan), StaticText().string_("Limiter\n-1 dBFS").font_(Font("Helvetica", 9)).align_(\center).stringColor_(txtDim), [mstSlider, align: \center], mstDb, StaticText().string_("DC 20Hz").font_(Font("Courier", 9)).align_(\center).stringColor_(txtDim)).spacing_(5).margins_(6))
        ]).spacing_(6).margins_(8));

        mixerBox = View().background_(bgDark).layout_(VLayout(StaticText().string_("6-TRACK ANTI-MASKED MIXER (SOLO / MUTE)").font_(Font("Helvetica", 11, true)).stringColor_(txtDim), stripView).spacing_(4).margins_(0));

        ~guiWidgets[\hrvSdnn]   = StaticText().font_(Font("Courier", 12, true)).stringColor_(txtMain);
        ~guiWidgets[\hrvRmssd]  = StaticText().font_(Font("Courier", 12, true)).stringColor_(txtMain);
        ~guiWidgets[\hrvPnn50]  = StaticText().font_(Font("Courier", 12, true)).stringColor_(txtMain);
        ~guiWidgets[\hrvSd12]   = StaticText().font_(Font("Courier", 11, true)).stringColor_(txtMain);
        ~guiWidgets[\hrvSampEn] = StaticText().font_(Font("Courier", 12, true)).stringColor_(txtMain);
        ~guiWidgets[\hrvBpm]    = StaticText().font_(Font("Courier", 11, true)).stringColor_(accentCyan);

        hrvGrid = GridLayout.rows(
            [StaticText().string_("SDNN:").stringColor_(txtDim), ~guiWidgets[\hrvSdnn], StaticText().string_("RMSSD:").stringColor_(txtDim), ~guiWidgets[\hrvRmssd]],
            [StaticText().string_("pNN50:").stringColor_(txtDim), ~guiWidgets[\hrvPnn50], StaticText().string_("SampEn:").stringColor_(txtDim), ~guiWidgets[\hrvSampEn]],
            [StaticText().string_("SD1 / SD2:").stringColor_(txtDim), ~guiWidgets[\hrvSd12], StaticText().string_("Rate:").stringColor_(txtDim), ~guiWidgets[\hrvBpm]]
        ).hSpacing_(10).vSpacing_(6);

        ~guiWidgets[\reValue]    = StaticText().font_(Font("Courier", 15, true)).stringColor_(txtMain);
        ~guiWidgets[\reRegime]   = StaticText().font_(Font("Helvetica", 10, true)).align_(\center).stringColor_(Color.black).minWidth_(135);
        ~guiWidgets[\reMeter]    = LevelIndicator().minHeight_(16).warning_(0.45).critical_(0.68).drawsPeak_(true);
        ~guiWidgets[\filterQ]    = StaticText().font_(Font("Courier", 11, true)).stringColor_(txtMain);
        ~guiWidgets[\aorticVel]  = StaticText().font_(Font("Courier", 11, true)).stringColor_(txtMain);
        ~guiWidgets[\emdVal]     = StaticText().font_(Font("Courier", 11, true)).stringColor_(txtMain);
        ~guiWidgets[\aliasBadge] = StaticText().font_(Font("Helvetica", 10, true)).align_(\center).stringColor_(Color.black).minWidth_(120);
        ~guiWidgets[\stQtc]      = StaticText().font_(Font("Courier", 10)).stringColor_(txtDim);

        reGrid = GridLayout.rows(
            [StaticText().string_("Reynolds (Re):").stringColor_(txtDim), ~guiWidgets[\reValue], ~guiWidgets[\reRegime]],
            [StaticText().string_("Doppler Filter:").stringColor_(txtDim), [~guiWidgets[\filterQ], columns: 2]],
            [StaticText().string_("Aortic Jet:").stringColor_(txtDim), [~guiWidgets[\aorticVel], columns: 2]],
            [StaticText().string_("EMD / Aliasing:").stringColor_(txtDim), ~guiWidgets[\emdVal], ~guiWidgets[\aliasBadge]]
        ).hSpacing_(8).vSpacing_(6);

        monitorBox = View().background_(bgPanel).minWidth_(360).layout_(VLayout(
            StaticText().string_("LIVE HRV AUTONOMIC MONITOR").font_(Font("Helvetica", 11, true)).stringColor_(accentCyan),
            View().background_(bgCard).layout_(VLayout(hrvGrid).margins_(8)),
            StaticText().string_("DOPPLER HEMODYNAMICS & REYNOLDS TURBULENCE").font_(Font("Helvetica", 11, true)).stringColor_(Color.new255(245, 155, 90)),
            View().background_(bgCard).layout_(VLayout(reGrid, ~guiWidgets[\reMeter], ~guiWidgets[\stQtc]).spacing_(8).margins_(8)),
            nil
        ).spacing_(8).margins_(10));

        scopeContainer = View().minHeight_(200).background_(Color.new255(10, 14, 19));
        scopeCtrlBar = HLayout(
            StaticText().string_("DUAL-CHANNEL MASTER OSCILLOSCOPE (BUS 0: LEFT / RIGHT)").font_(Font("Helvetica", 11, true)).stringColor_(txtDim),
            nil,
            StaticText().string_("Mode:").stringColor_(txtDim),
            PopUpMenu().items_(["L/R Tracks", "Overlay", "X/Y Lissajous"]).background_(bgCard).stringColor_(txtMain).maxWidth_(130)
                .action_({ |m| if(~scope.notNil, { ~scope.style = m.value }) }),
            StaticText().string_("X-Zoom:").stringColor_(txtDim),
            Slider().orientation_(\horizontal).maxWidth_(120).value_(0.35).background_(bgCard).knobColor_(accentCyan)
                .action_({ |sl| if(~scope.notNil, { ~scope.xZoom = sl.value.linexp(0.0, 1.0, 0.25, 8.0) }) })
        ).spacing_(8);

        ~guiWidgets[\statusLine] = StaticText().font_(Font("Courier", 10)).stringColor_(txtDim);
        scopeBox = View().background_(bgPanel).layout_(VLayout(scopeCtrlBar, scopeContainer, ~guiWidgets[\statusLine]).spacing_(6).margins_(8));

        ~guiWin.layout_(VLayout(headerBar, recBar, HLayout(mixerBox, monitorBox).spacing_(10), scopeBox).spacing_(10).margins_(12));
        ~guiWin.onClose_({
            if(~recState[\isRecording], { ~stopStemRecording.value(false) });
            if(~scope.notNil, { ~scope.quit; ~scope = nil });
            ~guiWin = nil;
        });
        ~guiWin.front;

        if(s.isLocal, {
            ~scope = Stethoscope.new(server: s, numChannels: 2, index: 0, bufsize: 4096, zoom: 1.5, rate: \audio, view: scopeContainer);
            ~scope.style = 0;
        }, {
            scopeContainer.layout_(VLayout(StaticText().string_("Stethoscope requires a local scsynth server.").align_(\center).stringColor_(txtDim)));
        });
        ~guiRefreshTelemetry.value;
    };

    // -----------------------------------------------------------------------
    // 6. OSCDEF RECEIVERS (Exact Payloads from cardio_6track_engine.py v2.1)
    // -----------------------------------------------------------------------
    thisProcess.openUDPPort(~cardioPort);

    OSCdef(\cardioHRVMacro, { |msg|
        var sdnn = msg[1].asFloat, rmssd = msg[2].asFloat, pnn50 = msg[3].asFloat;
        var sd1 = msg[4].asFloat, sd2 = msg[5].asFloat, sampen = msg[6].asFloat;
        ~kSdnn.set(sdnn); ~kRmssd.set(rmssd); ~kPnn50.set(pnn50);
        ~kSd1.set(sd1); ~kSd2.set(sd2); ~kSampEn.set(sampen);
        ~state[\rmssdMs] = rmssd;
        ~telemetry[\sdnn] = sdnn; ~telemetry[\rmssd] = rmssd; ~telemetry[\pnn50] = pnn50;
        ~telemetry[\sd1] = sd1; ~telemetry[\sd2] = sd2; ~telemetry[\sampen] = sampen;
        ~telemetry[\lastEvent] = "/cardio/hrv/macro (RMSSD % ms)".format(rmssd.round(0.1));
        ~guiRefreshTelemetry.value;
    }, '/cardio/hrv/macro', recvPort: ~cardioPort);

    OSCdef(\cardioQRS, { |msg|
        var rrMs = msg[1].asFloat.clip(260.0, 2000.0), qrsMs = msg[2].asFloat.clip(60.0, 220.0);
        var axisDeg = msg[3].asFloat.clip(-180.0, 180.0), isPvc = msg[4].asInteger, fmRatio = msg[5].asFloat.clip(1.0, 5.0);
        var scaleLen = ~state[\scale].size, stepChoices, deg, midiNote, pan, dur, modIdx, prevRr;

        stepChoices = if(~state[\rmssdMs] > 55.0, { [-2, -1, 0, 1, 2, 3] }, { [-1, 0, 1, 2] });
        deg = (~state[\degree] + stepChoices.choose).wrap(0, scaleLen - 1);
        ~state[\degree] = deg;

        midiNote = ~state[\scale].degreeToKey(deg) + ~state[\rootMidi] - (isPvc * 5);
        pan = if((axisDeg < -10.0) || (axisDeg > 80.0), { axisDeg.linlin(-90.0, 90.0, -0.75, 0.75).clip(-0.85, 0.85) }, { if(isPvc == 1, { 0.25 }, { -0.15 }) });
        dur = (rrMs * 0.00055).clip(0.16, 0.75);
        modIdx = if(qrsMs >= 120.0, { 4.2 }, { 2.2 });

        Synth(\cardioT1_VentricularFM, [
            \out, ~busT1, \scOut, ~busSC, \revOut, ~busRevIn,
            \freq, midiNote.midicps, \amp, rrMs.linlin(350.0, 1200.0, 0.82, 0.56),
            \dur, dur, \fmRatio, fmRatio, \modIndex, modIdx, \pan, pan, \isPvc, isPvc
        ], ~grpSources, \addToHead);

        prevRr = ~state[\prevRrMs];
        if(prevRr.notNil && ((rrMs - prevRr).abs > 50.0), {
            var sparkMidi = ~state[\scale].degreeToKey((deg + 4) % scaleLen) + ~state[\rootMidi] + 36;
            Synth(\cardioT2_pNN50Sparkle, [\out, ~busT2, \revOut, ~busRevIn, \freq, sparkMidi.midicps, \amp, 0.26, \dur, 0.30], ~grpSources, \addToHead);
        });
        ~state[\prevRrMs] = rrMs;

        if((~state[\beatCount] % 4) == 0, {
            ~padSynth.set(
                \n1, ~state[\scale].degreeToKey(deg) + ~state[\rootMidi],
                \n2, ~state[\scale].degreeToKey((deg + 2) % scaleLen) + ~state[\rootMidi],
                \n3, ~state[\scale].degreeToKey((deg + 4) % scaleLen) + ~state[\rootMidi] + 12,
                \n4, ~state[\scale].degreeToKey((deg + 6) % scaleLen) + ~state[\rootMidi] + 12
            );
        });
        ~state[\beatCount] = ~state[\beatCount] + 1;
        ~telemetry[\lastRrMs] = rrMs; ~telemetry[\instBpm] = 60000.0 / rrMs;
        ~telemetry[\lastEvent] = "/cardio/ecg/qrs (RR % ms, QRS % ms)".format(rrMs.round(1), qrsMs.round(1));
        ~guiRefreshTelemetry.value;
    }, '/cardio/ecg/qrs', recvPort: ~cardioPort);

    OSCdef(\cardioPWave, { |msg|
        var vel = msg[1].asFloat.clip(0.05, 1.0), durS = (msg[2].asFloat * 0.001).clip(0.06, 0.65), midi = msg[3].asFloat.clip(48.0, 108.0);
        Synth(\cardioT2_AtrialKS, [\out, ~busT2, \revOut, ~busRevIn, \freq, midi.midicps, \amp, vel * 0.55, \dur, durS, \coef, vel.linlin(0.2, 0.8, 0.45, 0.18), \pan, 0.30], ~grpSources, \addToHead);
    }, '/cardio/ecg/p_wave', recvPort: ~cardioPort);

    OSCdef(\cardioStT, { |msg|
        var st = msg[1].asFloat, qtc = msg[2].asFloat;
        ~kStDev.set(st); ~kQtcMs.set(qtc); ~telemetry[\stDev] = st; ~telemetry[\qtcMs] = qtc;
        ~guiRefreshTelemetry.value;
    }, '/cardio/ecg/st_t', recvPort: ~cardioPort);

    OSCdef(\cardioDopplerAortic, { |msg|
        var emdMs = msg[1].asFloat, velMs = msg[2].asFloat.clip(0.2, 5.5), vtiCm = msg[3].asFloat.clip(6.0, 35.0);
        var dopplerHz = msg[4].asFloat.clip(300.0, 12000.0), filterQ = msg[5].asFloat.clip(0.8, 12.0), aliasFlag = msg[6].asFloat.clip(0.0, 1.0);
        var estRe = (1200.0 + ((12.0 - filterQ) * 280.0)).clip(1000.0, 4500.0);

        Synth(\cardioT3_SystolicDoppler, [
            \out, ~busT3, \revOut, ~busRevIn, \dopplerHz, dopplerHz, \filterQ, filterQ,
            \velMs, velMs, \dur, vtiCm.linlin(10.0, 28.0, 0.16, 0.34), \aliasFlag, aliasFlag, \pan, 0.60
        ], ~grpSources, \addToHead);

        ~telemetry[\emdMs] = emdMs; ~telemetry[\velMs] = velMs; ~telemetry[\dopplerHz] = dopplerHz;
        ~telemetry[\filterQ] = filterQ; ~telemetry[\reynolds] = estRe; ~telemetry[\aliasFlag] = aliasFlag.asInteger;
        ~telemetry[\lastEvent] = "/cardio/doppler/aortic (Q=%, V=% m/s)".format(filterQ.round(0.01), velMs.round(0.01));
        ~guiRefreshTelemetry.value;
    }, '/cardio/doppler/aortic', recvPort: ~cardioPort);

    OSCdef(\cardioDopplerMitral, { |msg|
        var velMs = msg[2].asFloat.clip(0.15, 2.5), dtMs = msg[3].asFloat.clip(80.0, 350.0);
        var eaRatio = msg[4].asFloat.clip(0.4, 3.5), filterQ = msg[5].asFloat.clip(0.8, 12.0);
        var dHz = (2.0 * 2500000.0 * velMs * 0.9659) / 1540.0;
        Synth(\cardioT4_DiastolicMitral, [\out, ~busT4, \revOut, ~busRevIn, \dopplerHz, dHz, \filterQ, filterQ, \velMs, velMs, \dtMs, dtMs, \eaRatio, eaRatio, \pan, -0.60], ~grpSources, \addToHead);
    }, '/cardio/doppler/mitral', recvPort: ~cardioPort);

    OSCdef(\cardioTurbulence, { |msg|
        var reVal = msg[1].asFloat, filterQ = msg[2].asFloat.clip(0.8, 12.0);
        ~kFilterQ.set(filterQ); ~telemetry[\reynolds] = reVal; ~telemetry[\filterQ] = filterQ;
        ~telemetry[\lastEvent] = "/cardio/doppler/turbulence (Re=%, Q=%)".format(reVal.round(1), filterQ.round(0.01));
        ~guiRefreshTelemetry.value;
    }, '/cardio/doppler/turbulence', recvPort: ~cardioPort);

    OSCdef(\cardioPCGValve, { |msg|
        var valveId = msg[1].asInteger, centerHz = msg[2].asFloat.clip(32.0, 160.0), gain = msg[3].asFloat.clip(0.05, 1.0);
        Synth(\cardioT5_PCGValve, [\out, ~busT5, \scOut, ~busSC, \centerHz, centerHz, \gain, gain, \dur, if(valveId == 1, { 0.10 }, { 0.07 }), \valveId, valveId], ~grpSources, \addToHead);
    }, '/cardio/pcg/valve', recvPort: ~cardioPort);

    // -----------------------------------------------------------------------
    // 7. SELF-TEST LOOPBACK & CLEAN SHUTDOWN
    // -----------------------------------------------------------------------
    ~cardioSelfTest = {
        var local = NetAddr("127.0.0.1", ~cardioPort);
        "Running 8-beat loopback self-test (beats 1-4 laminar, beats 5-8 turbulent stenosis)...".postln;
        local.sendMsg('/cardio/hrv/macro', 54.0, 64.0, 26.0, 45.2, 68.5, 0.88);
        Routine({
            8.do({ |i|
                var rr = [780.0, 845.0, 760.0, 910.0, 620.0, 740.0, 590.0, 810.0][i];
                var isTurb = (i >= 4), qVal = if(isTurb, { 2.71 }, { 10.9 }), vel = if(isTurb, { 2.45 }, { 1.32 });
                var alias = if(isTurb, { 1 }, { 0 }), dHz = (2.0 * 2500000.0 * vel * 0.9659) / 1540.0;
                if(i == 4, { local.sendMsg('/cardio/hrv/macro', 86.0, 94.0, 52.0, 66.5, 101.2, 1.45) });
                local.sendMsg('/cardio/ecg/p_wave', 0.45, 120.0, [67, 70, 72, 74].wrapAt(i));
                0.14.wait;
                local.sendMsg('/cardio/ecg/qrs', rr, if(isTurb, { 132.0 }, { 90.0 }), 45.0, 0, if(isTurb, { 2.5 }, { 2.0 }));
                0.035.wait;
                local.sendMsg('/cardio/pcg/valve', 1, 56.0, 0.90);
                local.sendMsg('/cardio/doppler/aortic', 35.0, vel, 21.0, dHz, qVal, alias);
                0.23.wait;
                local.sendMsg('/cardio/pcg/valve', 2, 88.0, 0.75);
                0.075.wait;
                local.sendMsg('/cardio/doppler/mitral', 75.0, 0.88, 190.0, 1.55, qVal);
                (rr * 0.001 - 0.48).max(0.14).wait;
            });
            "Self-test complete.".postln;
        }).play;
    };

    ~cardioStop = {
        if(~recState.notNil && { ~recState[\isRecording] || ~recState[\buffers].notEmpty }, { ~stopStemRecording.value(false) });
        if(~recCmdPeriodCleanup.notNil, { CmdPeriod.remove(~recCmdPeriodCleanup) });
        [\cardioHRVMacro, \cardioQRS, \cardioPWave, \cardioStT,
         \cardioDopplerAortic, \cardioDopplerMitral, \cardioTurbulence, \cardioPCGValve
        ].do({ |k| OSCdef(k).free });
        {
            if(~scope.notNil, { ~scope.quit; ~scope = nil });
            if(~guiWin.notNil && { ~guiWin.isClosed.not }, { ~guiWin.close });
            ~guiWin = nil;
        }.defer;
        [~grpSources, ~grpPad, ~grpFx, ~grpRec].do({ |g| if(g.notNil, { g.free }) });
        [~busT1, ~busT2, ~busT3, ~busT4, ~busT5, ~busT6, ~busSC, ~busRevIn, ~busRevOut,
         ~kSdnn, ~kRmssd, ~kPnn50, ~kSd1, ~kSd2, ~kSampEn, ~kStDev, ~kQtcMs, ~kFilterQ
        ].do({ |b| if(b.notNil, { b.free }) });
        "CardioSynth 6-Track SuperCollider receiver, recorder & Qt GUI stopped cleanly.".postln;
    };

    { ~buildCardioGUI.value }.defer;

    "=== CardioSynth 6-Track Qt Studio + DiskOut Recorder READY on UDP port % ===".format(~cardioPort).postln;
    "Recordings folder: %".format(Platform.recordingsDir).postln;
});
)
