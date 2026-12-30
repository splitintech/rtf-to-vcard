# rtf-to-vcard implementation and acceptance plan

30 December 2026 · Proposed work · [Functional readiness audit](https://github.com/splitintech/rtf-to-vcard/blob/876581e1f58b7945feda64c7e43fd984f4e351d3/docs/audits/2026-12-30-functional-readiness.md) · [Planning baseline](https://github.com/splitintech/rtf-to-vcard/commit/876581e1f58b7945feda64c7e43fd984f4e351d3).

**Starting point.** Local conversion is implemented and passed all 17 contact tests.

**Accountable roles.** The converter maintainer owns parsing and exports. The destination application tester owns import acceptance.

**Prepare before starting.** Prepare synthetic TXT, delimited, HTML and RTF exports with non-ASCII names, multiple phones/emails, quoted delimiters and empty optional fields. Use disposable address books.

## Remaining audit items

| Audited workflow | Open work recorded in the audit | Steps |
| --- | --- | --- |
| Parse and transform | Test representative source encodings, delimiters and multi-valued fields from the actual export. | 1, 2, 4 |
| Import the result | An actual Contacts import, duplicate resolution and behavior on an individual user's dataset need a disposable address-book check. | 2, 3, 4 |

## Implementation sequence

### 1. Freeze an expected contact manifest

Choose samples for each supported format and record the intended names, organizations, notes, labels, phones, email addresses and duplicate policy. Select CLI or browser according to its documented input formats.

**Acceptance.** Fixtures have explicit field-by-field expected values and a count for every import file.

### 2. Convert and validate both outputs

Run the existing parser/export suite, convert the samples to vCard and Google CSV, and validate serialization, encoding, delimiter handling and any batch splitting. Inspect the browser result for supported formats alongside the CLI.

**Acceptance.** The emitted contact count and field values match the fixture manifest. Repeated conversion preserves deterministic output or documented differences.

### 3. Round-trip through real importers

Import into an empty Apple Contacts group and a disposable Google Contacts account where supported. Re-export a representative contact, compare labels and multi-value fields, and run the duplicate case twice.

**Acceptance.** Each supported consumer preserves the documented fields and acceptable normalization. Any intentional merge, unsupported note or importer-specific loss is clearly recorded.

### 4. Fix observed losses and publish the compatibility notes

Turn each unanticipated field loss into a fixture before changing the parser or writer. Explain input limitations, duplicate preview and recovery in the existing usage guide. Repeat the affected importer.

**Acceptance.** The regression and importer both pass. An operator can review expected counts and preserve the original export before importing.

## Verification

- Run the conversion fixtures. `python3 -m unittest discover -s . -p 'test_*.py'`.
- Create a vCard at an unused path in a disposable checkout. `python3 rtf_to_vcard.py example.csv -o preview.vcf`.
- Generate the Google import file. `python3 rtf_to_vcard.py example.csv --output-format google-csv -o preview-google.csv`.

## Recovery and handoff

Preserve the source export and the empty test group used for verification. If importer behavior changes, document the affected fields and restore the known-compatible writer until the new fixture passes.

## Source and test references

- [rtf_to_vcard.py](https://github.com/splitintech/rtf-to-vcard/blob/876581e1f58b7945feda64c7e43fd984f4e351d3/rtf_to_vcard.py)
- [test_rtf_to_vcard.py](https://github.com/splitintech/rtf-to-vcard/blob/876581e1f58b7945feda64c7e43fd984f4e351d3/test_rtf_to_vcard.py)
- [test_contact_exports.py](https://github.com/splitintech/rtf-to-vcard/blob/876581e1f58b7945feda64c7e43fd984f4e351d3/test_contact_exports.py)
- [field-schema.json](https://github.com/splitintech/rtf-to-vcard/blob/876581e1f58b7945feda64c7e43fd984f4e351d3/field-schema.json)
- [validate_vcards.py](https://github.com/splitintech/rtf-to-vcard/blob/876581e1f58b7945feda64c7e43fd984f4e351d3/validate_vcards.py)
