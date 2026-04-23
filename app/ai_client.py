import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# AI 后端选择：自动检测可用的 API Key
# 优先级：DeepSeek > Anthropic（Claude）
# 配置方式：在 .streamlit/secrets.toml 中填写对应 Key

SYSTEM_EXPLAIN = (
    "你是一位结构力学教学助手，专精平面静定桁架的节点法与截面法分析。"
    "讲解时须逐步展示平衡方程，用 LaTeX 格式书写（行间公式用 $$ ... $$，行内用 $ ... $），"
    "符号规定：轴力正值为拉力(T)，负值为压力(C)。"
    "根据用户使用的语言（中文或英文）回答，保持教学风格，清晰易懂。"
)

SYSTEM_JSON_PARSER = (
    "你是一个 JSON 转换器，专门将桁架描述转换为结构化 JSON。"
    "输出必须是合法 JSON，不包含任何解释文字、Markdown 代码块标记或多余空格。"
    "JSON 格式如下：\n"
    '{"nodes": [{"id": 0, "x": 0, "y": 0, "support": "pin"}, ...], '
    '"members": [{"id": 0, "start": 0, "end": 1}, ...], '
    '"loads": [{"node": 2, "Fx": 0, "Fy": -10}, ...]}'
    "\n支座类型只能是 \"pin\"（固定铰）、\"roller\"（滚动）或 null（自由节点）。"
)

def _get_key(name: str) -> str:
    """Read API key from st.secrets first, then env vars. Never cached."""
    try:
        import streamlit as st
        v = st.secrets.get(name, "")
        if v:
            return str(v)
    except Exception:
        pass
    return os.environ.get(name, "")


def _detect_backend() -> str:
    """Detect available backend each call (no module-level cache, secrets may load late)."""
    if _get_key("DEEPSEEK_API_KEY"):
        return "deepseek"
    if _get_key("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "none"


def _get_deepseek_client():
    from openai import OpenAI
    return OpenAI(
        api_key=_get_key("DEEPSEEK_API_KEY"),
        base_url="https://api.deepseek.com",
        timeout=30.0,
    )


def _get_anthropic_client():
    import anthropic
    key = _get_key("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("未找到 ANTHROPIC_API_KEY，请在 .streamlit/secrets.toml 中配置。")
    return anthropic.Anthropic(api_key=key)


def is_ai_available() -> bool:
    return _detect_backend() != "none"


def backend_name() -> str:
    b = _detect_backend()
    return {"deepseek": "DeepSeek", "anthropic": "Claude (Anthropic)", "none": "未配置"}[b]


def build_truss_summary(truss, forces: dict, reactions: dict) -> str:
    lines = ["桁架信息："]
    lines.append("节点：")
    for n in truss.nodes:
        sup = n.support or "自由"
        lines.append(f"  节点{n.id}: ({n.x}, {n.y}m), 支座={sup}")

    lines.append("杆件：")
    for m in truss.members:
        lines.append(f"  杆件{m.id}: 节点{m.start}—节点{m.end}")

    lines.append("外荷载：")
    for lo in truss.loads:
        lines.append(f"  节点{lo.node}: Fx={lo.Fx}kN, Fy={lo.Fy}kN")

    if reactions:
        lines.append("支座反力（已求解）：")
        for nid, (rx, ry) in sorted(reactions.items()):
            lines.append(f"  节点{nid}: Rx={rx:.3f}kN, Ry={ry:.3f}kN")

    if forces:
        lines.append("各杆轴力：")
        for mid, f in sorted(forces.items()):
            ftype = "拉" if f > 1e-6 else ("压" if f < -1e-6 else "零杆")
            lines.append(f"  杆件{mid}: {f:.4f}kN ({ftype})")

    return "\n".join(lines)


def stream_explanation(truss_summary: str, forces: dict, reactions: dict,
                       method: str, language: str = "中文"):
    method_desc = "节点法" if method == "joint" else "截面法"
    if language == "English":
        task = (
            f"The truss was solved using the {method_desc}. "
            "Please explain the solution step by step: "
            "1) Show the global equilibrium equations to find support reactions. "
            "2) For joint method, go through each node in order, write out ΣFx=0 and ΣFy=0 with all forces. "
            "3) For section method, describe the cutting plane and the three equilibrium equations. "
            "4) Identify any zero-force members and explain why. "
            "5) Verify at least one node is in equilibrium with the final results. "
            "Use LaTeX for all equations."
        )
    else:
        task = (
            f"以上桁架使用{method_desc}求解。请逐步讲解求解过程：\n"
            "1) 先写整体平衡方程求支座反力；\n"
            "2) 节点法：逐节点写出 ΣFx=0 和 ΣFy=0，代入已知量，求各杆轴力；\n"
            "   截面法：说明截面位置，写出 ΣFx=0、ΣFy=0、ΣM=0 并求解；\n"
            "3) 指出零杆并解释原因；\n"
            "4) 选择一个节点验证平衡。\n"
            "所有方程用 LaTeX 格式书写。"
        )

    user_msg = f"{truss_summary}\n\n{task}"
    backend = _detect_backend()

    if backend == "deepseek":
        yield from _stream_deepseek(SYSTEM_EXPLAIN, user_msg, model="deepseek-chat")
    elif backend == "anthropic":
        yield from _stream_anthropic(SYSTEM_EXPLAIN, user_msg, model="claude-sonnet-4-6")
    else:
        raise RuntimeError("未配置任何 AI API Key。")


def _stream_deepseek(system: str, user_msg: str, model: str):
    client = _get_deepseek_client()
    stream = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
        max_tokens=8192,
        stream=True,
    )
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


def _stream_anthropic(system: str, user_msg: str, model: str):
    client = _get_anthropic_client()
    with client.messages.stream(
        model=model,
        max_tokens=8192,
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        for text in stream.text_stream:
            yield text


def parse_truss_from_text(user_text: str) -> str:
    few_shot = (
        "示例输入：三角桁架，节点0(0,0)固定铰，节点1(4,0)滚动，节点2(2,2)自由，节点2受10kN向下荷载，杆件0-1, 0-2, 1-2\n"
        '示例输出：{"nodes":[{"id":0,"x":0,"y":0,"support":"pin"},{"id":1,"x":4,"y":0,"support":"roller"},{"id":2,"x":2,"y":2,"support":null}],'
        '"members":[{"id":0,"start":0,"end":1},{"id":1,"start":0,"end":2},{"id":2,"start":1,"end":2}],'
        '"loads":[{"node":2,"Fx":0,"Fy":-10}]}'
    )
    full_prompt = f"{few_shot}\n\n用户输入：{user_text}"
    backend = _detect_backend()

    if backend == "deepseek":
        client = _get_deepseek_client()
        resp = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": SYSTEM_JSON_PARSER},
                {"role": "user", "content": full_prompt},
            ],
            max_tokens=1024,
            stream=False,
        )
        raw = resp.choices[0].message.content.strip()
    elif backend == "anthropic":
        import anthropic
        client = _get_anthropic_client()
        msg = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=SYSTEM_JSON_PARSER,
            messages=[{"role": "user", "content": full_prompt}],
        )
        raw = msg.content[0].text.strip()
    else:
        raise RuntimeError("未配置任何 AI API Key。")

    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return raw.strip()
