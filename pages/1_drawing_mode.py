import io
import math
import sys
import os

import pandas as pd
import streamlit as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.state import init_state, reset_all, reset_results
from app.solvability import check_solvability
from truss.model import Node, Member, Load, Truss

st.set_page_config(page_title="画布绘制 | 桁架分析", layout="wide")
init_state()

try:
    from streamlit_drawable_canvas import st_canvas
    _HAS_CANVAS = True
except ImportError:
    _HAS_CANVAS = False

if not _HAS_CANVAS:
    st.error("未安装 `streamlit-drawable-canvas`，请运行：`pip install streamlit-drawable-canvas`")
    st.stop()

st.title("✏️ 画布绘制模式")

CANVAS_W = 720
CANVAS_H = 500

SUPPORT_LABELS = {"无": None, "固定铰 (pin)": "pin", "滚动 (roller)": "roller"}
SUPPORT_DISPLAY = {None: "无", "None": "无", "": "无",
                   "pin": "固定铰 (pin)", "roller": "滚动 (roller)"}


# ── Drawing-manager state ─────────────────────────────────────────────────
_DM_DEFAULTS = {
    "dm_nodes":         [],    # [{"id": int, "x": float, "y": float}, ...]
    "dm_members":       [],    # [{"id": int, "start": int, "end": int}, ...]
    "dm_node_props":    {},    # {node_id: {"support": str|None, "Fx": float, "Fy": float}}
    "dm_mode":          "add_node",   # add_node | connect | add_load | delete
    "dm_connect_first": None,  # node_id waiting for second click
    "dm_selected_node": None,  # node selected for load editing
    "dm_canvas_key":    0,     # increment to wipe accumulated canvas dots (Clear All / load edits)
    "dm_processed":     0,     # number of canvas objects already handled this canvas instance
    "dm_next_nid":      0,
    "dm_next_mid":      0,
}
for _k, _v in _DM_DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v


# ── Coordinate helpers ────────────────────────────────────────────────────
def _origin(scale: int):
    return scale, CANVAS_H - scale   # (ox_px, oy_px)


def px_to_m(px: float, py: float, scale: int):
    ox, oy = _origin(scale)
    return (px - ox) / scale, (oy - py) / scale


def snap_m(x_m: float, y_m: float):
    """Snap to nearest integer metre grid point."""
    return float(round(x_m)), float(round(y_m))


def _nearest_node(x_m, y_m, nodes, thr=0.55):
    best_d, best_id = thr, None
    for nd in nodes:
        d = math.hypot(nd["x"] - x_m, nd["y"] - y_m)
        if d < best_d:
            best_d, best_id = d, nd["id"]
    return best_id


def _nearest_member(x_m, y_m, nodes, members, thr=0.30):
    nd_map = {nd["id"]: nd for nd in nodes}
    best_d, best_id = thr, None
    for mb in members:
        n1, n2 = nd_map.get(mb["start"]), nd_map.get(mb["end"])
        if not n1 or not n2:
            continue
        ax, ay, bx, by = n1["x"], n1["y"], n2["x"], n2["y"]
        dx, dy = bx - ax, by - ay
        lsq = dx*dx + dy*dy
        if lsq < 1e-12:
            d = math.hypot(x_m - ax, y_m - ay)
        else:
            t = max(0.0, min(1.0, ((x_m-ax)*dx + (y_m-ay)*dy) / lsq))
            d = math.hypot(x_m - ax - t*dx, y_m - ay - t*dy)
        if d < best_d:
            best_d, best_id = d, mb["id"]
    return best_id


# ── Build / sync truss ────────────────────────────────────────────────────
def _build_truss() -> Truss:
    truss = Truss()
    props = st.session_state["dm_node_props"]
    for nd in st.session_state["dm_nodes"]:
        p = props.get(nd["id"], {})
        sup = p.get("support", None)
        if sup in ("None", "", "无"):
            sup = None
        truss.nodes.append(Node(nd["id"], nd["x"], nd["y"], sup))
    for mb in st.session_state["dm_members"]:
        truss.members.append(Member(mb["id"], mb["start"], mb["end"]))
    for nid, p in props.items():
        fx, fy = float(p.get("Fx", 0.0)), float(p.get("Fy", 0.0))
        if abs(fx) > 1e-12 or abs(fy) > 1e-12:
            truss.loads.append(Load(nid, fx, fy))
    return truss


