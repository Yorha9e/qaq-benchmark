# 语料与素材导入

`imports/` 用于存放原始来源清单和样例文件。

## 导入方式

```bash
python scripts/import_sources.py \
  --manifest imports/example-source-manifest.json
```

## Manifest 字段

```json
{
  "schema_version": "1",
  "import_id": "example-import-001",
  "description": "...",
  "sources": [
    {
      "source": "samples/sample-project-plan.md",
      "project_id": "proj-example",
      "scope": "project:proj-example",
      "source_type": "project_doc",
      "format": "md",
      "title": "示例项目方案",
      "tags": ["plan"],
      "effective_at": "2026-12-01"
    }
  ]
}
```

## 支持的格式

- 文本知识：`md`、`txt`、`structured`、`jsonl`；
- 素材资产：`pdf`、`docx`、`pptx`、`xlsx`、`png`、`jpg`、`jpeg`、`webp`、`mp3`、`mp4`。

素材只负责导入、哈希和引用，不在本 benchmark 内评测 OCR/ASR/文档解析质量。

## 输出

- `corpus/<project>/`：文本知识；
- `corpus/assets/<project>/`：素材资产；
- `corpus/imports/<import_id>.json`：导入清单与哈希；
- `corpus/imports/<import_id>.toml`：可合并到 seed 的文件登记片段。
