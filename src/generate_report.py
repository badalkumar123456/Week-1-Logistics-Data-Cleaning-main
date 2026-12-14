"""Build reports/Week_1_Final_Report.docx from the results saved by the pipeline."""
import inspect
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

import data_cleaning as dc
import data_collection as col
import data_exploration as ex

ROOT = col.ROOT
REPORT = ROOT / "reports" / "Week_1_Final_Report.docx"
E = json.loads((col.OUTPUT_DIR / "exploration_stats.json").read_text())
R = json.loads((col.OUTPUT_DIR / "cleaning_results.json").read_text())
BLUE = RGBColor(0x1F, 0x4E, 0x79)
N = lambda v: f"{v:,}"


def shade(element, color):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), color)
    element.append(shd)


def field(paragraph, instruction):
    run = paragraph.add_run()
    for kind in ("begin", None, "separate", "text", "end"):
        if kind is None:
            node = OxmlElement("w:instrText")
            node.text = instruction
        elif kind == "text":
            node = OxmlElement("w:t")
            node.text = "1"
        else:
            node = OxmlElement("w:fldChar")
            node.set(qn("w:fldCharType"), kind)
        run._r.append(node)


def build(pages):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(1))
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.1
    for name, size in (("Heading 1", 16), ("Heading 2", 13)):
        style = doc.styles[name]
        style.font.name, style.font.size, style.font.color.rgb = "Calibri", Pt(size), BLUE
        fonts = style.element.rPr.rFonts
        for key in list(fonts.attrib):
            del fonts.attrib[key]
        fonts.set(qn("w:ascii"), "Calibri")
        fonts.set(qn("w:hAnsi"), "Calibri")

    def para(text, **kw):
        p = doc.add_paragraph(text, **kw)
        return p

    def bullets(items):
        for item in items:
            para(item, style="List Bullet")

    headings = []

    def h1(text):
        headings.append(f"{len(headings) + 1}. {text}")
        doc.add_heading(headings[-1], 1)

    def h2(text):
        doc.add_heading(text, 2)

    def table(rows, widths):
        t = doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Table Grid"
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                cell = t.cell(i, j)
                cell.width = Inches(widths[j])
                cell.text = str(value)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.runs[0].font.size = Pt(9)
                if i == 0:
                    p.runs[0].bold = True
                    shade(cell._tc.get_or_add_tcPr(), "D9E5F3")
        header = OxmlElement("w:tblHeader")
        t.rows[0]._tr.get_or_add_trPr().append(header)
        para("")

    def code(text):
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        run = p.add_run(text.rstrip())
        run.font.name, run.font.size = "Consolas", Pt(8)
        shade(p._p.get_or_add_pPr(), "F2F2F2")

    def figure(filename, caption):
        doc.add_picture(str(ROOT / "screenshots" / filename), width=Inches(5.8))
        doc.paragraphs[-1].paragraph_format.keep_with_next = True
        c = para(caption)
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.runs[0].italic = True
        c.runs[0].font.size = Pt(9)

    # ---------- cover ----------
    for text, size, bold, space in [
            ("Logistics Data Science Analyst Internship", 16, False, 90),
            ("YUVA Intern", 13, False, 4),
            ("Week 1: Data Collection and Cleaning Strategies in Logistics", 26, True, 40),
            ("Student Name: Daem Anas", 14, True, 90),
            ("Domain: Logistics Data Science", 12, False, 8),
            ("Technology: Python, Pandas, NumPy, Matplotlib, python-docx", 12, False, 8),
            ("Submission Date: 8 December 2026", 12, False, 8)]:
        p = para("")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(space)
        run = p.add_run(text)
        run.font.size, run.bold = Pt(size), bold
        run.font.color.rgb = BLUE
    p = para("")
    p.add_run().add_break(WD_BREAK.PAGE)

    # ---------- header / footer (not on cover) ----------
    sec.different_first_page_header_footer = True
    sec.header.paragraphs[0].text = "Week 1: Logistics Data Collection and Cleaning | Daem Anas"
    sec.header.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    foot = sec.footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    foot.add_run("Page ")
    field(foot, "PAGE")

    # ---------- table of contents ----------
    title = para("")
    r = title.add_run("Table of Contents")
    r.font.size, r.bold, r.font.color.rgb = Pt(16), True, BLUE
    toc_anchor = para("")

    h1_break = lambda: doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)
    h1_break()

    h1("Abstract")
    para(f"This project applies data collection and cleaning methods to a real public logistics "
         f"dataset of {N(E['rows'])} shipment lines and {E['columns']} columns. Default Pandas "
         f"loading reports {N(E['default_missing_total'])} missing cells, but inspecting the raw text "
         f"shows {N(E['placeholder_missing_total'])} blank or placeholder cells in seven columns. "
         f"A reproducible Python pipeline converts these to typed values with documented reasons, "
         f"validates the result and exports an analysis-ready table of {N(R['cleaned_rows'])} rows "
         f"and {R['cleaned_columns']} columns.")

    h1("Introduction")
    para("Logistics decisions depend on records produced by many parties: buyers, vendors, carriers, "
         "warehouses and field offices. Each records information differently, so the combined data "
         "often mixes numbers with notes, uses several date formats and leaves gaps. Analysis built "
         "on such data can give wrong costs or delivery performance. This report shows how those "
         "problems were found and handled, and why each method was chosen.")

    h1("Project Objectives")
    bullets(["Collect a legitimate public logistics dataset using Python.",
             "Explore its structure and measure missing values and duplicates.",
             "Normalise column names, text, dates and numeric types.",
             "Protect data integrity without inventing information.",
             "Produce a validated, analysis-ready dataset and document the method."])

    h1("Logistics Data and Its Importance")
    para("Shipment data records what moved, where, how, when and at what cost. Delivery dates measure "
         "service reliability; shipment mode and weight explain freight cost; vendor and country "
         "fields support procurement and network planning; and insurance and line values describe "
         "the goods at risk. A wrong or silently filled value in any of these changes the conclusion, "
         "which is why cleaning comes before analysis or modelling.")

    h1("Dataset Selection and Source")
    table([["Item", "Detail"],
           ["Dataset name", "Supply Chain Shipment Pricing Data (SCMS Delivery History)"],
           ["Publisher", "United States Agency for International Development (USAID)"],
           ["Original source", "https://data.usaid.gov/d/a3rc-nmf6"],
           ["Catalogue record", "https://data.amerigeoss.org/dataset/supply-chain-shipment-pricing-data"],
           ["Downloaded copy", "https://github.com/MatheusNelvam/DB2-RDF-Project"],
           ["Format and size", f"CSV, {N(E['rows'])} rows x {E['columns']} columns"],
           ["Coverage", f"{E['countries']} destination countries, {E['vendors']} vendor values"]],
          [1.6, 4.6])
    para("Description: antiretroviral and HIV laboratory commodity shipments (with a small number of "
         "malaria items) supplied to supported countries, including prices and supply chain costs.")
    para("Selection rationale: it is real government logistics data in CSV form; it contains shipment "
         "modes, five date fields, locations, weight, freight and insurance; and it has genuine quality "
         "problems, so the cleaning work is meaningful.")
    table([["Column group", "Columns"],
           ["Identifiers", "ID, Project Code, PQ #, PO / SO #, ASN/DN #"],
           ["Route and terms", "Country, Managed By, Fulfill Via, Vendor INCO Term, Shipment Mode"],
           ["Dates", "PQ First Sent, PO Sent, Scheduled Delivery, Delivered, Delivery Recorded"],
           ["Product", "Product Group, Sub Classification, Vendor, Item Description, Molecule/Test Type, "
                       "Brand, Dosage, Dosage Form, Manufacturing Site, First Line Designation"],
           ["Quantity and cost", "Unit of Measure, Quantity, Line Item Value, Pack Price, Unit Price, "
                                 "Weight, Freight Cost, Insurance"]], [1.6, 4.6])
    para("Licence and usage: the dataset page lists Creative Commons Attribution-NoDerivatives 4.0, "
         "while the catalogue's access note mentions a CC BY licence. Because these differ, the "
         "stricter terms are followed: the source is credited, the raw file is kept unmodified, and "
         "the cleaned CSV is used for this coursework but excluded from the public repository.")
    para("Provenance check: the official portal could not be used for the download, so a public copy "
         "was used. It was compared cell by cell with a second public copy "
         "(https://github.com/Tanzil-Ali-Rizvi/supply-chain-shipment-analyzer). Shape and column names "
         "matched; differences were limited to year formatting in two date columns, character encoding "
         "of Côte d'Ivoire and one manufacturing-site name. This supports, but cannot prove, that the "
         "copy matches the official release.")

    h1("Data Collection Methodology")
    bullets(["The script downloads the CSV from a pinned Git commit if it is not already present.",
             "A SHA-256 checksum stops the pipeline if the file differs.",
             "Pandas loads the data and the script prints the first and last five rows, shape, column "
             "names, data types and memory usage, saved to output/collection_info.txt.",
             "For cleaning, every cell is loaded as text so that values such as 'N/A' are not "
             "silently converted."])
    para(f"Observed memory usage with default loading: {E['memory_mb']} MB.")

    h1("Tools and Technologies Used")
    table([["Tool", "Purpose"], ["Python", "Pipeline language"],
           ["Pandas", "Loading, profiling, cleaning and export"],
           ["NumPy", "Conditional status columns"], ["Matplotlib", "Charts"],
           ["hashlib, urllib, pathlib, re, json", "Checksum, download, paths, patterns, results"],
           ["python-docx", "This report"]], [2.6, 3.6])

    h1("Project Folder Structure")
    code("Week-1-Logistics-Data-Cleaning/\n  dataset/original_dataset.csv\n  output/cleaned_logistics_data.csv, "
         "cleaning_summary.txt, logs\n  src/data_collection.py, data_exploration.py,\n      data_cleaning.py, "
         "generate_report.py\n  reports/Week_1_Final_Report.docx, submission_description.txt\n  screenshots/ "
         "(charts)\n  README.md  requirements.txt  .gitignore  .gitattributes")

    h1("Data Exploration and Initial Findings")
    table([["Column", "Missing (default load)", "Blank or placeholder", "Percent of rows"]] +
          [[c, N(E["default_missing"].get(c, 0)), N(v), f"{v / E['rows']:.2%}"]
           for c, v in E["placeholder_missing"].items()], [2.5, 1.3, 1.3, 1.1])
    para(f"Exact duplicate rows: {E['exact_duplicates']}. Duplicate IDs: {E['duplicate_ids']}. Rows that "
         f"repeat another row in everything except ID: {E['duplicates_ignoring_id']}.")
    figure("01_missing_before.png", "Figure 1. Missing and placeholder values before cleaning")
    figure("02_shipment_mode_raw.png", "Figure 2. Raw shipment mode distribution")
    h2("Execution output (excerpt)")
    explored = (col.OUTPUT_DIR / "exploration_results.txt").read_text(encoding="utf-8")
    code(explored[explored.index("=== NUMERIC"):explored.index("=== CATEGORY")])

    h1("Data Quality Issues Identified")
    table([["Issue", "Evidence", "Risk"],
           ["Text inside numeric columns", "Weight and freight contain notes and references",
            "Cannot sum or average"],
           ["Text inside date columns", "'Pre-PQ Process', 'Date Not Captured', 'N/A - From RDC'",
            "Cannot compute lead time"],
           ["Two date styles", "11/18/09 and 2-Jun-06", "Wrong parsing"],
           ["Spacing and encoding", f"{R['text_cells_fixed']} cells", "Split categories"],
           ["Blank insurance", N(R["insurance_imputed"]) + " rows", "Understated totals"],
           ["Suspicious records", "Zero values, zero weight, illogical date order", "Distorted metrics"]],
          [1.7, 3.0, 1.5])

    h1("Data Cleaning Methodology")
    h2("Missing values")
    table([["Field", "Strategy", "Why"],
           ["Shipment Mode", f"'Unknown' ({N(R['mode_unknown'])})", "Using the mode (Air) would invent routes"],
           ["Dosage", f"'Not Applicable' ({N(R['dosage_not_applicable'])})", "These rows are test kits"],
           ["Insurance", f"Yearly median rate x value ({N(R['insurance_imputed'])})",
            "The source describes insurance as a rate on commodity cost"],
           ["Weight, freight", "Null plus status and reference ID",
            "Averages would invent cost; copying references would double count"],
           ["PQ and PO dates", "Null plus status", "A date cannot be reasonably guessed"]], [1.4, 2.2, 2.6])
    para(f"{R['insurance_overall_fallback']} insurance estimates fall in a year with no recorded rate and "
         "use the overall median; these are the least certain. Every estimate has insurance_imputed = True. "
         "No rows were dropped for missing values.")
    h2("Duplicate records")
    para(f"Exact duplicates were checked and removed by rule; {R['duplicates_removed']} were found. Rows "
         "identical except for ID may be genuine separate shipment lines, so they are flagged, not deleted.")
    h2("Data type correction")
    table([["Original column", "New name", "Type (before: text)"]] + R["types"], [2.1, 2.7, 1.4])
    h2("Date normalisation")
    para("Each date column is parsed with its explicit source format and saved as YYYY-MM-DD. Explicit "
         "formats avoid day and month confusion. CSV does not store types, so use parse_dates when reloading.")
    h2("Text normalisation")
    para("Column names are converted to snake_case. Repeated or surrounding spaces are removed and one "
         "garbled character in a manufacturer address is repaired. Letter case is left as supplied so that "
         "brand and company names are not altered.")
    h2("Invalid data handling")
    table([["Rule", "Count"]] + [[k, v] for k, v in R["checks"].items()], [5.0, 1.2])
    para("Flagged rows are kept because the dataset alone cannot show whether they are errors; for example, "
         "a zero price may be a donated item. An analyst can filter on the flag columns.")

    h1("Python Implementation")
    para("The snippets below are read directly from the project source files. Docstrings and comments "
         "explain intent; the notes explain how each function works.")
    snippets = [
        (col.ensure_dataset, "Downloads only when needed, then compares the file fingerprint."),
        (col.load_raw, "keep_default_na=False preserves 'N/A' and blanks as text."),
        (ex.hidden_missing, "Combines an exact placeholder list with a pattern for 'See ASN/DN' notes."),
        (dc.standardize_name, "A regular expression replaces symbols and spaces with underscores."),
        (dc.normalize_text, "Cleans every column and counts how many cells changed."),
        (dc.remove_exact_duplicates, "Returns the table and the number of rows removed."),
        (dc.handle_categories, "Gives missing categories a meaningful label."),
        (dc.convert_dates, "Non-dates become null, and the original reason moves to a status column."),
        (dc.split_mixed_column, "Separates number, explanation and referenced ID."),
        (dc.impute_insurance, "Computes a rate per row, takes the yearly median and applies it to gaps."),
        (dc.add_features_and_flags, "Adds delay measures and flags without deleting records."),
    ]
    for function, note in snippets:
        h2(function.__name__ + "()")
        para(note)
        code(inspect.getsource(function))
    para("The remaining functions convert numeric types (convert_numbers), count rule violations "
         "(integrity_checks), draw charts (bar_chart, quality_chart) and run each stage (main). After "
         "saving, main() reloads the CSV and asserts its shape, unique IDs, date types, filled insurance "
         "and consistency between values and status columns.")

    h1("Before-and-After Comparison")
    table([["Metric", "Before", "After"],
           ["Rows", N(R["original_rows"]), N(R["cleaned_rows"])],
           ["Columns", R["original_columns"], R["cleaned_columns"]],
           ["Exact duplicates", E["exact_duplicates"], R["remaining_duplicates"]],
           ["Blank/placeholder cells (7 columns)", N(E["placeholder_missing_total"]), "0 text placeholders"],
           ["True nulls in analysis columns", f"{N(E['default_missing_total'])} (default load)",
            N(R["remaining_nulls_main"])],
           ["Blank insurance", N(R["insurance_imputed"]), 0],
           ["Spacing/encoding faults", R["text_cells_fixed"], 0]], [2.8, 1.7, 1.7])
    para(f"The null count after cleaning is higher than the default-load figure on purpose: notes that "
         f"looked like data are now recognised as missing. The reference-ID columns are also empty on most "
         f"lines (total nulls including them: {N(R['remaining_nulls_all'])}). New columns hold statuses, "
         "references, delivery measures and quality flags.")
    code((col.OUTPUT_DIR / "cleaning_summary.txt").read_text(encoding="utf-8"))

    h1("Data Visualization and Interpretation")
    figure("03_missing_after.png", "Figure 3. Remaining nulls, all in weight, freight and quotation/order dates")
    figure("04_quality_comparison.png", "Figure 4. Placeholders become typed nulls (not filled values); other faults are resolved")
    figure("05_shipment_mode_clean.png", "Figure 5. Air is the most frequent mode")
    figure("06_top_countries.png", "Figure 6. Top destination countries by shipment lines")
    figure("07_on_time_by_year.png", "Figure 7. On-time rate by year (2006 and 2015 may be partial years)")
    table([["Mode", "Lines", "On time %", "Median recorded freight (USD)"]] +
          [[m["mode"], N(m["lines"]), m["on_time"], N(m["median_freight"])] for m in R["mode_summary"]],
          [1.5, 1.1, 1.1, 2.5])
    para("These are descriptive figures. Differences between modes do not show cause, since shipment size, "
         "route and product differ, and freight medians use only lines with a recorded value.")

    h1("Challenges Encountered")
    bullets(["Default loading hid the true extent of missing information.",
             "Freight and weight were often recorded on a different line.",
             "Date columns used different formats and contained notes.",
             "The two published licence statements did not agree.",
             "A direct download from the official portal was not available."])

    h1("Solutions and Rationale")
    table([["Challenge", "Solution", "Rationale"],
           ["Hidden missing values", "Load as text and list placeholders", "Measure before changing"],
           ["Cross-line references", "Keep reference ID", "Avoids double counting"],
           ["Mixed dates", "Explicit formats and status", "Accurate and explainable"],
           ["Licence conflict", "Follow stricter terms", "Lower legal risk"],
           ["No official download", "Pinned copy, checksum, second-copy comparison",
            "Reproducible and traceable"]], [1.7, 2.4, 2.1])

    h1("Results and Outcomes")
    para(f"All {N(R['cleaned_rows'])} records were retained. The output has typed dates and numbers, "
         f"documented missingness and quality flags, and passed reload validation. {N(R['late_lines'])} lines "
         f"were delivered after the scheduled date, so {R['on_time_percent']}% were on time or early. "
         "The arithmetic checks on value and unit price found no violations.")

    h1("Limitations and Future Improvements")
    bullets(["The data is historical (deliveries from 2006 to 2015) and does not describe current operations.",
             "The publisher cautions that country or product conclusions on lead times and line-level moving "
             "costs will not be accurate.",
             "Insurance estimates are approximations.",
             "Next: group lines by shipment to allocate freight and weight correctly.",
             "Next: add automated tests and a schema check, and analyse delay factors."])

    h1("Learning Outcomes")
    bullets(["Missing data can hide inside valid-looking text.",
             "The right treatment depends on why a value is missing.",
             "Flagging is often safer than deleting.",
             "Checksums, scripts and validation make work reproducible.",
             "Dataset licences affect what may be published."])

    h1("Conclusion")
    para("The project turned a mixed-format shipment file into a structured, validated dataset without "
         "discarding records or hiding uncertainty. The main lesson is to understand the meaning of each "
         "gap before cleaning it. The output is ready for descriptive analysis, provided the status and "
         "flag columns are respected.")

    h1("References and Dataset Sources")
    for ref in ["USAID. Supply Chain Shipment Pricing Data. https://data.usaid.gov/d/a3rc-nmf6",
                "AmeriGEOSS DataHub catalogue record. https://data.amerigeoss.org/dataset/supply-chain-shipment-pricing-data",
                "Downloaded copy. https://github.com/MatheusNelvam/DB2-RDF-Project",
                "Comparison copy. https://github.com/Tanzil-Ali-Rizvi/supply-chain-shipment-analyzer",
                "CC BY-ND 4.0 licence. https://creativecommons.org/licenses/by-nd/4.0/",
                "pandas documentation. https://pandas.pydata.org/docs/",
                "Matplotlib documentation. https://matplotlib.org/stable/",
                "python-docx documentation. https://python-docx.readthedocs.io/"]:
        para(ref, style="List Number")

    # fill the contents list (page numbers measured from a first render)
    for i, heading in enumerate(headings):
        p = toc_anchor.insert_paragraph_before(f"{heading}\t{pages.get(heading, '')}")
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(6.2), 2, 1)   # right, dot leader
    doc.save(REPORT)
    return headings


def measure_pages(headings):
    """Find each heading's page using LibreOffice, if it is installed."""
    if not (shutil.which("soffice") and shutil.which("pdftotext")):
        return {}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(REPORT)],
                       check=True, capture_output=True)
        pdf = Path(tmp) / (REPORT.stem + ".pdf")
        text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True,
                              capture_output=True, text=True).stdout.split("\f")
    pages = {}
    for number, page in enumerate(text, 1):
        for line in page.splitlines():
            for heading in headings:
                if line.strip() == heading:
                    pages[heading] = number
    return pages


if __name__ == "__main__":
    found = measure_pages(build({}))
    build(found)
    print(f"Saved {REPORT} ({len(found)} contents entries paginated)")
