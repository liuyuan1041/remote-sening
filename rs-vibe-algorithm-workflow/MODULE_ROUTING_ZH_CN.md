# 通用遥感算法模块路由（中文）

本文件定义在 15 检查点流程中如何选择子模块与外部技能，避免任务跑偏。

## 路由规则

1. 先按任务类型分流，再选实现模块。
2. 每次任务最多主选一个核心模块，其他模块按依赖补充。
3. 进入实现前（至少通过检查点 10），必须在 plan.md 写明本次路由决定。
4. 必须先声明模式：constrained 或 general。
5. 若是 general 模式，先补充问题澄清再固化计划。

## 模式分流

### constrained（有硬约束）

- 典型场景：星上部署、边缘设备、严格内存与时延预算。
- 默认策略：优先轻量规则法或轻量模型，强调可解释与可复现。

### general（无硬约束）

- 典型场景：离线研发、服务器环境、探索性任务。
- 默认策略：扩大候选方法池，增加前沿模型比较。
- 强制动作：先提出并确认更多上下文问题（数据规模、标签质量、验收指标、部署目标）。

## 推荐子模块

### A. 读取与预处理

触发词：读取、重采样、裁剪、镶嵌、云掩膜、去噪、配准

优先能力：

- 栅格读取与 profile 继承
- 分辨率和 CRS 对齐
- nodata 传播控制

### B. 特征与指数

触发词：NDVI、NDWI、EVI、NDBI、纹理、地形特征、时序特征

优先能力：

- 波段映射显式化
- 指数分母保护
- 指数有效掩膜

### C. 建模与推理

触发词：分类、反演、检测、回归、分割

优先能力：

- 训练集/验证集一致性
- 空间泄漏检查
- 模型输入输出契约

### D. 后处理与产品化

触发词：小斑块去除、连通域、矢量化、专题图、成果输出

优先能力：

- 形态学后处理
- 栅格转矢量
- 产品格式标准化

### E. 评估与验证

触发词：精度评估、混淆矩阵、RMSE、Kappa、F1

优先能力：

- 指标计算口径一致
- 基线对比
- 验证报告沉淀

## 外部技能调用映射

- geospatial-data-pipeline：数据链路、分块与管道设计
- mapbox-geospatial-operations：坐标系和空间运算决策
- python-testing-patterns：单元测试和集成测试框架
- python-performance-optimization：性能剖析与优化策略
- multi-search-engine：Web 方法全景检索
- openclaw-tavily-search：补充外网来源与链接发现

## 外部技能全量调用清单（建议）

- 调研阶段：multi-search-engine, openclaw-tavily-search, geospatial-data-pipeline
- 方案阶段：mapbox-geospatial-operations, python-testing-patterns
- 实现前阶段：python-performance-optimization

## 路由输出模板

每次在 plan.md 增加如下段落：

- 任务类型：
- 主模块：
- 依赖模块：
- 调用外部技能：
- 不选择的模块及原因：
