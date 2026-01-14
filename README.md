# NAI 角色生成器 WebUI (AntigWebUI)

基于 NovelAI API 的独立 WebUI，用于生成高质量的动漫角色立绘和场景图。

## 功能特性
- **立绘生成 (Tachie Generation)**: 生成带有表情差分的角色立绘，支持自动移除背景。
- **CG 生成 (CG Generation)**: 利用 NovelAI V4 模型生成包含多角色的复杂场景。
- **随机角色 (Random Character)**: 生成完全随机的角色设计。
- **性格引擎 (Personality Engine)**: 根据角色性格设定自动生成一致的面部表情。

## 安装与运行 (Windows)

1. **直接运行**:
   双击 `run.bat`。脚本会自动创建虚拟环境、安装依赖并启动 WebUI。

2. 在浏览器中打开显示的地址（通常是 `http://127.0.0.1:17861`）。

3. 在 WebUI 顶部的输入框中输入您的 **NovelAI API Token**。

## 手动安装
如果您想手动控制环境：
1. 安装依赖:
   ```bash
   pip install -r requirements.txt
   ```
2. 运行:
   ```bash
   python webui.py
   ```

## 配置说明
所有配置文件均位于 `config` 目录下：
- **角色定义**: `config/characters.json`
- **服装定义**: `config/outfits.json`
- **场景定义**: `config/scenes.json`
- **性格/表情**: `config/personalities.json`, `config/expressions.json`
