# FlashDB KVDB Viewer

基于 [armink/FlashDB](https://github.com/armink/FlashDB) KVDB 二进制文件的解析与可视化工具。

## 功能

- 解析 FlashDB KVDB 二进制文件（`db.fdb.*`）
- Web 界面浏览 Sector / KV 条目
- 按 Key 名称实时搜索（模糊匹配 + 高亮）
- 按 Sector 状态过滤（EMPTY / USING / FULL）
- 按 KV 状态过滤（WRITTEN / DELETED）
- 一键导出 JSON

## 运行

```bash
python flashdb_viewer.py
```

默认监听 `http://127.0.0.1:5000`。

可选参数：

```bash
python flashdb_viewer.py --port 8080          # 自定义端口
python flashdb_viewer.py --path /data/db      # 指定 DB 目录
python flashdb_viewer.py --host 0.0.0.0      # 允许外部访问
```

## 命令行解析

```bash
python flashdb_parser.py <directory>          # 解析所有 db.fdb.* 文件
python flashdb_parser.py <file>               # 解析单个文件
python flashdb_parser.py <directory> --hex    # 显示十六进制值
python flashdb_parser.py <directory> --json   # JSON 输出
python flashdb_parser.py <directory> --all    # 包含空 sector
```

## 依赖

无外部依赖，仅需 Python 2.7+ 或 Python 3.x 标准库。

## 文件结构

```
├── flashdb_parser.py    # KVDB 二进制解析器
├── flashdb_viewer.py    # Web 可视化服务端
├── templates/
│   └── index.html       # 主页面
├── static/
│   ├── style.css        # 样式
│   └── app.js           # 前端交互
└── requirements.txt
```
