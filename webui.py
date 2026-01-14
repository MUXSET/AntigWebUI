import gradio as gr
import json
import os
import sys
from pathlib import Path
import argparse

# Add tools directory to path
if getattr(sys, 'frozen', False):
    current_dir = Path(sys.executable).parent
else:
    current_dir = Path(__file__).parent

sys.path.insert(0, str(current_dir))

from modular_generator import (
    load_config,
    generate_tachie,
    generate_cg,
    CONFIG_DIR,
    build_tachie_prompt,
    build_uc,
    preview_cg_prompts
)
from random_generator import RandomCharacterGenerator
from personality_v4 import PersonalityEngineV4

# Load Configuration
config = load_config()
characters = config.get("characters", {})
outfits = config.get("outfits", {})
scenes = config.get("scenes", {})

# Filter out private keys (starting with _)
char_choices = [k for k in characters.keys() if not k.startswith("_")]
outfit_choices = [k for k in outfits.keys() if not k.startswith("_")]
scene_choices = [k for k in scenes.keys() if not k.startswith("_")]
core_emotions = PersonalityEngineV4.CORE_SLOTS

# Token logic shifted to UI input

# --- State Management ---
# Store the last generated base image path for reuse
class WebUIState:
    def __init__(self):
        self.last_base_image = None

state = WebUIState()


def fn_update_tachie_preview(char_id, outfit_id):
    if not char_id or not outfit_id:
        return "", ""
    char_data = characters[char_id]
    outfit_data = outfits[outfit_id]
    prompt = build_tachie_prompt(char_data, outfit_data)
    uc = build_uc(char_data, outfit_data)
    return prompt, uc

def fn_generate_tachie(token, char_id, outfit_id, selected_emotions, remove_bg, custom_prompt, custom_uc, reuse_base, scale):
    if not token:
        raise gr.Error("Please enter NAI API Token.")
    
    if not char_id or not outfit_id:
         raise gr.Error("Please select character and outfit.")

    char_data = characters[char_id]
    outfit_data = outfits[outfit_id]
    
    # Get personality engine to generate emotion prompts
    engine = PersonalityEngineV4(str(CONFIG_DIR))
    personality = char_data.get("personality", "average")
    traits = char_data.get("traits", [])
    
    # Get all emotions for this character
    all_emotions = engine.get_full_emotion_list(personality, traits)
    
    target_emotions = [e for e in all_emotions if e['name'] in selected_emotions]
    
    # Check if we can reuse base image
    base_img_path = None
    if reuse_base and state.last_base_image and os.path.exists(state.last_base_image):
        base_img_path = state.last_base_image
        print(f"Reusing base image: {base_img_path}")
    else:
        # If not reusing, clear the state
        state.last_base_image = None

    # Generate
    try:
        saved_files, used_prompt, used_uc = generate_tachie(
            token=token,
            char_data=char_data,
            outfit_data=outfit_data,
            emotions=target_emotions,
            output_dir=current_dir / "output_webui_tachie",
            remove_bg=remove_bg,
            custom_prompt=custom_prompt if custom_prompt else None,
            custom_uc=custom_uc if custom_uc else None,
            base_img_path=base_img_path,
            scale=scale
        )
        
        # Identify the base image from the list (it's usually the first one if we generated it, or we used one)
        output_files = [str(p) for p in saved_files]
        
        # If we generated a new base image (i.e. we didn't provide base_img_path), store it
        if not base_img_path:
             if saved_files:
                 state.last_base_image = str(saved_files[0])

        return output_files, used_prompt, used_uc
    except Exception as e:
        raise gr.Error(f"Generation failed: {str(e)}")

def fn_clear_base_image():
    state.last_base_image = None
    return "Base image cache cleared."

def fn_update_cg_preview(char_id, outfit_id, scene_id):
    if not char_id or not outfit_id or not scene_id:
        return "", "", "", ""
    char_data = characters[char_id]
    outfit_data = outfits[outfit_id]
    scene_data = scenes[scene_id]
    
    prompts = preview_cg_prompts(char_data, outfit_data, scene_data)
    return prompts["base_prompt"], prompts["girl_prompt"], prompts["boy_prompt"], prompts["uc"]

