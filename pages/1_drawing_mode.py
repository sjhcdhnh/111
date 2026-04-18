import streamlit as st
import sys
import os
import hashlib
import json
import math
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.state import init_state, reset_all, reset_results
from app.canvas_parser import parse_canvas_to_truss, snap_to_grid
from app.solvability import check_solvability

st.set_page_config(page_title="画布绘制 | 桁架分析", layout="wide")
init_state()

try:
    from streamlit_drawable_canvas import st_canvas
    _HAS_CANVAS = True
except ImportError:
    _HAS_CANVAS = False

st.title("✏️ 画布绘制模式")

if not _HAS_CANVAS:
    st.error("未安装 `streamlit-drawable-canvas`，请运行：`pip install streamlit-drawable-canvas`")
    st.stop()

CANVAS_HEIGHT = 500
CANVAS_WIDTH = 720

SUPPORT_LABELS = {"无": None, "固定铰 (pin)": "pin", "滚动 (roller)": "roller"}
SUPPORT_DISPLAY = {None: "无", "None": "无", "": "无",
                   "pin": "固定铰 (pin)", "roller": "滚动 (roller)"}


def _make_grid_css(scale_px: int, origin_x: int, origin_y: int,
                   width: int, height: int) -> str:
    """Inject grid lines onto div.canvas-container (the actual fabricjs host element)."""
    s = scale_px
    s5 = scale_px * 5
    ox = origin_x % s
    oy = origin_y % s
    ox5 = origin_x % s5
    oy5 = origin_y % s5

    # Axis positions (px from left / top of canvas)
    axis_x = origin_x   # vertical Y-axis line
    axis_y = origin_y   # horizontal X-axis line

    return f"""
    /* grid lines on fabricjs container */
    div.canvas-container {{
        background-image:
            linear-gradient(rgba(100,130,160,0.8) 1px, transparent 1px),
            linear-gradient(90deg, rgba(100,130,160,0.8) 1px, transparent 1px),
            linear-gradient(rgba(185,205,220,0.6) 1px, transparent 1px),
            linear-gradient(90deg, rgba(185,205,220,0.6) 1px, transparent 1px) !important;
        background-size:
            {s5}px {s5}px,
            {s5}px {s5}px,
            {s}px {s}px,
            {s}px {s}px !important;
        background-position:
            {ox5}px {oy5}px,
            {ox5}px {oy5}px,
            {ox}px {oy}px,
            {ox}px {oy}px !important;
        background-color: #f0f4f8 !important;
    }}
    /* coordinate axes — thicker lines at origin */
    div.canvas-container::before {{
        content: "";
        position: absolute;
        left: {axis_x}px;
        top: 0;
        width: 2px;
        height: 100%;
        background: rgba(60,90,120,0.7);
        pointer-events: none;
        z-index: 0;
    }}
    div.canvas-container::after {{
        content: "";
        position: absolute;
        left: 0;
        top: {axis_y}px;
        width: 100%;
        height: 2px;
        background: rgba(60,90,120,0.7);
        pointer-events: none;
        z-index: 0;
    }}
    canvas.lower-canvas {{
        background: transparent !important;
    }}
    """


# ── Layout ────────────────────────────────────────────────────────────────────
col_canvas, col_ctrl = st.columns([7, 3])

with col_ctrl:
    scale = st.slider("比例尺 (px/m)", min_value=10, max_value=150,
                      value=int(st.session_state.get("scale", 40)), step=5,
                      help="每格代表 1 米，滑动调整缩放")
    st.session_state["scale"] = float(scale)

ORIGIN_X = scale          # left margin = 1 grid cell
ORIGIN_Y = CANVAS_HEIGHT - scale   # bottom margin = 1 grid cell

with col_canvas:
    draw_mode_label = st.radio(
        "绘制工具",
        ["● 添加节点", "╱ 添加杆件", "↖ 选择/移动"],
        horizontal=True,
        key="draw_mode_radio"
    )
    mode_map = {"● 添加节点": "point", "╱ 添加杆件": "line", "↖ 选择/移动": "transform"}
    draw_mode = mode_map[draw_mode_label]

    # Inject grid background via CSS (avoids background_image API incompatibility)
    grid_css = _make_grid_css(scale, ORIGIN_X, ORIGIN_Y, CANVAS_WIDTH, CANVAS_HEIGHT)
    st.markdown(f"<style>{grid_css}</style>", unsafe_allow_html=True)

    canvas_result = st_canvas(
        drawing_mode=draw_mode,
        point_display_radius=8,
        stroke_width=3,
        stroke_color="#1a237e",
        fill_color="#1976d2",
        background_color="#f8fafc",
        height=CANVAS_HEIGHT,
        width=CANVAS_WIDTH,
        key="truss_canvas",
        display_toolbar=True,
        update_streamlit=True,
    )
    st.caption("💡 节点自动吸附到格点（吸附半径 40%格距）；杆件端点自动吸附到最近节点。在右侧设置支座与荷载，下方表格可直接编辑。")

