<!-- Copyright 2026 OLO Labs; SPDX-License-Identifier: Apache-2.0 -->
# Create a slider PNG

Requires Windows, Python 3.12+ on PATH, and Pillow. Install once from this folder:

```bat
python -m pip install -r requirements.txt
```

Copy `.jpg` or `.jpeg` images into `jpg/` whenever needed, then run `create.bat`.
The supplied `config.json` contains just `{}`: this creates `build/slider.png`
with 1280 x 720 slides, no text, a white background, and **2000 milliseconds
per image**, looping forever. Each run rebuilds from all current images in the
folder. Inputs are preserved. Files are sorted by filename (case-sensitive);
use names like `01-intro.jpg`, `02-overview.jpg` to choose the order.
Subfolders are excluded. Images keep their proportions, with padding and no
cropping; JPEG EXIF orientation is applied.

The output is an **animated PNG (APNG)**, with one image per frame. Open it in
an APNG-capable browser or viewer to see the slideshow. Viewers without APNG
support display a static image. A single input produces a static PNG.

## Optional configuration

Every setting is optional. For example, set a shared delay and override text
and/or delay for individual files:

```json
{
  "delayMs": 2000,
  "images": {
    "01-intro.jpg": {
      "bottomText": "Welcome to ToolGate",
      "delayMs": 4000
    },
    "02-overview.jpg": {
      "bottomText": "Platform overview"
    }
  }
}
```

The second image inherits the shared delay. Images without overrides use all
defaults. Override keys must match filenames exactly, including case and
extension. Overrides for absent files are allowed so images can be copied later.

| Setting | Default | Meaning |
| --- | --- | --- |
| `inputDirectory` | `jpg` | Folder containing JPG/JPEG files |
| `outputFile` | `build/slider.png` | Output PNG path, replaced on success |
| `slideWidth`, `slideHeight` | `1280`, `720` | Frame dimensions, 32 to 8192 pixels each |
| `delayMs` | `2000` | Default frame duration, 1 to 65535 milliseconds |
| `bottomText` | `""` | Shared caption; an image may override it with `""` to hide it |
| `fontSize` | `28` | Built-in Pillow font size, 8 to 256 pixels |
| `backgroundColor` | `#FFFFFF` | Pillow color for padding and caption area |
| `textColor` | `#000000` | Pillow caption color |
| `images` | `{}` | Filename-to-settings map; entries accept `bottomText` and `delayMs` |

Captions wrap to fit the width, including explicit `\n` line breaks. A common
bottom area is reserved across all slides when any caption is present. Text
support follows Pillow's built-in font; complex scripts are not qualified.

Run `create.bat "C:\path\to\config.json"` to use another config. Relative image
and output paths resolve against that config's directory. The batch file can
be invoked from any working directory. The output directory is created as
needed; the default `build/` output is ignored by Git.

Empty folders, invalid settings, unreadable images, excessive captions and
collections exceeding 100 million frame pixels return a nonzero exit code.
Output is replaced only after successful encoding. Reduce dimensions for large
collections. Pillow may combine identical consecutive frames and add their
durations without changing the visual timing.

Verify the generator with `python -m unittest discover -s . -p "test_create.py"`.
