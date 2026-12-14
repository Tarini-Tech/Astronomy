# No planet position cache is plugged in. A position reused from within a
# minute depends on what else the process computed before it, so a service
# shared by many callers would answer differently under different load. Every
# position is computed exactly (position_cache.py stays for callers that opt in
# with ephemeris.set_position_cache).
