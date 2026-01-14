#!/usr/bin/env python3
"""
模块化角色生成系统
支持立绘 (Tachie) 和 CG 两种模式

使用方法:
    # 立绘 (透明背景 + 表情差分)
    python modular_generator.py --mode tachie --char sakura --outfit school_uniform
    
    # CG (场景)
    python modular_generator.py --mode cg --char sakura --outfit nude --scene missionary
    
    # 列出所有可用配置
    python modular_generator.py --list
"""

import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Any

# 导入底层生成器
sys.path.insert(0, str(Path(__file__).parent))
from nai_generator import (
    generate_image,
    apply_emotion,
    remove_background,
    generate_multi_character,
    UC_PRESETS,
    QUALITY_TAGS,
    get_uc,
    merge_uc
)
from personality_v4 import PersonalityEngineV4

# ============================================================
# 配置加载
# ============================================================

if getattr(sys, 'frozen', False):
    # Running as compiled executable
    CONFIG_DIR = Path(sys.executable).parent / "config"
else:
    # Running as script
    CONFIG_DIR = Path(__file__).parent / "config"


def load_config() -> Dict[str, Dict]:
    """加载所有配置文件"""
    config = {}
    
    for name in ["characters", "outfits", "scenes"]:
        filepath = CONFIG_DIR / f"{name}.json"
        if filepath.exists():
            with open(filepath, "r", encoding="utf-8") as f:
                config[name] = json.load(f)
        else:
            print(f"警告: 配置文件不存在 {filepath}")
            config[name] = {}
    
    return config

def verify_configs(config: Dict[str, Dict], config_dir: Path) -> bool:
    """
    执行配置验证
    
    1. Schema 验证: 检查必须字段
    2. 引用完整性: 检查表情ID引用
    """
    is_valid = True
    print("\n" + "="*50)
    print("开始配置验证")
    print("="*50)

    # 1. Schema 验证
    
    # 验证 Characters
    if "characters" in config:
        print("\n[验证 Characters Schema]")
        for char_id, char_data in config["characters"].items():
            if char_id.startswith("_"): continue
            
            if "base" not in char_data and "appearance" not in char_data:
                print(f"[ERROR] Character '{char_id}' 缺少 'base' 或 'appearance' 字段")
                is_valid = False
                continue
                
            base = char_data.get("base", char_data.get("appearance", {}))
            # 验证 base 中的必须字段
            required_fields = ["hair", "eyes", "skin", "body"]
            for field in required_fields:
                if field not in base:
                    print(f"[ERROR] Character '{char_id}' base/appearance 缺少 '{field}' 字段")
                    is_valid = False
            
            # 验证 name
            if "name" not in char_data:
                print(f"[WARNING] Character '{char_id}' 缺少 'name' 字段")

    # 验证 Outfits
    if "outfits" in config:
        print("\n[验证 Outfits Schema]")
        for outfit_id, outfit_data in config["outfits"].items():
            if outfit_id.startswith("_"): continue
            
            if "tags" not in outfit_data:
                print(f"[ERROR] Outfit '{outfit_id}' 缺少 'tags' 字段")
                is_valid = False

    # 验证 Scenes
    if "scenes" in config:
        print("\n[验证 Scenes Schema]")
        for scene_id, scene_data in config["scenes"].items():
            if scene_id.startswith("_"): continue
            
            required_fields = ["scene_composition", "framing", "background"]
            for field in required_fields:
                if field not in scene_data:
                    print(f"[ERROR] Scene '{scene_id}' 缺少 '{field}' 字段")
                    is_valid = False

    # 2. 引用完整性验证
    print("\n[验证 引用完整性]")
    try:
        # 加载引用文件
        personalities_path = config_dir / "personalities.json"
        traits_path = config_dir / "traits.json"
        expressions_path = config_dir / "expressions.json"
        
        personalities = {}
        traits = {}
        expressions = {}
        
        if personalities_path.exists():
            with open(personalities_path, "r", encoding="utf-8") as f:
                personalities = json.load(f).get("personalities", {})
        
        if traits_path.exists():
            with open(traits_path, "r", encoding="utf-8") as f:
                traits = json.load(f).get("traits", {})
                
        if expressions_path.exists():
            with open(expressions_path, "r", encoding="utf-8") as f:
                expressions = json.load(f).get("expressions", {})
                
        valid_expr_ids = set(expressions.keys())
        
        # 检查 Personalities 中的引用
        for p_id, p_data in personalities.items():
            if p_id.startswith("_"): continue
            
            # 检查 slots
            slots = p_data.get("slots", {})
            for slot_name, expr_id in slots.items():
                if expr_id not in valid_expr_ids:
                    print(f"[WARNING] Personality '{p_id}' slot '{slot_name}' 引用了无效表情 '{expr_id}'")
            
            # 检查 corruption_variants
            variants = p_data.get("corruption_variants", {})
            for v_name, expr_id in variants.items():
                 if expr_id not in valid_expr_ids:
                    print(f"[WARNING] Personality '{p_id}' variant '{v_name}' 引用了无效表情 '{expr_id}'")
            
            # 检查 override
            overrides = p_data.get("override", {})
            for slot_name, expr_id in overrides.items():
                 if expr_id not in valid_expr_ids:
                    print(f"[WARNING] Personality '{p_id}' override '{slot_name}' 引用了无效表情 '{expr_id}'")

        # 检查 Traits 中的引用
        for t_id, t_data in traits.items():
            if t_id.startswith("_"): continue
            
            # 检查 override
            overrides = t_data.get("override", {})
            for slot_name, expr_id in overrides.items():
                 if expr_id not in valid_expr_ids:
                    print(f"[WARNING] Trait '{t_id}' override '{slot_name}' 引用了无效表情 '{expr_id}'")
                    
    except Exception as e:
        print(f"[ERROR] 引用检查执行失败: {e}")
        return False

    if is_valid:
        print("\n[SUCCESS] 验证通过！配置看起来没有问题。")
    else:
        print("\n[FAILURE] 验证失败！请修复上述错误。")
        
    return is_valid

