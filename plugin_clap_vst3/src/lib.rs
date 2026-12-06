//! CardioSynth v7.1 — Native CLAP & VST3 DAW Plugin (`nih-plug`)
//! Allocation-free 2-op FM QRS + EMD delay trigger + SVF Reynolds-Q Doppler + Wavefolder
//! Build with: `cargo xtask bundle cardiosynth_plugin --release`
use nih_plug::prelude::*;
use std::f32::consts::{FRAC_PI_4, TAU};
use std::sync::Arc;

struct CardioSynthPlugin {
    params: Arc<CardioParams>,
    qrs_phase: f32,
    mod_phase: f32,
    qrs_freq: f32,
    qrs_env: f32,
    qrs_vel: f32,
    emd_countdown_samples: usize,
    doppler_env: f32,
    svf_bp: f32,
    svf_lp: f32,
    rng_state: u32,
}

#[derive(Params)]
struct CardioParams {
    #[id = "reynolds"]
    pub reynolds: FloatParam,
    #[id = "emd_ms"]
    pub emd_ms: FloatParam,
    #[id = "gain"]
    pub gain: FloatParam,
}

impl Default for CardioParams {
    fn default() -> Self {
        Self {
            reynolds: FloatParam::new(
                "Reynolds Turbulence",
                1450.0,
                FloatRange::Linear { min: 1000.0, max: 4500.0 },
            ),
            emd_ms: FloatParam::new(
                "EMD Delay (ms)",
                35.0,
                FloatRange::Linear { min: 15.0, max: 160.0 },
            ),
            gain: FloatParam::new(
                "Output Gain",
                0.5,
                FloatRange::Linear { min: 0.0, max: 1.0 },
            ),
        }
    }
}

impl Default for CardioSynthPlugin {
    fn default() -> Self {
        Self {
            params: Arc::new(CardioParams::default()),
            qrs_phase: 0.0,
            mod_phase: 0.0,
            qrs_freq: 130.81,
            qrs_env: 0.0,
            qrs_vel: 0.8,
            emd_countdown_samples: 0,
            doppler_env: 0.0,
            svf_bp: 0.0,
            svf_lp: 0.0,
            rng_state: 0x5EED_7771,
        }
    }
}

impl CardioSynthPlugin {
    #[inline]
    fn next_noise(&mut self) -> f32 {
        let mut x = self.rng_state;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        self.rng_state = x;
        ((x as f32) / (u32::MAX as f32)) * 2.0 - 1.0
    }
}

