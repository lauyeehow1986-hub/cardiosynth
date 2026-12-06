/*
  CardioSynth v7.0 — IRCAM RAVE Neural Timbre Addon (`elgiano/nn.ar`)
  Requires: https://github.com/elgiano/nn.ar + a causal RAVE `.ts` model file.
  Maps /cardio/neural/rave_z [z0, z1, z2, z3] (HRV, Reynolds, ST, ETCO2) to live neural audio.
*/
(
~hasNN = \NN.asClass.notNil;
if(~hasNN, {
    ~kRaveZ = Bus.control(s, 4).set(0.0, 0.0, 0.0, 0.0);
    OSCdef(\c7_raveLatents, { |msg|
        ~kRaveZ.set(msg[1].asFloat, msg[2].asFloat, msg[3].asFloat, msg[4].asFloat);
    }, '/cardio/neural/rave_z', recvPort: ~cardioPort);
    "=== CardioSynth v7.0 RAVE NN.ar OSC bridge READY — load a causal .ts model with NN.load(\\rave, path) ===".postln;
}, {
    "Info: elgiano/nn.ar UGen not installed; install nn.ar to enable live IRCAM RAVE causal synthesis.".postln;
});
)
