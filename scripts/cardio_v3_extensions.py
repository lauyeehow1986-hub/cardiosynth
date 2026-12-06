#!/usr/bin/env python3
"""
CardioSynth v4.0 Extensions (Upgraded from v3.0):
  - Genomic Strain Blueprints + 20-Tone Amino-Acid Vibrational Protein Scale
    (wild-type vs. mutated cardiac ion channel acoustic comparison)
  - 24 Procedural Interventional, Implantable & Cardiothoracic OR Devices (Tracks 7 & 8)
  - 24-Hour Holter Circadian Symphony Macro-Conductor

Notice: For creative composition and educational auditory display, not clinical diagnosis.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt

GENOMIC_STRAIN_PRESETS: dict[str, dict[str, Any]] = {
    "KCNQ1_LQT1": {
        "category": "human_channelopathy",
        "gene_or_strain": "KCNQ1 (Long QT Syndrome Type 1 — IKs potassium channel)",
        "sequence": "ATGGCCGCGGCCTCCTCCCCGCCCAGGGCCGAGAGGAAGCGCTGGGGTTGGGGC",
        "mutant_sequence": "ATGGCCGCGGCCTCCTCCTCGCCCAGGGCCGAGAGGAAGCGCTGGGGTTGGGGC",
        "phenotype_overrides": {"rhythm": "torsades_de_pointes", "qtc_ms": 535.0, "reynolds_number": 1650.0, "root_midi": 46},
    },
    "SCN5A_BRUGADA": {
        "category": "human_channelopathy",
        "gene_or_strain": "SCN5A (Brugada / LQT3 — Nav1.5 sodium channel)",
        "sequence": "ATGGCAAACTTCCTATTACCTCGGGGCACCAGCAGCTTCCGCAGGTTCACACGG",
        "mutant_sequence": "ATGGCAAACTTCCTATTACCTAGGGGCACCAGCAGCTTCCGCAGGTTCACACGG",
        "phenotype_overrides": {"rhythm": "ventricular_tachycardia", "st_deviation_mv": 0.28, "qtc_ms": 485.0, "root_midi": 45},
    },
    "MYH7_HCM": {
        "category": "human_cardiomyopathy",
        "gene_or_strain": "MYH7 (Hypertrophic Cardiomyopathy — beta-myosin heavy chain)",
        "sequence": "ATGGGGGACTCGGAGATGGCCGTCTTTGGGGAGGCCGCCGCCTACCTCCGCAAG",
        "mutant_sequence": "ATGGGGGACTCGGAGATGGCCGTCTTTGGGGAGGCCGCCGCCTACCTCCACAAG",
        "phenotype_overrides": {"rhythm": "normal_rsa", "reynolds_number": 3650.0, "dt_ms": 125.0, "root_midi": 50},
    },
    "LMNA_CONDUCTION": {
        "category": "human_cardiomyopathy",
        "gene_or_strain": "LMNA (Dilated Cardiomyopathy & Progressive AV Conduction Block)",
        "sequence": "ATGGAGACCCCGTCCCAGCGGCGCGCCACCCGCAGCGGGGCGCAGGCCAGCTCC",
        "mutant_sequence": "ATGGAGACCCCGTCCCAGTGGCGCGCCACCCGCAGCGGGGCGCAGGCCAGCTCC",
        "phenotype_overrides": {"rhythm": "complete_av_block", "emd_ms": 135.0, "bpm": 38.0, "atrial_bpm": 86.0, "root_midi": 43},
    },
    "TTN_DCM": {
        "category": "human_cardiomyopathy",
        "gene_or_strain": "TTN (Titin Truncating Variant — Dilated Cardiomyopathy)",
        "sequence": "ATGACAACTCAAGCACCGACGTTTACGCAGCCGTTACAAAGCGTGGTGGTCCTG",
        "mutant_sequence": "ATGACAACTCAAGCACCGACGTTTACGTAACCGTTACAAAGCGTGGTGGTCCTG",
        "phenotype_overrides": {"rhythm": "ventricular_bigeminy", "emd_ms": 110.0, "reynolds_number": 2150.0, "root_midi": 48},
    },
    "CVB3_MYOCARDITIS": {
        "category": "viral_myocarditis_strain",
        "gene_or_strain": "Coxsackievirus B3 (Cardiotropic Enterovirus Myocarditis Strain)",
        "sequence": "TTAAAACAGCCTGTGGGTTGATCCCACCCACAGGCCCATTGGGCGCTAGCACTC",
        "mutant_sequence": "TTAAAACAGCCTGTGGGTTGATCCCACCCACAGGCCCATTGGGCGCTAGCACTC",
        "phenotype_overrides": {"rhythm": "atrial_fibrillation", "st_deviation_mv": 0.22, "reynolds_number": 3100.0, "root_midi": 47},
    },
}

_DINUC_TO_SEMITONE = {
    "AA": 0, "AC": 1, "AG": 2, "AT": 3,
    "CA": 4, "CC": 5, "CG": 6, "CT": 7,
    "GA": 8, "GC": 9, "GG": 10, "GT": 11,
    "TA": 2, "TC": 5, "TG": 7, "TT": 10,
}

# Standard Genetic Code (DNA codons -> single-letter amino acids)
_CODON_TABLE: dict[str, str] = {
    "TTT": "F", "TTC": "F", "TTA": "L", "TTG": "L", "CTT": "L", "CTC": "L", "CTA": "L", "CTG": "L",
    "ATT": "I", "ATC": "I", "ATA": "I", "ATG": "M", "GTT": "V", "GTC": "V", "GTA": "V", "GTG": "V",
    "TCT": "S", "TCC": "S", "TCA": "S", "TCG": "S", "AGT": "S", "AGC": "S",
    "CCT": "P", "CCC": "P", "CCA": "P", "CCG": "P", "ACT": "T", "ACC": "T", "ACA": "T", "ACG": "T",
    "GCT": "A", "GCC": "A", "GCA": "A", "GCG": "A", "TAT": "Y", "TAC": "Y",
    "TAA": "*", "TAG": "*", "TGA": "*", "CAT": "H", "CAC": "H", "CAA": "Q", "CAG": "Q",
    "AAT": "N", "AAC": "N", "AAA": "K", "AAG": "K", "GAT": "D", "GAC": "D", "GAA": "E", "GAG": "E",
    "TGT": "C", "TGC": "C", "TGG": "W", "CGT": "R", "CGC": "R", "CGA": "R", "CGG": "R", "AGA": "R", "AGG": "R",
    "GGT": "G", "GGC": "G", "GGA": "G", "GGG": "G",
}

# 20-Tone Amino-Acid Vibrational Scale (Hz, ordered by molecular mass/normal-mode frequency proxy)
AA_VIBRATIONAL_HZ: dict[str, float] = {
    "G": 523.25, "A": 493.88, "S": 466.16, "P": 440.00, "V": 415.30,
    "T": 392.00, "C": 369.99, "I": 349.23, "L": 329.63, "N": 311.13,
    "D": 293.66, "Q": 277.18, "K": 261.63, "E": 246.94, "M": 233.08,
    "H": 220.00, "F": 207.65, "R": 196.00, "Y": 185.00, "W": 174.61,
}

# 24 Procedural Cardiac, Interventional & Cardiothoracic OR Devices
CARDIAC_DEVICES: dict[str, dict[str, Any]] = {
    # Track 7: Interventional Cath-Lab, EP & Cardiothoracic OR Tools
    "rotablator":           {"track": 7, "desc": "140k-180k RPM diamond burr turbine with calcified plaque pitch droop"},
    "shockwave_ivl":        {"track": 7, "desc": "1 Hz 10-pulse ~50 atm intravascular lithotripsy acoustic shock train"},
    "balloon_indeflator":   {"track": 7, "desc": "PTCA hydraulic ratchet clicks (2-18 atm) + pressure swell + vacuum deflation"},
    "stent_deploy":         {"track": 7, "desc": "Metallic stent lattice expansion shimmer & high-Q spring pings"},
    "pacemaker_spike":      {"track": 7, "desc": "0.6 ms sharp electronic A/V capture pacing impulse"},
    "icd_shock":            {"track": 7, "desc": "Defibrillator capacitor charge whine (420->3200 Hz) + biphasic shock drop"},
    "rf_ablation":          {"track": 7, "desc": "Radiofrequency catheter thermal sizzle + impedance crackle"},
    "cryo_ablation":        {"track": 7, "desc": "Cryoballoon N2O pressurized cryogenic freeze hiss"},
    "pfa_ablation":         {"track": 7, "desc": "Pulsed Field Ablation high-voltage microsecond harmonic pulse train"},
    "pulse_ox_spo2":        {"track": 7, "desc": "Telemetry SpO2 sine beep pitched directly by oxygen saturation (75-100%)"},
    "sternal_saw":          {"track": 7, "desc": "Median sternotomy reciprocating sternal saw cutting dense bone (OR ~100 dBA)"},
    "oscillating_saw":      {"track": 7, "desc": "Micro-oscillating cardiac surgical saw high-frequency buzz"},
    "bovie_cautery":        {"track": 7, "desc": "Electrocautery (Bovie) cut/coag RF arc buzz + tissue crackle"},
    "surgical_suction":     {"track": 7, "desc": "Cardiothoracic OR cell-saver / suction continuous gurgle & air hiss"},
    "davinci_robot":        {"track": 7, "desc": "da Vinci minimally invasive multi-axis precision micro-servo whirs"},
    "tavr_rapid_pace":      {"track": 7, "desc": "TAVR 180 BPM rapid ventricular pacing burst + valve expansion snap"},
    "mitraclip_mteer":      {"track": 7, "desc": "MitraClip leaflet grasp click quenching roaring holosystolic MR wash"},
    "watchman_laao":        {"track": 7, "desc": "WATCHMAN FLX left atrial appendage occluder unsheathing & tug-test click"},
    "pericardial_rub":      {"track": 7, "desc": "High-frequency triphasic pericardial friction rub (atrial, systolic, diastolic)"},
    # Track 8: Mechanical Circulatory Support, CPB & Prosthetic Valves
    "lvad_heartmate3":      {"track": 8, "desc": "5400 RPM (90 Hz) continuous-flow MagLev hum + 2 s artificial pulse"},
    "impella_pump":         {"track": 8, "desc": "42000 RPM (700 Hz) microaxial ventricular assist turbine drone"},
    "iabp_shuttle":         {"track": 8, "desc": "Pneumatic helium diastolic counterpulsation pump (1:1 / 1:2 / 1:3)"},
    "ecmo_circuit":         {"track": 8, "desc": "VA-ECMO centrifugal pump hum + membrane oxygenator gas sweep"},
    "cpb_heart_lung":       {"track": 8, "desc": "Cardiopulmonary bypass roller/centrifugal pump + oxygenator gas drone"},
    "mechanical_valve":     {"track": 8, "desc": "Crisp bileaflet metallic prosthetic valve double-click (3-4.5 kHz)"},
}


def translate_protein_vibrational_melody(dna_seq: str, mutant_seq: str | None = None) -> dict[str, Any]:
    """
    Translate DNA codons into a 20-tone amino-acid vibrational melody (inspired by
    Buehler's molecular vibration-to-music framework) and compute wild-type vs. mutant dissonance.
    """
    seq = "".join(c for c in dna_seq.upper().replace("U", "T") if c in "ACGT")
    aa_seq = [_CODON_TABLE.get(seq[i : i + 3], "*") for i in range(0, len(seq) - 2, 3)]
    freqs_wt = [AA_VIBRATIONAL_HZ[aa] for aa in aa_seq if aa in AA_VIBRATIONAL_HZ]

    mutations: list[dict[str, Any]] = []
    if mutant_seq:
        mseq = "".join(c for c in mutant_seq.upper().replace("U", "T") if c in "ACGT")
        aa_mut = [_CODON_TABLE.get(mseq[i : i + 3], "*") for i in range(0, len(mseq) - 2, 3)]
        for idx, (a1, a2) in enumerate(zip(aa_seq, aa_mut)):
            if a1 != a2:
                f1, f2 = AA_VIBRATIONAL_HZ.get(a1, 0.0), AA_VIBRATIONAL_HZ.get(a2, 0.0)
                mutations.append({
                    "codon_index": idx,
                    "wild_type": a1,
                    "mutant": a2,
                    "type": "nonsense_truncation" if a2 == "*" else "missense",
                    "wt_hz": f1,
                    "mut_hz": f2,
                    "pitch_shift_semitones": round(12.0 * math.log2(f2 / f1), 2) if (f1 > 0 and f2 > 0) else -24.0,
                })

    return {
        "amino_acid_sequence": "".join(aa_seq),
        "vibrational_hz_sequence": freqs_wt,
        "mutation_count": len(mutations),
        "mutations": mutations,
    }


def encode_genomic_strain_blueprint(preset_or_fasta: str, mutant_fasta: str | None = None) -> dict[str, Any]:
    if preset_or_fasta in GENOMIC_STRAIN_PRESETS:
        meta = GENOMIC_STRAIN_PRESETS[preset_or_fasta]
        seq, label, category = meta["sequence"], meta["gene_or_strain"], meta["category"]
        mut_seq = mutant_fasta or meta.get("mutant_sequence")
        overrides = dict(meta["phenotype_overrides"])
    else:
        lines = [ln.strip() for ln in preset_or_fasta.splitlines() if ln.strip() and not ln.startswith(">")]
        seq = "".join(ch for ch in "".join(lines).upper().replace("U", "T") if ch in "ACGT")
        if len(seq) < 6:
            raise ValueError("Provide a valid preset key or at least 6 A/C/G/T nucleotides.")
        label, category, overrides = "Custom Genomic Sequence", "custom_fasta", {"rhythm": "normal_rsa", "root_midi": 48}
        mut_seq = mutant_fasta

    gc_pct = round(((seq.count("G") + seq.count("C")) / len(seq)) * 100.0, 2)
    counts: dict[int, int] = {i: 0 for i in range(12)}
    for i in range(len(seq) - 1):
        pair = seq[i : i + 2]
        if pair in _DINUC_TO_SEMITONE:
            counts[_DINUC_TO_SEMITONE[pair]] += 1
    top_pcs = sorted([0] + [pc for pc, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if pc != 0][:6])
    codon_mask = [1 if (seq[i : i + 3].count("A") + seq[i : i + 3].count("G")) >= 2 else 0 for i in range(0, len(seq) - 2, 3)]
    protein = translate_protein_vibrational_melody(seq, mut_seq)

    blueprint = {
        "label": label, "category": category, "length_bp": len(seq), "gc_content_pct": gc_pct,
        "spectral_brightness_hz": round(650.0 + (gc_pct / 100.0) * 2800.0, 1),
        "derived_scale_intervals": top_pcs, "codon_rhythm_mask": codon_mask[:16],
        "protein_20tone_model": protein,
        "phenotype_overrides": overrides,
    }
    blueprint["genomic_fingerprint"] = hashlib.sha256(json.dumps(blueprint, sort_keys=True).encode()).hexdigest()[:16]
    return blueprint


def synthesize_device_mono(
    device: str, duration_sec: float = 4.0, sample_rate: int = 44100,
    param_a: float = 1.0, param_b: float = 0.5, seed: int = 42,
) -> np.ndarray:
    if device not in CARDIAC_DEVICES:
        raise ValueError(f"Unknown device '{device}'. Valid ({len(CARDIAC_DEVICES)}): {list(CARDIAC_DEVICES)}")
    n = max(512, int(duration_sec * sample_rate))
    t = np.arange(n, dtype=np.float64) / sample_rate
    rng = np.random.default_rng(seed)

    if device == "rotablator":
        f0 = (param_a if param_a > 1000.0 else 165000.0) / 60.0
        plaque = np.exp(-((t - duration_sec * 0.52) / (duration_sec * 0.16)) ** 2) * np.clip(param_b, 0.0, 1.0)
        ph = 2.0 * math.pi * np.cumsum(f0 * (1.0 - 0.11 * plaque)) / sample_rate
        whine = 0.55 * np.sin(ph) + 0.25 * np.sin(2.0 * ph) + 0.12 * np.sin(3.0 * ph)
        scrape = sosfilt(butter(3, [1400.0, 6500.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        env = np.clip(np.minimum(1.0, t / 0.18) * np.minimum(1.0, (duration_sec - t) / 0.25), 0.0, 1.0)
        sig = (whine + 0.45 * plaque * scrape) * env
    elif device == "shockwave_ivl":
        rate_hz = max(0.5, min(2.0, param_a if param_a <= 3.0 else 1.0))
        sig, p_t, count = np.zeros(n), 0.10, 0
        while p_t < duration_sec - 0.15 and count < 10:
            idx, ln = int(p_t * sample_rate), min(n - int(p_t * sample_rate), int(0.08 * sample_rate))
            lt = np.arange(ln) / sample_rate
            sig[idx : idx + ln] += 0.65 * np.exp(-320.0 * lt) * rng.standard_normal(ln) + 0.45 * np.sin(2.0 * math.pi * (2400.0 + 900.0 * param_b) * lt) * np.exp(-55.0 * lt) + 0.40 * np.sin(2.0 * math.pi * 110.0 * lt) * np.exp(-42.0 * lt)
            p_t += 1.0 / rate_hz; count += 1
    elif device == "balloon_indeflator":
        sig = np.zeros(n)
        for k in range(12):
            idx = int((0.15 + k * (duration_sec * 0.52 / 12.0)) * sample_rate)
            ln = min(n - idx, int(0.015 * sample_rate))
            if ln > 8:
                lt = np.arange(ln) / sample_rate
                sig[idx : idx + ln] += np.sin(2.0 * math.pi * (1600.0 + k * 90.0) * lt) * np.exp(-240.0 * lt) * 0.55
        hiss = sosfilt(butter(2, [900.0, 4200.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        sig += hiss * (0.18 * np.clip(t / (duration_sec * 0.72), 0.0, 1.0) * (t < duration_sec * 0.75) + 0.55 * np.exp(-((t - duration_sec * 0.84) / 0.14) ** 2) * 1.4)
    elif device == "stent_deploy":
        sig = np.zeros(n)
        for k, f_hz in enumerate([2180.0, 2740.0, 3420.0, 4190.0, 5120.0]):
            idx, ln = int((0.12 + k * 0.09) * sample_rate), min(n - int((0.12 + k * 0.09) * sample_rate), int(0.65 * sample_rate))
            if ln > 16:
                lt = np.arange(ln) / sample_rate
                sig[idx : idx + ln] += np.sin(2.0 * math.pi * f_hz * lt) * np.exp(-9.5 * lt) * 0.28
    elif device == "pacemaker_spike":
        sig, rr, p_t = np.zeros(n), 60.0 / max(40.0, min(140.0, param_a if param_a >= 30.0 else 72.0)), 0.10
        while p_t < duration_sec - 0.05:
            idx, ln = int(p_t * sample_rate), min(n - int(p_t * sample_rate), int(0.012 * sample_rate))
            if ln > 4:
                lt = np.arange(ln) / sample_rate
                sig[idx : idx + ln] += np.sin(2.0 * math.pi * 3800.0 * lt) * np.exp(-240.0 * lt) * 0.95
            p_t += rr
    elif device == "icd_shock":
        charge_end = duration_sec * 0.74
        f_sw = 420.0 * (2.0 ** (3.0 * np.clip(t / charge_end, 0.0, 1.0)))
        sig = np.sin(2.0 * math.pi * np.cumsum(f_sw) / sample_rate) * (t < charge_end) * 0.35
        idx = int(duration_sec * 0.80 * sample_rate)
        ln = min(n - idx, int(0.35 * sample_rate))
        if ln > 16:
            lt = np.arange(ln) / sample_rate
            sig[idx : idx + ln] += (np.sin(2.0 * math.pi * 65.0 * lt) * 0.8 + rng.standard_normal(ln) * 0.65) * np.exp(-14.0 * lt)
    elif device == "rf_ablation":
        noise = sosfilt(butter(2, [2200.0, 8500.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        crackles = (rng.random(n) > 0.9985).astype(np.float64) * rng.uniform(-1.0, 1.0, n)
        sig = (0.32 * noise + 0.55 * crackles) * np.sin(math.pi * np.clip(t / duration_sec, 0.0, 1.0))
    elif device == "cryo_ablation":
        hiss = sosfilt(butter(2, [1800.0, 11000.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        sig = (0.55 * hiss + 0.12 * np.sin(2.0 * math.pi * 4200.0 * t)) * (np.sin(math.pi * np.clip(t / duration_sec, 0.0, 1.0)) ** 0.5)
    elif device == "pfa_ablation":
        sig = np.zeros(n)
        for burst in range(4):
            b0 = 0.2 + burst * (duration_sec / 4.5)
            for p in range(6):
                idx, ln = int((b0 + p * 0.022) * sample_rate), min(n - int((b0 + p * 0.022) * sample_rate), int(0.018 * sample_rate))
                if ln > 8:
                    lt = np.arange(ln) / sample_rate
                    sig[idx : idx + ln] += np.sin(2.0 * math.pi * (1400.0 + p * 260.0) * lt) * np.exp(-130.0 * lt) * 0.65
    elif device == "pulse_ox_spo2":
        spo2 = max(75.0, min(100.0, param_a if param_a >= 50.0 else 98.0))
        bpm = max(45.0, min(160.0, param_b if param_b >= 30.0 else 72.0))
        beep_hz, sig, p_t = 662.0 - (100.0 - spo2) * 11.5, np.zeros(n), 0.10
        while p_t < duration_sec - 0.12:
            idx, ln = int(p_t * sample_rate), min(n - int(p_t * sample_rate), int(0.085 * sample_rate))
            lt = np.arange(ln) / sample_rate
            sig[idx : idx + ln] += np.sin(2.0 * math.pi * beep_hz * lt) * np.sin(math.pi * lt / (ln / sample_rate)) * 0.60
            p_t += 60.0 / bpm
    elif device == "sternal_saw":
        # Reciprocating linear jigsaw ~240 Hz fundamental + harsh odd harmonics + bone grit
        load = 1.0 - 0.14 * np.exp(-((t - duration_sec * 0.5) / (duration_sec * 0.25)) ** 2)
        ph = 2.0 * math.pi * np.cumsum(240.0 * load) / sample_rate
        saw = 0.45 * np.sin(ph) + 0.30 * np.sin(3.0 * ph) + 0.18 * np.sin(5.0 * ph)
        grit = sosfilt(butter(2, [900.0, 5200.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        env = np.clip(np.minimum(1.0, t / 0.12) * np.minimum(1.0, (duration_sec - t) / 0.18), 0.0, 1.0)
        sig = (saw + 0.45 * grit) * env
    elif device == "oscillating_saw":
        ph = 2.0 * math.pi * (460.0 + 18.0 * np.sin(2.0 * math.pi * 6.0 * t)) * t
        grit = sosfilt(butter(2, [1600.0, 7200.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        sig = (0.55 * np.sin(ph) + 0.25 * np.sin(2.0 * ph) + 0.30 * grit) * np.sin(math.pi * np.clip(t / duration_sec, 0.0, 1.0)) ** 0.3
    elif device == "bovie_cautery":
        # Classic OR electrocautery 520 Hz square-ish buzz + RF tissue sizzle
        buzz = np.tanh(3.5 * np.sin(2.0 * math.pi * 520.0 * t)) * 0.35
        arc = sosfilt(butter(2, [2400.0, 9500.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n)) * 0.40
        gate = ((t % 0.9) < 0.55).astype(np.float64)
        sig = (buzz + arc) * gate
    elif device == "surgical_suction":
        hiss = sosfilt(butter(2, [450.0, 3800.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        gurgle = 0.55 + 0.45 * np.sin(2.0 * math.pi * (5.2 + 2.1 * np.sin(2.0 * math.pi * 0.7 * t)) * t)
        sig = hiss * gurgle * 0.65
    elif device == "davinci_robot":
        # Hyper-precise multi-axis micro-servo whirs
        sig = np.zeros(n)
        for k, (t0, f_a, f_b) in enumerate([(0.15, 780.0, 1120.0), (0.85, 1340.0, 960.0), (1.65, 920.0, 1480.0)]):
            idx = int(t0 * sample_rate)
            ln = min(n - idx, int(0.55 * sample_rate))
            if ln > 32:
                lt = np.arange(ln) / sample_rate
                f_sw = np.linspace(f_a, f_b, ln)
                sig[idx : idx + ln] += np.sin(2.0 * math.pi * np.cumsum(f_sw) / sample_rate) * np.sin(math.pi * lt / (ln / sample_rate)) * 0.45
    elif device == "tavr_rapid_pace":
        # 180 BPM rapid ventricular pacing burst (3 Hz) + valve deployment snap at 70%
        sig, rr, p_t = np.zeros(n), 60.0 / 180.0, 0.10
        while p_t < duration_sec * 0.85:
            idx, ln = int(p_t * sample_rate), min(n - int(p_t * sample_rate), int(0.04 * sample_rate))
            lt = np.arange(ln) / sample_rate
            sig[idx : idx + ln] += (np.sin(2.0 * math.pi * 3200.0 * lt) * np.exp(-180.0 * lt) + 0.5 * np.sin(2.0 * math.pi * 95.0 * lt) * np.exp(-45.0 * lt))
            p_t += rr
        snap_i = int(duration_sec * 0.70 * sample_rate)
        ln = min(n - snap_i, int(0.25 * sample_rate))
        if ln > 16:
            lt = np.arange(ln) / sample_rate
            sig[snap_i : snap_i + ln] += np.sin(2.0 * math.pi * 2450.0 * lt) * np.exp(-16.0 * lt) * 0.75
    elif device == "mitraclip_mteer":
        # Roaring severe MR holosystolic wash quenched sharply by clip closure at 55%
        mr = sosfilt(butter(2, [450.0, 2800.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        grasp_t = duration_sec * 0.55
        mr_env = np.where(t < grasp_t, 0.85, 0.14 * np.exp(-3.0 * (t - grasp_t)))
        sig = mr * mr_env
        idx, ln = int(grasp_t * sample_rate), min(n - int(grasp_t * sample_rate), int(0.05 * sample_rate))
        if ln > 16:
            lt = np.arange(ln) / sample_rate
            sig[idx : idx + ln] += np.sin(2.0 * math.pi * 3600.0 * lt) * np.exp(-140.0 * lt) * 0.90
    elif device == "watchman_laao":
        # Catheter unsheath slide + metallic nitinol deployment bloom + tug-test click
        slide = sosfilt(butter(2, [800.0, 3200.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n)) * np.exp(-((t - 0.5) / 0.22) ** 2) * 0.45
        sig = slide
        for click_t, f_hz in ((duration_sec * 0.45, 2900.0), (duration_sec * 0.72, 1850.0)):
            idx, ln = int(click_t * sample_rate), min(n - int(click_t * sample_rate), int(0.12 * sample_rate))
            if ln > 16:
                lt = np.arange(ln) / sample_rate
                sig[idx : idx + ln] += np.sin(2.0 * math.pi * f_hz * lt) * np.exp(-45.0 * lt) * 0.70
    elif device == "pericardial_rub":
        # Classic scratchy high-frequency triphasic pericardial friction rub (atrial, systolic, diastolic)
        bpm = max(50.0, min(140.0, param_a if param_a >= 30.0 else 84.0))
        rr, sig, b_t = 60.0 / bpm, np.zeros(n), 0.18
        scratch = sosfilt(butter(3, [1200.0, 5800.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        while b_t < duration_sec - 0.35:
            for offset, dur_r, gain in ((0.0, 0.06, 0.65), (rr * 0.24, 0.09, 0.95), (rr * 0.62, 0.08, 0.78)):
                idx, ln = int((b_t + offset) * sample_rate), min(n - int((b_t + offset) * sample_rate), int(dur_r * sample_rate))
                if ln > 16:
                    win = np.sin(math.pi * np.linspace(0.0, 1.0, ln))
                    sig[idx : idx + ln] += scratch[idx : idx + ln] * win * gain
            b_t += rr
    elif device == "lvad_heartmate3":
        f0 = (param_a if param_a > 1000.0 else 5400.0) / 60.0
        art = 1.0 - 0.07 * np.exp(-((t % 2.0 - 1.0) / 0.11) ** 2)
        ph = 2.0 * math.pi * np.cumsum(f0 * art) / sample_rate
        sig = (0.55 * np.sin(ph) + 0.25 * np.sin(2.0 * ph) + 0.10 * np.sin(3.0 * ph)) * 0.70
    elif device == "impella_pump":
        f0 = (param_a if param_a > 5000.0 else 42000.0) / 60.0
        ph = 2.0 * math.pi * f0 * t
        sig = (0.48 * np.sin(ph) + 0.22 * np.sin(2.0 * ph) + 0.08 * rng.standard_normal(n)) * 0.55
    elif device == "iabp_shuttle":
        bpm = max(45.0, min(140.0, param_a if param_a >= 30.0 else 76.0))
        ratio = int(max(1, min(3, round(param_b if param_b >= 1.0 else 2.0))))
        rr, sig = 60.0 / bpm, np.zeros(n)
        noise = sosfilt(butter(2, [180.0, 1200.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        b_idx, b_t = 0, 0.25
        while b_t < duration_sec - 0.30:
            if b_idx % ratio == 0:
                inf_i, ln = int((b_t + rr * 0.32) * sample_rate), min(n - int((b_t + rr * 0.32) * sample_rate), int(0.18 * sample_rate))
                if ln > 16:
                    lt = np.arange(ln) / sample_rate
                    sig[inf_i : inf_i + ln] += (noise[inf_i : inf_i + ln] * 1.4 + np.sin(2.0 * math.pi * 92.0 * lt) * 0.5) * np.exp(-16.0 * lt)
            b_t += rr; b_idx += 1
    elif device == "ecmo_circuit":
        gas = sosfilt(butter(2, [350.0, 2600.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        sig = 0.42 * np.sin(2.0 * math.pi * 62.0 * t) + 0.18 * np.sin(2.0 * math.pi * 124.0 * t) + 0.24 * gas
    elif device == "cpb_heart_lung":
        # Continuous roller/centrifugal CPB hum + oxygenator sweep + gentle hypothermia filter drift
        sweep = sosfilt(butter(2, [280.0, 1800.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
        roller = 0.45 * np.sin(2.0 * math.pi * 54.0 * t) + 0.25 * np.sin(2.0 * math.pi * 108.0 * t) + 0.12 * np.sin(2.0 * math.pi * 162.0 * t)
        sig = (roller + 0.28 * sweep) * (0.85 + 0.15 * np.sin(2.0 * math.pi * 0.25 * t))
    else:  # mechanical_valve
        bpm = max(45.0, min(140.0, param_a if param_a >= 30.0 else 72.0))
        rr, sig, b_t = 60.0 / bpm, np.zeros(n), 0.20
        while b_t < duration_sec - 0.35:
            for offset, f_hz, gain in ((0.0, 3150.0, 0.85), (rr * 0.34, 4420.0, 0.72)):
                idx, ln = int((b_t + offset) * sample_rate), min(n - int((b_t + offset) * sample_rate), int(0.032 * sample_rate))
                if ln > 8:
                    lt = np.arange(ln) / sample_rate
                    sig[idx : idx + ln] += (np.sin(2.0 * math.pi * f_hz * lt) + 0.5 * np.sin(2.0 * math.pi * f_hz * 1.41 * lt)) * np.exp(-150.0 * lt) * gain
            b_t += rr

    cleaned = sosfilt(butter(2, 20.0, btype="highpass", fs=sample_rate, output="sos"), sig)
    peak = float(np.max(np.abs(cleaned)))
    if peak > 1e-6:
        cleaned = cleaned * (0.891 / peak)
    return cleaned


def save_device_wav(
    device: str, out_path: Path, duration_sec: float = 4.0,
    sample_rate: int = 44100, param_a: float = 1.0, param_b: float = 0.5,
) -> dict[str, Any]:
    mono = synthesize_device_mono(device, duration_sec=duration_sec, sample_rate=sample_rate, param_a=param_a, param_b=param_b)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    interleaved = np.empty(len(mono) * 2, dtype=np.int16)
    pcm = np.clip(mono * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[0::2] = pcm; interleaved[1::2] = pcm
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sample_rate); wf.writeframes(interleaved.tobytes())
    return {
        "device": device, "track": CARDIAC_DEVICES[device]["track"], "path": str(out_path),
        "peak": round(float(np.max(np.abs(mono))), 4),
        "dc_offset": round(float(abs(np.mean(mono))), 6),
        "rms": round(float(np.sqrt(np.mean(mono ** 2))), 4),
    }


def generate_holter_circadian_symphony(
    genomic_preset: str = "MYH7_HCM",
    compressed_duration_sec: float = 180.0,
    include_cath_intervention: bool = True,
) -> dict[str, Any]:
    blueprint = encode_genomic_strain_blueprint(genomic_preset)
    mov_dur = round(compressed_duration_sec / 6.0, 2)
    movements = [
        {"movement": 1, "holter_hours": "00:00-04:00 (Deep Sleep)", "duration_s": mov_dur, "rhythm": "normal_rsa", "bpm": 54.0, "rmssd_ms": 78.0, "reynolds": 1300.0, "devices": ["pulse_ox_spo2"]},
        {"movement": 2, "holter_hours": "04:00-08:00 (REM & Cortisol Awakening)", "duration_s": mov_dur, "rhythm": "wenckebach_4_3", "bpm": 66.0, "rmssd_ms": 62.0, "reynolds": 1500.0, "devices": ["pacemaker_spike"]},
        {"movement": 3, "holter_hours": "08:00-12:00 (Morning Commute / Exertion)", "duration_s": mov_dur, "rhythm": blueprint["phenotype_overrides"].get("rhythm", "ventricular_bigeminy"), "bpm": 96.0, "rmssd_ms": 28.0, "reynolds": 2850.0, "devices": ["mechanical_valve"]},
        {"movement": 4, "holter_hours": "12:00-16:00 (Paroxysmal / Cath-Lab Climax)", "duration_s": mov_dur, "rhythm": "atrial_fibrillation", "bpm": 114.0, "rmssd_ms": 22.0, "reynolds": 3750.0, "devices": ["rotablator", "shockwave_ivl", "balloon_indeflator", "stent_deploy"] if include_cath_intervention else ["pulse_ox_spo2"]},
        {"movement": 5, "holter_hours": "16:00-20:00 (Post-Intervention Support)", "duration_s": mov_dur, "rhythm": "atrial_flutter_3_1", "bpm": 84.0, "rmssd_ms": 40.0, "reynolds": 1950.0, "devices": ["iabp_shuttle", "lvad_heartmate3"] if include_cath_intervention else ["pacemaker_spike"]},
        {"movement": 6, "holter_hours": "20:00-24:00 (Evening Vagal Recovery)", "duration_s": mov_dur, "rhythm": "normal_rsa", "bpm": 60.0, "rmssd_ms": 72.0, "reynolds": 1380.0, "devices": ["pulse_ox_spo2"]},
    ]
    return {
        "schema_version": "4.0-genomic-holter-devices",
        "genomic_blueprint": blueprint,
        "compressed_duration_sec": compressed_duration_sec,
        "time_compression_ratio": round((24.0 * 3600.0) / compressed_duration_sec, 1),
        "movements": movements,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="CardioSynth v4.0: Genomics (20-Tone Protein), 25 Devices & 24h Holter CLI")
    p.add_argument("--genome", default="KCNQ1_LQT1")
    p.add_argument("--device", choices=list(CARDIAC_DEVICES), default=None)
    p.add_argument("--out-wav", type=Path, default=Path("device_cue.wav"))
    p.add_argument("--holter-symphony", action="store_true")
    a = p.parse_args()
    if a.device:
        print(json.dumps(save_device_wav(a.device, a.out_wav), indent=2))
    elif a.holter_symphony:
        print(json.dumps(generate_holter_circadian_symphony(a.genome), indent=2))
    else:
        print(json.dumps(encode_genomic_strain_blueprint(a.genome), indent=2))