impl Plugin for CardioSynthPlugin {
    const NAME: &'static str = "CardioSynth v7";
    const VENDOR: &'static str = "CardioSynth Open Source";
    const URL: &'static str = "https://github.com/your-username/cardio-rhythm-synth-orchestrator";
    const EMAIL: &'static str = "opensource@cardiosynth.local";
    const VERSION: &'static str = env!("CARGO_PKG_VERSION");
    const AUDIO_IO_LAYOUTS: &'static [AudioIOLayout] = &[AudioIOLayout {
        main_input_channels: None,
        main_output_channels: NonZeroU32::new(2),
        ..AudioIOLayout::const_default()
    }];
    const MIDI_INPUT: MidiConfig = MidiConfig::MidiCCs;
    type SysExMessage = ();
    type BackgroundTask = ();

    fn params(&self) -> Arc<dyn Params> {
        self.params.clone()
    }

    fn process(
        &mut self,
        buffer: &mut Buffer,
        _aux: &mut AuxiliaryBuffers,
        context: &mut impl ProcessContext<Self>,
    ) -> ProcessStatus {
        let sr = context.transport().sample_rate.max(8000.0);
        let mut next_event = context.next_event();
        let qrs_decay = (-5.0 / sr).exp();
        let dop_decay = (-7.5 / sr).exp();
        let qrs_pan_l = (( -0.15_f32 + 1.0) * FRAC_PI_4).cos();
        let qrs_pan_r = (( -0.15_f32 + 1.0) * FRAC_PI_4).sin();
        let dop_pan_l = ((  0.60_f32 + 1.0) * FRAC_PI_4).cos();
        let dop_pan_r = ((  0.60_f32 + 1.0) * FRAC_PI_4).sin();

        for (sample_idx, mut channel_samples) in buffer.iter_samples().enumerate() {
            let re = self.params.reynolds.smoothed.next();
            let emd_ms = self.params.emd_ms.smoothed.next();
            let gain = self.params.gain.smoothed.next();

            while let Some(event) = next_event {
                if event.timing() > sample_idx as u32 {
                    break;
                }
                if let NoteEvent::NoteOn { note, velocity, .. } = event {
                    self.qrs_freq = util::midi_note_to_freq(note);
                    self.qrs_env = 1.0;
                    self.qrs_vel = velocity.clamp(0.05, 1.0);
                    self.qrs_phase = 0.0;
                    self.mod_phase = 0.0;
                    self.emd_countdown_samples = ((emd_ms / 1000.0) * sr) as usize;
                }
                next_event = context.next_event();
            }

            if self.emd_countdown_samples > 0 {
                self.emd_countdown_samples -= 1;
                if self.emd_countdown_samples == 0 {
                    self.doppler_env = self.qrs_vel;
                }
            }

            // 1. Track 1: 2-Operator FM QRS Voice (1:2 harmonic ratio)
            let mod_sig = (self.mod_phase * TAU).sin() * 2.2 * self.qrs_env;
            let qrs_mono = ((self.qrs_phase * TAU + mod_sig).sin()) * self.qrs_env * self.qrs_vel;
            self.qrs_phase = (self.qrs_phase + self.qrs_freq / sr) % 1.0;
            self.mod_phase = (self.mod_phase + (self.qrs_freq * 2.0) / sr) % 1.0;
            self.qrs_env *= qrs_decay;

            // 2. Track 3: Chamberlin SVF Doppler Reynolds-Q Bandpass + Aliasing Wavefolder
            let filter_q = (12.0 - (re - 1200.0) / 280.0).clamp(0.8, 12.0);
            let fc = if re > 3000.0 { 2600.0 } else { 1750.0 };
            let f_coeff = (2.0 * (std::f32::consts::PI * fc / sr).sin()).min(0.85);
            let damp = 1.0 / filter_q;
            let white = self.next_noise();
            let hp = white - self.svf_lp - damp * self.svf_bp;
            self.svf_bp += f_coeff * hp;
            self.svf_lp += f_coeff * self.svf_bp;
            let mut dop_mono = self.svf_bp * filter_q.sqrt() * 0.45;
            if re > 3000.0 {
                dop_mono = (dop_mono * 2.6).sin() * 0.65;
            }
            dop_mono *= self.doppler_env;
            self.doppler_env *= dop_decay;

            let out_l = ((qrs_mono * qrs_pan_l + dop_mono * dop_pan_l) * gain).clamp(-0.891, 0.891);
            let out_r = ((qrs_mono * qrs_pan_r + dop_mono * dop_pan_r) * gain).clamp(-0.891, 0.891);

            let mut ch_iter = channel_samples.iter_mut();
            if let Some(ch0) = ch_iter.next() {
                *ch0 = out_l;
            }
            if let Some(ch1) = ch_iter.next() {
                *ch1 = out_r;
            }
        }
        ProcessStatus::Normal
    }
}

impl ClapPlugin for CardioSynthPlugin {
    const CLAP_ID: &'static str = "org.cardiosynth.v7";
    const CLAP_DESCRIPTION: Option<&'static str> = Some("Cardiac Rhythm + Doppler Reynolds-Q Synthesizer");
    const CLAP_MANUAL_URL: Option<&'static str> = Some(Self::URL);
    const CLAP_SUPPORT_URL: Option<&'static str> = None;
    const CLAP_FEATURES: &'static [ClapFeature] = &[ClapFeature::Instrument, ClapFeature::Synthesizer, ClapFeature::Stereo];
}

impl Vst3Plugin for CardioSynthPlugin {
    const VST3_CLASS_ID: [u8; 16] = *b"CardioSynthV7000";
    const VST3_SUBCATEGORIES: &'static [Vst3SubCategory] = &[Vst3SubCategory::Instrument, Vst3SubCategory::Synth];
}

nih_export_clap!(CardioSynthPlugin);
nih_export_vst3!(CardioSynthPlugin);