def _sync_truss():
    truss = _build_truss()
    st.session_state["truss"] = truss
    st.session_state["solvability"] = check_solvability(truss)
    reset_results()


# ── Background renderer ───────────────────────────────────────────────────
def render_background(nodes, members, node_props, scale,
                      connect_first=None, selected_node=None) -> Image.Image:
    ox, oy = _origin(scale)
    x_min = -ox / scale
    x_max = (CANVAS_W - ox) / scale
    y_min = -(CANVAS_H - oy) / scale
    y_max = oy / scale

    dpi = 100
    fig = plt.figure(figsize=(CANVAS_W / dpi, CANVAS_H / dpi),
                     dpi=dpi, facecolor="#eef2f7")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor("#eef2f7")
    ax.set_xlim(x_min, x_max)
    ax.set_ylim(y_min, y_max)
    ax.set_aspect("auto")
    ax.axis("off")

    # ── grid ──────────────────────────────────────────────────────────────
    ix0, ix1 = math.ceil(x_min), math.floor(x_max)
    iy0, iy1 = math.ceil(y_min), math.floor(y_max)
    for xi in range(ix0, ix1 + 1):
        major = (xi % 5 == 0)
        ax.axvline(xi, color="#6a93c0" if major else "#adc6e0",
                   lw=1.0 if major else 0.4, zorder=0)
    for yi in range(iy0, iy1 + 1):
        major = (yi % 5 == 0)
        ax.axhline(yi, color="#6a93c0" if major else "#adc6e0",
                   lw=1.0 if major else 0.4, zorder=0)

    # ── axes ──────────────────────────────────────────────────────────────
    ax.axvline(0, color="#1e3a5f", lw=2.0, zorder=1)
    ax.axhline(0, color="#1e3a5f", lw=2.0, zorder=1)

    # Axis arrows
    ax.annotate("", xy=(x_max - 0.05, 0), xytext=(x_max - 0.7, 0),
                arrowprops=dict(arrowstyle="->", color="#1e3a5f", lw=1.5), zorder=2)
    ax.text(x_max - 0.02, -0.3, "x (m)", fontsize=6.5, ha="right",
            color="#1e3a5f", fontweight="bold", zorder=2)
    ax.annotate("", xy=(0, y_max - 0.05), xytext=(0, y_max - 0.7),
                arrowprops=dict(arrowstyle="->", color="#1e3a5f", lw=1.5), zorder=2)
    ax.text(0.15, y_max - 0.05, "y (m)", fontsize=6.5, va="top",
            color="#1e3a5f", fontweight="bold", zorder=2)

    # Tick labels: determine interval
    x_range = x_max - x_min
    if x_range <= 8:
        tick_every = 1
    elif x_range <= 16:
        tick_every = 2
    elif x_range <= 30:
        tick_every = 5
    else:
        tick_every = 10

    for xi in range(ix0, ix1 + 1):
        if xi % tick_every == 0:
            ax.text(xi, y_min + 0.15, str(xi), fontsize=6,
                    ha="center", va="bottom", color="#1e3a5f", zorder=2)
    for yi in range(iy0, iy1 + 1):
        if yi % tick_every == 0 and yi != 0:
            ax.text(x_min + 0.1, yi, str(yi), fontsize=6,
                    ha="left", va="center", color="#1e3a5f", zorder=2)
    # Origin label
    ax.text(0.1, 0.15, "0", fontsize=6, ha="left", va="bottom",
            color="#1e3a5f", zorder=2)

    # ── members ───────────────────────────────────────────────────────────
    nd_map = {nd["id"]: nd for nd in nodes}
    for mb in members:
        n1, n2 = nd_map.get(mb["start"]), nd_map.get(mb["end"])
        if not n1 or not n2:
            continue
        ax.plot([n1["x"], n2["x"]], [n1["y"], n2["y"]],
                color="#1a237e", lw=2.2, solid_capstyle="round", zorder=3)
        mx, my = (n1["x"] + n2["x"]) / 2, (n1["y"] + n2["y"]) / 2
        ax.text(mx, my + 0.07, str(mb["id"]), fontsize=6,
                ha="center", va="bottom", color="#444", zorder=4)

    # ── nodes ─────────────────────────────────────────────────────────────
    r = max(0.10, 9 / scale)   # node radius in metres (≈9px)
    for nd in nodes:
        p = node_props.get(nd["id"], {})
        sup = p.get("support", None)
        if sup in ("None", "", "无"):
            sup = None

        if nd["id"] == connect_first:
            ec, lw = "#e65100", 3.0   # orange
        elif nd["id"] == selected_node:
            ec, lw = "#00695c", 3.0   # teal
        else:
            ec, lw = "#0d1b6e", 1.8

        if sup == "pin":
            tri = plt.Polygon(
                [[nd["x"], nd["y"] + r * 0.3],
                 [nd["x"] - r * 1.2, nd["y"] - r * 1.0],
                 [nd["x"] + r * 1.2, nd["y"] - r * 1.0]],
                closed=True, facecolor="#ffb74d", edgecolor=ec, lw=lw, zorder=5)
            ax.add_patch(tri)
            # Ground hatch
            ax.plot([nd["x"] - r * 1.3, nd["x"] + r * 1.3],
                    [nd["y"] - r * 1.0, nd["y"] - r * 1.0],
                    color=ec, lw=1.2, zorder=5)
        elif sup == "roller":
            circ = plt.Circle((nd["x"], nd["y"]), r * 0.9,
                              facecolor="#64b5f6", edgecolor=ec, lw=lw, zorder=5)
            ax.add_patch(circ)
            ax.plot([nd["x"] - r * 1.1, nd["x"] + r * 1.1],
                    [nd["y"] - r * 1.1, nd["y"] - r * 1.1],
                    color=ec, lw=1.2, zorder=5)
        else:
            circ = plt.Circle((nd["x"], nd["y"]), r,
                              facecolor="#90caf9", edgecolor=ec, lw=lw, zorder=5)
            ax.add_patch(circ)

        # Node label
        ax.text(nd["x"] + r * 1.2, nd["y"] + r * 1.0, str(nd["id"]),
                fontsize=7, ha="left", va="bottom",
                color="#1a237e", fontweight="bold", zorder=6)

        # Load arrow
        fx = float(p.get("Fx", 0.0))
        fy = float(p.get("Fy", 0.0))
        fmag = math.hypot(fx, fy)
        if fmag > 1e-6:
            arrow_len = min(1.8, max(0.5, fmag / 8.0))
            adx = (fx / fmag) * arrow_len
            ady = (fy / fmag) * arrow_len
            ax.annotate("",
                        xy=(nd["x"] + adx, nd["y"] + ady),
                        xytext=(nd["x"], nd["y"]),
                        arrowprops=dict(arrowstyle="-|>", color="#2e7d32",
                                        lw=1.8, mutation_scale=12),
                        zorder=6)
            ax.text(nd["x"] + adx + 0.08, nd["y"] + ady + 0.08,
                    f"({fx:.1f}, {fy:.1f})",
                    fontsize=6, color="#2e7d32", zorder=6)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches=None, pad_inches=0)
    plt.close(fig)
    buf.seek(0)
    img = Image.open(buf).copy().convert("RGB")
    if img.size != (CANVAS_W, CANVAS_H):
        img = img.resize((CANVAS_W, CANVAS_H), Image.LANCZOS)
    return img


