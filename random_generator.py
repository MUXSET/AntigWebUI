import json
import random
from pathlib import Path
from typing import Dict, List, Any

class RandomCharacterGenerator:
    def __init__(self, config_dir: Path):
        self.config_dir = config_dir
        self.appearance = self._load_json("appearance.json")
        self.personalities = self._load_json("personalities.json")
        self.traits = self._load_json("traits.json")
        self.settings = self._load_generator_settings()

    def _load_json(self, filename: str) -> Dict:
        with open(self.config_dir / filename, 'r', encoding='utf-8') as f:
            return json.load(f)

    def _load_generator_settings(self) -> Dict:
        defaults = {
            "templates": {
                "default": {
                    "prompt": "1girl, solo, upper body, facing viewer",
                    "uc": "lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, blurry"
                }
            },
            "bias": {
                "hair": {
                    "gal": {"color": ["blonde hair", "pink hair", "brown hair", "streaked hair"], "probability": 0.6},
                    "pure": {"color": ["black hair", "silver hair", "dark blue hair"], "probability": 0.5},
                    "mesugaki": {"dna_mandatory": ["posterior", "bangs"], "probability": 0.6},
                    "ojou": {"dna_mandatory": ["side"], "probability": 0.6},
                    "kuudere": {"color": ["silver hair", "white hair", "blue hair"], "probability": 0.5},
                    "dandere": {"color": ["purple hair", "brown hair", "black hair"], "probability": 0.4},
                    "lazy": {"style_base": ["messy hair"], "dna_mandatory": ["posterior"], "probability": 0.7}
                },
                "body": {
                    "mesugaki": {"age": ["loli", "child"], "cup": ["flat chest", "small breasts"], "figure": ["slender"], "probability": 0.6},
                    "milf": {"age": ["milf", "mature female"], "cup": ["large breasts", "huge breasts"], "figure": ["curvy", "plump"], "probability": 0.7},
                    "gal": {"skin": ["tanned skin", "dark skin"], "figure": ["curvy"], "probability": 0.6},
                    "genki": {"skin": ["tanned skin"], "figure": ["athletic"], "probability": 0.5},
                    "ojou": {"cup": ["medium breasts", "large breasts"], "probability": 0.4},
                    "pure": {"skin": ["pale skin"], "probability": 0.5},
                    "kuudere": {"figure": ["slender"], "probability": 0.5}
                },
                "pubic_hair": {
                     "gal": ["no pubic hair", "landing strip"],
                     "milf": ["pubic hair", "bushy pubic hair"],
                     "mature female": ["pubic hair"],
                     "pure": ["no pubic hair", "white pubic hair"],
                     "kuudere": ["no pubic hair", "white pubic hair"]
                },
                "eyes": {
                    "tsundere": {"shape": ["tsurime"], "probability": 0.7},
                    "mesugaki": {"shape": ["tsurime", "heart-shaped pupils"], "probability": 0.6},
                    "pure": {"shape": ["tareme"], "probability": 0.6},
                    "motherly": {"shape": ["tareme", "soft eyes"], "probability": 0.6},
                    "kuudere": {"shape": ["jitome", "empty eyes"], "probability": 0.6},
                    "dandere": {"shape": ["jitome", "covered eyes"], "probability": 0.5},
                    "yandere": {"shape": ["empty eyes", "crazy eyes"], "probability": 0.7},
                    "gal": {"shape": ["slit pupils", "heart-shaped pupils"], "probability": 0.5}
                },
                "attributes": {
                     "mesugaki": {"face": ["blush stickers", "facial mark"], "accessories": ["hair bell", "scrunchie"]},
                     "ojou": {"face": ["beauty mark"], "accessories": ["fan", "hair ornament"]},
                     "yandere": {"face": ["shadowed face", "empty eyes"], "status": ["blood"]},
                     "gal": {"face": ["makeup", "eyeshadow", "lipstick"], "accessories": ["earrings", "necklace", "nail polish", "choker"]},
                     "lazy": {"face": ["eye bags", "sleepy"]}
                }
            }
        }
        
        try:
            p = self.config_dir / "generator_settings.json"
            if p.exists():
                with open(p, 'r', encoding='utf-8') as f:
                    file_settings = json.load(f)
                    if "templates" in file_settings:
                        defaults["templates"].update(file_settings["templates"])
                    if "bias" in file_settings:
                        for cat in defaults["bias"]:
                            if cat in file_settings["bias"]:
                                defaults["bias"][cat].update(file_settings["bias"][cat])
        except Exception as e:
            print(f"⚠️ Failed to load generator_settings.json, using defaults. Error: {e}")
            
        return defaults

    def generate(self, personality: str = None, forced_traits: List[str] = None) -> Dict:
        """生成一个完整的随机角色配置"""
        # 1. 随机性格 (允许指定)
        if not personality:
            personality = self._roll_personality()
        
        # 2. 随机特性 (允许指定/追加)
        traits = self._roll_traits(personality, [])
        if forced_traits:
            # 确保强制的特性在列表里 (去重)
            traits = list(set(traits + forced_traits)) 

        # 3. 随机外观 (DNA构建) - 传入 personality 和 traits 以便施加影响
        hair_dna = self._roll_hair(personality, traits)
        body_dna = self._roll_body(personality, traits) # 传入 traits 修正身材
        eye_dna = self._roll_eyes(personality, traits)
        attributes = self._roll_attributes(personality, traits)
        
        # 4. 组装全量特征
        # 注意: 如果 trait 强制了某个 tag (例如 huge breasts)，它已经在 _roll_body 里被选中了
        # 但我们还需要确保 logic_rules 不会把它又删掉 (虽然 mutex 逻辑应该保证了唯一性)
        full_features = hair_dna + eye_dna + body_dna + attributes
        
        # 5. 冲突检测与修复 (Logic Rules)
        full_features = self._apply_logic_rules(full_features)
        
        # 6. 分类回填 (Re-categorize)
        # ... (后续保持不变)
        final_hair = []
        final_eyes = [] 
        final_skin = []
        final_body = [] # 包含 Body, Attributes, DNA Optional (if any)
        
        for feature in full_features:
            if self._is_hair(feature):
                final_hair.append(feature)
            elif self._is_eyes(feature):
                final_eyes.append(feature)
            elif self._is_skin(feature):
                final_skin.append(feature)
            else:
                final_body.append(feature)

        template = self.settings["templates"].get("default", {})
        char_config = {
            "name": self._generate_name(),
            "personality": personality,
            "traits": traits,
            "base": {
                "prompt": template.get("prompt", "1girl, solo, upper body, facing viewer"),
                "hair": ", ".join(final_hair),
                "eyes": ", ".join(final_eyes),
                "skin": ", ".join(final_skin),
                "body": ", ".join(final_body),
                "uc": template.get("uc", "lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, blurry")
            }
        }
        
        print(f"[Random] 随机生成角色: [{char_config['name']}]")
        print(f"  - 性格: {personality}")
        print(f"  - 特性: {traits}")
        print(f"  - Hair: {char_config['base']['hair']}")
        print(f"  - Body: {char_config['base']['body']}")
        
        return char_config

    def _roll_personality(self) -> str:
        # Load keys from personalities.json
        p_data = self.personalities.get("personalities", {})
        valid_keys = [k for k in p_data.keys() if not k.startswith("_")]
        if not valid_keys:
            return "average"
        return random.choice(valid_keys)

    def _roll_hair(self, personality: str = "average", traits: List[str] = []) -> List[str]:
        hair = self.appearance["hair"]
        dna = []
        
        # --- 性格倾向性 (Bias Config) ---
        # 格式: {personality: {"color": [tags], "style_dna": [categories], "probability": float}}
        bias_map = self.settings["bias"]["hair"]
        
        # 应用 Bias
        bias = bias_map.get(personality)
        used_bias_color = False
        
        if bias and random.random() < bias.get("probability", 0.3):
            # 1. Color Bias
            if "color" in bias:
                color_choice = random.choice(bias["color"])
                # 特殊处理 streaked hair
                if "streaked" in color_choice:
                    base_color = random.choice(["blonde hair", "brown hair", "black hair"]) 
                    dna.append(base_color.split(" ")[0] + " streaked hair")
                else:
                    dna.append(color_choice)
                used_bias_color = True

        # 如果没触发 bias，走默认随机
        if not used_bias_color:
            dna.append(random.choice(hair["color"]))

        dna.append(random.choice(hair["length"]))
        dna.append(random.choice(hair["style_base"]))
        
        # Mandatory DNA (差异化特征)
        mandatory_categories = [k for k in hair["dna_mandatory"].keys() if not k.startswith("_")]
        
        # 特殊处理：Bias 影响 DNA 抽取类别 (例如 mesugaki 必抽双马尾所在类别)
        forced_cats = []
        if bias and "dna_mandatory" in bias and random.random() < 0.6:
             forced_cats = [c for c in bias["dna_mandatory"] if c in mandatory_categories]
        
        # 补齐剩余类别
        remaining_slots = random.randint(2, 3) - len(forced_cats)
        if remaining_slots > 0:
            remaining_cats = [c for c in mandatory_categories if c not in forced_cats]
            forced_cats.extend(random.sample(remaining_cats, k=remaining_slots))
        
        selected_cats = forced_cats[:3] # 限制最多3个
        
        for cat in selected_cats:
            options = hair["dna_mandatory"][cat]
            # 再次 Bias：如果在特定类别下，且有性格倾向
            selected_tag = random.choice(options)
            
            # Bookworm (Trait) -> 倾向 Braids
            is_bookworm = any("bookworm" in t.lower() for t in traits)
            if is_bookworm and (cat == "braids" or cat == "posterior") and random.random() < 0.6:
                 braids_opts = [o for o in options if "braid" in o or "twintail" in o]
                 if braids_opts: selected_tag = random.choice(braids_opts)
            
            # Mesugaki -> 倾向 Twintails (在 posterior)
            elif personality == "mesugaki" and cat == "posterior" and random.random() < 0.7:
                 twintail_opts = [o for o in options if "twintail" in o or "braid" in o]
                 if twintail_opts: selected_tag = random.choice(twintail_opts)
            
            # Ojou -> 倾向 Drills (在 side)
            elif personality == "ojou" and cat == "side" and random.random() < 0.7:
                drill_opts = [o for o in options if "drill" in o]
                if drill_opts: selected_tag = random.choice(drill_opts)

            # Lazy -> 倾向 Messy Hair (在 posterior)
            elif personality == "lazy" and cat == "posterior" and random.random() < 0.7:
                messy_opts = [o for o in options if "messy" in o or "shaggy" in o or "loose" in o]
                if messy_opts: selected_tag = random.choice(messy_opts)

            dna.append(selected_tag)
            
        # Optional DNA
        if "dna_optional" in hair and random.random() < 0.3:
            dna.append(random.choice(hair["dna_optional"]))
            
        return dna

    def _roll_body(self, personality: str = "average", traits: List[str] = []) -> List[str]:
        body = self.appearance["body"]
        dna = []
        
        # --- Bias Config ---
        # 格式: {personality: {category: [preferred_tags], "probability": float}}
        bias_map = self.settings["bias"]["body"]
        
        bias = bias_map.get(personality)
        
        # --- 1. Age ---
        forced_age = None
        # Trait 优先
        for t in traits:
            if "loli" in t.lower(): forced_age = "loli"
            elif "milf" in t.lower(): forced_age = "milf"
        
        if forced_age:
            dna.append(forced_age)
        elif "age" in body:
            # Bias 其次
            if bias and "age" in bias and random.random() < bias["probability"]:
                dna.append(random.choice(bias["age"]))
            else:
                dna.append(random.choice(body["age"]))
            
        # --- 2. Height ---
        # Milf/Model -> Tall Bias?
        if personality in ["milf", "ojou"] and random.random() < 0.3:
            dna.append("tall")
        elif personality in ["loli", "mesugaki"] and random.random() < 0.3:
             dna.append("petite")
        else:
            dna.append(random.choice(body["height"]))
        
        # --- 3. Cup ---
        forced_cup = None
        for t in traits:
            t_low = t.lower()
            if "huge breasts" in t_low or "cow" in t_low: forced_cup = "huge breasts"
            elif "busty" in t_low: forced_cup = random.choice(["large breasts", "huge breasts"])
            elif "flat chest" in t_low or "petite" in t_low: forced_cup = "flat chest"
        
        if forced_cup:
            dna.append(forced_cup)
        elif bias and "cup" in bias and random.random() < bias["probability"]:
            dna.append(random.choice(bias["cup"]))
        else:
            # Default Random
            cup = random.choice(body["cup"])
            # [Logic Fix] 如果是 Loli/Child 又没有特殊特性，强制贫乳，防止画风崩坏
            is_loli = "loli" in dna or "child" in dna
            if is_loli and cup not in ["flat chest", "small breasts"] and not forced_cup:
                 # 80% 几率修正为贫乳，20%保留巨乳萝莉的可能性 (如果用户喜欢)
                 if random.random() < 0.8:
                     cup = random.choice(["flat chest", "small breasts"])
            dna.append(cup)
            
        # --- 4. Figure ---
        forced_figure = None # Initialize forced_figure
        # Trait 优先 (if any trait forces a figure, though none are defined in the prompt)
        # for t in traits:
        #     if "some_figure_trait" in t.lower(): forced_figure = "some_figure"

        if forced_figure:
            dna.append(forced_figure)
        elif bias and "figure" in bias and random.random() < bias["probability"]:
             dna.append(random.choice(bias["figure"]))
        else:
            options = body["figure"]
            if any("bookworm" in t.lower() for t in traits) and random.random() < 0.8:
                 options = [o for o in options if "athletic" not in o and "muscle" not in o]
            # Ensure options is not empty after filtering
            if not options:
                options = body["figure"] # Fallback to original if all options are filtered out
            dna.append(random.choice(options))
        
        # --- 5. Pubic Hair ---
        # 恢复生成逻辑，但在 modular_generator 中根据服装智能过滤
        bias_map_ph = self.settings["bias"].get("pubic_hair", {})
        bias_ph = bias_map_ph.get(personality)
        
        force_clean = "loli" in dna or "child" in dna
        if force_clean:
            dna.append("no pubic hair")
        elif bias_ph:
            dna.append(random.choice(bias_ph))
        else:
            # Default distribution
            if random.random() < 0.3:
                dna.append("no pubic hair")
            else:
                dna.append("pubic hair")
            
        # --- 6. Skin ---
        if bias and "skin" in bias and random.random() < bias["probability"]:
            dna.append(random.choice(bias["skin"]))
        else:
            dna.append(random.choice(body["skin"]))
            
        return dna

    def _roll_eyes(self, personality: str = "average", traits: List[str] = []) -> List[str]:
        eyes = self.appearance["eyes"]
        
        # --- Bias Config ---
        bias_map = self.settings["bias"]["eyes"]
        
        color = random.choice(eyes['color'])
        
        # Shape Selection
        bias = bias_map.get(personality)
        if bias and random.random() < bias["probability"]:
             shape = random.choice(bias["shape"])
        else:
             # Default Random (Filter out scary eyes for normal people)
             options = eyes['shape']
             if personality not in ["yandere", "broken"]:
                 options = [o for o in options if o not in ["empty eyes", "crazy eyes", "sanpaku"]]
             shape = random.choice(options)
             
        return [color, shape]

    def _roll_attributes(self, personality: str = "average", traits: List[str] = []) -> List[str]:
        attrs = self.appearance["attributes"]
        face_config = self.appearance["face"]
        result = []
        
        # bias map
        bias_map = self.settings["bias"]["attributes"]
        
        bias = bias_map.get(personality)

        # --- Trait Force (属性强制) -> 改为高概率 (80%)
        # 文学少女 (Bookworm) -> 倾向带眼镜
        for t in traits:
            if "bookworm" in t.lower() and "glasses" in attrs["accessories"] and random.random() < 0.8:
                 result.append("glasses") 
                 
        # 脸型 (30% 概率)
        if "features" in face_config and random.random() < 0.3:
            result.append(random.choice(face_config["features"]))

        # Face Details (30% base + bias)
        if (bias and "face" in bias and random.random() < 0.5) or random.random() < 0.3:
            # 如果触发 Bias，优先从 Bias 列表里选，如果没有则从全集选
            pool = bias["face"] if (bias and "face" in bias and random.random() < 0.6) else face_config["details"]
            # 简单去重：确保 pool 里的 tag 在 details 里存在 (防止 KeyError 如果配置不一致)
            valid_pool = [x for x in pool if x in face_config["details"] or x in ["shadowed face", "empty eyes"]] # 允许部分硬编码
            if valid_pool: result.append(random.choice(valid_pool))

        # Accessories (30% base + bias)
        if (bias and "accessories" in bias and random.random() < 0.5) or random.random() < 0.3:
            pool = bias["accessories"] if (bias and "accessories" in bias and random.random() < 0.6) else attrs["accessories"]
            valid_pool = [x for x in pool if x in attrs["accessories"] or x == "fan"]
            if valid_pool: result.append(random.choice(valid_pool))
            
        if random.random() < 0.2:
            result.append(random.choice(attrs["status"]))
            
        return result

    def _apply_logic_rules(self, features: List[str]) -> List[str]:
        rules = self.appearance.get("logic_rules", {})
        final_features = features.copy()
        
        # 遍历所有已选特征
        for feature in features:
            # 检查是否有针对该特征的排斥规则
            if feature in rules:
                forbidden_tags = rules[feature]
                # 从列表中移除冲突 tag
                for forbidden in forbidden_tags:
                    if forbidden in final_features:
                        final_features.remove(forbidden)

        return final_features

    def _roll_traits(self, personality: str, features: List[str]) -> List[str]:
        # 简单随机 1-2 个特性
        traits_data = self.traits.get("traits", {})
        all_traits = list(traits_data.keys())
        # 过滤掉系统内部特性 (以 _ 开头)
        valid_traits = [t for t in all_traits if not t.startswith("_")]
        
        # 如果没有有效特性，返回空列表
        if not valid_traits:
            return []
        
        # 可以在这里加入基于性格的倾向性逻辑 (TODO)
        num = random.choices([1, 2, 3], weights=[50, 40, 10], k=1)[0]
        # 确保不会请求超过可用数量的特性
        num = min(num, len(valid_traits))
        return random.sample(valid_traits, k=num)

    def _generate_name(self) -> str:
        # 简单名字生成
        prefixes = ["Ka", "Mi", "Yu", "Sa", "Re", "Shi", "Ao", "Ma", "No", "Hi"]
        suffixes = ["na", "ko", "ri", "ka", "mi", "zu", "ki", "no", "sa", "y"]
        return f"{random.choice(prefixes)}{random.choice(suffixes)}"

    def _is_hair(self, tag: str) -> bool:
        # 简单判断: 检查是否在 hair 定义中，或包含 hair/cut/braid/tail/bangs 等关键词
        # 更严谨的做法是把 tag 来源记录下来，但这里用关键词判断这足够了
        keywords = ["hair", "cut", "braid", "tail", "bangs", "sidelocks", "ahoge", "updo", "two-side up", "bun", "drill"]
        return any(k in tag for k in keywords)

    def _is_eyes(self, tag: str) -> bool:
        return "eyes" in tag or tag in ["tsurime", "tareme", "jitome", "slit pupils", "heart-shaped pupils", "empty eyes", "heterochromia"]

    def _is_skin(self, tag: str) -> bool:
        return "skin" in tag

if __name__ == "__main__":
    # 测试代码
    # Adjust path to point to tools/config since we run from project root
    config_path = Path("tools/config")
    if not config_path.exists():
        # Fallback if running from tools directory
        config_path = Path("./config")
        
    gen = RandomCharacterGenerator(config_path)
    for _ in range(3):
        gen.generate()
        print("-" * 30)
