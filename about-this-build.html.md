# About this build

This documentation was built on **2026-12-22 04:17 UTC** from commit 34b6ecd on branch main, for **illustration 0.0.48** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.48) is behind the latest release on PyPI (0.0.49): `pip install illustration` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 34b6ecd70879e774d80301c1ea362440a1a17479 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/illustration |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/illustration                                                         |
| Run          | 50970381898                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 34b6ecd70879e774d80301c1ea362440a1a17479 (in the history of the built commit) |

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

Latest release: 0.0.49, newer than the documented version (0.0.48).

## Reproduce

```bash
git clone https://github.com/reeleehq/illustration && cd illustration
git checkout 34b6ecd70879e774d80301c1ea362440a1a17479
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
