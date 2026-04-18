def check_solvability(truss) -> dict:
    m = len(truss.members)
    n = len(truss.nodes)

    r = 0
    for node in truss.nodes:
        if node.support == "pin":
            r += 2
        elif node.support == "roller":
            r += 1

    lhs = m + r
    rhs = 2 * n
    dof = lhs - rhs

    if dof == 0:
        status = "determinate"
        msg_zh = f"桁架静定（m+r = 2n = {rhs}），可以求解。"
        msg_en = f"Truss is statically determinate (m+r = 2n = {rhs}). Ready to solve."
    elif dof > 0:
        status = "indeterminate"
        msg_zh = f"桁架超静定（m+r={lhs} > 2n={rhs}，超静定次数={dof}），仅凭平衡方程无法求解。"
        msg_en = f"Truss is statically indeterminate (degree {dof}): m+r={lhs} > 2n={rhs}."
    else:
        status = "mechanism"
        msg_zh = f"桁架为几何可变体系（m+r={lhs} < 2n={rhs}，缺少 {-dof} 个约束），无法承载。"
        msg_en = f"Truss is a mechanism (m+r={lhs} < 2n={rhs}, deficit={-dof}). Add constraints."

    warnings = []
    node_ids = {node.id for node in truss.nodes}
    connected = set()
    for mem in truss.members:
        connected.add(mem.start)
        connected.add(mem.end)
    for nid in node_ids:
        if nid not in connected:
            warnings.append(f"节点 {nid} 孤立（未连接任何杆件）")

    for mem in truss.members:
        try:
            n1 = truss.node_by_id(mem.start)
            n2 = truss.node_by_id(mem.end)
            if abs(n1.x - n2.x) < 1e-9 and abs(n1.y - n2.y) < 1e-9:
                warnings.append(f"杆件 {mem.id} 长度为零（退化杆）")
        except ValueError:
            pass

    return {
        "m": m, "r": r, "n": n,
        "lhs": lhs, "rhs": rhs, "dof": dof,
        "status": status,
        "message_zh": msg_zh,
        "message_en": msg_en,
        "can_solve": status == "determinate",
        "warnings": warnings,
    }
