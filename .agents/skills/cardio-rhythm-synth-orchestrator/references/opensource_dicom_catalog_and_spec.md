# CardioSynth v5.0 — Open-Source Cardiac DICOM Catalog & Synthesis Mapping Specification

## 1. Strictly Open-Source Native Cardiac DICOM Datasets (Zero-Login Tier A)

| Dataset | Native Format | License | Access Method | Synthesis Mapping Role |
|---|---|---|---|---|
| **Sunnybrook Cardiac Data (SCD)** (Cardiac Atlas Project) | Native `.dcm` (45 cine SAX CMR cases + contours) | **CC0 1.0 Public Domain** | Direct ZIP download | MRI Cine Wave-Terrain wavetables, LV EF curves across Healthy/HYP/HF/HF-I |
| **AMRG Cardiac Atlas** (CAP) | Native `.dcm` (1 healthy CMR) | **Public Domain** | Direct download | Fast reference MRI cine fixture |
| **STACOM 2011 Motion Tracking** (CAP) | Native `.dcm` (15 volunteers + phantom: Cine SSFP + 4D tMR + **4D Ultrasound**) | **Public Open Research** | Open via CAP | Paired Cardiac MRI + 4D Echocardiogram DICOM synthesis |
| **NCI IDC NLST + DeepCAC2** (Zenodo Nov 2026) | Native `.dcm` CT + **DICOM SEG + TID 1500 SR** (125,582 CT series) | **CC BY 4.0** | Zero-login `pip install idc-index` + Zenodo | Calibrated CT Hounsfield Units + Agatston CAC -> Rotablator/Shockwave IVL |
| **NCI IDC NSCLC-Radiomics & LIDC-IDRI** | Native `.dcm` Thoracic CT + SEG/RTSTRUCT/SR | **CC BY 3.0 / 4.0** | Zero-login `idc-index` | Thoracic CT HU material stiffness + TotalSegmentator heart/aorta masks |
| **Zenodo 4D Flow MRI Vascular Phantoms (2025)** | Native `.dcm` (ToF, 2D PC, 4D Flow MRI) | **CC BY 4.0** | Direct Zenodo download | Pre- vs. post-stent 4D Flow vorticity/helicity Ambisonic audio |
| **pydicom Built-In Test Data (`waveform_ecg.dcm`)** | Native `.dcm` (12-Lead 1000 Hz ECG Waveform, CT, MR, US) | **MIT License** | `pydicom.data.get_testdata_file(...)` | Instant offline DICOM Waveform `(5400,0100)` + unit testing |

## 2. Free Open Research Registration Native DICOM Datasets (Tier B)
- **Stanford AIMI COCA**: ECG-gated coronary CT DICOMs + XML calcium scores + non-gated chest CT DICOMs (free Stanford research registration).
- **RVENet**: 3,583 native 2D apical 4-chamber Echocardiogram DICOMs from 831 subjects + 3D RVEF labels (MIT code, open research dataset access).
- **PhysioNet MIMIC-IV-Echo v1.0.1**: 524,137 OCR-scrubbed TTE DICOM files across 7,228 studies (free PhysioNet credentialed access w/ CITI training + DUA).

## 3. Explicitly Excluded or Non-DICOM Datasets (Audit Guardrails)
- **OsiriX DICOM Image Library**: Excluded — requires paid Premium Membership and forbids redistribution/commercial use.
- **EchoNet-Dynamic**: Distributed as `.avi` videos (not native DICOM).
- **CAMUS / ACDC / M&Ms / ImageCAS / ASOCA**: Open-source, but distributed as NIfTI (`.nii.gz`), MHD, or NRRD rather than native `.dcm`.
- **MITEA (CAP 3D Echo)**: Restricted non-commercial `CC BY-NC-SA 4.0` requiring institutional email approval.

## 4. PS3.15 Fail-Closed Privacy Gate
Under **DICOM PS3.15**, ultrasound/echo images routinely embed patient identifiers directly in pixel data, and `(0028,0301) BurnedInAnnotation` cannot be trusted when absent. `deidentify_dicom_ps315` therefore fails closed on `US`/`SC`/`OT`/`XA` modalities unless `mask_ultrasound_banners=True` blacks out top/bottom pixel banners.
