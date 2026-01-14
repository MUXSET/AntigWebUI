# NAI V4 多角色生成规范

## 来源
https://docs.novelai.net/en/image/multiplecharacters

---

## 全局配置架构

### 配置层级
```
┌─────────────────────────────────────────────────────────────────┐
│                 nai_generator.py (底层 API)                      │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ 全局配置 (自动应用于所有生成请求):                            ││
│  │   • QUALITY_TAGS = "masterpiece, best quality"              ││
│  │   • UC_PRESETS = { "heavy": "...", "light": "...", ... }    ││
│  │   • DEFAULT_UC_PRESET = "heavy"                             ││
│  │                                                              ││
│  │ 辅助函数:                                                    ││
│  │   • get_uc(preset, extra_uc) - 获取完整 UC                  ││
│  │   • merge_uc(base_uc, extra_uc) - 合并 UC                   ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│               modular_generator.py (上层模块)                    │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ 只负责构建场景/角色相关内容:                                  ││
│  │   • base_prompt = 场景描述 (不含质量标签)                    ││
│  │   • character_prompts = 角色描述                            ││
│  │   • ANATOMY_UC_EXTRA = 解剖学修正 UC                        ││
│  │                                                              ││
│  │ ❌ 不添加 masterpiece, best quality (由底层自动添加)         ││
│  │ ❌ 不重复定义通用 UC (使用 nai_generator 的 UC_PRESETS)      ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
```

### 使用方式
```python
from nai_generator import generate_multi_character, get_uc, QUALITY_TAGS

# 构建 base_prompt (不含质量标签，由底层自动添加)
base_prompt = "1boy, 1girl, missionary, from above, on bed"

# 构建额外 UC (角色/场景专用)
extra_uc = "simple background, white background"

# 调用 API (质量标签和预设 UC 会自动添加)
img_data, seed = generate_multi_character(
    token=token,
    base_prompt=base_prompt,
    characters=[...],
    negative_prompt=extra_uc  # 会与预设 UC 合并
)
```

---

## 核心架构

### 1. Prompt 分离结构
- **Base Prompt**: 场景描述，**带数字**的主体标签 (如 `2girls`, `1boy 1girl`)
  - 注意: 质量标签 (`masterpiece, best quality`) 由底层 API 自动添加
- **Character Prompts**: 每个角色的独立描述，**不带数字**的主体标签 (如 `girl`, `boy`)

### 2. Base Prompt 内容
- 数字标签: `2girls`, `1boy 1girl` 等 (必须)
- 场景描述: `indoors`, `factory`, `night`, `bedroom` 等
- 视角: `from above`, `pov` 等
- ~~风格/质量: `aesthetic`, `best quality`, `masterpiece` 等~~ (由底层自动添加)

### 3. Character Prompt 格式
官方示例:
```
girl, purple eyes, short hair, smile, open mouth, ruffled blouse, red blouse, pleated skirt, blonde hair, green scarf, blunt bangs, blue skirt, medium skirt, small...
```

**关键规则**:
- ✅ 使用 `girl` 而不是 `1girl`
- ✅ 使用 `boy` 而不是 `1boy`
- 每个角色可以有独立的 Undesired Content

### 4. 角色排列顺序
- 遵循 **从上到下，从左到右** 方案
- 使用 `side-by-side` 时：第一个角色在左边，第二个在右边
- 可以通过上下箭头调整角色顺序

### 5. Position 控制 (5x5 网格)
```
     A    B    C    D    E
   ┌────┬────┬────┬────┬────┐
 1 │ A1 │ B1 │ C1 │ D1 │ E1 │
   ├────┼────┼────┼────┼────┤
 2 │ A2 │ B2 │ C2 │ D2 │ E2 │
   ├────┼────┼────┼────┼────┤
 3 │ A3 │ B3 │ C3 │ D3 │ E3 │
   ├────┼────┼────┼────┼────┤
 4 │ A4 │ B4 │ C4 │ D4 │ E4 │
   ├────┼────┼────┼────┼────┤
 5 │ A5 │ B5 │ C5 │ D5 │ E5 │
   └────┴────┴────┴────┴────┘
```

**注意**: Position 只是对模型的轻微建议，最好同时用自然语言加强 (如 `on left`, `on right`)

### 6. API 请求格式
```json
{
  "input": "masterpiece, best quality, 1boy, 1girl, ...",
  "model": "nai-diffusion-4-5-full",
  "parameters": {
    "v4_prompt": {
      "caption": {
        "base_caption": "masterpiece, best quality, 1boy, 1girl, missionary, from above, on bed",
        "char_captions": [
          {
            "char_caption": "girl, long hair, pink hair, green eyes, nude, ahegao",
            "centers": [{"x": 0.5, "y": 0.5}]
          },
          {
            "char_caption": "boy, faceless male, short hair, muscular body",
            "centers": [{"x": 0.5, "y": 0.5}]
          }
        ]
      },
      "use_coords": true,
      "use_order": true
    },
    "v4_negative_prompt": {
      "caption": {
        "base_caption": "lowres, bad quality, heterochromia...",
        "char_captions": [
          {"char_caption": "male, 1boy, mutated hands"},
          {"char_caption": "female, 1girl, breasts, long hair"}
        ]
      }
    }
  }
}
```

### 7. Undesired Content (UC) 技巧
- 如果角色特征泄露到其他角色，使用该角色的 Undesired Content 排除
- 例如：女孩的 UC 中添加 `male, 1boy` 防止男性特征
- 男孩的 UC 中添加 `female, 1girl, breasts` 防止女性特征

