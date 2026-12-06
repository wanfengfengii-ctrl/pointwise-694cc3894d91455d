# 双稿接印办理字段

普通合印沿用 README.md。双稿办理中，发行与 A 台仍用原教室库，异地 B 台使用独立的 SQLite 文件。两地交换凭件与原据走本机 JSON HTTP。发行和 A 可用 `--pair-peer` 指定 B 的 HTTP 地址，异地 B 通过现场入口的 `--station B` 标明台位。B 库可以用原 `init` 命令初始化。两地是同一教室的可信端点。

## 办理接口

| 去处与入口 | 请求与成功回件 |
| --- | --- |
| 发行 `POST /paired/tickets` | `request`、`paper`、`main`、`backup`、`fixed_color`、`a_plan`、`main_b_plan`、`backup_b_plan`。主备是不同的冻结版号，清单分别属于主稿 A、主稿 B 和备稿 B。成功返回 `ticket` 和 `backup`。`ticket` 是原 A 首印可使用的完整主稿单对象，`backup` 是备稿版号。纸号沿用原领单唯一规则。 |
| A `POST /trials`、`POST /impress` | 沿原字段登记主稿 A 实测并首印。以回件 `impression.receipt` 指明已印左幅。 |
| 发行 `POST /paired/load` | `op`、`ticket`（单号）、`revision`、`first_receipt`。为该纸在 B 装指定稿。200 表示已核实该稿装妥，回件含 `op`、`ticket`、`revision`、`first_receipt`。装妥与否尚待核返 202，可原参续办。 |
| B `POST /trials` | `kind` 为 `paired-actual`，另填 `id`、`ticket`、`station`（`B`）、`revision`、`plan`、`colors`。成功返回原实测对象格式。实测须对应所报稿获准的 B 清单，并整体等于清单的一项。 |
| B `POST /impress` | `stage` 为 `paired-second`，另填 `op`、`ticket`、`station`（`B`）、`revision`、`trial`、`first_receipt`。回件 `impression` 沿原对象格式，`revision` 为实际接印稿，`previous` 为原 A 执号。双稿单的接印走此入口。 |
| 发行 `POST /paired/withdraw` | `op`、`ticket`。200 回 `op`、`ticket` 和 `withdrawal`（`withdrawn`）。待核的原号可同参续办，核实备稿已接印则返 409。 |
| 发行 `GET /paired/ticket?id=单号` | 返回 `ticket`（单号）、`paper`、`main`、`backup`、`withdrawal`（`none`、`pending`、`withdrawn` 或 `used`）、`printed_revision`、`first_receipt`、`second_receipt`。版号和执号在发行未核实时用 `null`。已实接备稿导致撤用退回时，`withdrawal` 为 `used`。查询只读。 |
| A `POST /collect`、`GET /lookup` | 沿原格式。对双稿单，尚欠 B 原执时可提交仅含 A 首执号的 `receipts`，返回 202。齐备时两执顺序任意。签出及查回的 `revision` 是实接稿，`impressions` 依 A、B 实印次序，含各自的原版次、半幅和试色出处。 |

`/paired/load` 和 `/paired/withdraw` 的 202 按原错误对象格式返回。明确串件、失格或成功号改参返回 409，未知单号返回 404，字段格式沿原规则。未核实实接依据时，收件仍可按 202 待核。已成立的接印按原参复领原执，复领不算再次实接。

## 样纸与演练

样纸主稿使用 `sample.json` 的 `willow-v1`、`fixed-a`、`fixed-b`。在 A 的 `/proof` 冻结下例备稿，在 `/trials` 用 `kind` 为 `plan` 登记备稿 B 清单。两个请求体如下。

```json
{"lesson":"morning","artwork":"willow-alt","revision":"willow-v2","halves":{"A":{"id":"willow-west","seam":"river-notch"},"B":{"id":"alternate-east","seam":"river-notch"}}}
```

```json
{"kind":"plan","id":"alt-b","lesson":"morning","revision":"willow-v2","station":"B","options":[["赭"]]}
```

领双稿单使用 `{"request":"pair-1","paper":"P","main":"willow-v1","backup":"willow-v2","fixed_color":"赭","a_plan":"fixed-a","main_b_plan":"fixed-b","backup_b_plan":"alt-b"}`。A 实测及主、备接印用赭色。以下各次演练分别使用新纸和新办理号。

- B 装妥备稿后停发行。B 选 `willow-v2` 接印并保存原执。重开 B 后原号复领仍为同一笔，主稿另号首接返回 409。恢复联络后签存 `willow-v2`，其中 A 印执仍是 `willow-v1` 的 `willow-west`，B 印执是 `willow-v2` 的 `alternate-east`。重开后查回同一整幅。
- 仅装主稿，在从未发出备稿资格时切断站间联络。撤用可直接返回 200，B 仍可接印主稿，随后装备稿不得恢复资格。
- 备稿资格已可能到站，发行未获确证时切断联络。撤用返回 202。恢复联络后先办成撤用，再送迟到的备稿件，B 不得据此实接备稿。另纸以同样方式待核时，已装主稿可先实接。
- B 先实接备稿并失答，发行在断联时查不到实接结果，撤用先回 202。核回实接后撤用回 409，整幅仍可按实接备稿签存。把实接证据换成另一张纸的，或在主稿接印请求中带备稿实测，均须拒绝。欠实接原据时不生成整幅。

## 运行夹具

`paired_lab.py` 的 `Relay` 可放在发行至 B 的链路上。测试可使用 `demo.running_server(relay.handler(), None)` 获取环回地址，直连 B 仍可独立办理。`cut` 拒转，`hold` 保留请求且向调用方返回 503，`release()` 投递已保留的首个请求，`lose_reply` 在目标完成请求后对调用方返回 503。状态 `pass` 正常转送。重开 B 时可将 `relay.target` 改为同一 B 库的新监听地址。夹具的 503 是链路现象，办理接口按业务结果响应。

`python3 -B paired_lab.py check` 核验转送和独立 B 库的重开。运行清单以现有现场 API 的 `/counts` 作就绪探测。原核验和演示仍可直接调用 `python3 -B check_project.py` 和 `python3 -B -m demo`。
