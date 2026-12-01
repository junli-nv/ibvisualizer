# IBVisualizer

[English](README.en.md) · [项目计划](PLAN.md) · [开发约定](DEVELOPMENT.md)

把 **iblinkinfo** 的逐节点输出整理成轻量、离线、可交互的拓扑与接线报告。
面向集群构建阶段：先梳理交换机层级和 Spine–Leaf 连接，再排查主机接入、少连候选与容量风险。
运行时只需 Python 3.9+ 标准库；网页资源全部内置，CLI 帮助与界面为英文。

## 日常使用：导入采集文件并看图

通常只需要这一条命令：

```bash
./ibvisualizer-cli --input iblinkinfo.txt.gz --html topology.html
```

生成后，手动用浏览器打开 `topology.html`。无需服务器、联网或连接 fabric；程序只读取已有文件，不执行 iblinkinfo，也不会自动打开浏览器。

**HTML 包含生成时的代码和数据。更新仓库不会更新已有报告，需要重新生成，可使用原输出路径或新路径。**
分析成功后默认覆盖 `--html` 指定的已有输出；输出不能与输入或角色文件相同，包括文件别名。退出码 `0` 表示没有检查发现，`1` 表示有采集问题或待核对项，
`2` 表示参数、输入或执行失败。退出 `1` 时报告仍可正常生成；退出 `0` 不代表通过设计验收。

### ibdiagnet 标签端口输出

保存的 `ibdiagnet2.iblinkinfo` 使用相同的离线命令：

```bash
./ibvisualizer-cli --input ibdiagnet2.iblinkinfo --html ibdiagnet-report.html
```

数字 IB 编号和 `sw54p2`、`FNM1`、`FNMA1P146`、`ibB3D0F0HCA0p1s3` 等标签同时保留，不将标签换成虚构数字编号。保留文件头注释、版本/命令和扫描时间；唯一且有效的 UTC Running timestamp 作为采集开始时间，与导入时间、文件创建时间分开，不代表逐口观测时间。

同一结构化交换机的不同 U 单元 GUID 若重复使用一个 CA 标签，则保留独立的对端单元记录上下文，防止覆盖证据，不据此认定物理端口或线缆。其他多对端证据仍报冲突，缺少反向记录仍不确认。主机槽位接法检查要求每个适配器/标签能唯一确定对端，因此重复标签可能降低该检查的覆盖率。

### 压缩文件与归档

`--input` 只接受 iblinkinfo 逐节点文本，支持 gzip、bzip2、xz，以及
ZIP、tar、tar.gz/tgz、tar.bz2/tbz2、tar.xz/txz，无需先解压。
ZIP/tar 归档只接受唯一候选扫描文件：

```bash
./ibvisualizer-cli --input scan.zip --html archive-report.html
```

自动选择优先使用唯一的 `.txt`、`.log`、`.iblinkinfo` 或名为 `iblinkinfo` 的普通文件；
没有这类候选时也接受唯一普通文件。多个候选会明确拒绝，请提供只含一份扫描的归档，不猜测、不合并。
自动选择忽略隐藏文件及 `__MACOSX`；tar 链接和 ZIP 符号链接不作为输入。
成员只在内存读取。文本使用 UTF-8，兼容 BOM；不支持加密归档或嵌套压缩的递归读取。
角色文件是未压缩 JSON，只交给 `--roles`；它不是采集输入。`--input` 不读取 JSON 快照。

## 在页面中排查

### 范围、选择与浏览

- **Scope**：选择推断出的 U 单元/外部连通分量，或全部单元；它不是经设计确认的 rail/fabric 身份。
- **Find or select devices**：统一搜索并选择主机、适配器和交换机。
  名称片段即时筛选候选；点击 **Select matches** 会选择全部匹配结果。
  多个名称、GUID 或 Slurm 列表要求精确匹配，如 `HGX[082,138,390-443]`。
  支持前导零及多组括号，上限为 10,000 个展开名称；错误、未找到或歧义不会悄悄应用部分列表。
- 匹配和勾选立即更新概览与问题，默认只列出已选设备。
  **List view → All devices** 可添加候选；**Clear group filter** 清除设备组，保留当前 Scope。
