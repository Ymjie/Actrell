# 文稿统计格式

- `text/v1` 为 UTF-8 纯文本。空文件计 0 行，中间的空行计入总数。
- `line-count/v1` 为 UTF-8 JSON 对象。`lines` 是非负整数。例如文稿 `甲\n乙\n` 返回 `{"lines": 2}`。

`count-lines` 使用输入端口 `document` 和输出端口 `result`。
