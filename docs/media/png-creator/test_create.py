# Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from create import create


class SliderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.jpg = self.root / 'jpg'
        self.jpg.mkdir()
        # Write in reverse order to verify filename ordering.
        for name, color in [('02-blue.JPEG', 'blue'), ('01-red.jpg', 'red')]:
            with Image.new('RGB', (80, 40), color) as image:
                image.save(self.jpg / name)

    def generate(self, config):
        path = self.root / 'config.json'
        path.write_text(json.dumps(config), encoding='utf-8')
        return create(path)

    def test_empty_config_defaults_and_all_images(self):
        output = self.generate({})
        with Image.open(output) as result:
            self.assertEqual(result.size, (1280, 720))
            self.assertEqual(result.n_frames, 2)
            self.assertEqual(result.info['loop'], 0)
            self.assertEqual(result.info['duration'], 2000)
            self.assertGreater(result.getpixel((640, 360))[0], 240)
            result.seek(1)
            self.assertGreater(result.getpixel((640, 360))[2], 240)
            self.assertEqual(result.info['duration'], 2000)

    def test_overrides_captions_and_inherited_delay(self):
        output = self.generate({
            'slideWidth': 320, 'slideHeight': 180, 'delayMs': 1500,
            'images': {'01-red.jpg': {'bottomText': 'First slide', 'delayMs': 4100}},
        })
        with Image.open(output) as result:
            self.assertEqual(result.info['duration'], 4100)
            # Black caption pixels are below the image; the next slide has none.
            self.assertEqual(result.crop((0, 145, 320, 180)).getextrema()[0][0], 0)
            result.seek(1)
            self.assertEqual(result.info['duration'], 1500)
            self.assertEqual(result.crop((0, 145, 320, 180)).getextrema()[0], (255, 255))

    def test_shared_caption_can_be_cleared_and_future_override_is_allowed(self):
        output = self.generate({
            'bottomText': 'Shared caption',
            'images': {'01-red.jpg': {'bottomText': ''}, 'future.jpg': {'delayMs': 3000}},
        })
        with Image.open(output) as result:
            self.assertEqual(result.crop((0, 680, 1280, 720)).getextrema()[0], (255, 255))
            result.seek(1)
            self.assertEqual(result.crop((0, 680, 1280, 720)).getextrema()[0][0], 0)

    def test_bad_image_preserves_previous_output(self):
        output = self.generate({})
        previous = output.read_bytes()
        (self.jpg / '03-corrupt.jpg').write_text('invalid image')
        with self.assertRaises(OSError):
            self.generate({})
        self.assertEqual(output.read_bytes(), previous)

    def test_invalid_settings_and_empty_folder(self):
        for config in [{'delayMs': 0}, {'delayMs': True}, {'images': []},
                       {'images': {'a.jpg': {'delayMs': -1}}}, {'unknown': 3}]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.generate(config)
        for path in self.jpg.iterdir():
            path.unlink()
        with self.assertRaisesRegex(ValueError, 'No JPG/JPEG'):
            self.generate({})

    def test_single_image(self):
        (self.jpg / '02-blue.JPEG').unlink()
        with Image.open(self.generate({})) as result:
            self.assertEqual(result.n_frames, 1)


if __name__ == '__main__':
    unittest.main()
