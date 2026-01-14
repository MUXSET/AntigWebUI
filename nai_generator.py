#!/usr/bin/env python3
"""
NovelAI V4.5 Image Generation Tool
支持 txt2img, Director Tools (Emotion, BG Removal) 生成表情差分图
"""

import requests
import json
import base64
import zipfile
import io
import os
import sys
import time
import random
from pathlib import Path
from datetime import datetime
from typing import Optional, Union, List

# ============================================================
# 全局配置 (API / 模型 / 质量标签 / UC 预设)
# 这些配置会自动应用于所有生成请求
# ============================================================

# API 端点
API_URL = "https://image.novelai.net/ai/generate-image"
AUGMENT_URL = "https://image.novelai.net/ai/augment-image"

# 默认模型
DEFAULT_MODEL = "nai-diffusion-4-5-full"

# 全局质量标签 - 自动添加到所有 prompt 开头
QUALITY_TAGS = "masterpiece, best quality"

# 可用的 Emotion Moods (Director Tools)
MOODS = [
    "neutral", "happy", "sad", "angry", "scared", "surprised",
    "tired", "excited", "nervous", "thinking", "confused", "shy",
    "disgusted", "smug", "bored", "laughing", "irritated", "aroused",
    "embarrassed", "worried", "love", "determined", "hurt", "playful"
]

# V4.5 UC 预设 - 通用负面提示词
# 这些预设会作为基础 UC，可以与额外的 UC 合并
UC_PRESETS = {
    "heavy": "lowres, artistic error, film grain, scan artifacts, worst quality, bad quality, jpeg artifacts, very displeasing, chromatic aberration, dithering, halftone, screentone, multiple views, logo, too many watermarks, negative space, blank page, heterochromia, mismatched pupils",
    "light": "lowres, artistic error, scan artifacts, worst quality, bad quality, jpeg artifacts, multiple views, very displeasing, too many watermarks, negative space, blank page, heterochromia, mismatched pupils",
    "human": "lowres, artistic error, film grain, scan artifacts, worst quality, bad quality, jpeg artifacts, very displeasing, chromatic aberration, dithering, halftone, screentone, multiple views, logo, too many watermarks, negative space, blank page, @_@, mismatched pupils, glowing eyes, bad anatomy, heterochromia",
    "character": "lowres, artistic error, worst quality, bad quality, jpeg artifacts, heterochromia, mismatched pupils, glowing eyes, multiple views",
    "none": ""
}

# 默认 UC 预设
DEFAULT_UC_PRESET = "heavy"


def merge_uc(base_uc: str, extra_uc: str = "") -> str:
    """
    合并基础 UC 和额外 UC
    
    Args:
        base_uc: 基础 UC (通常来自 UC_PRESETS)
        extra_uc: 额外的 UC (角色/服装/场景专用)
    
    Returns:
        合并后的 UC 字符串
    """
    parts = [p.strip() for p in [base_uc, extra_uc] if p and p.strip()]
    return ", ".join(parts)


def get_uc(preset: str = "heavy", extra_uc: str = "") -> str:
    """
    获取完整的 UC
    
    Args:
        preset: UC 预设名称 (heavy/light/human/character/none)
        extra_uc: 额外的 UC 增量
    
    Returns:
        完整的 UC 字符串
    """
    base_uc = UC_PRESETS.get(preset, UC_PRESETS.get(DEFAULT_UC_PRESET, ""))
    return merge_uc(base_uc, extra_uc)


def image_to_base64(image_path: str) -> str:
    """将图片文件转换为 base64"""
    with open(image_path, 'rb') as f:
        return base64.b64encode(f.read()).decode('utf-8')


def get_image_size(image_path: str) -> tuple:
    """获取图片尺寸"""
    from PIL import Image
    with Image.open(image_path) as img:
        return img.size


def remove_background(image_data: bytes) -> bytes:
    """使用 rembg (isnet-anime) 去除背景，返回透明背景的 PNG"""
    try:
        from rembg import remove, new_session
        from PIL import Image
        
        # 使用动漫专用模型
        session = new_session("isnet-anime")
        
        input_image = Image.open(io.BytesIO(image_data))
        output_image = remove(input_image, session=session)
        
        output_buffer = io.BytesIO()
        output_image.save(output_buffer, format='PNG')
        return output_buffer.getvalue()
    except ImportError:
        print("警告:未安装 rembg 或 PIL, 跳过去背景")
        return image_data
    except Exception as e:
        print(f"去背景失败: {e}")
        return image_data


