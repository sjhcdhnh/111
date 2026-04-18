"""
平面桁架内力分析 - 命令行入口

用法：
  python main.py --input examples/simple_truss.json
  python main.py --input examples/simple_truss.json --method section --members 2 3
  python main.py --input examples/simple_truss.json --plot
  python main.py --input examples/simple_truss.json --plot --save output.png
"""
from __future__ import print_function
import argparse
import sys
from truss.model import Truss
from truss.joint_method import JointMethodSolver
from truss.section_method import SectionMethodSolver
from truss.visualize import plot_truss


def print_reactions(reactions):
    print("\n=== 支座反力 ===")
    for nid in sorted(reactions.keys()):
        rx, ry = reactions[nid]
        print("  节点 {:d}: Rx = {:>10.4f} kN,  Ry = {:>10.4f} kN".format(nid, rx, ry))


def print_forces(forces, label="杆件内力"):
    print("\n=== {} ===".format(label))
    for mid in sorted(forces.keys()):
        f = forces[mid]
        if f > 1e-6:
            kind = "拉力"
        elif f < -1e-6:
            kind = "压力"
        else:
            kind = "零杆"
        print("  杆件 {:>3d}: F = {:>10.4f} kN  ({})".format(mid, f, kind))


def main():
    parser = argparse.ArgumentParser(description="平面桁架内力分析（节点法 / 截面法）")
    parser.add_argument("--input", required=True, help="输入 JSON 文件路径")
    parser.add_argument(
        "--method",
        choices=["joint", "section"],
        default="joint",
        help="求解方法：joint（节点法，默认）或 section（截面法）",
    )
    parser.add_argument(
        "--members",
        nargs="+",
        type=int,
        metavar="ID",
        help="截面法：指定需要求解的杆件编号（1~3 根）",
    )
    parser.add_argument("--plot", action="store_true", help="显示桁架可视化图形")
    parser.add_argument("--save", metavar="PATH", help="将图形保存到文件（需同时指定 --plot）")
    args = parser.parse_args()

    try:
        truss = Truss.from_json(args.input)
    except IOError:
        print("错误：找不到文件 {}".format(args.input), file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print("错误：读取文件失败 — {}".format(e), file=sys.stderr)
        sys.exit(1)

    forces = {}

    if args.method == "joint":
        solver = JointMethodSolver(truss)
        forces = solver.solve()
        print_reactions(solver.reactions)
        print_forces(forces, "杆件内力（节点法）")

    elif args.method == "section":
        if not args.members:
            print("错误：截面法需要通过 --members 指定杆件编号", file=sys.stderr)
            sys.exit(1)
        solver = SectionMethodSolver(truss)
        forces = solver.solve(args.members)
        print_reactions(solver._reactions)
        print_forces(forces, "杆件内力（截面法，杆件 {})".format(args.members))

    if args.plot:
        all_forces = forces if args.method == "joint" else None
        plot_truss(truss, forces=all_forces, save_path=args.save)


if __name__ == "__main__":
    main()
