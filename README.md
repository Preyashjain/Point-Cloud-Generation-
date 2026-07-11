# Point Cloud Generation

This project reconstructs 3D point clouds from industrial-part video sequences using a Structure-from-Motion pipeline. It extracts frames, detects and matches SIFT features, estimates camera motion, triangulates 3D points, filters the resulting point cloud, and evaluates it against ground-truth scans.

## Repository layout

```text
src/
  core/             Core data loading, video processing, reconstruction, and evaluation
  utils/            Shared utilities
  visualization/    Point-cloud visualization helpers
  pipeline.py       Batch-processing entry point
scripts/
  test_installation.py  Environment verification
  view_point_clouds.py Browser-based PLY viewer
notebooks/
  01_Complete_Pipeline.ipynb  Walkthrough notebook
requirements.txt
```

The dataset and generated results are intentionally excluded from Git. Place a local copy of the dataset in `dataset/`; each part folder should use the form `G-LS-I-LO-33` and contain its complexity/orientation folders.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 scripts/test_installation.py
```

## Run the pipeline

Process a small subset of a local dataset:

```bash
python3 src/pipeline.py --dataset dataset --output outputs --complexity 1_single --limit 3
```

Open generated PLY files in a local browser viewer:

```bash
python3 scripts/view_point_clouds.py
```

Then visit `http://localhost:8888`.

## Notebook

```bash
jupyter notebook notebooks/01_Complete_Pipeline.ipynb
```
