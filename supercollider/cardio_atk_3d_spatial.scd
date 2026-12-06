/*
===============================================================================
  CardioSynth v6.0 — SuperCollider 3D Ambisonics Spatializer (ATK FOA Binaural)
  Spatializes 3D CARTO LAT isochrones, 4D Flow MRI vorticity/helicity, and
  17-Segment GLS voices around the listener's head using Ambisonic Toolkit (ATK).
  Falls back gracefully to Pan2.ar if the ATK quark is not yet installed.
===============================================================================
  Install ATK quark if desired: Quarks.install("atk-sc3");
  Evaluate AFTER supercollider/cardio_9track_studio.scd is running on UDP 57120.
===============================================================================
*/
(
~hasATK = \FoaDecode.asClass.notNil && { \FoaDecoderKernel.asClass.notNil };

if(~hasATK, {
    ~busFOA = Bus.audio(s, 4); // 4-channel First-Order Ambisonics (B-format W, X, Y, Z)
    ~foaEncoder = FoaEncoderMatrix.newOmni;
    ~foaDecoder = FoaDecoderKernel.newSpherical; // Synthetic HRTF binaural headphones

    s.sync;

    // 3D Spatial CARTO / 4D Flow / 17-Segment GLS Voice (Azimuth + Elevation + Vorticity Spin)
    SynthDef(\c6_ATK_SpatialVoice, {
        arg out = 0, freq = 261.63, azimDeg = 0.0, elevDeg = 0.0, spinHz = 0.0, dur = 0.45, amp = 0.35;
        var env = EnvGen.ar(Env.perc(0.01, dur.clip(0.1, 2.0), 1.0, -4.0), doneAction: Done.freeSelf);
        var src = (SinOsc.ar(freq) * 0.7 + SinOsc.ar(freq * 2.0) * 0.25) * env * amp;
        var azRad = (azimDeg.degrad + (LFSaw.kr(spinHz.clip(-8, 8)) * pi));
        var elRad = elevDeg.degrad.clip(-0.5 * pi, 0.5 * pi);
        var foa = FoaEncode.ar(src, ~foaEncoder);
        foa = FoaTransform.ar(foa, 'push', pi / 2.2, azRad, elRad);
        Out.ar(out, foa);
    }).add;

    SynthDef(\c6_ATK_BinauralDecode, {
        arg inBus = 0, outBus = 0, amp = 0.85;
        var sig = FoaDecode.ar(In.ar(inBus, 4), ~foaDecoder);
        Out.ar(outBus, Limiter.ar(HPF.ar(LeakDC.ar(sig), 20.0) * amp, 0.891, 0.01));
    }).add;

    s.sync;
    ~atkDecodeSynth = Synth(\c6_ATK_BinauralDecode, [\inBus, ~busFOA, \outBus, 0], ~grpFx, \addToTail);

    OSCdef(\c6_spatialNode, { |msg|
        // /cardio/spatial/node [freq_hz, azim_deg, elev_deg, spin_hz, amp]
        Synth(\c6_ATK_SpatialVoice, [
            \out, ~busFOA, \freq, msg[1].asFloat.clip(60, 4000),
            \azimDeg, msg[2].asFloat, \elevDeg, msg[3].asFloat,
            \spinHz, msg[4].asFloat, \amp, msg[5].asFloat.clip(0.05, 0.8)
        ], ~grpSources);
    }, '/cardio/spatial/node', recvPort: ~cardioPort);

    "=== CardioSynth v6.0 ATK 3D FOA Binaural Spatializer READY ===".postln;
}, {
    // Graceful stereo fallback when ATK quark is absent
    SynthDef(\c6_StereoSpatialFallback, {
        arg out = 0, freq = 261.63, azimDeg = 0.0, dur = 0.45, amp = 0.35;
        var env = EnvGen.ar(Env.perc(0.01, dur.clip(0.1, 2.0), 1.0, -4.0), doneAction: Done.freeSelf);
        var src = (SinOsc.ar(freq) * 0.7 + SinOsc.ar(freq * 2.0) * 0.25) * env * amp;
        Out.ar(out, Pan2.ar(src, azimDeg.linlin(-180, 180, -0.9, 0.9)));
    }).add;

    OSCdef(\c6_spatialNode, { |msg|
        Synth(\c6_StereoSpatialFallback, [
            \out, 0, \freq, msg[1].asFloat.clip(60, 4000),
            \azimDeg, msg[2].asFloat, \amp, msg[5].asFloat.clip(0.05, 0.8)
        ], ~grpSources);
    }, '/cardio/spatial/node', recvPort: ~cardioPort);

    "=== CardioSynth v6.0 Spatializer READY (Stereo fallback; install atk-sc3 quark for FOA Binaural) ===".postln;
});
)