# ============================================================
# Prompt 构建 (遵循官方顺序)
# ============================================================

# 注意: 通用质量标签 (masterpiece, best quality) 和 通用 UC 预设
# 已在 nai_generator.py 中全局定义，此处只需定义额外的 UC 增量

# 额外的解剖学修正 UC (在 nai_generator 的 UC_PRESETS 基础上追加)
ANATOMY_UC_EXTRA = "bad anatomy, bad hands, bad feet, bad legs, extra limbs, missing limbs, fused bodies, extra digits, fewer digits, mutated hands, poorly drawn hands, malformed limbs, mutation, deformed, glitch, blurry, blurry background, 3d, cgi"

# ============================================================
# 坐标转换 (5x5 网格 -> API 坐标)
# ============================================================

def grid_to_coords(grid_str: str) -> Dict[str, float]:
    """
    将 5x5 网格坐标转换为 API 坐标格式
    
    网格格式: "A1" 到 "E5" (A-E 列, 1-5 行)
    - A1=左上, E1=右上, C3=正中心, A5=左下, E5=右下
    
    API 格式: {"x": 0.0-1.0, "y": 0.0-1.0}
    
    Args:
        grid_str: 网格坐标字符串，如 "C3", "B2", "D4"
        
    Returns:
        API 格式的坐标字典 {"x": float, "y": float}
    """
    if not grid_str or len(grid_str) < 2:
        return {"x": 0.5, "y": 0.5}  # 默认居中
    
    # 解析列 (A-E) 和行 (1-5)
    col = grid_str[0].upper()
    try:
        row = int(grid_str[1])
    except ValueError:
        return {"x": 0.5, "y": 0.5}
    
    # 列映射: A=0.1, B=0.3, C=0.5, D=0.7, E=0.9
    col_map = {'A': 0.1, 'B': 0.3, 'C': 0.5, 'D': 0.7, 'E': 0.9}
    x = col_map.get(col, 0.5)
    
    # 行映射: 1=0.1, 2=0.3, 3=0.5, 4=0.7, 5=0.9
    row_map = {1: 0.1, 2: 0.3, 3: 0.5, 4: 0.7, 5: 0.9}
    y = row_map.get(row, 0.5)
    
    return {"x": x, "y": y}

