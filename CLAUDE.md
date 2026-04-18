# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# 平面桁架受力分析软件（节点法/截面法）

## 项目概述
- **类型**：平面静定桁架内力分析工具
- **核心算法**：**节点法**（求解所有杆件内力） + **截面法**（求解指定杆件内力）
- **目标**：帮助学生理解结构力学手算方法的编程实现，适用于教学演示、课程作业和小型桁架分析。
- **输入方式**：JSON/CSV 文件或交互式输入
- **输出**：支座反力、杆件轴力（拉/压）、可选可视化图形

## 技术栈
- **语言**：Python 3.9+
- **数值计算**：NumPy（解线性方程组）
- **可视化**：Matplotlib（桁架几何、内力图）
- **界面**：命令行 + 可选 Streamlit（简易 Web 界面）
- **测试**：pytest

## 常用命令

```bash
# 安装依赖
pip install -r requirements.txt

# 运行主程序（命令行）
python main.py --input examples/truss.json

# 运行所有测试
pytest

# 运行单个测试文件
pytest tests/test_joint_method.py

# 运行单个测试用例
pytest tests/test_joint_method.py::test_simple_truss

# 启动 Streamlit Web 界面（如有）
streamlit run app.py
```

## 核心架构

### 算法模块
- **节点法（Joint Method）**：逐节点列平衡方程（ΣFx=0, ΣFy=0），从零杆件节点或已知力节点开始，依次求解所有杆件轴力。适合求全部杆件内力。
- **截面法（Section Method）**：用截面切断目标杆件，对截断后的子结构取矩或投影，直接求解特定杆件内力，无需逐节点推进。

### 数据模型
桁架由以下要素描述：
- **节点（Nodes）**：坐标 `(x, y)`，支撑条件（固定铰支座、滚动支座、自由）
- **杆件（Members）**：连接两节点的直杆，假定两端铰接、仅承受轴力
- **外力（Loads）**：施加于节点的集中力（Fx, Fy 分量）

### 求解流程
1. 解支座反力（整体平衡：ΣFx=0, ΣFy=0, ΣM=0）
2. 节点法：逐节点组装并求解 2×2 线性方程组
3. 截面法：用户指定截面，对子结构建立平衡方程求解
4. 输出结果：各杆件轴力（正值为拉力，负值为压力）

### 输入格式（JSON 示例）
```json
{
  "nodes": [
    {"id": 0, "x": 0, "y": 0, "support": "pin"},
    {"id": 1, "x": 2, "y": 0, "support": "roller"},
    {"id": 2, "x": 1, "y": 1, "support": null}
  ],
  "members": [
    {"id": 0, "start": 0, "end": 2},
    {"id": 1, "start": 1, "end": 2}
  ],
  "loads": [
    {"node": 2, "Fx": 0, "Fy": -10}
  ]
}
```

## 目录结构（规划）
```
桁架问题求解/
├── main.py              # 命令行入口
├── truss/
│   ├── model.py         # 数据模型（Node, Member, Truss）
│   ├── joint_method.py  # 节点法求解器
│   ├── section_method.py# 截面法求解器
│   └── visualize.py     # Matplotlib 可视化
├── examples/            # 示例 JSON/CSV 输入文件
├── tests/               # pytest 测试用例
└── app.py               # Streamlit Web 界面（可选）
```
