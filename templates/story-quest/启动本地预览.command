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
python3 manage.py validate
python3 manage.py init-db
echo "浏览器打开：http://127.0.0.1:${PORT:-8027}/"
python3 app.py

