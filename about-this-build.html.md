# About this build

This documentation was built on **2026-12-22 04:07 UTC** from commit aa74c66 on branch main, for **illustration 0.0.47** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.47) is behind the latest release on PyPI (0.0.48): `pip install illustration` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | aa74c663e1e2f89e2fb908187228ba4535ec1eb8 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/illustration |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/illustration                                                         |
| Run          | 50968815131                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | aa74c663e1e2f89e2fb908187228ba4535ec1eb8 (in the history of the built commit) |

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

Latest release: 0.0.48, newer than the documented version (0.0.47).

## Reproduce

```bash
git clone https://github.com/reeleehq/illustration && cd illustration
git checkout aa74c663e1e2f89e2fb908187228ba4535ec1eb8
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