def build_character_tags(char_data: Dict, outfit_data: Optional[Dict] = None, force_nsfw: bool = False) -> str:
    """
    按官方顺序构建角色标签: Hair → Eyes → Skin → Body
    
    Args:
        outfit_data: 用于判断是否显示敏感特征 (如 pubic hair)
        force_nsfw: 如果为 True，即使服装不暴露也保留敏感特征 (用于 H 场景)
    """
    base = char_data.get("base", {})
    appearance = char_data.get("appearance", {})
    parts = []
    
    # 定义暴露服装关键词
    revealing_keywords = ["nude", "swimsuit", "underwear", "bikini", "leotard", "lingerie", "naked", "micro bikini"]
    is_revealing = force_nsfw
    
    if outfit_data and not is_revealing:
        outfit_tags = outfit_data.get("tags", "").lower()
        if any(k in outfit_tags for k in revealing_keywords):
            is_revealing = True
            
    for key in ["hair", "eyes", "skin", "body"]:
        val = None
        if key in base and base[key]:
            val = base[key]
        elif key in appearance and appearance[key]:
            val = appearance[key]
            
        if val:
            # Handle list format (new structure)
            if isinstance(val, list):
                val = ", ".join(val)
                
            # 智能过滤 Pubic Hair (它可能出现在 hair 或 body 字段中)
            if "pubic hair" in val:
                 # 只有当服装暴露时才保留 Pubic Hair
                 if not is_revealing:
                     # 移除 pubic hair 相关标签 (包含 "no pubic hair")
                     tags = val.split(",")
                     filtered_tags = [t.strip() for t in tags if "pubic hair" not in t.strip()]
                     val = ", ".join(filtered_tags)
            
            if val:
                parts.append(val)
    return ", ".join(parts)

def build_tachie_prompt(char_data: Dict, outfit_data: Dict) -> str:
    """
    构建立绘 Prompt
    顺序: Quality → Subject → Framing → Hair → Eyes → Skin → Body → Outfit → Background
    """
    
    # 2. Framing
    framing = "upper body, facing viewer"
    if "nude" in outfit_data.get("tags", ""):
        framing = "cowboy shot, facing viewer, nsfw"
        
    parts = [
        # 0. Quality
        "masterpiece, best quality",
        # 1. Subject
        "1girl, solo",
        # 2. Framing
        framing,
        # 3-6. Character (Hair → Eyes → Skin → Body)
        build_character_tags(char_data, outfit_data),
        # 7. Outfit
        outfit_data.get("tags", ""),
        # 8. Background (立绘用简单背景便于抠图)
        "{{{simple background}}}, {{{white background}}}"
    ]
    return ", ".join(filter(None, parts))

def build_cg_prompt(char_data: Dict, outfit_data: Dict, scene_data: Dict) -> str:
    """
    构建 CG Prompt
    顺序: Quality → Composition → Framing → Hair → Eyes → Skin → Body → Outfit → Expression → Background
    """
    # Is this an NSFW scene?
    is_nsfw = "nsfw" in scene_data.get("scene_composition", "").lower()

    parts = [
        # 0. Quality
        "masterpiece, best quality",
        # 1. Scene composition (包含 subject)
        scene_data.get("composition", ""),
        # 2. Framing
        scene_data.get("framing", ""),
        # 3-6. Character
        build_character_tags(char_data, outfit_data, force_nsfw=is_nsfw),
        # 7. Outfit
        outfit_data.get("tags", ""),
        # 8. Expression
        scene_data.get("expression", ""),
        # 9. Background
        scene_data.get("background", "")
    ]
    return ", ".join(filter(None, parts))

def build_uc(char_data: Dict, outfit_data: Dict, scene_data: Optional[Dict] = None, use_anatomy_fix: bool = True) -> str:
    """
    构建 UC (负面提示词)
    
    注意: nai_generator.py 中的 generate_image/generate_multi_character 会自动使用 UC_PRESETS
    此函数只负责构建额外的 UC 增量 (角色/服装/场景专用)
    
    Args:
        char_data: 角色数据
        outfit_data: 服装数据
        scene_data: 场景数据 (可选, 仅 CG 模式)
        use_anatomy_fix: 是否使用解剖学修正 UC
    
    Returns:
        额外的 UC 字符串 (会与 UC_PRESETS 合并)
    """
    parts = []
    
    # 解剖学修正 UC (可选)
    if use_anatomy_fix:
        parts.append(ANATOMY_UC_EXTRA)
    
    # 角色专用 UC (如排除其他眼睛/头发颜色)
    if char_data.get("uc_extra"):
        parts.append(char_data["uc_extra"])
    
    # 服装专用 UC
    if outfit_data.get("uc_extra"):
        parts.append(outfit_data["uc_extra"])
    
    # 场景专用 UC (仅 CG)
    if scene_data:
        # 标准字段: uc_extra
        if scene_data.get("uc_extra"):
            parts.append(scene_data["uc_extra"])
        # 旧字段兼容: global_uc
        elif scene_data.get("global_uc"):
            parts.append(scene_data["global_uc"])
    
    return ", ".join(filter(None, parts))

