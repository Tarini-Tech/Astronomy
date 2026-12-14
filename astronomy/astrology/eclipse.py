"""Solar and lunar eclipses with Sutak timings, from the ``astronomy`` package.

The second half of the backend's Swiss Ephemeris boundary (see ephemeris.py):
replace this import to move the computation into a separate service.
"""
from astronomy.eclipse import Eclipse  # noqa: F401  (re-exported)
