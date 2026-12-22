
# EU GARAN Label Generator

**Automated SVG label generation, validation and reporting using Python.**

A Python-based application for generating EU GARAN commercial durability guarantee labels from Excel datasets.

The tool automates SVG template modification, performs browser-based typography and layout validation, and produces structured Excel processing reports.

Built to reduce repetitive manual editing, improve consistency and provide technical verification throughout the label-generation workflow.

**Project details**

- **Version:** 1.0
- **Language:** Python
- **Development environment:** Windows / Python 3.14
- **Development approach:** AI-assisted software development
- **Status:** Functional implementation with automated validation

> **Important:** The application performs technical validation against implemented rules. A successful result does not constitute official EU regulatory certification, confirmation of product eligibility or final print-production approval.

---

## 1. Project Overview

### The Problem

Preparing EU GARAN labels for multiple products involves repetitive editing of SVG templates.

Each label must contain the appropriate product information while retaining the original graphical elements, typography and template layout.

Manual editing introduces several risks:

- Incorrect or inconsistent product information
- Accidental modifications to original SVG artwork
- Inconsistent text positioning
- Font rendering differences across applications
- Undetected layout errors
- Limited traceability of processing failures

### The Solution

The EU GARAN Label Generator provides an automated workflow using Python.

Product information is imported from an Excel workbook. The application validates input records, generates the SVG variants, checks relevant technical properties and produces processing reports.

The original SVG templates are used as the visual reference rather than recreating the artwork.

### Project Objectives

1. Automate repetitive label-generation tasks.
2. Process multiple product records from Excel.
3. Separate data processing, validation, SVG generation and reporting.
4. Preserve fixed SVG artwork and typography.
5. Check rendered text geometry.
6. Detect unexpected font substitutions.
7. Record processing outcomes.
8. Establish a repeatable technical validation workflow.

---

## 2. Key Features

### Excel-Based Batch Processing

- Reads product information from `.xlsx` workbooks.
- Supports multiple products in one execution.
- Validates product records before SVG generation.
- Records processing outcomes.

### Three SVG Variants

| Variant | Description | Intended Use |
|---|---|---|
| Colour | Full-colour GARAN label | Print and digital |
| Black & White | Monochrome GARAN label | Print and digital |
| Nested Display | Compact GARAN display | Digital |

### Controlled SVG Editing

The generator modifies designated editable fields.

| Editable Field | Colour | Black & White | Nested |
|---|:---:|:---:|:---:|
| Brand/Trademark | Yes | Yes | No |
| Model identifier | Yes | Yes | No |
| Warranty duration (XX) | Yes | Yes | Yes |

Fixed graphics, QR codes, calendar elements and typography declarations are preserved.

### Input Validation

The application checks product information and, for full input, GARAN eligibility confirmation fields.

It also implements a project-specific warranty-duration policy:

**Only whole-number warranty durations of at least three years are accepted.**

Accepted examples: `3`, `5`, `10`, `15`, `20`.

Rejected examples: `2`, `2.5`, `4,5`, `5.5`.

This integer-only rule is a project-specific business decision and should not be interpreted as a universal EU legal restriction.

### Typography and Layout Validation

Checks include:

- Inter font family
- Font sizes and CSS font weights
- Variable-font settings, including `wght 800`
- Letter spacing
- Rendered font selection
- SVG text geometry
- Horizontal positioning
- Configured safety regions
- Template structural integrity

### Processing Reports

Each run creates one filterable Excel report with totals and seven columns: Code, Brand, Model, Warranty Years, Status, Failure Reason and Date. Failed input rows retain their submitted values. Reports contain no hyperlinks.

---

## 3. Example Output

These older examples use fictional data and predate the calendar alignment change. Regenerate the demo workbook for the current placement.

### Colour and Black & White Labels

| Colour Label | Black & White Label |
|:---:|:---:|
| ![GARAN Colour Label](assets/examples/garan-colour.svg) | ![GARAN Black and White Label](assets/examples/garan-black-white.svg) |

### Nested Display

![GARAN Nested Display](assets/examples/garan-nested.svg)

### Demonstration Product

| Field | Value |
|---|---|
| Code | DEMO-001 |
| Brand | Example Brand |
| Model Identifier | MODEL-001 |
| Warranty Duration | 3 years |

These examples illustrate generated output. They do not constitute regulatory certification or print-production approval.

---

## 4. System Architecture

### Architectural Design

The application uses a modular Python structure.

