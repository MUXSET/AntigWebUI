"""
PersonalityEngine v4.0
完整版性格引擎 - 支持堕落阶段、特性修正、动态表情
"""
import json
from pathlib import Path
from typing import Optional, List, Dict

class PersonalityEngineV4:
    """
    v4.0 性格引擎
    
    特性:
    - 100+ 表情库
    - 9 种性格原型
    - 20+ 种特性
    - 堕落阶段表情 (resist/reluctant/submit/addicted)
    - 数值影响表情选择
    """
    
    # 12 核心表情槽位
    CORE_SLOTS = [
        "default", "happy", "angry", "sad", "shy", "surprise",
        "fear", "disgust", "love", "aroused", "climax", "broken"
    ]
    
    # 堕落阶段
    CORRUPTION_STAGES = ["resist", "reluctant", "submit", "addicted"]
    
    # 默认表情 (兜底)
    DEFAULT_EXPRESSION = {
        "mood": "neutral",
        "prompt": "neutral expression",
        "defry": 2
    }
    
    def __init__(self, config_dir: Optional[str] = None):
        if config_dir:
            self.config_dir = Path(config_dir)
        else:
            # 智能推断 config 目录
            # 1. 尝试相对于当前文件的 config 目录
            current_file_dir = Path(__file__).parent
            local_config = current_file_dir / "config"
            if local_config.exists():
                self.config_dir = local_config
            else:
                # 2. 尝试当前工作目录下的 config
                self.config_dir = Path("config")
        
        # 加载配置
        self.expressions = self._load_json("expressions.json").get("expressions", {})
        self.personalities = self._load_json("personalities.json").get("personalities", {})
        self.traits = self._load_json("traits.json").get("traits", {})
        
        # 过滤分类注释
        self.expressions = {k: v for k, v in self.expressions.items() if not k.startswith("_")}
        self.traits = {k: v for k, v in self.traits.items() if not k.startswith("_")}
        
        print(f"[PersonalityEngine v4.0] 加载完成")
        print(f"  表情库: {len(self.expressions)} 种")
        print(f"  性格: {len(self.personalities)} 种")
        print(f"  特性: {len(self.traits)} 种")
    
    def _load_json(self, filename: str) -> dict:
        filepath = self.config_dir / filename
        if not filepath.exists():
            print(f"  Warning: {filename} not found")
            return {}
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"  Error loading {filename}: {e}")
            return {}
    
    def get_expression(self, expression_id: str) -> Dict:
        """获取表情定义"""
        expr = self.expressions.get(expression_id)
        if expr:
            return {
                "mood": expr.get("mood", "neutral"),
                "prompt": expr.get("prompt", ""),
                "defry": expr.get("defry", 0),
                "id": expression_id
            }
        return {**self.DEFAULT_EXPRESSION, "id": expression_id}
    
    def get_corruption_stage(self, mental: int, corruption: int) -> str:
        """根据数值确定堕落阶段"""
        if corruption > 80 or mental < 20:
            return "addicted"
        elif mental < 40:
            return "submit"
        elif mental < 70:
            return "reluctant"
        else:
            return "resist"
    
    def get_slot_expression(
        self, 
        slot: str, 
        personality: str, 
        trait_keys: List[str] = None,
        mental: int = 100,
        corruption: int = 0,
        service_mode: bool = False
    ) -> Dict:
        """
        获取指定槽位的最终表情
        
        优先级: 
        1. Status Trait Override (broken/addicted/pregnant/trained)
        2. Normal Trait Override
        3. Corruption Variant (如果在服务模式)
        4. Personality Slot
        5. Default
        """
        slot = slot.lower()
        trait_keys = trait_keys or []
        
        expression_id = None
        source = None
        
        # 1. 检查状态特性 (broken, addicted, pregnant, trained)
        status_traits = ["broken", "addicted", "pregnant", "trained"]
        for status in status_traits:
            if status in trait_keys:
                trait = self.traits.get(status, {})
                override = trait.get("override", {})
                if slot in override:
                    expression_id = override[slot]
                    source = f"Status({status})"
                    break
        
        # 2. 检查普通 Trait Override
        if expression_id is None:
            for trait_key in reversed(trait_keys):
                if trait_key in status_traits:
                    continue  # 跳过状态特性
                trait = self.traits.get(trait_key, {})
                override = trait.get("override", {})
                if slot in override:
                    expression_id = override[slot]
                    source = f"Trait({trait_key})"
                    break
        
        # 3. 服务模式下使用堕落变体
        if expression_id is None and service_mode:
            stage = self.get_corruption_stage(mental, corruption)
            pers = self.personalities.get(personality, {})
            variants = pers.get("corruption_variants", {})
            if stage in variants:
                expression_id = variants[stage]
                source = f"Corruption({stage})"
        
        # 4. 使用性格基础槽位
        if expression_id is None:
            pers = self.personalities.get(personality, {})
            slots = pers.get("slots", {})
            if slot in slots:
                expression_id = slots[slot]
                source = f"Personality({personality})"
        
        # 5. 兜底
        if expression_id is None:
            expression_id = "neutral_calm"
            source = "Default"
        
        # 获取表情定义
        expr = self.get_expression(expression_id)
        expr["source"] = source
        return expr
    
    def get_full_emotion_list(
        self, 
        personality: str, 
        trait_keys: List[str] = None,
        mental: int = 100,
        corruption: int = 0
    ) -> List[Dict]:
        """生成完整的表情列表用于立绘生成"""
        trait_keys = trait_keys or []
        result = []
        
        for slot in self.CORE_SLOTS:
            expr = self.get_slot_expression(
                slot, personality, trait_keys, 
                mental, corruption, service_mode=False
            )
            result.append({
                "name": slot,
                "mood": expr["mood"],
                "prompt": expr["prompt"],
                "defry": expr["defry"],
                "source": expr["source"]
            })
        
        return result
    
    def get_service_expression(
        self,
        personality: str,
        trait_keys: List[str] = None,
        mental: int = 50,
        corruption: int = 30
    ) -> Dict:
        """获取服务场景的表情 (根据堕落阶段)"""
        return self.get_slot_expression(
            "aroused", personality, trait_keys,
            mental, corruption, service_mode=True
        )
    
    def get_climax_expression(
        self,
        personality: str,
        trait_keys: List[str] = None,
        mental: int = 50,
        corruption: int = 30
    ) -> Dict:
        """获取高潮表情 (根据堕落阶段选择变体)"""
        stage = self.get_corruption_stage(mental, corruption)
        
        # 根据阶段选择高潮变体
        climax_map = {
            "resist": "climax_resist",
            "reluctant": "climax_reluctant", 
            "submit": "climax_submit",
            "addicted": "climax_addicted"
        }
        
        expr_id = climax_map.get(stage, "ahegao_basic")
        expr = self.get_expression(expr_id)
        expr["source"] = f"Climax({stage})"
        return expr
    
    def calculate_stat_modifiers(self, trait_keys: List[str]) -> Dict[str, int]:
        """计算特性对数值的总影响"""
        modifiers = {"looks": 0, "technique": 0, "mental": 0}
        
        for trait_key in trait_keys:
            trait = self.traits.get(trait_key, {})
            stat_mod = trait.get("stat_modifier", {})
            for stat, value in stat_mod.items():
                if stat in modifiers:
                    modifiers[stat] += value
        
        return modifiers
    
    def list_personalities(self) -> List[str]:
        return list(self.personalities.keys())
    
    def list_traits(self) -> List[str]:
        return list(self.traits.keys())