- 点击卡片浏览单台设备；通过 Back 或概览按钮返回。 各层外框保持居中梯形，Spine 和 Leaf 比初版更宽，设备卡片在框内自动换行；交换机卡片按完整名称调整宽度，窄屏时名称可换行。
  **Back** 和路径按钮返回之前的位置；**Full overview / Group overview** 返回当前 Scope/设备组的概览。
  若要看全部网络，需清除设备组并把 Scope 切回全部单元。

主图按识别到的层级居中排列，不为不存在或未识别的 Core 等层级保留空行。
只选主机时，仅显示这些主机到 Leaf 的连接及相关共享上联，不混入同 Leaf 的其他主机。
明确选择交换机时，保留它的上下联邻居；单台交换机自动居中，继续点击邻居可逐级查看。
混合选择主机和交换机时，明确所选交换机的邻居也会进入范围。
浏览路径和共享上联不代表某台主机实际采用的业务转发路径。

### 数量的含义

交换机卡片的 `↑ / ↓` 是**当前 Scope 和设备组内显示连接的已观察端口数**，包含非 Active 连接；
未知方向不会假装为零。因此设备组中某 Leaf 显示 `4 up / 0 down`，不意味着它整机只有 4 个口或没有主机。
容量检查保留所选单元的完整交换机端口依据，不只计算当前选中的主机。

Host 卡片按采集到的适配器身份动态统计，不固定为 8 个或 4 个。
适配器数、物理 IB 口/线缆数、跨 U 单元的 `(GUID, port)` 连接记录数是不同概念，不能互换。
快照不足以确认物理映射时不推测线缆数。主机可能出现在多个单元中，切换 U 单元后主机数可以相同，
连接记录数却不同。主机详情保留已识别适配器，并列出当前范围内的连接及各单元状态；没有下联区域。
**Not observed** 表示未观察到，不等于已确认缺线。

**Expand hosts** 展开当前范围内的卡片，每页最多 48 个，支持继续点击与返回，不再提供重复的局部搜索框。
主机按明确的 `host HCA-N`、`host mlxN_N`、`host rdma_N` 描述归组。
通用名称或同名主机下重复适配器名会报告身份歧义，按 GUID 分开，保留原描述且不参与主机投票。
结构化机箱前缀和 U 单元后缀只用于推断归组，不等于已验证的物理清单。
选择操作针对当前归组设备；要单独查看交换机模块 GUID，可取消 **Group switch units into physical switches**。

### 问题颜色与原始证据

- 全局概览和中心卡片按设备级问题标色；邻居卡片仅按它与中心之间的连接标色。
- 红色是高优先级核对，如设备容量风险，或当前连接的冲突；不表示已测得拥塞。
  黄色表示其他核对项，如未 Active、未双向确认、缺线候选或接法推断差异。
