# IBVisualizer

[English](README.en.md) · [项目计划](PLAN.md)

将 iblinkinfo 输出变成可交互的 IB 拓扑与接线报告。
长期目标是可视化 ibdiagnet 输出，当前先做 iblinkinfo。
Python 3.9+ 标准库实现，无运行时 pip 依赖。命令输出和网页为英文。

## 查看互联

导入已保存的输出，无需访问 fabric：

```bash
./ibvisualizer-cli --input links.txt --html topology.html --json snapshot.json
```

用浏览器打开 topology.html，无需服务器或联网。
点击服务器查看全部 HCA 接线，点击交换机查看所有已报告端口，
点击聚合连线展开两端端口。支持搜索及内部 Aggregation Node 显示。
服务器按明确的“主机 HCA-N”或“主机 mlxN_N”描述归并，保留所有 GUID 和原描述。
布局依据交换机邻接，不按名字认定角色，不表示转发路由。

在已有 iblinkinfo、可接入目标 fabric 的主机直接只读采集：

```bash
./ibvisualizer-cli --html topology.html --json snapshot.json
```

可加 --ca mlx5_0 --port 1 指定入口；默认超时 30 秒。
不安装诊断工具、不重启服务、不改端口配置。

## 核对接线

明确接线表最可靠。JSON 用 links 声明两端 GUID 和端口：

```json
{"links":[{"a":{"node":"0x0000000000000001","port":1},
           "b":{"node":"0x0000000000000011","port":1}}]}
```

```bash
./ibvisualizer-cli --input today.txt --expected wiring.json --baseline yesterday.json --html checked.html
```

三类检查分别报告：
- expected：不符合明确接线表、链路未激活或端点未观察到。
- baseline：相对历史快照发生变化；不直接判为错接。
- inferred：偏离同组多数接法，只报疑似并提供参考票数。

同组推断比较相同适配器/端口及交换机集合的双向 Active 连接，
需要至少两台支持且严格过半；HCA 与 mlx 名称不按数字强行匹配。
异组错接、漏采网卡、单机或并列投票可能无法推断，应使用接线表。

用 --write-expected draft.json 可导出当前接法草稿。
人工核对设计后把 status 改为 approved 才能作为 --expected 输入。
当前连接不会自动成为正确规范。只检查接线表声明的连接，
未声明连接不自动判违规。

## 边界与数据

Down 不等于故障；未观察到设备不等于缺线；单侧记录不算双向确认。
保留原始宽度、速率，不将 lane 原始速率乘宽度作为有效吞吐。
GUID 使用工具打印的身份；LID 仅在单次扫描中关联，当前不合并独立扫描。
目前支持默认逐节点输出，尚不支持 iblinkinfo -l 等格式。
未知文本、LID 歧义、端口冲突和单侧记录会明确报告；原始行和行号保留。
HTML 展示范围限于实际采集，不保证覆盖其他独立 fabric。

输出拒绝覆盖。现场数据放在忽略目录 reports，勿提交公共仓库。
examples/demo.html 全为模拟数据，包含一台 HCA 对调示例。

退出码：0 无检查发现；1 有采集问题或检查发现；2 参数、输入或执行失败。
0 不表示已通过设计验收。

## 验证

```bash
python3 -m unittest discover -s tests -v
```

可选真实 Chromium 测试见英文文档；浏览器仅是测试依赖。
