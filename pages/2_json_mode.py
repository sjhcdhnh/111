import streamlit as st
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.state import init_state, reset_results
from app.canvas_parser import truss_from_dict
from app.solvability import check_solvability

st.set_page_config(page_title="JSON 输入 | 桁架分析", layout="wide")
init_state()

st.title("JSON / 自然语言输入")
st.caption("通过 JSON 描述桁架，或使用 AI 从自然语言转换")

DEFAULT_JSON = """{
  "nodes": [
    {"id": 0, "x": 0, "y": 0, "support": "pin"},
    {"id": 1, "x": 4, "y": 0, "support": "roller"},
    {"id": 2, "x": 2, "y": 2, "support": null}
  ],
  "members": [
    {"id": 0, "start": 0, "end": 1},
    {"id": 1, "start": 0, "end": 2},
    {"id": 2, "start": 1, "end": 2}
  ],
  "loads": [
    {"node": 2, "Fx": 0, "Fy": -10}
  ]
}"""

tab_json, tab_nl = st.tabs(["📋 JSON 输入", "🤖 自然语言 (AI)"])

with tab_json:
    col_left, col_right = st.columns([3, 2])
    with col_left:
        # Preset selector
        preset = st.selectbox(
            "载入示例",
            ["自定义", "简单三角桁架 (simple_truss)", "普拉特桁架 (pratt_truss)"],
            key="preset_select"
        )

        if preset == "简单三角桁架 (simple_truss)":
            examples_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
            with open(os.path.join(examples_dir, "simple_truss.json"), encoding="utf-8") as f:
                preset_text = f.read()
        elif preset == "普拉特桁架 (pratt_truss)":
            examples_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
            with open(os.path.join(examples_dir, "pratt_truss.json"), encoding="utf-8") as f:
                preset_text = f.read()
        else:
            preset_text = st.session_state.get("json_draft") or DEFAULT_JSON

        json_text = st.text_area(
            "桁架 JSON 定义",
            value=preset_text,
            height=380,
            key="json_textarea",
            help="按格式输入节点、杆件和荷载信息"
        )

        c1, c2 = st.columns(2)
        with c1:
            if st.button("✅ 验证并载入", type="primary", use_container_width=True):
                try:
                    data = json.loads(json_text)
                    truss = truss_from_dict(data)
                    st.session_state["truss"] = truss
                    st.session_state["solvability"] = check_solvability(truss)
                    st.session_state["json_draft"] = json_text
                    reset_results()
                    st.success("✅ 桁架载入成功！")
                except json.JSONDecodeError as e:
                    st.error(f"JSON 格式错误：{e}")
                except Exception as e:
                    st.error(f"解析失败：{e}")

        with c2:
            st.download_button(
                "⬇ 下载 JSON",
                data=json_text,
                file_name="truss.json",
                mime="application/json",
                use_container_width=True
            )

    with col_right:
        st.subheader("JSON 格式说明")
        st.markdown("""
**节点 (nodes)**
- `id`: 整数编号
- `x`, `y`: 坐标（米）
- `support`: `"pin"` 固定铰 / `"roller"` 滚动 / `null` 自由

**杆件 (members)**
- `id`: 整数编号
- `start`, `end`: 两端节点 id

**荷载 (loads)**
- `node`: 节点 id
- `Fx`, `Fy`: 力分量（kN），向右/向上为正

**支座约束数**
- pin = 2 个反力（Rx + Ry）
- roller = 1 个反力（Ry）
- 静定条件：m + r = 2n
        """)

        if st.session_state.get("solvability"):
            sv = st.session_state["solvability"]
            status_map = {"determinate": "✅ 静定", "indeterminate": "⚠️ 超静定", "mechanism": "❌ 几何可变"}
            st.metric("可解性", status_map.get(sv["status"], sv["status"]))
            st.caption(sv["message_zh"])

    # Navigate to results if truss is loaded
    if st.session_state.get("truss") is not None:
        st.divider()
        if st.button("🔍 前往求解结果 →", type="primary"):
            st.switch_page("pages/3_results.py")

with tab_nl:
    st.info("💡 用自然语言描述您的桁架，AI 将自动转换为 JSON 格式。需要配置 Anthropic API Key。")

    nl_input = st.text_area(
        "用文字描述桁架",
        height=200,
        placeholder="例如：一个简单三角形桁架，节点0在原点作为固定铰支座，节点1在坐标(4,0)作为滚动支座，节点2在(2,2)为自由节点。在节点2施加10kN的竖直向下荷载。杆件连接：0-1、0-2、1-2。",
        key="nl_input_area"
    )

    if st.button("🤖 AI 转换为 JSON", type="primary"):
        try:
            from app.ai_client import parse_truss_from_text
            with st.spinner("DeepSeek 正在解析您的描述..."):
                json_str = parse_truss_from_text(nl_input)
            st.success("✅ 转换成功！")
            st.code(json_str, language="json")
            st.session_state["nl_generated_json"] = json_str
        except ImportError:
            st.error("AI 模块未就绪，请先完成 Phase 4 实现。")
        except TimeoutError:
            st.error("⏱ 请求超时（30s），请检查网络连接或稍后重试。")
        except Exception as e:
            err = str(e)
            if "timed out" in err.lower() or "timeout" in err.lower():
                st.error("⏱ 请求超时，请检查网络连接后重试。")
            elif "authentication" in err.lower() or "invalid api key" in err.lower() or "401" in err:
                st.error("🔑 API Key 无效，请在 `.streamlit/secrets.toml` 中更新 DEEPSEEK_API_KEY。")
            else:
                st.error(f"转换失败：{e}")

    if st.session_state.get("nl_generated_json"):
        if st.button("📋 使用此 JSON"):
            json_str = st.session_state["nl_generated_json"]
            try:
                data = json.loads(json_str)
                truss = truss_from_dict(data)
                st.session_state["truss"] = truss
                st.session_state["solvability"] = check_solvability(truss)
                st.session_state["json_draft"] = json_str
                reset_results()
                st.success("已载入，前往求解结果页面。")
                st.switch_page("pages/3_results.py")
            except Exception as e:
                st.error(f"载入失败：{e}")
