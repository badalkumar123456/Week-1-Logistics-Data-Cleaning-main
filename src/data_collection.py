"""Phase 1: download (if needed), verify and load the raw logistics dataset."""
import hashlib
import io
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]          # project folder
RAW_PATH = ROOT / "dataset" / "original_dataset.csv"
OUTPUT_DIR = ROOT / "output"

# Public copy of the USAID file, pinned to one commit so the content cannot change.
DOWNLOAD_URL = ("https://raw.githubusercontent.com/MatheusNelvam/DB2-RDF-Project/"
                "8544e38cda337e6b5871a955ebd01882030221c2/"
                "SCMS_Delivery_History_Dataset%28ORIGINAL%29.csv")
EXPECTED_SHA256 = "918b992dd3e8d4b64d2a727b2c4ea607603d0c58f19484e73f7b78528c6a8673"


def ensure_dataset():
    """Download the CSV if it is missing, then verify its SHA-256 fingerprint."""
    if not RAW_PATH.exists():
        RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
        print("Downloading dataset...")
        urllib.request.urlretrieve(DOWNLOAD_URL, RAW_PATH)
    digest = hashlib.sha256(RAW_PATH.read_bytes()).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError(f"Dataset checksum mismatch: {digest}")
    return RAW_PATH


def load_raw():
    """Load every cell as text, so that placeholders such as 'N/A' stay visible."""
    return pd.read_csv(ensure_dataset(), dtype=str, keep_default_na=False,
                       encoding="utf-8-sig")


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    ensure_dataset()
    df = pd.read_csv(RAW_PATH, encoding="utf-8-sig")  # default pandas type detection

    buffer = io.StringIO()
    df.info(buf=buffer, memory_usage="deep")
    sections = {
        "FIRST FIVE RECORDS": df.head().T.to_string(),
        "LAST FIVE RECORDS": df.tail().T.to_string(),
        "SHAPE": f"Rows: {len(df):,}  Columns: {df.shape[1]}",
        "COLUMN NAMES": "\n".join(df.columns),
        "DATA TYPES": df.dtypes.to_string(),
        "MEMORY USAGE": f"{df.memory_usage(deep=True).sum() / 1024**2:.2f} MB",
        "DATAFRAME INFO": buffer.getvalue(),
    }
    text = "\n\n".join(f"=== {title} ===\n{body}" for title, body in sections.items())
    print(text)
    (OUTPUT_DIR / "collection_info.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
