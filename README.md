# 青汀版画教室合印服务

教案员发布双半幅版稿，调墨员为两台登记可能的试色。发行员为一张课堂样纸固定先印方向和接色资格。两台各自记录实测，首台将半幅和随纸实印单交给后印台。收件员核实实际印过的两半并签存，老师凭整幅号查回样张。

## 运行

需要 Python 3.11 标准库。初始化后，在不同终端启动两个服务并使用同一个项目内 SQLite 路径。

```sh
python3 -B -m collection.service init --db workshop.sqlite
python3 -B -m collection.service serve --db workshop.sqlite --port 8710
python3 -B -m issue.service --db workshop.sqlite --port 8711
```

两个服务只监听本机环回地址。发行服务可以单独停止。现场服务拥有本地首印原执，接印期间仍需能使用现场数据库。停发行后也可以在现场登记与已发单对应的试色。`sample.json` 首次初始化登记 `morning` 班次、`willow-v1` 版次、色表和四份试色清单。此后初始化保留用户版次、班次选择、清单、实测、正式单、原执和样张。

```sh
python3 -B check_project.py
python3 -B -m demo
```

控制台提供标准回归入口 `check_project.py`。原套件也可直接运行 `python3 -B -m unittest discover -s tests -t .`。演示使用临时文件库和两条真实 HTTP 监听，办理候选色和固定赭样纸。首印后关闭发行监听，现场接印并签存，再重开现场查回。演示单行记录保留实测、印序和实际原执。

## JSON 接口

POST 使用 UTF-8、`Content-Type: application/json` 及 JSON 对象。成功返回 HTTP 200 和对应对象。错误对象包含 `error` 和 `message`。字段名区分大小写。标识为首尾无空白的非空可打印字符串，最长 128 字符。台位固定为 `A` 与 `B`。同名原稿、版次、清单、实测和正式单保留原内容。颜色按名字精确匹配。

| 现场 POST | 输入与结果 |
| --- | --- |
| `/proof` | `lesson`, `artwork`, `revision`, `halves`。`halves` 以 `A`、`B` 为键，各填 `id`, `seam`。两半标识不同，接缝记号相同才冻结，返回 `revision` 与 `proof`。重投旧版原内容返回原版，班次继续使用最近新冻结的版次。 |
| `/palette` | `lesson`, `colors`。向已有班次的色表追加具名色，返回本班色表。 |
| `/trials` | `kind: plan` 时提供 `id`, `lesson`, `revision`, `station`, `options`。`options` 为非空数组，每项为一组非空颜色。返回本台申报。 |
| `/trials` | `kind: actual` 时提供 `id`, `ticket`（单号）, `station`, `plan`, `colors`。实测须整体等于原单为该台所载清单的一项，返回本次实测引用。 |
| `/impress` | `stage: first` 时提供 `op`, `ticket`（领到的完整固定单对象）, `station`, `trial`（本站实测号）。返回 `impression`, `half`, `handoff`。将 `half` 与 `handoff` 作为一组送到后印台。 |
| `/impress` | `stage: second` 时提供 `op`, `ticket`（单号）, `station`, `trial`, `half`, `handoff`。后两项照用首印返回对象。返回 `impression`，其 `previous` 为实际首印原执。 |
| `/collect` | `ticket`（单号）, `paper`, `receipts`（两个实印的 `receipt`）。顺序任意。返回按第一道、第二道排列的固定整幅及两笔出处。按原件再次提交返回原整幅。 |

发行 `POST /issue_ticket` 使用 `request`, `paper`, `revision`, `plans`（两份原试色清单号），可选 `fixed_color`。省略或填 `null` 表示候选色。每张实体纸用一个唯一纸号领单。示例候选请求为 `{"request":"class-1","paper":"sheet-1","revision":"willow-v1","plans":["candidate-a","candidate-b"]}`。固定赭示例使用 `fixed-a`, `fixed-b` 加上 `"fixed_color":"赭"`。获取固定单后，可从其 `terms.plans` 取各台实际试色所对应的清单号。

现场 GET 使用 `?id=...`。`/lesson` 按班次返回现行冻结版，`/revision` 按版号查历史版，`/palette` 按班次查色表，`/trial-plan`、`/trial-result`、`/impression` 按各自原号查回，`/lookup` 按整幅号查签存快照。`GET /counts` 返回现场记录总量，无参数。发行 GET 的 `/ticket` 和 `/issue-request` 分别按单号和请求号返回原单。

## 计算与失败边界

颜色是离散集合，颜色列表内的顺序与重复项不影响判定，可能结果清单也按集合归一。对每个先印方向，发行取后印台全部可能结果的共色。首台每种申报结果都至少含一个共色，才有可兑现方向。两台独立揭晓。例中甲可能仅蓝或仅赭，乙始终蓝赭均可。乙的共色是蓝和赭，甲的共色为空，因此只有甲可以先印。甲实际仅赭时，乙虽然也有蓝墨，仍沿赭色接印。多方向合法时按 `A`、`B` 稳定选择，多色可用时按 Unicode 名称顺序择色。固定色单将通用接色资格限为指定色，要求两台所有申报结果均支持它。实印先后是本单的整数道次，不依赖时钟。

400 表示字段、清单形状或色名有误。404 表示所读原件或业务入口不存在。409 表示业务状态拒绝，包括 `bad_proof`、`unprintable`、`undeclared_trial`、`wrong_station`、`bad_handoff`、`incomplete_sheet` 及请求身份冲突。错纸、逆序或不完整证据不能新增实印或整幅。领单请求把两份清单号当作无序对。压印操作号跨首印和后印唯一，同号同参复领原执，同号不同请求拒绝。未成功的领单和压印请求可更正后用原号办理。各写入口在同一 SQLite 写事务内核对原请求及记录，校验失败回滚。模块级写函数由 HTTP 入口或初始化事务调用。

回归从备版、有效和无效试色、两个先印方向、固定色停发行接印，一直覆盖错纸、实印复领、缺半收件和多版历史查回。签存按真实台位、半幅、颜色、道次、前幅关联和原执保存，后来的样纸不会改写旧出处。
