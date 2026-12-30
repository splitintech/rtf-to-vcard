# rtf-to-vcard functional readiness audit

30 December 2026 · Reviewed `main` at [7780e95fb2](https://github.com/splitintech/rtf-to-vcard/commit/7780e95fb2a3aa6eeb405d689a0adba775c97b9a).

**Local conversion is implemented and passed all 17 contact tests.**

The Python CLI reads local exports and writes vCard or Google CSV. The browser handles supported inputs locally. A hosted database, contact sync service or external address-book permission is unnecessary for file conversion.

## User workflows and backend coverage

| Workflow | Evidence at this revision | Remaining boundary |
| --- | --- | --- |
| Parse and transform | The fixture suites exercise contact parsing, field mapping and output writing across supported formats. They passed locally. | Test representative source encodings, delimiters and multi-valued fields from the actual export. |
| Import the result | The converter can produce files for Apple or Google Contacts. The browser and CLI have documented input and export options. | An actual Contacts import, duplicate resolution and behavior on an individual user's dataset need a disposable address-book check. |

## Verification record

| Check | Entry point | Observed result |
| --- | --- | --- |
| contact-tests | `python -m unittest discover -s . -p test_*.py -v` | Passed · 17 tests |

GitHub reported **success** on the reviewed commit.

- [python (3.9)](https://github.com/splitintech/rtf-to-vcard/actions/runs/51585749789/job/159438587851) — success.
- [python (3.12)](https://github.com/splitintech/rtf-to-vcard/actions/runs/51585749789/job/159438588128) — success.

## Distribution and hosted evidence

GitHub listed no published release for this repository at the time of review. The source revision is identified above.

The [public engineering page](https://www.splitin.net/engineering/open-internal-tools/rtf-to-vcard) returned HTTP 200 with Vercel’s `react-request-ssr` response header and a heading in the original HTML. This checks the product page. The workflow results above describe the executable itself.

## Acceptance still open

For a specific rollout, round-trip a consenting synthetic multi-field contact through the chosen contact application and compare the imported fields.

## Reviewed source

- [rtf_to_vcard.py](https://github.com/splitintech/rtf-to-vcard/blob/7780e95fb2a3aa6eeb405d689a0adba775c97b9a/rtf_to_vcard.py)
- [test_rtf_to_vcard.py](https://github.com/splitintech/rtf-to-vcard/blob/7780e95fb2a3aa6eeb405d689a0adba775c97b9a/test_rtf_to_vcard.py)
- [test_contact_exports.py](https://github.com/splitintech/rtf-to-vcard/blob/7780e95fb2a3aa6eeb405d689a0adba775c97b9a/test_contact_exports.py)
- [field-schema.json](https://github.com/splitintech/rtf-to-vcard/blob/7780e95fb2a3aa6eeb405d689a0adba775c97b9a/field-schema.json)
- [validate_vcards.py](https://github.com/splitintech/rtf-to-vcard/blob/7780e95fb2a3aa6eeb405d689a0adba775c97b9a/validate_vcards.py)