Each module has a dedicated responsibility, separating product data handling, business validation, SVG processing, technical verification and reporting.

The `main.py` module coordinates the application workflow.

### Application Workflow

```text
                    Excel Dataset
                     products.xlsx
                           |
                           v
                    Excel Reader
                   excel_reader.py
                           |
                           v
                   Input Validation
                     validator.py
                  warranty_policy.py
                           |
                           v
                    SVG Generation
                  label_generator.py
                    SVG Templates
                           |
                           v
                  Technical Validation
                  layout_validator.py
                   font_validator.py
                  Playwright / Chromium
                           |
                  +--------+--------+
                  |                 |
                  v                 v
              SVG Export       Excel Reports
              exporter.py      report_generator.py
```

This diagram represents the logical processing stages. The actual orchestration and error handling are managed by `main.py`.

### Module Responsibilities

| Module | Responsibility |
|---|---|
| `main.py` | Application entry point and workflow coordination |
| `excel_reader.py` | Excel workbook loading and record extraction |
| `validator.py` | Product information and eligibility validation |
| `warranty_policy.py` | Warranty-duration business rules |
| `label_generator.py` | SVG modification and editable-field positioning |
| `layout_validator.py` | Template integrity and geometry validation |
| `font_validator.py` | Font availability and typography checks |
| `exporter.py` | SVG file export |
| `report_generator.py` | Excel report generation |

### Separation of Responsibilities

**Data processing:** Extracts product information independently of the SVG generation logic.

**Business validation:** Applies input requirements before generating labels.

**SVG generation:** Modifies designated editable elements while preserving fixed artwork.

**Technical validation:** Checks structure, typography and rendered geometry.

**Reporting:** Records processing results and errors.

This modular approach supports maintainability, debugging and future extensions.

---

## 5. Technology Stack & Design Decisions

| Technology | Purpose | Reason for Selection |
|---|---|---|
| Python | Application logic | Suitable for automation and modular development |
| openpyxl | Excel processing | Reads `.xlsx` files without requiring Microsoft Excel |
| lxml | SVG/XML processing | Enables targeted XML element inspection and modification |
| Playwright | Browser automation | Automates SVG rendering and validation |
| Chromium | SVG rendering engine | Provides browser-rendered geometry measurements |
| Chrome DevTools Protocol | Font inspection | Identifies fonts used during rendering |
| fontTools | Font utilities | Supports font-related inspection |
| unittest | Automated tests | Built-in Python testing framework |
| PowerShell | Development workflow | Used for execution, debugging and test runs |

### Why lxml?

SVG is an XML-based format.

Using `lxml` allows the application to locate and modify specific SVG elements without treating the entire document as plain text.

It also supports structural validation against the original templates.

### Why Playwright and Chromium?

SVG source declarations do not always provide the exact dimensions of rendered text.

Text geometry depends on the font, glyph metrics, weight and rendering environment.

Chromium provides actual SVG text measurements through APIs such as `getBBox()`.

Playwright automates browser interaction so these measurements can be incorporated into the validation workflow.

### Why Chrome DevTools Protocol?

A declared font is not necessarily the font that the browser uses.

When the requested font is unavailable, font substitution may occur.

The Chrome DevTools Protocol provides rendered font information, allowing the application to detect unexpected substitutions.

### Why unittest?

Python's built-in `unittest` framework was used for development testing.

It supports repeatable tests of input validation, SVG configurations and integration scenarios without requiring an additional testing framework dependency.

---

## 6. Project Structure

```text
EU-GARAN-Label-Generator/
|
+-- assets/
|   +-- examples/
|       +-- garan-colour.svg
|       +-- garan-black-white.svg
|       +-- garan-nested.svg
|
+-- dataset/
|   +-- products.xlsx
|
+-- templates/
|   +-- GARAN Label_colour.svg
|   +-- GARAN Label_black and white.svg
|   +-- GARAN Label_nested display.svg
|
+-- src/
|   +-- main.py
|   +-- excel_reader.py
|   +-- validator.py
|   +-- warranty_policy.py
|   +-- label_generator.py
|   +-- layout_validator.py
|   +-- font_validator.py
|   +-- exporter.py
|   +-- report_generator.py
|
+-- output/
|   +-- print/
|   +-- web/
|   +-- web_nested/
|   +-- reports/
|
+-- .gitignore
+-- requirements.txt
+-- README.md
```

The `assets/examples/` folder contains documentation examples.