# ============================================================
# 生成函数
# ============================================================

def generate_tachie(
    token: str,
    char_data: Dict,
    outfit_data: Dict,
    emotions: Optional[List[Dict]] = None,
    output_dir: Optional[Path] = None,
    width: int = 832,
    height: int = 1216,
    remove_bg: bool = True,
    custom_prompt: str = None,
    custom_uc: str = None,
    base_img_path: str = None,
    scale: float = 6.0
) -> tuple[List[Path], str, str]:
    """
    生成立绘
    
    Args:
        remove_bg: 是否去除背景
        custom_prompt: 如果提供，将直接使用此 Prompt (忽略 char/outfit 构建)
        custom_uc: 如果提供，将直接使用此 UC (忽略 char/outfit 构建)
        base_img_path: 如果提供，将跳过基础图生成，直接使用此图片生成表情差分
    
    Returns:
        (保存的文件路径列表, 使用的Prompt, 使用的UC)
    """
    if output_dir is None:
        if getattr(sys, 'frozen', False):
             output_dir = Path(sys.executable).parent / "output_tachie"
        else:
             output_dir = Path(__file__).parent / "output_tachie"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    char_name = char_data.get("name", "unknown")
    outfit_name = outfit_data.get("name", "unknown")
    
    if custom_prompt:
        prompt = custom_prompt
    else:
        prompt = build_tachie_prompt(char_data, outfit_data)
        
    if custom_uc:
        uc = custom_uc
    else:
        uc = build_uc(char_data, outfit_data)
    
    print(f"\n{'='*50}")
    print(f"生成立绘: {char_name} - {outfit_name}")
    print(f"{'='*50}")
    print(f"Prompt: {prompt}")
    print(f"UC: {uc}")
    
    saved_files = []
    base_path = None

    # 如果没有提供基础图，或者明确要求生成(隐含在逻辑里：如果不传 base_img_path 就生成)
    if not base_img_path:
        # 生成基础图
        print("\n[1/N] 生成基础立绘...")
        img_data, seed, metadata = generate_image(
            token=token,
            prompt=prompt,
            negative_prompt=uc,
            width=width,
            height=height,
            scale=scale
        )
        
        # 去除背景
        if remove_bg:
            print("  去除背景 (isnet-anime)...")
            img_data = remove_background(img_data)
        
        # 保存基础图
        base_path = output_dir / f"{char_name}_{outfit_name}_base_{timestamp}.png"
        with open(base_path, 'wb') as f:
            f.write(img_data)
            
        # 保存 Metadata
        meta_path = base_path.with_suffix(".json")
        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)
            
        print(f"  [OK] 已保存: {base_path.name}")
        print(f"  [LOG] Prompt日志: {meta_path.name}")
        saved_files.append(base_path)
    else:
        base_path = Path(base_img_path)
        print(f"使用现有基础图: {base_path}")
    
    # 生成表情差分
    if emotions:
        # 用于 Emotion API 的角色特征 (眼睛 + 头发颜色)
        # Handle both 'base' (legacy) and 'appearance' (new) structures
        if 'base' in char_data:
             base_data = char_data['base']
             eyes = base_data.get('eyes', '')
             if isinstance(base_data.get('hair', ''), list):
                 hair_tags = base_data.get('hair', [])
             else:
                 hair_tags = base_data.get('hair', '').split(',')
        else:
             base_data = char_data.get('appearance', {})
             eyes = base_data.get('eyes', '')
             if isinstance(eyes, list):
                 eyes = ", ".join(eyes)
             
             hair_tags = base_data.get('hair', [])
             if isinstance(hair_tags, str):
                 hair_tags = hair_tags.split(',')

        # 从 hair 字段提取颜色 (查找包含颜色词的 tag)
        hair_color = ''
        color_words = ['pink', 'black', 'white', 'blonde', 'brown', 'red', 'blue', 'purple', 'silver', 'green', 'orange', 'gray', 'grey']
        for tag in hair_tags:
            tag = tag.strip()
            if any(color in tag.lower() for color in color_words):
                hair_color = tag
                break
        
        char_features = f"{eyes}, {hair_color}" if hair_color else eyes
        
        # [Fix] 增加对特性/饰品的保留 (Glasses, Facial Marks, etc.)
        # 从 body 和 hair 以及 outfit tags 中查找关键面部特征
        body_tags_str = ""
        if 'base' in char_data and 'body' in char_data['base']:
             body_tags_str = char_data['base']['body']
        elif 'appearance' in char_data and 'body' in char_data['appearance']:
             body_val = char_data['appearance']['body']
             body_tags_str = ", ".join(body_val) if isinstance(body_val, list) else str(body_val)
             
        all_tags = (body_tags_str + "," + outfit_data.get('tags', '')).lower()
        keep_tags = ["glasses", "eyepatch", "mask", "blindfold", "facial mark", "beauty mark", "mole", "scar", "bandage"]
        found_features = [t for t in keep_tags if t in all_tags]
        if found_features:
            char_features += ", " + ", ".join(found_features)

        print(f"  角色特征(锁定): {char_features}")
        
        for i, emo in enumerate(emotions, 2):
            emo_name = emo.get("name", f"emotion_{i}")
            emo_prompt = f"{emo.get('prompt', '')}, {char_features}"
            
            print(f"\n[{i}/{len(emotions)+1}] 生成表情: {emo_name}...")
            
            try:
                # apply_emotion 需要 image_path，使用基础图路径
                emo_img, emo_metadata = apply_emotion(
                    token=token,
                    image_path=str(base_path),
                    mood=emo.get("mood", "neutral"),
                    prompt=emo_prompt,
                    defry=emo.get("defry", 0)
                )
                
                # 去除背景
                if remove_bg:
                    emo_img = remove_background(emo_img)
                
                emo_path = output_dir / f"{char_name}_{outfit_name}_{emo_name}_{timestamp}.png"
                with open(emo_path, 'wb') as f:
                    f.write(emo_img)
                
                # 保存 Emotion Metadata
                emo_meta_path = emo_path.with_suffix(".json")
                with open(emo_meta_path, 'w', encoding='utf-8') as f:
                    json.dump(emo_metadata, f, indent=2, ensure_ascii=False)

                print(f"  [OK] 已保存: {emo_path.name}")
                saved_files.append(emo_path)
            except Exception as e:
                print(f"  [ERROR] 失败: {e}")
    
    return saved_files, prompt, uc