# ── Click handler ──────────────────────────────────────────────────────────
def _handle_click(px: float, py: float, scale: int):
    nodes   = st.session_state["dm_nodes"]
    members = st.session_state["dm_members"]
    mode    = st.session_state["dm_mode"]
    x_m, y_m = px_to_m(px, py, scale)

    if mode == "add_node":
        sx, sy = snap_m(x_m, y_m)
        for nd in nodes:
            if nd["x"] == sx and nd["y"] == sy:
                return
        nid = st.session_state["dm_next_nid"]
        st.session_state["dm_nodes"] = nodes + [{"id": nid, "x": sx, "y": sy}]
        st.session_state["dm_next_nid"] = nid + 1
        _sync_truss()

    elif mode == "connect":
        nearest = _nearest_node(x_m, y_m, nodes)
        if nearest is None:
            return
        first = st.session_state["dm_connect_first"]
        if first is None:
            st.session_state["dm_connect_first"] = nearest
        else:
            st.session_state["dm_connect_first"] = None
            if first == nearest:
                return
            pair = (min(first, nearest), max(first, nearest))
            existing = {(min(m["start"], m["end"]), max(m["start"], m["end"]))
                        for m in members}
            if pair in existing:
                return
            mid = st.session_state["dm_next_mid"]
            st.session_state["dm_members"] = members + [
                {"id": mid, "start": first, "end": nearest}]
            st.session_state["dm_next_mid"] = mid + 1
            _sync_truss()

    elif mode == "add_load":
        nearest = _nearest_node(x_m, y_m, nodes)
        st.session_state["dm_selected_node"] = nearest

    elif mode == "delete":
        nearest_n = _nearest_node(x_m, y_m, nodes, thr=0.45)
        if nearest_n is not None:
            st.session_state["dm_nodes"] = [
                nd for nd in nodes if nd["id"] != nearest_n]
            st.session_state["dm_members"] = [
                mb for mb in members
                if mb["start"] != nearest_n and mb["end"] != nearest_n]
            st.session_state["dm_node_props"].pop(nearest_n, None)
            _sync_truss()
        else:
            nearest_m = _nearest_member(x_m, y_m, nodes, members)
            if nearest_m is not None:
                st.session_state["dm_members"] = [
                    mb for mb in members if mb["id"] != nearest_m]
                _sync_truss()


