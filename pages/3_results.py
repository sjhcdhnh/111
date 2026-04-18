import streamlit as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import math
import io
import pandas as pd
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.state import init_state, reset_results
from app.solvability import check_solvability
from truss.joint_method import JointMethodSolver
from truss.section_method import SectionMethodSolver

st.set_page_config(page_title="求解结果 | 桁架分析", layout="wide")
init_state()


def _make_truss_figure(truss, forces):
    fig, ax = plt.subplots(figsize=(10, 6))
    t = truss

    for m in t.members:
        n1 = t.node_by_id(m.start)
        n2 = t.node_by_id(m.end)
        color = "#888888"
        lw = 2.0

        if forces and m.id in forces:
            f = forces[m.id]
            color = "crimson" if f > 1e-6 else ("steelblue" if f < -1e-6 else "seagreen")
            lw = 2.5

        ax.plot([n1.x, n2.x], [n1.y, n2.y], color=color, linewidth=lw, zorder=1, solid_capstyle="round")

        # Force label
        mx, my = (n1.x + n2.x) / 2, (n1.y + n2.y) / 2
        if forces and m.id in forces:
            ax.text(mx, my, f"{forces[m.id]:.2f}", fontsize=8, ha="center", va="bottom",
                    color="black", fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
        # Member ID label (small, below midpoint)
        ax.text(mx, my, f"[{m.id}]", fontsize=6, ha="center", va="top", color="#777777")

    for n in t.nodes:
        marker_map = {"pin": "s", "roller": "^", None: "o"}
        color_map = {"pin": "#e07b00", "roller": "#0077cc", None: "#444444"}
        mkr = marker_map.get(n.support, "o")
        clr = color_map.get(n.support, "#444444")
        ax.plot(n.x, n.y, marker=mkr, color=clr, markersize=10, zorder=3,
                markeredgecolor="white", markeredgewidth=1)
        ax.text(n.x, n.y, str(n.id), fontsize=9, ha="center", va="bottom",
                color="navy", fontweight="bold")

    xs = [n.x for n in t.nodes]
    ys = [n.y for n in t.nodes]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    arrow_scale = span * 0.12

    for lo in t.loads:
        node = t.node_by_id(lo.node)
        mag = math.hypot(lo.Fx, lo.Fy)
        if mag < 1e-12:
            continue
        dx = lo.Fx / mag * arrow_scale
        dy = lo.Fy / mag * arrow_scale
        ax.annotate("", xy=(node.x, node.y), xytext=(node.x - dx, node.y - dy),
                    arrowprops=dict(arrowstyle="->", color="darkgreen", lw=2.0))
        ax.text(node.x - dx * 0.6, node.y - dy * 0.6,
                f"({lo.Fx:.1f},{lo.Fy:.1f})", fontsize=7, color="darkgreen",
                ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.1", fc="lightyellow", ec="none", alpha=0.8))

    if forces:
        patches = [
            mpatches.Patch(color="crimson", label="拉力 (T)"),
            mpatches.Patch(color="steelblue", label="压力 (C)"),
            mpatches.Patch(color="seagreen", label="零杆"),
        ]
        ax.legend(handles=patches, loc="upper right", fontsize=8, framealpha=0.9)

    ax.set_aspect("equal")
    ax.set_title("平面桁架内力图", fontsize=13, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")

    padding = span * 0.2
    ax.set_xlim(min(xs) - padding, max(xs) + padding)
    ax.set_ylim(min(ys) - padding * 1.5, max(ys) + padding * 2)
    plt.tight_layout()
    return fig


# ── Page ──────────────────────────────────────────────────────────────────────
st.title("📊 求解结果")

truss = st.session_state.get("truss")
if truss is None:
    st.warning("尚未载入桁架。请先通过「绘制模式」或「JSON 输入」创建桁架。")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("✏️ 画布绘制"):
            st.switch_page("pages/1_drawing_mode.py")
    with col2:
        if st.button("📋 JSON 输入"):
            st.switch_page("pages/2_json_mode.py")
    st.stop()

sv = st.session_state.get("solvability") or check_solvability(truss)
st.session_state["solvability"] = sv

status_colors = {"determinate": st.success, "indeterminate": st.warning, "mechanism": st.error}
status_labels = {"determinate": "✅ 静定可解", "indeterminate": "⚠️ 超静定", "mechanism": "❌ 几何可变"}
banner_fn = status_colors.get(sv["status"], st.error)
banner_fn(
    f"{status_labels.get(sv['status'])} — {sv['message_zh']}"
    f"　　m={sv['m']}, r={sv['r']}, n={sv['n']}, m+r={sv['lhs']}, 2n={sv['rhs']}"
)
for w in sv.get("warnings", []):
    st.warning(f"⚠️ {w}")

if not sv["can_solve"]:
    st.info("请修改桁架使其满足静定条件（m+r=2n）后再求解。")
    st.stop()

# ── Zone A ────────────────────────────────────────────────────────────────────
col_ctrl, col_fig = st.columns([1, 2])

with col_ctrl:
    st.subheader("求解设置")
    method = st.radio(
        "求解方法",
        ["节点法（全部杆件）", "截面法（指定杆件）"],
        key="method_radio"
    )

    selected_members = []
    if method == "截面法（指定杆件）":
        member_ids = [m.id for m in truss.members]
        selected_members = st.multiselect(
            "选择要切断的杆件（1-3根）",
            options=member_ids,
            format_func=lambda mid: f"杆件 {mid}（节点 {truss.members[mid].start}—{truss.members[mid].end}）",
            max_selections=3,
            key="section_member_select"
        )

    if st.button("🔢 开始求解", type="primary", use_container_width=True):
        reset_results()
        try:
            if method == "节点法（全部杆件）":
                solver = JointMethodSolver(truss)
                forces = solver.solve()
                st.session_state["forces"] = forces
                st.session_state["reactions"] = solver.reactions
                st.session_state["solve_method"] = "joint"
            else:
                if not selected_members:
                    st.error("截面法请至少选择 1 根杆件。")
                else:
                    solver = SectionMethodSolver(truss)
                    sec_forces = solver.solve(selected_members)
                    jm = JointMethodSolver(truss)
                    jm._solve_reactions()
                    st.session_state["section_forces"] = sec_forces
                    st.session_state["reactions"] = jm.reactions
                    st.session_state["solve_method"] = "section"
        except Exception as e:
            st.error(f"求解失败：{e}")

    reactions = st.session_state.get("reactions", {})
    if reactions:
        st.subheader("支座反力")
        for nid, (rx, ry) in sorted(reactions.items()):
            st.markdown(f"**节点 {nid}**: Rx = `{rx:.3f}` kN, Ry = `{ry:.3f}` kN")

with col_fig:
    forces = st.session_state.get("forces", {})
    section_forces = st.session_state.get("section_forces", {})
    display_forces = forces if forces else section_forces

    fig = _make_truss_figure(truss, display_forces)
    st.pyplot(fig, use_container_width=True)

    if display_forces:
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        buf.seek(0)
        st.download_button("⬇ 下载结果图 (PNG)", data=buf, file_name="truss_result.png", mime="image/png")
    plt.close(fig)

# ── Zone B ────────────────────────────────────────────────────────────────────
all_forces = st.session_state.get("forces", {}) or st.session_state.get("section_forces", {})
if all_forces:
    st.subheader("杆件内力汇总")
    rows = []
    member_map = {m.id: m for m in truss.members}
    for mid in sorted(all_forces.keys()):
        m = member_map[mid]
        f = all_forces[mid]
        ftype = "拉力 (T)" if f > 1e-6 else ("压力 (C)" if f < -1e-6 else "零杆")
        rows.append({"杆件": mid, "起节点": m.start, "终节点": m.end,
                     "轴力 (kN)": round(f, 4), "类型": ftype})
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)
    csv = df.to_csv(index=False, encoding="utf-8-sig")
    st.download_button("⬇ 下载力表 (CSV)", data=csv, file_name="truss_forces.csv", mime="text/csv")

# ── Zone C: AI ────────────────────────────────────────────────────────────────
from app.ai_client import is_ai_available, backend_name

with st.expander(f"🤖 AI 讲解 ({backend_name()})", expanded=False):
    if not is_ai_available():
        st.info(
            "💡 请在 `.streamlit/secrets.toml` 中配置 AI API Key 以启用讲解功能：\n\n"
            "**DeepSeek（推荐）：**\n```\nDEEPSEEK_API_KEY = \"sk-...\"\n```\n\n"
            "**或 Claude (Anthropic)：**\n```\nANTHROPIC_API_KEY = \"sk-ant-...\"\n```\n\n"
            "DeepSeek 国内访问稳定，费用低廉；两者均支持中英文讲解。"
        )
    else:
        st.caption(f"当前后端：**{backend_name()}**")
        lang = st.radio("讲解语言", ["中文", "English"], key="ai_lang_radio", horizontal=True)
        ai_disabled = not bool(all_forces)
        if st.button("✨ 开始 AI 讲解", key="ai_explain_btn", disabled=ai_disabled):
            try:
                from app.ai_client import stream_explanation, build_truss_summary
                reactions_data = st.session_state.get("reactions", {})
                method_used = st.session_state.get("solve_method", "joint")
                summary = build_truss_summary(truss, all_forces, reactions_data)
                st.write_stream(stream_explanation(summary, all_forces, reactions_data, method_used, lang))
            except Exception as e:
                import traceback
                st.error(f"AI 讲解失败：{e}")
                st.code(traceback.format_exc(), language="text")
        if ai_disabled:
            st.caption("请先点击「开始求解」再使用 AI 讲解。")
