# Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0
"""Create a looping APNG from JPEGs and optional JSON settings."""
import json
import os
from pathlib import Path
import sys
import tempfile

try:
    from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps
except ModuleNotFoundError:
    sys.exit('Pillow is required. Run: python -m pip install -r "' +
             str(Path(__file__).with_name('requirements.txt')) + '"')

DEFAULTS = {
    'inputDirectory': 'jpg', 'outputFile': 'build/slider.png',
    'slideWidth': 1280, 'slideHeight': 720, 'delayMs': 2000,
    'bottomText': '', 'fontSize': 28, 'backgroundColor': '#FFFFFF',
    'textColor': '#000000', 'images': {},
}


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer between {low} and {high}')
    return value


def validate_slide(settings, name):
    integer(settings['delayMs'], f'{name}.delayMs', 1, 65535)
    if not isinstance(settings['bottomText'], str):
        raise ValueError(f'{name}.bottomText must be a string')


def wrap_text(text, font, width):
    """Wrap by rendered width, including long words and explicit newlines."""
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for char in paragraph:
            if font.getlength(line + char) > width:
                if not line:
                    raise ValueError('fontSize is too large for slideWidth')
                lines.append(line)
                line = ''
            line += char
        lines.append(line)
    return '\n'.join(lines)


def create(config_path):
    config_path = Path(config_path).resolve()
    supplied = json.loads(config_path.read_text(encoding='utf-8-sig'))
    if not isinstance(supplied, dict):
        raise ValueError('Config must be a JSON object')
    unknown = supplied.keys() - DEFAULTS.keys()
    if unknown:
        raise ValueError(f'Unknown config fields: {", ".join(sorted(unknown))}')
    config = DEFAULTS | supplied
    width = integer(config['slideWidth'], 'slideWidth', 32, 8192)
    height = integer(config['slideHeight'], 'slideHeight', 32, 8192)
    font_size = integer(config['fontSize'], 'fontSize', 8, 256)
    validate_slide(config, 'defaults')
    for name in ('inputDirectory', 'outputFile', 'backgroundColor', 'textColor'):
        if not isinstance(config[name], str) or not config[name].strip():
            raise ValueError(f'{name} must be a nonempty string')
    background = ImageColor.getrgb(config['backgroundColor'])
    foreground = ImageColor.getrgb(config['textColor'])
    overrides = config['images']
    if not isinstance(overrides, dict):
        raise ValueError('images must be an object keyed by exact filename')
    for name, override in overrides.items():
        if not isinstance(override, dict) or override.keys() - {'delayMs', 'bottomText'}:
            raise ValueError(f'images.{name} supports only delayMs and bottomText')
        validate_slide(config | override, f'images.{name}')
    input_dir = config_path.parent / config['inputDirectory']
    output = config_path.parent / config['outputFile']
    if output.suffix.lower() != '.png':
        raise ValueError('outputFile must end in .png')
    files = sorted((p for p in input_dir.iterdir()
                    if p.is_file() and p.suffix.lower() in {'.jpg', '.jpeg'}),
                   key=lambda p: p.name)
    if not files:
        raise ValueError(f'No JPG/JPEG files in {input_dir}; copy images there and rerun create.bat')
    if width * height * len(files) > 100_000_000:
        raise ValueError('Frames exceed 100 million pixels total; reduce slide size or image count')
    font = ImageFont.load_default(size=font_size)
    settings = [config | overrides.get(p.name, {}) for p in files]
    captions = [wrap_text(s['bottomText'], font, width - 32) if s['bottomText'] else ''
                for s in settings]
    measure = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    caption_height = max((measure.multiline_textbbox((0, 0), text, font=font, spacing=6)[3]
                          + 24 for text in captions if text), default=0)
    if caption_height > height - 16:
        raise ValueError('Bottom text leaves no room for images; shorten text or increase slideHeight')
    frames = []
    temporary = None
    try:
        for path, caption in zip(files, captions):
            frame = Image.new('RGB', (width, height), background)
            frames.append(frame)
            with Image.open(path) as source:
                oriented = ImageOps.exif_transpose(source)
                try:
                    fitted = ImageOps.contain(oriented, (width, height - caption_height))
                    try:
                        frame.paste(fitted, ((width - fitted.width) // 2,
                                            (height - caption_height - fitted.height) // 2))
                    finally:
                        fitted.close()
                finally:
                    oriented.close()
            if caption:
                ImageDraw.Draw(frame).multiline_text(
                    (width // 2, height - caption_height + 8), caption,
                    font=font, fill=foreground, anchor='ma', align='center', spacing=6)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix='.png', delete=False) as stream:
            temporary = Path(stream.name)
        frames[0].save(temporary, format='PNG', save_all=True, append_images=frames[1:],
                       duration=[s['delayMs'] for s in settings], loop=0, disposal=0, blend=0)
        os.replace(temporary, output)
        print(f'Created {output} ({width} x {height}, {len(frames)} slides).')
        return output
    finally:
        for frame in frames:
            frame.close()
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    try:
        create(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('config.json'))
    except (OSError, ValueError, TypeError, Image.DecompressionBombError) as error:
        print(f'PNG creation failed: {error}', file=sys.stderr)
        sys.exit(1)
