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

MAX_CLIP_S = 30  # Whisper's window


def main() -> None:
    from vaarthai_app.settings import data_dir as app_data_dir

    default_data = app_data_dir()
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
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='utterances'").fetchone():
            raise SystemExit(f"{db_path} holds no recordings")
        rows = db.execute(
            "SELECT id, audio_path, raw_transcript, corrected_transcript, flagged, edited,"
            " confidence, language, duration_s FROM utterances ORDER BY timestamp"
        ).fetchall()
    finally:
        db.close()

    n_train = n_eval = n_missing = n_long = 0
    with open(out_path, "w", encoding="utf-8") as f_train, open(eval_path, "w", encoding="utf-8") as f_eval:
        for (uid, audio, raw, corrected, flagged, edited, conf, lang, dur) in rows:
            audio = Path(audio.replace("\\", "/"))
            if not (data_dir / audio).exists():
                n_missing += 1
                continue
            if dur and dur > MAX_CLIP_S:
                n_long += 1  # Whisper trains on 30 s; the rest of the text would have no audio
                continue
            record = {
                "id": uid,
                "audio": audio.as_posix(),  # relative to the data folder, so the set can be moved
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
    if n_missing or n_long:
        print(f"left out: {n_missing} without their audio, {n_long} longer than {MAX_CLIP_S} s")


if __name__ == "__main__":
    main()
