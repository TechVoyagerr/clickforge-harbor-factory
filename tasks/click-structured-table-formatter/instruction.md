# Add ANSI-Aware `HelpFormatter.write_table` Method

## Objective
Add a structured tabular rendering API `HelpFormatter.write_table(headers, rows, col_spacing=2, border="simple")` to `click.formatting.HelpFormatter` that respects terminal indentation and ANSI escape codes.

## Requirements
1. **Method Signature & Border Styles:**
   - Implement `HelpFormatter.write_table(self, headers, rows, col_spacing=2, border="simple") -> None`.
   - Support three border styles:
     - `"plain"`: Header row followed directly by data rows, separated by `col_spacing` spaces.
     - `"simple"`: Header row, a dashed underline matching each column's visible width (`"-" * width`), then data rows.
     - `"grid"`: ASCII box borders using `+---+` horizontal borders, `+===+` separator below the header, and `| cell |` cell framing around every row.
   - Any other `border` value must raise `ValueError`.

2. **ANSI-Aware Alignment & Indentation:**
   - Column widths MUST be calculated using visible character widths (`term_len`), so ANSI-styled cells (e.g., from `click.style("OK", fg="green")`) align identically to unstyled cells.
   - Every emitted line must be prefixed by `" " * self.current_indent` (respecting `formatter.indent()` / `formatter.section()`).

3. **Input Validation:**
   - Empty `headers` must raise `ValueError`.
   - Any row whose length does not equal `len(headers)` must raise `ValueError`.

## Edge Cases
- Empty `rows` iterable must succeed and render the header (and underline/header rule for `"simple"` / `"grid"`) without raising an error.
- Cells containing non-string values (e.g., integers) should be converted cleanly via `str()`.
- Existing `HelpFormatter` methods (`write_dl`, `write_text`, etc.) must remain unchanged.
