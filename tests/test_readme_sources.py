"""The README's source table must match the Python registry and the TS registry."""

import re
from pathlib import Path

from illustration import registry
from illustration.credentials import PROVIDER_ENV_VARS, credential_name

ROOT = Path(__file__).resolve().parent.parent


def _table():
    rows = {}
    for line in (ROOT / "README.md").read_text().splitlines():
        m = re.match(
            r"\| `(\w+)` \| (yes)?\s*\| (yes)?\s*\| (.+?) \| (yes|no) \| (yes|no) \|",
            line,
        )
        if m:
            rows[m[1]] = dict(
                image=bool(m[2]),
                video=bool(m[3]),
                key=m[4].strip("` "),
                py=m[5],
                ts=m[6],
            )
    return rows


def _ts_registered():
    names = {}
    for f in (ROOT / "ts/src/providers").glob("*.ts"):
        for var, name in re.findall(
            r"export const (\w+) = defineSource\(\s*'(\w+)'", f.read_text()
        ):
            names[var] = name
    reg = (ROOT / "ts/src/registry.ts").read_text()
    body = re.search(r"for \(const source of \[(.*?)\]", reg, re.S)[1]
    return {names[v.strip()] for v in body.split(",") if v.strip()}


def test_table_matches_python_registry():
    rows = _table()
    live = {n: registry.get_source(n) for n in registry.sources}
    assert set(rows) == set(live)
    for name, src in live.items():
        assert rows[name]["video"] == (src.info.media_type == "video"), name
        assert rows[name]["image"] == (src.info.media_type == "image"), name
        env = PROVIDER_ENV_VARS.get(credential_name(name)) or "no"
        assert rows[name]["key"] == env, name
        assert rows[name]["py"] == "yes"


def test_table_matches_ts_registry():
    rows = _table()
    ts = _ts_registered()
    assert {n for n, r in rows.items() if r["ts"] == "yes"} == ts
