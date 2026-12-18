"""Print a Fijian law, or one unit of it, as this repository has it on a date.

    python tools/in_force_on.py 2026-10-01 act/2007/employment-relations            # the whole Act
    python tools/in_force_on.py 2026-10-01 act/2007/employment-relations S59        # section 59
    python tools/in_force_on.py 2026-10-01 subsidiary/<folder> REG3                 # a regulation

A version's date is its in-force day: the `In-force:` trailer of a correction commit that supersedes it
(`Kind: correction`, `Supersedes: <its sha>`; the newest such wins), else its own `In-force:`, else its
`Consolidated:` day (the day laws.gov.fj last updated it, or the day it was retrieved). Commit dates are not used
(those before 1970 are clamped). Folders moved on 2026-11-10 (data/paths.json) are followed to their former names.
laws.gov.fj keeps only the current text, so a date before a law's in-force date has no version here.
Standard library only.
"""
import json
import subprocess
import sys


def git(*args: str, check: bool = True) -> str:
    return subprocess.run(['git', '-c', 'core.quotePath=false', *args], capture_output=True, text=True,
                          encoding='utf-8', check=check).stdout


def corrections() -> dict[str, str]:
    """{superseded sha: in-force day} from the correction commits on main, the newest correction winning."""
    out: dict[str, str] = {}
    fmt = '%(trailers:key=Supersedes,valueonly,separator=%x1f)%x1e%(trailers:key=In-force,valueonly,separator=)%x1d'
    for rec in git('log', '--first-parent', '--grep=^Kind: *correction', f'--format={fmt}', 'main').split('\x1d'):
        sup, _, day = rec.strip('\n').partition('\x1e')
        for h in sup.split('\x1f'):
            if h.strip() and day.strip():
                out.setdefault(h.strip(), day.strip())
    return out


def former(path: str) -> str | None:
    """The path under the law's folder name before the 2026-11-10 move, if it moved."""
    try:
        paths = json.loads(git('show', 'main:data/paths.json'))['paths']
    except (subprocess.CalledProcessError, ValueError, KeyError):
        return None
    back = {new: old for old, new in paths.items() if new != old}
    for new, old in back.items():
        if path == new or path.startswith(new + '/'):
            return old + path[len(new):]
    return None


def commit_on(day: str, paths: list[str]) -> tuple[str | None, str | None]:
    """The version of `paths` in force on `day` (the one with the latest date on or before it), and the earliest
    date known for any version."""
    fixed = corrections()
    fmt = ('%H%x1f%(trailers:key=Kind,valueonly,separator=)%x1f%(trailers:key=In-force,valueonly,separator=)%x1f'
           '%(trailers:key=Consolidated,valueonly,separator=)')
    best, earliest = (None, None), None
    for line in git('log', '--first-parent', f'--format={fmt}', 'main', '--', *paths).splitlines():
        h, kind, inforce, consolidated = (line.split('\x1f') + ['', '', ''])[:4]
        if kind.strip() in ('documentation', 'correction'):
            continue  # the folder move and corrections carry no text of their own
        d = (fixed.get(h) or inforce or consolidated).strip()
        if not d:
            continue
        earliest = d if earliest is None or d < earliest else earliest
        if d <= day and (best[1] is None or d > best[1]):
            best = (h, d)
    return best[0], earliest


def at(h: str, path: str, old: str | None) -> str:
    """`path` as it was named in commit h (its former name before the folder move)."""
    if subprocess.run(['git', 'cat-file', '-e', f'{h}:{path}'], capture_output=True).returncode == 0:
        return path
    return old or path


def main() -> None:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')  # the laws use dashes and quotes outside the console code page
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    day, law = sys.argv[1], sys.argv[2].strip('/')
    unit = sys.argv[3] if len(sys.argv) > 3 else None
    if unit and unit.endswith('.md'):
        unit = unit[:-3]
    path = f'{law}/{unit}.md' if unit else law
    old = former(path)
    h, earliest = commit_on(day, [path] + ([old] if old else []))
    if not h:
        if earliest:
            sys.exit(f'{path}: no version on or before {day}; the record starts at {earliest}, '
                     'the consolidation laws.gov.fj publishes (it keeps no earlier text)')
        sys.exit(f'{path}: not found')
    if unit:
        sys.stdout.write(git('show', f'{h}:{at(h, path, old)}'))
        return
    folder = at(h, law, former(law))
    try:
        names = [n for n in git('show', f'{h}:{folder}/index.txt').splitlines() if n]
    except subprocess.CalledProcessError:
        names = sorted(n.rsplit('/', 1)[-1] for n in git('ls-tree', '--name-only', h, f'{folder}/').split())
    for n in names:
        sys.stdout.write(git('show', f'{h}:{folder}/{n}') + '\n')


if __name__ == '__main__':
    main()
