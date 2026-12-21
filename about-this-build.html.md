# About this build

This documentation was built on **2026-12-21 15:34 UTC** from commit 5469d93 on branch main, for **illustration 0.0.46** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 5469d9367e0ad204307a075e6b49284ebf8fb4bd |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/illustration |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/illustration                                                         |
| Run          | 50835122731                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 5469d9367e0ad204307a075e6b49284ebf8fb4bd (in the history of the built commit) |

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

Latest release: 0.0.46, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/illustration && cd illustration
git checkout 5469d9367e0ad204307a075e6b49284ebf8fb4bd
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