def fn_generate_cg(token, char_id, outfit_id, scene_id, base_prompt, girl_prompt, boy_prompt, uc, scale):
    if not token:
        raise gr.Error("Please enter NAI API Token.")
    
    if not char_id or not outfit_id or not scene_id:
         raise gr.Error("Please select character, outfit and scene.")
        
    char_data = characters[char_id]
    outfit_data = outfits[outfit_id]
    scene_data = scenes[scene_id]
    
    try:
        saved_file, used_prompts = generate_cg(
            token=token,
            char_data=char_data,
            outfit_data=outfit_data,
            scene_data=scene_data,
            output_dir=current_dir / "output_webui_cg",
            custom_base_prompt=base_prompt,
            custom_girl_prompt=girl_prompt,
            custom_boy_prompt=boy_prompt,
            custom_uc=uc,
            scale=scale
        )
        return (
            str(saved_file),
            used_prompts["base_prompt"],
            used_prompts["girl_prompt"],
            used_prompts["boy_prompt"],
            used_prompts["uc"]
        )
    except Exception as e:
        raise gr.Error(f"Generation failed: {str(e)}")

def fn_random_char(token, scale):
    if not token:
        raise gr.Error("Please enter NAI API Token.")
        
    rng = RandomCharacterGenerator(CONFIG_DIR)
    char_data = rng.generate()
    
    outfit_id = "school_uniform" if "school_uniform" in outfits else (list(outfits.keys())[0] if outfits else None)
    
    if not outfit_id:
         raise gr.Error("No outfits defined in config.")

    outfit_data = outfits[outfit_id]
    
    # Generate just the base tachie for preview
    try:
        saved_files, used_prompt, used_uc = generate_tachie(
            token=token,
            char_data=char_data,
            outfit_data=outfit_data,
            emotions=None, # Just base
            output_dir=current_dir / "output_webui_random",
            scale=scale
        )
        return (
            json.dumps(char_data, indent=2, ensure_ascii=False),
            str(saved_files[0]),
            used_prompt,
            used_uc
        )
    except Exception as e:
        raise gr.Error(f"Generation failed: {str(e)}")

def fn_regenerate_random(token, char_json, prompt, uc, scale):
    if not token:
        raise gr.Error("Please enter NAI API Token.")
    
    try:
        char_data = json.loads(char_json)
    except:
        char_data = {"name": "Random"}
        
    # Dummy outfit data as we are using custom prompt/uc
    outfit_data = {"name": "custom", "tags": ""}
    
    try:
        saved_files, _, _ = generate_tachie(
            token=token,
            char_data=char_data,
            outfit_data=outfit_data,
            emotions=None,
            output_dir=current_dir / "output_webui_random",
            custom_prompt=prompt,
            custom_uc=uc,
            scale=scale
        )
        return str(saved_files[0])
    except Exception as e:
        raise gr.Error(f"Regeneration failed: {str(e)}")


