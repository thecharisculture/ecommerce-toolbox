#!/usr/bin/env python3
"""Run the unit tests of every script folder in the repository.

Each folder under scripts/ that contains test_*.py is tested separately,
so one broken script does not hide the results of the others.
Exit status is 0 only if every folder passes.
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'scripts'


def main():
    folders = sorted({path.parent for path in SCRIPTS.rglob('test_*.py')})
    if not folders:
        print('No test files found under scripts/')
        return 1

    results = []
    for folder in folders:
        name = folder.relative_to(REPO)
        print(f'== {name}')
        completed = subprocess.run(
            [sys.executable, '-m', 'unittest', 'discover', '-s', str(folder), '-p', 'test_*.py'],
        )
        results.append((name, completed.returncode == 0))

    print('\n== Summary')
    for name, passed in results:
        print(f'{"PASS" if passed else "FAIL"}  {name}')
    failed = sum(1 for _, passed in results if not passed)
    print(f'\n{len(results) - failed} passed, {failed} failed')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
