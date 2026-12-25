# Traffic Flow Toolkit

将单个观测点的增量车流计数汇总为 15 分钟统计表，并生成可用浏览器打开的高峰图。不需要装第三方包。示例全是合成数据。

## Quick start (English)

Turn incremental vehicle counts from one observation point or direction into 15-minute summaries, a quality report, and an SVG chart. Requires Python 3.10+ and no third-party libraries.

```bash
python3 traffic_flow.py examples/synthetic.csv --out output
```

On Windows, use `py` or `python` in place of `python3`. The synthetic example peaks at **75 vehicles from 07:15 to 07:30**. A gray bin has no valid observations; a recorded zero is represented separately. Open the [input template](examples/input-template.csv) for the `timestamp,count` layout; use local timestamps and incremental, not cumulative, counts. See [trial feedback](docs/TRY-IT.md) for sharing a reproducible issue without disclosing private data.

If input validation fails (for example, conflicting counts, an unclosed quoted field, or a row with more fields than the header), no reports are written and files already in the output folder are unchanged. A write failure can leave an incomplete set. In either case, fix the error and rerun successfully before using the reports.

![Synthetic peak chart: 75 vehicles in the busiest 15-minute interval](docs/example-peak.svg)

## Windows 快速开始

安装 Python 3.10 或更新版本。解压并在此目录打开 PowerShell：

```powershell
py traffic_flow.py examples/synthetic.csv --out output
```

如果没有 `py`，把它换成 `python`。在 macOS/Linux 上用 `python3`。

- `output/summary.csv`：区间起点、结束时刻（不含）、观测车辆数、有效记录数、是否有观测。
- `output/quality.csv`：异常所在的 CSV 行号及原因。相同时间和计数只记一次；同一时刻有不同计数则停止，由用户先核对原表。
- `output/peak.svg`：每个区间的实测计数，灰色表示无观测；长表只显示高峰附近最多 96 个区间。

示例最高的区间为 07:15–07:30，共 75 辆；07:30–07:45 无有效观测，08:00 的 0 是明确记录的观测值。没有把缺测当成 0。

输入校验失败（例如同一时刻计数冲突、CSV 字段的引号没有闭合，或某行字段数超过表头）时，不会生成新报表，输出目录里的旧文件保持不变。写入失败则可能只更新了部分文件。两种情况都应先修正错误，重新运行成功后再使用报表。

第一次用自己的表时，可复制 [CSV 输入模板](examples/input-template.csv) 替换示例行；如遇问题，可按[试用反馈清单](docs/TRY-IT.md)记录。

## 输入约定

CSV 使用 UTF-8（允许 BOM），需包含 `timestamp,count` 两列。时间可用 `YYYY-MM-DD HH:MM` 或带秒的格式，也可用 `T` 分隔，不接受带时区的时间。每份文件只处理一个观测点或一个方向，整份文件必须使用统一的本地时间。每条计数是这次观测的**新增车辆**，不是累计表读数，也不是已经换算过的辆/小时。默认按时间戳归入左闭右开的 15 分钟区间；如果原始时间戳是采样区间的结束时刻，先转成开始时刻。工具不假定采样频率，不判断区间是否采满；比较高峰前，请检查记录数量和采样口径。图只反映已观测部分，不估补缺失记录。

## 测试

```powershell
py -m unittest discover -s tests -v
```

准备公开时，只提交经确认可以公开的代码、合成数据和文档。为自己有权发布的内容选择开源许可证；不要上传课程原始数据、账号配置、密钥或他人的未授权材料。