# ══════════════════════════ PAGE LAYOUT ═══════════════════════════════════

scale = st.sidebar.slider(
    "比例尺 (px/m)",
    min_value=20, max_value=120,
    value=int(st.session_state.get("scale", 60)), step=10,
    help="每格代表 1 m，数值越大画布显示范围越小"
)
st.session_state["scale"] = float(scale)

col_canvas, col_ctrl = st.columns([7, 3])

with col_canvas:
    # ── Mode toolbar ───────────────────────────────────────────────────
    mc = st.columns(4)
    _mode_items = [
        ("➕ 节点", "add_node"),
        ("🔗 杆件", "connect"),
        ("⬆ 荷载", "add_load"),
        ("🗑 删除", "delete"),
    ]
    for i, (lbl, mv) in enumerate(_mode_items):
        if mc[i].button(
            lbl,
            type="primary" if st.session_state["dm_mode"] == mv else "secondary",
            use_container_width=True,
            key=f"mode_btn_{mv}",
        ):
            st.session_state["dm_mode"] = mv
            st.session_state["dm_connect_first"] = None
            st.session_state["dm_selected_node"] = None
            st.session_state["dm_canvas_key"] += 1
            st.session_state["dm_processed"] = 0
            st.rerun()

    _hints = {
        "add_node": "💡 点击格点添加节点（自动吸附到整数坐标，格距 = 1 m）",
        "connect":  "💡 依次点击两个节点之间连接杆件；第一个节点高亮为橙色",
        "add_load": "💡 点击节点，然后在右侧面板输入荷载和支座并确认",
        "delete":   "💡 点击节点附近删除节点（同时删除相连杆件），点击杆件附近删除杆件",
    }
    st.caption(_hints[st.session_state["dm_mode"]])

    # ── Render & canvas ────────────────────────────────────────────────
    bg = render_background(
        st.session_state["dm_nodes"],
        st.session_state["dm_members"],
        st.session_state["dm_node_props"],
        scale,
        connect_first=st.session_state["dm_connect_first"],
        selected_node=st.session_state["dm_selected_node"],
    )

    canvas_result = st_canvas(
        drawing_mode="point",
        point_display_radius=4,
        stroke_color="rgba(230,100,20,0.7)",
        fill_color="rgba(230,100,20,0.7)",
        background_image=bg,
        background_color="#eef2f7",
        height=CANVAS_H,
        width=CANVAS_W,
        key=f"dm_canvas_{st.session_state['dm_canvas_key']}",
        display_toolbar=False,
        update_streamlit=True,
    )

    # Process only NEW clicks (those beyond dm_processed) so reruns don't re-fire old dots
    if canvas_result and canvas_result.json_data:
        pts = [o for o in canvas_result.json_data.get("objects", [])
               if o.get("type") == "circle"]
        already = st.session_state["dm_processed"]
        new_pts = pts[already:]
        if new_pts:
            for pt in new_pts:
                # fabric.js stores circle center at (left, top) when originX/Y = "center"
                click_px = pt.get("left", 0)
                click_py = pt.get("top",  0)
                _handle_click(click_px, click_py, scale)
            st.session_state["dm_processed"] = len(pts)
            st.rerun()


