# Orbit Play identity

Bit Press is the app interface direction. The pixel **O** with one detached square is the shared
product logo for the Mac app, player, PS5 launcher and repository artwork.
The PS5 console page uses the Split Identity layout with the same logo,
wordmark, background and locally bundled font from `assets/fonts`.

- `orbit-mark.png`: transparent Orbit logo master, with its detached square and checker edge.
- `orbit-play-wordmark.png`: transparent Bit Press wordmark with cream lettering
  and a yellow print offset.
- `bitpress-background.png`: separate aubergine background and pixel border artwork.
- `orbit-play-icon.png`: the logo on an aubergine native app tile.

Palette: aubergine `#352334`, cream `#f4ebd4`, acid yellow `#f0ef64`.
The assets were generated separately with the built-in OpenAI ImageGen tool from the approved
concepts. Keep the logo shape and wordmark intact. Do not introduce console
hardware, Sony branding, glowing ribbons or game characters.

The UI uses locally bundled Pixelify Sans for menus and system text for longer
instructions and safety reviews. Controls and status are live HTML; no complete
interface screenshot is used as an application background. Selection uses square
brackets and a short stepped transition that respects reduced-motion preferences.

Run `app/.venv/bin/python tools/export-brand.py` to copy the master assets into the
Mac interface and regenerate its native icon. Run
`app/.venv/bin/python app/tools/build-icon.py` to build Finder/Dock sizes. Run
`swift ps5/tools/icon.swift ps5/launcher/sce_sys/icon0.png` to regenerate the PS5
launcher icon. These commands do not contact a console.

The O also forms the first letter of the horizontal wordmark. Use the shared
masters rather than redrawing the mark independently. There is no tagline.
