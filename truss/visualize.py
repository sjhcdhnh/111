import math
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from .model import Truss


def plot_truss(truss, forces=None, title="平面桁架", save_path=None):
    """
    绘制桁架几何图，可选叠加杆件内力（拉/压用颜色区分）。
    forces: member_id -> axial force（正拉负压）
    """
    fig, ax = plt.subplots(figsize=(10, 6))
    t = truss

    for m in t.members:
        n1 = t.node_by_id(m.start)
        n2 = t.node_by_id(m.end)
        color = "gray"
        lw = 1.5

        if forces and m.id in forces:
            f = forces[m.id]
            if f > 1e-6:
                color = "red"
            elif f < -1e-6:
                color = "blue"
            else:
                color = "green"

        ax.plot([n1.x, n2.x], [n1.y, n2.y], color=color, linewidth=lw, zorder=1)

        if forces and m.id in forces:
            mx = (n1.x + n2.x) / 2
            my = (n1.y + n2.y) / 2
            ax.text(mx, my, "{:.2f}".format(forces[m.id]), fontsize=7,
                    ha="center", va="bottom", color="black")

    for n in t.nodes:
        if n.support == "pin":
            marker = "s"
        elif n.support == "roller":
            marker = "^"
        else:
            marker = "o"
        ax.plot(n.x, n.y, marker=marker, color="black", markersize=8, zorder=2)
        ax.text(n.x, n.y + 0.05, str(n.id), fontsize=8, ha="center", color="navy")

    scale = _auto_scale(t)
    for lo in t.loads:
        node = t.node_by_id(lo.node)
        mag = math.hypot(lo.Fx, lo.Fy)
        if mag < 1e-12:
            continue
        dx = lo.Fx / mag * scale
        dy = lo.Fy / mag * scale
        ax.annotate(
            "",
            xy=(node.x, node.y),
            xytext=(node.x - dx, node.y - dy),
            arrowprops=dict(arrowstyle="->", color="darkgreen", lw=1.5),
        )
        ax.text(node.x - dx * 0.5, node.y - dy * 0.5,
                "({:.1f},{:.1f})".format(lo.Fx, lo.Fy), fontsize=7, color="darkgreen")

    if forces:
        patches = [
            mpatches.Patch(color="red", label="拉力（正）"),
            mpatches.Patch(color="blue", label="压力（负）"),
            mpatches.Patch(color="green", label="零杆"),
        ]
        ax.legend(handles=patches, loc="upper right", fontsize=8)

    ax.set_aspect("equal")
    ax.set_title(title, fontsize=12)
    ax.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=150)
        print("图形已保存至 {}".format(save_path))
    else:
        plt.show()


def _auto_scale(truss):
    xs = [n.x for n in truss.nodes]
    ys = [n.y for n in truss.nodes]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    return span * 0.12