---

## UC 管理规范

### UC 预设 (在 nai_generator.py 中定义)

| 预设名 | 用途 | 内容 |
|--------|------|------|
| `heavy` | 默认，高质量 | lowres, artistic error, film grain, scan artifacts, worst quality, bad quality, jpeg artifacts, very displeasing, chromatic aberration, dithering, halftone, screentone, multiple views, logo, too many watermarks, negative space, blank page, heterochromia, mismatched pupils |
| `light` | 轻量级 | lowres, artistic error, scan artifacts, worst quality, bad quality, jpeg artifacts, multiple views, very displeasing, too many watermarks, negative space, blank page, heterochromia, mismatched pupils |
| `human` | 人物专用 | 包含 bad anatomy, glowing eyes 等 |
| `character` | 角色专用 | 最小化，只包含基本质量排除 |
| `none` | 无预设 | 空字符串 |

### 额外 UC (在 modular_generator.py 中定义)

```python
# 解剖学修正 UC (追加到预设基础上)
ANATOMY_UC_EXTRA = "bad anatomy, bad hands, bad feet, bad legs, extra limbs, missing limbs, fussed bodies, extra digits, fewer digits, mutated hands, poorly drawn hands, malformed limbs, mutation, deformed, glitch, blurry, blurry background, 3d, cgi"
```

### UC 合并流程
```
最终 UC = UC_PRESETS[preset] + ANATOMY_UC_EXTRA + 角色专用UC + 服装专用UC + 场景专用UC
```

---

## H-CG 动作标签规范

### 动作前缀 (Action Prefixes)

NAI V4 使用 `source#`/`target#`/`mutual#` 前缀来描述多角色间的互动关系：

| 前缀 | 含义 | 说明 |
|------|------|------|
| `source#` | 发起方 | 主动执行动作的角色 |
| `target#` | 承受方 | 被动接受动作的角色 |
| `mutual#` | 相互 | 双方同时进行的动作 |

### 常用 H-CG 动作标签示例

#### 性交动作
```
# 传教士位
Girl: target#sex, lying, on back, spread legs
Boy:  source#sex, male on top, missionary

# 后入位
Girl: target#sex, all fours, arched back
Boy:  source#sex, behind, grabbing hips

# 骑乘位
Girl: source#sex, sitting, straddling, girl on top
Boy:  target#sex, lying, on back
```

#### 口交动作
```
# 女方主动
Girl: source#fellatio, kneeling, licking penis, penis in mouth
Boy:  target#fellatio, standing, hand on head

# 69式 (双向)
Girl: mutual#oral, source#fellatio, target#cunnilingus
Boy:  mutual#oral, target#fellatio, source#cunnilingus
```

#### 其他常用
```
# 拥抱
mutual#hug, mutual#embrace

# 亲吻
source#kiss → target#kiss
mutual#kiss

# 乳交
Girl: source#paizuri, breast press
Boy:  target#paizuri

# 舔阴
Boy:  source#cunnilingus, between legs, licking pussy
Girl: target#cunnilingus, spread legs
```

### 坐标系统 (5x5 网格)

使用 `|centers:坐标` 格式指定角色位置：

```
     A    B    C    D    E
   ┌────┬────┬────┬────┬────┐
 1 │ A1 │ B1 │ C1 │ D1 │ E1 │  ← 上方
   ├────┼────┼────┼────┼────┤
 2 │ A2 │ B2 │ C2 │ D2 │ E2 │
   ├────┼────┼────┼────┼────┤
 3 │ A3 │ B3 │ C3 │ D3 │ E3 │  ← 中央
   ├────┼────┼────┼────┼────┤
 4 │ A4 │ B4 │ C4 │ D4 │ E4 │
   ├────┼────┼────┼────┼────┤
 5 │ A5 │ B5 │ C5 │ D5 │ E5 │  ← 下方
   └────┴────┴────┴────┴────┘
     ↑              ↑
    左侧          右侧
```

**常用位置组合**：
- 传教士: Girl=C3, Boy=C2
- 后入: Girl=C3/D3, Boy=B3
- 骑乘: Girl=C3, Boy=C4
- 口交: Girl=C3, Boy=C1

### scenes.json 配置结构

```json
{
  "scene_id": {
    "name": "场景名称",
    "type": "cg",
    "scene_composition": "nsfw, 1boy, 1girl, hetero, sex, 动作描述",
    "framing": "from above, upper body, cinematic angle",
    "background": "on bed, bedroom, indoors",
    "characters": {
      "girl": {
        "centers": "C3",
        "action_tags": "target#sex, lying, on back, spread legs",
        "expression_base": "ahegao, blush, open mouth",
        "uc": "male, 1boy, standing"
      },
      "boy": {
        "centers": "C2",
        "action_tags": "source#sex, male on top, missionary",
        "uc": "female, 1girl, breasts, long hair"
      }
    },
    "global_uc": "simple background, white background, fused bodies"
  }
}
```

---

## 代码文件对应

| 文件 | 职责 |
|------|------|
| `nai_generator.py` | 底层 API 调用，全局配置 (质量标签、UC 预设) |
| `modular_generator.py` | 上层模块，场景/角色/服装相关逻辑，坐标转换 |
| `config/characters.json` | 角色定义 |
| `config/outfits.json` | 服装定义 |
| `config/scenes.json` | CG 场景定义 (使用新的 V2.0 格式) |