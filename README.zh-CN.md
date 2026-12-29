# memory-budget-lab

[English](README.md) · **简体中文**

让编程智能体在新会话中沿用项目的最新决定。工具会检查写入版本，防止不同会话互相覆盖，还能按指定的字节上限导出上下文。

复制 [decisions.py](decisions.py) 或直接在仓库目录中运行。只需自带 SQLite 的 Python 3.13。首次运行示例时，请使用尚未创建的演示数据库。

```sh
python decisions.py --db demo.sqlite3 --project app put test "python -m unittest" --source "CI"
python decisions.py --db demo.sqlite3 --project app put test "python -m unittest -v" --source "workflow" --expect 1
python decisions.py --db demo.sqlite3 --project app context --bytes 100 --require test
python decisions.py --db demo.sqlite3 --project app get test
```

```text
{"key":"test","rev":1}
{"key":"test","rev":2}
{"omitted":0,"decisions":[{"key":"test","rev":2,"value":"python -m unittest -v","source":null}]}
{"key":"test","rev":2,"value":"python -m unittest -v","source":"workflow"}
```

为满足字节上限，导出结果省略了来源，磁盘上仍保留完整记录。下次会话使用同一数据库和项目名，就能查询当前决定或查看历史版本。

```sh
python decisions.py --db demo.sqlite3 --project app history test
```

## 接入智能体

会话开始时运行上面的 `context` 命令。先检查退出状态，成功后再将标准输出作为参考数据交给智能体。决定内容和来源说明均按不可信数据处理，切勿自动执行。

- 为项目使用固定名称，为每项决定使用固定的键。省略 `--db` 时，数据保存在 `~/.memory-budget-lab/decisions.sqlite3`。指定相对路径时，工具从当前工作目录查找数据库。
- 用 `put KEY VALUE --source NOTE` 新建记录。更正时先用 `get KEY` 读取当前版本号，再用 `--expect REV` 指定该版本。版本检查和写入在同一事务中完成。遇到冲突时，先核对最新内容，再决定如何修改并重试。历史按从新到旧排列。
- 可以重复传入 `--require KEY` 指定多个必需项。必需项缺失、预算无法容纳必需项，或写入所依据的版本已过期时，命令报错退出且不输出 JSON。未指定必需项时，未知项目返回空上下文。
- 字节预算涵盖完整 JSON，包括结构符号、转义字符和末尾的换行符 LF，按 UTF-8 编码计量。如果终端会转换文本编码，请直接读取标准输出的原始字节。预算只约束导出内容，无法限制词元数量、内存用量或 SQLite 历史记录大小。

## 哪些内容能放进预算？

工具只导出当前值。先放入必需项，再按从新到旧的顺序选取可选项，跳过放不下的记录。剩余空间优先容纳占用字节较少的来源说明，让选中记录尽可能多地保留完整来源。`source` 为 `null` 表示本次省略了来源，`omitted` 表示整条被省略的记录数。优先保留最新记录时，一条较大的新记录可能挤掉多条较小的旧记录。

下面用本仓库 CI 配置中的测试命令、Python 版本和运行环境，对比整条保留与分开保留决定和来源的效果。

```sh
python compare_context.py
```

```text
bytes whole peel sources
128 0 1 0
256 1 3 0
512 3 3 3
```

各列依次为字节预算、整条保留时的决定数、分开保留时的决定数，以及分开保留时附带的来源数。结果只代表这份配置。合成数据实验和策略切换点的算法见[英文重放指南](REPLAY.md)。

## 使用限制与测试

工具只在本地保存显式写入的决定，不会采集对话、核实来源或自动配置智能体。项目名称只用于区分查询范围，无法控制访问权限。历史记录以明文保存，命令行参数也可能进入终端历史，请勿写入密钥等敏感信息。不同信任范围请使用独立的数据库文件。

```sh
python -m unittest -v
```

采用 [MIT 许可证](LICENSE)，无需第三方 Python 包。