The `output/` directories contain generated files, which are excluded from Git tracking.

Regression tests are in tests/test_labels.py.

---

## 7. Installation

### Prerequisites

The project was developed and tested using Python 3.14 on Windows.

Requirements:

- Python
- Git
- Inter font family
- Chromium through Playwright
- Python packages listed in `requirements.txt`

Compatibility with other Python versions and operating systems has not been comprehensively verified.

### Step 1: Clone the Repository

```powershell
git clone https://github.com/Loukas89/EU-GARAN-Label-Generator.git
cd EU-GARAN-Label-Generator
```

### Step 2: Create a Virtual Environment

```powershell
python -m venv .venv
```

### Step 3: Activate the Virtual Environment

```powershell
.\.venv\Scripts\Activate.ps1
```

### Step 4: Install Dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Step 5: Install Chromium

```powershell
python -m playwright install chromium
```

### Step 6: Install Inter Fonts

Download the Inter font family from:

https://rsms.me/inter/

Install the static Inter Regular, SemiBold and ExtraBold faces. Regular and ExtraBold are used by editable fields. Fixed outlines do not require a separate font check. Some variable font installations report Regular for ExtraBold and will fail validation. Use the static faces in that case. GARAN_FONT_DIR adds an inspection directory but does not install fonts for Chromium or Inkscape.

The application includes automated font checks to help identify missing or substituted fonts.

---

## 8. Dependencies

The project uses the following packages:

```text
lxml==6.1.3
openpyxl==3.1.5
playwright==1.64.1
fonttools
Pillow>=10
zxing-cpp>=2.3
PyMuPDF>=1.24
pikepdf>=10.0
```

These dependencies are declared in `requirements.txt`.

---

## 9. Dataset Configuration

Place a single .xlsx workbook in `dataset/` under any name. Excel lock files beginning with `~$` are ignored. The unchanged bundled demo `products.xlsx` is skipped if another workbook is present. If multiple files remain, specify `--input` to choose one. An edited demo counts as a regular workbook.

The reader looks for the header in the first 30 rows of each visible worksheet. Column order, capitalization and repeated spaces are ignored. Unrelated columns and rows containing only unrelated data are skipped. The console identifies the selected file, worksheet and header row. If several visible sheets match, select one with `--sheet`. Duplicates of recognized fields and incomplete full layouts are rejected.

### Three-column input

Use a worksheet containing these headings for products already checked for eligibility outside the generator. Code is used for both the file name and the model identifier on the full labels. Store it as text to preserve leading zeros.

| Code | Brand | Warranty Years |
|---|---|---|
| 0048-01020 | Example Brand | 5 |

No eligibility confirmations are inferred. Use the full format if the model differs or if you need to record the three confirmations. Partial sets of confirmation columns are rejected.

### Full input

| Column | Field | Description |
|---|---|---|
| A | Code | Unique product identifier (store as text to preserve leading zeros) |
| B | Brand | Producer brand or trademark |
| C | Model Identifier | Product model identifier |
| D | Warranty Years | Warranty duration |
| E | Producer Guarantee Confirmed | Confirmation of a producer guarantee |
| F | Entire Product Covered | Confirmation of complete product coverage |
| G | No Additional Cost | Confirmation of no additional consumer cost |

### Example Dataset

| Code | Brand | Model Identifier | Warranty Years | Producer Guarantee Confirmed | Entire Product Covered | No Additional Cost |
|---|---|---|---|---|---|---|
| DEMO-001 | Example Brand | MODEL-001 | 3 | YES | YES | YES |
| DEMO-002 | Example Brand | MODEL-002 | 5 | YES | YES | YES |
| DEMO-003 | Example Brand | MODEL-003 | 10 | YES | YES | YES |

The three eligibility confirmation fields use `YES` or `NO` values.

The generator validates product information before proceeding with label generation.

Only fictional or explicitly authorized product data should be included in a public repository.

---

## 10. Usage

Run from the project root. The first example discovers an input automatically. The second selects a specific file and tab.

```powershell
python src/main.py --print-pdf
python src/main.py --input "dataset/My products.xlsx" --sheet "Catalogue 2026" --print-pdf
```

Omit `--print-pdf` for SVG output only. File and sheet options can be used independently.

The bundled demo and older workbooks with the legacy `SKU` header still load. Use only one identifier column. Python callers should use `Product(code=...)` and `product.code`. Existing file names are unchanged.

### Year alignment

