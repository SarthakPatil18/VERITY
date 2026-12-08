# Experiment protocol

The protocol for a run is [docs/research/experimental-protocol.md](research/experimental-protocol.md).

That document is the list of conditions, the shared cohort, the stored configuration, the metrics, and the commands. This page remains so earlier links still resolve.

```bash
python scripts/train_baseline.py --csv data/cicids2017 --dataset-id cicids2017 --seed 42
python scripts/run_experiments.py \
  --dataset-id cicids2017 \
  --model-id <model-id> \
  --split test \
  --seed 42
```

`oracle_retrieval` is an upper bound on retrieved context, not on accuracy. A repeat with the same fingerprint does not overwrite a stored run. `python scripts/export_experiment.py --experiment-id <experiment-id>` writes that row as JSON and does not modify it.
