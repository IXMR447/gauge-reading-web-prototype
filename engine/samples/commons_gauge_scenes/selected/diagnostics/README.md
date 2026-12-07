# Public Scene Diagnostics

This directory reports qualitative segmentation coverage for 47 public pressure-gauge photographs.

## Coverage

- Total images: 47
- `gauge dial` found: 46
- `needle` found: 38
- `ticks` found: 27
- All three classes found: 22
- Single dial found: 46
- Visual PPT candidates: 16

These counts describe model output presence only. They are not segmentation IoU or Dice measurements because the public photographs do not share this project's pixel-level annotations.

## Files

- `public_scene_diagnostics.csv`: per-image class counts, confidences and geometry status
- `public_scene_summary.json`: aggregate coverage
- `ppt_shortlist.csv`: 16 images with a single dial and all three predicted classes
- `overlays/`: all 47 evidence overlays
- `overlay-contact-sheet.jpg`: all overlays in one sheet
- `ppt-shortlist-contact.jpg`: shortlisted overlays

## Interpretation

The shortlist is suitable for showing that the semantic segmentation model can transfer to varied public photographs. It must not be used to claim reading accuracy or independent real-world reading performance. Different gauge ranges, units and scale directions require separate calibration.
