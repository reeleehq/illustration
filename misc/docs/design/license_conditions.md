# What a licence asks beyond its name: `license_conditions`

Status: built in the change that adds this file. Issue: [illustration#77](https://github.com/reeleehq/illustration/issues/77), point 3.

## The problem

`license` is one code, and the gate (`license_allowlist`) compares codes. For Creative Commons the code nearly says it all: `by-nc` names its own restriction. For the stock and agency licences it says nothing: `pixabay-license` is in the default commercial-safe allowlist, and nothing on the hit tells a caller that they may not sell the picture unaltered as a poster. That lived in `SourceInfo.license_note`, a sentence about the source, which no gate reads and no stored selection keeps.

## The decision

Each result carries `license_conditions`, a list of codes from a closed vocabulary (`illustration.licensing.LICENSE_CONDITIONS`, code to sentence):

| Code | Who asks it |
|---|---|
| `no-standalone-resale` | Pixabay ("cannot sell or distribute Content [...] on a Standalone basis"), Pexels ("Don't sell unaltered copies", nor redistribute on other stock platforms) |
| `no-standalone-distribution` | Pixabay: the same sentence bars passing the file on for free |
| `no-trademark-use` | Pixabay and Pexels: not as part of a trade mark, design mark, trade name, business name or service mark |
| `no-third-party-marks-on-goods` | Pixabay: content showing recognisable trademarks or logos may not be used commercially for goods and services; a Commons file marked `trademarked` |
| `no-misleading-or-offensive-use` | Pixabay (no immoral, illegal, misleading or deceptive use, "especially" of recognisable people), Pexels (identifiable people not in a bad light, nor in an offensive way) |
| `no-implied-endorsement` | Pexels, NASA, and the CC BY family (4.0 §2(a)(6), 3.0 §4; the 2.0 text has no such clause, but the code names no version, so it is asked of all) |
| `no-official-insignia` | NASA: the insignia, the logotype and other identifiers are protected by law; a Commons file marked `insignia` |
| `likeness-permission` | NASA: permission from an identifiable person before a commercial use; a Commons file marked `personality` |
| `no-agency-staff-in-promotion` | NASA: no names or likenesses of current staff or astronauts in commercial material, whoever agrees |

Read on 22 December 2026 from the [Pixabay licence summary](https://pixabay.com/service/license-summary/), the [Pexels licence](https://www.pexels.com/license/), [NASA's image guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/) and the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode) and [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/legalcode) legal codes. This is a reading aid, not legal advice; `license_url` leads to the text that binds.

**Three states, as for the other rights fields.** A list names the conditions we know of. `[]` means the licence sets none beyond what its code names (CC0, the public domain mark). `None` means not recorded: an unknown licence, a rights statement, no licence. `None` is never read as "none".

**What the code already names is not repeated**: attribution, share-alike, non-commercial and no-derivatives stay in `license`, where the allowlist reads them. One fact in two places could disagree.

## Where the value comes from

A table by canonical code (`licensing.license_conditions`) fills the field when a result is built, whoever builds it, including a result read back from an older cache. A copy given another licence (`model_copy`, as a `resolve()` that finds stricter rights does) gets that licence's conditions, and keeps what the provider had added. A provider that knows more sets the field itself and is not overwritten, `None` included. Two do:

- **NASA**: its licence code is `pd-usgov`, which other agencies' works share, and the insignia and likeness rules are NASA's own.
- **Wikimedia Commons** marks what restricts a file whatever its licence (`Restrictions`): the NASA logo is public domain there, and `insignia|trademarked`. The marks we have a code for are added; with any other (`nazi`, `currency`) the conditions are not known.

## Who reads it

- **The gate**: `without_conditions(results, refuse)` drops the hits that carry a refused condition, and `search(..., license_refuse=...)` applies it. It is a second gate beside `license_allow`, not a change to it: which licences are acceptable and which uses are planned are different questions. A hit whose conditions are not recorded is dropped too (unknown is not allowed), and so is one with a code this version does not have. A refused code that does not exist is an error, before anything is fetched, since it would refuse nothing and say nothing. It is off by default, like `license_allow`. A `FrameHit` goes through it too, by its video's licence alone: what a source marks on one file is not in the frame index.
- **The credits and any review sheet**: `LICENSE_CONDITIONS[code]` is a sentence to show beside the credit. `attribution` is left alone: a credit line names the author and the licence, and is rendered verbatim.
- **Storage**: a persisted selection keeps the list, so the terms a picture was chosen under survive the source. The field is optional, so older bodies still load and no migration is needed. Keep its nulls when you store a result: a key left out is read as "fill it from the licence".

## Why it is not in `RIGHTS_FIELDS`

`RIGHTS_FIELDS` is projected wholesale onto `walkthru.AssetRights`, which refuses a field it does not declare, so adding a name there would break every render with a released walkthru. The field sits beside it, in `LICENSE_CONDITION_FIELDS`, and `MEDIA_RIGHTS_FIELDS` (what is stored) includes both. Once `AssetRights` declares it, moving it into `RIGHTS_FIELDS` is one line here and in the pins.

## Rejected

- **A `restricted` flag.** Every stock licence would set it, so it could not tell a poster seller from a documentary maker.
- **Deriving it when read, with nothing stored.** It could not carry NASA's own rules, and a stored selection would change meaning when a table does.
- **Taking the licences off the default allowlist.** They do allow commercial use; the conditions bind some uses only.
- **Free text.** A gate cannot compare sentences, and the TypeScript twin could not be pinned to them.