By default, the CLI aligns the rightmost painted year digit on both full labels about 2 mm left of the calendar at 95 mm label width. Nested uses a gap of 9 SVG units in its 368.5-unit viewBox. These targets are visual estimates based on printed pages 27, 29 and 36 of the Commission guidelines. The guide cautions against changing alignment and supplies no exact gaps. Confirm the interpretation before production. To retain the exact placeholder position use:

```powershell
python src/main.py --template-position --print-pdf
```

### Optional monochrome print PDF

Install Inkscape. Windows checks standard Program Files and per-user installation folders automatically, then PATH. Set GARAN_INKSCAPE to the full executable path to override discovery. Then run

```powershell
python src/main.py --print-pdf
```

The normal command still publishes three SVGs. Both full labels undergo a QR check at a simulated 95 × 100 mm using one Chromium session per batch. The optional command adds one single-page CMYK PDF under output/print. It sizes a temporary copy and checks the exported page, editable font faces and sizes, QR destination and minimum detected side length. A failure prevents new files for this Code from being published. Prior files can remain on disk. Check the latest run status for each product before sharing files.

Use `<Code>_GARAN_PRINT_CMYK.pdf` for the monochrome print handoff. The RGB proof is validated in temporary staging and removed when staging closes. Reports contain no file links. Older filenames remain on disk. Update any website links or import scripts using the previous names. Refresh dependencies with `python -m pip install -r requirements.txt` before using this option.

The converter maps only the known monochrome template inks to DeviceCMYK paper white and pure process black (0/0/0/100), including the QR forms. It reopens the result and repeats the dimension, text and QR checks. Unexpected colours or unsupported graphics abort publication. SVG files are unaffected. This is a K-only vector PDF without an ICC output intent or PDF/X claim. Check any specific press profile with the printer. The checks cannot establish the nominal type size of outlined translations or physical scannability. For a paper test, print at actual size (100%) with fitting disabled, measure the page and scan the QR on a phone. Keep the nested SVG for digital use only.

### Inter Bold substitution

If Chromium selects Inter Bold for the years, validation retries with the installed static Inter ExtraBold face registered under the template family name for that document only. The same font and geometry checks run again. A missing or incorrect face still fails. A successful retry prints [FONT NOTICE] and records the condition in the Excel status comment. The SVG files remain unchanged by the retry. Check the recipient viewer before sharing because it may still choose Bold. Inkscape gets a temporary process-local Fontconfig mapping for the proof, and the PDF font check remains mandatory. No system font settings change.

### Processing Workflow

The application:

1. Reads the Excel workbook.
2. Extracts product records.
3. Applies input and warranty validation.
4. Checks eligibility confirmations for full input.
5. Generates the SVG variants.
6. Validates layout and typography.
7. Exports generated files.
8. Produces Excel reports.

### Example Execution

The following result was obtained during a successful local demonstration:

```text
EU GARAN SVG LABEL GENERATOR

Product rows: 1
Valid rows: 1
Rejected rows: 0

[VALIDATED] DEMO-001

Total: 1
Validated: 1
Failed: 0
```

The `VALIDATED` status indicates that the implemented technical checks passed.

It does not constitute official regulatory certification or final print-production approval.

---

## 11. Generated Output

The generator organizes output into four directories:

| Directory | Description |
|---|---|
| `output/print/` | `<Code>_GARAN_PRINT.svg` and optional `<Code>_GARAN_PRINT_CMYK.pdf` |
| `output/web/` | `<Code>_GARAN_WEB.svg` |
| `output/web_nested/` | `<Code>_GARAN_NESTED.svg` |
| `output/reports/` | Excel processing reports |

Generated output files are excluded from Git version control.

The demonstration SVG files in `assets/examples/` are documentation assets rather than production-generated output.

---

## 12. Technical Challenges & Solutions

Several technical issues were investigated and addressed during development.

### Challenge 1: Font Rendering Differences

**Problem**

SVG text did not always appear identical across browsers and development tools.

A correct font declaration in an SVG file did not guarantee that the same font was actually being rendered.

**Investigation**

Font declarations and rendered font information were examined across different rendering environments.

**Solution**

Chromium-based font verification was introduced using the Chrome DevTools Protocol.

This allows the generator to detect unexpected font substitutions.

**Engineering Lesson**

Source-level typography validation and browser-rendered font verification are complementary checks.

### Challenge 2: Preserving template positions

