# 工作剧本

蔷薇巷面包房以带批号的小托盘试卖新品。顾客同意后，门店按当天试吃额度、上架时间、偏好和稳定探索分组出券。数据记录的晚到反馈不会渗入早时结果。撤台、过期或退出偏好影响线上选品与已签券的核销，柜面可以查到原因。

先运行 `python3 -m app seed`。以下提交动作也可通过已认证的 `POST /commands/<命令>` 发起。

### suggest-tasting

```sh
python3 -m app call suggest-tasting --role viewer --body '{"campaign":"morning","guest":"g1","at":65}'
```

### reserve-tasting

```sh
python3 -m app call reserve-tasting --role operator --body '{"campaign":"morning","guest":"g1","at":65,"voucher":"V1"}'
```

### withdraw-tray

```sh
python3 -m app call withdraw-tray --role admin --body '{"tray":"R1","expected":1,"at":68,"reason":"overbaked sample"}'
```

### redeem-tasting

```sh
python3 -m app call redeem-tasting --role operator --body '{"voucher":"V1","at":70}'
```

### update-tastes

```sh
python3 -m app call update-tastes --role operator --body '{"guest":"g1","expected":1,"category":"pastry","enabled":false}'
```

### suggest-tasting

```sh
python3 -m app call suggest-tasting --role viewer --body '{"campaign":"morning","guest":"g1","at":70}'
```
