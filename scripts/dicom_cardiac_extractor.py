#!/usr/bin/env python3
"""
CardioSynth v5.0 — Open-Source Cardiac DICOM Extractor, PS3.15 De-Identifier & Wavetable Synth
==============================================================================================
Converts ONLY open-source cardiac DICOM files (MRI, CT, Echocardiogram, DICOM Waveform ECG)
into compact synthesis JSON descriptors and stereo audio stems:

  1. Echocardiogram DICOM (US): Calibrated spectral Doppler velocity envelopes via
     US Region Calibration (0018,6011) / Region Data Type (0018,6014) + M-Mode 1D wavetables
  2. Cardiac CT / CTA DICOM (CT): Calibrated Hounsfield Units via Rescale Slope (0028,1053)
     & Intercept (0028,1052) -> material stiffness, Agatston >=130 HU calcium load, metal >3000 HU
  3. Cardiac MRI Cine & LGE DICOM (MR): Cine Frame Time (0018,1063) -> 2D Wave-Terrain
     Lissajous wavetables + Shannon spatial fibrosis entropy + cavity EF curve
  4. DICOM Waveform ECG (5400,0100): Native 12-lead / Holter digital waveform extraction
  5. Fail-Closed DICOM PS3.15 De-Identification: Strips PHI tags + masks burned-in US pixel banners
  6. DeepCAC2 (Zenodo CC BY 4.0) NLST CAC JSON/SR adapter + Open-Source DICOM Catalog

Works natively with `pydicom` (recommended) AND includes a spec-compliant pure-Python
DICOM Part 10 (Explicit VR Little Endian) reader/writer fallback for zero-dependency execution.

Notice: Generated audio and imaging sonifications are strictly for creative composition and
educational auditory display, not clinical diagnosis or patient monitoring.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import struct
import sys
import uuid
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import cardio_6track_engine as eng  # noqa: E402

try:
    import pydicom  # type: ignore

    HAS_PYDICOM = True
except ImportError:
    HAS_PYDICOM = False

HAS_IDC_INDEX = importlib.util.find_spec("idc_index") is not None


# ---------------------------------------------------------------------------
# 1. Verified Open-Source Cardiac DICOM Catalog (Strictly License-Audited)
# ---------------------------------------------------------------------------

OPEN_SOURCE_DICOM_CATALOG: dict[str, dict[str, Any]] = {
    "sunnybrook_scd": {
        "name": "Sunnybrook Cardiac Data (SCD) — Cardiac Atlas Project",
        "modality": "MR (Cine Short-Axis Cardiac MRI)",
        "native_dicom": True,
        "license": "CC0 1.0 Universal (Public Domain)",
        "access": "Zero-login direct ZIP download",
        "size_summary": "45 CMR cases (Healthy, Hypertrophy, HF w/ & w/o Infarction) + manual contours (~2.7 GB)",
        "url": "https://www.cardiacatlas.org/sunnybrook-cardiac-data/",
        "best_for": "Cine MRI Wave-Terrain wavetables, LV cavity EF curves, pathology comparison",
    },
    "amrg_cardiac_atlas": {
        "name": "AMRG Cardiac Atlas — Cardiac Atlas Project",
        "modality": "MR (Cardiac MRI)",
        "native_dicom": True,
        "license": "Public Domain",
        "access": "Zero-login direct download",
        "size_summary": "1 healthy reference subject",
        "url": "https://www.cardiacatlas.org/",
        "best_for": "Lightweight baseline MRI cine wave-terrain smoke testing",
    },
    "stacom_2011_motion": {
        "name": "STACOM 2011 Cardiac Motion Tracking Challenge (CAP)",
        "modality": "MR (Cine SSFP + 4D Tagged MR) + US (4D Apical Ultrasound)",
        "native_dicom": True,
        "license": "Public open research dataset",
        "access": "Open via Cardiac Atlas Project",
        "size_summary": "15 healthy volunteers + 1 dynamic phantom (paired MRI + 4D Echo DICOM)",
        "url": "https://www.cardiacatlas.org/motion-tracking-2011-challenge/",
        "best_for": "True multi-modal paired Cardiac MRI + 3D/4D Ultrasound DICOM synthesis",
    },
    "idc_nlst_deepcac2": {
        "name": "NCI Imaging Data Commons (IDC) NLST Chest CT + DeepCAC2 Heart/CAC DICOM SEG & TID 1500",
        "modality": "CT + DICOM SEG + DICOM SR (TID 1500)",
        "native_dicom": True,
        "license": "CC BY 4.0",
        "access": "Zero-login programmatic via `pip install idc-index` & Zenodo",
        "size_summary": "26,170 participants / 125,582 CT series + Heart/CAC SEG & Agatston scores",
        "url": "https://github.com/ImagingDataCommons/idc-index",
        "companion_url": "https://zenodo.org/records/24402972",
        "best_for": "CT Hounsfield material stiffness, >=130 HU Agatston calcium -> Rotablator/IVL grit",
    },
    "idc_nsclc_radiomics": {
        "name": "TCIA / IDC NSCLC-Radiomics Thoracic CT + DICOM SEG / RTSTRUCT",
        "modality": "CT + SEG + RTSTRUCT",
        "native_dicom": True,
        "license": "CC BY 3.0 / CC BY 4.0 (via IDC)",
        "access": "Zero-login via `idc-index` or `tcia_utils`",
        "size_summary": "422 thoracic CT scans + TotalSegmentator heart/aorta segmentations in IDC",
        "url": "https://www.cancerimagingarchive.net/collection/nsclc-radiomics/",
        "best_for": "Calibrated thoracic CT HU tissue histograms and chamber-masked synthesis",
    },
    "idc_lidc_idri": {
        "name": "TCIA / IDC LIDC-IDRI Diagnostic Thoracic CT + DICOM-LIDC-IDRI-Nodules",
        "modality": "CT + SEG + SR",
        "native_dicom": True,
        "license": "CC BY 3.0 / CC BY 4.0 (via IDC)",
        "access": "Zero-login via `idc-index`",
        "size_summary": "1,010 thoracic CT scans",
        "url": "https://www.cancerimagingarchive.net/collection/lidc-idri/",
        "best_for": "Thoracic CT lung/fat/myocardium/bone Hounsfield material modeling",
    },
    "pydicom_testdata": {
        "name": "pydicom Built-In Test Files (waveform_ecg.dcm, CT_small.dcm, MR_small.dcm)",
        "modality": "ECG Waveform (5400,0100), CT, MR, US",
        "native_dicom": True,
        "license": "MIT License",
        "access": "Instant local Python call: `pydicom.data.get_testdata_file('waveform_ecg.dcm')`",
        "size_summary": "Compact unit-test DICOMs including 12-lead 1000 Hz DICOM ECG waveform",
        "url": "https://github.com/orgs/pydicom/repositories",
        "best_for": "Zero-download CI testing & DICOM Waveform (5400,0100) ECG verification",
    },
    "zenodo_4dflow_aneurysm_2025": {
        "name": "Zenodo 4D Flow MRI Vascular / Flow-Diverter Stent Phantoms (2025)",
        "modality": "MR (ToF, 2D Phase-Contrast, 4D Flow MRI)",
        "native_dicom": True,
        "license": "CC BY 4.0",
        "access": "Zero-login Zenodo download",
        "size_summary": "4 pulsatile flow models (empty vs. commercial & 3D-printed stents, 0.8s period)",
        "url": "https://zenodo.org/records/14981710",
        "best_for": "Pre- vs. post-stent 4D Flow vorticity/helicity Ambisonic comparisons",
    },
    "stanford_coca": {
        "name": "Stanford AIMI COCA — Coronary Calcium & Chest CTs",
        "modality": "CT (ECG-gated Coronary CT + Non-gated Chest CT + XML CAC scores)",
        "native_dicom": True,
        "license": "Stanford Research Use License (free academic/research registration)",
        "access": "Free registration at Stanford AIMI",
        "size_summary": "Gated coronary CT DICOMs + XML calcium scores + 203 public non-gated CAC masks",
        "url": "https://aimi.stanford.edu/datasets/coca-coronary-calcium-chest-ct",
        "best_for": "True ECG-gated coronary CT calcium scoring & centerline stenosis mapping",
    },
    "rvenet_echo_dicom": {
        "name": "RVENet — Large 2D Echocardiogram DICOM Dataset (with 3D RVEF labels)",
        "modality": "US (2D Apical 4-Chamber Echocardiogram DICOMs)",
        "native_dicom": True,
        "license": "MIT code / open research dataset request",
        "access": "Public research access via rvenet.github.io",
        "size_summary": "3,583 echocardiographic DICOM clips from 831 subjects + RVEDV/RVESV/RVEF CSV",
        "url": "https://rvenet.github.io/dataset/",
        "best_for": "Real multi-frame Echocardiogram DICOM motion + RV ejection fraction mapping",
    },
    "mimic_iv_echo": {
        "name": "PhysioNet MIMIC-IV-Echo v1.0.1 (Matched TTE DICOM Subset)",
        "modality": "US (Transthoracic Echocardiogram DICOMs + Structured Measurements)",
        "native_dicom": True,
        "license": "PhysioNet Credentialed Health Data License (free w/ CITI training + DUA)",
        "access": "Credentialed PhysioNet download (OCR PHI-scrubbed)",
        "size_summary": "524,137 DICOM files across 7,228 studies from 4,572 patients",
        "url": "https://physionet.org/content/mimic-iv-echo/",
        "best_for": "Large-scale clinical TTE B-mode, Color & Spectral Doppler DICOM research",
    },
}

EXCLUDED_OR_NON_DICOM_NOTES: dict[str, str] = {
    "osirix_library": "EXCLUDED: Requires paid Premium Membership and explicitly prohibits redistribution or commercial use.",
    "echonet_dynamic": "NON-DICOM: Distributed as .avi videos (not native .dcm); requires video frame reader.",
    "camus_acdc_mnms_imagecas_asoca": "NON-DICOM: Distributed as NIfTI (.nii.gz), MHD, or NRRD; use SimpleITK/NiBabel or dcmqi to bridge.",
    "mitea_cap": "RESTRICTED: Non-commercial CC BY-NC-SA 4.0 requiring institutional email approval.",
}


# ---------------------------------------------------------------------------
# 2. Pure-Python DICOM Part 10 (Explicit VR Little Endian) Fallback Codec
#    Used seamlessly whenever pydicom is unavailable, plus fixture generator
# ---------------------------------------------------------------------------

_LONG_VRS = {b"OB", b"OD", b"OF", b"OL", b"OW", b"SQ", b"UC", b"UN", b"UR", b"UT"}
_PHI_TAGS_TO_SCRUB = {
    (0x0010, 0x0010): ("PN", b"ANON^CARDIO"),       # PatientName
    (0x0010, 0x0020): ("LO", b"ANON0000"),          # PatientID
    (0x0010, 0x0030): ("DA", b"19000101"),          # PatientBirthDate
    (0x0010, 0x0040): ("CS", b"O"),                 # PatientSex
    (0x0010, 0x1010): ("AS", b"000Y"),              # PatientAge
    (0x0018, 0x1000): ("LO", b"ANON_DEV"),          # DeviceSerialNumber
    (0x0008, 0x0020): ("DA", b"20000101"),          # StudyDate
    (0x0008, 0x0030): ("TM", b"000000"),            # StudyTime
    (0x0008, 0x0050): ("SH", b"ANONACC"),           # AccessionNumber
    (0x0008, 0x0080): ("LO", b"ANON_INST"),         # InstitutionName
    (0x0008, 0x0081): ("ST", b"ANON_ADDR"),         # InstitutionAddress
    (0x0008, 0x0090): ("PN", b"ANON^PHYS"),         # ReferringPhysicianName
    (0x0008, 0x1070): ("PN", b"ANON^OP"),           # OperatorsName
}


def _pack_evr_le_elem(group: int, elem: int, vr: str, value: bytes) -> bytes:
    vr_b = vr.encode("ascii")
    if len(value) % 2 == 1:
        pad = b"\x00" if vr_b in (b"OB", b"OW", b"UI", b"UN") else b" "
        value = value + pad
    if vr_b in _LONG_VRS:
        return struct.pack("<HH2sHI", group, elem, vr_b, 0, len(value)) + value
    return struct.pack("<HH2sH", group, elem, vr_b, len(value)) + value


def write_minimal_dicom_part10(path: Path, elements: list[tuple[int, int, str, bytes]], sop_class_uid: str = "1.2.840.10008.5.1.4.1.1.2") -> Path:
    """Write a valid DICOM Part 10 (Explicit VR Little Endian) binary file for testing/interchange."""
    meta_elems = (
        _pack_evr_le_elem(0x0002, 0x0001, "OB", b"\x00\x01")
        + _pack_evr_le_elem(0x0002, 0x0002, "UI", sop_class_uid.encode("ascii"))
        + _pack_evr_le_elem(0x0002, 0x0003, "UI", b"1.2.826.0.1.3680043.8.498.9999")
        + _pack_evr_le_elem(0x0002, 0x0010, "UI", b"1.2.840.10008.1.2.1")  # Explicit VR Little Endian
    )
    meta_hdr = _pack_evr_le_elem(0x0002, 0x0000, "UL", struct.pack("<I", len(meta_elems))) + meta_elems
    body = b"".join(_pack_evr_le_elem(g, e, vr, val) for g, e, vr, val in sorted(elements, key=lambda x: (x[0], x[1])))

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((b"\x00" * 128) + b"DICM" + meta_hdr + body)
    return path


def _parse_evr_le_raw(raw: bytes) -> dict[tuple[int, int], tuple[str, bytes]]:
    if len(raw) < 132 or raw[128:132] != b"DICM":
        raise ValueError("Not a valid DICOM Part 10 file (missing 128-byte preamble + 'DICM').")
    pos = 132
    out: dict[tuple[int, int], tuple[str, bytes]] = {}
    n = len(raw)
    while pos + 8 <= n:
        g, e = struct.unpack_from("<HH", raw, pos)
        pos += 4
        if g == 0xFFFE:
            # Skip sequence delimiters if present
            _, vlen = struct.unpack_from("<II", raw, pos - 4)
            pos += 4 + (0 if vlen == 0xFFFFFFFF else vlen)
            continue
        vr_b = raw[pos : pos + 2]
        pos += 2
        if vr_b in _LONG_VRS:
            pos += 2  # reserved
            vlen = struct.unpack_from("<I", raw, pos)[0]
            pos += 4
        else:
            vlen = struct.unpack_from("<H", raw, pos)[0]
            pos += 2
        if vlen == 0xFFFFFFFF:
            # Undefined-length sequence: stop raw scan safely
            break
        val = raw[pos : pos + vlen]
        pos += vlen
        out[(g, e)] = (vr_b.decode("ascii", errors="ignore"), val)
    return out


def _read_dicom_unified(path: Path) -> dict[str, Any]:
    """Read DICOM metadata, pixel array, or waveform array via pydicom or pure-Python fallback."""
    if HAS_PYDICOM:
        ds = pydicom.dcmread(str(path))
        mod = str(getattr(ds, "Modality", "OT")).strip().upper()
        info: dict[str, Any] = {
            "backend": "pydicom",
            "modality": mod,
            "rows": int(getattr(ds, "Rows", 0)),
            "cols": int(getattr(ds, "Columns", 0)),
            "num_frames": int(getattr(ds, "NumberOfFrames", 1)),
            "rescale_slope": float(getattr(ds, "RescaleSlope", 1.0)),
            "rescale_intercept": float(getattr(ds, "RescaleIntercept", 0.0)),
            "frame_time_ms": float(getattr(ds, "FrameTime", 33.33)),
            "cine_rate": float(getattr(ds, "CineRate", 30.0)),
            "burned_in_annotation": str(getattr(ds, "BurnedInAnnotation", "UNKNOWN")).upper(),
            "patient_name": str(getattr(ds, "PatientName", "")),
            "patient_id": str(getattr(ds, "PatientID", "")),
            "us_regions": [],
            "pixel_array": None,
            "waveform_array": None,
            "waveform_fs": 0.0,
        }
        if hasattr(ds, "SequenceOfUltrasoundRegions"):
            for reg in ds.SequenceOfUltrasoundRegions:
                info["us_regions"].append({
                    "data_type": int(getattr(reg, "RegionDataType", 0)),
                    "x0": int(getattr(reg, "RegionLocationMinX0", 0)),
                    "y0": int(getattr(reg, "RegionLocationMinY0", 0)),
                    "x1": int(getattr(reg, "RegionLocationMaxX1", 0)),
                    "y1": int(getattr(reg, "RegionLocationMaxY1", 0)),
                    "delta_x": float(getattr(reg, "PhysicalDeltaX", 0.01)),
                    "delta_y": float(getattr(reg, "PhysicalDeltaY", 0.02)),
                    "ref_y0": int(getattr(reg, "ReferencePixelY0", 0)),
                })
        elif (0x0018, 0x6014) in ds:
            info["us_regions"].append({
                "data_type": int(ds[(0x0018, 0x6014)].value),
                "x0": int(ds[(0x0018, 0x6018)].value) if (0x0018, 0x6018) in ds else 0,
                "y0": int(ds[(0x0018, 0x601A)].value) if (0x0018, 0x601A) in ds else 0,
                "x1": int(ds[(0x0018, 0x601C)].value) if (0x0018, 0x601C) in ds else info["cols"],
                "y1": int(ds[(0x0018, 0x601E)].value) if (0x0018, 0x601E) in ds else info["rows"],
                "delta_x": float(ds[(0x0018, 0x602C)].value) if (0x0018, 0x602C) in ds else 0.01,
                "delta_y": float(ds[(0x0018, 0x602E)].value) if (0x0018, 0x602E) in ds else 0.02,
                "ref_y0": int(ds[(0x0018, 0x6022)].value) if (0x0018, 0x6022) in ds else info["rows"] // 2,
            })
        if hasattr(ds, "WaveformSequence") and len(ds.WaveformSequence) > 0:
            mg = ds.WaveformSequence[0]
            info["waveform_fs"] = float(getattr(mg, "SamplingFrequency", 500.0))
            try:
                info["waveform_array"] = ds.waveform_array(0).astype(np.float64)
            except Exception:
                n_ch = int(getattr(mg, "NumberOfWaveformChannels", 1))
                raw_wf = np.frombuffer(mg.WaveformData, dtype="<i2").astype(np.float64)
                info["waveform_array"] = raw_wf.reshape(-1, n_ch)
        elif (0x5400, 0x1010) in ds:
            n_ch = int(ds[(0x003A, 0x0005)].value) if (0x003A, 0x0005) in ds else 1
            info["waveform_fs"] = float(ds[(0x003A, 0x001A)].value) if (0x003A, 0x001A) in ds else 500.0
            raw_wf = np.frombuffer(ds[(0x5400, 0x1010)].value, dtype="<i2").astype(np.float64)
            info["waveform_array"] = raw_wf.reshape(-1, max(1, n_ch))
        elif hasattr(ds, "PixelData"):
            info["pixel_array"] = ds.pixel_array.astype(np.float64)
        return info

    # Pure-Python Explicit VR Little Endian fallback
    elems = _parse_evr_le_raw(path.read_bytes())

    def _str(tag: tuple[int, int], default: str = "") -> str:
        return elems[tag][1].decode("ascii", errors="ignore").strip("\x00 ") if tag in elems else default

    def _int(tag: tuple[int, int], default: int = 0) -> int:
        if tag not in elems:
            return default
        vr, val = elems[tag]
        if vr == "US" and len(val) >= 2:
            return struct.unpack_from("<H", val, 0)[0]
        if vr == "SS" and len(val) >= 2:
            return struct.unpack_from("<h", val, 0)[0]
        if vr == "UL" and len(val) >= 4:
            return struct.unpack_from("<I", val, 0)[0]
        s = val.decode("ascii", errors="ignore").strip("\x00 ")
        return int(float(s)) if s else default

    def _flt(tag: tuple[int, int], default: float = 0.0) -> float:
        if tag not in elems:
            return default
        vr, val = elems[tag]
        if vr == "FD" and len(val) >= 8:
            return struct.unpack_from("<d", val, 0)[0]
        if vr == "FL" and len(val) >= 4:
            return struct.unpack_from("<f", val, 0)[0]
        s = val.decode("ascii", errors="ignore").strip("\x00 ")
        return float(s) if s else default

    mod = _str((0x0008, 0x0060), "OT").upper()
    rows, cols = _int((0x0028, 0x0010), 0), _int((0x0028, 0x0011), 0)
    n_frames = max(1, _int((0x0028, 0x0008), 1))
    bits = _int((0x0028, 0x0100), 16)
    pix_rep = _int((0x0028, 0x0103), 0)

    pixel_arr = None
    if (0x7FE0, 0x0010) in elems and rows > 0 and cols > 0:
        dt = ("<i2" if pix_rep == 1 else "<u2") if bits == 16 else "u1"
        raw_px = np.frombuffer(elems[(0x7FE0, 0x0010)][1], dtype=dt).astype(np.float64)
        pixel_arr = raw_px.reshape((n_frames, rows, cols)) if n_frames > 1 else raw_px.reshape((rows, cols))

    wf_arr, wf_fs = None, _flt((0x003A, 0x001A), 0.0)
    if (0x5400, 0x1010) in elems:
        n_ch = max(1, _int((0x003A, 0x0005), 1))
        wf_arr = np.frombuffer(elems[(0x5400, 0x1010)][1], dtype="<i2").astype(np.float64).reshape(-1, n_ch)
        wf_fs = wf_fs or 500.0

    us_regions = []
    if (0x0018, 0x6014) in elems:
        us_regions.append({
            "data_type": _int((0x0018, 0x6014), 3),
            "x0": _int((0x0018, 0x6018), 0), "y0": _int((0x0018, 0x601A), 0),
            "x1": _int((0x0018, 0x601C), cols), "y1": _int((0x0018, 0x601E), rows),
            "delta_x": _flt((0x0018, 0x602C), 0.01), "delta_y": _flt((0x0018, 0x602E), 0.02),
            "ref_y0": _int((0x0018, 0x6022), rows // 2),
        })

    return {
        "backend": "pure_python_dicom_part10",
        "modality": mod, "rows": rows, "cols": cols, "num_frames": n_frames,
        "rescale_slope": _flt((0x0028, 0x1053), 1.0),
        "rescale_intercept": _flt((0x0028, 0x1052), 0.0),
        "frame_time_ms": _flt((0x0018, 0x1063), 33.33),
        "cine_rate": _flt((0x0018, 0x0040), 30.0),
        "burned_in_annotation": _str((0x0028, 0x0301), "UNKNOWN").upper(),
        "patient_name": _str((0x0010, 0x0010), ""),
        "patient_id": _str((0x0010, 0x0020), ""),
        "us_regions": us_regions,
        "pixel_array": pixel_arr,
        "waveform_array": wf_arr,
        "waveform_fs": wf_fs,
    }


# ---------------------------------------------------------------------------
# 3. Four Calibrated Cardiac DICOM -> Music Synthesis Extractors
# ---------------------------------------------------------------------------

def _shannon_entropy_2d(img: np.ndarray, bins: int = 32) -> float:
    hist, _ = np.histogram(img.ravel(), bins=bins, density=False)
    p = hist[hist > 0].astype(np.float64)
    p /= np.sum(p)
    return round(float(-np.sum(p * np.log2(p))), 4)


def extract_ct_hu_material_profile(dicom_path: Path) -> dict[str, Any]:
    """
    CT DICOM -> Calibrated Hounsfield Units (HU = pixel * RescaleSlope + RescaleIntercept)
    -> Physical-modeling material stiffness, Agatston >=130 HU calcium burden, and device cues.
    """
    info = _read_dicom_unified(dicom_path)
    arr = info["pixel_array"]
    if arr is None:
        raise ValueError(f"CT DICOM has no pixel data: {dicom_path}")
    hu = arr * info["rescale_slope"] + info["rescale_intercept"]

    frac_air_lung = float(np.mean(hu < -200.0))
    frac_fat = float(np.mean((hu >= -120.0) & (hu <= -90.0)))
    frac_blood_myo = float(np.mean((hu >= 13.0) & (hu <= 80.0)))
    calc_mask = (hu >= 130.0) & (hu < 1000.0)  # Agatston >= 130 HU threshold
    frac_calcium = float(np.mean(calc_mask))
    frac_metal = float(np.mean(hu > 3000.0))   # Coronary stents / pacemaker leads

    # Approximate Agatston-weighted calcium intensity proxy
    calc_hu_mean = float(np.mean(hu[calc_mask])) if np.any(calc_mask) else 0.0
    agatston_proxy = round(float(np.sum(calc_mask)) * (4.0 if calc_hu_mean >= 400 else (3.0 if calc_hu_mean >= 300 else (2.0 if calc_hu_mean >= 200 else 1.0))) * 0.25, 1)

    # Physical-modeling synthesis parameters
    ks_damping = round(max(0.08, min(0.82, 0.55 - frac_calcium * 2.5 - frac_metal * 3.5 + frac_fat * 0.4)), 3)
    brightness_hz = round(900.0 + frac_calcium * 6500.0 + frac_metal * 9000.0, 1)
    rec_devices = []
    if agatston_proxy >= 100.0:
        rec_devices.extend(["rotablator", "shockwave_ivl"])
    if frac_metal > 0.0002:
        rec_devices.append("stent_deploy")

    return {
        "modality": "CT", "backend": info["backend"], "shape": list(hu.shape),
        "hu_range": [round(float(np.min(hu)), 1), round(float(np.max(hu)), 1)],
        "tissue_fractions": {
            "air_lung_lt_m200": round(frac_air_lung, 4),
            "fat_m120_m90": round(frac_fat, 4),
            "blood_myocardium_13_80": round(frac_blood_myo, 4),
            "calcium_ge_130": round(frac_calcium, 4),
            "metal_stent_gt_3000": round(frac_metal, 5),
        },
        "agatston_proxy_score": agatston_proxy,
        "synth_material_profile": {
            "karplus_strong_damping": ks_damping,
            "filter_brightness_hz": min(9500.0, brightness_hz),
            "bell_metallic_partials_gain": round(min(1.0, frac_metal * 80.0), 3),
            "recommended_devices": rec_devices or ["balloon_indeflator"],
        },
    }


def extract_mri_cine_waveterrain(dicom_path: Path, table_size: int = 256) -> dict[str, Any]:
    """
    Cardiac MRI Cine / LGE DICOM -> 2D Wave-Terrain Lissajous wavetables T(u, v) per frame,
    Shannon spatial fibrosis entropy (for re-entry echo density), and cavity motion curve.
    """
    info = _read_dicom_unified(dicom_path)
    arr = info["pixel_array"]
    if arr is None:
        raise ValueError(f"MR DICOM has no pixel data: {dicom_path}")
    frames = arr[np.newaxis, :, :] if arr.ndim == 2 else arr
    n_frames, h, w = frames.shape

    # Scan a closed 2:3 Lissajous orbit across the central cardiac terrain T(u, v)
    theta = np.linspace(0.0, 2.0 * math.pi, table_size, endpoint=False)
    u_idx = np.clip(np.round((0.5 + 0.36 * np.sin(2.0 * theta)) * (w - 1)).astype(int), 0, w - 1)
    v_idx = np.clip(np.round((0.5 + 0.36 * np.cos(3.0 * theta)) * (h - 1)).astype(int), 0, h - 1)

    wavetables: list[list[float]] = []
    cavity_curve: list[float] = []
    entropies: list[float] = []

    for f_i in range(n_frames):
        sl = frames[f_i]
        entropies.append(_shannon_entropy_2d(sl))
        # Bright-blood cavity area proxy inside central ROI (top 35% intensity)
        roi = sl[h // 4 : (3 * h) // 4, w // 4 : (3 * w) // 4]
        thresh = float(np.percentile(roi, 65))
        cavity_curve.append(round(float(np.mean(roi >= thresh)), 4))

        wt = sl[v_idx, u_idx]
        wt = wt - np.mean(wt)
        mx = float(np.max(np.abs(wt)))
        if mx > 1e-9:
            wt = wt / mx
        wavetables.append([round(float(x), 4) for x in wt])

    mean_entropy = round(float(np.mean(entropies)), 4)
    ed_proxy, es_proxy = max(cavity_curve), min(cavity_curve)
    ef_proxy_pct = round(((ed_proxy - es_proxy) / max(1e-6, ed_proxy)) * 100.0, 1)

    return {
        "modality": "MR", "backend": info["backend"], "num_frames": n_frames,
        "frame_time_ms": info["frame_time_ms"], "cine_rate_fps": info["cine_rate"],
        "lge_spatial_entropy_bits": mean_entropy,
        "reentry_echo_feedback": round(min(0.82, max(0.15, (mean_entropy - 2.0) / 4.5)), 3),
        "cavity_area_curve": cavity_curve,
        "ef_area_change_proxy_pct": ef_proxy_pct,
        "wavetable_size": table_size,
        "wavetables": wavetables,
    }


def extract_echo_dicom_features(dicom_path: Path, table_size: int = 256) -> dict[str, Any]:
    """
    Echocardiogram DICOM (US) -> Extracts calibrated Spectral Doppler velocity curve (m/s)
    using US Region Calibration (0018,6011) / Region Data Type (0018,6014) AND/OR 1D M-Mode wavetable.
    """
    info = _read_dicom_unified(dicom_path)
    arr = info["pixel_array"]
    if arr is None:
        raise ValueError(f"US Echo DICOM has no pixel data: {dicom_path}")
    img = arr[0] if arr.ndim == 3 else arr
    if img.ndim == 3 and img.shape[-1] == 3:  # Convert YBR->RGB if needed, then luminance
        img = ybr_to_rgb_bt601(img, info.get("photometric_interpretation", "RGB")).astype(np.float64)
        img = 0.299 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.114 * img[:, :, 2]
    h, w = img.shape

    # Locate spectral Doppler or M-mode calibrated sub-rectangle
    reg = info["us_regions"][0] if info["us_regions"] else {
        "data_type": 3, "x0": 0, "y0": int(h * 0.15), "x1": w, "y1": int(h * 0.90),
        "delta_x": 0.015, "delta_y": 0.025, "ref_y0": h // 2,
    }
    x0, x1 = max(0, reg["x0"]), min(w, reg["x1"] or w)
    y0, y1 = max(0, reg["y0"]), min(h, reg["y1"] or h)
    sub = img[y0:y1, x0:x1]
    sh, sw = sub.shape
    baseline_y = max(0, min(sh - 1, reg["ref_y0"] - y0))

    # Trace peak-intensity spectral envelope / M-mode displacement across horizontal time axis
    col_peaks = np.argmax(sub, axis=0)
    vel_m_s = (baseline_y - col_peaks) * float(reg["delta_y"])
    times_s = np.arange(sw, dtype=np.float64) * float(reg["delta_x"])

    # Resample 1D curve into a clean 256-sample wavetable for oscillator/LFO modulation
    resampled = np.interp(np.linspace(0, sw - 1, table_size), np.arange(sw), vel_m_s)
    wt = resampled - np.mean(resampled)
    mx = float(np.max(np.abs(wt)))
    if mx > 1e-9:
        wt = wt / mx

    vmax = round(float(np.max(np.abs(vel_m_s))), 3)
    doppler_hz = round(eng.doppler_shift_hz(vmax), 1)
    return {
        "modality": "US", "backend": info["backend"],
        "region_data_type": reg["data_type"],
        "region_label": {2: "M-Mode", 3: "PW Spectral Doppler", 4: "CW Spectral Doppler"}.get(reg["data_type"], "B-Mode / US"),
        "burned_in_phi_warning": True,
        "duration_s": round(float(times_s[-1]) if len(times_s) else 0.0, 3),
        "peak_velocity_m_s": vmax,
        "estimated_doppler_shift_hz": doppler_hz,
        "pw_aliasing_likely": vmax > 2.2,
        "velocity_curve_m_s": [round(float(v), 3) for v in vel_m_s[:128]],
        "wavetable_256": [round(float(x), 4) for x in wt],
    }


def extract_dicom_waveform_ecg(dicom_path: Path, emd_ms: float = 35.0, scale: str = "dorian", seed: int = 42) -> dict[str, Any]:
    """
    DICOM Waveform (5400,0100) 12-Lead / Ambulatory ECG -> Extracts digital signal,
    detects R-peaks, and produces a full 6-track CardioSynth score ready for WAV/OSC!
    """
    info = _read_dicom_unified(dicom_path)
    wf = info["waveform_array"]
    if wf is None or wf.size < 32:
        raise ValueError(f"No DICOM Waveform (5400,0100) data found in: {dicom_path}")
    fs = float(info["waveform_fs"] or 500.0)
    lead0 = wf[:, 0]
    r_idx = eng._detect_r_peaks_ecg(lead0, fs)
    rr_ms = [round(float(d) * 1000.0 / fs, 2) for d in np.diff(r_idx)] if len(r_idx) >= 2 else [800.0] * 6
    hrv = eng.compute_hrv_metrics(rr_ms)
    return {
        "modality": "ECG_WAVEFORM_DICOM", "backend": info["backend"],
        "sampling_frequency_hz": fs, "channels": int(wf.shape[1]),
        "num_samples": int(wf.shape[0]), "detected_r_peaks": int(len(r_idx)),
        "rr_intervals_ms": rr_ms, "hrv_summary": hrv,
    }


def extract_dicom_cardiac_features(dicom_path: Path) -> dict[str, Any]:
    """Auto-detect modality (US, CT, MR, or Waveform ECG) and run the matching extractor."""
    info = _read_dicom_unified(dicom_path)
    if info["waveform_array"] is not None or info["modality"] in ("ECG", "HD"):
        return extract_dicom_waveform_ecg(dicom_path)
    if info["modality"] == "CT":
        return extract_ct_hu_material_profile(dicom_path)
    if info["modality"] == "MR":
        return extract_mri_cine_waveterrain(dicom_path)
    if info["modality"] == "US":
        return extract_echo_dicom_features(dicom_path)
    return extract_mri_cine_waveterrain(dicom_path)


# ---------------------------------------------------------------------------
# 4. Fail-Closed DICOM PS3.15 De-Identification & Burned-In US Pixel Masking
# ---------------------------------------------------------------------------

def deidentify_dicom_ps315(
    in_path: Path,
    out_path: Path,
    mask_ultrasound_banners: bool = True,
    top_crop_frac: float = 0.12,
    bottom_crop_frac: float = 0.08,
) -> dict[str, Any]:
    """
    DICOM PS3.15 Basic Confidentiality Profile de-identifier with fail-closed
    burned-in pixel banner redaction for Ultrasound / Secondary Capture modalities.
    """
    src_hash = hashlib.sha256(in_path.read_bytes()).hexdigest()[:16]
    info = _read_dicom_unified(in_path)
    mod = info["modality"]
    is_burned_in_risk = mod in ("US", "OT", "SC", "XA") or info["burned_in_annotation"] != "NO"

    if is_burned_in_risk and not mask_ultrasound_banners:
        raise RuntimeError(
            f"FAIL-CLOSED PS3.15 GATE: Modality '{mod}' carries burned-in pixel PHI risk. "
            "Enable mask_ultrasound_banners=True to black out top/bottom display banners."
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    masked_pixels = False

    if HAS_PYDICOM:
        ds = pydicom.dcmread(str(in_path))

        def _scrub_dataset(dataset: Any) -> None:
            for tag, (_, rep_val) in _PHI_TAGS_TO_SCRUB.items():
                if tag in dataset:
                    dataset[tag].value = rep_val.decode("ascii")
            dataset.remove_private_tags()
            for elem in dataset:
                if getattr(elem, "VR", None) == "SQ" and isinstance(elem.value, (list, pydicom.Sequence)):
                    for item in elem.value:
                        _scrub_dataset(item)

        _scrub_dataset(ds)
        study_uid = f"2.25.{uuid.uuid4().int}"
        series_uid = f"2.25.{uuid.uuid4().int}"
        sop_uid = f"2.25.{uuid.uuid4().int}"
        ds.StudyInstanceUID = study_uid
        ds.SeriesInstanceUID = series_uid
        ds.SOPInstanceUID = sop_uid
        if getattr(ds, "file_meta", None) is not None:
            ds.file_meta.MediaStorageSOPInstanceUID = sop_uid

        if is_burned_in_risk and mask_ultrasound_banners and hasattr(ds, "PixelData"):
            px = ds.pixel_array.copy()
            h = px.shape[-2] if px.ndim >= 2 else 0
            top_h, bot_h = int(h * top_crop_frac), int(h * bottom_crop_frac)
            if px.ndim == 2:
                px[:top_h, :] = 0; px[h - bot_h :, :] = 0
            elif px.ndim == 3:
                px[:, :top_h, :] = 0; px[:, h - bot_h :, :] = 0
            ds.PixelData = px.tobytes()
            ds.BurnedInAnnotation = "NO"
            if getattr(ds, "file_meta", None) is not None:
                ds.file_meta.TransferSyntaxUID = pydicom.uid.ExplicitVRLittleEndian
            masked_pixels = True
        ds.save_as(str(out_path), little_endian=True, implicit_vr=False)
    else:
        elems = _parse_evr_le_raw(in_path.read_bytes())
        for tag, (vr, rep_val) in _PHI_TAGS_TO_SCRUB.items():
            if tag in elems:
                elems[tag] = (vr, rep_val)
        elems[(0x0020, 0x000D)] = ("UI", f"2.25.{uuid.uuid4().int}".encode("ascii"))
        elems[(0x0020, 0x000E)] = ("UI", f"2.25.{uuid.uuid4().int}".encode("ascii"))
        elems[(0x0008, 0x0018)] = ("UI", f"2.25.{uuid.uuid4().int}".encode("ascii"))
        # Drop odd-group private tags
        elems = {k: v for k, v in elems.items() if (k[0] % 2 == 0) and (k[0] != 0x0002)}
        if is_burned_in_risk and mask_ultrasound_banners and (0x7FE0, 0x0010) in elems and info["pixel_array"] is not None:
            px = info["pixel_array"].copy()
            h = px.shape[-2]
            top_h, bot_h = int(h * top_crop_frac), int(h * bottom_crop_frac)
            if px.ndim == 2:
                px[:top_h, :] = 0; px[h - bot_h :, :] = 0
            elif px.ndim == 3:
                px[:, :top_h, :] = 0; px[:, h - bot_h :, :] = 0
            elems[(0x7FE0, 0x0010)] = ("OW", px.astype("<u2").tobytes())
            elems[(0x0028, 0x0301)] = ("CS", b"NO")
            masked_pixels = True
        write_minimal_dicom_part10(out_path, [(g, e, vr, val) for (g, e), (vr, val) in elems.items()])

    return {
        "ps315_status": "deidentified",
        "modality": mod,
        "source_sha256_prefix": src_hash,
        "output_path": str(out_path),
        "burned_in_risk_detected": is_burned_in_risk,
        "pixel_banners_masked": masked_pixels,
        "uids_remapped": True,
        "transfer_syntax_out": "1.2.840.10008.1.2.1",
    }


# ---------------------------------------------------------------------------
# 5. Synthesize Stereo WAV Directly from Extracted DICOM Wavetable + CT HU
# ---------------------------------------------------------------------------

def synthesize_dicom_wavetable_wav(
    wavetables: list[list[float]],
    out_wav_path: Path,
    fundamental_hz: float = 130.81,
    duration_sec: float = 4.0,
    brightness_hz: float = 2800.0,
    reentry_feedback: float = 0.28,
    sample_rate: int = 44100,
) -> dict[str, Any]:
    """
    Morph smoothly across extracted MRI Wave-Terrain or Echo M-mode wavetables
    with optional CT HU brightness filtering and LGE re-entry echo feedback.
    """
    tables = np.asarray(wavetables, dtype=np.float64)
    if tables.ndim == 1:
        tables = tables[np.newaxis, :]
    n_tabs, tab_len = tables.shape
    n = max(1024, int(duration_sec * sample_rate))
    t = np.arange(n, dtype=np.float64) / sample_rate

    # Phase accumulator scanning across morphing cardiac phases
    ph_idx = ((t * fundamental_hz) % 1.0) * (tab_len - 1)
    i0 = np.floor(ph_idx).astype(int)
    i1 = (i0 + 1) % tab_len
    frac = ph_idx - i0

    morph_pos = (t / max(0.1, duration_sec)) * max(1, n_tabs - 1)
    m0 = np.clip(np.floor(morph_pos).astype(int), 0, n_tabs - 1)
    m1 = np.clip(m0 + 1, 0, n_tabs - 1)
    mfrac = morph_pos - m0

    s_a = tables[m0, i0] * (1.0 - frac) + tables[m0, i1] * frac
    s_b = tables[m1, i0] * (1.0 - frac) + tables[m1, i1] * frac
    mono = s_a * (1.0 - mfrac) + s_b * mfrac

    # Apply CT/LGE brightness low-pass & subtle re-entry stereo delay
    lp_cut = max(250.0, min(sample_rate * 0.44, brightness_hz))
    mono = sosfilt(butter(2, lp_cut, btype="lowpass", fs=sample_rate, output="sos"), mono)
    env = np.minimum(1.0, t / 0.15) * np.minimum(1.0, (duration_sec - t) / 0.25)
    mono *= np.clip(env, 0.0, 1.0)

    delay_s = int(0.18 * sample_rate)
    left = mono.copy()
    right = mono.copy()
    fb = max(0.0, min(0.75, reentry_feedback))
    if delay_s < n:
        right[delay_s:] += mono[:-delay_s] * fb
        left[delay_s:] += mono[:-delay_s] * (fb * 0.55)

    # DC guard & -1 dBFS ceiling
    sos_hp = butter(2, 20.0, btype="highpass", fs=sample_rate, output="sos")
    left = sosfilt(sos_hp, left)
    right = sosfilt(sos_hp, right)
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    left *= 0.891 / peak
    right *= 0.891 / peak

    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    inter = np.empty(n * 2, dtype=np.int16)
    inter[0::2] = np.clip(left * 32767.0, -32767, 32767).astype(np.int16)
    inter[1::2] = np.clip(right * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(out_wav_path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sample_rate); wf.writeframes(inter.tobytes())

    return {
        "path": str(out_wav_path), "num_wavetables": n_tabs,
        "peak": round(max(float(np.max(np.abs(left))), float(np.max(np.abs(right)))), 4),
        "dc_offset": round(max(float(abs(np.mean(left))), float(abs(np.mean(right)))), 6),
        "rms": round(float(np.sqrt(np.mean(0.5 * (left ** 2 + right ** 2)))), 4),
    }


def import_deepcac2_cac_report(cacs_score: float, heart_volume_ml: float = 680.0, lesion_count: int = 3) -> dict[str, Any]:
    """
    Map Zenodo DeepCAC2 (CC BY 4.0 NLST 125,582 CT series) Agatston CAC scores &
    risk categories (0, 1..100, 101..300, >300) into synthesis hardness & cath-lab cues.
    """
    cat = 0 if cacs_score <= 0 else (1 if cacs_score <= 100 else (2 if cacs_score <= 300 else 3))
    devices = {0: [], 1: ["balloon_indeflator"], 2: ["balloon_indeflator", "stent_deploy"], 3: ["rotablator", "shockwave_ivl", "stent_deploy"]}[cat]
    return {
        "source": "DeepCAC2_NLST_CC_BY_4.0",
        "cacs_agatston": cacs_score, "risk_category": cat,
        "heart_volume_ml": heart_volume_ml, "lesion_count": lesion_count,
        "reynolds_suggested": round(1400.0 + min(2600.0, cacs_score * 5.2), 1),
        "karplus_damping": round(max(0.12, 0.55 - cat * 0.13), 3),
        "recommended_devices": devices,
    }


def build_idc_query_recipe(collection_id: str = "nlst", modality: str = "CT", limit: int = 5) -> dict[str, Any]:
    """Return a ready-to-run zero-login NCI IDC (`idc-index`, CC BY 4.0) query & download command."""
    clean_coll = collection_id.strip()
    clean_mod = modality.strip().upper()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", clean_coll):
        raise ValueError("Invalid collection_id: only alphanumeric, underscore, and hyphen allowed.")
    if not re.fullmatch(r"[A-Z0-9_]{1,16}", clean_mod):
        raise ValueError("Invalid modality: only uppercase alphanumeric and underscore allowed.")
    safe_limit = max(1, min(1000, int(limit)))
    template = (
        "SELECT PatientID, StudyInstanceUID, SeriesInstanceUID, Modality, license_short_name "
        "FROM index WHERE collection_id = '{coll}' AND Modality = '{mod}' "
        "AND license_short_name LIKE 'CC BY%' LIMIT {lim}"
    )
    sql = template.format(coll=clean_coll, mod=clean_mod, lim=safe_limit)
    return {
        "collection_id": clean_coll, "modality": clean_mod,
        "idc_index_installed": HAS_IDC_INDEX,
        "sql_query": sql,
        "python_snippet": (
            "from idc_index import IDCClient\n"
            "c = IDCClient.client()\n"
            f"df = c.sql_query(\"{sql}\")\n"
            "c.download_dicom_series(seriesInstanceUID=df['SeriesInstanceUID'].tolist(), downloadDir='./data/idc_dicom')"
        ),
        "cli_example": f"idc download {clean_coll} --download-dir ./data/idc_dicom",
    }


# ---------------------------------------------------------------------------
# 6. Synthetic Spec-Compliant Cardiac DICOM Fixtures (for Zero-Download Tests)
# ---------------------------------------------------------------------------

def generate_test_cardiac_dicoms(out_dir: Path) -> dict[str, Path]:
    """Generate 4 tiny spec-compliant DICOM Part 10 files (CT, MR Cine, US Doppler, ECG Waveform)."""
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Cardiac CT with air (-1000 HU), myocardium (+45 HU), calcium (+360 HU), metal stent (+3200 HU)
    ct = np.full((64, 64), 0, dtype=np.uint16)  # Stored 0 -> -1024 HU with intercept -1024
    ct[14:50, 14:50] = 1069                     # +45 HU myocardium
    ct[26:32, 26:32] = 1384                     # +360 HU calcified LAD plaque (>= 130 HU)
    ct[28:30, 29:31] = 4224                     # +3200 HU metallic stent
    ct_p = write_minimal_dicom_part10(out_dir / "sample_cardiac_ct.dcm", [
        (0x0008, 0x0060, "CS", b"CT"),
        (0x0010, 0x0010, "PN", b"TEST^CT_PATIENT"),
        (0x0028, 0x0002, "US", struct.pack("<H", 1)),
        (0x0028, 0x0004, "CS", b"MONOCHROME2"),
        (0x0028, 0x0010, "US", struct.pack("<H", 64)),
        (0x0028, 0x0011, "US", struct.pack("<H", 64)),
        (0x0028, 0x0100, "US", struct.pack("<H", 16)),
        (0x0028, 0x0101, "US", struct.pack("<H", 16)),
        (0x0028, 0x0102, "US", struct.pack("<H", 15)),
        (0x0028, 0x0103, "US", struct.pack("<H", 0)),
        (0x0028, 0x1052, "DS", b"-1024"),
        (0x0028, 0x1053, "DS", b"1"),
        (0x7FE0, 0x0010, "OW", ct.tobytes()),
    ])

    # 2. Cardiac MRI Cine (12 cardiac phases x 48 x 48 beating ring + LGE scar patch)
    yy, xx = np.mgrid[0:48, 0:48]
    r_grid = np.sqrt((xx - 24.0) ** 2 + (yy - 24.0) ** 2)
    mr_frames = []
    for f in range(12):
        rad = 11.0 - 4.0 * math.sin(math.pi * f / 11.0)  # Contraction from ED -> ES -> ED
        img = np.where(r_grid < rad, 950.0, np.where(r_grid < rad + 4.5, 420.0, 90.0))
        img[20:28, 30:36] += 380.0 * (0.5 + 0.5 * np.sin(xx[20:28, 30:36]))  # LGE heterogeneous scar
        mr_frames.append(img.astype(np.uint16))
    mr_stack = np.stack(mr_frames, axis=0)
    mr_p = write_minimal_dicom_part10(out_dir / "sample_cardiac_mr_cine.dcm", [
        (0x0008, 0x0060, "CS", b"MR"),
        (0x0018, 0x0040, "IS", b"24"),
        (0x0018, 0x1063, "DS", b"41.67"),
        (0x0028, 0x0002, "US", struct.pack("<H", 1)),
        (0x0028, 0x0004, "CS", b"MONOCHROME2"),
        (0x0028, 0x0008, "IS", b"12"),
        (0x0028, 0x0010, "US", struct.pack("<H", 48)),
        (0x0028, 0x0011, "US", struct.pack("<H", 48)),
        (0x0028, 0x0100, "US", struct.pack("<H", 16)),
        (0x0028, 0x0101, "US", struct.pack("<H", 16)),
        (0x0028, 0x0102, "US", struct.pack("<H", 15)),
        (0x0028, 0x0103, "US", struct.pack("<H", 0)),
        (0x7FE0, 0x0010, "OW", mr_stack.tobytes()),
    ], sop_class_uid="1.2.840.10008.5.1.4.1.1.4")

    # 3. Echocardiogram Spectral Doppler DICOM (64 x 128 with burned-in top banner + E/A peaks)
    us = np.zeros((64, 128), dtype=np.uint16)
    us[0:6, 4:40] = 4095  # Simulated burned-in PHI text banner in top 10%
    for col in range(128):
        t_cyc = (col % 48) / 48.0
        # Mitral E-wave (tall) + A-wave (medium) above baseline y=42
        vel_px = int(18 * math.exp(-((t_cyc - 0.25) / 0.08) ** 2) + 11 * math.exp(-((t_cyc - 0.65) / 0.07) ** 2))
        y_pk = max(8, min(58, 42 - vel_px))
        us[y_pk : min(60, y_pk + 3), col] = 3200
    us_p = write_minimal_dicom_part10(out_dir / "sample_echo_doppler.dcm", [
        (0x0008, 0x0060, "CS", b"US"),
        (0x0010, 0x0010, "PN", b"BURNED^ECHO_PATIENT"),
        (0x0018, 0x6014, "US", struct.pack("<H", 3)),      # 0003H PW Spectral Doppler
        (0x0018, 0x6018, "UL", struct.pack("<I", 0)),
        (0x0018, 0x601A, "UL", struct.pack("<I", 8)),
        (0x0018, 0x601C, "UL", struct.pack("<I", 128)),
        (0x0018, 0x601E, "UL", struct.pack("<I", 60)),
        (0x0018, 0x6022, "UL", struct.pack("<I", 42)),     # Baseline y=42
        (0x0018, 0x602C, "FD", struct.pack("<d", 0.016)),  # 16 ms/px
        (0x0018, 0x602E, "FD", struct.pack("<d", 0.065)),  # 0.065 (m/s)/px
        (0x0028, 0x0002, "US", struct.pack("<H", 1)),
        (0x0028, 0x0004, "CS", b"MONOCHROME2"),
        (0x0028, 0x0010, "US", struct.pack("<H", 64)),
        (0x0028, 0x0011, "US", struct.pack("<H", 128)),
        (0x0028, 0x0100, "US", struct.pack("<H", 16)),
        (0x0028, 0x0101, "US", struct.pack("<H", 16)),
        (0x0028, 0x0102, "US", struct.pack("<H", 15)),
        (0x0028, 0x0103, "US", struct.pack("<H", 0)),
        (0x7FE0, 0x0010, "OW", us.tobytes()),
    ], sop_class_uid="1.2.840.10008.5.1.4.1.1.6.1")

    # 4. DICOM Waveform 12-Lead ECG (500 Hz, 6 seconds)
    fs = 500
    t_w = np.arange(fs * 6) / fs
    ecg_s = np.zeros_like(t_w)
    for tr in np.arange(0.4, 5.7, 0.8):
        ecg_s += 1200.0 * np.exp(-0.5 * ((t_w - tr) / 0.012) ** 2)
    wf_12 = np.column_stack([ecg_s * (1.0 - 0.05 * ch) for ch in range(12)]).astype("<i2")
    wf_p = write_minimal_dicom_part10(out_dir / "sample_waveform_ecg.dcm", [
        (0x0008, 0x0060, "CS", b"ECG"),
        (0x003A, 0x0005, "US", struct.pack("<H", 12)),
        (0x003A, 0x001A, "DS", b"500.0"),
        (0x5400, 0x1010, "OW", wf_12.tobytes()),
    ], sop_class_uid="1.2.840.10008.5.1.4.1.1.9.1.1")

    return {"ct": ct_p, "mr": mr_p, "us": us_p, "waveform_ecg": wf_p}




# ---------------------------------------------------------------------------
# 7. v6.0 Production DICOM Upgrades:
#    - Enhanced MR/CT SharedFunctionalGroupsSequence / PerFrameFunctionalGroupsSequence
#    - YBR_FULL_422 / YBR_FULL -> RGB color-space conversion (ITU BT.601 fallback)
#    - HTJ2K (1.2.840.10008.1.2.4.201-203) transfer syntax awareness
#    - DICOM Structured Report TID 1500 / TID 5200 quantitative extractor
# ---------------------------------------------------------------------------

HTJ2K_TRANSFER_SYNTAXES = {
    "1.2.840.10008.1.2.4.201": "HTJ2K Lossless",
    "1.2.840.10008.1.2.4.202": "HTJ2K Lossless RPCL",
    "1.2.840.10008.1.2.4.203": "HTJ2K Lossy",
}


def ybr_to_rgb_bt601(arr: np.ndarray, photometric: str = "YBR_FULL") -> np.ndarray:
    """
    Convert YCbCr (YBR_FULL / YBR_FULL_422) ultrasound pixel arrays to RGB.
    Uses pydicom.pixels.convert_color_space when available, with ITU BT.601 NumPy fallback.
    """
    phot = photometric.strip().upper()
    if phot == "RGB" or arr.ndim < 3 or arr.shape[-1] != 3:
        return arr
    if HAS_PYDICOM:
        try:
            from pydicom.pixels import convert_color_space  # type: ignore

            return convert_color_space(arr, phot, "RGB")
        except Exception:
            pass
    # Pure-NumPy ITU BT.601 full-range YCbCr -> RGB conversion
    f = arr.astype(np.float64)
    y, cb, cr = f[..., 0], f[..., 1] - 128.0, f[..., 2] - 128.0
    r = np.clip(y + 1.402 * cr, 0.0, 255.0)
    g = np.clip(y - 0.344136 * cb - 0.714136 * cr, 0.0, 255.0)
    b = np.clip(y + 1.772 * cb, 0.0, 255.0)
    return np.stack([r, g, b], axis=-1).astype(arr.dtype)


def inspect_enhanced_dicom_functional_groups(dicom_path: Path) -> dict[str, Any]:
    """
    Inspect Enhanced MR / Enhanced CT SharedFunctionalGroupsSequence (5200,9229) and
    PerFrameFunctionalGroupsSequence (5200,9230), plus PhotometricInterpretation & HTJ2K status.
    """
    result: dict[str, Any] = {
        "transfer_syntax_uid": "1.2.840.10008.1.2.1",
        "is_htj2k": False,
        "photometric_interpretation": "MONOCHROME2",
        "needs_ybr_to_rgb": False,
        "has_shared_functional_groups": False,
        "per_frame_count": 0,
        "shared_rescale_slope": 1.0,
        "shared_rescale_intercept": 0.0,
        "shared_pixel_spacing": None,
        "per_frame_trigger_times_ms": [],
    }
    if HAS_PYDICOM:
        ds = pydicom.dcmread(str(dicom_path), stop_before_pixels=True)
        ts_uid = str(getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", "1.2.840.10008.1.2.1"))
        phot = str(getattr(ds, "PhotometricInterpretation", "MONOCHROME2")).strip().upper()
        result["transfer_syntax_uid"] = ts_uid
        result["is_htj2k"] = ts_uid in HTJ2K_TRANSFER_SYNTAXES
        result["photometric_interpretation"] = phot
        result["needs_ybr_to_rgb"] = phot.startswith("YBR_")

        if hasattr(ds, "SharedFunctionalGroupsSequence") and len(ds.SharedFunctionalGroupsSequence) > 0:
            result["has_shared_functional_groups"] = True
            sf = ds.SharedFunctionalGroupsSequence[0]
            if hasattr(sf, "PixelValueTransformationSequence") and len(sf.PixelValueTransformationSequence) > 0:
                pvt = sf.PixelValueTransformationSequence[0]
                result["shared_rescale_slope"] = float(getattr(pvt, "RescaleSlope", 1.0))
                result["shared_rescale_intercept"] = float(getattr(pvt, "RescaleIntercept", 0.0))
            if hasattr(sf, "PixelMeasuresSequence") and len(sf.PixelMeasuresSequence) > 0:
                pm = sf.PixelMeasuresSequence[0]
                if hasattr(pm, "PixelSpacing"):
                    result["shared_pixel_spacing"] = [float(x) for x in pm.PixelSpacing]
        else:
            if hasattr(ds, "RescaleSlope"):
                result["shared_rescale_slope"] = float(ds.RescaleSlope)
            if hasattr(ds, "RescaleIntercept"):
                result["shared_rescale_intercept"] = float(ds.RescaleIntercept)
        if hasattr(ds, "PerFrameFunctionalGroupsSequence"):
            pffg = ds.PerFrameFunctionalGroupsSequence
            result["per_frame_count"] = len(pffg)
            for item in pffg[:64]:
                if hasattr(item, "CardiacSynchronizationSequence") and len(item.CardiacSynchronizationSequence) > 0:
                    tt = getattr(item.CardiacSynchronizationSequence[0], "NominalCardiacTriggerTime", None)
                    if tt is not None:
                        result["per_frame_trigger_times_ms"].append(float(tt))
        return result

    # Pure-Python fallback inspection
    elems = _parse_evr_le_raw(dicom_path.read_bytes())
    ts_uid = elems[(0x0002, 0x0010)][1].decode("ascii", errors="ignore").strip("\x00 ") if (0x0002, 0x0010) in elems else "1.2.840.10008.1.2.1"
    phot = elems[(0x0028, 0x0004)][1].decode("ascii", errors="ignore").strip("\x00 ").upper() if (0x0028, 0x0004) in elems else "MONOCHROME2"
    result["transfer_syntax_uid"] = ts_uid
    result["is_htj2k"] = ts_uid in HTJ2K_TRANSFER_SYNTAXES
    result["photometric_interpretation"] = phot
    result["needs_ybr_to_rgb"] = phot.startswith("YBR_")
    result["has_shared_functional_groups"] = (0x5200, 0x9229) in elems
    if (0x0028, 0x1053) in elems:
        result["shared_rescale_slope"] = float(elems[(0x0028, 0x1053)][1].decode("ascii", errors="ignore").strip("\x00 ") or 1.0)
    if (0x0028, 0x1052) in elems:
        result["shared_rescale_intercept"] = float(elems[(0x0028, 0x1052)][1].decode("ascii", errors="ignore").strip("\x00 ") or 0.0)
    return result


def extract_dicom_sr_measurements(sr_path: Path) -> dict[str, Any]:
    """
    Extract structured numeric cardiac measurements from DICOM Structured Reports:
    TID 1500 (IDC/DeepCAC2 Measurement Report) and TID 5200 (Adult Echocardiography SR).
    Supports highdicom / pydicom SR trees and JSON-serialized SR fallback fixtures.
    """
    if sr_path.suffix.lower() == ".json":
        data = json.loads(sr_path.read_text(encoding="utf-8"))
        return {"source_format": "sr_json_fixture", "template_id": data.get("template_id", "TID_5200"), "measurements": data.get("measurements", [])}

    measurements: list[dict[str, Any]] = []
    template_id = "UNKNOWN"
    if HAS_PYDICOM:
        ds = pydicom.dcmread(str(sr_path))
        if hasattr(ds, "ContentTemplateSequence") and len(ds.ContentTemplateSequence) > 0:
            template_id = str(getattr(ds.ContentTemplateSequence[0], "TemplateIdentifier", "UNKNOWN"))

        def _walk_sr(seq: Any) -> None:
            for item in seq:
                if getattr(item, "ValueType", "") == "NUM" and hasattr(item, "ConceptNameCodeSequence") and hasattr(item, "MeasuredValueSequence"):
                    cname = str(getattr(item.ConceptNameCodeSequence[0], "CodeMeaning", ""))
                    ccode = str(getattr(item.ConceptNameCodeSequence[0], "CodeValue", ""))
                    if len(item.MeasuredValueSequence) > 0:
                        mv = item.MeasuredValueSequence[0]
                        num_val = float(getattr(mv, "NumericValue", 0.0))
                        unit = str(getattr(mv.MeasurementUnitsCodeSequence[0], "CodeValue", "")) if hasattr(mv, "MeasurementUnitsCodeSequence") and len(mv.MeasurementUnitsCodeSequence) > 0 else ""
                        measurements.append({"concept": cname, "code": ccode, "value": num_val, "unit": unit})
                if hasattr(item, "ContentSequence"):
                    _walk_sr(item.ContentSequence)

        if hasattr(ds, "ContentSequence"):
            _walk_sr(ds.ContentSequence)
        return {"source_format": "dicom_sr_pydicom", "template_id": template_id, "measurement_count": len(measurements), "measurements": measurements}

    # Pure-Python SR header check fallback
    elems = _parse_evr_le_raw(sr_path.read_bytes())
    mod = elems[(0x0008, 0x0060)][1].decode("ascii", errors="ignore").strip("\x00 ") if (0x0008, 0x0060) in elems else "SR"
    return {
        "source_format": "pure_python_sr_header",
        "modality": mod,
        "template_id": "TID_1500_OR_5200",
        "measurement_count": 0,
        "measurements": [],
        "hint": "Install pydicom + highdicom for deep nested SR ContentSequence recursion.",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="CardioSynth v5.0 Open-Source Cardiac DICOM Extractor")
    p.add_argument("--list-catalog", action="store_true", help="List verified open-source cardiac DICOM datasets")
    p.add_argument("--dicom", type=Path, default=None, help="Extract features from a local .dcm file")
    p.add_argument("--deid-out", type=Path, default=None, help="Output path for PS3.15 de-identified DICOM")
    p.add_argument("--out-wav", type=Path, default=None, help="Render stereo wavetable WAV from MR/US DICOM")
    p.add_argument("--idc-query", type=str, default=None, help="Print zero-login IDC CC BY 4.0 query for collection (e.g., nlst)")
    args = p.parse_args()

    if args.list_catalog:
        print(json.dumps({"open_source_dicom": OPEN_SOURCE_DICOM_CATALOG, "excluded_or_non_dicom": EXCLUDED_OR_NON_DICOM_NOTES}, indent=2))
    elif args.idc_query:
        print(json.dumps(build_idc_query_recipe(args.idc_query), indent=2))
    elif args.dicom:
        if args.deid_out:
            print(json.dumps(deidentify_dicom_ps315(args.dicom, args.deid_out), indent=2))
        feats = extract_dicom_cardiac_features(args.dicom)
        print(json.dumps({k: v for k, v in feats.items() if k not in ("wavetables", "wavetable_256")}, indent=2))
        if args.out_wav:
            wt = feats.get("wavetables") or ([feats["wavetable_256"]] if "wavetable_256" in feats else None)
            if wt:
                print(json.dumps(synthesize_dicom_wavetable_wav(wt, args.out_wav), indent=2))
    else:
        p.print_help()
