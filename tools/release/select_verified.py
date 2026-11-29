# Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0
"""Select a complete current-source CI run; admission-only runs do not publish."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.release.development import unified_run


def select():
    allow = False
    try:
        unified_run(os.environ['GITHUB_REPOSITORY'], os.environ['GITHUB_SHA'], os.environ['CI_RUN_ID'])
        allow = True
    except ValueError as error:
        if os.environ['GITHUB_EVENT_NAME'] != 'workflow_run': raise
        print('No verified publication: '+str(error))
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        output.write('allow='+str(allow).lower()+'\n')


if __name__ == '__main__': select()
