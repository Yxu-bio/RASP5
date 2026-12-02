"""Method-independent display defaults; saved figure palettes remain authoritative."""
import colorsys
import hashlib
import json
import unicodedata

from domain.services.range_state_color_mapper import RangeStateColorMapper as Ranges


def categorical_color(label):
    text = unicodedata.normalize('NFC', str(label).strip())
    if len(text) == 1 and 'A' <= text <= 'T':
        return Ranges.AREA_PALETTE[ord(text) - ord('A')]
    # Never depend on Python's randomized hash, observation order or state count.
    digest = hashlib.sha256(text.encode('utf-8')).digest()
    hue = int.from_bytes(digest[:4], 'big') / float(2 ** 32)
    lightness = .43 + digest[4] / 255. * .14
    saturation = .55 + digest[5] / 255. * .25
    rgb = colorsys.hls_to_rgb(hue, lightness, saturation)
    return '#%02x%02x%02x' % tuple(round(channel * 255) for channel in rgb)


def range_color(state, areas, members=None):
    normalized = str(state).strip().upper()
    if normalized in Ranges.EMPTY_STATES:
        return '#ffffff'
    if normalized in Ranges.UNKNOWN_STATES:
        return '#000000'
    members = Ranges.members_for_state(state, areas) if members is None else members
    keys = sorted({unicodedata.normalize('NFC', str(area).strip()).upper() for area in members})
    if len(keys) == 1:
        return categorical_color(keys[0])
    if keys:
        return categorical_color('range:' + json.dumps(keys, ensure_ascii=False, separators=(',', ':')))
    return categorical_color('range-label:' + normalized)


def apply_comparison_palette(result, leaf_states=()):
    """Initialize a loaded result once, without changing its science or file.

    Subsequent editing/restoring uses the same result instance, so its explicit
    palette must not be overwritten on redraw. Continuous scales are separate.
    """
    if (result is None or type(result).__name__ == 'ContinuousTraitResult'
            or getattr(result, '_comparison_palette_initialized', False)):
        return
    nodes = dict(getattr(result, 'node_results', {}) or {})
    if not nodes:
        return
    states = list(dict.fromkeys(list(getattr(result, 'state_order', []) or [])
                              + list(leaf_states)
                              + [label for node in nodes.values()
                                 for label in (getattr(node, 'pie_labels', []) or getattr(node, 'states', []) or [])]))
    areas = list(getattr(result, 'area_order', []) or [])
    members = dict(getattr(result, 'state_area_members', {}) or {})
    if areas and members:
        base = {area: categorical_color(unicodedata.normalize('NFC', str(area)).upper()) for area in areas}
        palette = Ranges.build(states, area_order=areas, base_colors=base)
        result.area_colors = dict(palette.area_colors)
        # Preserve explicit engine membership dictionaries (including long area names).
        result.state_area_members = dict(palette.state_area_members, **members)
        result.state_colors = {}
        for state in states:
            parts = result.state_area_members.get(state, [])
            result.state_colors[state] = (Ranges.mix_colors([base[a] for a in parts])
                                          if parts else palette.state_colors[state])
        result.independent_state_colors = {state: range_color(state, areas, result.state_area_members.get(state))
                                           for state in states}
        result.biogeobears_state_colors = Ranges.build_biogeobears_state_colors(
            states, area_order=areas, area_colors=base)
    else:
        result.state_colors = {state: categorical_color(state) for state in states}
    for node in nodes.values():
        labels = list(getattr(node, 'pie_labels', []) or getattr(node, 'states', []) or [])
        node.pie_colors = [result.state_colors.get(label, '#808080') for label in labels]
    result._comparison_palette_initialized = True
