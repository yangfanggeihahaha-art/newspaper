# Newspaper V 1.0

用于历史手稿、旧报刊与扫描书籍的逐格校对工具。支持横排和竖排、按页续录、刊本核字，以及导出 Word 和供二审核对的 PDF。

## 安装到 AI

把下面这句话发给能运行终端的 AI 助手。

> 请从 https://github.com/yangfanggeihahaha-art/newspaper 安装 Newspaper V 1.0 技能，技能名是 `union-manuscript-review`。保留完整的 `SKILL.md`、`assets/`、`references/`、`scripts/` 和 `agents/`，并确认技能能被发现。

也可以在目标项目用 Node.js 和 Git 安装到 Codex。

```sh
npx skills add https://github.com/yangfanggeihahaha-art/newspaper --skill union-manuscript-review -a codex -y --copy
```

安装后可在新会话中输入 `$union-manuscript-review`，附上原稿和页码。上面的命令安装到当前项目。跨项目使用可加 `--global`。[安装器文档](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)

WorkBuddy 用户可下载[技能 ZIP](https://github.com/yangfanggeihahaha-art/newspaper/releases/download/v1.0.0/newspaper-skill-v1.0.0.zip)，在「专家·技能·连接器 → 技能 → 添加技能 → 上传技能」导入整个 ZIP。[WorkBuddy 技能文档](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)

## 快速开始

1. 点击 GitHub 上的 **Code → Download ZIP**，解压后双击 `assets/review-editor.html`，用 Edge 或 Chrome 打开。
2. 在校对台导入已有校对 HTML，或同时选中逐格 JSON 和对应页图。也可以选择「PDF 几何切分」，用内置的固定版式模板准备新材料。
3. 在原稿旁录字、改字并标记疑字。点「保存带素材的 HTML」保留进度，之后可用同一文件续校。

校对台在浏览器本机处理原稿。PDF 几何切分负责定位和裁图，识字由人工或另行选用的工具完成。

## AI 技能与命令行

- [SKILL.md](SKILL.md) 是技能入口。把包含该文件和同级目录的完整文件夹交给支持技能的 AI 工具使用。机器标识为 `union-manuscript-review`。
- 报刊横排和竖排均按篇先查刊本。刊本用来核字，录文和格位以原稿为准。详见[刊本检索](references/edition-search.md)。
- 命令行使用 Python。安装依赖后查看可用子命令。

```sh
python -m pip install -r requirements.txt
python scripts/review_materials.py --help
python scripts/review_materials.py prepare --help
```

需要机构专用 Word 模板或字体时，请在本机使用有权使用的副本。[排版说明](references/union-word.md)

## 许可

原包署名杨昊。项目原创代码与文档采用 [MIT](LICENSE)。编辑器内置的 Mozilla PDF.js 4.10.38 采用 Apache-2.0，许可文本随 HTML 提供。
