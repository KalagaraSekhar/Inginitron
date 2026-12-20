# INGINITRON brand files

Two angle brackets close into a hexagon around a core, with one circuit trace running through it.

| File | Use |
| --- | --- |
| `symbol-*.svg` | The mark alone, 16 px and up |
| `logo-*.svg` | Mark and wordmark, 24 px tall and up |
| `*-dark-background.svg`, `*-light-background.svg` | Pick by what is behind the logo |
| `*-mono.svg` | One colour; takes the surrounding text colour |
| `symbol-animated.svg` | Six-second loop; still when reduced motion is on |
| `app-icon.svg` | Source for the favicon and the desktop icons |

Colours: blue `#3F8CFF`, violet `#8F5BFF`, white `#F2F6FF`, midnight `#0A1020`.
On light backgrounds: blue `#1F66E0`, violet `#6D3BE0`, ink `#10182E`.
Keep clear space of one core width around the logo. Wordmark letters are outlines, so no font is needed.

To rebuild the desktop icons, export `app-icon.svg` as a 1024 px PNG and run `npx tauri icon <file>`.