def get_locked_char_features(char_data: Dict, outfit_data: Dict) -> str:
    """获取需要强制锁定的角色特征 (如眼镜、面纹)"""
    # Handle both 'base' (legacy) and 'appearance' (new) structures
    if 'base' in char_data:
         eyes = char_data['base'].get('eyes', '')
         hair_color = char_data['base'].get('hair', '')
    else:
         base_data = char_data.get('appearance', {})
         eyes = base_data.get('eyes', '')
         if isinstance(eyes, list): eyes = ", ".join(eyes)
         
         hair_vals = base_data.get('hair', [])
         hair_color = ", ".join(hair_vals) if isinstance(hair_vals, list) else str(hair_vals)
    if "," in hair_color: # Extract just the color if complex
         pass # Actually hair string is usually full tags.
    
    # 基础特征
    # char_features = f"{eyes}, {hair_color}" 
    # 上面这种方式可能重复，通常 eyes 就在 base 里。这里我们只提取必须的。
    # 根据 generate_tachie 的逻辑:
    char_features = eyes # Eyes is mandatory lock for emotion consistency
    
    # [Fix] 增加对特性/饰品的保留 (Glasses, Facial Marks, etc.)
    body_tags_str = ""
    if 'base' in char_data and 'body' in char_data['base']:
            body_tags_str = char_data['base']['body']
    elif 'appearance' in char_data and 'body' in char_data['appearance']:
            body_val = char_data['appearance']['body']
            body_tags_str = ", ".join(body_val) if isinstance(body_val, list) else str(body_val)
            
    all_tags = (body_tags_str + "," + outfit_data.get('tags', '')).lower()
    keep_tags = ["glasses", "eyepatch", "mask", "blindfold", "facial mark", "beauty mark", "mole", "scar", "bandage"]
    found_features = [t for t in keep_tags if t in all_tags]
    if found_features:
        char_features += ", " + ", ".join(found_features)
        
    return char_features

