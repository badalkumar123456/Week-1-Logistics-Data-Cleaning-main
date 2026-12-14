"""Phase 2: explore the raw data BEFORE changing anything."""
import json

import matplotlib
matplotlib.use("Agg")                      # save charts without opening a window
import matplotlib.pyplot as plt
import pandas as pd

from data_collection import OUTPUT_DIR, RAW_PATH, ROOT, load_raw

CHART_DIR = ROOT / "screenshots"
# Text values that really mean "there is no usable value in this cell".
EXACT_PLACEHOLDERS = ["", "N/A", "N/A - From RDC", "Pre-PQ Process", "Date Not Captured",
                      "Weight Captured Separately", "Freight Included in Commodity Cost",
                      "Invoiced Separately"]
REFERENCE_PATTERN = r"^See (?:ASN|DN)-"     # e.g. "See ASN-93 (ID#:1281)"
# Columns where placeholders matter (identifier columns keep their text labels).
VALUE_COLUMNS = ["Shipment Mode", "Dosage", "PQ First Sent to Client Date",
                 "PO Sent to Vendor Date", "Weight (Kilograms)", "Freight Cost (USD)",
                 "Line Item Insurance (USD)"]


def hidden_missing(raw):
    """Count blank or placeholder cells per column."""
    counts = {}
    for col in VALUE_COLUMNS:
        is_missing = raw[col].isin(EXACT_PLACEHOLDERS) | raw[col].str.match(REFERENCE_PATTERN)
        counts[col] = int(is_missing.sum())
    return pd.Series(counts).sort_values(ascending=False)


def bar_chart(series, title, xlabel, filename, color="#1f4e79"):
    """Save a horizontal bar chart with value labels."""
    CHART_DIR.mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(8.5, 0.45 * len(series) + 1.6))
    data = series.sort_values()
    bars = ax.barh(data.index.astype(str), data.values, color=color)
    ax.bar_label(bars, labels=[f"{int(v):,}" for v in data.values], padding=3, fontsize=9)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel(xlabel)
    ax.set_xlim(0, max(data.max() * 1.15, 1))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHART_DIR / filename, dpi=160)
    plt.close(fig)


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    raw = load_raw()
    default = pd.read_csv(RAW_PATH, encoding="utf-8-sig")
    placeholders = hidden_missing(raw)
    default_missing = default.isna().sum()[lambda s: s > 0]

    stats = {
        "rows": len(raw), "columns": raw.shape[1],
        "default_missing_total": int(default.isna().sum().sum()),
        "default_missing": default_missing.to_dict(),
        "placeholder_missing_total": int(placeholders.sum()),
        "placeholder_missing": placeholders.to_dict(),
        "exact_duplicates": int(raw.duplicated().sum()),
        "duplicates_ignoring_id": int(raw.drop(columns="ID").duplicated().sum()),
        "duplicate_ids": int(raw["ID"].duplicated().sum()),
        "memory_mb": round(default.memory_usage(deep=True).sum() / 1024**2, 2),
        "countries": int(raw["Country"].nunique()),
        "vendors": int(raw["Vendor"].nunique()),
    }

    numeric = default.select_dtypes("number").drop(columns="ID").describe().T
    lines = [
        "=== DIMENSIONS ===", f"{stats['rows']} rows x {stats['columns']} columns",
        "\n=== MISSING (pandas default detection) ===", default_missing.to_string(),
        "\n=== BLANK / PLACEHOLDER VALUES (count, percent) ===",
        pd.DataFrame({"count": placeholders,
                      "percent": (placeholders / len(raw) * 100).round(2)}).to_string(),
        "\n=== DUPLICATES ===",
        f"Exact: {stats['exact_duplicates']}; ignoring ID: {stats['duplicates_ignoring_id']}",
        "\n=== UNIQUE VALUES ===", raw.nunique().to_string(),
        "\n=== NUMERIC STATISTICS ===", numeric.round(2).to_string(),
        "\n=== CATEGORY DISTRIBUTIONS ===",
    ]
    for col in ["Shipment Mode", "Fulfill Via", "Product Group", "Vendor INCO Term", "Country"]:
        lines.append(f"\n{raw[col].value_counts().head(10).to_string()}")
    text = "\n".join(lines)
    print(text)
    (OUTPUT_DIR / "exploration_results.txt").write_text(text, encoding="utf-8")
    (OUTPUT_DIR / "exploration_stats.json").write_text(json.dumps(stats, indent=2))

    bar_chart(placeholders, "Missing / placeholder values BEFORE cleaning",
              "Cells", "01_missing_before.png", "#c0504d")
    bar_chart(raw["Shipment Mode"].value_counts(), "Shipment lines by mode (raw)",
              "Shipment lines", "02_shipment_mode_raw.png")


if __name__ == "__main__":
    main()