Low-level generation retains the original anchors. After the initial geometry check, the CLI measures the year ink on a Chromium render and adjusts only the horizontal position of the years tspan in each staged SVG. It validates the exact offset and checks the rendered gap again in Chromium and, for print, in the intermediate and final PDFs. Internal rendering tolerances are 0.35 mm for full labels and 0.5 SVG units for Nested. Vertical positions, transforms and font settings remain locked. Out-of-bounds text fails validation. The source checksums pin the repository templates after CRLF normalization. Review any new template version before updating those checksums.

### Challenge 3: SVG Template Integrity

**Problem**

Automated SVG modification can unintentionally affect elements that should remain unchanged.

**Investigation**

The original SVG templates were inspected to identify editable fields, fixed elements and relevant typography attributes.

**Solution**

Targeted XML modification and structural checks were implemented.

The generated SVG files are checked against relevant properties of their original templates.

**Engineering Lesson**

Protecting document invariants is an essential aspect of reliable template automation.

### Challenge 4: Fractional Warranty Durations

**Problem**

Fractional warranty values, including `4,5`, produced layout validation failures in the tested templates.

**Investigation**

The text geometry and configured safety regions were examined.

**Solution**

A project-specific integer-only warranty rule was implemented.

Unsupported values are rejected before SVG generation.

**Engineering Lesson**

Explicit input constraints can prevent downstream formatting failures when those constraints reflect actual business requirements.

### Challenge 5: Template-Specific Differences

**Problem**

The three SVG variants use different coordinate systems, field positions and typography configurations.

**Investigation**

The source templates were inspected individually.

**Solution**

Template-specific configurations were incorporated into the shared generation and validation workflow.

**Engineering Lesson**

A common processing architecture can support different document variants while preserving their individual requirements.

---

## 13. Quality Assurance & Testing

The application was tested using automated unit tests, integration tests, browser-based SVG validation and end-to-end execution during development.

Testing focused on input validation, template integrity, typography configuration, rendered geometry and output generation.

### 13.1 Testing Tools

| Tool | Purpose |
|---|---|
| Python unittest | Automated unit and integration tests |
| Playwright | Browser-based automated verification |
| Chromium | SVG rendering and geometry measurements |
| Chrome DevTools Protocol | Rendered font inspection |
| lxml | SVG/XML structure inspection |
| fontTools | Font-related inspection |
| openpyxl | Excel workbook processing |
| PowerShell | Test execution and debugging |

### 13.2 Unit Testing

Automated tests verified:

- Acceptance of integer warranty durations of at least three years
- Rejection of warranty durations below three years
- Rejection of fractional warranty values
- Original SVG template configurations
- Typography attributes and font variation settings
- Detection of unauthorized SVG modifications

These tests were implemented using Python's `unittest` framework.

### 13.3 Integration Testing

Integration tests exercised SVG generation together with layout validation.

The following warranty durations were selected:

- 3 years
- 5 years
- 10 years

Each duration was tested using:

- Colour
- Black & White
- Nested Display

This produced nine SVG generation and validation scenarios.

### 13.4 Browser-Based Validation

Playwright and Chromium were used to validate generated SVG files.

The process included:

1. Generating SVG output from the original template.
2. Loading the generated SVG into Chromium.
3. Measuring text geometry using SVG APIs.
4. Checking horizontal positioning and configured safety regions.
5. Inspecting rendered fonts.
6. Verifying typography settings.
7. Comparing relevant structural attributes against the original SVG.
8. Reporting detected validation failures.

The SVG `getBBox()` API was used for geometry measurement.

The Chrome DevTools Protocol was used to inspect rendered font information.

### 13.5 Test Results

| Warranty Duration | Colour | Black & White | Nested Display |
|---|---|---|---|
| 3 years | Passed | Passed | Passed |
| 5 years | Passed | Passed | Passed |
| 10 years | Passed | Passed | Passed |

**Automated test summary**

| Metric | Result |
|---|---|
| Total automated tests | 11 |
| Passed | 11 |
| Failed | 0 |
| Browser-based SVG scenarios | 9 |

All 11 automated tests completed successfully during the browser-enabled development test run.

The nine SVG scenarios were part of the integration testing process, not nine additional independent unit tests.

### 13.6 End-to-End Verification

The application was executed with a demonstration Excel dataset.

The successful execution confirmed:

- Excel workbook loading
- Product data validation
- SVG variant generation
- Implemented layout checks
- Excel report generation

Observed result:

```text
Product rows: 1
Valid rows: 1
Rejected rows: 0

[VALIDATED] DEMO-001

Total: 1
Validated: 1
Failed: 0
```

