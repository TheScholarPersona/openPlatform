"""EVENTFLOW domain rules without I/O.

The package has no dependency on the database, the web framework or the solver. Everything here is
deterministic and unit-testable: time conversion, order transitions, the independent plan validator and
the forecast projection.
"""
