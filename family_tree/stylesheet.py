"""Cytoscape.js stylesheet for the family tree graph.

Defines visual rules for person nodes (sex-coded colours, deceased dimming),
family connector nodes, and edge types (spousal / divorced / parent-child).
"""
from .config import COLORS, NODE_WIDTH, NODE_HEIGHT

STYLESHEET = [
    # ── Nodes ──────────────────────────────────────────────────────────────
    {
        'selector': 'node',
        'style': {
            'width':              NODE_WIDTH,
            'height':             NODE_HEIGHT,
            'shape':              'round-rectangle',
            'background-color':   COLORS['unknown'],
            'border-color':       COLORS['unknown_border'],
            'border-width':       2,
            'label':              'data(label)',
            'font-size':          '11px',
            'font-family':        'system-ui, -apple-system, sans-serif',
            'text-wrap':          'wrap',
            'text-max-width':     NODE_WIDTH - 6,
            'text-valign':        'center',
            'text-halign':        'center',
            'color':              '#f0f0f0',
            'text-outline-color': '#000000',
            'text-outline-opacity': 0.35,
            'text-outline-width': 1,
            'line-height':        1.25,
        }
    },
    {
        'selector': '.male',
        'style': {
            'background-color': COLORS['male'],
            'border-color':     COLORS['male_border'],
        }
    },
    {
        'selector': '.female',
        'style': {
            'background-color': COLORS['female'],
            'border-color':     COLORS['female_border'],
        }
    },
    {
        'selector': '.deceased',
        'style': {'opacity': 0.8, 'border-style': 'double', 'border-width': 3}
    },
    {
        'selector': '.no-data',
        'style': {
            'background-color': '#555555',
            'border-style':     'dashed',
            'border-color':     '#888888',
            'color':            '#aaaaaa',
        }
    },
    {
        'selector': ':selected',
        'style': {
            'border-color': COLORS['selected_border'],
            'border-width': 3,
            'opacity':      1,
        }
    },

    # Family connector nodes — tiny dots between couples
    {
        'selector': '.fam-node',
        'style': {
            'width':            10,
            'height':           10,
            'shape':            'ellipse',
            'background-color': COLORS['edge_spousal'],
            'border-width':     0,
            'label':            '',
            'opacity':          0.9,
        }
    },
    {
        'selector': '.fam-node.divorced',
        'style': {'background-color': COLORS['edge_divorced']}
    },

    # ── Edges ──────────────────────────────────────────────────────────────
    {
        'selector': 'edge',
        'style': {'opacity': 0.8}
    },
    {
        'selector': '.parent-child',
        'style': {
            'line-color':          COLORS['edge_parent_child'],
            'target-arrow-color':  COLORS['edge_parent_child'],
            'target-arrow-shape':  'none',
            'curve-style':         'taxi',
            'taxi-direction':      'vertical',
            'taxi-turn':           '50%',
            'taxi-turn-min-distance': 12,
            'width':               2,
            'opacity':             0.85,
        }
    },
    {
        'selector': '.spousal',
        'style': {
            'line-color':         COLORS['edge_spousal'],
            'line-style':         'solid',
            'curve-style':        'straight',
            'width':              2.5,
            'target-arrow-shape': 'none',
            'opacity':            0.9,
        }
    },
    {
        'selector': '.divorced',
        'style': {
            'line-color':        COLORS['edge_divorced'],
            'line-style':        'dashed',
            'line-dash-pattern': [4, 3],
        }
    },
]


# ── Highlight styles (used by hover / search / issue callbacks) ───────────
DIM_NODE = {'selector': 'node', 'style': {'opacity': 0.12}}
DIM_EDGE = {'selector': 'edge', 'style': {'opacity': 0.05}}

# ── Hover classes (toggled client-side by the hover handler in app.py) ────
HOVER_STYLES = [
    {'selector': '.dimmed',       'style': {'opacity': 0.12}},
    {'selector': 'edge.dimmed',   'style': {'opacity': 0.05}},
    {'selector': '.related',      'style': {'opacity': 1}},
    {'selector': 'edge.related-edge',
     'style': {'opacity': 1, 'width': 3.5, 'z-index': 10}},
    {'selector': 'node.hovered',
     'style': {'opacity': 1, 'border-color': COLORS['selected_border'], 'border-width': 3}},
]
STYLESHEET = STYLESHEET + HOVER_STYLES
