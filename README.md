# 活迁 · livemig

预拷页入轨 → 砍半落证 → 脏页追赶 → 停机切轨 → 对端起卷认领 → 迁移账与页账对拍

断电砍半链：预拷第三轮宿机掉电后，末轮悬半截、账不得假可切。五位同屏对拍
（预拷末轮 / 迁程态 / 认领空席 / 迁程眉可切灯 / 砍半证）缺一即错；无证强切整笔红。

- 前端 http://127.0.0.1:7950
- 接口 http://127.0.0.1:12950
- 四钉：`precopy_half_gate` · `cut_tx_rollback` · `gap_cut_scan` · `round_ledger`（缺一不得宣称可切）

## 料袋

`fixtures/bag_pcut_ok.json`（好袋）与 `fixtures/bag_pcut_torn.json`（破袋，末轮半截），
带源宿、目标宿、预拷轮次上限、写中断点。热切与顶格料名禁掺。

## 验收

```bash
cd backend
pytest -q
# 真进程双杀：预拷写到一半被杀、落证写到一半被杀
python scripts/预拷断电双杀.py --目录 /tmp/livemig-kill
# 残证注入：证写到一半 → 断电恢复收口
python scripts/砍半证残注入.py --目录 /tmp/livemig-cert
```

## 导出

`GET /api/导出砍半世代` 固定四列：程号、轮次、砍半世代、证号。
末轮半截时轮次回砍半前；邻机另开迁程不改写本程证号。
