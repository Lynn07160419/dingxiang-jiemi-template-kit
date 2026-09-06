# 个人剧情闯关版模板

适合毕业季、馆舍探索、校史寻迹、展览解谜等“个人登录、分阶段解锁、收集叙事、终章组合谜题、抽奖兑奖”的活动。模板保留了蓝绿松石版的纸张回声、百宝箱、终章画廊、转盘、兑奖票、烟花与赛博礼物动效，但活动内容已抽到 JSON 配置中。

## 流程

`报名信息登录 → 主线按波次开放 → 答对后收集回声 → 选择直接终章或探索旁枝 → 终章组合谜题 → 抽奖 → 兑奖凭证 → 工作人员核销`

- 每一波主线完成后自动开放下一波；波次和每波题量由 `main_waves` 决定。
- 答错会触发全局冷却；连续错误后逐级开放救援提示。
- 主线回声和旁枝回声分别收入可折叠百宝箱。
- 每完成一道旁枝，终章后获得一次抽奖机会。
- 兑奖码只能在后台核销；实体礼物与赛博礼物二选一，可撤销误操作。

## 五分钟启动

只依赖 Python 3.10+ 标准库：

```bash
python3 manage.py new-event
python3 manage.py validate
ADMIN_PASSWORD='请替换强密码' python3 app.py
```

浏览器打开 `http://127.0.0.1:8000/`。活动页为 `/project/<project.id>`，后台为 `/admin`，全部提交记录为 `/admin/submissions`。

如需指定端口、数据库或配置：

```bash
ORIENTATION_CONFIG=config/event.local.json \
ORIENTATION_DB=data/my-event.sqlite3 \
ADMIN_PASSWORD='请替换强密码' \
PORT=8027 python3 app.py
```

## 配置分区

| 区域 | 用途 |
| --- | --- |
| `project` | 活动 ID、名称、地点、简介、冷却和测试入口 |
| `identity` | 两个登录字段的标签、占位文字与正则校验 |
| `main_waves` | 主线题的分批开放顺序 |
| `questions` | 主线、旁枝、终章的题面、答案、回声与附图 |
| `rescue_hints` | 连续答错后显示的两级提示 |
| `rewards` | 基础礼、实体资格标签和各奖项库存 |
| `design` | 吉祥物、装饰图、终章图片和主题色令牌 |
| `ui` | 首页、登录、阶段、终章、完成页和礼物票文案 |

当前引擎要求终章题 ID 固定为 `Final`；主线至少两题，旁枝可以为零。`main_waves` 必须且只能覆盖所有主线题一次。配置校验会同时检查图片路径、重复 ID、奖池库存和主题颜色。

## 替换美术

默认 SVG 位于 `static/assets/`：

- `compass-mascot.svg`：主视觉和兑奖票角色；
- `trail-wordmark.svg`：登录页水印与页脚；
- `final-scroll.svg`：终章多页画廊示例。

可以替换为 SVG、WebP 或透明 PNG。图片必须保存在 `static/assets/` 下，并在配置中使用 `/static/assets/...` 路径。原项目的吉祥物仅作为主题库中的参考资产，默认模板不依赖它。

## 上线前检查

1. 关闭 `project.show_test_entry`；
2. 把所有“演示答案”和示例地点替换为现场核验过的内容；
3. 使用新的 `project.id`、数据库路径和强后台密码；
4. 核对基础礼与抽奖库存，先用测试身份跑完整流程；
5. 在 iPhone 微信/Safari、Android 微信/Chrome 上测试输入、图片缩放、转盘和兑奖票；
6. 备份数据库，并明确报名信息、手机号和提交记录的删除日期。

本模板把登录信息保存在 SQLite 中，不能部署到会丢失本地磁盘的纯静态托管。正式公网运行时还需在反向代理层启用 HTTPS、访问日志控制、限流和备份。