def _extract_image(content: bytes) -> bytes:
    """从响应中提取图片"""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            for name in zf.namelist():
                if name.endswith('.png'):
                    return zf.read(name)
    except:
        if content[:8] == b'\x89PNG\r\n\x1a\n':
            return content
    raise Exception("无法解析响应数据")


def _post_with_retry(url: str, headers: dict, json_data: dict, task_name: str = "API Request") -> requests.Response:
    """
    带有重试机制的 POST 请求
    
    重试条件:
    - 网络异常 (ConnectionError, Timeout, etc.)
    - 状态码 5xx (服务器错误)
    - 状态码 429 (Too Many Requests)
    
    不重试条件:
    - 状态码 400 (Bad Request)
    - 状态码 401 (Unauthorized)
    
    策略:
    - 指数退避 (2s, 4s, 8s)
    - 最大重试 3 次
    """
    max_retries = 3
    
    for attempt in range(max_retries + 1):
        try:
            response = requests.post(url, headers=headers, json=json_data)
            
            # 检查状态码
            if response.status_code in [200, 201]:
                return response
            
            # 不可恢复的错误，直接抛出
            if response.status_code in [400, 401]:
                raise Exception(f"{task_name} Failed ({response.status_code}): {response.text[:200]}")
            
            # 需要重试的错误 (5xx, 429)
            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt < max_retries:
                    wait_time = 2 ** (attempt + 1)
                    print(f"[WARN] {task_name} Error {response.status_code}. Retrying in {wait_time}s... ({attempt + 1}/{max_retries})")
                    time.sleep(wait_time)
                    continue
                else:
                    raise Exception(f"{task_name} Failed after {max_retries} retries ({response.status_code}): {response.text[:200]}")
            
            # 其他错误
            raise Exception(f"{task_name} Unexpected Error {response.status_code}: {response.text[:200]}")
            
        except requests.exceptions.RequestException as e:
            # 网络层面的异常
            if attempt < max_retries:
                wait_time = 2 ** (attempt + 1)
                print(f"[WARN] {task_name} Network Error: {str(e)}. Retrying in {wait_time}s... ({attempt + 1}/{max_retries})")
                time.sleep(wait_time)
            else:
                raise Exception(f"{task_name} Failed after {max_retries} retries due to network error: {str(e)}")
    
    # Should not reach here
    raise Exception(f"{task_name} Unknown Error")


def generate_image(
    token: str,
    prompt: str,
    negative_prompt: str = "",
    width: int = 832,
    height: int = 1216,
    sampler: str = "k_euler_ancestral",
    noise_schedule: str = "karras",
    scale: float = 6.0,
    steps: int = 28,
    seed: int = -1,
    uc_preset: str = "heavy"
) -> tuple[bytes, int, dict]:
    """
    txt2img: 文字生成图片
    
    注意: 质量标签 (masterpiece, best quality) 会自动添加，无需在 prompt 中包含
    
    Returns:
        (图片数据, seed)
    """
    
    if seed == -1:
        seed = random.randint(0, 0xFFFFFFFF)
    
    # 检查是否已包含质量标签
    if "masterpiece" in prompt or "best quality" in prompt:
        full_prompt = prompt
    else:
        # 自动添加全局质量标签
        full_prompt = f"{QUALITY_TAGS}, {prompt}"
    
    # 使用预设 UC 或自定义 UC
    final_uc = get_uc(uc_preset, negative_prompt) if negative_prompt else UC_PRESETS.get(uc_preset, "")
    
    body = {
        "input": full_prompt,
        "model": DEFAULT_MODEL,
        "action": "generate",
        "parameters": {
            "width": width,
            "height": height,
            "scale": scale,
            "cfg_rescale": 0.0,
            "sampler": sampler,
            "noise_schedule": noise_schedule,
            "steps": steps,
            "seed": seed,
            "n_samples": 1,
            "ucPreset": 4,
            "qualityToggle": True,
            "sm": False,
            "sm_dyn": False,
            "dynamic_thresholding": False,
            "negative_prompt": final_uc,
            "uc": final_uc,
            "v4_prompt": {
                "caption": {"base_caption": full_prompt, "char_captions": []},
                "use_coords": False,
                "use_order": True
            },
            "v4_negative_prompt": {
                "caption": {"base_caption": final_uc, "char_captions": []}
            },
            "characterPrompts": [],
            "use_coords": False,
            "params_version": 3,
            "legacy_v3_extend": False
        }
    }
    
    metadata = {
        "full_prompt": full_prompt,
        "final_uc": final_uc,
        "parameters": body["parameters"]
    }

    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    print(f"[NAI] txt2img 生成中...")
    print(f"  Prompt: {prompt[:60]}...")
    print(f"  Seed: {seed}")
    
    response = _post_with_retry(API_URL, headers=headers, json_data=body, task_name="txt2img")
    
    return _extract_image(response.content), seed, metadata


