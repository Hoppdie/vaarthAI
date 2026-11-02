"""Export logged utterances as a HuggingFace-datasets-ready JSONL manifest.

Usage:  python -m vaarthai_sidecar.export [--data-dir DIR] [--out manifest.jsonl]

Reference-text hierarchy (docs/FINETUNING.md): corrected > unflagged raw.
Flagged-but-uncorrected rows are excluded from training and written to a
separate eval manifest instead.
"""

import argparse
import json
import sqlite3
from pathlib import Path


def main() -> None:
    default_data = Path(__file__).resolve().parent.parent.parent / "data"
    ap = argparse.ArgumentParser(prog="vaarthai-export")
    ap.add_argument("--data-dir", default=str(default_data))
    ap.add_argument("--out", default=None, help="output path (default: <data-dir>/manifest.jsonl)")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    out_path = Path(args.out) if args.out else data_dir / "manifest.jsonl"
    eval_path = out_path.with_name(out_path.stem + "_eval_only" + out_path.suffix)

    db_path = data_dir / "vaarthai.db"
    if not db_path.exists():  # connect() would silently create an empty db
        raise SystemExit(f"no utterance database at {db_path}")
    db = sqlite3.connect(db_path)
    try:
        rows = db.execute(
            "SELECT id, audio_path, raw_transcript, corrected_transcript, flagged, edited,"
            " confidence, language, duration_s FROM utterances ORDER BY timestamp"
        ).fetchall()
    finally:
        db.close()

    n_train = n_eval = 0
    with open(out_path, "w", encoding="utf-8") as f_train, open(eval_path, "w", encoding="utf-8") as f_eval:
        for (uid, audio, raw, corrected, flagged, edited, conf, lang, dur) in rows:
            record = {
                "id": uid,
                "audio": str(data_dir / audio),
                "duration_s": dur,
                "language": lang,
                "confidence": conf,
            }
            if corrected:
                record["text"] = corrected
                record["weight"] = 2.0  # user-corrected pairs matter most
                f_train.write(json.dumps(record, ensure_ascii=False) + "\n")
                n_train += 1
            elif not flagged:
                record["text"] = raw
                record["weight"] = 1.0
                f_train.write(json.dumps(record, ensure_ascii=False) + "\n")
                n_train += 1
            else:
                record["text"] = raw  # known-bad model output, eval only
                f_eval.write(json.dumps(record, ensure_ascii=False) + "\n")
                n_eval += 1

    print(f"train manifest: {out_path} ({n_train} rows)")
    print(f"eval-only manifest: {eval_path} ({n_eval} rows)")


if __name__ == "__main__":
    main()