# ── Right panel ────────────────────────────────────────────────────────────
with col_ctrl:
    st.subheader("⚙️ 控制面板")

    # Load / support editor ──────────────────────────────────────────────
    sel = st.session_state["dm_selected_node"]
    if sel is not None and st.session_state["dm_mode"] == "add_load":
        with st.expander(f"📌 节点 {sel} — 荷载 & 支座", expanded=True):
            p = st.session_state["dm_node_props"].get(sel, {})
            sup_label = SUPPORT_DISPLAY.get(p.get("support", None), "无")
            new_sup = st.selectbox(
                "支座类型",
                list(SUPPORT_LABELS.keys()),
                index=list(SUPPORT_LABELS.keys()).index(sup_label)
                      if sup_label in SUPPORT_LABELS else 0,
                key="load_ed_sup",
            )
            new_fx = st.number_input("Fx (kN，→正)", value=float(p.get("Fx", 0.0)),
                                     step=1.0, key="load_ed_fx")
            new_fy = st.number_input("Fy (kN，↑正)", value=float(p.get("Fy", 0.0)),
                                     step=1.0, key="load_ed_fy")
            if st.button("✅ 确认应用", use_container_width=True):
                st.session_state["dm_node_props"][sel] = {
                    "support": SUPPORT_LABELS[new_sup],
                    "Fx": new_fx, "Fy": new_fy,
                }
                _sync_truss()
                st.session_state["dm_canvas_key"] += 1
                st.session_state["dm_processed"] = 0
                st.rerun()

    # Solvability ────────────────────────────────────────────────────────
    with st.expander("📐 可解性检查", expanded=True):
        sv = st.session_state.get("solvability")
        n_n = len(st.session_state["dm_nodes"])
        n_m = len(st.session_state["dm_members"])
        if not sv or n_n == 0:
            st.caption(f"节点: {n_n}，杆件: {n_m}")
            st.info("绘制桁架后自动检查静定性。")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("杆件 m", sv["m"])
            c2.metric("反力 r", sv["r"])
            c3.metric("节点 n", sv["n"])
            _icons  = {"determinate": "✅", "indeterminate": "⚠️", "mechanism": "❌"}
            _labels = {"determinate": "静定", "indeterminate": "超静定", "mechanism": "几何可变"}
            s = sv.get("status", "")
            st.markdown(f"**{_icons.get(s,'?')} {_labels.get(s,'')}** "
                        f"— m+r={sv['lhs']}, 2n={sv['rhs']}")
            if s == "determinate":
                st.success(sv["message_zh"])
            elif s == "indeterminate":
                st.warning(sv["message_zh"])
            else:
                st.error(sv["message_zh"])
            for w in sv.get("warnings", []):
                st.warning(w)

    st.divider()
    _bc1, _bc2 = st.columns(2)
    if _bc1.button("🗑 清空", use_container_width=True):
        for k in ("dm_nodes", "dm_members"):
            st.session_state[k] = []
        st.session_state["dm_node_props"]    = {}
        st.session_state["dm_connect_first"] = None
        st.session_state["dm_selected_node"] = None
        st.session_state["dm_next_nid"]      = 0
        st.session_state["dm_next_mid"]      = 0
        st.session_state["dm_canvas_key"]   += 1
        st.session_state["dm_processed"]     = 0
        reset_all()
        st.rerun()

    sv = st.session_state.get("solvability")
    can_solve = bool(sv and sv.get("can_solve", False))
    if _bc2.button("🔍 求解 →", type="primary",
                   use_container_width=True, disabled=not can_solve):
        st.switch_page("pages/3_results.py")
    if not can_solve:
        st.caption("满足静定条件后方可求解。")


# ── Tables ─────────────────────────────────────────────────────────────────
nodes_list   = st.session_state["dm_nodes"]
members_list = st.session_state["dm_members"]
nd_map       = {nd["id"]: nd for nd in nodes_list}