# ============================================================
# 测试代码
# ============================================================
if __name__ == "__main__":
    engine = PersonalityEngineV4()
    
    print("\n" + "=" * 60)
    print("测试 1: 大小姐 (Ojou) - 正常状态")
    print("=" * 60)
    for expr in engine.get_full_emotion_list("ojou"):
        print(f"  {expr['name']:10} → {expr['mood']:12} | {expr['source']}")
    
    print("\n" + "=" * 60)
    print("测试 2: 大小姐 + 处女 - 堕落过程")
    print("=" * 60)
    for mental in [100, 60, 30, 10]:
        expr = engine.get_service_expression("ojou", ["virgin"], mental=mental)
        stage = engine.get_corruption_stage(mental, 0)
        print(f"  Mental={mental:3} ({stage:10}) → {expr['mood']:12} | {expr['source']}")
    
    print("\n" + "=" * 60)
    print("测试 3: 雌小鬼 + S属性 - 高潮变体")
    print("=" * 60)
    for mental, corruption in [(100, 0), (60, 30), (30, 60), (10, 90)]:
        expr = engine.get_climax_expression("mesugaki", ["sadist"], mental, corruption)
        print(f"  M={mental:3} C={corruption:3} → {expr['mood']:12} | {expr['source']}")
    
    print("\n" + "=" * 60)
    print("测试 4: 弱气 + 崩壊状态")
    print("=" * 60)
    for expr in engine.get_full_emotion_list("dandere", ["broken"]):
        print(f"  {expr['name']:10} → {expr['mood']:12} | {expr['source']}")
    
    print("\n" + "=" * 60)
    print("测试 5: 特性数值修正")
    print("=" * 60)
    mods = engine.calculate_stat_modifiers(["busty", "sensitive", "virgin"])
    print(f"  巨乳 + 敏感 + 处女 = {mods}")
