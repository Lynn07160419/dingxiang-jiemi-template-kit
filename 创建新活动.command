#!/bin/zsh
set -e
cd "${0:A:h}"
echo "定向越野网页模板包"
echo "1) 团队竞赛版：组队、计时、照片审核、排名"
echo "2) 个人剧情版：主线、旁枝、终章、抽奖兑奖"
read "choice?请选择 1 或 2："
read "event_name?活动名称："
case "$choice" in
  1) mode="team" ;;
  2) mode="story" ;;
  *) echo "未识别的选择。"; exit 1 ;;
esac
python3 tools/create_event.py --mode "$mode" --name "$event_name"
echo
read "_?创建完成。按回车关闭窗口。"

