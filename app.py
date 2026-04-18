import streamlit as st
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.state import init_state, reset_all
from app.canvas_parser import truss_from_dict
from app.solvability import check_solvability

st.set_page_config(
    page_title="平面桁架分析",
    page_icon="🏗",
    layout="wide",
    initial_sidebar_state="expanded",
)
init_state()

st.title("🏗 平面桁架受力分析")
st.markdown("""
**节点法 · 截面法 · AI 讲解**

输入桁架几何与荷载，软件自动检查可解性、求解各杆轴力，并以标注图直观呈现结果。
支持画布绘制和 JSON 两种输入方式，可选 Claude AI 流式讲解求解过程。
""")

st.divider()

col_draw, col_json = st.columns(2)
with col_draw:
    st.subheader("✏️ 画布绘制")
    st.caption("在画布上点击放置节点，拖线连接杆件，直观构建桁架模型。")
    if st.button("开始绘制 →", type="primary", use_container_width=True):
        st.switch_page("pages/1_drawing_mode.py")

with col_json:
    st.subheader("📋 JSON / 自然语言输入")
    st.caption("粘贴 JSON 数据，或用文字描述桁架由 AI 自动转换。")
    if st.button("JSON 输入 →", type="secondary", use_container_width=True):
        st.switch_page("pages/2_json_mode.py")

st.divider()

with st.expander("📂 载入示例桁架", expanded=True):
    examples_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")
    example_choice = st.radio(
        "选择示例",
        ["简单三角桁架 (3节点, 3杆件)", "普拉特桁架 (5节点, 7杆件)"],
        horizontal=True,
        key="example_radio"
    )
    file_map = {
        "简单三角桁架 (3节点, 3杆件)": "simple_truss.json",
        "普拉特桁架 (5节点, 7杆件)": "pratt_truss.json",
    }
    if st.button("载入并查看结果 →", type="primary"):
        fname = file_map[example_choice]
        fpath = os.path.join(examples_dir, fname)
        with open(fpath, encoding="utf-8") as f:
            data = json.load(f)
        truss = truss_from_dict(data)
        st.session_state["truss"] = truss
        st.session_state["solvability"] = check_solvability(truss)
        from app.state import reset_results
        reset_results()
        st.switch_page("pages/3_results.py")

st.divider()
st.markdown("""
#### 使用说明
1. **绘制模式**：切换「添加节点」→ 点击画布放节点，切换「添加杆件」→ 拖线连节点，右侧设置支座类型和荷载。
2. **JSON 模式**：按格式填写 JSON，或用自然语言描述由 AI 转换。
3. **求解**：程序自动检查 m+r=2n 静定条件，满足后选择节点法或截面法求解。
4. **结果**：彩色标注图（红=拉力，蓝=压力，绿=零杆）+ 内力汇总表，可下载。
5. **AI 讲解**：配置 API Key 后，Claude 流式讲解逐节点平衡方程。
""")