# ── Parse canvas on change ────────────────────────────────────────────────────
objects = []
if canvas_result and canvas_result.json_data:
    objects = canvas_result.json_data.get("objects", [])
    obj_hash = hashlib.md5(json.dumps(objects, sort_keys=True).encode()).hexdigest()

    if obj_hash != st.session_state.get("canvas_objects_hash"):
        st.session_state["canvas_objects_hash"] = obj_hash
        try:
            truss = parse_canvas_to_truss(
                objects, scale=scale, canvas_height=CANVAS_HEIGHT,
                node_properties=st.session_state.get("node_properties", {}),
                origin_x=ORIGIN_X, origin_y=ORIGIN_Y,
            )
            st.session_state["truss"] = truss
            st.session_state["solvability"] = check_solvability(truss)
            reset_results()
        except Exception:
            st.session_state["truss"] = None
            st.session_state["solvability"] = None

node_count = sum(1 for o in objects if o.get("type") == "circle")
member_count = sum(1 for o in objects if o.get("type") == "line")

# ── Right panel ───────────────────────────────────────────────────────────────
with col_ctrl:
    with st.expander("⚙️ 节点快速设置", expanded=True):
        if node_count == 0:
            st.caption("画布上暂无节点。")
        else:
            node_id = st.selectbox(
                "选择节点",
                options=list(range(node_count)),
                format_func=lambda i: f"节点 {i}",
                key="node_id_select"
            )
            props = st.session_state["node_properties"].get(node_id, {})
            raw_sup = props.get("support", None)
            sup_display = SUPPORT_DISPLAY.get(raw_sup, "无")
            support_label = st.selectbox(
                "支座类型",
                list(SUPPORT_LABELS.keys()),
                index=list(SUPPORT_LABELS.keys()).index(sup_display) if sup_display in SUPPORT_LABELS else 0,
                key="support_select"
            )
            fx = st.number_input("Fx (kN，向右正)", value=float(props.get("Fx", 0.0)), step=1.0, key="fx_input")
            fy = st.number_input("Fy (kN，向上正)", value=float(props.get("Fy", 0.0)), step=1.0, key="fy_input")

            if st.button("✅ 应用", use_container_width=True):
                support_val = SUPPORT_LABELS[support_label]
                st.session_state["node_properties"][node_id] = {
                    "support": support_val, "Fx": fx, "Fy": fy,
                }
                try:
                    truss = parse_canvas_to_truss(
                        objects, scale=scale, canvas_height=CANVAS_HEIGHT,
                        node_properties=st.session_state["node_properties"],
                        origin_x=ORIGIN_X, origin_y=ORIGIN_Y,
                    )
                    st.session_state["truss"] = truss
                    st.session_state["solvability"] = check_solvability(truss)
                    reset_results()
                    st.success(f"节点 {node_id} 已更新")
                except Exception as e:
                    st.error(str(e))

    with st.expander("📐 可解性检查", expanded=True):
        sv = st.session_state.get("solvability")
        if sv is None:
            st.caption(f"节点数: {node_count}，杆件数: {member_count}")
            st.info("绘制桁架后自动检查。")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("杆件 m", sv["m"])
            c2.metric("反力 r", sv["r"])
            c3.metric("节点 n", sv["n"])
            icons = {"determinate": "✅", "indeterminate": "⚠️", "mechanism": "❌"}
            labels = {"determinate": "静定", "indeterminate": "超静定", "mechanism": "几何可变"}
            st.markdown(f"**{icons.get(sv['status'],'❓')} {labels.get(sv['status'],'')}** — m+r={sv['lhs']}, 2n={sv['rhs']}")
            if sv["status"] == "determinate":
                st.success(sv["message_zh"])
            elif sv["status"] == "indeterminate":
                st.warning(sv["message_zh"])
            else:
                st.error(sv["message_zh"])
            for w in sv.get("warnings", []):
                st.warning(w)

    st.divider()
    if st.button("🗑 清空画布", use_container_width=True):
        reset_all()
        st.rerun()

    sv = st.session_state.get("solvability")
    can_solve = sv and sv.get("can_solve", False)
    if st.button("🔍 求解结果 →", type="primary", use_container_width=True, disabled=not can_solve):
        st.switch_page("pages/3_results.py")
    if not can_solve:
        st.caption("满足静定条件后方可求解。")

