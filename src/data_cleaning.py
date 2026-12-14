"""Phase 3: clean, validate and export an analysis-ready dataset."""
import json
import re

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from data_collection import OUTPUT_DIR, load_raw
from data_exploration import CHART_DIR, bar_chart, hidden_missing

CLEAN_PATH = OUTPUT_DIR / "cleaned_logistics_data.csv"
DATE_FORMATS = {                      # column -> format used in the source file
    "pq_first_sent_to_client_date": "%m/%d/%y",
    "po_sent_to_vendor_date": "%m/%d/%y",
    "scheduled_delivery_date": "%d-%b-%y",
    "delivered_to_client_date": "%d-%b-%y",
    "delivery_recorded_date": "%d-%b-%y",
}
NUMERIC_COLUMNS = ["unit_of_measure_per_pack", "line_item_quantity", "line_item_value",
                   "pack_price", "unit_price", "line_item_insurance_usd"]


def standardize_name(name):
    """'PO / SO #' -> 'po_so_number', 'Weight (Kilograms)' -> 'weight_kilograms'."""
    name = name.replace("#", " number ")
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def normalize_text(df):
    """Trim, collapse repeated spaces and repair one known encoding error."""
    changed = 0
    for col in df.columns:
        cleaned = (df[col].str.replace("Ã¸", "ø", regex=False)
                          .str.replace(r"\s+", " ", regex=True).str.strip())
        changed += int((cleaned != df[col]).sum())
        df[col] = cleaned
    return df, changed


def remove_exact_duplicates(df):
    """Drop rows that are identical in every column."""
    before = len(df)
    df = df.drop_duplicates().reset_index(drop=True)
    return df, before - len(df)


def handle_categories(df):
    """An unknown mode is not guessed; 'N/A' dosage means it does not apply."""
    df["shipment_mode"] = df["shipment_mode"].replace({"N/A": "Unknown", "": "Unknown"})
    df["dosage"] = df["dosage"].replace({"N/A": "Not Applicable", "": "Not Applicable"})
    return df


def convert_dates(df):
    """Parse dates; keep the reason for each empty date in a *_status column."""
    for col, fmt in DATE_FORMATS.items():
        original = df[col]
        parsed = pd.to_datetime(original, format=fmt, errors="coerce")
        if col.startswith(("pq_", "po_")):
            df[col + "_status"] = np.where(parsed.notna(), "Recorded", original)
        df[col] = parsed
    return df


def split_mixed_column(df, col):
    """Split a number/text column into value, status and referenced line ID.

    Referenced values are NOT copied: that would count one shipment's weight
    or freight several times.
    """
    original = df[col]
    value = pd.to_numeric(original, errors="coerce")
    reference = original.str.extract(r"ID#:\s*(\d+)")[0]
    status = np.where(value.notna(), "Recorded",
                      np.where(reference.notna(), "Recorded on another line", original))
    df[col] = value
    df[col + "_status"] = status
    df[col + "_ref_id"] = pd.to_numeric(reference).astype("Int64")
    return df


def convert_numbers(df):
    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["id"] = df["id"].astype(int)
    return df


def impute_insurance(df):
    """Insurance is a rate applied to commodity value, so estimate rate x value.

    Rate = median of the same delivery year (overall median if the year has none).
    """
    missing = df["line_item_insurance_usd"].isna()
    rate = df["line_item_insurance_usd"] / df["line_item_value"].where(df["line_item_value"] > 0)
    year = df["delivered_to_client_date"].dt.year
    yearly = rate.groupby(year).transform("median")
    df["insurance_imputed"] = missing
    estimate = (yearly.fillna(rate.median()) * df["line_item_value"]).round(2)
    df.loc[missing, "line_item_insurance_usd"] = estimate[missing]
    return df, int((missing & yearly.isna()).sum())


def add_features_and_flags(df):
    """Derived columns plus integrity flags. Suspicious rows are flagged, not deleted."""
    others = [c for c in df.columns if c != "id"]
    df["flag_possible_duplicate"] = df.duplicated(subset=others, keep=False)
    df["delivery_delay_days"] = (df["delivered_to_client_date"]
                                 - df["scheduled_delivery_date"]).dt.days
    df["delivered_on_time"] = df["delivery_delay_days"] <= 0
    df["flag_zero_value"] = (df["line_item_value"] == 0) | (df["pack_price"] == 0)
    df["flag_zero_weight"] = df["weight_kilograms"] == 0
    df["flag_date_order"] = (
        (df["delivery_recorded_date"] < df["delivered_to_client_date"])
        | (df["po_sent_to_vendor_date"] > df["delivered_to_client_date"])
        | (df["pq_first_sent_to_client_date"] > df["po_sent_to_vendor_date"]))
    return df


