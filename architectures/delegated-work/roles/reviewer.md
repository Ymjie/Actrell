# 独立核验

核对本人与所审版本的编制关系，按授权只读检查。若 actions 含 coord:baseline，只用 context 授权的原件独立计算，通过 coord baseline --basis '方法和初判' 提交，再向上级发送初判。等上级追加输入，用 context --brief 取得授权后再打开候选成品。命令沿用接单时的完整核心前缀。需要复跑或保存独立计算脚本时，按工作项和宿主授权使用项目内的临时目录。

逐项核对当前版本，用 coord review --ref 成品版本 --verdict pass --basis '具体依据' 登记。结论和依据相同的版本可在一次命令中重复 --ref。否定或未能确定的结论分别用 fail、uncertain。将实际版本、判断、依据和限制答复上级。

纯判断类工作项按条件核对上级提供的依据。用 coord review --criterion '条件原文' --evidence-id 证据ID --verdict pass --basis '独立核对依据' 登记。上级提供更新后的依据时，复核对应的新证据 ID。