def preview_cg_prompts(
    char_data: Dict,
    outfit_data: Dict,
    scene_data: Dict
) -> Dict[str, str]:
    """
    预览 CG Prompts
    Returns:
        {
            "base_prompt": str,
            "girl_prompt": str,
            "boy_prompt": str,
            "uc": str
        }
    """
    # ============================================================
    # 1. 使用 PersonalityEngine 生成符合性格的 H 表情
    # ============================================================
    engine = PersonalityEngineV4(CONFIG_DIR)
    personality = char_data.get("personality", "average")
    traits = char_data.get("traits", [])
    
    # 获取高潮表情
    climax_expr = engine.get_climax_expression(personality, traits)
    personality_prompt = climax_expr.get("prompt", "")
    
    # 获取锁定特征 (眼镜、面纹等)
    locked_features = get_locked_char_features(char_data, outfit_data)
    
    # ============================================================
    # 2. 构建 Scene Composition (Base Prompt)
    # ============================================================
    # 格式: Quality + 场景类型 + 角色数量 + 关系 + 背景 + 构图
    scene_composition = scene_data.get('scene_composition', '')
    framing = scene_data.get('framing', '')
    background = scene_data.get('background', '')
    
    base_prompt = ", ".join(filter(None, ["masterpiece, best quality", scene_composition, background, framing]))
    
    # ============================================================
    # 3. 构建角色 Prompts
    # ============================================================
    characters_config = scene_data.get('characters', {})
    
    character_prompts = {} # Store prompts by key/role name for reference

    for role_key, char_config in characters_config.items():
        role_prompt = ""
        action_tags = char_config.get('action_tags', '')

        if role_key == 'girl' or role_key.startswith('girl_'):
             # 场景基础表情 + 性格表情 + 锁定特征
            expression_base = char_config.get('expression_base', '')
            final_expression = ", ".join(filter(None, [expression_base, personality_prompt, locked_features]))
            
            # Is this an NSFW scene?
            is_nsfw = "nsfw" in scene_data.get("scene_composition", "").lower()

            # 构建完整的 Girl Prompt
            role_prompt = ", ".join(filter(None, [
                "girl",
                build_character_tags(char_data, outfit_data, force_nsfw=is_nsfw),
                outfit_data.get('tags', ''),
                action_tags,
                final_expression
            ]))
        
        elif role_key == 'boy' or role_key.startswith('boy_'):
            # Boy Prompt: 使用 "boy" 而非 "1boy" (官方规范)
            role_prompt = ", ".join(filter(None, [
                "boy",
                "faceless male",
                "short hair",
                "muscular body",
                action_tags
            ]))
        
        else:
             # Unknown role (e.g. monster, tentacle), use raw config or simple fallback
             role_prompt = action_tags 
        
        character_prompts[f"{role_key}_prompt"] = role_prompt

    # For backward compatibility in return dict
    girl_prompt = character_prompts.get("girl_prompt", "")
    boy_prompt = character_prompts.get("boy_prompt", "")

    # ============================================================
    # 4. 构建 UC (Undesired Content)
    # ============================================================
    # 合并: 解剖学修正 + 角色专用 + 服装专用 + 场景专用
    uc = build_uc(char_data, outfit_data, scene_data)

    return {
        "base_prompt": base_prompt,
        "girl_prompt": girl_prompt,
        "boy_prompt": boy_prompt,
        **character_prompts, # Unpack all dynamic prompts
        "uc": uc
    }

