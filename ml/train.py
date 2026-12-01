"""Train XLM-R on verified, independently adjudicated NyayaLens gold only."""
from __future__ import annotations

import argparse
import json
import random
import os
from pathlib import Path

from .data import dataset_hash, grouped_split, metrics, read_gold


def resolve_split(rows, manifest_path: str | Path | None, seed: int = 42):
    """Load a complete, immutable split or create a grouped split in memory."""
    if not manifest_path:
        return grouped_split(rows, seed=seed)
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    if manifest.get("data_sha256") != dataset_hash(rows):
        raise ValueError("Split manifest dataset hash does not match the supplied gold rows")
    id_lists = manifest.get("ids")
    if not isinstance(id_lists, dict) or any(k not in id_lists for k in ("train", "validation", "test")):
        raise ValueError("Split manifest must contain train, validation, and test ID lists")
    expected = {row["pair_id"] for row in rows}
    seen: list[str] = []
    for name in ("train", "validation", "test"):
        values = id_lists[name]
        if not isinstance(values, list) or not values:
            raise ValueError(f"Split manifest {name} partition is empty or invalid")
        if len(values) != len(set(values)):
            raise ValueError(f"Split manifest contains duplicate IDs in {name}")
        seen.extend(values)
    if len(seen) != len(set(seen)):
        raise ValueError("Split manifest assigns a pair to more than one partition")
    if set(seen) != expected:
        raise ValueError("Split manifest must assign every supplied gold pair exactly once")

    by_id = {row["pair_id"]: row for row in rows}
    split = {name: [by_id[pair_id] for pair_id in id_lists[name]]
             for name in ("train", "validation", "test")}
    groups = [{row["group_key"] for row in split[name]}
              for name in ("train", "validation", "test")]
    if any(groups[i] & groups[j] for i, j in ((0, 1), (0, 2), (1, 2))):
        raise ValueError("Group leakage in split manifest")
    split.update({"seed": manifest.get("seed"), "data_sha256": manifest["data_sha256"],
                  "group_disjoint": True})
    return split


def _atomic_json(path: Path, value: dict):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")
    os.replace(temp, path)


def _atomic_jsonl(path: Path, rows: list[dict]):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    os.replace(temp, path)


def _atomic_torch_save(torch, path: Path, value: dict):
    temp = path.with_suffix(path.suffix + ".tmp")
    torch.save(value, temp)
    os.replace(temp, path)


