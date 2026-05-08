"""
colors.py — Single source of truth for ANSI terminal colors.

Import from here in every file that needs Colors:
    from colors import Colors
"""


class Colors:
    # Core semantic colors
    CYAN    = '\033[38;5;45m'    # Arc-reactor blue-cyan  — info / context
    GREEN   = '\033[38;5;82m'    # Bright lime-green      — success / positive
    RED     = '\033[38;5;196m'   # Pure red               — errors / critical
    YELLOW  = '\033[38;5;220m'   # Amber-gold             — warnings / learning
    BLUE    = '\033[38;5;33m'    # Deep electric blue     — accents
    MAGENTA = '\033[38;5;201m'   # Hot magenta            — highlights
    ORANGE  = '\033[38;5;208m'   # Iron Man orange        — alerts
    # Text modifiers
    BOLD    = '\033[1m'
    DIM     = '\033[2m'
    ITALIC  = '\033[3m'
    END     = '\033[0m'