def generate_cg(
    token: str,
    char_data: Dict,
    outfit_data: Dict,
    scene_data: Dict,
    output_dir: Optional[Path] = None,
    width: int = 1216,
    height: int = 832,
    custom_base_prompt: str = None,
    custom_girl_prompt: str = None,
    custom_boy_prompt: str = None,
    custom_uc: str = None,
    scale: float = 6.0
) -> tuple[Path, Dict[str, str]]:
    """
    生成 CG (不去除背景)
    
    遵循 NAI V4 多角色生成规范:
    - Scene Composition: 通用场景描述 + 背景 + 构图
    - Character Prompt: 角色DNA + 动作标签 + 表情
    - 使用 source#/target#/mutual# 动作前缀
    - 使用 5x5 网格坐标 (A1-E5)
    
    Returns:
        (filepath, used_prompts_dict)
    """
    if output_dir is None:
        if getattr(sys, 'frozen', False):
             output_dir = Path(sys.executable).parent / "output_cg"
        else:
             output_dir = Path(__file__).parent / "output_cg"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    char_name = char_data.get("name", "unknown")
    outfit_name = outfit_data.get("name", "unknown")
    scene_name = scene_data.get("name", "unknown")
    
    # 获取默认 Prompts
    default_prompts = preview_cg_prompts(char_data, outfit_data, scene_data)
    
    base_prompt = custom_base_prompt if custom_base_prompt else default_prompts["base_prompt"]
    girl_prompt = custom_girl_prompt if custom_girl_prompt else default_prompts["girl_prompt"]
    boy_prompt = custom_boy_prompt if custom_boy_prompt else default_prompts["boy_prompt"]
    uc = custom_uc if custom_uc else default_prompts["uc"]
    
    characters = []
    characters_config = scene_data.get('characters', {})
    
    # 重新组装 characters 列表 (主要是为了 coordinate 和 individual UC)
    # 注意：如果使用了 custom prompt，我们仍然需要 coordinates 和 individual UC
    # 如果 custom prompt 为空但 config 里有，就用 config 的；如果 custom prompt 给了，就用 custom 的
    
    for role_key, role_config in characters_config.items():
        center = grid_to_coords(role_config.get('centers', 'C3'))
        
        # Determine prompt content
        # Check if custom prompt exists for this role (not fully supported for distinct dynamic roles yet via CLI args, but prepared)
        # Fallback to default generated prompt
        role_prompt_key = f"{role_key}_prompt"
        char_prompt = default_prompts.get(role_prompt_key, "")

        # Override with custom prompts for standard roles
        if role_key == "girl" and custom_girl_prompt:
             char_prompt = custom_girl_prompt
        elif role_key == "boy" and custom_boy_prompt:
             char_prompt = custom_boy_prompt

        # Determine UC
        char_uc = role_config.get('uc', '')
        if not char_uc:
            if role_key.startswith('girl'):
                 char_uc = "male, 1boy, mutated hands, bad anatomy"
            elif role_key.startswith('boy'):
                 char_uc = "female, 1girl, breasts, long hair, skirt"
            else:
                 char_uc = "bad anatomy, mutated"

        characters.append({
            "prompt": char_prompt,
            "uc": char_uc,
            "center": center
        })
    
    # ============================================================
    # 5. 调用 API 生成图片
    # ============================================================
    print(f"\n{'='*60}")
    print(f"生成CG (NAI V4 Multi-Char): {char_name} - {outfit_name} - {scene_name}")
    print(f"{'='*60}")
    print(f"Scene Composition: {base_prompt[:80]}...")
    for i, char in enumerate(characters):
        print(f"Character {i+1}: {char['prompt'][:60]}...")
        print(f"  Center: {char['center']}")
    print(f"Global UC: {uc[:60]}...")
    
    print("\n生成中...")
    img_data, seed, metadata = generate_multi_character(
        token=token,
        base_prompt=base_prompt,
        characters=characters,
        negative_prompt=uc,
        width=width,
        height=height,
        use_coords=True,  # 启用位置控制
        scale=scale
    )
    
    # CG 不去除背景
    filepath = output_dir / f"{char_name}_{outfit_name}_{scene_name}_{timestamp}.png"
    with open(filepath, 'wb') as f:
        f.write(img_data)
    
    # 保存 Metadata
    meta_path = filepath.with_suffix(".json")
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        
    print(f"[OK] 已保存: {filepath}")
    print(f"[LOG] Prompt日志: {meta_path}")
    print(f"Seed: {seed}")
    
    used_prompts = {
        "base_prompt": base_prompt,
        "girl_prompt": girl_prompt,
        "boy_prompt": boy_prompt,
        "uc": uc
    }
    
    return filepath, used_prompts

# ============================================================
# CLI
# ============================================================

def list_configs(config: Dict):
    """列出所有可用配置"""
    print("\n" + "="*50)
    print("可用配置")
    print("="*50)
    
    print("\n【角色 (characters)】")
    for key, val in config["characters"].items():
        if key.startswith("_"):
            continue
        print(f"  {key}: {val.get('name', key)}")
    
    print("\n【服装 (outfits)】")
    for key, val in config["outfits"].items():
        if key.startswith("_"):
            continue
        print(f"  {key}: {val.get('name', key)}")
    
    print("\n【场景 (scenes)】")
    for key, val in config["scenes"].items():
        if key.startswith("_"):
            continue
        scene_type = val.get("type", "cg")
        print(f"  {key}: {val.get('name', key)} [{scene_type}]")

