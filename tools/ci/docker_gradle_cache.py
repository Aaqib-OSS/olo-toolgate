# Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0
"""Transfer dependency downloads between Actions storage and Docker's Gradle cache."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / 'build/ci/docker-gradle-cache'


def dockerfile(direction):
    # Use the exact builder image already required by the production build.
    source = (ROOT / 'apps/control-plane/Dockerfile').read_text(encoding='utf-8')
    base = re.search(r'^FROM (\S+@sha256:[a-f0-9]{64}) AS build$', source, re.MULTILINE)
    if base is None:
        raise ValueError('Control Dockerfile must declare a digest-pinned build image')
    header = f'FROM {base[1]} AS transfer\nARG TOOLGATE_CACHE_TRANSFER\n'
    if direction == 'restore':
        operation = '''COPY . /seed
RUN --mount=type=cache,target=/root/.gradle \\
    cp -a /seed/. /root/.gradle/ && mkdir -p /export && touch /export/restored
'''
    else:
        operation = '''RUN --mount=type=cache,target=/root/.gradle \\
    mkdir -p /export && cd /root/.gradle && \\
    for entry in caches/modules-2/files-2.1 caches/modules-2/metadata-* olo-toolgate-bootstrap; do \\
      if test -d "$entry"; then cp -a --parents "$entry" /export/; fi; \\
    done && \\
    find /export -type f \\( -name '*.lock' -o -name '*.part-*' \\) -delete && \\
    if test -d /export/olo-toolgate-bootstrap; then \\
      find /export/olo-toolgate-bootstrap -type f -name '*.zip' -delete; \\
    fi
'''
    return header + operation + 'FROM scratch\nCOPY --from=transfer /export/ /\n'


def transfer(direction, cache=CACHE):
    cache.mkdir(parents=True, exist_ok=True)
    # A fresh stage ARG reruns the transfer without --no-cache, which would
    # discard the cache mount itself. Product build layers remain unchanged.
    with tempfile.TemporaryDirectory(prefix='toolgate-gradle-cache-') as temporary:
        destination = cache if direction == 'save' else Path(temporary) / 'receipt'
        context = cache if direction == 'restore' else Path(temporary)
        subprocess.run(['docker', 'build', '--build-arg', 'TOOLGATE_CACHE_TRANSFER='+uuid.uuid4().hex, '--file', '-',
                        '--output', f'type=local,dest={destination}', str(context)],
                       input=dockerfile(direction), text=True, check=True, cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('direction', choices=('restore', 'save'))
    transfer(parser.parse_args().direction)


if __name__ == '__main__':
    main()
