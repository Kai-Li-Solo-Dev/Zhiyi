"""Compatibility re-export shim for zhiyi.prep_checks."""
from zhiyi.prep_checks import (
    CHEAT_LINE_RE,
    COMPARE_FILE,
    CORE_DIR,
    THIS_DIR,
    VALID_LANGS,
    VALID_WRITERS,
    _extract_backticks,
    _strip_outer_paren_notes,
    check_prep,
    find_structure_map,
    parse_mode,
    parse_structure_map,
    parse_words_md,
    product_result,
)

__all__ = [
    'CHEAT_LINE_RE', 'COMPARE_FILE', 'CORE_DIR', 'THIS_DIR',
    'VALID_LANGS', 'VALID_WRITERS', '_extract_backticks',
    '_strip_outer_paren_notes', 'check_prep', 'find_structure_map',
    'parse_mode', 'parse_structure_map', 'parse_words_md', 'product_result',
]
