# Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0
"""Public container/chart versions never use native platform build numbers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import yaml
from tools.release import identity, olo_chart, pipeline

ROOT = Path(__file__).resolve().parents[2]
HELM = os.environ.get('HELM_BINARY') or shutil.which('helm')


def release(channel):
    return dict(schemaVersion=1, **identity.versions('2.0.0', 123, channel),
                sourceBranch='release/2.x', sourceCommit='a'*40, commit='b'*40)


class ReleaseCoordinateTests(unittest.TestCase):
    def test_invalid_public_versions_stop_before_registry_access(self):
        for publish in (pipeline.publish_images, pipeline.publish_dockerhub, pipeline.publish_helm):
            for version in ('2.0.0.123', '2.0.0-beta.123', '2.0.0+123'):
                with self.subTest(publish=publish.__name__, version=version):
                    info = dict(release('Stable'), version=version)
                    with patch.object(pipeline, 'run') as run, self.assertRaises(ValueError):
                        publish(info)
                    run.assert_not_called()

    def test_every_container_uses_selected_public_version_in_both_registries(self):
        environment = dict(GITHUB_REPOSITORY='olo-labs/olo-toolgate', GITHUB_ACTOR='publisher',
                           GH_TOKEN='fixture', DOCKERHUB_NAMESPACE='olo-labs',
                           DOCKERHUB_USERNAME='publisher', DOCKERHUB_TOKEN='fixture')
        for channel, expected in (('Stable', '2.0.0'), ('Beta', '2.0.0-beta.123')):
            info = release(channel)
            self.assertEqual(info['numericVersion'], '2.0.0.123')
            document = dict(Id='sha256:checked', Config=dict(Labels={
                'org.opencontainers.image.version': expected,
                'org.opencontainers.image.revision': info['commit']}))
            remote = dict(Descriptor=dict(digest='sha256:remote'),
                          SchemaV2Manifest=dict(config=dict(digest=document['Id'])))
            for publish, registry in ((pipeline.publish_images, 'ghcr.io'),
                                      (pipeline.publish_dockerhub, 'docker.io')):
                with self.subTest(channel=channel, registry=registry), patch.dict(os.environ, environment), \
                        patch.object(pipeline, 'run') as run, \
                        patch.object(pipeline, 'remote_manifest', side_effect=lambda *a, **kw: None if kw.get('missing') else remote), \
                        patch.object(pipeline.prepare, 'create_tag'):
                    run.return_value.stdout = json.dumps([document])
                    result = publish(info)
                    self.assertEqual(set(result), set(pipeline.IMAGES))
                    pushed = {call.args[2] for call in run.call_args_list if call.args[:2] == ('docker', 'push')}
                    self.assertEqual(pushed, {f'{registry}/olo-labs/{name}:{expected}'
                                              for _, name in pipeline.IMAGES.values()})

    @unittest.skipUnless(HELM, 'Helm required for actual packaged chart rendering')
    def test_packaged_charts_and_default_first_party_images_use_public_version(self):
        for channel in ('Stable', 'Beta'):
            version = release(channel)['version']
            with self.subTest(channel=channel), tempfile.TemporaryDirectory() as temporary:
                archive = olo_chart.package(temporary, version, 'ghcr.io/olo-labs', helm=HELM)
                entries = olo_chart.verify(archive, version)
                for path in ('olo/Chart.yaml', 'olo/charts/olo-toolgate/Chart.yaml',
                             'olo/charts/olo-device/Chart.yaml'):
                    chart = yaml.safe_load(entries[path])
                    self.assertEqual((chart['version'], chart['appVersion']), (version, version))
                    self.assertEqual(chart['annotations']['artifacthub.io/prerelease'],
                                     str(channel != 'Stable').lower())
                for name in ('olo', 'olo-device'):
                    args = [HELM, 'template', 'release-test', str(Path(temporary)/f'{name}-{version}.tgz')]
                    if name == 'olo':
                        args += ['-f', str(ROOT/'deploy/helm/olo/examples/installation.yaml')]
                    docs = list(yaml.safe_load_all(subprocess.check_output(args, text=True)))
                    images = [container['image'] for row in docs if row and row['kind'] in ('Deployment', 'StatefulSet')
                              for container in row['spec']['template']['spec']['containers']
                              if container['image'].startswith('ghcr.io/olo-labs/')]
                    self.assertTrue(images)
                    self.assertTrue(all(image.endswith(':'+version) for image in images), images)


if __name__ == '__main__':
    unittest.main()
