# 团队竞赛版模板

适合迎新定向、城市探索、园区团建等“多人组队、现场答题、合照审核、统一计分”的活动。网页按手机优先设计，同时提供照片审核台、总控台、演练入口、榜单与隐私清理工具。

## 机制闭环

`队长登录 → 阅读规则 → 扫起点码 → 观察题 → 上传全队合照 → 工作人员审核 → 收集剧情 → 扫终点码 → 成绩发布`

隐藏点可放弃；必过点必须审核通过。游戏与 NPC 采用纸面盖章、后台补录，弱网时仍能维持现场流程。

## 创建活动

需要 Python 3.10+：

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py new-event config/event.local.json
.venv/bin/python manage.py validate-config config/event.local.json
```

编辑 `config/event.local.json`，把报名表整理为与 `examples/teams-demo.csv` 相同的列，然后：

```bash
ORIENTATION_CONFIG=config/event.local.json .venv/bin/python manage.py init-db
ORIENTATION_CONFIG=config/event.local.json .venv/bin/python manage.py import-roster examples/teams-demo.csv
ORIENTATION_CONFIG=config/event.local.json .venv/bin/python app.py
```

默认入口：玩家 `/`、照片审核 `/staff`、总控 `/admin`、演练 `/test`、健康检查 `/healthz`。

## 主要可配置项

- 活动时间、地点、时区、开闸状态和计时；
- 任意数量的必过点、隐藏点、游戏与 NPC；
- 判答模式、答案别名、题图、故事顺序、彩蛋与全部分值；
- 主题色、品牌字、首页、吉祥物、地图、规则和主要文案；
- 答错冷却、审核目标、照片保留期、审核岗位和测试通道。

详细字段见 `docs/模板使用手册.md`，机制与美术槽位见 `docs/机制与视觉设计说明.md`，上线顺序见 `docs/部署与现场运行模板.md`。

## 验证

```bash
.venv/bin/python manage.py validate-config config/event.local.json
node --check static/app.js
.venv/bin/python -m scripts.rehearsal_load
```

不要提交 `event.local.json`、报名名单、数据库、照片、真实密码或签名二维码。