- 邻居的其他整机风险单独以中性提示保留，不把健康的当前连接直接标红；点击邻居可查看其设备级问题。
- 交换机卡片将日志中的 **Model** 与推断的 Leaf/Spine/Core 角色分别标出。**Switch models and port numbering** 只列出本报告出现的型号、观测 IB 端口编号范围，以及已核实 Q3400-RA 和 QM9700/MQM9700 的插槽关系示意；其他型号规格保持未知。硬件原生端口规格不等于发现的物理线缆数，IB 编号和 U 记录也不等于 OSFP 插槽号或已确认面板映射。
- **Potential issues** 按连接两端设备名归纳交换机间的连接问题（如 Leaf ↔ Spine），同一对设备的状态告警和模式推断缺口放在一起；整机风险仍按设备归纳。浏览单台设备时只显示其相关项，并可从连接条目继续浏览另一端。
  **Why this needs review** 按需绘制接线图或容量图。**Connection evidence** 在同一图中显示观测实线和琥珀色设备对候选虚线；只有候选时直接画候选，不再附带空白观察面板。候选端口保持未知，观测/参考数量明确区分，候选不计入观测线缆数。映射参考仍放在单独的比较面板中。逻辑状态与物理状态分别保留完整名称（含多词及未知值），Active 表示逻辑状态，并非物理健康诊断。同一连接、同一单元的状态与连接数量问题合并为一个选项，观测线按连接身份去重，原始状态仍可见。

  **Port states and interpretation** 分别解释逻辑与物理状态，包括 NoChange 和未知编码，提供核对建议而非断言根因。已知名称依据 [rdma-core](https://github.com/linux-rdma/rdma-core/blob/master/libibmad/dump.c) 和 [NVIDIA NVOS](https://networking-docs.nvidia.com/nvosinfinibandum/25.03.2006/open-telemetry)。颜色与容量检查仅将双端确认、无冲突的 Active / LinkUp 连接计为就绪；其他组合仍用实线显示，标明待核对及具体状态。状态问题图也包含并列的正常连接，观测/就绪分别计数。闲置未连接的 Down 端口不会自动算故障；较早的冲突记录仍保留，但不据此假定状态变化时间线。
  **Raw evidence** 保留检查的原始字段；点击实际连线可打开来源记录。

邻居列表提供逐对端记录和上下联异常入口；**View source port records** 按需显示端口原始行。
原始记录每页最多 100 条，包括未分类连接及未分配对端的 Down 端口。来源查证和容量明细限定当前设备集合和 U 单元。范围内共享交换机的原始记录仍可包含它的其他端口；这些不是主图中所选主机的专属连线。无法归属某个单元的主机记录只在全单元范围查看。

页面保留一套设备组选择和单元 Scope；通过邻居记录和上下联核对入口查看连接明细。交换机单元根据结构化名称自动归组，归组仍属于推断，原始单元 GUID 和记录可在来源证据中查看。导入元数据和检查覆盖率仍嵌入报告数据，并由 CLI 提供摘要。

## 必要时指定已知交换机角色

这是为“设备名称不可靠时能手工指定层级”的需求保留的能力：用 `--roles switch-roles.json` 告诉程序哪些 GUID 是 Core、Spine、Leaf。未写入文件的交换机继续自动推断。

使用步骤：

1. 先正常生成并打开报告，选中需要纠正的交换机。
2. 点击 **View source port records**，从 **Device / GUID** 列复制这台交换机的 GUID。不要复制对端设备的 GUID。
3. 创建 `switch-roles.json`，以 GUID 为键、`core` / `spine` / `leaf` 为值。下面 GUID 只是格式示意，必须替换成你实际采集到的值。
   如果一台机箱有 U1–U4 多个模块 GUID，分别填写，每个模块通常设为该机箱的同一角色。

例如，2 台 Core、3 台 Spine、5 台 Leaf（目前只支持 JSON，不支持 INI）：

```json
{
  "roles": {
    "0x0000000000000101": "core",
    "0x0000000000000102": "core",
    "0x0000000000000201": "spine",
    "0x0000000000000202": "spine",
    "0x0000000000000203": "spine",
    "0x0000000000000301": "leaf",
    "0x0000000000000302": "leaf",
    "0x0000000000000303": "leaf",
    "0x0000000000000304": "leaf",
    "0x0000000000000305": "leaf"
  }
}
```

```bash
./ibvisualizer-cli --input links.txt.gz --roles switch-roles.json --html roles-report.html
```

只接受 `core`、`spine`、`leaf`，优先于推断；未知 GUID、非交换机或相互冲突的规范化 GUID 指定会拒绝。
指定只对本次生成报告生效；下次分析原始文件仍需传入 `--roles`。角色指定不表示已确认每根线都接对。

仓库提供相匹配的三层模拟输入，包含 2 台 Core、3 台 Spine、5 台 Leaf 和 10 台主机，可直接运行：

```bash
./ibvisualizer-cli --input examples/layered-demo.txt --html layered-with-roles.html --roles examples/switch-roles.json
```

见 [示例角色文件](examples/switch-roles.json) 和 [配套采集文本](examples/layered-demo.txt)。示例不是推荐的网络设计。原来的两台 Leaf 小例子使用 `examples/demo.txt` 配合 `examples/demo-roles.json`。自己的集群应按实际设计填写；没有 Core 时不必指定 Core。

检查只针对当前采集中的层级、连接状态、接法规律和容量线索。
检查类别为 `inferred`（层级/接法/容量推断）、`observation`（非 Active 状态）、
`identity`（归组歧义）和 `integrity`（采集记录问题）。
非 Active 可通过问题筛选和邻居核对入口查看；空闲、未连接的 Down 端口不自动判故障。

## 自动推断与容量的边界

层级依据外部邻接、共同邻居和主机接入推断。LEAF/SPINE/CORE 名称只作弱核对线索；卡片提示名称与角色冲突，不覆盖结构依据和手工角色。无主机接入的两跳交换机不直接认定为 Core：其邻居严格包含于主机接入层多数参考时，可推断为部分接线 Leaf 并保留候选。Leaf/Core 无法区分时保留未知，不据此判断上层容量；卡片提供角色依据及支持票数。
机箱内结构连接与外部布线分开；只有双端确认、无冲突的外部连接建立层级，
Initialize 等非 Active 连接仍可作为结构证据。没有可靠锚点时保留未知或候选歧义，
不会将未接主机的 Leaf 武断当作 Core。外部连通分量只是可能的 plane，不代表独立 fabric。
远端边界若有至少三台交换机具有完全相同的交换机邻居，组内存在普通 CA 接入，且每个邻居的交换机邻居数都更多，可推断为另一侧接入层，并保留原距离层号作为候选。ConnectX-7 的通用 CA 描述可作为适配器依据，不虚构主机名或适配器数；此规则不会将任意高层直接折回。

缺线、并行链路不足、同层/跨层连接、重复模块端口偏差均为待核对线索，不虚构缺失端口。
适配器映射多数投票使用可比较的双向 Active 记录，要求至少两票且严格过半；
小范围交换机集合变化还要求相同槽位、至少 75% 接法相似及严格局部多数。
单机、缺采、并列或不同命名可能无法推断；HCA/mlx/rdma 不按数字强行互认。

Leaf，以及同一外部分量中有更高层的 Spine，按模块比较上下联。
独立 FNM 管理连接不进入数据分层、主机接法检查及上下联容量，单独计数并保留来源记录。分类采用明确的 FNM 交换机标签，或已核实的 Q3400_RA 数字端口 145 参考；逐连接保留依据，区分日志标签和型号参考。该参考已对照 ibdiagnet PortLabels 与活动 IsFNMPort 记录核对。其他型号/未知端口不猜测；连接名为 UFM 主机的普通数据端口仍按数据端口处理。管理连接可在 Other / management connections 中查看。
容量只使用 Active、双向确认、无冲突的端口，比较报告宽度×速率之和，不是有效吞吐或实测拥塞。
已知更高层却没有可验证 Active 上联，或完整一致的速率证据显示下联容量超过上联时，报告高优先级风险；
同速同宽 16 上联/20 下联为 1.25:1，较快/较宽的上联可以抵消端口数量差异。
下联数量超出但速率证据不全/不一致时只给数量核对项。
没有 Core 的顶层 Spine 不凭空判缺上联；内部连接排除，未知方向保留。
是否符合设计超售和是否真的影响业务，仍需设计及流量证据。

只支持默认逐节点 iblinkinfo 输出，暂不支持 `-l` 等格式；没有额外诊断字段时不推测 BER、光功率或线缆序列号。
原始行、行号、缺值、冲突及单侧证据保留。LID 只在一次扫描内关联，不合并独立扫描。
来源记录保留输入路径、归档成员和原始行号。导入时间不冒充未知的采集时间。

## 示例、验证与开发

`examples/` 下均为模拟数据，不是现场报告。`demo.txt` / `demo.html` 含适配器对调案例；`layered-demo.txt` 配合 `switch-roles.json` 演示三层角色指定。
现场文件放在被忽略的 `reports/`，不得提交凭据、环境或浏览器二进制。

```bash
python3 -m unittest discover -s tests -v
```

Python 用例验证必需参数、单扫描压缩输入、多扫描归档拒绝、角色文件实例、连接检查和原始证据；安装 Node 后还会运行页面交互测试。
模拟数据通过说明实现路径可用，不代表实际设备/设计已经验收。
真实浏览器测试默认跳过，需在隔离测试环境预装 Playwright 和 Chromium 后显式启用：

```bash
IBVIS_BROWSER_TEST=1 PLAYWRIGHT_BROWSERS_PATH=.venv/browsers .venv/bin/python -m unittest discover -s tests -v
```

Node 交互检查不替代浏览器布局验收。开发与回归约定见 [DEVELOPMENT.md](DEVELOPMENT.md)。

视图参考：[UFM](https://networking-docs.nvidia.com/ufmenterpriseum/6242/network-map)、
[CVT](https://networking-docs.nvidia.com/cablevalidationtool/2.1.1/circuits-view)、
[etherlink](https://github.com/junli-nv/etherlink)；本项目保持轻量 iblinkinfo 可视化。