def generate_multi_character(
    token: str,
    base_prompt: str,
    characters: list,
    negative_prompt: str = "",
    width: int = 1216,
    height: int = 832,
    sampler: str = "k_euler_ancestral",
    noise_schedule: str = "karras",
    scale: float = 6.0,
    steps: int = 28,
    seed: int = -1,
    use_coords: bool = False,
    uc_preset: str = "heavy"
) -> tuple:
    """
    多角色生成 (V4+)
    
    遵循 NAI V4 官方规范 (参考: tools/config/nai_v4_multichar_spec.md)
    
    Parameters:
    - base_prompt: 基础场景描述，应包含数字标签如 "1boy, 1girl, classroom"
                   注意: 质量标签会自动添加，无需包含
    - characters: 角色列表，每个角色使用 "girl"/"boy" 而非 "1girl"/"1boy"
                  格式: [{"prompt": "girl, ...", "uc": "...", "center": {"x": 0.3, "y": 0.5}}, ...]
                  center 是可选的，范围 0.0-1.0
    - negative_prompt: 额外的 UC (会与预设 UC 合并)
    - use_coords: 是否启用位置控制
    
    Returns:
    - (图片数据, seed)
    """
    
    if seed == -1:
        seed = random.randint(0, 0xFFFFFFFF)
    
    # 检查是否已包含质量标签
    if "masterpiece" in base_prompt or "best quality" in base_prompt:
        full_prompt = base_prompt
    else:
        # 自动添加全局质量标签
        full_prompt = f"{QUALITY_TAGS}, {base_prompt}"
    
    # 合并预设 UC 和额外 UC
    final_uc = get_uc(uc_preset, negative_prompt)
    
    # 构建角色提示词
    char_captions = []
    character_prompts = []
    
    for i, char in enumerate(characters):
        char_prompt = char.get("prompt", "")
        char_uc = char.get("uc", "")
        center = char.get("center", {"x": 0.5, "y": 0.5})
        
        # V4 格式的角色描述
        char_captions.append({
            "char_caption": char_prompt,
            "centers": [center] if use_coords else []
        })
        
        # characterPrompts 格式
        character_prompts.append({
            "prompt": char_prompt,
            "uc": char_uc,
            "center": center if use_coords else {"x": 0.5, "y": 0.5}
        })
    
    body = {
        "input": full_prompt,
        "model": DEFAULT_MODEL,
        "action": "generate",
        "parameters": {
            "width": width,
            "height": height,
            "scale": scale,
            "cfg_rescale": 0.0,
            "sampler": sampler,
            "noise_schedule": noise_schedule,
            "steps": steps,
            "seed": seed,
            "n_samples": 1,
            "ucPreset": 4,
            "qualityToggle": True,
            "sm": False,
            "sm_dyn": False,
            "dynamic_thresholding": False,
            "negative_prompt": final_uc,
            "uc": final_uc,
            "v4_prompt": {
                "caption": {
                    "base_caption": full_prompt,
                    "char_captions": char_captions
                },
                "use_coords": use_coords,
                "use_order": True
            },
            "v4_negative_prompt": {
                "caption": {
                    "base_caption": final_uc,
                    "char_captions": [{"char_caption": c.get("uc", ""), "centers": [c.get("center", {"x": 0.5, "y": 0.5})] if use_coords else []} for c in characters]
                }
            },
            "use_coords": use_coords,
            "params_version": 3,
            "legacy_v3_extend": False
        }
    }
    
    metadata = {
        "full_prompt": full_prompt,
        "final_uc": final_uc,
        "parameters": body["parameters"]
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    print(f"[NAI] 多角色生成中...")
    print(f"  Base: {base_prompt[:50]}...")
    print(f"  角色数: {len(characters)}")
    print(f"  位置控制: {'启用' if use_coords else '禁用'}")
    print(f"  Seed: {seed}")
    
    response = _post_with_retry(API_URL, headers=headers, json_data=body, task_name="Multi-Char Gen")
    
    return _extract_image(response.content), seed, metadata


def apply_emotion(
    token: str,
    image_path: str,
    mood: str,
    prompt: str = "",
    defry: int = 0
) -> tuple[bytes, dict]:
    """
    使用 Director Tools Emotion 改变表情
    
    Parameters:
    - image_path: 输入图片路径
    - mood: 表情类型 (neutral, happy, angry, surprised, shy, etc.)
    - prompt: 额外的提示词 (可选，如 "red eyes, blush")
    - defry: 强度 0-5 (0=最强, 5=最弱)
    
    Returns:
    - 处理后的图片数据
    """
    
    if mood not in MOODS:
        raise ValueError(f"无效的 mood: {mood}. 可用: {MOODS}")
    
    # 获取图片尺寸和 base64
    width, height = get_image_size(image_path)
    image_b64 = image_to_base64(image_path)
    
    # Emotion 提示词格式: mood;;additional_prompt
    emotion_prompt = f"{mood};;{prompt}" if prompt else f"{mood};;"
    
    body = {
        "req_type": "emotion",
        "width": width,
        "height": height,
        "image": image_b64,
        "prompt": emotion_prompt,
        "defry": defry
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    print(f"[NAI] Emotion 处理中...")
    print(f"  Mood: {mood}")
    print(f"  Prompt: {prompt if prompt else '(none)'}")
    print(f"  Defry: {defry} ({'最强' if defry == 0 else '弱' if defry >= 4 else '中等'})")
    
    response = _post_with_retry(AUGMENT_URL, headers=headers, json_data=body, task_name="Emotion Apply")
    
    metadata = {
        "mood": mood,
        "prompt": emotion_prompt,
        "defry": defry,
        "parameters": body
    }
    
    return _extract_image(response.content), metadata


def remove_bg_api(
    token: str,
    image_path: str
) -> bytes:
    """使用 NAI API 去除背景"""
    
    width, height = get_image_size(image_path)
    image_b64 = image_to_base64(image_path)
    
    body = {
        "req_type": "bg-removal",
        "width": width,
        "height": height,
        "image": image_b64
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    print(f"[NAI] 背景移除中...")
    
    response = _post_with_retry(AUGMENT_URL, headers=headers, json_data=body, task_name="BG Removal")
    
    return _extract_image(response.content)


def generate_expression_variations(
    token: str,
    base_prompt: str,
    emotions: List[dict],
    output_dir: str = ".",
    transparent: bool = True,
    use_api_bg_removal: bool = False,
    **kwargs
):
    """
    生成角色表情差分图
    
    流程:
    1. txt2img 生成基础图 (中性表情)
    2. 用 Director Tools Emotion 生成各表情差分
    3. 可选去除背景
    
    Parameters:
    - base_prompt: 基础角色描述
    - emotions: 表情列表 [{"mood": "happy", "prompt": "blush", "defry": 0}, ...]
    - transparent: 是否去除背景
    - use_api_bg_removal: 使用 NAI API 去除背景 (而不是 rembg)
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Step 1: 生成基础图 (中性表情)
    print("\n" + "=" * 50)
    print("Step 1: 生成基础立绘 (中性表情)")
    print("=" * 50)
    
    # 基础图使用中性表情
    full_base_prompt = f"{base_prompt}, neutral expression, looking at viewer"
    
    base_img_data, base_seed = generate_image(
        token, full_base_prompt, **kwargs
    )
    
    # 保存基础图
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    base_filename = f"base_{timestamp}.png"
    base_path = output_path / base_filename
    
    with open(base_path, 'wb') as f:
        f.write(base_img_data)
    print(f"  ✅ 基础图保存: {base_path}")
    
    # Step 2: 用 Emotion API 生成差分
    print("\n" + "=" * 50)
    print("Step 2: 生成表情差分 (Director Tools Emotion)")
    print("=" * 50)
    
    results = [{"name": "base", "path": str(base_path), "success": True}]
    
    for i, emo in enumerate(emotions):
        mood = emo.get("mood", "happy")
        prompt = emo.get("prompt", "")
        defry = emo.get("defry", 0)
        name = emo.get("name", mood)
        
        print(f"\n--- [{i+1}/{len(emotions)}] {name} ---")
        
        try:
            # 使用 Emotion API
            img_data = apply_emotion(
                token=token,
                image_path=str(base_path),
                mood=mood,
                prompt=prompt,
                defry=defry
            )
            
            # 保存
            filename = f"{name}_{timestamp}.png"
            filepath = output_path / filename
            
            with open(filepath, 'wb') as f:
                f.write(img_data)
            
            print(f"  ✅ 已保存: {filepath}")
            results.append({"name": name, "path": str(filepath), "success": True})
            
        except Exception as e:
            print(f"  ❌ 失败: {e}")
            results.append({"name": name, "error": str(e), "success": False})
    
    # Step 3: 可选去除背景
    if transparent:
        print("\n" + "=" * 50)
        print("Step 3: 去除背景")
        print("=" * 50)
        
        for result in results:
            if not result["success"]:
                continue
                
            filepath = Path(result["path"])
            print(f"\n处理: {filepath.name}")
            
            try:
                if use_api_bg_removal:
                    # 使用 NAI API 去背景
                    img_data = remove_bg_api(token, str(filepath))
                else:
                    # 使用 rembg 本地去背景
                    with open(filepath, 'rb') as f:
                        img_data = remove_background(f.read())
                
                # 覆盖原文件
                with open(filepath, 'wb') as f:
                    f.write(img_data)
                print(f"  ✅ 背景已移除")
                
            except Exception as e:
                print(f"  ⚠️ 去背景失败: {e}")
    
    return results


def main():
    token = os.environ.get("NAI_TOKEN", "")
    
    if not token:
        token_file = Path(__file__).parent / "nai_token.txt"
        if token_file.exists():
            token = token_file.read_text().strip()
    
    if not token:
        print("请设置 NAI_TOKEN 环境变量或创建 nai_token.txt 文件")
        sys.exit(1)
    
    try:
        from PIL import Image
    except ImportError:
        print("请安装 Pillow: pip install Pillow")
        sys.exit(1)
    
    print("=" * 50)
    print("NovelAI V4.5 角色表情差分生成器")
    print("使用 Director Tools Emotion API")
    print("=" * 50)
    
    print(f"\n可用表情: {', '.join(MOODS)}")
    
    # ============================================================
    # 学生会长 - 详细角色定义 (遵循 NovelAI 角色创建教程)
    # ============================================================
    # 按照教程建议的顺序定义:
    # 1. Subject (1girl, solo)
    # 2. Framing (upper body)
    # 3. Hair (length, style, color)
    # 4. Eyes (color)
    # 5. Skin
    # 6. Body
    # 7. Clothing (详细定义每个部件)
    
    base_prompt = ", ".join([
        # Subject
        "1girl", "solo",
        # Framing
        "upper body", "facing viewer",
        # Hair - 详细定义
        "long hair", "straight hair", "black hair", "blunt bangs", "sidelocks",
        # Eyes - 明确颜色
        "purple eyes",
        # Skin
        "pale skin",
        # Body
        "medium breasts", "slim",
        # Clothing - 详细定义每个部件
        "school uniform",
        "dark blue blazer", "long sleeves",  # 外套
        "white collared shirt",  # 衬衫
        "red ribbon",  # 领带/蝴蝶结
        "dark blue skirt",  # 裙子
    ])
    
    # 角色专用 UC - 防止眼睛/头发颜色变化
    character_uc = "heterochromia, mismatched pupils, glowing eyes, blue eyes, green eyes, red eyes, brown eyes, blonde hair, white hair, brown hair, red hair"
    
    # 角色特征 - 在 Emotion prompt 中保持一致性 (只需眼睛和头发)
    char_features = "purple eyes, black hair"
    
    # 使用 Director Tools Emotion 的表情设置
    # defry: 0=最强效果, 5=最弱效果
    # prompt 中包含角色特征以保持眼睛/头发颜色一致
    # 对于容易改变眼睛颜色的表情，使用稍高的 defry 值
    emotions = [
        {"name": "happy", "mood": "happy", "prompt": char_features, "defry": 0},
        {"name": "angry", "mood": "angry", "prompt": char_features, "defry": 0},
        {"name": "surprised", "mood": "surprised", "prompt": char_features, "defry": 1},  # 稍弱以保持眼睛颜色
        {"name": "shy", "mood": "shy", "prompt": f"{char_features}, blush", "defry": 1},  # 稍弱以保持眼睛颜色
        {"name": "sad", "mood": "sad", "prompt": char_features, "defry": 0},
        {"name": "smug", "mood": "smug", "prompt": char_features, "defry": 1},  # 稍弱以保持眼睛颜色
    ]
    
    output_dir = Path(__file__).parent / "output_emotion"
    
    results = generate_expression_variations(
        token=token,
        base_prompt=base_prompt,
        emotions=emotions,
        output_dir=str(output_dir),
        transparent=True,  # 去除背景
        use_api_bg_removal=False,  # 使用 rembg 本地去背景 (免费)
        negative_prompt=character_uc,  # 使用角色专用 UC
        width=832,
        height=1216,
        sampler="k_euler_ancestral",
        noise_schedule="karras",
        scale=6.0,
        steps=28,
    )
    
    print("\n" + "=" * 50)
    print("生成完成!")
    success = sum(1 for r in results if r["success"])
    print(f"成功: {success}/{len(results)}")
    print(f"输出目录: {output_dir}")


if __name__ == "__main__":
    main()