# ── Editable node table ───────────────────────────────────────────────────────
circles = [o for o in objects if o.get("type") == "circle"]
if circles:
    st.divider()
    st.subheader("📋 节点信息表（可直接编辑支座与荷载）")

    rows = []
    for i, obj in enumerate(circles):
        cx = obj.get("left", 0) + obj.get("radius", 8)
        cy = obj.get("top", 0) + obj.get("radius", 8)
        cx_snapped, cy_snapped = snap_to_grid(cx, cy, scale, ORIGIN_X, ORIGIN_Y)
        x_m = round((cx_snapped - ORIGIN_X) / scale, 2)
        y_m = round((ORIGIN_Y - cy_snapped) / scale, 2)
        props = st.session_state["node_properties"].get(i, {})
        raw_sup = props.get("support", None)
        rows.append({
            "节点": i,
            "x (m)": x_m,
            "y (m)": y_m,
            "支座类型": SUPPORT_DISPLAY.get(raw_sup, "无"),
            "Fx (kN)": float(props.get("Fx", 0.0)),
            "Fy (kN)": float(props.get("Fy", 0.0)),
        })

    node_df = pd.DataFrame(rows)
    edited_df = st.data_editor(
        node_df,
        column_config={
            "节点": st.column_config.NumberColumn("节点 ID", disabled=True),
            "x (m)": st.column_config.NumberColumn("x (m)", disabled=True, format="%.2f"),
            "y (m)": st.column_config.NumberColumn("y (m)", disabled=True, format="%.2f"),
            "支座类型": st.column_config.SelectboxColumn(
                "支座类型",
                options=list(SUPPORT_LABELS.keys()),
                help="无=自由节点，固定铰=pin，滚动=roller"
            ),
            "Fx (kN)": st.column_config.NumberColumn("Fx (kN)", step=0.5, format="%.2f"),
            "Fy (kN)": st.column_config.NumberColumn("Fy (kN)", step=0.5, format="%.2f"),
        },
        hide_index=True,
        use_container_width=True,
        key="node_editor",
        num_rows="fixed",
    )

    # Detect changes and apply
    changed = False
    for _, row in edited_df.iterrows():
        nid = int(row["节点"])
        new_sup = SUPPORT_LABELS.get(row["支座类型"], None)
        new_fx = float(row["Fx (kN)"])
        new_fy = float(row["Fy (kN)"])
        old_props = st.session_state["node_properties"].get(nid, {})
        if (old_props.get("support") != new_sup or
                abs(old_props.get("Fx", 0.0) - new_fx) > 1e-9 or
                abs(old_props.get("Fy", 0.0) - new_fy) > 1e-9):
            st.session_state["node_properties"][nid] = {
                "support": new_sup, "Fx": new_fx, "Fy": new_fy,
            }
            changed = True

    if changed:
        try:
            truss = parse_canvas_to_truss(
                objects, scale=scale, canvas_height=CANVAS_HEIGHT,
                node_properties=st.session_state["node_properties"],
                origin_x=ORIGIN_X, origin_y=ORIGIN_Y,
            )
            st.session_state["truss"] = truss
            st.session_state["solvability"] = check_solvability(truss)
            reset_results()
        except Exception as e:
            st.error(str(e))

# ── Member table (read-only) ──────────────────────────────────────────────────
truss = st.session_state.get("truss")
if truss and truss.members:
    st.subheader("🔩 杆件信息表")
    member_rows = []
    for m in truss.members:
        n1 = truss.node_by_id(m.start)
        n2 = truss.node_by_id(m.end)
        length = math.hypot(n2.x - n1.x, n2.y - n1.y)
        member_rows.append({
            "杆件": m.id,
            "起节点": m.start,
            "终节点": m.end,
            "长度 (m)": round(length, 3),
        })
    st.dataframe(pd.DataFrame(member_rows), hide_index=True, use_container_width=True)
