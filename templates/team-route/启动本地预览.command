#!/bin/zsh
set -e
cd "${0:A:h}"
if [[ ! -f .env.local ]]; then
  echo "缺少 .env.local。请从模板包的创建器生成活动，或复制 .env.example 后填写。"
  read "_?按回车关闭窗口。"
  exit 1
fi
set -a
source .env.local
set +a
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi
.venv/bin/python manage.py validate-config "$ORIENTATION_CONFIG"
.venv/bin/python manage.py init-db
echo "浏览器打开：http://127.0.0.1:${PORT:-8016}/"
.venv/bin/python app.py

