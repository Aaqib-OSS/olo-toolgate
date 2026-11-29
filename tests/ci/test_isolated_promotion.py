# Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.release import isolated_images as images


class IsolatedPromotionTests(unittest.TestCase):
    def test_mutated_archive_and_release_identity_refused_before_registry_write(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary)
            rows={}
            for name in images.NAMES:
                archive=directory/(name+'.oci.tar')
                archive.write_bytes(name.encode())
                rows[name]=dict(archive=archive.name,sha256=images.sha(archive),imageDigest='sha256:'+'b'*64)
            manifest=dict(schemaVersion=1,sourceCommit='a'*40,version='3.0.0',images=rows,
                          deploymentQualificationRequired=True,marketplaceAcceptance='pending')
            (directory/'promotion.json').write_text(json.dumps(manifest))
            with patch.object(images.starter_jvm_image,'image_digest',return_value='sha256:'+'b'*64):
                self.assertEqual(images.verify(directory,'a'*40,'3.0.0'),manifest)
                with self.assertRaises(ValueError): images.verify(directory,'c'*40,'3.0.0')
                (directory/'tool_host.oci.tar').write_bytes(b'changed')
                with patch.object(images.subprocess,'run') as execute:
                    with self.assertRaises(ValueError): images.publish(directory,'a'*40,'3.0.0','ololab',execute=execute)
                    execute.assert_not_called()