# Build UI
with gr.Blocks(title="NAI Character Generator") as demo:
    gr.Markdown("# NAI Character Generator WebUI")
    
    with gr.Row():
        token_input = gr.Textbox(label="NAI API Token", placeholder="Enter your NovelAI API key here...", type="password")
    
    with gr.Tabs():
        # Tab 1: Tachie
        with gr.Tab("Tachie Generation"):
            with gr.Row():
                with gr.Column(scale=1):
                    t1_char = gr.Dropdown(choices=char_choices, label="Character", value=char_choices[0] if char_choices else None)
                    t1_outfit = gr.Dropdown(choices=outfit_choices, label="Outfit", value=outfit_choices[0] if outfit_choices else None)
                    t1_prompt = gr.TextArea(label="Prompt (Editable)", lines=4)
                    t1_uc = gr.TextArea(label="Negative Prompt (UC)", lines=2)
                    
                    with gr.Accordion("Advanced Options", open=True):
                        t1_remove_bg = gr.Checkbox(label="Remove Background", value=True)
                        t1_reuse_base = gr.Checkbox(label="Reuse Base Image (for Expressions)", value=False)
                        t1_scale = gr.Slider(label="CFG Scale", minimum=1.1, maximum=15.0, value=6.0, step=0.1)
                        t1_clear_base_btn = gr.Button("Clear Base Image Cache")
                    
                    t1_emotions = gr.CheckboxGroup(choices=core_emotions, value=core_emotions, label="Emotions")
                    t1_btn = gr.Button("Generate Tachie", variant="primary")
                    t1_status = gr.Textbox(label="Status", interactive=False)

                with gr.Column(scale=2):
                    t1_gallery = gr.Gallery(label="Output")
            
            # Update prompt when char/outfit changes
            t1_char.change(fn_update_tachie_preview, inputs=[t1_char, t1_outfit], outputs=[t1_prompt, t1_uc])
            t1_outfit.change(fn_update_tachie_preview, inputs=[t1_char, t1_outfit], outputs=[t1_prompt, t1_uc])
            
            # Generate Button
            t1_btn.click(
                fn_generate_tachie,
                inputs=[token_input, t1_char, t1_outfit, t1_emotions, t1_remove_bg, t1_prompt, t1_uc, t1_reuse_base, t1_scale],
                outputs=[t1_gallery, t1_prompt, t1_uc]
            )
            
            # Clear Cache Button
            t1_clear_base_btn.click(fn_clear_base_image, inputs=[], outputs=t1_status)
            
        # Tab 2: CG
        with gr.Tab("CG Generation"):
            with gr.Row():
                with gr.Column():
                    t2_char = gr.Dropdown(choices=char_choices, label="Character", value=char_choices[0] if char_choices else None)
                    t2_outfit = gr.Dropdown(choices=outfit_choices, label="Outfit", value=outfit_choices[0] if outfit_choices else None)
                    t2_scene = gr.Dropdown(choices=scene_choices, label="Scene", value=scene_choices[0] if scene_choices else None)
                    t2_base_prompt = gr.TextArea(label="Base Prompt", lines=3)
                    t2_girl_prompt = gr.TextArea(label="Girl Prompt", lines=3)
                    t2_boy_prompt = gr.TextArea(label="Boy Prompt", lines=3)
                    t2_uc = gr.TextArea(label="Negative Prompt (UC)", lines=3)
                    t2_scale = gr.Slider(label="CFG Scale", minimum=1.1, maximum=15.0, value=6.0, step=0.1)
                    
                    t2_btn = gr.Button("Generate CG", variant="primary")
                with gr.Column():
                    t2_image = gr.Image(label="Output")
            
            # Update prompts when char/outfit/scene changes
            for elem in [t2_char, t2_outfit, t2_scene]:
                elem.change(
                    fn_update_cg_preview,
                    inputs=[t2_char, t2_outfit, t2_scene],
                    outputs=[t2_base_prompt, t2_girl_prompt, t2_boy_prompt, t2_uc]
                )
            
            t2_btn.click(
                fn_generate_cg,
                inputs=[token_input, t2_char, t2_outfit, t2_scene, t2_base_prompt, t2_girl_prompt, t2_boy_prompt, t2_uc, t2_scale],
                outputs=[t2_image, t2_base_prompt, t2_girl_prompt, t2_boy_prompt, t2_uc]
            )
            
        # Tab 3: Random
        with gr.Tab("Random Character"):
            with gr.Row():
                with gr.Column():
                    t3_btn = gr.Button("Generate New Random", variant="primary")
                    t3_prompt = gr.TextArea(label="Prompt (Editable)", lines=4)
                    t3_uc = gr.TextArea(label="Negative Prompt (UC)", lines=2)
                    t3_scale = gr.Slider(label="CFG Scale", minimum=1.1, maximum=15.0, value=6.0, step=0.1)
                    t3_regen_btn = gr.Button("Regenerate (Redraw)")
                    t3_json = gr.JSON(label="Character Data")
                with gr.Column():
                    t3_image = gr.Image(label="Preview (Base Tachie)")
            
            t3_btn.click(
                fn_random_char,
                inputs=[token_input, t3_scale],
                outputs=[t3_json, t3_image, t3_prompt, t3_uc]
            )
            
            t3_regen_btn.click(
                fn_regenerate_random,
                inputs=[token_input, t3_json, t3_prompt, t3_uc, t3_scale],
                outputs=[t3_image]
            )

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NAI Character Generator WebUI")
    parser.add_argument("--port", type=int, default=17861, help="Server port (Default: 17861)")
    parser.add_argument("--share", action="store_true", help="Create a public link")
    args = parser.parse_args()

    print(f"Starting Gradio WebUI on port {args.port}...")
    print(f"Access via browser at http://127.0.0.1:{args.port}")
    demo.launch(server_name="127.0.0.1", server_port=args.port, share=args.share)