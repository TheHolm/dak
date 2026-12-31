# Accepted risk: the unmaintained ttf-parser (RUSTSEC-2026-0192)

Why `dak` keeps the unmaintained `ttf-parser` for now, the migration plan and the triggers for doing it sooner; tracked in `BUGS.md` and `TODO.md` item 12.

Decided during the v1.0.1 dependency update (2026-12): dak keeps `ttf-parser` for now
and it is the only finding left in the advisory database. Since the dependency check
became `cargo deny check advisories` (see [ci-advisories.md](ci-advisories.md)) it is
an explicit, reasoned exception in `deny.toml`'s `ignore` list, because `deny.toml` makes
unmaintained crates fail the check. Removing it from the list is part of fixing it
(`TODO.md` item 12); any other unmaintained, unsound or yanked crate fails the release
and opens an issue.

**Why it is acceptable.** The advisory is an abandonment notice, not a CVE. Behind it is
harfbuzz/ttf-parser#217: an unpublished algorithmic-complexity (CWE-407) weakness that
bypasses the crate's own guards, i.e. a CPU-exhaustion hang on a crafted font. The crate
is `forbid(unsafe_code)`, so memory corruption or code execution is not on the table.
dak parses only the embedded fonts and the paths in the user's own config
(`defaults.fonts`, loaded once at startup, 256 MiB cap); no font ever comes from a
button's program output, the network or a lock file. So the worst case needs a user to
install a hostile font themselves and then see dak spin at startup. `README.markdown` and
`dak-config(5)` tell users to configure only fonts they trust.

**Where it comes from.** Direct: `src/text.rs` (`em_box`, `scan_font`, `NoOutline`).
Indirect: `ab_glyph` -> `owned_ttf_parser` -> `ttf-parser`, which does all glyph lookup,
metrics and outline work. Removing only the direct use would not clear the warning.
`ab_glyph` has the same open question upstream (alexheretic/ab-glyph#125, and a draft
"Port to Skrifa", #122, still blocked on vertical metrics dak does not use).
`fontdue` and `rusttype` depend on `ttf-parser`/`owned_ttf_parser` as well, so they are
no way out.

**The way out, when it is worth doing.** Replace `ab_glyph` and `ttf-parser` with `skrifa`
(Google's fontations, actively maintained) plus `ab_glyph_rasterizer`, which has no
`ttf-parser` dependency. dak's `ab_glyph` use is small (glyph ids, advances, ascent/
descent/units per em, outline drawing, `px_bounds`, `glyph_raster_image2`, font bytes).
Plan: a thin wrapper keeping `text.rs`'s call shapes; `.ttc` faces via
`FontRef::from_index`; the `cmap` walk via `charmap().mappings()`; colour bitmaps via
`bitmap_strikes()`; COLR/SVG detection via `read-fonts` table access; keep
`tests/colour_fonts.rs` and `tests/cjk_fonts.rs` as the regression suite and compare
rendered pixels of the embedded fonts old versus new before removing `ab_glyph`. It is a
feature-sized change (likely a minor release), not a patch. Revisit sooner if
`ab_glyph` ships a skrifa port, if `ttf-parser` gets a maintainer (the issue was
reopened in 2026-08 by someone claiming to be its last releaser), or if the weakness is
published with a real exploit path.
