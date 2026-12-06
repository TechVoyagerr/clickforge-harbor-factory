import pytest
import click
from click.formatting import HelpFormatter
from click._compat import term_len


def test_write_table_simple_and_indent():
    fmt = HelpFormatter()
    with fmt.indentation():
        fmt.write_table(["Name", "Status"], [["api", "up"], ["worker", "down"]])
    out = fmt.getvalue().splitlines()
    assert out[0] == "  Name    Status"
    assert out[1] == "  ------  ------"
    assert out[2] == "  api     up"
    assert out[3] == "  worker  down"


def test_write_table_grid_border():
    fmt = HelpFormatter()
    fmt.write_table(["ID", "Val"], [[1, "x"], [2, "yy"]], border="grid")
    lines = fmt.getvalue().splitlines()
    assert lines[0] == "+----+-----+"
    assert lines[1] == "| ID | Val |"
    assert lines[2] == "+====+=====+"
    assert lines[3] == "| 1  | x   |"
    assert lines[5] == "| 2  | yy  |"
    assert lines[-1] == "+----+-----+"


def test_write_table_ansi_width_alignment():
    fmt = HelpFormatter()
    styled_ok = click.style("OK", fg="green")
    fmt.write_table(["Svc", "State"], [["auth", styled_ok], ["billing", "FAIL"]], border="grid")
    lines = fmt.getvalue().splitlines()
    # Visible width of all grid rows must match exactly despite ANSI escape codes
    visible_lengths = {term_len(line) for line in lines}
    assert len(visible_lengths) == 1


def test_write_table_empty_rows():
    fmt = HelpFormatter()
    fmt.write_table(["ColA", "ColB"], [], border="simple")
    lines = fmt.getvalue().splitlines()
    assert len(lines) == 2
    assert lines[0] == "ColA  ColB"
    assert lines[1] == "----  ----"


def test_write_table_validation_errors():
    fmt = HelpFormatter()
    with pytest.raises(ValueError):
        fmt.write_table(["A", "B"], [["only-one"]])
    with pytest.raises(ValueError):
        fmt.write_table(["A"], [["x"]], border="double")
    with pytest.raises(ValueError):
        fmt.write_table([], [])
