import streamlit as st

_DEFAULTS = {
    "truss": None,
    "forces": {},
    "section_forces": {},
    "reactions": {},
    "solvability": None,
    "node_properties": {},  # canvas_node_idx -> {"support": str, "Fx": float, "Fy": float}
    "scale": 60.0,
    "solve_method": "joint",
    "section_member_ids": [],
    "ai_explanation": "",
    "json_draft": "",
    "canvas_objects_hash": None,
}


def init_state():
    for k, v in _DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = v


def reset_results():
    for k in ("forces", "section_forces", "reactions", "ai_explanation"):
        st.session_state[k] = _DEFAULTS[k]


def reset_all():
    for k, v in _DEFAULTS.items():
        st.session_state[k] = v
