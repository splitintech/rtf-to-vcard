# rtf-to-vcard implementation and acceptance plan

30 December 2026 · Updated 1 January 2027 · [Functional readiness audit](../audits/2026-12-30-functional-readiness.md) · [Planning baseline](https://github.com/splitintech/rtf-to-vcard/commit/876581e1f58b7945feda64c7e43fd984f4e351d3).

**Status.** The CLI field checks, browser download check and macOS Contacts framework round-trip passed. An Apple Contacts application import into an empty address book and a Google Contacts import into a disposable account remain open.

**Accountable roles.** The converter maintainer owns parsing and exports. The destination application tester owns import acceptance.

**Prepare before starting.** Prepare synthetic TXT, delimited, HTML and RTF exports with non-ASCII names, multiple phones/emails, quoted delimiters and empty optional fields. Use disposable address books.

## Remaining audit items

| Audited workflow | Open work recorded in the audit | Steps |
| --- | --- | --- |
| Parse and transform | Test representative source encodings, delimiters and multi-valued fields from the actual export. | 1, 2, 4 |
| Import the result | An actual Contacts import, duplicate resolution and behavior on an individual user's dataset need a disposable address-book check. | 2, 3, 4 |

## Implementation sequence

### 1. Freeze an expected contact manifest

The [expected contact manifest](../../fixtures/field-manifest.json) lists the expected contacts independently of the converter. It specifies the list label, names, organizations, roles, addresses, notes, email and phone values and expected counts. The tests encode each source in the wire encoding shown below. The CLI preserves source order and duplicate rows.

| Fixture | Source coverage | Expected count |
| --- | --- | ---: |
| [TXT](../../fixtures/fields/contacts.txt) | CP1252, two-or-more-space columns, accents and an exact duplicate | 2 |
| [TSV](../../fixtures/fields/contacts.tsv) | UTF-16 with BOM, a quoted tab, doubled quotes, CJK name and a blank optional field | 1 |
| [CSV](../../fixtures/fields/contacts.csv) | UTF-8 with BOM, quoted commas and multiline notes, quotes and backslash, extra field, missing name | 2 |
| [HTML](../../fixtures/fields/contacts.html) | UTF-8, Georgian name, entities and percent-encoded links, address line break, unrelated table | 1 |
| [RTF](../../fixtures/fields/contacts.rtf) | Declared CP1252, accented text, Unicode escapes including a supplementary character, repeated phones, emails and notes | 2 |

### 2. Convert and validate both outputs

The [CLI regression suite](../../test_contact_exports.py) runs real file conversions twice, compares UTF-8 output byte for byte, verifies that the input stays intact, and checks the original manifest with independent `vobject` and Python CSV readers. Both outputs returned all eight expected contacts across the five input files. The ordinary single-value Google CSV header remains compatible with the browser. RTF adds numbered email and phone columns only when an input contains multiple values for the field. The CLI reports the 3,000-row Google limit before writing a larger CSV.

On 1 January 2027, the [deployed converter](https://www.splitin.net/dev-tools/txt-to-vcard) returned HTTP 200 and accepted four separate UTF-8 synthetic files in Chrome 159. The TXT, TSV, CSV and HTML samples each yielded three contacts, including two distinct Unicode names and one exact duplicate. Both exported formats matched the CLI for those files. A 3,001-row CSV yielded one 3,001-contact vCard and two Google CSV parts with 3,000 and 1 rows. The upload UI rejected RTF. Neither of the monitored synthetic email values appeared in the observed request URLs or bodies.

The [public product page](https://www.splitin.net/engineering/open-internal-tools/rtf-to-vcard) also returned HTTP 200 with server-rendered HTML from Vercel. The download counts and format comparisons came from interacting with the converter route.

### 3. Round-trip through real importers

| Destination | Acceptance as of 1 January 2027 |
| --- | --- |
| Apple Contacts framework | Local macOS 27.2.1 and the hosted macOS workflow loaded two Unicode names and preserved both phone and email values, organization and title on re-export. The framework read Notes on input. Its own vCard re-export retained zero of the two Notes and included zero category properties. Reading the fixture twice yielded four parsed records. |
| Apple Contacts application or stored address book | Open. The hosted macOS runner reported Contacts authorization status `notDetermined`, so the stored address-book check was skipped. The in-memory check does not show how the application prompts for or merges duplicates. |
| Google Contacts account | Open. CSV value and list-label serialization passed against the manifest, using Google's documented numbered columns. A disposable account is required to check field labels, repeated values, list-label creation, account re-export and duplicate handling. |

See the [native acceptance runner](../../scripts/check-apple-contacts.swift), [hosted macOS log](https://github.com/splitintech/rtf-to-vcard/actions/runs/53190675769/job/164715064702) and [Google CSV template reference](https://support.google.com/contacts/answer/15147365?hl=en).

For the remaining Apple check, use a disposable macOS user with an empty local Contacts container and full Contacts access. Run the native acceptance runner with `--empty-local-store` to rehearse two stored imports, report group counts and clean up the synthetic entries. Also import through the Contacts application to capture duplicate prompts. For Google, use a disposable account, import the exported CSV, compare its label and representative fields, re-export, and run the duplicate case twice. Record observed normalization, merges and field omissions for each destination.

### 4. Fix observed losses and publish the compatibility notes

The RTF fixture reproduced two export failures before the fixes. The Google CSV writer rejected repeated phone and email values. The RTF text decoder returned separate UTF-16 surrogate code units for a valid supplementary Unicode character, causing the UTF-8 exports to fail. The CLI now emits Google's numbered label/value pairs and joins valid surrogate pairs before serialization. Invalid pairs stop both exports before an existing output can be replaced.

The CLI rejects source and output paths that point to the same file, including hard links. Forced replacement writes and syncs a staged file on the destination filesystem before publishing it atomically. A simulated out-of-space error leaves the previous export intact. Ordinary outputs use exclusive creation.

The vCard writer retains repeated organization, title, address and URL fields. The Google CSV writer reports these repetitions before writing. Both writers retain repeated notes. The [usage guide](../../README.md#import-compatibility-and-duplicate-review) covers counts, duplicate review and recovery. The Apple framework's omission happens on native re-export, so the generated vCard keeps the original notes and categories. The remaining destination checks are recorded in step 3.

## Verification

- Run the conversion fixtures. `python3 -m unittest discover -s . -p 'test_*.py'`.
- With `vobject==0.9.9` available, run `python3 validate_vcards.py`.
- Create a vCard at an unused path in a disposable checkout. `python3 rtf_to_vcard.py example.csv -o preview.vcf`.
- Generate the Google import file. `python3 rtf_to_vcard.py example.csv --output-format google-csv -o preview-google.csv`.
- On macOS, convert the native fixture with `python3 rtf_to_vcard.py fixtures/apple-contacts.rtf --list-name 'Équipe Fixture' -o apple-preview.vcf`, then run `swift scripts/check-apple-contacts.swift apple-preview.vcf fixtures/apple-contacts.json`.

## Recovery and handoff

Preserve the source export, generated files and comparison results. If a consumer drops fields, keep the source and generated files available for another test import. Use the empty or disposable destination to establish field and duplicate behavior before importing a personal address book.

## Source and test references

- [rtf_to_vcard.py](../../rtf_to_vcard.py)
- [test_rtf_to_vcard.py](../../test_rtf_to_vcard.py)
- [test_contact_exports.py](../../test_contact_exports.py)
- [field-schema.json](../../field-schema.json)
- [validate_vcards.py](../../validate_vcards.py)
