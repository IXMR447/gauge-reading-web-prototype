# Dataset V2: 20-Image Pipeline Check

This set is only for checking the batch reading and evidence-image workflow. It is not an independent validation set.

## Composition

- Test split: 5 images
- Validation split: 10 images
- Training split: 5 images
- Resolution: 512 x 512
- Duplicate files: none by SHA256

## Files

- `*.jpg`: original Roboflow images
- `predictions/*.json`: per-image semantic-segmentation outputs
- `readings.csv`: filename, split, optional manual reading, Roboflow source ID
- `results/per_image.csv`: predicted values and confidence
- `results/summary.json`: aggregate statistics
- `results/results/*.json`: full reading result for each image
- `results/evidence/*.png`: overlaid evidence image for each image
- `results/evidence-contact-sheet.png`: all 20 evidence images in one review sheet

## Current Calibration

- Gauge: pressure gauge
- Range: 0 to 2.5 bar
- Major interval: 0.5 bar
- Minor interval: 0.05 bar
- Half-minor-tick tolerance: 0.025 bar
- Normal range: not configured
- Start angle: 139.26 degrees
- End angle: 408.04 degrees

## Interpretation

The 20 images are unique files, but they come from the same Roboflow data splits and may contain highly similar views of the same gauge. They cannot be used to claim generalization accuracy.

19 manual reference readings are filled in `readings.csv`; image 101 remains unlabeled and rejected. Historical same-gauge checks report MAE 0.0137 bar, RMSE 0.0157 bar, and 94.74% within half a minor tick. These are pipeline-check metrics, not independent generalization results. The web workbench consumes saved predictions and does not train on these files.

## Boundary Cases

- `frames_0_2,5_100.jpg`: the needle is visually near zero. It is temporarily recorded as `0.00 bar` with a note that the value still needs review. The angle is only slightly below the calibrated start and is snapped to the minimum by a 3-degree tolerance.
- `frames_0_2,5_101.jpg`: the needle is visually farther outside the zero mark and cannot be treated as verified zero pressure. The reading is left blank. The geometry pipeline reports `below_range` rather than silently clamping it to zero.