if nodes_list:
    st.divider()
    st.subheader("📋 节点信息表（可直接编辑）")
    rows = []
    for nd in nodes_list:
        p = st.session_state["dm_node_props"].get(nd["id"], {})
        rows.append({
            "节点 ID": nd["id"],
            "x (m)":   float(nd["x"]),
            "y (m)":   float(nd["y"]),
            "支座类型": SUPPORT_DISPLAY.get(p.get("support", None), "无"),
            "Fx (kN)": float(p.get("Fx", 0.0)),
            "Fy (kN)": float(p.get("Fy", 0.0)),
            "删除":    False,
        })
    node_df = pd.DataFrame(rows)
    edited_df = st.data_editor(
        node_df,
        column_config={
            "节点 ID": st.column_config.NumberColumn("节点 ID", disabled=True),
            "x (m)":  st.column_config.NumberColumn("x (m)",  step=0.5, format="%.1f"),
            "y (m)":  st.column_config.NumberColumn("y (m)",  step=0.5, format="%.1f"),
            "支座类型": st.column_config.SelectboxColumn(
                "支座类型", options=list(SUPPORT_LABELS.keys()),
                help="无=自由节点"),
            "Fx (kN)": st.column_config.NumberColumn("Fx (kN)", step=1.0, format="%.1f"),
            "Fy (kN)": st.column_config.NumberColumn("Fy (kN)", step=1.0, format="%.1f"),
            "删除":    st.column_config.CheckboxColumn("删除"),
        },
        hide_index=True, use_container_width=True,
        key="node_editor", num_rows="fixed",
    )

    changed = False
    to_del_nodes = set()
    for _, row in edited_df.iterrows():
        nid = int(row["节点 ID"])
        if row["删除"]:
            to_del_nodes.add(nid)
            continue
        new_x = float(row["x (m)"])
        new_y = float(row["y (m)"])
        for nd in st.session_state["dm_nodes"]:
            if nd["id"] == nid and (nd["x"] != new_x or nd["y"] != new_y):
                nd["x"], nd["y"] = new_x, new_y
                changed = True
        new_sup = SUPPORT_LABELS.get(row["支座类型"], None)
        new_fx  = float(row["Fx (kN)"])
        new_fy  = float(row["Fy (kN)"])
        old_p   = st.session_state["dm_node_props"].get(nid, {})
        if (old_p.get("support") != new_sup
                or abs(old_p.get("Fx", 0.0) - new_fx) > 1e-9
                or abs(old_p.get("Fy", 0.0) - new_fy) > 1e-9):
            st.session_state["dm_node_props"][nid] = {
                "support": new_sup, "Fx": new_fx, "Fy": new_fy}
            changed = True

    if to_del_nodes:
        st.session_state["dm_nodes"] = [
            nd for nd in st.session_state["dm_nodes"]
            if nd["id"] not in to_del_nodes]
        st.session_state["dm_members"] = [
            mb for mb in st.session_state["dm_members"]
            if mb["start"] not in to_del_nodes and mb["end"] not in to_del_nodes]
        for _nid in to_del_nodes:
            st.session_state["dm_node_props"].pop(_nid, None)
        changed = True

    if changed:
        _sync_truss()
        st.session_state["dm_canvas_key"] += 1
        st.session_state["dm_processed"] = 0
        st.rerun()

if members_list:
    st.subheader("🔩 杆件信息表（可删除）")
    mb_rows = []
    for mb in members_list:
        n1, n2 = nd_map.get(mb["start"]), nd_map.get(mb["end"])
        length = (math.hypot(n2["x"] - n1["x"], n2["y"] - n1["y"])
                  if n1 and n2 else 0.0)
        mb_rows.append({
            "杆件 ID": mb["id"],
            "起节点":  mb["start"],
            "终节点":  mb["end"],
            "长度 (m)": round(length, 3),
            "删除":    False,
        })
    mb_df = pd.DataFrame(mb_rows)
    edited_mb = st.data_editor(
        mb_df,
        column_config={
            "杆件 ID": st.column_config.NumberColumn("杆件 ID", disabled=True),
            "起节点":  st.column_config.NumberColumn("起节点",  disabled=True),
            "终节点":  st.column_config.NumberColumn("终节点",  disabled=True),
            "长度 (m)": st.column_config.NumberColumn("长度 (m)", disabled=True, format="%.3f"),
            "删除":    st.column_config.CheckboxColumn("删除"),
        },
        hide_index=True, use_container_width=True,
        key="member_editor", num_rows="fixed",
    )
    to_del_mb = {int(row["杆件 ID"]) for _, row in edited_mb.iterrows() if row["删除"]}
    if to_del_mb:
        st.session_state["dm_members"] = [
            mb for mb in members_list if mb["id"] not in to_del_mb]
        _sync_truss()
        st.session_state["dm_canvas_key"] += 1
        st.session_state["dm_processed"] = 0
        st.rerun()
