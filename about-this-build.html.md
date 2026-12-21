# About this build

This documentation was built on **2026-12-21 15:05 UTC** from commit bac0a76 on branch main, for **illustration 0.0.44** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | bac0a764fa9b1f92e28d1b787d15012a160fecf8 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/illustration |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/illustration                                                         |
| Run          | 50829166585                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | bac0a764fa9b1f92e28d1b787d15012a160fecf8 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #006c70                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.44, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/illustration && cd illustration
git checkout bac0a764fa9b1f92e28d1b787d15012a160fecf8
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