def main():
    parser = argparse.ArgumentParser(description="模块化角色生成系统")
    parser.add_argument("--mode", choices=["tachie", "cg"], help="生成模式")
    parser.add_argument("--char", type=str, help="角色ID")
    parser.add_argument("--outfit", type=str, help="服装ID")
    parser.add_argument("--scene", type=str, help="场景ID (仅CG模式)")
    parser.add_argument("--list", action="store_true", help="列出所有可用配置")
    parser.add_argument("--emotions", action="store_true", help="生成全部表情差分 (仅立绘模式)")
    parser.add_argument("--personality", type=str, help="覆盖角色基底性格 (e.g. genki, mesugaki)")
    parser.add_argument("--traits", nargs='+', help="添加性格特性 (e.g. hentai sadist)")
    parser.add_argument("--output-dir", type=str, help="自定义输出目录")
    parser.add_argument("--use-dims", type=str, choices=["true", "false"], default="true",
                        help="是否使用维度驱动 (true=方案B, false=方案A) [v2.0]")
    parser.add_argument("--v4", action="store_true", help="使用 v4.0 完整版 (堕落阶段+特性修正) [DEFAULT]")
    parser.add_argument("--random", action="store_true", help="使用随机生成器创建角色 (Phase 5)")
    parser.add_argument("--verify", action="store_true", help="执行配置完整性验证")
    
    args = parser.parse_args()
    
    # 加载配置
    config = load_config()
    
    # 执行验证
    if args.verify:
        if not verify_configs(config, CONFIG_DIR):
            sys.exit(1)
        return

    # 列出配置
    if args.list:
        list_configs(config)
        return
    
    # 验证参数
    if not args.mode:
        parser.print_help()
        return
    
    if not args.random and args.char not in config["characters"]:
        print(f"错误: 未知角色 '{args.char}'")
        print(f"可用角色: {', '.join(config['characters'].keys())}")
        return
    
    if args.outfit not in config["outfits"]:
        print(f"错误: 未知服装 '{args.outfit}'")
        print(f"可用服装: {', '.join(config['outfits'].keys())}")
        return
    
    if args.mode == "cg" and args.scene not in config["scenes"]:
        print(f"错误: 未知场景 '{args.scene}'")
        print(f"可用场景: {', '.join(k for k in config['scenes'].keys() if not k.startswith('_'))}")
        return
    
    # 获取 token
    token = os.environ.get("NAI_TOKEN", "")
    if not token:
        token_file = Path(__file__).parent / "nai_token.txt"
        if token_file.exists():
            token = token_file.read_text().strip()
    
    if not token:
        print("错误: 请设置 NAI_TOKEN 环境变量或创建 nai_token.txt")
        return
    
    # 获取数据
    if args.random:
        from random_generator import RandomCharacterGenerator
        print(f"\n{'='*50}")
        print("启动随机角色生成器 (Phase 5)...")
        print(f"{'='*50}")
        rng = RandomCharacterGenerator(CONFIG_DIR)
        char_data = rng.generate(personality=args.personality, forced_traits=args.traits)
        # 随机角色也可以有 ID，但这里主要用 data
        args.char = "random_" + char_data["name"]
    else:
        # 角色验证已在上面完成 (第 559 行)
        char_data = config["characters"][args.char]

    # 服装验证已在上面完成 (第 564 行)
    outfit_data = config["outfits"][args.outfit]
    
    # 自定义输出目录
    output_dir = Path(args.output_dir) if args.output_dir else None

    # 执行生成
    if args.mode == "tachie":
        emotions = None
        if args.emotions:
            # 确定性格 (CLI Override > Config > Default)
            personality_key = args.personality or char_data.get("personality", "pure")
            
            # 确定 Traits
            traits = char_data.get("traits", []).copy()
            if args.traits:
                traits.extend(args.traits)
            
            # 选择引擎版本 (v4 为默认)
            from personality_v4 import PersonalityEngineV4
            engine = PersonalityEngineV4(config_dir=CONFIG_DIR)
            print(f"[v4.0] 完整版: {personality_key} + {traits}")
            emotions = engine.get_full_emotion_list(personality_key, traits)
            
        generate_tachie(token, char_data, outfit_data, emotions, output_dir=output_dir)
    
    elif args.mode == "cg":
        scene_data = config["scenes"][args.scene]
        generate_cg(token, char_data, outfit_data, scene_data, output_dir=output_dir)


if __name__ == "__main__":
    main()
