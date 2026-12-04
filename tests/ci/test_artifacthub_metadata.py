# Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0
"""Catalog ownership publication requires public chart access and explicit metadata."""
import os
import unittest
from unittest.mock import patch
from tools.release import artifacthub


class ArtifactHubMetadataTests(unittest.TestCase):
    def test_each_chart_uses_anonymous_pull_before_authenticated_metadata_publication(self):
        for chart in ('olo','olo-toolgate','olo-device'):
            with self.subTest(chart=chart),patch.dict(os.environ,GITHUB_REPOSITORY='olo-labs/olo-toolgate',GITHUB_ACTOR='fixture',GH_TOKEN='private-fixture'),patch.object(artifacthub.subprocess,'run') as run:
                artifacthub.publish('12345678-1234-4234-8234-123456789abc','Fixture owner','owner@example.invalid','2.0.0-beta.5',chart)
                calls=run.call_args_list
                self.assertEqual(calls[0].args[0][:3],['helm','pull','oci://ghcr.io/olo-labs/charts/'+chart])
                self.assertTrue(calls[0].kwargs['env']['HELM_REGISTRY_CONFIG'].endswith('anonymous-helm.json'))
                self.assertTrue(calls[0].kwargs['env']['DOCKER_CONFIG'].endswith('anonymous-docker'))
                self.assertIn('ghcr.io/olo-labs/charts/'+chart+':artifacthub.io',calls[2].args[0])
                self.assertTrue(calls[3].args[0][:2]==['oras','logout'])

    def test_invalid_chart_or_owner_never_reaches_a_registry(self):
        with patch.object(artifacthub.subprocess,'run') as run:
            with self.assertRaises(ValueError):artifacthub.publish('not-issued','owner','owner@example.invalid','2.0.0','outside')
            with self.assertRaises(ValueError):artifacthub.metadata('12345678-1234-4234-8234-123456789abc','owner\nother','owner@example.invalid')
            run.assert_not_called()

    def test_development_chart_is_excluded_from_public_catalog(self):
        for version in ('2.0.0-dev.123', '2.0.0-dev-branch-fix-x.123'):
            with self.subTest(version=version), patch.dict(os.environ, GITHUB_REPOSITORY='olo-labs/olo-toolgate'), \
                    patch.object(artifacthub.subprocess, 'run') as run:
                with self.assertRaisesRegex(ValueError, 'Development charts'):
                    artifacthub.publish('12345678-1234-4234-8234-123456789abc',
                                        'Fixture owner', 'owner@example.invalid', version)
                run.assert_not_called()


if __name__=='__main__':unittest.main()
