# 50 Hours Filter

Track audio duration per speaker and enforce quotas in large speech datasets. Useful for ASR dataset curation where you want to limit speaker contribution.

## Features

- Speaker duration tracking with SQLite backend
- Quota enforcement (configurable per-speaker limit)
- Directory monitoring for continuous processing
- Similarity-based speaker deduplication
- Real-time reporting

## Quick Start

```bash
pip install -r requirements.txt
python scripts/main.py --dataset-path /path/to/dataset --quota-hours 50.0
```

## Usage

Track speakers in your dataset:

```bash
python scripts/main.py \
  --dataset-path ./audio_data \
  --quota-hours 50.0 \
  --mode full
```

Options:
- `--quota-hours` - Maximum hours per speaker
- `--similarity-threshold` - Speaker match threshold (0-1)
- `--mode` - `process` (one-time), `monitor` (continuous), `report` (status), `full` (process + monitor)
- `--check-interval` - Interval for continuous monitoring

## Structure

- `src/` - Core processor, reporter, monitor logic
- `scripts/main.py` - CLI entry point
- `configs/` - Config templates
- `tests/` - Unit tests
