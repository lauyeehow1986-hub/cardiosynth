# Contributing & Showcasing Pieces Created with Antigravity IDE

We welcome new cardiac rhythm grammars, procedural device synths, open-source DICOM adapters, Faust `.dsp` instruments, Hydra visuals, and original musical pieces composed with CardioSynth Studio!

## How to Submit a Showcase Piece
1. Generate your piece locally or via **Google Antigravity IDE (Orchestrator Neon High)**:
   ```bash
   python scripts/publish_github_showcase.py \
     --title "My Cardiac Composition" \
     --genome KCNQ1_LQT1 \
     --rhythm complete_av_block \
     --out-dir showcase/piece_02_my_piece
   ```
2. Verify all 10 QA gates pass (`10/10 PASS`) and confirm zero patient PHI exists in any committed file.
3. Run the full test suite and linters before opening a Pull Request:
   ```bash
   ruff check .
   pytest -v tests/
   ```
