<p align="center">
  <img src="assets/dak-logo.png" alt="DAK logo" width="180">
</p>

# DAK — Dynamic Ajazz Keyboard

## TL;DR

1. Install `dak` (a `.deb`/`.pkg` from [Releases](https://github.com/theholm/dak/releases), or build from source - see [INSTALL.md](INSTALL.md)).
2. Run `dak --map` to detect your keypad and print its `devices` definition (see [Devices](#devices) below and `dak(1)` for the full walkthrough).
3. Write a `config.json`: paste the `devices` block from step 2 under a `scenes` section - or start from [`examples/hello-dak.json`](examples/hello-dak.json) and swap in your own `devices` block.
4. Run `dak` (or `dak -c path/to/config.json`).

See [Config structure](#config-structure) below for everything a config can do, and
[`examples/`](examples/EXAMPLES.md) for more complete, runnable configs.

**DAK** (**D**ynamic **A**jazz **K**eyboard)(pronounced as ~/ˈɡʊmiˌʔɛntə/~ /dʌk/) is a Rust tool for controlling Ajazz- and Mirabox-branded "stream controller" USB macro keypads (the two brands sell the same OEM hardware under different names/USB IDs) via [`mirajazz`](https://crates.io/crates/mirajazz). Running the binary connects to the device, paints the configured images and text labels onto the button LCDs, controls brightness, and reacts to key and encoder input. Built and actually tested against a real **Ajazz AKP03E** (HID device, vendor `0x0300`, product `0x3002`). Several other Ajazz/Mirabox-branded devices are wired up the same way and have a good chance of working out of the box even though nobody has confirmed them yet - see [Help me support more devices](#help-me-support-more-devices) for the full list and how verified each one is. Project is loosely based on [OpenDesk pkugin](https://github.com/4ndv/opendeck-akp03/)

# THIS IS VIBE CODED(mostly) GARBAGE(100%, as non vibe-coded parts are garbage too), USE ON YOUR OWN RISK

I did not check what is in the code at all, so who knows what it is really doing.

The current version is **v1.0.1**.

## Companion projects

- [dak-nuggets](https://github.com/TheHolm/dak-nuggets) — small helper programs
  meant to be called from a DAK config (`text_exec`/`image_exec`/`launch`/`$(...)`),
  e.g. `gnome-next-meeting` (calendar countdowns on a button) and
  `opencode-podman-status`.
- [teams-control](https://github.com/TheHolm/teams-control) — drives the Microsoft
  Teams web client (mute, video, accept/decline, join, leave) from Unix signals, so
  a keypad button can control a call with a plain `kill -SIGRTMIN+n` action.

## Usage

Two man pages ship with the binary and are installed by the `.deb`/`.pkg`
packages: **dak(1)** for the command line and **dak-config(5)** for the
configuration file format. Read them with `man dak` and `man dak-config` (or
`man 5 dak-config` where both exist), or see the same information below.

```
dak [OPTIONS]

Options:
  -c, --config <CONFIG>   Path to the config file; when omitted, `config.json` is
                          searched for in ~/.config/dak/, then the current
                          directory, then the directory containing the binary
                          (skipping one there that is not yours or that others
                          can write to)
  -d, --debug <DEBUG>...  Debug subsystems to enable, comma-separated: device, scene, action, fonts
      --log-level <LEVEL> Log level: error, warning, info or debug
      --log-file <PATH>   Also append log lines (timestamped) to PATH
      --syslog            Also send log lines to syslog
      --detach            Run in the background (returns once the keypads are connected)
      --pid-file <PATH>   Write the process id to PATH (removed on exit)
      --wait              Wait for keypads held by another dak to be released
      --replace           Stop the dak holding a keypad (same user, or root) and take it over
      --map               Run the interactive device-mapping wizard instead of
                          normal operation (see Devices below) and exit
  -h, --help              Print usage help and exit
```

Examples:

```
dak                         # use the default ./config.json
dak -c /path/to/config.json # load configuration from a custom path
dak -d device,scene         # show device and scene debug output
```

### Output

By default the program prints only the program banner, the config location, and then
warnings and errors about parsing the config and executing commands. Debug output is
controlled with `-d` / `--debug` (repeatable, or comma-separated values added up):

| Subsystem | Prints |
|-----------|--------|
| `device`  | the device used, its capabilities (key/encoder counts, supported states), every key press/release event, and every event that sets or clears a button image |
| `scene`   | entering and leaving scenes, armed scene timers, and every setup operation applied to a button |
| `action`  | every action that runs and what triggered it (key press or scene timer), including launched commands and their completion |
| `fonts`   | only when `defaults.fonts` names a font: every font in lookup order (embedded ones marked as built in), each configured font's character counts, and the characters it cannot draw with the reason — listed as ranges like `U+1F1E6-1F1FF,1F3FB`, at most 20 lines per font |

`-d` values are additive, e.g. `-d device -d scene` or `-d device,scene`.

Where these lines go (console, systemd journal, syslog, a log file) and how detailed
they are is set by the config's `logging` section, see [Logging](#logging);
`--log-level`, `--log-file` and `--syslog` override it for one run.

### Config file search order

When `-c`/`--config` is not given, the program loads a file named `config.json` from
the **first** existing location in this order:

1. `~/.config/dak/config.json`
2. `<current-directory>/config.json`
3. `<the-directory-of-the-binary>/config.json`

An explicit `-c`/`--config` path is always used as-is and disables the search. If none
of the searched locations contains a `config.json`, the program reports the missing
file and exits. Run `dak --help` for the exact, generated usage text.

All runtime behavior is driven by `config.json`:

- **Scenes** — buttons can display images, static text files, or the output of async commands (`image_exec` / `text_exec` with a 5-second timeout); scenes switch on key/encoder input, from the scene timer, or on demand.
- **Styled text** — button text understands tmux-style `#[bold,fg=red,align=left]` markup, including emoji (`#[u=1F600]`), and can be drawn in your own fonts (see [Text markup](#text-markup) and [Fonts](#fonts)).
- **Per-key actions** — `short_press`, `long_press`, `double_click`, `pressed` and `released` bindings, with actions inherited from the previously active scene.
- **Encoders** — each encoder binds `turn_cw` / `turn_ccw` per rotation notch, and the knob itself is pressable like a button: pushing it fires the same `pressed` / `released` / `short_press` / `long_press` / `double_click` events.
- **Timers** — each scene can run a `timer` action after a number of seconds; button presses and scene switches re-arm it only when appropriate.

## Platform support

The target platforms are generic Linux and FreeBSD. No effort is made (or planned) to make the code compile and run under any other platform.

DAK is, and is planned to remain, a **CLI-only** tool: a config file plus a command-line binary, no GUI (no windowed config editor, no tray icon, no bundled companion app). There is no plan to add one.

Prebuilt packages for tagged releases are published to [GitHub Releases](https://github.com/theholm/dak/releases): a Debian trixie `.deb`, an Ubuntu 26.04 LTS `.deb`, and a FreeBSD 15.1-RELEASE `.pkg` (all amd64/x86_64), plus GitHub's automatically generated source archive.

## Config structure

`config.json` drives all runtime behavior. The **dak-config(5)** man page is
the compact reference for this file format; the rest of this section is the
same material with more explanation and full examples. [`config.json.example`](config.json.example),
shipped alongside the binary, is a single file exercising (almost) every key
described below - a quick way to find a working example of whatever you're
looking for; [`examples/`](examples/EXAMPLES.md) has focused, one-concern-per-file
configs instead. The top level of the
config is a dictionary with up to six keys:

- `"scenes"` — the scenes dictionary (see [Scenes](#scenes))
- `"devices"` — the individual device definitions (see [Devices](#devices))
- `"variables"` — optional declared variables that actions read and assign (see [Variables](#variables))
- `"defaults"` — optional press-detection timing knobs, connect-time brightness levels, colours, text markup and fonts (see [Defaults](#defaults))
- `"logging"` — optional log destinations and detail (see [Logging](#logging))
- `"version"` — optional config schema version, a `"MAJOR.MINOR"` string (digits only, no leading zeros). This dak supports config version `"1.0"`, which is also assumed when the key is absent. It is the version of the config format, not of dak: the major number is raised only for changes that break existing configs, the minor number for additions. A file with a higher minor version (e.g. `"1.1"`) still loads, with a warning that it was written for a newer dak; a different major version (`"2.0"`, `"0.9"`) or a malformed one is a config error. The version is printed on startup (`Loaded config version X from ...`).

### Comments

JSON itself has no comment syntax, so `dak` strips comments before parsing: both `//` line comments and `/* ... */` block comments may appear anywhere the JSON grammar allows whitespace, including at the very top or bottom of the file. Comment markers inside a string are part of the string value, not comments. Example:

```json
{
  // which scene starts the program
  "scenes": { "on_start": { "actions": {} } },
  /* one keypad, wired by serial */
  "devices": {
    "1": {
      "device_id": "0300:3002",
      "device_name": "Ajazz HOTSPOTEKUSB HID DEMO",
      "serial": "ABC123", // fall back to "unknown" if your pad has no serial
      "key_count": 9,
      "encoder_count": 3,
      "screens": 6,
      "buttons": [],
      "encoders": []
    }
  }
}
```

### Defaults

The optional top-level `defaults` section tunes how the complex button presses are detected, the brightness levels applied when a device connects, the colours button images and text are drawn with, how button text is marked up, and which fonts draw it. All keys are optional and fall back to their built-in values when missing:

```json
"defaults": {
  "short_press_duration": 300,
  "double_click_gap": 300,
  "button_brightness": 50,
  "encoder_brightness": 50,
  "background": "#000000",
  "text_color": "#ffffff",
  "device_reconnect_interval": 15,
  "device_reconnect_max_attempts": 0,
  "markup": "tmux",
  "fonts": {}
}
```

- `short_press_duration` (default `300`, milliseconds) — a press released at most this long after it started is a `short_press`; a press held any longer is a `long_press`.
- `double_click_gap` (default `300`, milliseconds) — two presses form a `double_click` when the second one lands within this long of the previous release.
- `button_brightness` (default `50`, percent `0`-`100`) — brightness applied to every device's button/screen LCDs when it connects.
- `encoder_brightness` (default `50`, percent `0`-`100`) — brightness applied to every device's encoder LED ring when it connects. Not verified against real hardware: no Ajazz AKP03E/AKP03R unit with functioning encoder LEDs was available during development, and a brute-force sweep across the underlying LED-color command's index space produced no visible response on the unit that was available - see [TODO.md](TODO.md).
- `background` (default `#000000`) — the colour composited under any image that has transparency, and the canvas text is drawn on. Without it, an icon's transparent pixels keep whatever colour is hidden under them (usually white): the device's image format has no alpha channel, so there is nothing else to fall back on.
- `text_color` (default `#ffffff`) — the colour button text is drawn in.
- `device_reconnect_interval` (default `15`, whole seconds, at least `1`) — how long to wait between attempts to get a device back after it disappeared (see [Devices](#devices)). The first attempt is made right away.
- `device_reconnect_max_attempts` (default `0` = unlimited) — how many reconnect attempts to make before giving up on a device.
- `markup` (default `tmux`) — how button text is parsed: `tmux` understands the `#[...]` tags described in [Text markup](#text-markup), `none` shows text exactly as written. A `setup` entry's own `markup` key overrides it.
- `fonts` (default: the embedded fonts) — font files to draw button text with; see [Fonts](#fonts).

Both reconnect keys can also be set inside a single device's definition, overriding the `defaults` value for that device only.

A colour is either a `#RRGGBB` hex literal (six digits, case-insensitive) or one of the CSS basic colour names (`black`, `silver`, `gray`/`grey`, `white`, `maroon`, `red`, `purple`, `fuchsia`/`magenta`, `green`, `lime`, `olive`, `yellow`, `navy`, `blue`, `teal`, `aqua`/`cyan`, plus `orange`). The `#RGB` shorthand and alpha values are not accepted, and a bad colour is a config-load error.

Both colour keys are also writable at runtime with a `$defaults` assignment (see [Assigning to a variable](#assigning-to-a-variable)), and an individual `setup` entry can override either for its own button with a `background`/`text_color` key. An override belongs to the button, not the scene: like the rest of a button's content it is kept until a later scene explicitly redefines that button. Changing a colour at runtime affects the next draw (a scene switch, a refresh tick or a new image) - buttons already on screen are not repainted.

Complex events are decided on the release edge, per pressable control: buttons and
pushed encoders share the same detection, so a pushed encoder's knob behaves exactly
like an extra button:

- a press held past `short_press_duration` fires `long_press` on its release;
- a second press landing inside `double_click_gap` of the previous release is a `double_click` firing on that second release, no matter how long the second press is held, and its first click never fires `short_press`;
- anything else is a `short_press`, which only fires once `double_click_gap` has passed without a second press — so the first click of a double click is never reported as a short press too.

### Text markup

With `markup` set to `tmux` (the default), the text of a `text`, `text_value` or `text_exec` button may contain [tmux](https://man.openbsd.org/tmux#STYLES)-style tags. `#[attr,attr ...]` changes how the text after it is drawn; attributes are separated by commas and/or spaces:

| Attribute | Effect |
|---|---|
| `bold` / `nobold` | bold on / off |
| `italics` (or `italic`) / `noitalics` (or `noitalic`) | italic on / off |
| `none` | bold and italic off |
| `default` | everything back to the defaults: plain, the button's colours, centred |
| `fg=<colour>` | text colour (see the colour list above); `fg=default` is the button's `text_color` |
| `bg=<colour>` | highlight behind the characters; `bg=default` for none. The button's own background is still `background` |
| `align=left` / `centre` / `center` / `right` | placement of the line |
| `u=<hex>` | **dak extension, not tmux:** insert the Unicode character with that code point (1-6 hex digits). Bare hex tokens right after it insert more, so `#[u=1F44D,1F3FD]` = `#[u=1F44D,u=1F3FD]` |

`##` is a literal `#`, and any other `#` that does not start a tag is shown as-is. Styles carry over to the following lines until changed; alignment applies to a whole line (the last `align` in effect at the end of the line wins) and carries over too. A tag that does not parse — an unknown attribute, a bad colour or code point, no closing `]` on the same line — is shown literally and logged as a warning, and for a literal `text_value` it is already reported when the config loads.

```json
"1b01": { "type": "text_value", "params": "#[align=left,bold]CPU\n#[fg=red]$cpu%" },
"1b02": { "type": "text_value", "params": "#[fg=yellow,u=1F600]" },
"1b03": { "type": "text_exec",  "params": "~/bin/status.sh", "markup": "none" }
```

Markup is interpreted after `$` references are expanded, so `#[fg=$alert_colour]` works. A script only has to print the tags, e.g. `printf '#[fg=green]OK\n#[u=2714]'`. One trap: in a `text_exec` command that runs through `sh -c` (one containing `|`, `;`, `>` and the like — see [Commands and the shell](#commands-and-the-shell)), an unquoted `#` starts a shell comment, so write `echo '#[bold]hi' | cat`, not `echo #[bold]hi | cat`.

A line shows at most 6 *columns*: ordinary characters take one, wide characters such as emoji and CJK ideographs take two, and a character is never split in half. There is no text shaping: variation selectors and zero-width joiners are dropped, and an emoji made of several code points (a skin tone, a joined family, a flag) shows only its first one.

Tags are applied even where their text is not shown: a line is cut to 6 columns and the button to 3 lines only *after* the whole text is parsed, so a style set in the hidden tail of a line (or on a fourth line) still carries over to the lines after it, and the last `align` on a line decides its alignment even if it sits past the cut.

Right-to-left scripts are not supported: characters are drawn left to right in the order they are stored, so Hebrew comes out mirrored and Arabic letters are not joined. (Hebrew is also missing from the embedded fonts, so it needs a font of its own.) A program can work around this by printing the text already in display order and shape, e.g. with Python's `python-bidi` and `arabic-reshaper`, whose Arabic presentation forms the embedded DejaVu font can draw.

Existing configs: with `tmux` now the default, text that happens to contain `#[` or `##` renders differently than before 0.13.0. Set `"markup": "none"` (per entry or in `defaults`) to keep the old behaviour.

### Fonts

Button text is drawn with fonts embedded in the binary: DejaVu Sans Mono in regular, bold, oblique and bold oblique — all four share one character width, so mixed styles stay on a monospace grid — plus the monochrome [Noto Emoji](https://fonts.google.com/noto/specimen/Noto+Emoji) for emoji and other symbols DejaVu lacks. `defaults.fonts` may replace any of them with a TrueType/OpenType file of your own; every key is optional:

```json
"defaults": {
  "fonts": {
    "regular":     "~/.local/share/fonts/Iosevka-Regular.ttf",
    "bold":        "~/.local/share/fonts/Iosevka-Bold.ttf",
    "italic":      "~/.local/share/fonts/Iosevka-Italic.ttf",
    "bold_italic": "~/.local/share/fonts/Iosevka-BoldItalic.ttf",
    "emoji":       "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    "extra":       "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc#0"
  }
}
```

- `regular`, `bold`, `italic`, `bold_italic` — the font for text in that style.
- `emoji` — the fallback for characters none of the text fonts have (emoji, symbols).
- `extra` — a last-resort font tried after the emoji fonts, meant for a script the others lack, typically Chinese/Japanese/Korean.

Paths expand a leading `~` and `$` references (with the variables' initial values). A path ending in `#N` picks face `N` (counting from 0) of a `.ttc` font collection, e.g. `"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc#2"`. Fonts are loaded once at startup and cannot be changed at runtime; a missing, unreadable, larger than 256 MiB or invalid font file (including one with nonsensical metrics: no line height, an `M` without width, a units-per-em outside 16-16384) is a config error, so the program refuses to start rather than silently drawing in a font you did not ask for.

Each character is drawn from the first of these fonts that has it:

1. the configured font of its style (`regular`, `bold`, `italic` or `bold_italic`);
2. the embedded DejaVu Sans Mono of that style;
3. for bold/italic text, the configured `regular` font (so a script only your regular font covers is shown in regular weight rather than as a box);
4. the configured `emoji` font;
5. the embedded Noto Emoji;
6. the configured `extra` font;
7. otherwise a missing-glyph box.

**Only configure fonts you trust.** dak reads font files with the `ttf-parser` library, which its author has abandoned (RUSTSEC-2026-0192) and which reportedly has an unfixed resource-exhaustion weakness on crafted fonts. dak only ever opens the embedded fonts and the files you name in `defaults.fonts`, never fonts from a button's program output or from the network, so the practical risk is small: a malicious font file you chose to install could make dak slow or hang at startup, not run code (the library forbids `unsafe`). Replacing it is on the [TODO](TODO.md) list.

So a Latin-only font still shows Cyrillic and emoji from the embedded fonts, and a character both an emoji font and `extra` have (such as the squared 🈚 or 🆘) is drawn as an emoji. Characters from `emoji`, Noto Emoji and `extra` are fitted into their columns (two for wide characters), keeping the grid. A proportional font works too, but since lines are limited by character count, a line of wide letters is then drawn smaller than one of narrow letters.

**Chinese, Japanese and Korean.** The embedded fonts have no CJK characters at all — no ideographs, kana, Korean Hangul, half-width katakana or full-width forms — so name a CJK font such as Noto Sans CJK (Debian/Ubuntu package `fonts-noto-cjk`) as `extra`. Latin text stays in DejaVu, emoji keep coming from the emoji fonts, and CJK characters are drawn from `extra`, always in its one weight: `#[bold]` does not make them bold. For bold CJK, set `bold` to a CJK Bold font as well; alternatively set the CJK font as `regular` (plus `bold` etc.), which draws *all* text, Latin too, in that proportional font. In `NotoSansCJK-Regular.ttc` the face picks the regional glyph style: `#0` Japanese, `#1` Korean, `#2` Simplified Chinese, `#3` Traditional Chinese, `#4` Hong Kong. CJK characters are two columns wide, so a line holds three of them (half-width katakana takes one).

**Which font files work.** A glyph can be drawn when the font has an outline for it (ordinary TrueType/OpenType fonts, monochrome emoji fonts) or a colour *bitmap* (CBDT or sbix tables with PNG or BGRA pictures, e.g. the `fonts-noto-color-emoji` package of Debian/Ubuntu). Bitmap emoji are drawn as scaled pictures in their own colours, so `fg=` does not affect them. Colour glyphs stored as COLR layers or SVG documents (the "Noto Color Emoji" download from Google Fonts, Twemoji Mozilla) cannot be drawn. Every configured font is scanned when dak starts (a few milliseconds for a normal font, about 0.15 s for a 65,000-glyph CJK face):

- a font none of whose characters can be drawn — typically a COLR- or SVG-only colour emoji font — is a config error;
- a COLR/SVG font that also has plain outlines (e.g. Twitter Color Emoji SVGinOT) is accepted with a warning that its colour is ignored, and drawn in monochrome;
- if only some characters cannot be drawn, you get one warning such as `defaults.fonts.emoji: 214 of 3731 characters cannot be drawn; they fall back to the embedded Noto Emoji` (run with `-d fonts` to see which characters, and why).

With `-d fonts` the startup output looks like this:

```
debug[fonts]: 5 emoji       "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
debug[fonts]:     1460 characters: 0 outline, 1460 colour bitmap, 0 undrawable
debug[fonts]: 6 emoji       embedded Noto Emoji (built in, not scanned)
debug[fonts]: 7 extra       "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc#0"
debug[fonts]:     44800 characters: 44800 outline, 0 colour bitmap, 0 undrawable
```

A font with gaps adds lines such as `undrawable, COLR colour layers: U+1F1E6-1F1FF,1F3FB-1F3FF`, one list per reason: `COLR colour layers`, `SVG colour picture`, `unsupported bitmap (mono/grey)`, `probably unsupported sbix image (JPEG/TIFF/PDF)` or `empty glyph`.

### Variables

The optional top-level `variables` section declares named values that actions and scene
`params` read and assign. Variables are global: one set shared by every device and every
scene, initialized once at startup. Every variable must be declared explicitly;
referencing an undeclared one is a config-load error.

```json
"variables": {
  "count": { "type": "int", "min": 0, "max": 100, "value": 10 },
  "label": { "type": "str", "max_length": 8, "value": "hello" },
  "plain": { "type": "int" }
}
```

- the key is the variable name: it must start with a letter and contain only letters,
  digits and underscores. `var`, `defaults`, `version`, `scenes` and `devices` are
  reserved and cannot be declared.
- `"type"` (required) is `"int"` (a 32-bit signed integer) or `"str"` (a
  variable-length unicode string).
- `"min"`/`"max"` (int only, optional, inclusive) default to the full 32-bit range and
  bound an assigned value.
- `"max_length"` (str only, optional) defaults to `255` and may be at most `65535`; an
  assigned string is truncated to it.
- `"value"` (optional) is the value the variable starts with, `0`/`""` when omitted. A
  value outside its declared range/type is a hard config error.
- unknown keys and type-inappropriate parameters (`"min"` on a `str`, ...) are hard
  config errors.

#### Reading a variable

A `$` starts a reference. `$name` reads a declared variable; `$var.name` is the same
thing written with its explicit scope (the `var` scope is the default, so both work).
`$defaults.<name>` reads a `defaults` parameter: `button_brightness`,
`encoder_brightness`, `short_press_duration` (milliseconds), `double_click_gap`
(milliseconds), `device_reconnect_interval` (seconds), `device_reconnect_max_attempts`,
the colours `background`/`text_color` and `markup` - the values
[Defaults](#defaults) describes, reflecting any runtime changes. A colour reads back
exactly as it was set, so a name stays a name.

References are substituted in every action string, in `setup` `params` and in the
`timer` seconds key, resolved when the value is actually used, so they always see the
current value. An int renders as its decimal digits; a str is inserted verbatim (no
quotes added). In a command a value is always data, never command syntax - see
[Values in commands](#values-in-commands).

A name is greedy (`$name_kun` reads `name_kun`). Escape the next character with a
backslash to end it: `$name\-kun` is the value of `name` followed by `-kun`, and
`$name\ kun` keeps the space. `\$` is a literal dollar sign and `\\` a literal backslash;
any other backslash is left alone for the command tokenizer. A `$` not followed by a
variable name is a config error.

Because `$` now always starts a reference, a literal `$` in a command must be written
`\$`. This is a breaking change for commands that used a shell `$VAR`: write `\$VAR` so
`dak` passes it through, or run the command through a shell explicitly.

#### Assigning to a variable

An action value of the form `$<target> <op> <rhs>` assigns:

- `<target>` is a declared variable (or `var.name`) or one of the writable `defaults`
  parameters (`defaults.button_brightness`, `defaults.encoder_brightness`,
  `defaults.background`, `defaults.text_color`). The read-only `defaults` timing
  and reconnect constants cannot be assigned.
- `<op>` is `:=` (clamp/truncate and warn), `~=` (same, silently) or `=` (reject an
  out-of-range, over-long or otherwise invalid value).
- `<rhs>` is an integer literal, a `"quoted string"`, another variable (`$b`) or a
  `$(command)` substitution.

An int is clamped into `min..=max`, a str is truncated to `max_length`, and a wrong-type
right-hand side is always a config error (`"100"` is a string, not the number `100`). A
colour target instead takes a string that [parses as a colour](#defaults); there is
nothing to clamp, so an invalid value is discarded in favour of the configured default -
a config error for a bad literal under `=`, a warning under `:=`, silently under `~=`. A
colour that comes from a variable or command is only known when the action fires, so it
is always lenient: `=` behaves like `:=`, warning and resetting to the configured default
rather than failing.

`$(command)` runs when the action fires and converts the output to the target's type: an
int target parses the first non-empty line (trimmed) and clamps it; a str target takes
the whole output with trailing newlines stripped and truncates it; a colour target parses
the first non-empty line (trimmed) as a colour. For `=`, an unconvertible output, a
non-zero exit or a timeout is an error and the variable is left unchanged; for `:=`/`~=`
the target's default (a variable's declared `value`, or the configured brightness/default
colour) is used, with a warning for `:=`. A colour is the exception: its value is only
known at runtime, so `=` behaves like `:=` and uses the default colour.

Assignments write runtime state only: `config.json` is never modified.

#### Commands and the shell

A command - an action command, an `image_exec`/`text_exec`/`launch` `params`, or a
`$(command)` - runs directly when its config text contains no unquoted shell operator,
and through `sh -c` when it contains one of `` | & ; < > ` ( ) `` or a newline.
Pipelines and redirection therefore work when you write them, while a plain command
never grows a shell - not even when a variable's value contains shell syntax.

#### Values in commands

A variable may hold any text, including `|`, `;`, `$(`, quotes or newlines, and this
text often comes from other programs (a `$(command)` assignment storing a track title,
a window title, a web page). So inside a command, a `$name` value is always **data**:

- In a plain command it is exactly one argument (or part of one), as written: it is not
  split at spaces, quotes and backslashes in it are kept, and a leading `~` in it is not
  expanded. `notify-send $title` passes the whole title as one argument, even when it is
  `x; rm -rf ~` or empty.
- In a command that runs through `sh -c`, dak hands each value to the shell as a
  separate argument and the script only expands it (as `"${1}"`, `"${2}"`, ...), quoted
  for where the reference appears; the shell never parses the value, so
  `echo $title | wc -c` counts the characters of any title. The script therefore sees
  those values as its positional parameters.
- A value never changes what kind of action runs: `@$name` switches to the scene the
  value names, and a command stays a command whatever its values contain.

`$!name` (and `$!scope.name`) pastes the value in as if you had typed it into the config
instead: it is split into words, may add shell syntax (so the command may start using a
shell) and, as a whole action, may be `@scene` or an assignment. This is how `$name`
behaved before v0.15.0. **Use `$!` only for values you control** - never for text that
came from another program.

#### Actions run in parallel

Actions in an array are not ordered against each other: each command and each `$(command)`
assignment runs on its own task. So

```json
"pressed": ["$b = $(echo 1)", "$a = $(echo $b)"]
```

assigns the **old** value of `$b` to `$a`, because both commands read `$b` before either
finishes. Do not rely on the order of independent assignments in one action list.

#### Limits

Keypad input and program output come from outside dak, so its work is bounded:

- at most 50 input events (presses or encoder notches) per control per second are acted
  on; the rest are dropped with a warning (a dropped press together with its release);
- at most 32 action commands and `$(command)` assignments run at the same time, across
  all keypads; an action that would start another is skipped with a warning;
- `image_exec`/`text_exec`/`$(command)` programs run in their own process group, killed
  as a whole when the program times out, fails or is no longer needed, so what it started
  does not outlive it (a program that succeeded may leave background jobs running);
- a keypad that disconnects more than 5 times within a minute is reconnected only after
  a pause, from 1 s doubling up to 1 minute.

See `examples/EXAMPLES.md` for complete worked examples, including an encoder that
changes screen brightness using `bc`.

### Scenes

A scene name can be any text. The special `on_start` scene is reserved and is executed when the program starts.

Buttons and encoders in `setup` and `actions` are addressed by **control references** of the form

```
<device><b|e><number>
```

- `<device>` is a single digit `1`–`9` naming a logical device. Each digit names one device definition from the `devices` section; at startup every definition matched to discovered hardware is driven, so a reference names a specific physical device by its id.
- `b` addresses a button, `e` an encoder.
- `<number>` is the control number, always written with two digits, `01`–`99` (the AKP03E has 9 buttons and 3 encoders).

For example `1b01` is button 1 on device 1, and `2e01` is encoder 1 on device 2.

Rules for the program:

- References to devices that are **not present** — whose definition was not matched to any discovered device — are skipped at runtime with a warning (`device N is referenced but not present`).
- Encoder references (`1e01`) work in `actions`: `turn_cw` / `turn_ccw` bind one rotation notch each, and the knob push binds the same `pressed` / `released` / `short_press` / `long_press` / `double_click` events as a button. Encoders are not allowed in `setup`: `setup` configures button screens only, and a `setup` entry on an `e` key — any `type` of `image`, `text`, `image_exec` or `text_exec` — is a config error and the program refuses to start.
- Assigning an image to a button that has no display (`"screen": false` in its device definition) is skipped at runtime with a warning; the file is not even read and nothing is transferred to the device.
- Out-of-range button or encoder references (e.g. `1b99` on a 9-button device, or `1e04` on a 3-encoder one) are skipped with a warning.
- The old plain numeric keys (`"1"`, `"3"`, ...) are no longer accepted; update them to `"1b01"`, `"1b03"`, ...

Each scene is a dictionary with two reserved keys: `setup` (button content) and `actions` (per-key bindings). A missing `setup` or `actions` simply means "empty". Button content from the previous scene is kept for any button not listed in `setup`:

- `setup` — a dictionary of control references. Each key (`1b01`, `1b02`, ...) maps a physical button to a dictionary with `type`, `params` and optional `refresh`, `background`, `text_color` and `markup`:
  - `{"type":"image","params":"path"}` — load an image from `path` onto the button. PNG, JPEG, GIF, BMP, ICO, WebP and PNM are read; an image may be at most 4096 pixels wide and high (larger ones are refused, big ones scaled down first). The same applies to `image_exec` output.
  - `{"type":"image_exec","params":"program args..."}` — run `program args...` asynchronously and use its stdout as the button image; the program must print a valid image file to stdout. If it does not finish within 5 seconds, or the button is changed in the meantime, the process is killed, an error is logged, and the button shows the text "Error" in red.
  - `{"type":"text","params":"path"}` — display the first 6 columns of the first 3 lines of the file `path`, with [markup](#text-markup) applied. As for `image`, `path` must be a regular file (a device or FIFO is refused) and is read within 5 seconds.
  - `{"type":"text_value","params":"text"}` — display `text` directly (after `$` references are expanded), without reading a file or running a program. This is the simplest way to show a variable's value, e.g. `{"type":"text_value","params":"$defaults.button_brightness%"}`
  - `{"type":"text_exec","params":"program args..."}` — run `program args...` asynchronously and show its stdout the same way (first 6 columns of its first 3 lines, with markup); the program must exit on its own, and a timeout or reassignment kills it and draws "Error" in red, just like `image_exec`
  - `{"type":"launch","params":"program args..."}` — run `program args...` fully detached from this program: its own process group, no stdio, and it keeps running (re-parented to init) after this program exits, so it is never killed or waited on. The button is only a config slot; nothing is drawn on it and nothing is restored on termination
  - `{"type":"clear"}` — clear the button image
  - `background` (optional, colour, default: `defaults.background`) — override the background for this button. Allowed on `image`, `image_exec`, `text`, `text_value` and `text_exec`: for an image it is composited under transparent pixels, for text it is the canvas the glyphs are drawn on. The value may contain `$` references; a reference that resolves to something that is not a colour falls back to the default with a warning rather than failing the scene.
  - `text_color` (optional, colour, default: `defaults.text_color`) — override the glyph colour for this button. Allowed on `text`, `text_value` and `text_exec` only.
  - `markup` (optional, `tmux` or `none`, default: `defaults.markup`) — how this button's text is parsed (see [Text markup](#text-markup)). Allowed on `text`, `text_value` and `text_exec` only; written literally, not `$`-expanded.
  - `refresh` (optional, seconds, default `0`) — on `image`, `text`, `text_value`, `image_exec` and `text_exec` only, re-applies this entry on its own every `refresh` seconds, without touching any other button or re-applying the rest of the scene. `0` (or omitting it) means "apply once on scene entry, never again" — today's behavior. A button's refresh, like its content, is tied to whichever scene last explicitly defined it: switching to a scene that does not mention the button leaves both its display and its refresh schedule running; a later scene that does redefine the button replaces both, whether or not the new definition itself refreshes. Not allowed (a config error) on `clear` or `launch`, which have nothing left to redraw. A refresh restarts `image_exec`/`text_exec` the same way reassigning the button does — it kills any still-running process for that key — so pick an interval comfortably longer than the command's typical runtime, or it will be killed before it ever finishes.
- `actions` — a dictionary of per-control behavior. Keys are control references (e.g. `1b01`) and map to the actions for `short_press`, `long_press`, `double_click`, `pressed` and `released`. The complex events fire on release as described in [Defaults](#defaults), while `pressed` fires on the press edge and `released` on the release edge. An encoder reference (e.g. `1e01`) additionally maps the `turn_cw` and `turn_ccw` keys, which bind one rotation notch in each direction; pushing an encoder knob addresses the same five press events on the encoder reference. The special key `timer` maps to a single-element dictionary `{ "<seconds>": "<action>" }` — the action runs once that many seconds have passed after entering the scene. The seconds must be at least `1` (a variable holding less counts as `1`).

Use `short_press`, `long_press` or `double_click` for ordinary button actions: they fire on release and cover a full click, so a single action is all you usually need. `pressed` and `released` are low-level edge events — they fire instantly on the down/up edge and, unlike complex presses, are not held back so a double click can be recognized. Reach for them only when you truly need to react to the exact press or release instant (for example to start something on `pressed` and stop it on `released`).

Action values have these forms:
  - a bare `@` — stay on the same scene (re-applies its `setup`)
  - `@<scene>` (e.g. `@Main`) — jump to the named scene
  - `$<target> <op> <rhs>` — assign to a variable or a writable `defaults` parameter; see [Variables](#variables)
  - anything else — the path of a command to execute, followed by its parameters
  - an array of any of the above, run without waiting on each other - see below

A `$` reference anywhere in a value is substituted before the value is used; see
[Variables](#variables) for the reference syntax, the escaping rules, and the breaking
change to commands that used a literal `$`.

Commands are executed asynchronously, so a running command does not block button input or the timer. `dak` runs a command directly when it needs no shell, and through `sh -c` when it contains an unquoted shell operator - see [Commands and the shell](#commands-and-the-shell).

A leading `~` in a command line - the `params` of an `image_exec`/`text_exec`, a
`launch` value, or a plain command action (the fourth form above) - is expanded to
your home directory, same as a shell: `~` alone becomes `$HOME`, and `~/rest` becomes
`$HOME/rest`. This applies to every word of the line, the program and each argument
alike, not just the first. `~` anywhere but the very start of a word is left
untouched, and there is no `~user` support.

Assignment to a variable or a writable default happens immediately, without touching
`config.json` and without persisting across a reconnect - e.g.
`"$defaults.button_brightness := 100"` sets the device's brightness, and
`"$name := $other"` copies one variable into another. See [Variables](#variables) for
the full syntax, targets, operators and right-hand sides.

An event's value (and the `timer` value) may be a plain string, as above, or an array
of them, e.g. `"short_press": ["/usr/bin/notify-send hi", "@Main"]`, to trigger more
than one action from a single event. Every entry runs without waiting on the others to
finish - a command never blocks anything else in the list, and there can be at most one
scene-changing entry (`@` or `@scene`) per list, enforced when the config loads. `[]` is
the array form's way to spell "bound but no action" (matching `""` for the plain-string
form); an empty string *inside* a non-empty array is rejected instead of silently
skipped. A control listed in `actions` with no events at all (e.g. `"1b01": {}`) is
almost certainly a mistake and is warned about, though it is not an error. Because the
entries run in parallel, do not rely on the order of assignments within one array - see
[Actions run in parallel](#actions-run-in-parallel).

Example scenes (paths and commands below are illustrative placeholders - adjust
them to your own system and OS; `text2gif`/`aplay` are just example commands, not
tools `dak` ships or requires). `Main`'s clock button (`1b03`) uses `refresh` to
keep itself updated every second on its own, instead of the whole-scene
`"timer": {"1": "@"}` trick older configs needed (still shown on `on_start` and
`Test`, and still the only option for anything a per-button `refresh` cannot
express, like switching scenes on a schedule). `Test`'s `1b01` button demonstrates
the array form: one `short_press` plays a sound and returns to `on_start`, instead
of needing two separate buttons:

```json
{
  "on_start": {
    "setup": {
      "1b01": { "type": "image", "params": "/path/to/icon.png" },
      "1b02": { "type": "image_exec", "params": "text2gif -t Start" },
      "1b03": { "type": "text_exec", "params": "date +%H:%M" },
      "1b04": { "type": "text", "params": "/tmp/aaa.txt" }
    },
    "actions": {
      "1b01": { "short_press": "@", "long_press": "", "double_click": "", "pressed": "", "released": "" },
      "1b02": { "short_press": "@Test", "long_press": "", "double_click": "", "pressed": "", "released": "" },
      "timer": { "1": "@Main" }
    }
  },
  "Main": {
    "setup": {
      "1b03": { "type": "text_exec", "params": "date +%H:%M", "refresh": 1 },
      "1b04": { "type": "text", "params": "/tmp/aaa.txt" }
    },
    "actions": {}
  },
  "Test": {
    "setup": {
      "1b02": { "type": "image_exec", "params": "text2gif -t Test" },
      "1b03": { "type": "clear" }
    },
    "actions": {
      "1b01": { "short_press": ["aplay /usr/share/sounds/sound-icons/prompt.wav", "@on_start"], "long_press": "", "double_click": "", "pressed": "", "released": "" },
      "timer": { "1": "@" }
    }
  }
}
```

### Devices

The `devices` section declares the individual devices the config drives. Its keys are **logical device ids** (single digits `1`–`9`, the same digits the control references use), and each value is a device definition — the exact JSON that `dak --map` prints when it has walked you through picking a device and capturing its buttons and encoders:

```
dak --map
```

Each `buttons` entry maps a button `number` to the raw codes it sends when pressed and released, and whether the button has a screen (`screen` `true`/`false` with its `draw_id`). Each `encoders` entry maps an encoder `number` to its `cw`/`ccw` codes — one `turn_cw`/`turn_ccw` action per rotation notch — and, after the wizard replays a knob push, its `press`/`release` codes; an encoder without push codes still turns, but its knob push is ignored at runtime.

`protocol_version` is optional (omit it, or set it to JSON `null`, to fall back to the
default; otherwise `1`, `2` or `3`): it picks which of `mirajazz`'s connection protocol variants `dak` speaks to
this device with (see [Help me support more devices](#help-me-support-more-devices)
for the wider device family this matters for). `dak --map` fills it in with the
recognized device kind's own default and prints the same value to the console while
running; set it by hand to override that default for a specific unit, e.g. if a kind
this project hasn't verified itself needs a different value than the one currently
wired up for it.

A device definition looks like this:

```json
{
  "device_id": "0300:3002",
  "device_name": "Ajazz HOTSPOTEKUSB HID DEMO",
  "serial": "unknown",
  "key_count": 9,
  "encoder_count": 3,
  "screens": 6,
  "protocol_version": 2,
  "buttons": [
    { "number": 1, "press": 1, "release": 1, "screen": true, "draw_id": 1 },
    { "number": 2, "press": 2, "release": 2, "screen": true, "draw_id": 2 }
  ],
  "encoders": [
    { "number": 1, "cw": 144, "ccw": 145, "press": 146, "release": 146 }
  ]
}
```

At startup each definition is matched against the discovered hardware:

- A definition whose serial is anything but `"unknown"` matches only the device reporting that exact serial, which tells identical devices apart.
- A definition whose serial is `"unknown"` falls back to comparing the VID:PID string (`device_id` vs. the device's vendor/product ids), so devices without serials still work as long as only one of their kind is connected.
- When more than one attached device matches a definition, none of them is used and a warning says so: USB serial numbers are neither secret nor authenticated, so a second device with the same serial may be impersonating your keypad (it would see everything drawn on the buttons, and its "presses" would run your actions). A lost keypad is only reconnected to a device with the serial it had.

Every matched device is connected using the key and encoder counts from its own definition and driven with the shared scenes: the `on_start` scene is applied on it, and its buttons/timers run the `setup` and `actions` entries, addressed by the device's own id. A device defined in config but not found is reported with a warning, a discovered device with no config definition is ignored with a warning, and when no configured device is found the program exits with status 4 (see "Exit status" in `dak(1)`).

A device that disappears while dak is running - the computer goes to sleep, the keypad is unplugged, or the USB bus resets - does not stop the program. dak prints `device #N disconnected (...); waiting for it to come back` and looks for the same device (matched the same way as at startup): right away, then every `device_reconnect_interval` seconds (default 15), for up to `device_reconnect_max_attempts` attempts (default 0 = forever). Both can be set in `defaults` or per device, inside the device's definition:

```json
"1": { "device_id": "0300:3002", "serial": "unknown", "device_reconnect_interval": 5, "device_reconnect_max_attempts": 60, "...": "..." }
```

When the attempts run out, dak prints `error: device #N did not come back after M attempts; giving up on it; send SIGUSR1 to look for it again` and stops driving that device, releasing its lock; other devices keep running. `SIGUSR1` (`pkill -USR1 -x dak`, `systemctl --user kill -s USR1 dak`) starts a fresh round of attempts. Once no device is left, dak exits with status 4 when run from a terminal; as a service (`--detach`, or under systemd) it keeps running and waits for `SIGUSR1`. Once the device is back, dak prints `device #N reconnected (...)`, reapplies the current brightness and repaints exactly what was on the buttons before: the current scene, buttons inherited from earlier scenes, and variables are all kept, refreshing buttons resume, and `text_exec`/`image_exec` programs run again. A key held down at the moment of the disconnect is treated as released. Ctrl-C or `SIGTERM` still stops dak while waiting. Only the very first connection at startup failing is fatal for a device; other devices keep running either way.

**FreeBSD:** reconnecting may be flaky there and needs more troubleshooting. It worked reliably when the keypad was reset from inside a FreeBSD 15.1 VM (`usbconfig power_off`/`power_on`, `usbconfig reset`), but after unplugging and re-plugging it through VM USB passthrough the keypad once stopped answering and the kernel could not re-enumerate it (`USB_ERR_TIMEOUT`), leaving dak waiting for a device that never came back. It has not been tried on bare-metal FreeBSD yet.

Driving multiple devices at once (multiple entries under `devices`, each on its own connection and input loop) is implemented - see `main.rs`'s `run_device`, spawned once per matched device - but has only been exercised with mocked devices in tests, never against two or more real keypads attached at the same time. Treat it as unverified in practice until someone confirms it against actual hardware.

A complete config combining both sections looks like:

```json
{
  "scenes": {
    "on_start": {
      "setup": {
        "1b01": { "type": "image", "params": "/path/reader.ico" }
      },
      "actions": {
        "timer": { "1": "@Main" }
      }
    }
  },
  "devices": {
    "1": {
      "device_id": "0300:3002",
      "device_name": "Ajazz HOTSPOTEKUSB HID DEMO",
      "serial": "unknown",
      "key_count": 9,
      "encoder_count": 3,
      "screens": 6,
      "protocol_version": 2,
      "buttons": [
        { "number": 1, "press": 1, "release": 1, "screen": true, "draw_id": 1 }
      ],
      "encoders": []
    }
  }
}
```

### Logging

The optional top-level `logging` section decides where log lines go and which are
written. Without it dak does what is normal for how it was started, so most setups
never need it:

- **run from a terminal** — lines go to the console (info on stdout, warnings and
  errors on stderr), as before;
- **run by systemd** — lines go to the journal with their priority, so
  `journalctl --user -u dak -p warning` shows only the problems. journald adds the
  timestamps, unit name and pid itself, and forwards to syslog if the system is set
  up that way;
- **detached** from the terminal — lines go to syslog.

```json
"logging": {
  "output": ["console", "file"],       // or "auto" (default), "journal", "syslog"
  "file": "~/.local/state/dak/dak.log", // this is the default location
  "syslog_facility": "user",            // or "daemon", "local0" ... "local7"
  "level": "info",                      // "error", "warning", "info" or "debug"
  "debug": ["device", "scene"],         // debug subsystems, like -d
  "timestamps": "auto"                  // "auto" (file only), true or false
}
```

| Key | Meaning | Default |
|---|---|---|
| `output` | one or more of `console`, `journal` (stderr with `<N>` priority prefixes), `syslog`, `file`; or `auto` alone | `"auto"` |
| `file` | log file for the `file` output; `~` is expanded, the directory is created; a symlink, hard link, other user's file or non-regular file is refused | `$XDG_STATE_HOME/dak/dak.log`, else `~/.local/state/dak/dak.log` |
| `syslog_facility` | syslog facility | `user` |
| `level` | most detailed level written; errors are always written, `warning` also hides the banner and connect lines | `info` |
| `debug` | debug subsystems (`device`, `scene`, `actions`, `fonts`); written only at level `debug` | none |
| `timestamps` | `auto` stamps only file lines (journal and syslog stamp their own), `true` stamps console, journal and file lines | `auto` |

The command line wins over the config: `--log-level` replaces `level`, `-d` adds
subsystems and (unless `--log-level` is given) raises the level to `debug`, and
`--log-file`/`--syslog` add their output next to the configured ones. A log file that
cannot be opened stops dak at startup with exit status 3. Lines from before the config
is read (banner, config location, config errors) always go to the console, or the
journal under systemd.

### Running in the background

`dak --detach` runs dak as a classic daemon: it forks into the background, starts a new
session, changes to `/` and points stdin/stdout/stderr at `/dev/null`. The config and
the log outputs are checked first, so their errors still show in the terminal, and the
command only returns once the daemon is up - with status 0 and e.g.
`dak is running in the background: 1 device connected` - or with the daemon's own exit
status and last error when it could not start (e.g. status 4 when no configured keypad
is attached). Once detached, `auto` logging goes to syslog; set `logging` or pass
`--log-file` for a file instead. `--pid-file PATH` records the process id (also without
`--detach`) and removes the file on exit.

Under systemd don't detach: the `.deb` ships a `Type=notify` user unit
(`systemctl --user enable --now dak`); without systemd (FreeBSD) start it from your
desktop's autostart with the shipped `dak.desktop` example, or from `~/.xinitrc`, and
stop it at logout with `pkill -u "$USER" -x dak`. See "Running as a service" in
[INSTALL.md](INSTALL.md), which also has udev/devd hooks that make dak pick a keypad up
when it is plugged in. Run as a unit, dak tells systemd when it is ready (`READY=1`, with a `STATUS=` line) and when it is
stopping. Commands started by actions and `text_exec`/`image_exec` always get
`/dev/null` as stdin, so a program waiting for input can never hang on the terminal,
and a failing `text_exec`/`image_exec` program's stderr is quoted in the error.

### Signals

| Signal | Effect |
|---|---|
| `SIGINT` (Ctrl-C), `SIGTERM` | stop cleanly: clear the changed buttons, shut the keypads down, exit 0; a second one exits at once |
| `SIGHUP` | reload: reopen the log file, re-read the config; an invalid one is reported and the running one kept, a valid one replaces logging and restarts every keypad from `on_start` with fresh variables (locks of keypads still used are kept, new ones are picked up) |
| `SIGUSR1` | rescan: keypads that gave up reconnecting try again, configured keypads that were missing or busy are looked for again; running ones are left alone |

When no configured keypad is available, dak exits with status 4 from a terminal but
keeps running (waiting for `SIGUSR1`) as a service, so a keypad plugged in later can be
picked up without a restart loop.

### One dak per keypad

Only one `dak` drives a keypad at a time, whichever user started it: two would both
paint the buttons and both react to every press. Before opening a keypad dak locks a
file named after it (`/run/lock/dak-<vid>-<pid>-<serial>.lock`, or under `/tmp` where
`/run/lock` does not exist, or `$DAK_LOCK_DIR`) and writes who holds it; the kernel
releases the lock whenever that dak ends, even after a crash. When another dak has it:

- by default the keypad is skipped with a warning such as
  `device 0300:3002 s/n ABCD1234EF56 is in use by dak (user alice, pid 1234, since ...)`,
  and if no configured keypad is left dak exits with status 5;
- with `--wait` dak waits until it is released and then takes it - handy when switching
  users: the next user's dak picks the keypad up as soon as the previous one stops;
- with `--replace` dak sends the holder `SIGTERM`, waits up to 10 s for it to clean up,
  and takes over. Only for your own instances, or anyone's as root. Because every user
  can write to lock files, dak first checks that the recorded process really is a dak
  running as the recorded user, and refuses to signal it otherwise.

The lock is kept while a lost keypad is being waited for, so nobody takes it over in
the meantime. `dak --map` locks the keypad too, and refuses one in use.

The lock directory is shared by all users, so any local user can hold (or block) a
keypad's lock; dak then only refuses or waits, it never trusts what the file says. A lock
file that is a symlink, a hard link or not a regular file is refused. Where this matters
(a multi-user machine with untrusted users), point `DAK_LOCK_DIR` at a directory only
the keypad's users can write to.

## Device install

See [INSTALL.md](INSTALL.md) for one-time device/permissions setup (Linux udev
rules, FreeBSD hidraw setup).

## Help me support more devices

DAK is built on [`mirajazz`](https://crates.io/crates/mirajazz), which targets the whole
family of Ajazz- and Mirabox-branded "stream controller" keypads: the two brands sell the
same OEM hardware under different USB vendor/product IDs, and `mirajazz` groups devices by
an internal "protocol version" rather than by brand. DAK recognizes (via `dak --map` and
normal startup) every device ID listed in the table below, taken from
[`opendeck-akp03`](https://github.com/4ndv/opendeck-akp03)'s "Supported devices" list - the
reference OpenDeck plugin the `mirajazz` author built for exactly this device family.

**Only the Ajazz AKP03E (rev. 2) row is actually verified against real hardware by this
project.** Every other row is wired up exactly as `opendeck-akp03` documents it (protocol
version and image format included) but has not been tested by anyone working on DAK - best
case it works out of the box, worst case it connects but renders images incorrectly, or
fails to connect cleanly (an error, not a crash).

| Device | USB ID | Verified? |
| --- | --- | --- |
| Ajazz AKP03 | `0300:1001` | No |
| Ajazz AKP03E | `0300:1002` | No |
| Ajazz AKP03R | `0300:1003` | No |
| **Ajazz AKP03E (rev. 2)** | **`0300:3002`** | **Yes** |
| Ajazz AKP03R (rev. 2) | `0300:3003` | No |
| Mirabox N3 | `6602:1000` | No |
| Mirabox N3 | `6602:1002` | No |
| Mirabox N3 | `6603:1002` | No |
| Mirabox N3 | `6603:1003` | No |
| Soomfon Stream Controller SE | `1500:3001` | No |
| Mars Gaming MSD-TWO | `0B00:1001` | No |
| TreasLin N3 | `5548:1001` | No |
| Redragon Skyrider SS-551 | `0200:2000` | No |

`dak --map` exists specifically to walk through and capture whatever button/screen/encoder
layout is actually connected, for any of the devices above, rather than assuming one.

If you're running DAK against a device from the table above (verified or not), or one with
a USB ID not listed at all, please [open a GitHub
issue](https://github.com/theholm/dak/issues) with:

1. Your device's raw USB vendor/product ID (from `lsusb`, Windows Device Manager, or
   similar) if `dak --map` doesn't recognize it at all, or the full JSON output of
   `dak --map` if it does, and
2. The output of a normal run with `-d device` enabled (`dak -d device`), pressing
   every button and turning/pushing every encoder at least once so its codes show up
   in the log, and
3. Whether the button screens actually rendered correctly (for a device not yet marked
   verified above) - the single most useful thing you can confirm that this project has
   no way to check itself without owning the hardware.

Both together let us build up a database of which models report which raw codes and which
ones actually work end-to-end, without needing physical access to every device model
ourselves.

**Side/secondary screens are not supported.** Some Mirabox devices (e.g. the Mirabox
293S/293SV3 family) have an extra small LCD screen that isn't tied to any button or
encoder. `mirajazz` (the library DAK is built on) has no working way to address such a
screen - image writes are only ever keyed by button index, and while its source has
leftover scaffolding suggesting a screen concept was once planned (an unused `ImageRect`
type and `MirajazzError::NoScreen` variant), nothing in the library actually sends to one.
Until `mirajazz` gains real support for this, DAK cannot drive these secondary screens
either.

## TODO / IDEAS

See [TODO.md](TODO.md).

## License

This project is licensed under the **GNU Affero General Public License v3.0** (AGPL-3.0). See [LICENSE](LICENSE) for the full license text. This program is free software: you can redistribute it and/or modify it under the terms of the AGPL as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

The fonts embedded in the binary keep their own licences: DejaVu Sans Mono (Bitstream Vera licence, see [fonts/LICENSE.txt](fonts/LICENSE.txt)) and Noto Emoji (SIL Open Font License 1.1, see [fonts/OFL.txt](fonts/OFL.txt)). The packages carry all three licence texts in a single `copyright` file (see [debian/copyright](debian/copyright)).