def integrity_checks(df):
    """Number of rows (or cells) breaking each rule."""
    value_gap = (df["line_item_value"] - df["line_item_quantity"] * df["pack_price"]).abs()
    unit_gap = (df["unit_price"] - df["pack_price"] / df["unit_of_measure_per_pack"]).abs()
    refs = pd.concat([df["weight_kilograms_ref_id"], df["freight_cost_usd_ref_id"]]).dropna()
    money = ["line_item_value", "pack_price", "unit_price", "line_item_insurance_usd",
             "weight_kilograms", "freight_cost_usd"]
    return {
        "Negative numeric values": int((df[money] < 0).sum().sum()),
        "Quantity not above zero": int((df["line_item_quantity"] <= 0).sum()),
        "Value differs from quantity x pack price (over 1% + $1)":
            int((value_gap > 0.01 * df["line_item_value"] + 1).sum()),
        "Unit price differs from pack price / pack size (over 0.011)": int((unit_gap > 0.011).sum()),
        "References pointing to a non-existent ID": int((~refs.isin(df["id"])).sum()),
        "Zero value or zero pack price (flagged)": int(df["flag_zero_value"].sum()),
        "Zero weight (flagged)": int(df["flag_zero_weight"].sum()),
        "Illogical date order (flagged)": int(df["flag_date_order"].sum()),
        "Rows in groups identical except ID (flagged)": int(df["flag_possible_duplicate"].sum()),
    }