def _training_signature(config: dict, split: dict):
    return {
        "backbone": config["backbone"], "learning_rate": config["learning_rate"],
        "weight_decay": config["weight_decay"], "batch_size": config["batch_size"],
        "max_length": config["max_length"], "seed": config["seed"],
        "patience": config["patience"], "data_sha256": split["data_sha256"],
        "split_ids": {name: sorted(row["pair_id"] for row in split[name])
                      for name in ("train", "validation", "test")},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold")
    parser.add_argument("--split-manifest")
    parser.add_argument("--out", default="models/nyayalens-xlmr-v1")
    parser.add_argument("--backbone", default="FacebookAI/xlm-roberta-base")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=3e-5)
    parser.add_argument("--weight-decay", type=float, default=0.01)
    parser.add_argument("--max-length", type=int, default=256)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--resume-from", help="Output directory or last_training_state.pt")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()

    if args.smoke_test:
        from backend.app.analyzer import analyze
        print(json.dumps({"mode": "synthetic plumbing smoke test only",
                          "result": analyze("The tenant shall pay within 30 days.",
                                             "The tenant may pay within 60 days.")},
                         ensure_ascii=False))
        return
    if not args.gold:
        raise SystemExit("--gold is required; training accepts only verified adjudicated human gold")
    if args.epochs < 1 or args.batch_size < 1 or args.max_length < 8 or args.patience < 1:
        raise SystemExit("epochs, batch size, patience, and max length must be positive")
    if args.learning_rate <= 0 or args.weight_decay < 0:
        raise SystemExit("learning rate must be positive and weight decay non-negative")

    try:
        rows = read_gold(args.gold)
        split = resolve_split(rows, args.split_manifest, args.seed)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Gold/split validation failed: {exc}") from exc

    try:
        import numpy as np
        import torch
        from transformers import AutoTokenizer
        from .model import build_model
    except ImportError as exc:
        raise SystemExit("Install backend[ml] to train XLM-R") from exc

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = torch.device(
        "cuda" if torch.cuda.is_available()
        else "mps" if hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
        else "cpu"
    )
    out = Path(args.out)
    if out.exists() and any(out.iterdir()) and not args.resume_from:
        raise SystemExit(f"Output directory is not empty; choose a new path or resume explicitly: {out}")
    if args.resume_from:
        resume_location = Path(args.resume_from)
        resume_dir = resume_location if resume_location.is_dir() else resume_location.parent
        if resume_dir.resolve() != out.resolve():
            raise SystemExit("Resume state and output directory must be the same run directory")
        resume_state_path = resume_dir / "last_training_state.pt" if resume_location.is_dir() else resume_location
        if not resume_state_path.is_file() or not (out / "best_model_state.pt").is_file():
            raise SystemExit("Resume requires last_training_state.pt and best_model_state.pt in the run directory")
    tokenizer = AutoTokenizer.from_pretrained(args.backbone)
    model = build_model(args.backbone).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate,
                                  weight_decay=args.weight_decay)
    out.mkdir(parents=True, exist_ok=True)
    config = {
        "name": "NyayaLens-XLMR (JUDGEBERT-inspired)", "backbone": args.backbone,
        "seed": args.seed, "device": str(device), "epochs": args.epochs,
        "batch_size": args.batch_size, "max_length": args.max_length,
        "learning_rate": args.learning_rate, "weight_decay": args.weight_decay,
        "patience": args.patience, "loss": "SmoothL1",
        "mapping": "1 + 9 * sigmoid(logit)", "dataset_rows": len(rows),
        "split_counts": {name: len(split[name])
                         for name in ("train", "validation", "test")},
        "split_ids": {name: sorted(row["pair_id"] for row in split[name])
                      for name in ("train", "validation", "test")},
        "split_sha256": split["data_sha256"],
        "split_test_domain": split.get("test_domain"),
        "split_train_domains": split.get("train_domains"),
    }
    signature = _training_signature(config, split)
    best_value = float("inf")
    best_epoch = 0
    stale_epochs = 0
    history = []
    start_epoch = 0

    if args.resume_from:
        state = torch.load(resume_state_path, map_location="cpu", weights_only=True)
        if state.get("signature") != signature:
            raise SystemExit("Resume state does not match this backbone, data, split, or hyperparameter configuration")
        start_epoch = int(state["epoch"])
        if args.epochs <= start_epoch:
            raise SystemExit("--epochs must exceed the completed epoch count when resuming")
        model.load_state_dict(state["model_state"])
        optimizer.load_state_dict(state["optimizer_state"])
        best_value = float(state["best_validation_rmse"])
        best_epoch = int(state["best_epoch"])
        stale_epochs = int(state["stale_epochs"])
        history = state["history"]

    def batches(items, epoch, shuffle):
        indices = list(range(len(items)))
        if shuffle:
            random.Random(args.seed + epoch).shuffle(indices)
        for start in range(0, len(indices), args.batch_size):
            yield [items[i] for i in indices[start:start + args.batch_size]]

    def evaluate(items):
        model.eval()
        ys, predictions = [], []
        with torch.no_grad():
            for batch in batches(items, 0, False):
                encoded = tokenizer(
                    [row["original"] for row in batch],
                    [row["simplified"] for row in batch], padding=True, truncation=True,
                    max_length=args.max_length, return_tensors="pt",
                ).to(device)
                predictions.extend(model(**encoded).detach().cpu().tolist())
                ys.extend(float(row["gold_score"]) for row in batch)
        return metrics(ys, predictions)

    best_state = None
    if args.resume_from:
        best_state = torch.load(out / "best_model_state.pt", map_location="cpu",
                                weights_only=True)["model_state"]

    for epoch in range(start_epoch, args.epochs):
        model.train()
        losses = []
        for batch in batches(split["train"], epoch, True):
            encoded = tokenizer(
                [row["original"] for row in batch],
                [row["simplified"] for row in batch], padding=True, truncation=True,
                max_length=args.max_length, return_tensors="pt",
            ).to(device)
            labels = torch.tensor([float(row["gold_score"]) for row in batch], device=device)
            optimizer.zero_grad(set_to_none=True)
            prediction = model(**encoded)
            loss = torch.nn.functional.smooth_l1_loss(prediction, labels)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(float(loss.detach().cpu()))

        validation = evaluate(split["validation"])
        train_loss = sum(losses) / len(losses)
        record = {"epoch": epoch + 1, "train_smooth_l1": train_loss,
                  "validation": validation}
        history.append(record)
        _atomic_jsonl(out / "training_history.jsonl", history)
        validation_rmse = validation["rmse"]
        if validation_rmse < best_value:
            best_value = validation_rmse
            best_epoch = epoch + 1
            stale_epochs = 0
            best_state = {key: value.detach().cpu().clone()
                          for key, value in model.state_dict().items()}
            _atomic_torch_save(torch, out / "best_model_state.pt",
                               {"model_state": best_state, "epoch": best_epoch,
                                "validation_rmse": best_value, "signature": signature})
        else:
            stale_epochs += 1

        training_state = {
            "model_state": model.state_dict(), "optimizer_state": optimizer.state_dict(),
            "epoch": epoch + 1, "best_validation_rmse": best_value,
            "best_epoch": best_epoch, "best_state": best_state,
            "stale_epochs": stale_epochs, "history": history, "signature": signature,
        }
        _atomic_torch_save(torch, out / "last_training_state.pt", training_state)
        config["history"] = history
        config["best_epoch"] = best_epoch
        config["best_validation_rmse"] = best_value
        config["training_status"] = "running"
        _atomic_json(out / "run.json", config)
        print(json.dumps(record, ensure_ascii=False), flush=True)
        if stale_epochs >= args.patience:
            break

    if best_state is None:
        raise SystemExit("Training stopped before any valid best checkpoint was selected")
    model.load_state_dict(best_state)
    model.encoder.save_pretrained(out / "encoder")
    tokenizer.save_pretrained(out / "tokenizer")
    torch.save(model.state_dict(), out / "regression.pt")
    config.update({
        "history": history, "best_epoch": best_epoch,
        "best_validation_rmse": best_value,
        "training_status": "completed",
        "test_metrics": "Not yet evaluated; locked test reserved",
    })
    _atomic_json(out / "run.json", config)
    print(json.dumps(config, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
