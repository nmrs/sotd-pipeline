# Extraction Pattern Priority Buckets

This document defines the priority system for extraction patterns used in the SOTD pipeline extract phase. Examples are shown for the "Razor" field, but patterns apply to all fields (razor, blade, brush, soap).

## Bucket 1 (High Priority - Patterns 0-15 with Explicit Markers)

These patterns have explicit field markers (colon `:` or dash `-`) and are unambiguous. All of these should be tried before the ambiguous pattern (pattern 16).

**Pattern Priority Within Bucket 1:**
- **Pattern 0**: Requires list item prefix (`*` or `-`) - highest priority for list items
- **Pattern 1**: No list item prefix - lower priority for narrative text
- **Patterns 2-15**: Other explicit marker patterns

## Bucket 1.5 (Medium Priority - Patterns 14-15 with Equals Sign)

These patterns have explicit field markers using equals sign (`=`) and have medium priority (after `:` and `-` but before ambiguous patterns).

**Pattern Priority Within Bucket 1.5:**
- **Pattern 14**: Requires list item prefix (`*` or `-`) with equals sign - `* Field = Value`
- **Pattern 15**: No list item prefix with equals sign - `Field = Value`

### Simple Formats
- `Razor: Value`
- `Razor : Value` (with space before colon)
- `Razor- Value` (no space before dash)
- `Razor - Value` (with space before dash)
- `* Razor: Value` (with bullet)
- `- Razor: Value` (with dash bullet)
- `* Razor - Value` (with bullet and dash separator)
- `- Razor - Value` (with dash bullet and dash separator)
- `* Razor = Value` (with bullet and equals sign - medium priority)
- `Razor = Value` (with equals sign - medium priority)

### Markdown/Formatting Formats
- `* **Razor:** Value` (markdown bold with colon)
- `* **Razor**: Value` (markdown bold with colon, space before colon)
- `* **Razor** - Value` (markdown bold with dash)
- `**Razor:** Value` (markdown bold, no bullet)
- `**Razor**: Value` (markdown bold, no bullet, space before colon)
- `* **Razor - Value**` (markdown bold with dash, value also bold)
- `- **Razor:** Value` (dash bullet with markdown bold)
- `* **Razor** Value` (markdown bold, no separator - still has markdown formatting)
- `##Razor## - Value` (double hash format)
- `* ##Razor## - Value` (bullet with double hash)
- `__Razor:__ Value` (underscore format)
- `* __Razor:__ Value` (bullet with underscore)
- `* **Razor //** Value` (forward slash separator)
- `🪒 *Razor:* Value` (emoji-prefixed with markdown)
- `*Razor:* Value` (markdown italic with colon)
- `*Razor - Value*` (markdown italic with dash)

### Special Formats
- `✓Razor: Value` (checkmark format - single pattern handles both `✓Razor:` and `✓ Razor:`)
- `✓Razor - Value` (checkmark with dash - single pattern handles both `✓Razor -` and `✓ Razor -`)

## Bucket 2 (Low Priority - Pattern 16, Ambiguous)

This pattern has NO explicit markers (no colon, dash, or equals sign) and is prone to false positives. Should only be tried after all explicit marker patterns fail.

- Pattern 16: `Razor Value` (just space, no colon/dash/equals - matches "Razor Game Changer" but also "Razor was still smooth")

## Notes

- Patterns are currently ordered 0-16 in the code (17 patterns total)
- Patterns 0-15: All have explicit markers (colon `:` or dash `-`) and are high priority
  - Pattern 0: Requires list item prefix (`*` or `-`) - preferred for structured lists
  - Pattern 1: No list item prefix - matches narrative text with explicit markers
- Patterns 14-15: Have explicit markers with equals sign (`=`) and are medium priority
  - Pattern 14: Requires list item prefix (`*` or `-`) with equals sign
  - Pattern 15: No list item prefix with equals sign
- Pattern 16: Ambiguous space format (no explicit markers) - the only problematic pattern and is lowest priority

## Implementation Status

✅ **COMPLETED**: Pattern priority system has been implemented. The extraction logic runs two passes, line-major: the high pass tries patterns 0-15 on each line in order (earlier lines first), and the low pass tries pattern 16 only if no high-priority pattern matched anywhere. Pattern 0 (with list item prefix) is tried before pattern 1 (without prefix), ensuring list items are preferred over narrative text on the same line.

## Previous Problem Cases (Now Fixed)

- `Razor was still smooth but was not effective cutter` - Previously matched Bucket 2 pattern 16
- `Razor: WECK Hair Shaper - Pink Scales` - Now correctly matches Bucket 1 pattern 2 (explicit marker), even when narrative text appears earlier

## Solution Implemented

The extraction logic processes lines in order, in two passes:

- High pass: for each line in order, try patterns 0-15 (alias order, then pattern order within an alias). The first match wins and extraction stops.
- Low pass: only if no high-priority pattern matched on any line, retry the lines in order against pattern 16 (ambiguous).
- Pattern 0 (with list item prefix) is tried before pattern 1 (without prefix), ensuring list items are preferred over narrative text on the same line.
- Patterns with `:` and `-` markers (0-13) are tried before patterns with `=` markers (14-15) within an alias.
- This ensures explicit markers (patterns 0-15) are always preferred over the ambiguous pattern (16), and an earlier line's match always wins over a later line's, regardless of pattern number.

### Cross-Alias Priority Enforcement

**IMPORTANT**: Within one line, patterns are tried alias-major, not pattern-major. This means:
- All of the first alias's high-priority patterns (0-15) are tried before any of the next alias's patterns on the same line.
- Patterns 14-15 (equals sign, medium priority) are tried after patterns 0-13 but before pattern 16 within an alias.
- Pattern 16 (ambiguous, lowest priority) is only tried after all explicit patterns (0-15) have been tried for all aliases on all lines.

**Example**: For the soap field with aliases "soap" and "lather", on one line:
- Patterns 0-15 for "soap" are tried (in order)
- Patterns 0-15 for "lather" are tried (in order)
- ... (continues through all lines, high pass first)
- Pattern 16 for "soap" is tried (only after the high pass failed on every line)
- Pattern 16 for "lather" is tried

A match on an earlier line always wins over any match on a later line, even if the later line's pattern has a lower number. Within one line, the first alias's patterns win over the next alias's, so an explicit "Soap:" match beats a "Lather:" match on the same line even though both are explicit markers.

## Wrapped Field Continuations (Trailing Dash)

Some comments split a field value across two lines after a brand separator dash:

```
* **Brush:** Chisel and Hound -
"DinoS'mores" w/26 mm v27 Fanchurian
* **Razor:** GEM - Micromatic Open Comb
```

After a successful line match, extract joins the next line onto the value when:

1. The extracted value ends with `-`
2. The next line exists and is non-blank
3. The next line is **not** a field marker (including non-extracted labels like `Post Shave`)

This keeps stylistic trailing dashes before the next field (`DG - The Muse -` → `* **Post Shave:** …`) unchanged, and does not join across blank lines into commentary.

Validated against 2024–2026 comment data: only genuine wrap cases matched; no commentary false positives.