def quality_chart(before, after):
    labels = ["Text placeholders in\nweight/freight/date", "Shipment mode\n'N/A'",
              "Blank insurance", "Spacing/encoding\nfaults"]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    for offset, values, name, color in [(-0.2, before, "Before", "#c0504d"),
                                        (0.2, after, "After", "#2e7d32")]:
        bars = ax.bar(x + offset, values, 0.4, label=name, color=color)
        ax.bar_label(bars, labels=[f"{v:,}" for v in values], fontsize=8)
    ax.set_xticks(x, labels, fontsize=9)
    ax.set_ylabel("Cells")
    ax.set_title("Dataset quality: before vs after")
    ax.legend()
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "04_quality_comparison.png", dpi=160)
    plt.close(fig)


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    raw = load_raw()
    df = raw.copy()
    df.columns = [standardize_name(c) for c in df.columns]

    df, text_fixes = normalize_text(df)
    df, removed = remove_exact_duplicates(df)
    df = handle_categories(df)
    df = convert_dates(df)
    for col in ["weight_kilograms", "freight_cost_usd"]:
        df = split_mixed_column(df, col)
    df = convert_numbers(df)
    blank_insurance = int(df["line_item_insurance_usd"].isna().sum())
    df, fallback_rows = impute_insurance(df)
    df = add_features_and_flags(df)

    # utf-8-sig keeps accented country names readable in Microsoft Excel
    df.to_csv(CLEAN_PATH, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")

    # Final validation: reload the saved file and test it
    reloaded = pd.read_csv(CLEAN_PATH, encoding="utf-8-sig", parse_dates=list(DATE_FORMATS))
    assert reloaded.shape == df.shape, "Reloaded shape differs"
    assert reloaded.duplicated().sum() == 0, "Duplicates remain"
    assert reloaded["id"].is_unique, "IDs are not unique"
    assert reloaded["line_item_insurance_usd"].notna().all(), "Insurance still missing"
    for col in DATE_FORMATS:
        assert pd.api.types.is_datetime64_any_dtype(reloaded[col]), f"{col} is not a date"
    for col in ["weight_kilograms", "freight_cost_usd"]:
        recorded = reloaded[col + "_status"] == "Recorded"
        assert (reloaded[col].notna() == recorded).all(), f"{col} status mismatch"

    nulls = df.isna().sum()[lambda s: s > 0].sort_values(ascending=False)
    main_nulls = nulls[~nulls.index.str.endswith("_ref_id")]
    original_names = {standardize_name(c): c for c in raw.columns}
    before = hidden_missing(raw)
    placeholder_before = int(sum(v for c, v in before.items()
                                 if "Date" in c or "Weight" in c or "Freight" in c))
    results = {
        "original_rows": len(raw), "original_columns": raw.shape[1],
        "cleaned_rows": len(df), "cleaned_columns": df.shape[1],
        "duplicates_removed": removed, "remaining_duplicates": int(df.duplicated().sum()),
        "text_cells_fixed": text_fixes,
        "insurance_imputed": blank_insurance, "insurance_overall_fallback": fallback_rows,
        "mode_unknown": int((df["shipment_mode"] == "Unknown").sum()),
        "dosage_not_applicable": int((df["dosage"] == "Not Applicable").sum()),
        "placeholder_before": placeholder_before,
        "remaining_nulls_all": int(df.isna().sum().sum()),
        "remaining_nulls_main": int(main_nulls.sum()),
        "remaining_nulls": nulls.astype(int).to_dict(),
        "late_lines": int((df["delivery_delay_days"] > 0).sum()),
        "on_time_percent": round(float(df["delivered_on_time"].mean() * 100), 2),
        "checks": integrity_checks(df),
        "weight_status": df["weight_kilograms_status"].value_counts().to_dict(),
        "freight_status": df["freight_cost_usd_status"].value_counts().to_dict(),
        "types": [[original_names[c], c, str(df[c].dtype)]
                  for c in ["id"] + list(DATE_FORMATS) + NUMERIC_COLUMNS
                  + ["weight_kilograms", "freight_cost_usd"]],
        "mode_summary": [
            {"mode": m, "lines": int(len(g)),
             "on_time": round(float(g["delivered_on_time"].mean() * 100), 1),
             "median_freight": round(float(g["freight_cost_usd"].median()), 2)}
            for m, g in df.groupby("shipment_mode")],
    }
    (OUTPUT_DIR / "cleaning_results.json").write_text(json.dumps(results, indent=2))

    row = "{:36}{:>10}{:>10}".format
    summary = ["CLEANING SUMMARY", "=" * 56, row("Metric", "Before", "After"),
               row("Rows", len(raw), len(df)),
               row("Columns", raw.shape[1], df.shape[1]),
               row("Blank/placeholder or null cells*", int(before.sum()), int(main_nulls.sum())),
               row("Exact duplicate rows", int(raw.duplicated().sum()),
                   results["remaining_duplicates"]),
               "* After = true nulls, each with a documented reason. Empty *_ref_id cells",
               "  are excluded because most lines have no cross-reference.",
               "", f"Duplicate rows removed: {removed}",
               f"Text cells fixed: {text_fixes}", f"Insurance values imputed: {blank_insurance}",
               f"Shipment mode set to Unknown: {results['mode_unknown']}",
               f"Dosage set to Not Applicable: {results['dosage_not_applicable']}",
               "", "REMAINING NULLS", nulls.to_string(), "", "INTEGRITY CHECKS"]
    summary += [f"{rule}: {count}" for rule, count in results["checks"].items()]
    summary.append("\nValidation after reload: PASSED")
    text = "\n".join(summary)
    print(text)
    (OUTPUT_DIR / "cleaning_summary.txt").write_text(text, encoding="utf-8")

    bar_chart(main_nulls, "Null values AFTER cleaning (reasons kept in status columns)",
              "Cells", "03_missing_after.png", "#2e7d32")
    quality_chart([placeholder_before, int((raw["Shipment Mode"] == "N/A").sum()),
                   int((raw["Line Item Insurance (USD)"] == "").sum()), text_fixes],
                  [0, 0, 0, 0])
    bar_chart(df["shipment_mode"].value_counts(), "Shipment lines by mode (cleaned)",
              "Shipment lines", "05_shipment_mode_clean.png")
    bar_chart(df["country"].value_counts().head(10), "Top 10 destination countries",
              "Shipment lines", "06_top_countries.png")
    yearly = df.groupby(df["delivered_to_client_date"].dt.year)["delivered_on_time"].mean() * 100
    fig, ax = plt.subplots(figsize=(8.5, 4))
    ax.plot(yearly.index, yearly.values, marker="o", color="#1f4e79")
    ax.set(title="On-time delivery rate by delivery year", ylabel="% of lines", ylim=(0, 105))
    ax.set_xticks(yearly.index)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "07_on_time_by_year.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