This demonstrates successful execution for the tested input.

It does not establish comprehensive coverage of every possible dataset.

### 13.7 Test Reproducibility

Run the regression tests from the project root. The optional integration test requires installed Inter fonts, Playwright Chromium and Inkscape.

```powershell
python -m unittest discover -s tests -v
$env:GARAN_INTEGRATION = "1"
python -m unittest discover -s tests -v
```

### 13.8 What the Tests Demonstrate

The completed tests provide evidence that the tested implementation:

- Enforces the configured warranty-duration policy.
- Identifies expected SVG template configurations.
- Preserves checked structural and typography properties.
- Generates the tested label variants.
- Passes implemented browser-based layout checks.
- Completes the demonstrated end-to-end workflow.

### 13.9 What the Tests Do Not Demonstrate

Successful testing does not independently establish:

- Full EU GARAN legal compliance
- Legal eligibility of individual products
- CMYK or print-production approval
- Identical font rendering across all environments
- Correctness for every possible product dataset
- Absence of all software defects

Changes to templates, dependencies, fonts or rendering engines may require additional verification.

---

## 14. SVG Template Integrity

The original SVG templates serve as the reference for label generation.

The generator is designed to retain:

- Fixed graphics
- QR codes
- Calendar symbols
- Original typography
- Colours
- Fixed text
- Relevant SVG structure and attributes

Only designated editable text elements are modified.

All three CLI variants use calendar alignment unless --template-position is set.

---

## 15. Known Limitations

### Regulatory Compliance

The application does not independently certify product eligibility or verify the legal validity of commercial guarantees.

Input eligibility confirmations must be supported by appropriate guarantee terms and documentation.

### Rendering Compatibility

Font rendering may vary across operating systems, browsers and design applications.

Automated results reflect the tested local environment.

### Print Production

Generated SVG files are not automatically approved for professional printing.

Physical dimensions, CMYK suitability, colour profiles and other production requirements must be independently verified.

### Nested Display

The Nested Display variant is intended for digital use and should provide access to the full label.

### Warranty Duration Policy

Fractional warranty durations are not supported in this implementation.

---

## 16. Development Approach & AI Assistance

The project was developed using an **AI-assisted software development workflow**.

AI tools supported activities including:

- Code generation
- Debugging
- Refactoring
- Technical investigation
- Test development
- Documentation

The development process involved translating project requirements into implementation tasks, executing code locally, investigating failures, refining the implementation and verifying results.

This project demonstrates how AI-assisted development can be combined with practical software engineering techniques such as modular architecture, input validation, browser automation and automated testing.

AI-generated code was not treated as evidence of correctness without execution and technical verification.

---

## 17. Repository Safety

Before publishing or distributing the project:

- Use fictional or expressly authorized demonstration data.
- Exclude confidential product information and internal spreadsheets.
- Exclude virtual environments, temporary files and credentials.
- Exclude generated production labels and reports.
- Review the reuse conditions for European Commission SVG artwork.
- Respect third-party font licensing terms.

The `.gitignore` file excludes local development artifacts and generated output.

The files in `assets/examples/` are included only as demonstration assets.

---

## 18. Official Reference

**European Commission**

[High-resolution vector files for the EU notice and label on product guarantees](https://commission.europa.eu/publications/high-resolution-vector-files-eu-notice-and-label-product-guarantees_en)

The original SVG artwork provides the visual basis for the application.

Verify the applicable reuse conditions before redistributing official or derivative SVG artwork.

---

## 19. License

No open-source software license has been selected for this repository.

The source code, European Commission artwork and Inter fonts may be subject to different intellectual property and licensing terms.

A separate `LICENSE` file can be added after the intended distribution conditions have been established.

---

## 20. Version History

### v1.0 | Initial Functional Implementation

Features:

- Excel-based batch processing
- Three SVG label variants
- Controlled SVG text modification
- Integer warranty-duration validation
- Product eligibility input checks
- SVG structural and typography verification
- Chromium-based geometry and rendered font inspection
- Excel reporting
- Automated unit and integration testing during development
- Demonstration SVG output examples

---

## Project Summary

The EU GARAN Label Generator demonstrates the practical application of Python to document automation.

The project combines modular software design, Excel processing, SVG manipulation, browser-based verification, business validation, debugging and automated quality assurance.

It was developed using AI assistance and evaluated through iterative execution and technical testing.
